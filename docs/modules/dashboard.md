# Dashboard

Avvio: `fq dashboard` (o `streamlit run src/football_quant/dashboard/app.py`). Sola lettura.
Banner rosso fisso quando i dati non sono reali. Età e scadenze sono calcolate rispetto
all'ultimo ciclo registrato (con la simulazione l'orologio può differire dall'ora reale).

| Pagina | Contenuto |
|---|---|
| Overview | segnali aperti (live / pre-match), opportunità dell'ultimo ciclo, stato e disponibilità dei provider, quarantena |
| Live Opportunities / Pre-Match Opportunities | segnali aperti ordinati per ROI netto minimo, qualità, aggiornamento; dettaglio con gambe, puntate, profitto per esito, controlli, storico; tutte le opportunità dell'ultimo ciclo con i controlli falliti |
| Matches | eventi con fase, punteggio, numero di quote, nomi per fonte e confidenza; tabellone quote per mercato |
| Bookmakers | commissione, regolamento, quote disponibili, limiti, ultimo aggiornamento, margine medio 1X2, presenza nei segnali |
| Historical Signals | tutti i segnali (inclusi revocati e scaduti) con filtri e dettaglio |
| Performance | segnali per stato/fase/mercato, durata, motivi di revoca, verificate vs non verificate, distribuzione del ROI (tutto teorico) |
| Settings | configurazione senza segreti, provider disponibili, stato Telegram, ultime notifiche |

Query in `dashboard/queries.py`; ogni pagina è testata con `streamlit.testing` (AppTest).
