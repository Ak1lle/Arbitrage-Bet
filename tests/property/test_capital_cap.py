"""Capitale massimo (AC-F1-28; matrice riga 36): nessun candidato scelto con K̂ > T; il candidato
"tutto per difetto" è sempre entro T; T invariato. Input casuali S-A e S-B con commissioni e passi 0,01…5."""

from __future__ import annotations

from fractions import Fraction as F

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.model import T_UNITS, capital
from football_quant.arbitrage.rounding import round_stakes
from football_quant.fees.schedule import FeeSpec
from tests.f1_engine_helpers import MAIN, NO_FEE, sa, sb

odds = st.integers(min_value=101, max_value=1500).map(lambda v: f"{v / 100:.2f}")
step = st.sampled_from([F(1, 100), F(1, 20), F(1, 10), F(1, 4), F(1, 2), F(1), F(2), F(5)])
rate = st.integers(min_value=0, max_value=10).map(lambda v: F(v, 100))


def check(legs, d):
    sol = solve_general(legs)
    r = round_stakes(legs, list(sol.stakes), [d] * len(legs), [d] * len(legs), MAIN)
    floors = tuple((s / d).numerator // (s / d).denominator * d for s in sol.stakes)
    assert capital(legs, list(floors)) <= T_UNITS  # proprietà (b)
    assert any(c.stakes == floors for c in r.candidates)
    if r.best is not None:
        assert r.best.capital <= T_UNITS == 100  # proprietà (c), T invariato
    for c in r.candidates:
        assert (c.capital > T_UNITS) == ("CAPITAL_EXCEEDED" in c.exclusions)


@given(odds, odds, odds, step, rate)
def test_capital_cap_sa(o1, ox, o2, d, c):
    f = FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")
    check(sa(o1, ox, o2, (NO_FEE, f, NO_FEE), (None, "G", None)), d)


@given(odds, odds, step, rate)
def test_capital_cap_sb(ob, ol, d, c):
    check(sb(ob, ol, FeeSpec.from_values("NET_MARKET_WINNINGS", c, None, "0")), d)
