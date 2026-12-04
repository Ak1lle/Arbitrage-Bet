# Database

File: `src/football_quant/db/`. SQLAlchemy 2.0; SQLite in sviluppo (`sqlite:///data/football_quant.db`),
PostgreSQL in produzione cambiando `FQ_DATABASE_URL`. I datetime sono sempre UTC con fuso
(`UTCDateTime`: un datetime senza fuso è rifiutato in scrittura).

Schema completo: `db/models.py` (tabelle elencate in [PHASE1_ARBITRAGE.md §3](../PHASE1_ARBITRAGE.md)).

Scelte:
- **Append-only** per `odds_quotes`, `signal_history`, `arbitrage_opportunities`: nulla si cancella.
- **Tabellone corrente** (`odds_current`) separato dallo storico: il rilevamento legge una riga per
  chiave, lo storico conserva ogni variazione.
- **Provenienza** su ogni dato esterno: `source`, `source_updated_at`, `fetched_at`, `data_nature`,
  `ingestion_run_id`.
- `schema_info.version` per le future migrazioni (Alembic al passaggio a PostgreSQL).
