"""Arrotondamento (F1_PLAN §1.9; matrice riga 12, AC-F1-16): tutti i candidati e i motivi di esclusione,
profitto salvato = profitto ricalcolato, guardia n > 6 ⇒ UNKNOWN, nessun default per passo e minimo."""

from __future__ import annotations

from fractions import Fraction as F

import pytest

from football_quant.arbitrage.model import Leg, scenario_profits
from football_quant.arbitrage.rounding import enumerate_candidates, round_stakes
from football_quant.fees.schedule import NO_FEE
from football_quant.markets.scenarios import Outcome
from tests.f1_engine_helpers import MAIN, sa


def test_duplicates_removed_on_grid():
    assert enumerate_candidates([F(48), F(28), F(24)], [F(1)] * 3) == [(F(48), F(28), F(24))]
    assert len(enumerate_candidates([F(48), F("28.5"), F("23.5")], [F(1)] * 3)) == 4


def test_saved_profit_is_recomputed_on_rounded_stakes():
    legs = sa("2.05", "3.70", "4.30")
    r = round_stakes(legs, [F("49.241721"), F("27.282575"), F("23.475704")], [F(1)] * 3, [F(1)] * 3, MAIN)
    for c in r.candidates:
        assert c.p_min == min(p.net for p in scenario_profits(legs, list(c.stakes), MAIN))


def test_zero_stake_excluded():
    legs = sa("2.10", "3.60", "4.20")
    r = round_stakes(legs, [F("0.4"), F("50"), F("49.6")], [F(1)] * 3, [F(1)] * 3, MAIN)
    assert any("STRUCTURE_NOT_REALIZED" in c.exclusions for c in r.candidates)
    assert all(0 not in c.stakes for c in r.candidates if c.admissible)


def test_guard_more_than_six_legs():
    scen = [(f"S{i}", "MAIN") for i in range(7)]
    legs = [Leg(f"X{i}", "BACK", F(8), f"B{i}", i, NO_FEE, None,
                {f"S{k}": Outcome.WIN if k == i else Outcome.LOSS for k in range(7)}) for i in range(7)]
    r = round_stakes(legs, [F(100, 7)] * 7, [F(1)] * 7, [F(1)] * 7, scen)
    assert r.checks["ROUNDING"][0] == "UNKNOWN" and r.best is None


def test_unknown_step_no_rounding_no_substitute():
    legs = sa("2.10", "3.60", "4.20")
    r = round_stakes(legs, [F(48), F(28), F(24)], [F(1), None, F(1)], [F(1)] * 3, MAIN)
    assert r.candidates == () and r.checks["ROUNDING"][0] == "UNKNOWN" and r.checks["NET_PROFIT"][0] == "UNKNOWN"


def test_unknown_min_rounds_without_filter():
    legs = sa("2.10", "3.60", "4.20")
    r = round_stakes(legs, [F(48), F(28), F(24)], [F(1)] * 3, [F(1), None, F(1)], MAIN)
    assert r.best.p_min == F(4, 5) and r.checks["MIN_STAKE"][0] == "UNKNOWN"


def test_non_positive_step_rejected():
    with pytest.raises(ValueError):
        round_stakes(sa("2.10", "3.60", "4.20"), [F(48), F(28), F(24)], [F(0)] * 3, [F(1)] * 3, MAIN)
