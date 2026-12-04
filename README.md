# FOOTBALL QUANT — Arbitrage-Bet

Analisi delle quote del calcio europeo per il **rilevamento di arbitraggi** (1X2 come primo mercato).

> **Solo informativo e manuale.** Il sistema non piazza scommesse, non si collega a conti di gioco
> e non gestisce denaro.

**Stato: F0 — fondamenta (branch `claude/f0-foundations`).** Architettura di riferimento v0.2.1
approvata. F0 contiene tempi e provenienza, registro dei fatti e lineage, repository point-in-time,
contratto dei provider, outbox (sola scrittura), lease con heartbeat e fencing, migrazioni Alembic,
supporto SQLite e PostgreSQL, CI. **Non contiene** ancora motore di arbitraggio, segnali,
dashboard né Telegram (F1/F2).

**Dati: solo simulati.** Nessuna fonte reale è approvata né collegata; i dati simulati sono marcati
`SIMULATED` in ogni riga. Le fonti candidate sono in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)
e richiedono approvazione esplicita.

## Avvio rapido

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

fq db upgrade                          # schema (FQ_DATABASE_URL, default SQLite in data/)
fq simulate --cycles 3 --step 300      # cicli di ingestione su dati simulati, sotto lease
fq audit                               # audit di integrità della lineage
pytest                                 # test su SQLite
FQ_TEST_PG_URL=postgresql+psycopg://utente@host:5432/postgres pytest   # anche su PostgreSQL
```

Configurazione con variabili `FQ_*` o file `.env` (vedi [.env.example](.env.example)). Nessuna
credenziale è richiesta.

## Documentazione

- [Architettura v0.2.1](docs/ARCHITECTURE.md) · [ADR](docs/ADR.md) · [Modello dati](docs/DATA_MODEL.md) ·
  [Flussi](docs/FLOWS.md) · [Piano e criteri](docs/PLAN.md) · [Tracciabilità](docs/TRACEABILITY.md) ·
  [Criticità aperte](docs/OPEN_ISSUES.md)
- [Report F0](docs/F0_REPORT.md) · [Moduli F0](docs/modules/README.md)
- [Confronto delle fonti dati reali (da approvare)](docs/DATA_SOURCES.md)
- [Prototipo v0.1 (storico)](docs/PHASE1_ARBITRAGE.md): codice sul branch `claude/football-quant-phase1`
