"""Chiavi deterministiche (AC-F1-08; matrice riga 29)."""

from __future__ import annotations

import subprocess
import sys

from football_quant.arbitrage.opportunities import opportunity_key
from football_quant.lineage.decisions import inputs_hash

SLOTS = [("SIM_B", "DRAW", "BACK"), ("SIM_A", "HOME", "BACK"), ("SIM_C", "AWAY", "BACK")]


def test_key_independent_of_leg_order():
    assert opportunity_key(1, "MATCH_1X2", "FT_REGULAR", "S_A", SLOTS) == \
        opportunity_key(1, "MATCH_1X2", "FT_REGULAR", "S_A", list(reversed(SLOTS)))
    assert opportunity_key(1, "MATCH_1X2", "FT_REGULAR", "S_A", SLOTS) != \
        opportunity_key(2, "MATCH_1X2", "FT_REGULAR", "S_A", SLOTS)


def test_keys_identical_across_processes():
    code = ("from football_quant.arbitrage.opportunities import opportunity_key;"
            "from football_quant.lineage.decisions import inputs_hash;"
            f"print(opportunity_key(1,'MATCH_1X2','FT_REGULAR','S_A',{SLOTS!r}));"
            "print(inputs_hash([(3,'LEG_1'),(1,'LEG_0')]))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={"PYTHONHASHSEED": "123", "PATH": ""}).stdout.split()
    assert out == [opportunity_key(1, "MATCH_1X2", "FT_REGULAR", "S_A", SLOTS), inputs_hash([(1, "LEG_0"), (3, "LEG_1")])]
