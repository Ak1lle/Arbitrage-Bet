"""Composizione della natura dei dati e politiche d'uso P1–P4 (ARCHITECTURE §2.5, ADR-009).

La natura NON è una scala: si conserva il conteggio per categoria e si applicano regole esplicite.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from football_quant.core.enums import DataNature, OutboxChannel


class Purpose(StrEnum):
    OPERATIONAL_SIGNAL = "OPERATIONAL_SIGNAL"  # segnale che può essere notificato come operativo
    ANALYSIS = "ANALYSIS"  # valutazioni, previsioni, test


@dataclass(frozen=True)
class NatureComposition:
    counts: dict[str, int]

    @classmethod
    def of(cls, natures: Iterable[str]) -> NatureComposition:
        c = Counter(DataNature(n).value for n in natures)
        return cls(dict(sorted(c.items())))

    @property
    def natures(self) -> set[str]:
        return {k for k, v in self.counts.items() if v > 0}

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def as_dict(self) -> dict[str, int]:
        return dict(self.counts)


@dataclass(frozen=True)
class InputDescriptor:
    role: str
    data_nature: str


@dataclass(frozen=True)
class PolicyViolation:
    policy: str
    detail: str


class NaturePolicyError(ValueError):
    def __init__(self, violations: list[PolicyViolation]):
        self.violations = violations
        super().__init__("; ".join(f"{v.policy}: {v.detail}" for v in violations))


def check_policies(inputs: list[InputDescriptor], purpose: Purpose) -> list[PolicyViolation]:
    comp = NatureComposition.of(i.data_nature for i in inputs)
    out: list[PolicyViolation] = []
    # P2: SIMULATED e REAL mai nella stessa decisione.
    if {DataNature.REAL, DataNature.SIMULATED} <= comp.natures:
        out.append(PolicyViolation("P2", "dati REAL e SIMULATED nella stessa decisione"))
    # P1: un segnale operativo richiede soli input REAL (gambe ed evento).
    if purpose is Purpose.OPERATIONAL_SIGNAL and comp.natures - {DataNature.REAL}:
        out.append(PolicyViolation("P1", f"segnale operativo con input non REAL: {sorted(comp.natures - {'REAL'})}"))
    # P4: ESTIMATED mai come quota di una gamba.
    for i in inputs:
        if i.role.startswith("LEG") and i.data_nature == DataNature.ESTIMATED:
            out.append(PolicyViolation("P4", f"quota stimata usata come gamba ({i.role})"))
    return out


def enforce_policies(inputs: list[InputDescriptor], purpose: Purpose) -> NatureComposition:
    violations = check_policies(inputs, purpose)
    if violations:
        raise NaturePolicyError(violations)
    return NatureComposition.of(i.data_nature for i in inputs)


def channel_for(composition: NatureComposition) -> OutboxChannel:
    """P3: qualsiasi input SIMULATED ⇒ solo canale demo."""
    return OutboxChannel.DEMO if DataNature.SIMULATED in composition.natures else OutboxChannel.LIVE
