"""Regole di liquidazione: dato un risultato del periodo, quanto rende una selezione.

`Outcome.win` e `Outcome.refund` sono frazioni della puntata: la parte vinta (pagata alla quota)
e la parte rimborsata. La parte persa è `1 - win - refund`. Le linee asiatiche a quarto di gol
sono divise in due mezze puntate, come da regolamento standard.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from football_quant.core.enums import MarketType
from football_quant.markets.spec import MarketSpec

_CS_RE = re.compile(r"^(\d+)-(\d+)$")
_EG_RE = re.compile(r"^(\d+)(\+?)$")


class UnknownSelection(ValueError):
    pass


@dataclass(frozen=True)
class Outcome:
    win: float
    refund: float

    @property
    def loss(self) -> float:
        return 1.0 - self.win - self.refund

    def unit_return(self, effective_price: float) -> float:
        """Ritorno lordo per 1 unità puntata (puntata inclusa)."""
        return self.win * effective_price + self.refund

    @property
    def code(self) -> str:
        if self.win == 1:
            return "W"
        if self.refund == 1:
            return "P"
        if self.win == 0.5:
            return "HW"
        if self.refund == 0.5:
            return "HL"
        return "L"


WIN = Outcome(1.0, 0.0)
LOSS = Outcome(0.0, 0.0)
PUSH = Outcome(0.0, 1.0)


def _single(x4: int) -> Outcome:
    if x4 > 0:
        return WIN
    if x4 == 0:
        return PUSH
    return LOSS


def asian(x4: int) -> Outcome:
    """Esito asiatico dato il margine (gol + linea) espresso in quarti di gol."""
    if x4 % 2 == 0:
        return _single(x4)
    a, b = _single(x4 - 1), _single(x4 + 1)
    return Outcome((a.win + b.win) / 2, (a.refund + b.refund) / 2)


def _bool(flag: bool) -> Outcome:
    return WIN if flag else LOSS


def settle(spec: MarketSpec, selection: str, home: int, away: int) -> Outcome:
    """Liquida `selection` del mercato `spec` sul risultato (home, away) del periodo di riferimento."""
    mt = spec.market_type
    if mt is MarketType.MATCH_1X2:
        d = home - away
        return _pick(selection, {"HOME": d > 0, "DRAW": d == 0, "AWAY": d < 0})
    if mt is MarketType.DOUBLE_CHANCE:
        d = home - away
        return _pick(selection, {"HOME_DRAW": d >= 0, "HOME_AWAY": d != 0, "DRAW_AWAY": d <= 0})
    if mt is MarketType.EURO_HANDICAP:
        d = home - away + round(spec.line or 0)
        return _pick(selection, {"HOME": d > 0, "DRAW": d == 0, "AWAY": d < 0})
    if mt is MarketType.ASIAN_HANDICAP:
        x4 = 4 * (home - away) + spec.line4
        if selection == "HOME":
            return asian(x4)
        if selection == "AWAY":
            return asian(-x4)
        raise UnknownSelection(selection)
    if mt in (MarketType.TOTALS, MarketType.TEAM_TOTALS):
        if mt is MarketType.TOTALS:
            goals = home + away
        else:
            goals = home if spec.team == "HOME" else away
        x4 = 4 * goals - spec.line4
        if selection == "OVER":
            return asian(x4)
        if selection == "UNDER":
            return asian(-x4)
        raise UnknownSelection(selection)
    if mt is MarketType.BTTS:
        both = home > 0 and away > 0
        return _pick(selection, {"YES": both, "NO": not both})
    if mt is MarketType.ODD_EVEN:
        odd = (home + away) % 2 == 1
        return _pick(selection, {"ODD": odd, "EVEN": not odd})
    if mt is MarketType.CORRECT_SCORE:
        m = _CS_RE.match(selection)
        if not m:
            raise UnknownSelection(selection)
        return _bool(int(m.group(1)) == home and int(m.group(2)) == away)
    if mt is MarketType.EXACT_GOALS:
        m = _EG_RE.match(selection)
        if not m:
            raise UnknownSelection(selection)
        n, plus = int(m.group(1)), m.group(2) == "+"
        total = home + away
        return _bool(total >= n if plus else total == n)
    raise UnknownSelection(f"{mt}:{selection}")


def _pick(selection: str, table: dict[str, bool]) -> Outcome:
    if selection not in table:
        raise UnknownSelection(selection)
    return _bool(table[selection])


def score_scenarios(max_goals: int = 10) -> list[tuple[int, int]]:
    """Risultati possibili usati per verificare la copertura degli esiti.

    Griglia 0..max_goals per squadra più alcuni risultati "di coda" oltre la griglia, così che un
    insieme di esiti che copre solo risultati elencati (es. risultato esatto) risulti incompleto.
    """
    grid = [(h, a) for h in range(max_goals + 1) for a in range(max_goals + 1)]
    tail = max_goals + 1
    return grid + [(tail, 0), (0, tail), (tail, tail), (tail, 1), (1, tail)]
