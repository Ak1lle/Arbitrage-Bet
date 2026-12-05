"""P2 (AC-F1-14, matrice riga 3): dove entrambi si applicano, semplificato e generale coincidono
esattamente (uguaglianza di razionali, non tolleranza): stesso t* e stesse puntate."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.simple import solve_simple
from football_quant.fees.schedule import NO_FEE, FeeSpec
from tests.f1_engine_helpers import sa

odds = st.integers(min_value=101, max_value=2000).map(lambda v: f"{v / 100:.2f}")
rate = st.integers(min_value=0, max_value=100).map(lambda v: f"{v / 100:.2f}")
fee = st.one_of(st.just(("NONE", None)), rate.map(lambda r: ("WINNINGS_PER_BET", r)),
                rate.map(lambda r: ("NET_MARKET_WINNINGS", r)))


def spec(f):
    return NO_FEE if f[0] == "NONE" else FeeSpec.from_values(f[0], f[1], None, "0")


@given(odds, odds, odds, fee, fee, fee)
def test_p2_simple_equals_general_exactly(o1, ox, o2, f1, fx, f2):
    fees = [spec(f) for f in (f1, fx, f2)]
    groups = [f"G{i}" if f.basis == "NET_MARKET_WINNINGS" else None for i, f in enumerate(fees)]  # una gamba per gruppo
    legs = sa(o1, ox, o2, tuple(fees), tuple(groups))
    simple = solve_simple(legs)
    gross = solve_general(legs, with_fees=False)
    net = solve_general(legs, with_fees=True)
    assert gross.t == simple.t_gross
    assert net.t == simple.t_net
    if all(f.rate < 1 for f in fees if f.basis != "NONE"):  # quote effettive > 1: ottimo unico
        assert net.stakes == simple.stakes
