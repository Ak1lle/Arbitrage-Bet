"""Esempi E1–E11 ed E7u di F1_PLAN §2 (rev. 3) e A1–A4 di ARCHITECTURE Appendice A, riprodotti
esattamente in razionali (AC-F1-02, AC-F1-22, AC-F1-28; matrice riga 1)."""

from __future__ import annotations

from fractions import Fraction as F

import pytest

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.exact import dec_text
from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.model import capital, scenario_profits
from football_quant.arbitrage.rounding import round_stakes
from football_quant.arbitrage.simple import solve_simple
from tests.f1_engine_helpers import EX5, MAIN, NO_FEE, PB5, bk, e1_input, sa, sb

P1 = (F(1), F(1))
P001 = (F(1, 100), F(1, 100))
T = F(100)


def rounded(legs, profile, mins=None):
    sol = solve_general(legs)
    step, mn = profile
    return sol, round_stakes(legs, list(sol.stakes), [step] * len(legs), mins or [mn] * len(legs), MAIN)


def table(r):
    return {tuple(dec_text(s) for s in c.stakes): (c.capital, c.p_min, c.exclusions) for c in r.candidates}


def test_e1_all_back_no_fees():
    legs = sa("2.10", "3.60", "4.20")
    sol, r = rounded(legs, P1)
    assert sol.t == F(4, 5) and sol.stakes == (48, 28, 24)
    assert solve_simple(legs).t_net == F(4, 5) and solve_simple(legs).stakes == (48, 28, 24)
    assert len(r.candidates) == 1 and r.best.capital == 100 and r.best.p_min == F(4, 5)
    assert all(p.net == F(4, 5) for p in r.best.profits)


def test_e2_gross_positive_net_negative():
    legs = sa("2.10", "3.60", "4.20", (NO_FEE, EX5, NO_FEE), (None, "EX", None))
    assert solve_general(legs, with_fees=False).t == F(4, 5)
    sol, r = rounded(legs, P001)
    assert sol.t == F(-120, 487)
    assert [round(float(s), 6) for s in sol.stakes] == [47.501711, 28.747433, 23.750856]
    d = next(p for p in scenario_profits(legs, list(sol.stakes), MAIN) if p.scenario == "D")
    assert (round(float(d.gross), 6), round(float(d.fee_mkt), 6), d.net) == (3.490760, 3.737166, F(-120, 487))
    assert solve_simple(legs).t_net == F(-120, 487)  # quota effettiva 3,47
    legs_b = sa("2.10", "3.60", "4.20", (NO_FEE, PB5, NO_FEE))
    assert solve_general(legs_b).t == F(-120, 487)  # E2b: stessa cosa con base per puntata
    assert len(r.candidates) == 8 and sum("CAPITAL_EXCEEDED" in c.exclusions for c in r.candidates) == 4
    assert r.best.stakes == (F("47.50"), F("28.75"), F("23.75")) and r.best.capital == 100
    assert r.best.p_min == F(-1, 4)


def test_e3_commission_base_market_vs_per_bet():
    fixed = [F(48), F(28), F(24)]
    net_mkt = sa("2.10", "3.70", "4.50", (NO_FEE, EX5, EX5), (None, "EX", "EX"))
    per_bet = sa("2.10", "3.70", "4.50", (NO_FEE, PB5, PB5))
    assert min(p.net for p in scenario_profits(net_mkt, fixed, MAIN)) == F("0.80")
    assert min(p.net for p in scenario_profits(per_bet, fixed, MAIN)) == F("-0.18")
    assert solve_general(net_mkt, with_fees=False).t == F(3650, 1129)
    sol, r = rounded(net_mkt, P001)
    assert sol.t == F(25210, 13379)
    assert [round(float(s), 6) for s in sol.stakes] == [48.516332, 28.253233, 23.230436]
    assert r.best.stakes == (F("48.51"), F("28.25"), F("23.23")) and r.best.p_min == F(1881, 1000)
    assert r.best.capital == F("99.99") and sum("CAPITAL_EXCEEDED" in c.exclusions for c in r.candidates) == 4
    sol_b, r_b = rounded(per_bet, P001)
    assert round(float(sol_b.t), 6) == 1.223872
    assert [round(float(s), 6) for s in sol_b.stakes] == [48.201844, 28.393793, 23.404363]
    assert r_b.best.stakes == (F("48.20"), F("28.39"), F("23.40")) and r_b.best.p_min == F(243, 200)
    assert r_b.best.capital == F("99.99")
    excluded = table(r_b)[("48.21", "28.4", "23.41")]
    assert excluded[0] == F("100.02") and "CAPITAL_EXCEEDED" in excluded[2] and excluded[1] == F("1.221")


def test_e4_back_lay_liability_and_capital_cap():
    legs = sb("2.20", "2.10")
    sol, r = rounded(legs, P001)
    assert sol.t == F(400, 447)
    s_back, s_lay = sol.stakes
    assert round(float(s_back), 6) == 45.861298 and round(float(s_lay), 6) == 49.217002
    assert round(float(s_lay * F("1.10")), 6) == 54.138702 and capital(legs, list(sol.stakes)) == T
    # identità LAY ↔ BACK complementare, quota effettiva 1 + 0,95/1,10
    eff = 1 + F("0.95") / F("1.10")
    assert round(float(eff), 6) == 1.863636
    s = 1 / F("2.20") + 1 / eff
    assert round(float(1 / s - 1), 6) == round(float(sol.t / T), 6) == 0.008949
    tab = table(r)
    assert tab[("45.86", "49.21")][:2] == (F(99991, 1000), F(1779, 2000)) and tab[("45.86", "49.21")][2] == ()
    for st, k in ((("45.86", "49.22"), "100.002"), (("45.87", "49.21"), "100.001"), (("45.87", "49.22"), "100.012")):
        assert tab[st][0] == F(k) and tab[st][2] == ("CAPITAL_EXCEEDED",)
    assert r.best.stakes == (F("45.86"), F("49.21")) and r.best.capital == F(99991, 1000)
    assert r.best.p_min == F(1779, 2000)


def test_e5_capital_cap_cancels_theoretical_arbitrage():
    legs = sa("2.05", "3.70", "4.30")
    sol, r = rounded(legs, P1)
    assert sol.t == F(3055, 3231)
    tab = table(r)
    assert tab[("49", "27", "23")] == (99, F("-0.1"), ())
    assert tab[("50", "28", "24")] == (102, F("0.5"), ("CAPITAL_EXCEEDED",))
    assert sum(1 for v in tab.values() if v[2]) == 4
    assert r.best.stakes == (49, 27, 23) and r.best.p_min == F(-1, 10)
    assert r.checks["NET_PROFIT"][0] == "FAIL"


def test_e6_rounding_cancels_arbitrage_within_capital():
    legs = sa("2.00", "3.60", "4.55")
    assert solve_general(legs, with_fees=False).t == F(200, 817)
    sol, r = rounded(legs, P1)
    assert sol.t == F(200, 817)
    assert r.best.stakes == (50, 28, 22) and r.best.p_min == 0 and r.best.capital == 100
    assert r.checks["NET_PROFIT"][0] == "FAIL"


def test_e7_min_stake():
    legs = sa("2.10", "3.60", "4.20")
    _, r = rounded(legs, P1, mins=[F(1), F(1), F(25)])
    assert len(r.candidates) == 1 and r.candidates[0].exclusions == ("BELOW_MIN_STAKE",)
    assert r.best is None and r.checks["MIN_STAKE"][0] == "FAIL" and r.checks["NET_PROFIT"][0] == "FAIL"


def test_e7u_unknown_step_and_unknown_min():
    a = evaluate(e1_input(bookmakers=[bk("SIM_A", step="1", min_stake="1"), bk("SIM_B", step=None, min_stake="1"),
                                      bk("SIM_C", step="1", min_stake="1")]))
    assert a.payload["checks"]["ROUNDING"][0] == "UNKNOWN" and a.payload["checks"]["NET_PROFIT"][0] == "UNKNOWN"
    assert a.payload["rounding"]["status"] == "STEP_UNKNOWN" and a.payload["rounding"]["candidates"] == []
    assert (a.arb_class, a.class_reason) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")
    b = evaluate(e1_input(bookmakers=[bk("SIM_A", step="1", min_stake="1"), bk("SIM_B", step="1", min_stake=None),
                                      bk("SIM_C", step="1", min_stake="1")]))
    assert b.net_min_profit == "0.8" and b.capital_units == "100"
    assert b.payload["checks"]["MIN_STAKE"][0] == "UNKNOWN"
    assert (b.arb_class, b.class_reason) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")


def test_e8_back_lay_net_negative():
    legs = sb("2.20", "2.16")
    assert solve_general(legs, with_fees=False).t == F(500, 589)
    sol, r = rounded(legs, P001)
    assert sol.t == F(-1000, 2331)
    assert round(float(sol.stakes[1] * F("1.16")), 6) == 54.740455
    assert sum("CAPITAL_EXCEEDED" in c.exclusions for c in r.candidates) == 3
    assert r.best.stakes == (F("45.25"), F("47.19")) and r.best.capital == F("99.9904")
    assert r.best.p_min == F("-0.4404")


def test_e9_identical_odds_degenerate():
    legs = sa("3.00", "3.00", "3.00")
    assert solve_simple(legs).s == 1 and solve_general(legs, with_fees=False).t == 0
    _, r = rounded(legs, P001)
    assert r.best.p_min == 0 and r.best.capital == F("99.99")


def test_e10_back_lay_no_margin():
    legs = sb("2.00", "2.00", fee=NO_FEE)
    sol = solve_general(legs, with_fees=False)
    assert sol.t == 0 and sol.stakes == (50, 50) and capital(legs, list(sol.stakes)) == 100


def test_e11_negative_margin():
    legs = sa("1.25", "6.00", "15.00")
    assert round(float(solve_simple(legs).s), 6) == 1.033333
    assert solve_general(legs, with_fees=False).t == F(-100, 31)
    _, r = rounded(legs, P001)
    assert r.best.p_min == F("-3.2375") and r.best.capital == 100


@pytest.mark.parametrize("name,legs,profile", [
    ("E1", sa("2.10", "3.60", "4.20"), P1), ("E2", sa("2.10", "3.60", "4.20", (NO_FEE, EX5, NO_FEE), (None, "EX", None)), P001),
    ("E3", sa("2.10", "3.70", "4.50", (NO_FEE, EX5, EX5), (None, "EX", "EX")), P001),
    ("E3b", sa("2.10", "3.70", "4.50", (NO_FEE, PB5, PB5)), P001), ("E4", sb("2.20", "2.10"), P001),
    ("E5", sa("2.05", "3.70", "4.30"), P1), ("E6", sa("2.00", "3.60", "4.55"), P1), ("E8", sb("2.20", "2.16"), P001),
    ("E9", sa("3.00", "3.00", "3.00"), P001), ("E11", sa("1.25", "6.00", "15.00"), P001)])
def test_final_check_rev3_chosen_within_T(name, legs, profile):
    """Verifica finale rev. 3: nessun candidato scelto supera T = 100."""
    _, r = rounded(legs, profile)
    assert r.best is not None and r.best.capital <= T


def test_a1_to_a4_appendix():
    a1 = sa("2.10", "3.60", "4.20")
    assert round(float(solve_simple(a1).s), 6) == 0.992063
    a2 = sa("2.10", "3.60", "4.20", (NO_FEE, EX5, NO_FEE), (None, "EX", None))
    d = next(p for p in scenario_profits(a2, [F(48), F(28), F(24)], MAIN) if p.scenario == "D")
    assert (d.gross, d.fee_mkt, d.net) == (F("0.80"), F("3.64"), F("-2.84"))
    assert round(float(solve_simple(a2).s_net), 6) == 1.002470
    # A3 con b = 100 (non normalizzato): profitto 1,951220, K 218,048780
    a3 = sb("2.20", "2.10")
    total = 100 + F("1.10") * F(220) / F("2.05")  # K con b = 100 e l = 2,20·b/2,05
    assert round(float(total), 6) == 218.048780
    sol = solve_general(a3, total=total)
    assert round(float(sol.t), 6) == 1.951220
    assert round(float(sol.stakes[1]), 6) == 107.317073
