# Market Normalizer

File: `src/football_quant/markets/`.

## MarketSpec (`spec.py`)
Identità di un mercato: `tipo | periodo | linea | squadra | liquidazione`, es.
`ASIAN_HANDICAP|FT|-0.25|-|REGULAR_TIME`. Due quote si confrontano solo con la stessa chiave.
- Linea sempre dal punto di vista della squadra di casa.
- Linee in multipli di 0.25 (totali, handicap asiatico), intere (handicap europeo).
- Periodo: `FT` (90'), `H1`, `H2`. Liquidazione: `REGULAR_TIME` o `INCL_EXTRA_TIME`.

## Esiti canonici
| Tipo | Esiti |
|---|---|
| MATCH_1X2 | HOME, DRAW, AWAY |
| DOUBLE_CHANCE | HOME_DRAW, HOME_AWAY, DRAW_AWAY |
| TOTALS / TEAM_TOTALS | OVER, UNDER |
| BTTS | YES, NO |
| EURO_HANDICAP | HOME, DRAW, AWAY |
| ASIAN_HANDICAP (incl. Draw No Bet = linea 0) | HOME, AWAY |
| ODD_EVEN | ODD, EVEN |
| CORRECT_SCORE | "h-a" |
| EXACT_GOALS | "0", "1", …, "N+" |

## Normalizzazione (`normalizer.py`)
Dizionari di sinonimi per mercati, periodi ed esiti, nomi delle squadre come esiti, linee
indicate nell'esito ("Over 2.5"), conversione della linea dalla prospettiva dell'ospite a quella
di casa. Errori espliciti (codice in quarantena): `UNKNOWN_MARKET`, `UNKNOWN_SELECTION`,
`UNKNOWN_PERIOD`, `MISSING_LINE`, `INVALID_LINE`, `LINE_CONFLICT`, `UNEXPECTED_LINE`,
`LINE_PERSPECTIVE_UNKNOWN`, `UNSUPPORTED_SELECTION` (es. "Any Other"), `INVALID_SETTLEMENT`.

## Liquidazione (`settlement.py`)
`settle(spec, esito, gol_casa, gol_ospite) -> Outcome(win, refund)`: vincita, rimborso, mezze
vincite/perdite (linee a quarto divise in due mezze puntate). Usata sia dal simulatore (quote eque)
sia dalla validazione (copertura e profitto per esito).

## Insiemi di copertura (`covers.py`)
Combinazioni candidate a coprire ogni risultato, sempre con stesso periodo e liquidazione:
mercato singolo con tutti gli esiti; doppia chance + esito complementare 1X2; numero esatto di gol
`0..N-1` + `N+`. La completezza reale è comunque verificata su tutti i risultati possibili.
