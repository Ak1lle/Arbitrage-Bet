# Telegram

File: `src/football_quant/notify/`.

- `formatter.py`: messaggio HTML con partita, competizione, calcio d'inizio, fase, mercato, per
  ogni gamba esito/quota/bookmaker/commissione/puntata indicativa, ROI teorico e profitto minimo,
  Σ 1/quota, margine, qualità, scadenza, stato e versione, ID, motivazione, avviso "solo informativo"
  e tag **[DATI SIMULATI]** quando serve. Tipi: nuovo, aggiornato, revocato, scaduto.
- `telegram.py`: client `sendMessage` minimale (urllib), trasporto iniettabile, token mai mostrato
  in `repr`, gestione di errori di rete e `retry_after` (HTTP 429).
- `dispatcher.py`: outbox. Ogni voce di storico → una notifica (vincolo unico). Senza
  configurazione → `DRY_RUN`; errori → nuovo tentativo al ciclo successivo, `FAILED` dopo 5.

Configurazione: `FQ_TELEGRAM_ENABLED=true`, `FQ_TELEGRAM_BOT_TOKEN`, `FQ_TELEGRAM_CHAT_ID` (solo
in `.env` o variabili d'ambiente). L'invio reale non è stato provato in questa fase: i test usano un
trasporto finto.
