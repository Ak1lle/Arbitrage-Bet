"""P7 (matrice riga 12): la combinazione scelta è la migliore tra i candidati ammissibili; profitto
salvato = profitto ricalcolato sulle puntate arrotondate."""

from __future__ import annotations

from fractions import Fraction as F

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.model import scenario_profits
from football_quant.arbitrage.rounding import round_stakes
from tests.f1_engine_helpers import MAIN, sa

odds = st.integers(min_value=101, max_value=1500).map(lambda v: f"{v / 100:.2f}")
step = st.sampled_from([F(1, 100), F(1, 10), F(1, 2), F(1), F(5)])


@given(odds, odds, odds, step)
def test_p7_best_among_admissible(o1, ox, o2, d):
    legs = sa(o1, ox, o2)
    sol = solve_general(legs)
    r = round_stakes(legs, list(sol.stakes), [d] * 3, [d] * 3, MAIN)
    adm = [c for c in r.candidates if c.admissible]
    if not adm:
        assert r.best is None
        return
    assert r.best.p_min == max(c.p_min for c in adm)
    assert r.best.p_min == min(p.net for p in scenario_profits(legs, list(r.best.stakes), MAIN))
