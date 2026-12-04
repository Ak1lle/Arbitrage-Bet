# Signal Engine

File: `src/football_quant/signals/engine.py`.

Chiave: evento + fase + insieme di esiti. Contenuto: ID univoco (`SIG-…`), partita, mercato,
bookmaker, quote, quote nette, puntate teoriche (esatte e arrotondate), Σ 1/quota, margine, ROI e
profitto minimi, capitale, qualità dati, natura dei dati, timestamp, scadenza, stato, versione,
motivazione.

| Transizione | Quando |
|---|---|
| → ACTIVE | prima opportunità VERIFIED per la chiave |
| ACTIVE/UPDATED → UPDATED | cambiano bookmaker o quote, o il ROI varia ≥ `FQ_UPDATE_ROI_THRESHOLD` |
| (nessun evento) | stessa opportunità confermata: si estende solo la scadenza |
| → REVOKED | l'opportunità non è più verificata (motivo = controlli falliti) o non esiste più |
| → EXPIRED | scadenza superata, partita iniziata (segnale pre-match), evento concluso/rinviato |

Scadenza = minimo tra ora + TTL (300 s pre-match / 30 s live), timestamp di ogni quota + età
massima ammessa, calcio d'inizio − 60 s (pre-match). Se riappare dopo una revoca nasce un nuovo
segnale. Ogni transizione è scritta in `signal_history` e accodata per Telegram.
