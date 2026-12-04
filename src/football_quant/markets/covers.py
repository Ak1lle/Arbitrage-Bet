"""Insiemi di copertura: combinazioni di selezioni candidate a coprire tutti i risultati possibili.

Solo combinazioni con stesso periodo e stessa regola di liquidazione. Tipi:
- SINGLE_MARKET: tutte le selezioni di un mercato a esiti fissi (2, 3 o più esiti).
- DC_1X2: doppia chance + esito complementare del 1X2 (es. 1X + 2), stesso periodo e regola.
- EXACT_GOALS: 0, 1, ..., N-1 e "N+" (anche da bookmaker diversi: la selezione "3" si liquida
  allo stesso modo ovunque, mentre "N+" è una selezione distinta per ogni N).

Il risultato esatto non genera insiemi: senza un esito "altro risultato" con definizione identica
non esiste una partizione completa. La completezza reale è comunque verificata sui risultati
possibili dal Validation Engine.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from football_quant.core.enums import MarketType
from football_quant.markets.spec import MarketSpec


@dataclass(frozen=True)
class CoverLeg:
    spec: MarketSpec
    selection: str

    @property
    def key(self) -> str:
        return f"{self.spec.key}#{self.selection}"


@dataclass(frozen=True)
class CoverSet:
    kind: str
    legs: tuple[CoverLeg, ...]

    @property
    def key(self) -> str:
        return f"{self.kind}::" + "||".join(sorted(leg.key for leg in self.legs))

    @property
    def label(self) -> str:
        specs = []
        for leg in self.legs:
            if leg.spec.label not in specs:
                specs.append(leg.spec.label)
        return " + ".join(specs)


_DC_COMPLEMENT = {"HOME_DRAW": "AWAY", "DRAW_AWAY": "HOME", "HOME_AWAY": "DRAW"}


def candidate_covers(available: set[tuple[MarketSpec, str]]) -> list[CoverSet]:
    by_spec: dict[MarketSpec, set[str]] = defaultdict(set)
    for spec, sel in available:
        by_spec[spec].add(sel)

    covers: list[CoverSet] = []
    for spec, sels in by_spec.items():
        fixed = spec.fixed_selections
        if fixed and set(fixed) <= sels:
            covers.append(CoverSet("SINGLE_MARKET", tuple(CoverLeg(spec, s) for s in fixed)))

    for spec, sels in by_spec.items():
        if spec.market_type is not MarketType.DOUBLE_CHANCE:
            continue
        x12 = MarketSpec(MarketType.MATCH_1X2, spec.period, None, None, spec.settlement)
        for dc_sel, comp in _DC_COMPLEMENT.items():
            if dc_sel in sels and comp in by_spec.get(x12, set()):
                covers.append(CoverSet("DC_1X2", (CoverLeg(spec, dc_sel), CoverLeg(x12, comp))))

    for spec, sels in by_spec.items():
        if spec.market_type is not MarketType.EXACT_GOALS:
            continue
        for sel in sels:
            if not sel.endswith("+"):
                continue
            n = int(sel[:-1])
            needed = [str(i) for i in range(n)]
            if all(x in sels for x in needed):
                legs = tuple(CoverLeg(spec, x) for x in needed) + (CoverLeg(spec, sel),)
                covers.append(CoverSet("EXACT_GOALS", legs))
    covers.sort(key=lambda c: c.key)
    return covers
