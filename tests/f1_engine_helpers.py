"""Costruttori di gambe per i test del motore F1 (nessun database)."""

from __future__ import annotations

from fractions import Fraction

from football_quant.arbitrage.model import Leg
from football_quant.fees.schedule import NO_FEE, FeeSpec
from football_quant.markets.scenarios import MAIN_SCENARIOS, main_outcome

EX5 = FeeSpec.from_values("NET_MARKET_WINNINGS", "0.05", None, "0", "EX5")
PB5 = FeeSpec.from_values("WINNINGS_PER_BET", "0.05", None, "0", "PB5")
MAIN = [(w, "MAIN") for w in MAIN_SCENARIOS]


def leg(sel: str, side: str, odds: str, bk: str = "B", uid: int = 1, fee: FeeSpec = NO_FEE,
        group: str | None = None) -> Leg:
    return Leg(sel, side, Fraction(odds) if not isinstance(odds, Fraction) else odds, bk, uid, fee, group,
               {w: main_outcome(sel, w) for w in MAIN_SCENARIOS})


def sa(o1: str, ox: str, o2: str, fees=(NO_FEE, NO_FEE, NO_FEE), groups=(None, None, None)) -> list[Leg]:
    return [leg("HOME", "BACK", o1, "BK1", 1, fees[0], groups[0]), leg("DRAW", "BACK", ox, "BK2", 2, fees[1], groups[1]),
            leg("AWAY", "BACK", o2, "BK3", 3, fees[2], groups[2])]


def sb(ob: str, ol: str, fee: FeeSpec = EX5, sel: str = "HOME") -> list[Leg]:
    return [leg(sel, "BACK", ob, "BK1", 1), leg(sel, "LAY", ol, "EXC", 2, fee, "EXC|ev|1X2|FT")]


# ------------------------------------------------------------------ input di valutazione (senza DB)
from datetime import UTC, datetime, timedelta  # noqa: E402
from decimal import Decimal  # noqa: E402

from football_quant.arbitrage.config import Thresholds  # noqa: E402
from football_quant.arbitrage.inputs import BookmakerConfig, CombinationInput, EventView, QuoteView  # noqa: E402

AT = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
SIM_RULESET = {"code": "SIM_RS_STD", "verification_status": "SIMULATION", "period": "FT_REGULAR",
               "extra_time_included": False, "postponement_rule": "VOID", "postponement_deadline_hours": 48,
               "abandonment_rule": "VOID", "abandonment_threshold_minutes": 90, "push_rule": "NOT_APPLICABLE"}
FEE_NONE = {"code": "SIM_FEE_NONE", "basis": "NONE", "rate": "0", "stake_fee_on_void": None, "min_fee": "0"}
FEE_EX5 = {"code": "SIM_FEE_EX5", "basis": "NET_MARKET_WINNINGS", "rate": "0.05", "stake_fee_on_void": None,
           "min_fee": "0"}


def cap(value: str | None, denomination: str = "SIM_UNITS") -> dict:
    if value is None:
        return {"value": None, "denomination": None, "status": "UNKNOWN", "source": "test: sconosciuto"}
    return {"value": value, "denomination": denomination, "status": "KNOWN", "source": "test: profilo simulato"}


def bk(code: str, kind: str = "BOOKMAKER", *, step: str | None = "0.01", min_stake: str | None = "0.01",
       max_stake: str | None = None, fee_back: dict | None = FEE_NONE, fee_lay: dict | None = None,
       ruleset: dict | None = SIM_RULESET, role: str = "PLAYABLE", operational: str = "AVAILABLE",
       license_status: str = "SIMULATED_ACTIVE", regime: str = "SIMULATION", nature: str = "SIMULATED") -> BookmakerConfig:
    return BookmakerConfig(code=code, kind=kind, nature=nature, role=role, license_regime=regime,
                           license_status=license_status, operational=operational, ruleset=ruleset,
                           fees={"BACK": fee_back, "LAY": fee_lay if kind == "EXCHANGE" else None},
                           capacity={"STAKE_STEP": cap(step), "MIN_STAKE": cap(min_stake),
                                     "MAX_STAKE": cap(max_stake) if max_stake else None})


def qv(uid: int, bookmaker: str, selection: str, side: str, odds: str, *, at: datetime = AT, age_s: int = 5,
       availability: str = "OPEN", liquidity: str | None = None, flags: tuple = (), observed: bool = True,
       event_id: int = 1, nature: str = "SIMULATED", max_stake: str | None = None) -> QuoteView:
    obs = at - timedelta(seconds=age_s)
    return QuoteView(uid, event_id, bookmaker, "MATCH_1X2", "FT_REGULAR", selection, side, Decimal(odds), availability,
                     obs if observed else None, "PRESENT" if observed else "MISSING", obs, obs, flags, nature,
                     None if max_stake is None else Decimal(max_stake), "KNOWN" if max_stake else "UNKNOWN",
                     None if liquidity is None else Decimal(liquidity),
                     "PRESENT" if liquidity is not None else "UNAVAILABLE")


def event(at: datetime = AT, *, kickoff_in_s: int = 3600, phase: str = "SCHEDULED", uid: int | None = 100) -> EventView:
    return EventView(1, uid, at + timedelta(seconds=kickoff_in_s), phase, "SIMULATED", at - timedelta(seconds=30))


def combo(legs, bookmakers, *, at: datetime = AT, ev: EventView | None = None, open_instance: bool = False,
          consensus=(), jump_refs=(), missing=(), thresholds: Thresholds | None = None,
          unit_values: dict | None = None) -> CombinationInput:
    return CombinationInput(at, ev or event(at), "MATCH_1X2", "FT_REGULAR", tuple(legs),
                            {b.code: b for b in bookmakers}, thresholds or Thresholds(), unit_values or {},
                            tuple(consensus), tuple(jump_refs), open_instance, tuple(missing))


def e1_input(**kw) -> CombinationInput:
    bks = kw.pop("bookmakers", None) or [bk("SIM_A", step="1", min_stake="1"), bk("SIM_B", step="1", min_stake="1"),
                                         bk("SIM_C", step="1", min_stake="1")]
    legs = kw.pop("legs", None) or [qv(1, "SIM_A", "HOME", "BACK", "2.10"), qv(2, "SIM_B", "DRAW", "BACK", "3.60"),
                                    qv(3, "SIM_C", "AWAY", "BACK", "4.20")]
    return combo(legs, bks, **kw)
