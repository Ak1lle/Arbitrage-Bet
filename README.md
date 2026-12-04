# FOOTBALL QUANT — Arbitrage-Bet

Piattaforma di analisi delle quote del calcio europeo per il **rilevamento di arbitraggi**,
con dashboard Streamlit e notifiche Telegram.

> **Solo informativo e manuale.** Il sistema non piazza scommesse, non si collega a conti di
> gioco e non gestisce denaro. Le "puntate" mostrate sono distribuzioni teoriche in unità.

**Stato: Fase 1 (MVP) completata su DATI SIMULATI.** Nessun provider reale è collegato:
tutti i dati provengono dal simulatore e sono marcati `SIMULATED` ovunque (database, dashboard,
Telegram). L'integrazione di fonti reali richiede un confronto delle fonti e la tua approvazione
(vedi [docs/ARCHITECTURE.md §8](docs/ARCHITECTURE.md)).

## Avvio rapido

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

fq simulate --cycles 30 --step 20     # 30 cicli simulati, 20 s simulati tra un ciclo e l'altro
fq dashboard                          # http://localhost:8501
pytest                                # test automatici
```

Configurazione con variabili `FQ_*` o file `.env` (vedi [.env.example](.env.example)).
Senza `FQ_TELEGRAM_ENABLED=true`, `FQ_TELEGRAM_BOT_TOKEN` e `FQ_TELEGRAM_CHAT_ID` le notifiche
sono in **dry-run**: il testo è registrato nel database ma non inviato.

## Documentazione

- [Architettura generale e piano](docs/ARCHITECTURE.md)
- [Confronto delle fonti dati reali (da approvare)](docs/DATA_SOURCES.md)
- [Fase 1 — motore di arbitraggio: architettura, file, schema, piano, stato](docs/PHASE1_ARBITRAGE.md)
- Moduli: [collector](docs/modules/collectors.md) · [mercati](docs/modules/markets.md) ·
  [arbitraggio](docs/modules/arbitrage.md) · [validazione](docs/modules/validation.md) ·
  [segnali](docs/modules/signals.md) · [simulatore](docs/modules/simulator.md) ·
  [database](docs/modules/database.md) · [dashboard](docs/modules/dashboard.md) ·
  [telegram](docs/modules/telegram.md) · [provider](docs/modules/providers.md)
