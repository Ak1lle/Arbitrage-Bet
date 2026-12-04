import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.calculator import (
    InvalidQuote,
    LegInput,
    calculate,
    effective_price,
    implied_sum,
    is_arbitrage,
    optimal_stakes,
    round_stake,
)


def test_two_way_arbitrage_formula():
    s = implied_sum([2.10, 2.05])
    assert s == pytest.approx(1 / 2.10 + 1 / 2.05)
    assert s < 1 and is_arbitrage([2.10, 2.05])
    calc = calculate([LegInput(2.10), LegInput(2.05)], None, 100)
    assert calc.margin_gross == pytest.approx(1 - s)
    assert calc.roi_gross == pytest.approx(1 / s - 1)
    stakes = optimal_stakes([2.10, 2.05], 100)
    assert sum(stakes) == pytest.approx(100)
    assert stakes[0] * 2.10 == pytest.approx(stakes[1] * 2.05)  # stesso ritorno su entrambi gli esiti


def test_three_way_arbitrage_profit_per_outcome():
    prices = [3.30, 3.70, 3.20]
    calc = calculate([LegInput(p, stake_step=0) for p in prices], None, 1000)
    s = sum(1 / p for p in prices)
    assert s < 1
    assert len(calc.outcomes) == 3
    for o in calc.outcomes:
        assert o.profit == pytest.approx(1000 / s - 1000, rel=1e-9)


def test_no_arbitrage_when_sum_at_least_one():
    assert not is_arbitrage([1.90, 1.90])
    assert not is_arbitrage([2.0, 2.0])  # S = 1 esatto: nessun profitto
    calc = calculate([LegInput(1.9), LegInput(1.9)], None, 100)
    assert calc.min_profit < 0


@pytest.mark.parametrize("bad", [1.0, 0.5, -2, float("nan"), float("inf")])
def test_invalid_prices_rejected(bad):
    with pytest.raises(InvalidQuote):
        implied_sum([2.0, bad])


def test_needs_at_least_two_outcomes():
    with pytest.raises(InvalidQuote):
        implied_sum([1.5])


def test_commission_reduces_effective_odds_and_can_remove_arbitrage():
    assert effective_price(2.0, 0.05) == pytest.approx(1.95)
    gross = calculate([LegInput(2.02), LegInput(2.02, commission=0.05)], None, 100)
    assert gross.is_arbitrage  # lordo: S < 1
    assert gross.implied_sum_net > 1  # netto: non più arbitraggio
    assert gross.min_profit < 0
    win_on_exchange = [o for o in gross.outcomes if o.leg_codes == ("L", "W")][0]
    assert win_on_exchange.commission_paid == pytest.approx(gross.stakes_rounded[1] * 1.02 * 0.05)


def test_commission_stakes_equalise_net_returns():
    calc = calculate([LegInput(2.20), LegInput(2.10, commission=0.02)], None, 100)
    stakes = calc.stakes
    assert stakes[0] * 2.20 == pytest.approx(stakes[1] * effective_price(2.10, 0.02))


def test_rounding_to_bookmaker_step_and_profit_recomputed():
    legs = [LegInput(2.10, stake_step=1.0), LegInput(2.05, stake_step=1.0)]
    calc = calculate(legs, None, 100)
    assert all(float(x).is_integer() for x in calc.stakes_rounded)
    assert calc.total_stake_rounded == sum(calc.stakes_rounded)
    for o in calc.outcomes:
        idx = o.leg_codes.index("W")
        assert o.profit == pytest.approx(calc.stakes_rounded[idx] * [2.10, 2.05][idx] - calc.total_stake_rounded)


def test_rounding_can_destroy_a_thin_arbitrage():
    # ROI teorico ~0.25%: con tagli da 5 unità su 20 di capitale il minimo diventa negativo
    calc = calculate([LegInput(2.02, stake_step=5.0), LegInput(1.99, stake_step=5.0)], None, 20)
    assert calc.is_arbitrage
    assert calc.min_profit < 0


def test_round_stake_respects_max():
    assert round_stake(10.26, 0.5) == 10.5
    assert round_stake(10.26, 0.5, max_stake=10.3) == 10.0
    assert round_stake(3.333, 0.01) == 3.33


def test_max_stake_limits_total():
    calc = calculate([LegInput(2.10, max_stake=20), LegInput(2.05)], None, 100)
    assert calc.limited_by_max_stake
    assert calc.stakes[0] <= 20 + 1e-9
    assert calc.total_stake < 100


def test_min_stake_greater_than_max_is_infeasible():
    calc = calculate([LegInput(2.10, min_stake=50), LegInput(2.05, max_stake=10)], None, 100)
    assert not calc.stake_feasible


def test_min_stake_raises_total():
    calc = calculate([LegInput(2.10, min_stake=80), LegInput(2.05)], None, 100)
    assert calc.raised_to_min_stake and calc.total_stake > 100


def test_fixed_costs_reduce_profit():
    base = calculate([LegInput(2.10), LegInput(2.05)], None, 100)
    cost = calculate([LegInput(2.10, fixed_cost=0.5), LegInput(2.05, fixed_cost=0.5)], None, 100)
    assert cost.min_profit == pytest.approx(base.min_profit - 1.0)


prices = st.floats(min_value=1.01, max_value=50, allow_nan=False)


@given(st.lists(prices, min_size=2, max_size=6), st.floats(min_value=1, max_value=10_000))
def test_property_equal_returns_and_sign(ps, total):
    s = implied_sum(ps)
    stakes = optimal_stakes(ps, total)
    assert math.isclose(sum(stakes), total, rel_tol=1e-9)
    returns = [st_ * p for st_, p in zip(stakes, ps)]
    for r in returns:
        assert math.isclose(r, total / s, rel_tol=1e-9)
    calc = calculate([LegInput(p, stake_step=0) for p in ps], None, total)
    assert (calc.min_profit > 0) == (s < 1) or math.isclose(s, 1.0, rel_tol=1e-12)
    assert math.isclose(calc.roi_gross, 1 / s - 1, rel_tol=1e-9)
