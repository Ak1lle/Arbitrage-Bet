"""Specifica canonica di un mercato.

Due quote sono confrontabili solo se hanno la stessa `MarketSpec`, cioè stesso tipo, periodo,
linea (dal punto di vista della squadra di casa), squadra (per i totali di squadra) e regola di
liquidazione. La chiave testuale `key` è salvata nel database.
"""

from __future__ import annotations

from dataclasses import dataclass

from football_quant.core.enums import MarketType, Period, Settlement

_FIXED_SELECTIONS: dict[MarketType, tuple[str, ...]] = {
    MarketType.MATCH_1X2: ("HOME", "DRAW", "AWAY"),
    MarketType.DOUBLE_CHANCE: ("HOME_DRAW", "HOME_AWAY", "DRAW_AWAY"),
    MarketType.TOTALS: ("OVER", "UNDER"),
    MarketType.TEAM_TOTALS: ("OVER", "UNDER"),
    MarketType.BTTS: ("YES", "NO"),
    MarketType.EURO_HANDICAP: ("HOME", "DRAW", "AWAY"),
    MarketType.ASIAN_HANDICAP: ("HOME", "AWAY"),
    MarketType.ODD_EVEN: ("ODD", "EVEN"),
}

# Mercati con insieme di esiti aperto (le selezioni dipendono dal bookmaker).
OPEN_MARKETS = {MarketType.CORRECT_SCORE, MarketType.EXACT_GOALS}

_LINE_QUARTER = {MarketType.TOTALS, MarketType.TEAM_TOTALS, MarketType.ASIAN_HANDICAP}
_LINE_INTEGER = {MarketType.EURO_HANDICAP}

_LABELS = {
    MarketType.MATCH_1X2: "1X2",
    MarketType.DOUBLE_CHANCE: "Doppia chance",
    MarketType.TOTALS: "Over/Under",
    MarketType.TEAM_TOTALS: "Over/Under squadra",
    MarketType.BTTS: "Entrambe segnano (BTTS)",
    MarketType.EURO_HANDICAP: "Handicap europeo",
    MarketType.ASIAN_HANDICAP: "Handicap asiatico",
    MarketType.CORRECT_SCORE: "Risultato esatto",
    MarketType.ODD_EVEN: "Pari/Dispari",
    MarketType.EXACT_GOALS: "Numero esatto di gol",
}
_PERIOD_LABELS = {Period.FULL_TIME: "90'", Period.FIRST_HALF: "1° tempo", Period.SECOND_HALF: "2° tempo"}


class InvalidMarketSpec(ValueError):
    pass


@dataclass(frozen=True)
class MarketSpec:
    market_type: MarketType
    period: Period = Period.FULL_TIME
    line: float | None = None
    team: str | None = None  # "HOME" / "AWAY" solo per TEAM_TOTALS
    settlement: Settlement = Settlement.REGULAR_TIME

    def __post_init__(self) -> None:
        mt = self.market_type
        if mt in _LINE_QUARTER or mt in _LINE_INTEGER:
            if self.line is None:
                raise InvalidMarketSpec(f"{mt}: linea obbligatoria")
            if mt in _LINE_QUARTER and abs(self.line * 4 - round(self.line * 4)) > 1e-9:
                raise InvalidMarketSpec(f"{mt}: linea {self.line} non multipla di 0.25")
            if mt in _LINE_INTEGER and abs(self.line - round(self.line)) > 1e-9:
                raise InvalidMarketSpec(f"{mt}: linea {self.line} non intera")
            # normalizza -0.0 e rappresentazioni float
            object.__setattr__(self, "line", round(self.line * 4) / 4 + 0.0)
        elif self.line is not None:
            raise InvalidMarketSpec(f"{mt}: il mercato non ha linea")
        if mt in (MarketType.TOTALS, MarketType.TEAM_TOTALS) and self.line is not None and self.line < 0:
            raise InvalidMarketSpec("linea dei totali negativa")
        if mt is MarketType.TEAM_TOTALS:
            if self.team not in ("HOME", "AWAY"):
                raise InvalidMarketSpec("TEAM_TOTALS richiede team HOME o AWAY")
        elif self.team is not None:
            raise InvalidMarketSpec(f"{mt}: team non ammesso")

    @property
    def line4(self) -> int:
        """Linea in quarti di gol (intero), per calcoli esatti."""
        assert self.line is not None
        return round(self.line * 4)

    @property
    def key(self) -> str:
        line = "-" if self.line is None else f"{self.line:+.2f}"
        return f"{self.market_type}|{self.period}|{line}|{self.team or '-'}|{self.settlement}"

    @classmethod
    def from_key(cls, key: str) -> MarketSpec:
        mt, period, line, team, settlement = key.split("|")
        return cls(
            market_type=MarketType(mt),
            period=Period(period),
            line=None if line == "-" else float(line),
            team=None if team == "-" else team,
            settlement=Settlement(settlement),
        )

    @property
    def fixed_selections(self) -> tuple[str, ...] | None:
        return _FIXED_SELECTIONS.get(self.market_type)

    @property
    def label(self) -> str:
        parts = [_LABELS[self.market_type]]
        if self.team:
            parts.append("casa" if self.team == "HOME" else "trasferta")
        if self.line is not None:
            if self.market_type in (MarketType.ASIAN_HANDICAP, MarketType.EURO_HANDICAP):
                parts.append(f"{self.line:+g} (casa)")
            else:
                parts.append(f"{self.line:g}")
        parts.append(f"[{_PERIOD_LABELS[self.period]}")
        if self.settlement is Settlement.INCLUDING_EXTRA_TIME:
            parts[-1] += ", supplementari inclusi"
        parts[-1] += "]"
        return " ".join(parts)
