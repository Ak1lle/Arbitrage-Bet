"""Mercati riconosciuti e abilitazione (ADR-004, M9, AC-F1-13). In F1 è abilitato solo 1X2 FT_REGULAR."""

from __future__ import annotations

from football_quant.core.enums import MarketType, Period

#: Selezioni 1X2 in ordine canonico (H, D, A).
SELECTIONS_1X2: tuple[str, ...] = ("HOME", "DRAW", "AWAY")
SELECTION_ORDER: dict[str, int] = {s: i for i, s in enumerate(SELECTIONS_1X2)}

#: Mercati abilitati alla valutazione in F1 (seminati in market_def dalla migrazione 0002).
F1_ENABLED_MARKETS: frozenset[tuple[str, str]] = frozenset({(MarketType.MATCH_1X2.value, Period.FT_REGULAR.value)})


def selection_rank(selection: str) -> int:
    try:
        return SELECTION_ORDER[selection]
    except KeyError as exc:
        raise ValueError(f"selezione 1X2 sconosciuta: {selection!r}") from exc
