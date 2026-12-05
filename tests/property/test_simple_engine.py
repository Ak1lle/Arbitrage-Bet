"""Motore semplificato (AC-F1-01, matrice riga 2): P1, P9, P10."""

from __future__ import annotations

from fractions import Fraction as F

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.model import scenario_profits
from football_quant.arbitrage.simple import solve_simple
from tests.f1_engine_helpers import MAIN, sa

odds = st.integers(min_value=101, max_value=2000).map(lambda v: f"{v / 100:.2f}")


@given(odds, odds, odds)
def test_p1_equal_returns_and_total(o1, ox, o2):
    legs = sa(o1, ox, o2)
    sol = solve_simple(legs)
    assert sum(sol.stakes) == 100
    profits = {p.net for p in scenario_profits(legs, list(sol.stakes), MAIN)}
    assert len(profits) == 1  # ritorni uguali su ogni esito
    assert (sol.s < 1) == (profits.pop() > 0) == (sol.t_gross > 0)


@given(odds, odds, odds, st.permutations([0, 1, 2]))
def test_p9_order_invariance(o1, ox, o2, perm):
    legs = sa(o1, ox, o2)
    base = solve_simple(legs)
    shuffled = [legs[i] for i in perm]
    sol = solve_simple(shuffled)
    assert sol.t_net == base.t_net
    assert {leg.selection: s for leg, s in zip(shuffled, sol.stakes, strict=True)} == \
        {leg.selection: s for leg, s in zip(legs, base.stakes, strict=True)}


@given(odds, odds, odds, st.integers(min_value=1, max_value=1000))
def test_p10_linear_in_T(o1, ox, o2, k):
    legs = sa(o1, ox, o2)
    a, b = solve_simple(legs, total=F(100)), solve_simple(legs, total=F(100) * k)
    assert b.t_net == a.t_net * k and b.stakes == tuple(s * k for s in a.stakes)
