"""Scenari di liquidazione (F1_PLAN §1.1, §1.10, M4).

- `Ω_main(1X2)` = {H, D, A}: partizione dei punteggi regolamentari (verificata da property test).
- `Ω_irr` dai campi del ruleset: POSTPONED_VOID, ABANDONED_VOID, ABANDONED_RESULT_STANDS_{H,D,A}.

Ordine canonico: H, D, A, poi gli irregolari in ordine alfabetico. L'esito di una selezione in uno
scenario è WIN / LOSS / VOID / HALF_WIN / HALF_LOSS, oppure None se il ruleset non lo definisce
(⇒ COVERAGE = UNKNOWN).
"""

from __future__ import annotations

from enum import StrEnum

from football_quant.markets.rulesets import AbandonmentRule, PostponementRule, Ruleset

MAIN_SCENARIOS: tuple[str, ...] = ("H", "D", "A")
SELECTION_SCENARIO: dict[str, str] = {"HOME": "H", "DRAW": "D", "AWAY": "A"}


class Outcome(StrEnum):
    WIN = "WIN"
    LOSS = "LOSS"
    VOID = "VOID"
    HALF_WIN = "HALF_WIN"
    HALF_LOSS = "HALF_LOSS"


def scenario_of_score(home: int, away: int) -> str:
    """Scenario principale di un punteggio regolamentare."""
    if home < 0 or away < 0:
        raise ValueError("punteggio negativo")
    if home > away:
        return "H"
    if home == away:
        return "D"
    return "A"


def main_outcome(selection: str, scenario: str) -> Outcome:
    if selection not in SELECTION_SCENARIO:
        raise ValueError(f"selezione sconosciuta: {selection!r}")
    if scenario not in MAIN_SCENARIOS:
        raise ValueError(f"scenario principale sconosciuto: {scenario!r}")
    return Outcome.WIN if SELECTION_SCENARIO[selection] == scenario else Outcome.LOSS


def irregular_scenarios(ruleset: Ruleset | None) -> tuple[str, ...]:
    """Scenari irregolari previsti dal ruleset (ordine alfabetico). Ruleset assente o campo mancante:
    si genera lo scenario con esito non definito, così la copertura risulta UNKNOWN."""
    out: set[str] = set()
    if ruleset is None or ruleset.postponement_rule is None:
        out.add("POSTPONED_UNDEFINED")
    elif ruleset.postponement_rule == PostponementRule.VOID:
        out.add("POSTPONED_VOID")
    if ruleset is None or ruleset.abandonment_rule is None:
        out.add("ABANDONED_UNDEFINED")
    elif ruleset.abandonment_rule == AbandonmentRule.VOID:
        out.add("ABANDONED_VOID")
    elif ruleset.abandonment_rule == AbandonmentRule.RESULT_STANDS:
        out.update(f"ABANDONED_RESULT_STANDS_{s}" for s in MAIN_SCENARIOS)
    return tuple(sorted(out))


def irregular_outcome(selection: str, scenario: str) -> Outcome | None:
    if scenario in ("POSTPONED_VOID", "ABANDONED_VOID"):
        return Outcome.VOID
    if scenario.startswith("ABANDONED_RESULT_STANDS_"):
        return main_outcome(selection, scenario.rsplit("_", 1)[1])
    return None  # *_UNDEFINED: il ruleset non definisce l'esito


def all_scenarios(ruleset: Ruleset | None) -> tuple[tuple[str, str], ...]:
    """(scenario, tipo) con tipo MAIN o IRREGULAR, in ordine canonico."""
    return tuple([(s, "MAIN") for s in MAIN_SCENARIOS] + [(s, "IRREGULAR") for s in irregular_scenarios(ruleset)])


def outcome(selection: str, scenario: str) -> Outcome | None:
    if scenario in MAIN_SCENARIOS:
        return main_outcome(selection, scenario)
    return irregular_outcome(selection, scenario)
