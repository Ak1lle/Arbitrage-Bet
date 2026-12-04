"""Helper per inserire fatti di test con provenienza completa."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from football_quant.core.decimal import canonical_decimal
from football_quant.core.enums import (
    ApprovalStatus,
    AvailabilityBasis,
    BookmakerKind,
    CompetitionKind,
    DataNature,
    EventPhase,
    IngestionOutcome,
    KnownStatus,
    MarketType,
    Period,
    ProviderStatus,
    QuoteAvailability,
    Side,
    SourceKind,
    TimePrecision,
    ValueStatus,
)
from football_quant.db.models import (
    Bookmaker,
    Competition,
    Event,
    EventStateFact,
    IngestionRun,
    OddsQuoteFact,
    ResultFact,
    SimulationRun,
    Source,
    Team,
)
from football_quant.lineage.facts import add_fact


@dataclass
class World:
    source_id: int
    real_source_id: int
    sim_run_id: int
    run_id: int
    real_run_id: int
    competition_id: int
    team_ids: list[int]
    bookmaker_ids: list[int]


def make_world(s: Session, now: datetime) -> World:
    src = Source(code="TEST_SIM", kind=SourceKind.SIMULATED, approval_status=ApprovalStatus.APPROVED, approved_at=now)
    real = Source(code="TEST_REAL", kind=SourceKind.REAL, approval_status=ApprovalStatus.PROPOSED)
    s.add_all([src, real])
    s.flush()
    sim = SimulationRun(seed=1, base_time=now, generator_version="test", created_at=now)
    s.add(sim)
    s.flush()
    runs = []
    for source_id, sim_id in ((src.id, sim.id), (real.id, None)):
        r = IngestionRun(source_id=source_id, simulation_run_id=sim_id, request_fingerprint=f"fp-{source_id}",
                         response_hash=f"h-{source_id}", started_at=now, fetched_at=now,
                         provider_status=ProviderStatus.OK, outcome=IngestionOutcome.STORED)
        s.add(r)
        s.flush()
        runs.append(r.id)
    comp = Competition(code="TST", name="Test League", country="IT", kind=CompetitionKind.LEAGUE, aliases=[])
    s.add(comp)
    s.flush()
    teams = [Team(code=f"T{i}", canonical_name=f"Team {i}", country="IT") for i in range(4)]
    s.add_all(teams)
    bks = [Bookmaker(code=f"BK{i}", name=f"BK{i}", kind=BookmakerKind.BOOKMAKER, stake_step_status=KnownStatus.UNKNOWN,
                     min_stake_status=KnownStatus.UNKNOWN) for i in range(3)]
    s.add_all(bks)
    s.flush()
    return World(src.id, real.id, sim.id, runs[0], runs[1], comp.id, [t.id for t in teams], [b.id for b in bks])


def make_event(s: Session, w: World, now: datetime, home: int = 0, away: int = 1) -> int:
    ev = Event(competition_id=w.competition_id, home_team_id=w.team_ids[home], away_team_id=w.team_ids[away],
               created_at=now, created_by_source_id=w.source_id)
    s.add(ev)
    s.flush()
    return ev.id


def provenance(w: World, *, available_at: datetime, fetched_at: datetime | None = None,
               observed_at: datetime | None = None, nature: DataNature = DataNature.SIMULATED,
               precision: TimePrecision = TimePrecision.EXACT, basis: AvailabilityBasis = AvailabilityBasis.RECORDED,
               flags: list[str] | None = None) -> dict:
    fetched = fetched_at or available_at
    observed = observed_at if observed_at is not None else fetched - timedelta(seconds=1)
    return dict(
        data_nature=nature,
        source_id=w.real_source_id if nature == DataNature.REAL else w.source_id,
        ingestion_run_id=w.real_run_id if nature == DataNature.REAL else w.run_id,
        simulation_run_id=w.sim_run_id if nature == DataNature.SIMULATED else None,
        observed_at=observed, observed_at_status=ValueStatus.PRESENT, time_precision=precision,
        fetched_at=fetched, available_at=available_at, availability_basis=basis, quality_flags=flags or [],
    )


def add_quote(s: Session, w: World, event_id: int, *, odds: str, available_at: datetime, bookmaker: int = 0,
              selection: str = "HOME", side: Side = Side.BACK, nature: DataNature = DataNature.SIMULATED,
              **prov) -> OddsQuoteFact:
    q = OddsQuoteFact(event_id=event_id, bookmaker_id=w.bookmaker_ids[bookmaker], market=MarketType.MATCH_1X2,
                      period=Period.FT_REGULAR, line=None, line_status=ValueStatus.NOT_APPLICABLE, line_key="-",
                      selection=selection, side=side, odds=Decimal(odds), availability=QuoteAvailability.OPEN,
                      max_stake=None, limit_status=KnownStatus.UNKNOWN, liquidity=None,
                      liquidity_status=ValueStatus.UNAVAILABLE,
                      **provenance(w, available_at=available_at, nature=nature, **prov))
    return add_fact(s, q, created_at=available_at)


def add_state(s: Session, w: World, event_id: int, *, kickoff: datetime, available_at: datetime,
              phase: EventPhase = EventPhase.SCHEDULED, **prov) -> EventStateFact:
    f = EventStateFact(event_id=event_id, kickoff_at=kickoff, phase=phase, minute=None,
                       minute_status=ValueStatus.NOT_APPLICABLE, score_home=None, score_away=None,
                       score_status=ValueStatus.NOT_APPLICABLE, **provenance(w, available_at=available_at, **prov))
    return add_fact(s, f, created_at=available_at)


def add_result(s: Session, w: World, event_id: int, *, home: int, away: int, available_at: datetime,
               **prov) -> ResultFact:
    from football_quant.core.enums import ResultStatus

    f = ResultFact(event_id=event_id, period=Period.FT_REGULAR, score_home=home, score_away=away,
                   status=ResultStatus.OFFICIAL, **provenance(w, available_at=available_at, **prov))
    return add_fact(s, f, created_at=available_at)


def dec(x: str) -> str:
    return canonical_decimal(Decimal(x))
