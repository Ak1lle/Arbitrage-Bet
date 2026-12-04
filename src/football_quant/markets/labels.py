"""Etichette leggibili per selezioni ed esiti (dashboard e Telegram)."""

from __future__ import annotations

from football_quant.core.enums import MarketType
from football_quant.markets.spec import MarketSpec

_GENERIC = {
    "DRAW": "Pareggio", "OVER": "Over", "UNDER": "Under", "YES": "Sì", "NO": "No", "ODD": "Dispari", "EVEN": "Pari",
}


def selection_label(spec: MarketSpec, selection: str, home: str, away: str) -> str:
    mt = spec.market_type
    if selection == "HOME":
        name = home
    elif selection == "AWAY":
        name = away
    elif mt is MarketType.DOUBLE_CHANCE:
        return {"HOME_DRAW": "1X", "HOME_AWAY": "12", "DRAW_AWAY": "X2"}[selection]
    elif mt in (MarketType.TOTALS, MarketType.TEAM_TOTALS):
        return f"{_GENERIC[selection]} {spec.line:g}"
    elif mt is MarketType.EXACT_GOALS:
        return f"{selection} gol"
    else:
        return _GENERIC.get(selection, selection)
    if mt is MarketType.ASIAN_HANDICAP:
        line = spec.line if selection == "HOME" else -(spec.line or 0)
        return f"{name} {line:+g}" if spec.line else f"{name} (DNB)"
    if mt is MarketType.EURO_HANDICAP:
        line = spec.line if selection == "HOME" else -(spec.line or 0)
        return f"{name} {line:+g} (3 vie)"
    return name


OUTCOME_CODES = {"W": "vince", "L": "perde", "P": "rimborsata", "HW": "mezza vincita", "HL": "mezza perdita"}
