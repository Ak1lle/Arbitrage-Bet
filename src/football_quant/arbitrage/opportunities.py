"""Chiavi deterministiche delle opportunità (M10, AC-F1-08)."""

from __future__ import annotations

from football_quant.core.canonical import canonical_hash
from football_quant.markets.spec import selection_rank


def leg_slot_key(slot: tuple[str, str, str]) -> tuple:
    bookmaker, selection, side = slot
    return (selection_rank(selection), side, bookmaker)


def opportunity_key(event_id: int, market: str, period: str, structure: str,
                    slots: list[tuple[str, str, str]]) -> str:
    """Hash canonico di (evento, mercato, periodo, struttura, gambe ordinate (bookmaker, selezione, lato))."""
    legs = [list(s) for s in sorted(slots, key=leg_slot_key)]
    return canonical_hash({"event_id": event_id, "market": market, "period": period, "structure": structure,
                           "legs": legs})
