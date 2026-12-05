"""Algoritmo K_top precedente (fino al commit b8a8c70): K_top sull'intero pool idoneo dell'evento.

Conservato **solo nei test** come termine di confronto per ADR-033 (K_top per ruleset): misura delle
opportunità recuperate e benchmark prima/dopo. Non è usato dal codice di produzione.
"""

from __future__ import annotations

from itertools import product

from football_quant.arbitrage.pool import Combination, canonical_legs, leg_eligible, rulesets_compatible, top_k
from football_quant.markets.spec import SELECTIONS_1X2


def legacy_global_combinations(quotes, configs, k) -> list[Combination]:
    pool = [q for q in quotes if leg_eligible(configs.get(q.bookmaker), q)]
    tops = {(s, side): top_k([q for q in pool if q.selection == s and q.side == side], configs, side, k)
            for s in SELECTIONS_1X2 for side in ("BACK", "LAY")}
    out: list[Combination] = []
    sa_excluded = sum(tops[(s, "BACK")].excluded for s in SELECTIONS_1X2)
    for legs in product(*(tops[(s, "BACK")].chosen for s in SELECTIONS_1X2)):
        if rulesets_compatible(legs, configs):
            out.append(Combination(canonical_legs(legs), sa_excluded))
    for s in SELECTIONS_1X2:
        excl = tops[(s, "BACK")].excluded + tops[(s, "LAY")].excluded
        for b, lay in product(tops[(s, "BACK")].chosen, tops[(s, "LAY")].chosen):
            if rulesets_compatible((b, lay), configs):
                out.append(Combination(canonical_legs((b, lay)), excl))
    return out
