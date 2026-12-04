"""Normalizzazione dei mercati: dal vocabolario del provider alla `MarketSpec` canonica.

Regole:
- Ciò che non è riconosciuto con certezza produce `NormalizationError` (finisce in quarantena):
  mai indovinare.
- Le linee di handicap sono sempre convertite al punto di vista della squadra di casa. Se il
  provider non dice a quale squadra si riferisce la linea, la quota è rifiutata.
- "Draw No Bet" è normalizzato come handicap asiatico 0 (liquidazione identica: pareggio = rimborso).
- Periodo e inclusione dei supplementari fanno parte della chiave: non si mescolano mai.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from football_quant.core.enums import MarketType, Period, Settlement
from football_quant.core.text import normalize_name
from football_quant.markets.spec import InvalidMarketSpec, MarketSpec


class NormalizationError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class RawMarket:
    """Quota grezza come la descrive il provider (dopo la sola traduzione dei campi)."""

    market: str
    selection: str
    line: float | None = None
    period: str | None = None
    line_team: str | None = None  # "HOME"/"AWAY": squadra a cui si applica la linea di handicap
    includes_extra_time: bool = False


@dataclass(frozen=True)
class NormalizedSelection:
    spec: MarketSpec
    selection: str


def _k(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


_PERIODS = {
    **dict.fromkeys(["", "ft", "full time", "fulltime", "match", "regular time", "90", "90 min"], Period.FULL_TIME),
    **dict.fromkeys(["1h", "h1", "1st half", "first half", "ht", "1° tempo", "primo tempo"], Period.FIRST_HALF),
    **dict.fromkeys(["2h", "h2", "2nd half", "second half", "2° tempo", "secondo tempo"], Period.SECOND_HALF),
}

# market raw -> (tipo, squadra implicita, è draw-no-bet)
_MARKETS: dict[str, tuple[MarketType, str | None, bool]] = {}


def _reg(names: list[str], mt: MarketType, team: str | None = None, dnb: bool = False) -> None:
    for n in names:
        _MARKETS[_k(n)] = (mt, team, dnb)


_reg(["1x2", "match result", "full time result", "match odds", "3-way result", "esito finale", "match winner 3-way"], MarketType.MATCH_1X2)
_reg(["double chance", "doppia chance"], MarketType.DOUBLE_CHANCE)
_reg(["over/under", "under/over", "total goals", "totals", "goals over/under", "asian total", "asian totals", "goal line"], MarketType.TOTALS)
_reg(["team total", "team totals", "team goals over/under"], MarketType.TEAM_TOTALS)
_reg(["home team over/under", "home team total goals", "home total"], MarketType.TEAM_TOTALS, team="HOME")
_reg(["away team over/under", "away team total goals", "away total"], MarketType.TEAM_TOTALS, team="AWAY")
_reg(["both teams to score", "btts", "gg/ng", "goal/no goal"], MarketType.BTTS)
_reg(["european handicap", "3-way handicap", "handicap 3-way", "handicap (3 way)", "handicap europeo"], MarketType.EURO_HANDICAP)
_reg(["asian handicap", "ah", "handicap asiatico"], MarketType.ASIAN_HANDICAP)
_reg(["draw no bet", "dnb"], MarketType.ASIAN_HANDICAP, dnb=True)
_reg(["correct score", "exact score", "risultato esatto"], MarketType.CORRECT_SCORE)
_reg(["odd/even", "total goals odd/even", "pari/dispari"], MarketType.ODD_EVEN)
_reg(["exact goals", "exact total goals", "number of goals", "numero gol"], MarketType.EXACT_GOALS)

_HOME = {"1", "home", "h"}
_AWAY = {"2", "away", "a"}
_DRAW = {"x", "draw", "d", "tie"}
_DC = {
    **dict.fromkeys(["1x", "x1", "home/draw", "home or draw"], "HOME_DRAW"),
    **dict.fromkeys(["12", "21", "home/away", "home or away"], "HOME_AWAY"),
    **dict.fromkeys(["x2", "2x", "draw/away", "draw or away"], "DRAW_AWAY"),
}
_OU = {**dict.fromkeys(["over", "o", "more"], "OVER"), **dict.fromkeys(["under", "u", "less"], "UNDER")}
_YN = {**dict.fromkeys(["yes", "y", "gg", "si"], "YES"), **dict.fromkeys(["no", "n", "ng"], "NO")}
_OE = {**dict.fromkeys(["odd", "dispari"], "ODD"), **dict.fromkeys(["even", "pari"], "EVEN")}
_OU_INLINE = re.compile(r"^(over|under|o|u)\s*\(?([+-]?\d+(?:\.\d+)?)\)?$")
_CS = re.compile(r"^(\d+)\s*[-:]\s*(\d+)$")
_EG = re.compile(r"^(\d+)\s*(\+|or more)?$")


def _side(sel: str, home_name: str | None, away_name: str | None, allow_draw: bool) -> str:
    s = _k(sel)
    if s in _HOME:
        return "HOME"
    if s in _AWAY:
        return "AWAY"
    if allow_draw and s in _DRAW:
        return "DRAW"
    norm = normalize_name(sel)
    home_n = normalize_name(home_name) if home_name else None
    away_n = normalize_name(away_name) if away_name else None
    if home_n and norm == home_n and norm != away_n:
        return "HOME"
    if away_n and norm == away_n and norm != home_n:
        return "AWAY"
    raise NormalizationError("UNKNOWN_SELECTION", f"selezione non riconosciuta: {sel!r}")


def normalize(raw: RawMarket, home_name: str | None = None, away_name: str | None = None) -> NormalizedSelection:
    key = _k(raw.market)
    if key not in _MARKETS:
        raise NormalizationError("UNKNOWN_MARKET", f"mercato non riconosciuto: {raw.market!r}")
    mt, implied_team, dnb = _MARKETS[key]

    period = _PERIODS.get(_k(raw.period or ""))
    if period is None:
        raise NormalizationError("UNKNOWN_PERIOD", f"periodo non riconosciuto: {raw.period!r}")
    settlement = Settlement.INCLUDING_EXTRA_TIME if raw.includes_extra_time else Settlement.REGULAR_TIME
    if settlement is Settlement.INCLUDING_EXTRA_TIME and period is not Period.FULL_TIME:
        raise NormalizationError("INVALID_SETTLEMENT", "supplementari ammessi solo sull'intera partita")

    sel = raw.selection
    line = raw.line
    team: str | None = None

    try:
        if mt is MarketType.MATCH_1X2:
            _no_line(line)
            selection = _side(sel, home_name, away_name, allow_draw=True)
        elif mt is MarketType.DOUBLE_CHANCE:
            _no_line(line)
            selection = _DC.get(_k(sel)) or _fail(sel)
        elif mt in (MarketType.TOTALS, MarketType.TEAM_TOTALS):
            s = _k(sel)
            m = _OU_INLINE.match(s)
            if m:
                inline = float(m.group(2))
                if line is not None and abs(line - inline) > 1e-9:
                    raise NormalizationError("LINE_CONFLICT", f"linea {line} diversa da quella nella selezione {sel!r}")
                line, s = inline, m.group(1)
            selection = _OU.get(s) or _fail(sel)
            if line is None:
                raise NormalizationError("MISSING_LINE", "linea dei totali mancante")
            if mt is MarketType.TEAM_TOTALS:
                team = implied_team or (raw.line_team.upper() if raw.line_team else None)
                if team not in ("HOME", "AWAY"):
                    raise NormalizationError("UNKNOWN_TEAM", "squadra del totale non specificata")
        elif mt is MarketType.BTTS:
            _no_line(line)
            selection = _YN.get(_k(sel)) or _fail(sel)
        elif mt is MarketType.ODD_EVEN:
            _no_line(line)
            selection = _OE.get(_k(sel)) or _fail(sel)
        elif mt is MarketType.ASIAN_HANDICAP and dnb:
            if line not in (None, 0, 0.0):
                raise NormalizationError("LINE_CONFLICT", "Draw No Bet con linea diversa da 0")
            line = 0.0
            selection = _side(sel, home_name, away_name, allow_draw=False)
        elif mt in (MarketType.ASIAN_HANDICAP, MarketType.EURO_HANDICAP):
            selection = _side(sel, home_name, away_name, allow_draw=mt is MarketType.EURO_HANDICAP)
            if line is None:
                raise NormalizationError("MISSING_LINE", "linea di handicap mancante")
            if raw.line_team is None:
                raise NormalizationError("LINE_PERSPECTIVE_UNKNOWN", "non è indicato a quale squadra si applica la linea")
            lt = raw.line_team.upper()
            if lt not in ("HOME", "AWAY"):
                raise NormalizationError("LINE_PERSPECTIVE_UNKNOWN", f"line_team non valido: {raw.line_team!r}")
            line = line if lt == "HOME" else -line
        elif mt is MarketType.CORRECT_SCORE:
            _no_line(line)
            m = _CS.match(_k(sel))
            if not m:
                raise NormalizationError("UNSUPPORTED_SELECTION", f"selezione di risultato esatto non supportata: {sel!r}")
            selection = f"{int(m.group(1))}-{int(m.group(2))}"
        elif mt is MarketType.EXACT_GOALS:
            _no_line(line)
            m = _EG.match(_k(sel))
            if not m:
                raise NormalizationError("UNSUPPORTED_SELECTION", f"selezione numero gol non supportata: {sel!r}")
            selection = f"{int(m.group(1))}{'+' if m.group(2) else ''}"
        else:  # pragma: no cover - tutti i tipi sono gestiti sopra
            raise NormalizationError("UNKNOWN_MARKET", str(mt))
        spec = MarketSpec(mt, period, line, team, settlement)
    except InvalidMarketSpec as exc:
        raise NormalizationError("INVALID_LINE", str(exc)) from exc
    return NormalizedSelection(spec, selection)


def _no_line(line: float | None) -> None:
    if line is not None:
        raise NormalizationError("UNEXPECTED_LINE", f"linea {line} su un mercato senza linea")


def _fail(sel: str) -> str:
    raise NormalizationError("UNKNOWN_SELECTION", f"selezione non riconosciuta: {sel!r}")
