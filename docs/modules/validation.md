# Validation Engine

File: `src/football_quant/arbitrage/validation.py`. Un'opportunità è **VERIFIED** solo se nessun
controllo è FAIL. Tutte le opportunità (anche non verificate) sono salvate con i controlli.

| Controllo | FAIL quando |
|---|---|
| DATA_COMPLETE | manca timestamp o fonte su una quota |
| SAME_EVENT | gambe su eventi diversi o confidenza di identificazione < `FQ_MIN_ENTITY_CONFIDENCE` per le fonti usate |
| EVENT_STATE | fase cambiata, pre-match dopo il calcio d'inizio, evento non giocabile |
| SAME_MARKET | quote non corrispondenti all'insieme, periodi o liquidazioni diverse |
| SAME_LINE | linee diverse sullo stesso mercato |
| RULES_COMPATIBLE | profili di regolamento dei bookmaker diversi |
| DATA_NATURE | dati reali e simulati combinati |
| QUOTES_FRESH | età > 120 s pre-match / 15 s live, timestamp mancante o nel futuro |
| QUOTES_ALIGNED | scarto tra le gambe > 90 s pre-match / 10 s live |
| AVAILABILITY | quota corrente assente, sospesa/chiusa o peggiorata |
| OUTCOMES_COMPLETE | esiste un risultato in cui tutte le gambe perdono |
| STAKE_LIMITS | limiti incompatibili (WARN se non forniti o se riducono il capitale) |
| NET_PROFIT | ROI minimo netto (commissioni, costi, arrotondamenti) < `FQ_MIN_NET_ROI` |
| PLAUSIBILITY | ROI lordo > `FQ_SUSPICIOUS_ROI` (probabile quota errata) |
| SINGLE_BOOKMAKER | (solo WARN) tutte le gambe dallo stesso bookmaker |

## Punteggio di qualità dei dati (0–100)
40 × freschezza (1 − età massima / età ammessa) + 10 × allineamento + 20 × confidenza di
identificazione + 10 se tutti i limiti sono noti + 10 con ≥ 2 fonti sull'evento (5 altrimenti)
+ 10 − 5 per avviso. Con almeno un FAIL il punteggio è limitato a 25. Misura la qualità del dato,
non la convenienza.
