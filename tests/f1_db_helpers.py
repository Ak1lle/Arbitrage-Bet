"""Helper per i test F1 con database: bookmaker simulati con profilo dichiarato, quote, fase decisionale.

I profili qui definiti sono **dati di test** (marcati come tali): quelli con passo o minimo UNKNOWN
esistono solo per i casi E7u.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from football_quant.arbitrage.phase import PhaseReport, decide
from football_quant.arbitrage.profile import SimBookmakerProfile, seed_f1_sim_profile
from football_quant.core.enums import (
    BookmakerKind,
    DataNature,
    EventPhase,
    FeeBasis,
    KnownStatus,
    MarketType,
    Period,
    QuoteAvailability,
    Side,
    ValueStatus,
)
from football_quant.db.models import ArbEvaluation, Bookmaker, OddsQuoteFact
from football_quant.lineage.facts import add_fact
from tests.helpers import World, add_state, make_event, make_world, provenance

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
NONE_FEE = (FeeBasis.NONE.value, "0")
EX5 = (FeeBasis.NET_MARKET_WINNINGS.value, "0.05")


def prof(code: str, kind: str = BookmakerKind.BOOKMAKER.value, *, step: str | None = "1", min_stake: str | None = "1",
         max_stake: str | None = None, fee_back=NONE_FEE, fee_lay=None) -> SimBookmakerProfile:
    if kind == BookmakerKind.EXCHANGE.value and fee_lay is None:
        fee_lay = EX5
    return SimBookmakerProfile(code, f"test {code}", kind, step, min_stake, max_stake, fee_back, fee_lay)


@dataclass
class F1World:
    w: World
    bk: dict[str, int] = field(default_factory=dict)
    events: dict[str, int] = field(default_factory=dict)


def setup_world(s: Session, profiles: list[SimBookmakerProfile], *, at: datetime = T0) -> F1World:
    w = make_world(s, at - timedelta(hours=1))
    seed_f1_sim_profile(s, at - timedelta(hours=1), profiles)
    fw = F1World(w)
    for b in s.scalars(select(Bookmaker)):
        fw.bk[b.code] = b.id
    return fw


def new_event(s: Session, fw: F1World, name: str = "E", *, kickoff: datetime | None = None, at: datetime = T0,
              phase: EventPhase = EventPhase.SCHEDULED, home: int = 0, away: int = 1) -> int:
    ev = make_event(s, fw.w, at - timedelta(hours=1), home, away)
    add_state(s, fw.w, ev, kickoff=kickoff or at + timedelta(hours=2), available_at=at - timedelta(minutes=30),
              phase=phase)
    fw.events[name] = ev
    return ev


def quote(s: Session, fw: F1World, event_id: int, bookmaker: str, selection: str, odds: str, *,
          side: Side = Side.BACK, available_at: datetime | None = None, age_s: int = 5, at: datetime = T0,
          availability: QuoteAvailability = QuoteAvailability.OPEN, liquidity: str | None = None,
          max_stake: str | None = None, observed: bool = True, flags: list[str] | None = None,
          nature: DataNature = DataNature.SIMULATED, market: MarketType = MarketType.MATCH_1X2) -> OddsQuoteFact:
    avail = available_at or (at - timedelta(seconds=age_s))
    obs = avail - timedelta(seconds=1)
    prov = provenance(fw.w, available_at=avail, fetched_at=avail, observed_at=obs, nature=nature, flags=flags)
    if not observed:
        prov.update(observed_at=None, observed_at_status=ValueStatus.MISSING)
    q = OddsQuoteFact(event_id=event_id, bookmaker_id=fw.bk[bookmaker], market=market,
                      period=Period.FT_REGULAR, line=None, line_status=ValueStatus.NOT_APPLICABLE, line_key="-",
                      selection=selection, side=side, odds=Decimal(odds), availability=availability,
                      max_stake=None if max_stake is None else Decimal(max_stake),
                      limit_status=KnownStatus.KNOWN if max_stake else KnownStatus.UNKNOWN,
                      liquidity=None if liquidity is None else Decimal(liquidity),
                      liquidity_status=ValueStatus.PRESENT if liquidity is not None else ValueStatus.UNAVAILABLE,
                      **prov)
    return add_fact(s, q, created_at=avail)


def sa_quotes(s, fw, ev, odds=("2.10", "3.60", "4.20"), bks=("SIM_A", "SIM_B", "SIM_C"), **kw) -> list[OddsQuoteFact]:
    return [quote(s, fw, ev, b, sel, o, **kw) for b, sel, o in zip(bks, ("HOME", "DRAW", "AWAY"), odds, strict=True)]


E1_PROFILES = [prof("SIM_A"), prof("SIM_B"), prof("SIM_C")]


def run(db, at: datetime = T0, **kw) -> PhaseReport:
    with db.sf() as s, s.begin():
        return decide(s, at, **kw)


def evaluations(db) -> list[ArbEvaluation]:
    with db.sf() as s:
        rows = list(s.scalars(select(ArbEvaluation).order_by(ArbEvaluation.id)))
        s.expunge_all()
        return rows


def count(db, model) -> int:
    with db.sf() as s:
        return s.scalar(select(func.count()).select_from(model))


# ---------------------------------------------------------------- modifiche versionate della configurazione
from football_quant.arbitrage.profile import PROFILE_SOURCE, SIM_F1_RULESET  # noqa: E402
from football_quant.core.enums import RulesetVerification  # noqa: E402
from football_quant.db.models import (  # noqa: E402
    BookmakerOperationalNote,
    BookmakerRoleAssignment,
    FeeSchedule,
    SettlementRuleset,
)

CFG_AT = T0 - timedelta(minutes=30)


def set_ruleset(s, fw, bookmaker, *, at=CFG_AT, **overrides):
    fields = {**SIM_F1_RULESET, **overrides}
    s.add(SettlementRuleset(bookmaker_id=fw.bk[bookmaker], market=MarketType.MATCH_1X2, period=Period.FT_REGULAR,
                            source="test", valid_from=at, created_at=at, **fields))
    s.flush()


def set_role(s, fw, code, role, *, at=CFG_AT):
    s.add(BookmakerRoleAssignment(bookmaker_id=fw.bk[code], role=role, reason="test", valid_from=at, created_at=at))
    s.flush()


def set_operational(s, fw, code, availability, *, at=CFG_AT):
    s.add(BookmakerOperationalNote(bookmaker_id=fw.bk[code], availability=availability, declared_by="test",
                                   valid_from=at, created_at=at))
    s.flush()


def set_fee(s, fw, code, side, basis, rate, *, at=CFG_AT, min_fee="0"):
    s.add(FeeSchedule(bookmaker_id=fw.bk[code], code=f"T_{basis}_{rate}", side=side, market=MarketType.MATCH_1X2,
                      period=Period.FT_REGULAR, basis=basis, rate=None if rate is None else Decimal(rate),
                      stake_fee_on_void=None, min_fee=None if min_fee is None else Decimal(min_fee),
                      verification_status=RulesetVerification.SIMULATION, source=PROFILE_SOURCE,
                      valid_from=at, created_at=at))
    s.flush()


def seeded(db, profiles=None, *, events=1, **kw) -> F1World:
    with db.sf() as s, s.begin():
        fw = setup_world(s, profiles or E1_PROFILES)
        for i in range(events):
            new_event(s, fw, f"E{i}", home=2 * (i % 2), away=2 * (i % 2) + 1, **kw)
    return fw


def last_class(db) -> tuple[str, str]:
    e = evaluations(db)[-1]
    return e.arb_class, e.class_reason


def bare_bookmaker(s, fw, code, *, at=CFG_AT):
    """Bookmaker simulato giocabile **senza ruleset** (dato di test per RULESET = UNKNOWN)."""
    from football_quant.arbitrage.capacity import SIM_UNITS
    from football_quant.core.enums import BookmakerRole, CapacityKind, LicenseRegime, LicenseStatus
    from football_quant.db.models import BookmakerCapacity, BookmakerLicense

    b = Bookmaker(code=code, name=code, kind=BookmakerKind.BOOKMAKER, stake_step_status=KnownStatus.UNKNOWN,
                  min_stake_status=KnownStatus.UNKNOWN)
    s.add(b)
    s.flush()
    fw.bk[code] = b.id
    s.add(BookmakerLicense(bookmaker_id=b.id, regime=LicenseRegime.SIMULATION, status=LicenseStatus.SIMULATED_ACTIVE,
                           source="test", valid_from=at, created_at=at))
    for kind in (CapacityKind.STAKE_STEP, CapacityKind.MIN_STAKE):
        s.add(BookmakerCapacity(bookmaker_id=b.id, kind=kind, value=Decimal(1), denomination=SIM_UNITS,
                                status=KnownStatus.KNOWN, source="test", valid_from=at, created_at=at))
    s.flush()
    set_role(s, fw, code, BookmakerRole.PLAYABLE, at=at)
    set_operational(s, fw, code, "AVAILABLE", at=at)
    set_fee(s, fw, code, "BACK", "NONE", "0", at=at)
