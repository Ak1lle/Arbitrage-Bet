"""Unità teoriche e valuta (ADR-029, AC-F1-25; matrice riga 24): nessuna conversione implicita;
vincolo in valuta senza unit_value dichiarato ⇒ UNKNOWN."""

from __future__ import annotations

from fractions import Fraction as F

from football_quant.arbitrage.capacity import CapacityValue, to_units
from football_quant.arbitrage.evaluate import evaluate
from tests.f1_engine_helpers import bk, cap, e1_input


def test_conversion_only_with_declared_unit_value():
    eur = CapacityValue(F(2), "EUR", "KNOWN")
    assert to_units(eur, None) is None and to_units(eur, {"GBP": "1"}) is None
    assert to_units(eur, {"EUR": "0.5"}) == 4  # 0,5 EUR per unità
    assert to_units(CapacityValue(F(1), "SIM_UNITS", "KNOWN"), None) == 1
    assert to_units(CapacityValue(None, None, "UNKNOWN"), {"EUR": "1"}) is None


def test_step_in_currency_without_unit_value_is_unknown():
    eur_bk = bk("SIM_B")
    eur_bk.capacity["STAKE_STEP"] = cap("0.01", "EUR")
    e = evaluate(e1_input(bookmakers=[bk("SIM_A"), eur_bk, bk("SIM_C")]))
    assert e.payload["checks"]["ROUNDING"][0] == "UNKNOWN" and e.arb_class == "THEORETICAL_ARB"
    e2 = evaluate(e1_input(bookmakers=[bk("SIM_A"), eur_bk, bk("SIM_C")], unit_values={"EUR": "1"}))
    assert e2.payload["checks"]["ROUNDING"][0] == "PASS"
    assert e2.payload["units"].startswith("unità teoriche")
