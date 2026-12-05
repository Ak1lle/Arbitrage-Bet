"""Commissioni (ADR-012, M6; matrice riga 11): basi, aliquote BACK ≠ LAY, A4/E3, stake_fee_on_void,
schedule incompleta ⇒ FEES UNKNOWN, min_fee nel ricalcolo."""

from __future__ import annotations

from fractions import Fraction as F

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.model import op_fee_coef, scenario_profits
from football_quant.fees.schedule import NO_FEE, FeeSpec, fees_check
from football_quant.markets.scenarios import Outcome
from tests.f1_engine_helpers import MAIN, bk, e1_input, leg, qv, sa


def test_bases_coefficients():
    win = leg("HOME", "BACK", "2.10", fee=FeeSpec.from_values("WINNINGS_PER_BET", "0.05", None, "0"))
    assert op_fee_coef(win, Outcome.WIN) == F("0.055") and op_fee_coef(win, Outcome.LOSS) == 0
    charged = leg("HOME", "BACK", "2.10", fee=FeeSpec.from_values("STAKE", "0.02", "CHARGED", "0"))
    refunded = leg("HOME", "BACK", "2.10", fee=FeeSpec.from_values("STAKE", "0.02", "REFUNDED", "0"))
    assert op_fee_coef(charged, Outcome.VOID) == F("0.02") and op_fee_coef(refunded, Outcome.VOID) == 0
    assert op_fee_coef(charged, Outcome.LOSS) == F("0.02")
    assert op_fee_coef(leg("HOME", "BACK", "2.10"), Outcome.WIN) == 0


def test_a4_market_vs_per_bet():
    ex = FeeSpec.from_values("NET_MARKET_WINNINGS", "0.05", None, "0")
    pb = FeeSpec.from_values("WINNINGS_PER_BET", "0.05", None, "0")
    st = [F(48), F(28), F(24)]
    mkt = {p.scenario: (p.fee_mkt, p.net) for p in scenario_profits(sa("2.10", "3.70", "4.50", (NO_FEE, ex, ex),
                                                                        (None, "G", "G")), st, MAIN)}
    bet = {p.scenario: (p.fee_op, p.net) for p in scenario_profits(sa("2.10", "3.70", "4.50", (NO_FEE, pb, pb)), st, MAIN)}
    assert mkt == {"H": (0, F("0.80")), "D": (F("2.58"), F("1.02")), "A": (F("2.80"), F("5.20"))}
    assert bet == {"H": (0, F("0.80")), "D": (F("3.78"), F("-0.18")), "A": (F("4.20"), F("3.80"))}


def test_back_and_lay_rates_differ():
    ex_back = {"code": "EXB", "basis": "NET_MARKET_WINNINGS", "rate": "0.02", "stake_fee_on_void": None, "min_fee": "0"}
    ex_lay = {"code": "EXL", "basis": "NET_MARKET_WINNINGS", "rate": "0.07", "stake_fee_on_void": None, "min_fee": "0"}
    bks = [bk("SIM_A"), bk("SIM_EX", "EXCHANGE", fee_back=ex_back, fee_lay=ex_lay)]
    e = evaluate(e1_input(bookmakers=bks, legs=[qv(1, "SIM_A", "HOME", "BACK", "2.30"),
                                                 qv(2, "SIM_EX", "HOME", "LAY", "2.10", liquidity="1000")]))
    assert e is not None and [leg["fee_schedule"] for leg in e.legs] == ["SIM_FEE_NONE", "EXL"]


def test_incomplete_or_missing_schedule_is_unknown():
    assert fees_check([None])[0] == "UNKNOWN"
    assert fees_check([FeeSpec.from_values("STAKE", "0.02", None, "0")])[0] == "UNKNOWN"  # manca stake_fee_on_void
    assert fees_check([FeeSpec(None, None, None, None)])[0] == "UNKNOWN"
    bks = [bk("SIM_A", fee_back=None), bk("SIM_B"), bk("SIM_C")]
    e = evaluate(e1_input(bookmakers=bks))
    assert e.payload["checks"]["FEES"][0] == "UNKNOWN" and e.arb_class == "THEORETICAL_ARB"
    assert e.class_reason == "CHECK_UNKNOWN" and e.net_positive is None


def test_min_fee_applied_in_exact_recalculation():
    f = FeeSpec.from_values("WINNINGS_PER_BET", "0.01", None, "5")
    p = scenario_profits([leg("HOME", "BACK", "2.00", fee=f)], [F(10)], [("H", "MAIN")])[0]
    assert p.fee_op == 5 and p.min_fee_applied
