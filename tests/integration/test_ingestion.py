"""AC-F0-11 (ingestione idempotente e atomica) e ciclo end-to-end con fonti simulate."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from football_quant.core.enums import (
    CycleStatus,
    DataNature,
    IngestionOutcome,
    ProviderStatus,
    QualityFlag,
    ValueStatus,
)
from football_quant.db.models import (
    Event,
    EventStateFact,
    FactRegistry,
    IngestionRun,
    OddsQuoteFact,
    QuarantineItem,
    Source,
)
from football_quant.ingestion.pipeline import Ingestor, plain_transaction
from football_quant.ingestion.reference import seed_reference, seed_simulated_sources
from football_quant.lineage.audit import run_audit
from football_quant.orchestration.cycle import CycleRunner
from football_quant.orchestration.lease import Lease
from football_quant.orchestration.timesource import ManualTimeSource
from football_quant.providers.simulated import Disturbances, SimFixturesProvider, SimOddsProvider, SimWorld
from football_quant.repository.pit import PointInTimeRepository
from tests.conftest import T0


@pytest.fixture
def sim(db, clock):
    with db.session() as s, s.begin():
        seed_reference(s, clock.now())
        seed_simulated_sources(s, clock.now())
    return SimWorld.build(42, T0)


def source(db, code):
    with db.session() as s:
        src = s.scalar(select(Source).where(Source.code == code))
        s.expunge(src)
        return src


def n(db, model, *where):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(model).where(*where))


def ingestor(db, clock, settings, **kw):
    return Ingestor(plain_transaction(db.sf), clock, settings, **kw)


def test_ac_f0_11_same_response_is_stored_once(db, clock, app_settings, sim):
    fx = SimFixturesProvider(sim)
    first = ingestor(db, clock, app_settings).ingest(fx, source(db, "SIM_FIXTURES"))
    second = ingestor(db, clock, app_settings).ingest(fx, source(db, "SIM_FIXTURES"))
    assert first.outcome == IngestionOutcome.STORED and first.stored == 20
    assert second.outcome == "DUPLICATE"
    assert n(db, EventStateFact) == 20
    assert n(db, IngestionRun, IngestionRun.outcome == IngestionOutcome.STORED) == 1


def test_ac_f0_11_database_rejects_duplicate_stored_run(db, clock, app_settings, sim):
    """L'indice parziale univoco blocca un doppione anche se il controllo applicativo venisse saltato."""
    from sqlalchemy.exc import IntegrityError

    ingestor(db, clock, app_settings).ingest(SimFixturesProvider(sim), source(db, "SIM_FIXTURES"))
    with db.session() as s:
        run = s.scalar(select(IngestionRun))
        src, fp, h = run.source_id, run.request_fingerprint, run.response_hash
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            s.add(IngestionRun(source_id=src, request_fingerprint=fp, response_hash=h, started_at=T0, fetched_at=T0,
                               provider_status=ProviderStatus.OK, outcome=IngestionOutcome.STORED))


def test_ac_f0_11_failure_mid_batch_leaves_no_partial_facts(db, clock, app_settings, sim):
    fx = SimFixturesProvider(sim)

    def boom(i):
        if i == 7:
            raise RuntimeError("guasto simulato dopo 7 fatti")

    rep = ingestor(db, clock, app_settings, fault_injector=boom).ingest(fx, source(db, "SIM_FIXTURES"))
    assert rep.outcome == IngestionOutcome.FAILED and "guasto simulato" in rep.error
    assert n(db, FactRegistry) == 0 and n(db, EventStateFact) == 0 and n(db, Event) == 0
    assert n(db, IngestionRun, IngestionRun.outcome == IngestionOutcome.FAILED) == 1
    retry = ingestor(db, clock, app_settings).ingest(fx, source(db, "SIM_FIXTURES"))
    assert retry.outcome == IngestionOutcome.STORED and n(db, EventStateFact) == 20


def test_provider_unavailable_is_recorded_without_substitute_data(db, clock, app_settings, sim):
    down = SimOddsProvider(sim, Disturbances(status=ProviderStatus.DOWN))
    rep = ingestor(db, clock, app_settings).ingest(down, source(db, "SIM_ODDS"))
    assert rep.outcome == IngestionOutcome.PROVIDER_UNAVAILABLE
    assert n(db, OddsQuoteFact) == 0
    assert n(db, IngestionRun, IngestionRun.provider_status == ProviderStatus.DOWN) == 1


def test_provider_exception_is_treated_as_unavailable(db, clock, app_settings, sim):
    class Broken(SimOddsProvider):
        def fetch(self, now):
            raise TimeoutError("timeout")

    rep = ingestor(db, clock, app_settings).ingest(Broken(sim), source(db, "SIM_ODDS"))
    assert rep.outcome == IngestionOutcome.PROVIDER_UNAVAILABLE and n(db, OddsQuoteFact) == 0


def test_quarantine_clock_skew_and_missing_observed(db, clock, app_settings, sim):
    disturb = Disturbances(use_aliases=True, unknown_team_event=True, clock_skew_quotes=3,
                           missing_observed_quotes=2, unknown_bookmaker=True)
    fx = ingestor(db, clock, app_settings).ingest(SimFixturesProvider(sim, disturb), source(db, "SIM_FIXTURES"))
    odds = ingestor(db, clock, app_settings).ingest(SimOddsProvider(sim, disturb), source(db, "SIM_ODDS"))
    assert fx.stored == 20 and fx.quarantined == 1  # alias risolti; squadra sconosciuta in quarantena
    assert odds.outcome == IngestionOutcome.STORED and odds.quarantined == 20 * 3  # bookmaker sconosciuto
    with db.session() as s:
        codes = sorted(s.scalars(select(QuarantineItem.reason_code).distinct()))
        assert codes == ["BOOKMAKER_UNKNOWN", "TEAM_UNRESOLVED"]
        quotes = s.scalars(select(OddsQuoteFact)).all()
        assert sum(QualityFlag.CLOCK_SKEW in q.quality_flags for q in quotes) == 3
        missing = [q for q in quotes if q.observed_at_status == ValueStatus.MISSING]
        assert len(missing) == 2 and all(q.observed_at is None for q in missing)
        assert all(q.data_nature == DataNature.SIMULATED and q.simulation_run_id is not None for q in quotes)
        assert all(q.fetched_at <= q.available_at for q in quotes)
        assert len({q.available_at for q in quotes}) == 1  # un solo istante per batch


def test_end_to_end_cycles_under_lease(db, clock, app_settings, sim):
    lease = Lease(db.engine, "main-cycle", ttl_s=60, time_source=ManualTimeSource(clock))
    sources = {c: source(db, c) for c in ("SIM_FIXTURES", "SIM_ODDS")}
    providers = [SimFixturesProvider(sim), SimOddsProvider(sim)]

    def ingestion(ctx):
        return [Ingestor(ctx.transaction, clock, app_settings, cycle_id=ctx.cycle_id,
                         fencing_token=ctx.token).ingest(p, sources[p.code]) for p in providers]

    runner = CycleRunner(db.engine, db.sf, lease, clock)
    outcomes = []
    for _ in range(3):
        outcomes.append(runner.run({"ingestion": ingestion}))
        clock.advance(300)
    assert [o.status for o in outcomes] == [CycleStatus.COMPLETED] * 3
    assert [o.token for o in outcomes] == [1, 2, 3]
    for o in outcomes:
        assert [r.outcome for r in o.results["ingestion"]] == [IngestionOutcome.STORED] * 2
    with db.session() as s:
        runs = s.scalars(select(IngestionRun)).all()
        assert all(r.cycle_id is not None and r.fencing_token is not None for r in runs)
        assert run_audit(s).ok
        repo = PointInTimeRepository(s)
        assert len(repo.odds(T0 + timedelta(seconds=1))) == len(repo.odds(T0))  # nulla tra un ciclo e l'altro
        assert len(repo.event_states(T0 + timedelta(minutes=11))) == 20  # una versione per evento
