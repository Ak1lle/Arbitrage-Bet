"""Nessun default per passo e puntata minima (ADR-022, AC-F1-29; matrice riga 39): nei moduli del
motore non compaiono costanti numeriche associate a passo o minimo."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import football_quant.arbitrage as arb_pkg

ENGINE_DIR = Path(arb_pkg.__file__).parent
NAME = re.compile(r"(step|min_stake|minimum|passo|minimo)", re.IGNORECASE)


def test_no_numeric_default_for_step_or_min():
    offenders = []
    for path in ENGINE_DIR.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, ast.Assign):
                targets = [t for t in node.targets if isinstance(t, ast.Name)]
                value = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets, value = [node.target], node.value
            else:
                continue
            for t in targets:
                if NAME.search(t.id) and value is not None and _numeric(value):
                    offenders.append(f"{path.name}:{node.lineno} {t.id}")
            # default dei parametri
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = node.args.args[-len(node.args.defaults):] if node.args.defaults else []
                for a, d in zip(args, node.args.defaults, strict=True):
                    if NAME.search(a.arg) and _numeric(d):
                        offenders.append(f"{path.name}:{node.lineno} parametro {a.arg}")
                for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
                    if d is not None and NAME.search(a.arg) and _numeric(d):
                        offenders.append(f"{path.name}:{node.lineno} parametro {a.arg}")
    assert not offenders, offenders


def _numeric(node) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return True
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("Fraction", "Decimal"):
        return True
    return False
