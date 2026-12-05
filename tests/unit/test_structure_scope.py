"""Perimetro F1 (ADR-030, AC-F1-23; matrice riga 20): solo S-A e S-B; ogni altra struttura rifiutata
con errore esplicito. La variante con persistenza è in tests/scenario/test_f1_phase.py."""

from __future__ import annotations

import pytest

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.structures import (
    IncompleteStructureError,
    LegShape,
    UnsupportedStructureError,
    classify_structure,
)
from tests.f1_engine_helpers import bk, combo, qv

B, E = "BOOKMAKER", "EXCHANGE"


def shape(sel, side, kind=B):
    return LegShape(sel, side, kind)


def test_supported():
    assert classify_structure([shape("HOME", "BACK"), shape("DRAW", "BACK"), shape("AWAY", "BACK")]) == "S_A"
    assert classify_structure([shape("DRAW", "BACK"), shape("DRAW", "LAY", E)]) == "S_B"


@pytest.mark.parametrize("legs,exc", [
    ([shape("HOME", "BACK"), shape("DRAW", "BACK"), shape("HOME", "LAY", E)], UnsupportedStructureError),  # 2 BACK + 1 LAY
    ([shape("HOME", "BACK"), shape("DRAW", "BACK"), shape("AWAY", "BACK"), shape("AWAY", "BACK")], UnsupportedStructureError),
    ([shape("HOME", "LAY", E)], UnsupportedStructureError),  # LAY isolata
    ([shape("HOME", "BACK"), shape("AWAY", "LAY", E)], UnsupportedStructureError),  # selezioni diverse
    ([shape("HOME", "BACK"), shape("HOME", "LAY", B)], UnsupportedStructureError),  # LAY non exchange
    ([shape("HOME", "BACK"), shape("HOME", "BACK"), shape("AWAY", "BACK")], UnsupportedStructureError),  # due BACK stessa sel.
    ([shape("HOME", "BACK"), shape("DRAW", "BACK")], IncompleteStructureError),  # S-A con esito mancante
])
def test_rejected(legs, exc):
    with pytest.raises(exc):
        classify_structure(legs)


def test_engine_produces_no_output_for_unsupported():
    bks = [bk("SIM_A"), bk("SIM_EX", "EXCHANGE")]
    with pytest.raises(UnsupportedStructureError):
        evaluate(combo([qv(1, "SIM_A", "HOME", "BACK", "2.5"), qv(2, "SIM_EX", "AWAY", "LAY", "2.0")], bks))
