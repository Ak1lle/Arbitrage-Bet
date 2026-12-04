"""Ingestione di un provider in una transazione propria (FLOWS §3).

fetch → stato del provider → idempotenza (stessa risposta già salvata?) → identità → quarantena →
fatti append-only con observed_at/fetched_at → available_at timbrato immediatamente prima del
commit → commit. Un errore a metà annulla l'intera transazione: nessun fatto parziale. Il fallimento
viene poi registrato in una transazione separata.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from football_quant.core.decimal import canonical_decimal
from football_quant.core.enums import (
    AvailabilityBasis,
    DataNature,
    IngestionOutcome,
    KnownStatus,
    ProviderStatus,
    QualityFlag,
)
from football_quant.core.settings import Settings
from football_quant.core.time import Clock, require_utc
from football_quant.db.models import (
    Bookmaker,
    Competition,
    Event,
    EventExternalRef,
    EventStateFact,
    IngestionRun,
    OddsQuoteFact,
    QuarantineItem,
    ResultFact,
    SimulationRun,
    Source,
)
from football_quant.ingestion.entity_resolution import CompetitionResolver, TeamResolver
from football_quant.lineage.facts import add_fact
from football_quant.orchestration.lease import LeaseLostError
from football_quant.providers.contract import EventDTO, Provider, ProviderBatch, QuoteDTO, ResultDTO, SourceTime
from football_quant.repository.pit import as_of

TransactionFactory = Callable[[], AbstractContextManager[Session]]


@dataclass
class IngestionReport:
    source: str
    outcome: str  # STORED, DUPLICATE, FAILED, PROVIDER_UNAVAILABLE
    run_id: int | None = None
    stored: int = 0
    quarantined: int = 0
    error: str | None = None


class _Quarantine(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


class Ingestor:
    def __init__(self, transaction: TransactionFactory, clock: Clock, settings: Settings, *,
                 cycle_id: int | None = None, fencing_token: int | None = None,
                 fault_injector: Callable[[int], None] | None = None) -> None:
        self.transaction = transaction
        self.clock = clock
        self.settings = settings
        self.cycle_id = cycle_id
        self.token = fencing_token
        self.fault_injector = fault_injector  # solo test: simula un errore dopo n fatti

    # ------------------------------------------------------------------------------------
    def ingest(self, provider: Provider, source: Source) -> IngestionReport:
        started = self.clock.now()
        try:
            batch = provider.fetch(started)
        except Exception as exc:  # noqa: BLE001 - un provider che solleva è una fonte non disponibile
            batch = ProviderBatch(status=ProviderStatus.ERROR, fetched_at=self.clock.now(),
                                  request_fingerprint=Provider.fingerprint(provider.code, {"error": True}),
                                  errors=(f"{type(exc).__name__}: {exc}",))
        if not batch.usable:
            run_id = self._record_run(source, batch, started, IngestionOutcome.PROVIDER_UNAVAILABLE,
                                      "; ".join(batch.errors) or batch.status)
            return IngestionReport(provider.code, IngestionOutcome.PROVIDER_UNAVAILABLE, run_id)
        try:
            with self.transaction() as s:
                return self._store(s, provider, source, batch, started)
        except LeaseLostError:
            raise
        except IntegrityError as exc:
            if "uq_ingestion_run_stored_response" in str(exc):
                return IngestionReport(provider.code, "DUPLICATE")
            return self._failed(provider, source, batch, started, exc)
        except Exception as exc:  # noqa: BLE001
            return self._failed(provider, source, batch, started, exc)

    def _failed(self, provider, source, batch, started, exc) -> IngestionReport:
        msg = f"{type(exc).__name__}: {exc}"
        run_id = self._record_run(source, batch, started, IngestionOutcome.FAILED, msg)
        return IngestionReport(provider.code, IngestionOutcome.FAILED, run_id, error=msg)

    def _record_run(self, source: Source, batch: ProviderBatch, started: datetime, outcome: str, error: str) -> int:
        with self.transaction() as s:
            run = IngestionRun(source_id=source.id, cycle_id=self.cycle_id, fencing_token=self.token,
                               request_fingerprint=batch.request_fingerprint,
                               response_hash=batch.response_hash if batch.usable else None,
                               started_at=started, fetched_at=batch.fetched_at, committed_at=None,
                               provider_status=batch.status, outcome=outcome, error=error[:2000],
                               records_in=batch.records)
            s.add(run)
            s.flush()
            return run.id

    # ------------------------------------------------------------------------------------
    def _store(self, s: Session, provider: Provider, source: Source, batch: ProviderBatch,
               started: datetime) -> IngestionReport:
        dup = s.scalar(select(IngestionRun.id).where(
            IngestionRun.source_id == source.id, IngestionRun.request_fingerprint == batch.request_fingerprint,
            IngestionRun.response_hash == batch.response_hash, IngestionRun.outcome == IngestionOutcome.STORED))
        if dup is not None:
            return IngestionReport(provider.code, "DUPLICATE", dup)
        sim_run_id = None
        if provider.data_nature == DataNature.SIMULATED:
            if batch.simulation is None:
                raise ValueError("batch simulato senza informazioni di simulazione")
            sim_run_id = self._simulation_run(s, batch)
        run = IngestionRun(source_id=source.id, cycle_id=self.cycle_id, fencing_token=self.token,
                           simulation_run_id=sim_run_id, request_fingerprint=batch.request_fingerprint,
                           response_hash=batch.response_hash, started_at=started, fetched_at=batch.fetched_at,
                           provider_status=batch.status, outcome=IngestionOutcome.STORED, records_in=batch.records)
        s.add(run)
        s.flush()
        ctx = _BatchContext(s, self.settings, provider, source, run, sim_run_id, batch, self.clock.now())
        facts, quarantined = [], 0
        for dto in (*batch.events, *batch.quotes, *batch.results):
            try:
                if dto.data_nature != provider.data_nature:
                    raise _Quarantine("NATURE_MISMATCH", f"{dto.data_nature} da un provider {provider.data_nature}")
                facts.append(ctx.build(dto))
                s.flush()
            except _Quarantine as q:
                quarantined += 1
                s.add(QuarantineItem(ingestion_run_id=run.id, reason_code=q.code, detail=q.detail,
                                     raw=dto.model_dump(mode="json"), created_at=ctx.now))
        # available_at: istante immediatamente precedente al commit, uguale per tutto il batch.
        available_at = require_utc(self.clock.now())
        if available_at < batch.fetched_at:
            raise ValueError("orologio incoerente: available_at precedente a fetched_at")
        for i, fact in enumerate(facts, start=1):
            fact.available_at = available_at
            add_fact(s, fact, created_at=available_at)
            if self.fault_injector:
                self.fault_injector(i)
        run.records_stored, run.records_quarantined, run.committed_at = len(facts), quarantined, available_at
        s.flush()
        return IngestionReport(provider.code, IngestionOutcome.STORED, run.id, len(facts), quarantined)

    @staticmethod
    def _simulation_run(s: Session, batch: ProviderBatch) -> int:
        info = batch.simulation
        existing = s.scalar(select(SimulationRun.id).where(SimulationRun.seed == info.seed,
                                                           SimulationRun.base_time == info.base_time,
                                                           SimulationRun.generator_version == info.generator_version))
        if existing is not None:
            return existing
        sr = SimulationRun(seed=info.seed, base_time=info.base_time, generator_version=info.generator_version,
                           created_at=batch.fetched_at)
        s.add(sr)
        s.flush()
        return sr.id


class _BatchContext:
    def __init__(self, s, settings, provider, source, run, sim_run_id, batch, now) -> None:
        self.s, self.settings, self.provider, self.source = s, settings, provider, source
        self.run, self.sim_run_id, self.batch, self.now = run, sim_run_id, batch, now
        self.comp = CompetitionResolver(s)
        self.teams = TeamResolver(s, settings.fuzzy_min_ratio, settings.fuzzy_min_gap)
        self.bookmakers = {b.code: b.id for b in s.scalars(select(Bookmaker))}
        self.refs: dict[str, int] = {}

    # ------------------------------------------------------------------ provenienza
    def provenance(self, t: SourceTime) -> dict:
        flags = []
        tol = timedelta(seconds=self.settings.clock_skew_tolerance_s)
        if t.observed_at is not None and t.observed_at > self.batch.fetched_at + tol:
            flags.append(QualityFlag.CLOCK_SKEW.value)
        return dict(
            data_nature=self.provider.data_nature, source_id=self.source.id, ingestion_run_id=self.run.id,
            simulation_run_id=self.sim_run_id, observed_at=t.observed_at, observed_at_status=t.observed_at_status,
            time_precision=t.time_precision, fetched_at=self.batch.fetched_at,
            availability_basis=AvailabilityBasis.RECORDED, quality_flags=flags,
        )

    # ------------------------------------------------------------------ identità
    def _ref(self, external_id: str) -> int | None:
        if external_id in self.refs:
            return self.refs[external_id]
        eid = self.s.scalar(select(EventExternalRef.event_id).where(EventExternalRef.source_id == self.source.id,
                                                                    EventExternalRef.external_id == external_id))
        if eid is not None:
            self.refs[external_id] = eid
        return eid

    def _resolve_names(self, competition: str, home: str, away: str) -> tuple[int, int, int, float]:
        c = self.comp.resolve(competition)
        if not c.ok:
            raise _Quarantine("COMPETITION_UNRESOLVED", c.reason)
        country = self.comp.by_id[c.entity_id].country
        h = self.teams.resolve(home, self.source.code, country, self.now)
        a = self.teams.resolve(away, self.source.code, country, self.now)
        for r in (h, a):
            if not r.ok:
                raise _Quarantine("TEAM_UNRESOLVED", r.reason)
        if h.entity_id == a.entity_id:
            raise _Quarantine("TEAM_UNRESOLVED", "casa e ospite risolte nella stessa squadra")
        return c.entity_id, h.entity_id, a.entity_id, min(h.confidence, a.confidence)

    def _link(self, external_id: str, event_id: int, method: str, confidence: float) -> None:
        self.s.add(EventExternalRef(event_id=event_id, source_id=self.source.id, external_id=external_id,
                                    method=method, confidence=canonical_decimal_conf(confidence),
                                    created_at=self.now))
        self.refs[external_id] = event_id

    def _match_existing(self, comp_id: int, home_id: int, away_id: int, kickoff: datetime) -> int | None:
        candidates = self.s.scalars(select(Event.id).where(Event.competition_id == comp_id,
                                                           Event.home_team_id == home_id,
                                                           Event.away_team_id == away_id)).all()
        if not candidates:
            return None
        window = timedelta(seconds=self.settings.event_match_window_s)
        states = as_of(self.s, EventStateFact, self.now, {"event_id": candidates})
        close = [st.event_id for st in states if abs(st.kickoff_at - kickoff) <= window]
        if len(close) > 1:
            raise _Quarantine("EVENT_AMBIGUOUS", f"{len(close)} eventi compatibili")
        return close[0] if close else None

    def event_for(self, external_id: str, competition: str, home: str, away: str, kickoff: datetime,
                  *, may_create: bool) -> int:
        eid = self._ref(external_id)
        if eid is not None:
            return eid
        comp_id, home_id, away_id, conf = self._resolve_names(competition, home, away)
        eid = self._match_existing(comp_id, home_id, away_id, kickoff)
        if eid is not None:
            self._link(external_id, eid, "MATCHED", conf)
            return eid
        if not may_create:
            raise _Quarantine("EVENT_NOT_FOUND", f"nessun evento per {home} - {away} alle {kickoff.isoformat()}")
        ev = Event(competition_id=comp_id, home_team_id=home_id, away_team_id=away_id, created_at=self.now,
                   created_by_source_id=self.source.id)
        self.s.add(ev)
        self.s.flush()
        self._link(external_id, ev.id, "CREATED", conf)
        return ev.id

    # ------------------------------------------------------------------ costruzione dei fatti
    def build(self, dto):
        if isinstance(dto, EventDTO):
            eid = self.event_for(dto.external_id, dto.competition, dto.home, dto.away, dto.kickoff_at,
                                 may_create=self.provider.creates_events)
            return EventStateFact(event_id=eid, kickoff_at=dto.kickoff_at, phase=dto.phase, minute=dto.minute,
                                  minute_status=dto.minute_status, score_home=dto.score_home,
                                  score_away=dto.score_away, score_status=dto.score_status,
                                  **self.provenance(dto.time))
        if isinstance(dto, QuoteDTO):
            eid = self.event_for(dto.event_external_id, dto.competition, dto.home, dto.away, dto.kickoff_at,
                                 may_create=False)
            bk = self.bookmakers.get(dto.bookmaker_code)
            if bk is None:
                raise _Quarantine("BOOKMAKER_UNKNOWN", f"bookmaker {dto.bookmaker_code!r} non registrato")
            return OddsQuoteFact(
                event_id=eid, bookmaker_id=bk, market=dto.market, period=dto.period, line=dto.line,
                line_status=dto.line_status, line_key=canonical_decimal(dto.line) if dto.line is not None else "-",
                selection=dto.selection, side=dto.side, odds=dto.odds, availability=dto.availability,
                max_stake=dto.max_stake,
                limit_status=KnownStatus.KNOWN if dto.max_stake is not None else KnownStatus.UNKNOWN,
                liquidity=dto.liquidity, liquidity_status=dto.liquidity_status, **self.provenance(dto.time))
        if isinstance(dto, ResultDTO):
            eid = self._ref(dto.event_external_id)
            if eid is None:
                raise _Quarantine("EVENT_NOT_FOUND", f"risultato per evento sconosciuto {dto.event_external_id}")
            return ResultFact(event_id=eid, period=dto.period, score_home=dto.score_home,
                              score_away=dto.score_away, status=dto.status, **self.provenance(dto.time))
        raise TypeError(type(dto).__name__)


def canonical_decimal_conf(confidence: float):
    from decimal import Decimal

    return Decimal(str(round(confidence, 4)))


def plain_transaction(session_factory) -> TransactionFactory:
    """Transazione senza lease: solo per strumenti e test fuori dal ciclo."""
    from contextlib import contextmanager

    @contextmanager
    def _tx():
        with session_factory() as s, s.begin():
            yield s

    return _tx


def competition_by_code(s: Session, code: str) -> Competition | None:
    return s.scalar(select(Competition).where(Competition.code == code))
