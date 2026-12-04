"""Ricostruzione di una decisione dai suoi input registrati (ARCHITECTURE §2.4, ADR-025).

- R1, oppure R2 con la stessa impronta d'ambiente: l'output ricalcolato deve avere serializzazione
  canonica identica byte per byte → IDENTICAL.
- R2 con impronta diversa: confronto con tolleranza relativa dichiarata sui float →
  WITHIN_TOLERANCE (etichettato come "riproduzione con tolleranza").
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.canonical import canonical_json, from_canonical
from football_quant.core.enums import Reproducibility
from football_quant.core.env import env_fingerprint
from football_quant.db.models import FACT_MODELS, Decision, DecisionInput, FactRegistry

DEFAULT_REL_TOL = 1e-9


class ReproductionStatus(StrEnum):
    IDENTICAL = "IDENTICAL"
    WITHIN_TOLERANCE = "WITHIN_TOLERANCE"
    DIFFERENT = "DIFFERENT"


@dataclass(frozen=True)
class Reproduction:
    status: ReproductionStatus
    mode: str  # "exact" o "tolerance"
    detail: str = ""


def load_inputs(session: Session, decision_id: int) -> list[tuple[str, Any]]:
    rows = session.scalars(select(DecisionInput).where(DecisionInput.decision_id == decision_id)
                           .order_by(DecisionInput.role, DecisionInput.fact_uid)).all()
    out = []
    for di in rows:
        reg = session.get(FactRegistry, di.fact_uid)
        model = FACT_MODELS[reg.fact_table]
        out.append((di.role, session.get(model, di.fact_uid)))
    return out


def _close(a: Any, b: Any, rel_tol: float) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=rel_tol, abs_tol=0.0) or a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k], rel_tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y, rel_tol) for x, y in zip(a, b, strict=True))
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        return a == b
    return a == b


def reproduce(session: Session, decision_id: int, fn: Callable[[list[tuple[str, Any]], Decision], Any], *,
              rel_tol: float = DEFAULT_REL_TOL, current_fingerprint: str | None = None) -> Reproduction:
    decision = session.get(Decision, decision_id)
    output = fn(load_inputs(session, decision_id), decision)
    recomputed = canonical_json(output)
    fingerprint = current_fingerprint or env_fingerprint()
    exact_required = decision.reproducibility == Reproducibility.R1 or fingerprint == decision.env_fingerprint
    if exact_required:
        same = recomputed == decision.output_payload
        return Reproduction(ReproductionStatus.IDENTICAL if same else ReproductionStatus.DIFFERENT, "exact")
    ok = _close(from_canonical(recomputed), from_canonical(decision.output_payload), rel_tol)
    return Reproduction(ReproductionStatus.WITHIN_TOLERANCE if ok else ReproductionStatus.DIFFERENT, "tolerance",
                        f"impronta d'ambiente diversa; tolleranza relativa {rel_tol}")
