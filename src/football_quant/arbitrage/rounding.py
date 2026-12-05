"""Arrotondamento con capitale massimo ed enumerazione completa (F1_PLAN §1.9, M8, ADR-022, ADR-024, ADR-029).

Dati richiesti: passo `δ_j > 0` e minimo `m_j > 0` dichiarati per ogni gamba. **Nessun default**:
- passo ignoto (None) ⇒ nessun arrotondamento; ROUNDING = UNKNOWN, NET_PROFIT = UNKNOWN;
- minimo ignoto (None) ⇒ arrotondamento sul passo noto senza alcun filtro di minimo inventato;
  MIN_STAKE = UNKNOWN.

Procedura (razionali esatti, nessuna tolleranza):
1. candidati C = Π_j {⌊s*_j/δ_j⌋ δ_j, ⌈s*_j/δ_j⌉ δ_j}, duplicati rimossi;
2. capitale esatto K̂ di ciascuno;
3. esclusioni: K̂ > T ⇒ CAPITAL_EXCEEDED; ŝ_j = 0 ⇒ STRUCTURE_NOT_REALIZED;
   0 < ŝ_j < m_j (minimo noto) ⇒ BELOW_MIN_STAKE;
4. profitto ricalcolato esattamente in ogni scenario, P̂_min sugli scenari principali;
5. scelta: P̂_min massimo; a parità K̂ minore, poi ordine lessicografico crescente delle puntate;
6. nessun ammissibile ⇒ NET_PROFIT = FAIL (e MIN_STAKE / CAPITAL = FAIL secondo la causa).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from itertools import product

from football_quant.arbitrage.exact import dec_text
from football_quant.arbitrage.model import T_UNITS, ZERO, Leg, ScenarioProfit, capital, scenario_profits
from football_quant.core.enums import CheckStatus

MAX_ROUNDING_LEGS = 6  # guardia: |C| ≤ 2^6 = 64; con il perimetro F1 (n ≤ 3) non scatta mai


class Exclusion(StrEnum):
    CAPITAL_EXCEEDED = "CAPITAL_EXCEEDED"
    STRUCTURE_NOT_REALIZED = "STRUCTURE_NOT_REALIZED"
    BELOW_MIN_STAKE = "BELOW_MIN_STAKE"


class RoundingStatus(StrEnum):
    DONE = "DONE"
    STEP_UNKNOWN = "STEP_UNKNOWN"
    GUARD = "GUARD"


@dataclass(frozen=True)
class Candidate:
    stakes: tuple[Fraction, ...]
    capital: Fraction
    p_min: Fraction
    profits: tuple[ScenarioProfit, ...]
    exclusions: tuple[str, ...]

    @property
    def admissible(self) -> bool:
        return not self.exclusions

    def as_dict(self) -> dict:
        return {"stakes": [dec_text(s) for s in self.stakes], "capital": dec_text(self.capital),
                "p_min": dec_text(self.p_min), "exclusions": list(self.exclusions)}


@dataclass(frozen=True)
class RoundingResult:
    status: RoundingStatus
    candidates: tuple[Candidate, ...] = ()
    chosen: int | None = None
    checks: dict[str, tuple[str, str]] = field(default_factory=dict)
    min_fee_applied: bool = False

    @property
    def best(self) -> Candidate | None:
        return None if self.chosen is None else self.candidates[self.chosen]


def floor_div(q: Fraction) -> int:
    return q.numerator // q.denominator


def grid_options(s: Fraction, step: Fraction) -> tuple[Fraction, ...]:
    q = s / step
    lo = floor_div(q)
    return (lo * step,) if q.denominator == 1 else (lo * step, (lo + 1) * step)


def enumerate_candidates(stakes: list[Fraction], steps: list[Fraction]) -> list[tuple[Fraction, ...]]:
    seen: dict[tuple[Fraction, ...], None] = {}
    for combo in product(*(grid_options(s, d) for s, d in zip(stakes, steps, strict=True))):
        seen.setdefault(tuple(combo), None)
    return list(seen)


def round_stakes(legs: list[Leg], stakes: list[Fraction], steps: list[Fraction | None],
                 mins: list[Fraction | None], scenarios: list[tuple[str, str]], *,
                 total: Fraction = T_UNITS) -> RoundingResult:
    """`legs`, `stakes`, `steps`, `mins` nello stesso ordine (canonico). `scenarios` = (nome, tipo)
    con esiti definiti per tutte le gambe."""
    checks: dict[str, tuple[str, str]] = {}
    if any(d is None for d in steps):
        checks["ROUNDING"] = (CheckStatus.UNKNOWN, "passo di puntata sconosciuto: arrotondamento non eseguito")
        checks["NET_PROFIT"] = (CheckStatus.UNKNOWN, "netto su puntate effettive non calcolabile")
        checks["MIN_STAKE"] = (CheckStatus.UNKNOWN, "non valutabile senza arrotondamento" if all(
            m is not None for m in mins) else "puntata minima sconosciuta")
        checks["CAPITAL"] = (CheckStatus.UNKNOWN, "capitale effettivo non calcolabile senza arrotondamento")
        return RoundingResult(RoundingStatus.STEP_UNKNOWN, checks=checks)
    if any(d <= 0 for d in steps) or any(m is not None and m <= 0 for m in mins):
        raise ValueError("passo e minimo devono essere positivi")
    if len(legs) > MAX_ROUNDING_LEGS:
        checks["ROUNDING"] = (CheckStatus.UNKNOWN, f"guardia: {len(legs)} gambe > {MAX_ROUNDING_LEGS}")
        checks["NET_PROFIT"] = (CheckStatus.UNKNOWN, "arrotondamento non eseguito")
        return RoundingResult(RoundingStatus.GUARD, checks=checks)
    main = [sc for sc in scenarios if sc[1] == "MAIN"]
    cands: list[Candidate] = []
    min_fee_any = False
    for st in enumerate_candidates(stakes, steps):
        k_hat = capital(legs, list(st))
        excl = []
        if k_hat > total:
            excl.append(Exclusion.CAPITAL_EXCEEDED.value)
        if any(s == 0 for s in st):
            excl.append(Exclusion.STRUCTURE_NOT_REALIZED.value)
        if any(m is not None and 0 < s < m for s, m in zip(st, mins, strict=True)):
            excl.append(Exclusion.BELOW_MIN_STAKE.value)
        profits = scenario_profits(legs, list(st), scenarios)
        min_fee_any = min_fee_any or any(p.min_fee_applied for p in profits)
        p_min = min(p.net for p in profits if p.kind == "MAIN") if main else ZERO
        cands.append(Candidate(tuple(st), k_hat, p_min, tuple(profits), tuple(excl)))
    admissible = [i for i, c in enumerate(cands) if c.admissible]
    checks["ROUNDING"] = (CheckStatus.PASS, f"{len(cands)} candidati enumerati")
    if mins and all(m is not None for m in mins):
        min_status = (CheckStatus.PASS, "puntate minime note e rispettate")
    else:
        min_status = (CheckStatus.UNKNOWN, "puntata minima sconosciuta")
    if not admissible:
        reasons = {e for c in cands for e in c.exclusions}
        checks["NET_PROFIT"] = (CheckStatus.FAIL, "nessun candidato ammissibile")
        if Exclusion.BELOW_MIN_STAKE in reasons:
            min_status = (CheckStatus.FAIL, "puntata sotto il minimo in ogni candidato ammissibile per capitale")
        within = any(c.capital <= total for c in cands)
        checks["CAPITAL"] = (CheckStatus.PASS, "esiste un candidato entro T") if within else \
            (CheckStatus.FAIL, "nessun candidato con capitale entro T")
        checks["MIN_STAKE"] = min_status
        return RoundingResult(RoundingStatus.DONE, tuple(cands), None, checks, min_fee_any)
    best = max(admissible, key=lambda i: (cands[i].p_min, -cands[i].capital, tuple(-s for s in cands[i].stakes)))
    chosen = cands[best]
    if chosen.capital > total:  # impossibile per costruzione: difesa in profondità
        raise AssertionError("candidato scelto oltre T")
    checks["CAPITAL"] = (CheckStatus.PASS, f"capitale {dec_text(chosen.capital)} ≤ {dec_text(total)}")
    checks["MIN_STAKE"] = min_status
    checks["NET_PROFIT"] = (CheckStatus.PASS, "profitto netto minimo > 0") if chosen.p_min > 0 else \
        (CheckStatus.FAIL, "profitto netto minimo ≤ 0 sulle puntate arrotondate")
    return RoundingResult(RoundingStatus.DONE, tuple(cands), best, checks, min_fee_any)
