"""Ruleset di liquidazione ed equivalenza stretta (ADR-011, M5).

Due quote si combinano solo se i ruleset sono **identici** su tutti i campi che influiscono sulla
liquidazione; il confronto è sulla forma canonica completa (contenuto e hash), mai dedotto.
Ruleset assente o incompleto ⇒ RULESET UNKNOWN; non verificato (UNVERIFIED) ⇒ UNKNOWN; profili
SIMULATION ammessi solo per bookmaker simulati.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from football_quant.core.canonical import canonical_hash, canonical_json
from football_quant.core.enums import CheckStatus, RulesetVerification


class PostponementRule(StrEnum):
    VOID = "VOID"  # rinvio oltre il termine ⇒ puntata annullata
    STANDS = "STANDS"  # la puntata resta valida per la partita recuperata entro il termine


class AbandonmentRule(StrEnum):
    VOID = "VOID"
    RESULT_STANDS = "RESULT_STANDS"


#: Campi obbligatori (M5): periodo, supplementari, regola e termine di rinvio, regola e soglia di abbandono, push.
REQUIRED_FIELDS: tuple[str, ...] = (
    "period", "extra_time_included", "postponement_rule", "postponement_deadline_hours",
    "abandonment_rule", "abandonment_threshold_minutes", "push_rule",
)


@dataclass(frozen=True)
class Ruleset:
    code: str
    verification_status: str
    period: str | None
    extra_time_included: bool | None
    postponement_rule: str | None
    postponement_deadline_hours: int | None
    abandonment_rule: str | None
    abandonment_threshold_minutes: int | None
    push_rule: str | None

    def settlement_fields(self) -> dict:
        return {f: getattr(self, f) for f in REQUIRED_FIELDS}

    @property
    def complete(self) -> bool:
        return all(getattr(self, f) is not None for f in REQUIRED_FIELDS)

    def canonical(self) -> str:
        return canonical_json(self.settlement_fields())

    @property
    def settlement_hash(self) -> str:
        return canonical_hash(self.settlement_fields())

    def as_dict(self) -> dict:
        return {"code": self.code, "verification_status": self.verification_status, **self.settlement_fields()}

    @classmethod
    def from_dict(cls, d: dict) -> Ruleset:
        return cls(code=d["code"], verification_status=d["verification_status"],
                   **{f: d.get(f) for f in REQUIRED_FIELDS})


def identical(a: Ruleset | None, b: Ruleset | None) -> bool:
    """Identità stretta: forma canonica completa e hash uguali, entrambi completi."""
    if a is None or b is None or not a.complete or not b.complete:
        return False
    return a.canonical() == b.canonical() and a.settlement_hash == b.settlement_hash


def ruleset_check(rulesets: list[Ruleset | None], *, simulated_bookmakers: list[bool]) -> tuple[str, str]:
    """Esito del controllo RULESET per le gambe di una combinazione: (stato, dettaglio)."""
    if any(r is None for r in rulesets):
        return CheckStatus.UNKNOWN, "ruleset assente"
    if any(not r.complete for r in rulesets):
        return CheckStatus.UNKNOWN, "ruleset incompleto"
    for r, sim in zip(rulesets, simulated_bookmakers, strict=True):
        if r.verification_status == RulesetVerification.SIMULATION and not sim:
            return CheckStatus.FAIL, "profilo SIMULATION associato a un bookmaker reale"
        if r.verification_status == RulesetVerification.UNVERIFIED:
            return CheckStatus.UNKNOWN, "ruleset non verificato"
        if r.verification_status == RulesetVerification.VERIFIED and sim:
            return CheckStatus.FAIL, "ruleset VERIFIED associato a un bookmaker simulato"
    first = rulesets[0]
    if not all(identical(first, r) for r in rulesets[1:]):
        return CheckStatus.FAIL, "ruleset non identici"
    return CheckStatus.PASS, "ruleset identici"
