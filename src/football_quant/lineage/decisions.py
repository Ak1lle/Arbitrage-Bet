"""Registrazione delle decisioni e dei loro input (ADR-007, ADR-025).

Uso:
    rec = DecisionRecorder(kind=..., decision_at=T, reproducibility=R1)
    rec.add_input(FactRef.of(fact), role="LEG_0")
    decision = rec.record(session, output=..., cycle=(cycle_id, token))

Garanzie applicative (in aggiunta ai vincoli del database):
- un input con available_at > decision_at è rifiutato subito (FutureInputError);
- inputs_hash = SHA-256 della lista ordinata (fact_uid, ruolo);
- l'output è salvato in forma canonica con il suo hash, per la ricostruzione.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from football_quant import __version__
from football_quant.core.canonical import canonical_hash, canonical_json
from football_quant.core.enums import DecisionKind, Reproducibility
from football_quant.core.env import env_fingerprint
from football_quant.core.time import require_utc
from football_quant.db.models import Decision, DecisionInput
from football_quant.lineage.composition import InputDescriptor, NatureComposition, Purpose, enforce_policies
from football_quant.lineage.facts import FactRef


class FutureInputError(ValueError):
    """Tentativo di usare un fatto non ancora disponibile al momento della decisione."""


def inputs_hash(refs: list[tuple[int, str]]) -> str:
    return canonical_hash(sorted([[uid, role] for uid, role in refs]))


@dataclass
class DecisionRecorder:
    kind: DecisionKind
    decision_at: datetime
    reproducibility: Reproducibility
    purpose: Purpose = Purpose.ANALYSIS
    seed: int | None = None
    config_version_id: int | None = None
    code_version: str = __version__
    inputs: list[tuple[FactRef, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.decision_at = require_utc(self.decision_at)

    def add_input(self, ref: FactRef, role: str) -> None:
        if ref.available_at > self.decision_at:
            raise FutureInputError(
                f"fatto {ref.fact_uid} disponibile da {ref.available_at.isoformat()}, decisione a "
                f"{self.decision_at.isoformat()}"
            )
        self.inputs.append((ref, role))

    @property
    def composition(self) -> NatureComposition:
        return NatureComposition.of(r.data_nature for r, _ in self.inputs)

    def values(self, *, output: Any, created_at: datetime, cycle: tuple[int, int] | None = None,
               env: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Valori delle righe `decision` e `decision_input` (senza `decision_id`), unica fonte per
        `record` e per la registrazione in blocco della fase F1 (`env`: impronta già calcolata)."""
        comp = enforce_policies([InputDescriptor(role, r.data_nature) for r, role in self.inputs], self.purpose)
        decision = {
            "cycle_id": cycle[0] if cycle else None,
            "fencing_token": cycle[1] if cycle else None,
            "kind": self.kind,
            "decision_at": self.decision_at,
            "code_version": self.code_version,
            "config_version_id": self.config_version_id,
            "env_fingerprint": env_fingerprint() if env is None else env,
            "reproducibility": self.reproducibility,
            "seed": self.seed,
            "inputs_hash": inputs_hash([(r.fact_uid, role) for r, role in self.inputs]),
            "output_hash": canonical_hash(output),
            "output_payload": canonical_json(output),
            "nature_composition": comp.as_dict(),
            "created_at": require_utc(created_at),
        }
        inputs = [{"decision_at": self.decision_at, "fact_uid": ref.fact_uid, "available_at": ref.available_at,
                   "role": role, "data_nature": ref.data_nature} for ref, role in self.inputs]
        return decision, inputs

    def record(self, session: Session, *, output: Any, created_at: datetime,
               cycle: tuple[int, int] | None = None) -> Decision:
        values, inputs = self.values(output=output, created_at=created_at, cycle=cycle)
        decision = Decision(**values)
        session.add(decision)
        session.flush()
        for row in inputs:
            session.add(DecisionInput(decision_id=decision.id, **row))
        session.flush()
        return decision
