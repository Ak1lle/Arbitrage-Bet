"""Motore generale (AC-F1-14, AC-F1-18; matrice righe 4–5): P3, P4, P6, P8, n esiti."""

from __future__ import annotations

from fractions import Fraction as F

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.model import Leg, capital, liabilities
from football_quant.arbitrage.simple import solve_simple
from football_quant.fees.schedule import NO_FEE, FeeSpec
from football_quant.markets.scenarios import Outcome
from tests.f1_engine_helpers import leg, sa, sb

odds = st.integers(min_value=101, max_value=1500).map(lambda v: F(v, 100))
rate = st.integers(min_value=0, max_value=20).map(lambda v: F(v, 100))


@given(odds, odds, rate)
def test_p3_isolated_lay_equals_complementary_back(ob, ol, c):
    fee = FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")
    general = solve_general(sb(str(ob), str(ol), fee))
    eff = 1 + (1 - c) / (ol - 1)  # BACK complementare con quota effettiva
    s = 1 / ob + 1 / eff
    assert general.t == 100 * (1 / s - 1)


@given(odds, odds, odds, rate, rate)
def test_p4_monotonicity_fee_and_odds(o1, ox, o2, c_lo, c_extra):
    def net(c, o):
        f = FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")
        return solve_general(sa(str(o), str(ox), str(o2), (f, NO_FEE, NO_FEE), ("G", None, None))).t
    assert net(c_lo + c_extra, o1) <= net(c_lo, o1)  # più commissione ⇒ P_min non aumenta
    assert net(c_lo, o1 + F(1, 10)) >= net(c_lo, o1)  # quota BACK più alta ⇒ P_min non diminuisce


@given(odds, odds, rate)
def test_p4_lay_odds_monotonicity(ob, ol, c):
    fee = FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")
    lower = ol - F(1, 100) if ol - F(1, 100) > 1 else ol
    assert solve_general(sb(str(ob), str(lower), fee)).t >= solve_general(sb(str(ob), str(ol), fee)).t


@given(odds, odds, odds, rate, rate, rate)
def test_p6_net_not_above_gross(o1, ox, o2, c1, c2, c3):
    fees = tuple(FeeSpec.from_values("WINNINGS_PER_BET", c, None, "0") for c in (c1, c2, c3))
    legs = sa(str(o1), str(ox), str(o2), fees)
    assert solve_general(legs, with_fees=True).t <= solve_general(legs, with_fees=False).t


@given(odds, odds, rate)
def test_p8_liability_and_capital(ob, ol, c):
    fee = FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")
    legs = sb(str(ob), str(ol), fee)
    sol = solve_general(legs)
    lia = liabilities(legs, list(sol.stakes))
    assert lia[0] is None and lia[1] == sol.stakes[1] * (ol - 1) >= 0
    assert capital(legs, list(sol.stakes)) == sol.stakes[0] + lia[1] == 100


@given(st.integers(min_value=2, max_value=6), st.data())
def test_n_outcomes_abstract_scenarios(n, data):
    """n esiti mutuamente esclusivi su scenari astratti: il generale coincide con la formula all-BACK."""
    scen = tuple(f"S{i}" for i in range(n))
    os_ = [data.draw(odds) for _ in range(n)]
    legs = [Leg(f"SEL{i}", "BACK", o, f"B{i}", i, NO_FEE, None,
                {w: Outcome.WIN if w == f"S{i}" else Outcome.LOSS for w in scen}) for i, o in enumerate(os_)]
    sol = solve_general(legs, scenarios=scen)
    s = sum(1 / o for o in os_)
    assert sol.t == 100 * (1 / s - 1)
    assert list(sol.stakes) == [100 / o / s for o in os_]


def test_simple_matches_three_outcome_case():
    legs = sa("2.10", "3.60", "4.20")
    assert solve_general(legs).t == solve_simple(legs).t_net == F(4, 5)
    assert leg("HOME", "BACK", "2.10").k == 1
