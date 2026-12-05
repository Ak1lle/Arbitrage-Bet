"""Purezza del motore (M1, M3, AC-F1-19/14; matrice riga 35): nessun float nei moduli del motore;
il motore semplificato accetta solo il lato BACK."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import football_quant.arbitrage as arb_pkg
from football_quant.arbitrage import simple
from football_quant.arbitrage.exact import FloatRejectedError, to_fraction
from football_quant.arbitrage.simple import SimpleEngineInputError, solve_simple
from tests.f1_engine_helpers import sb

ENGINE_DIR = Path(arb_pkg.__file__).parent
ENGINE_MODULES = ["exact.py", "lp.py", "model.py", "general.py", "simple.py", "rounding.py", "structures.py",
                  "capacity.py", "evaluate.py", "opportunities.py", "config.py", "inputs.py"]
EXTRA = [Path(arb_pkg.__file__).parents[1] / "fees" / "schedule.py",
         Path(arb_pkg.__file__).parents[1] / "markets" / "scenarios.py",
         Path(arb_pkg.__file__).parents[1] / "markets" / "rulesets.py"]


def _files():
    return [ENGINE_DIR / m for m in ENGINE_MODULES] + EXTRA


@pytest.mark.parametrize("path", _files(), ids=lambda p: p.name)
def test_no_float_in_engine(path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            pytest.fail(f"{path.name}:{node.lineno}: costante float")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
            pytest.fail(f"{path.name}:{node.lineno}: chiamata a float()")
        if isinstance(node, ast.Name) and node.id in ("math", "numpy", "scipy"):
            pytest.fail(f"{path.name}:{node.lineno}: libreria numerica in virgola mobile")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and \
                isinstance(node.right, ast.Constant) and isinstance(node.right.value, float):
            pytest.fail(f"{path.name}:{node.lineno}: potenza float")


def test_float_rejected_at_runtime():
    with pytest.raises(FloatRejectedError):
        to_fraction(1.5)


def test_simple_engine_rejects_lay():
    assert simple.SUPPORTED_SIDE == "BACK"
    with pytest.raises(SimpleEngineInputError):
        solve_simple(sb("2.2", "2.1") + [sb("2.2", "2.1")[0]])
    src = (ENGINE_DIR / "simple.py").read_text()
    assert "rifiuta ogni gamba LAY" in src
