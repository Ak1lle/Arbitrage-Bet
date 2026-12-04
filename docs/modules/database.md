# database

## Tipi (`db/types.py`)
- `UTCDateTime`: SQLite → testo a larghezza fissa; PostgreSQL → `timestamptz`. Naive rifiutati.
- `DecimalType`: SQLite → stringa canonica; PostgreSQL → `NUMERIC(28,10)`. Float rifiutati.
- Enumerazioni: `VARCHAR` + `CHECK` con nome della colonna (stesso comportamento sui due database).

## Motore (`db/engine.py`)
SQLite: `PRAGMA foreign_keys=ON`, `busy_timeout=30000`, WAL, autocommit del driver disattivato e
`BEGIN IMMEDIATE` a ogni transazione (un solo scrittore; versione minima 3.25 per le funzioni finestra).
PostgreSQL: driver `psycopg` 3.

## Schema (`db/models.py`, migrazione `0001_f0_foundations`)
- Riferimento: competizioni, squadre e alias, bookmaker, fonti (con `approval_status`), versioni di configurazione.
- Ciclo: `cycle_lease`, `cycle`, `simulation_run`, `ingestion_run` (indice parziale univoco
  `(source_id, request_fingerprint, response_hash) WHERE outcome='STORED'`), `quarantine_item`.
- Lineage: `fact_registry`, `decision` (UNIQUE `(id, decision_at)`), `decision_input`
  (FK composite verso decisione e registro, CHECK `available_at <= decision_at`), `integrity_audit_run`.
- Fatti: `event`, `event_external_ref`, `event_state_fact`, `odds_quote_fact`, `result_fact`. Ogni
  tabella di fatti ha il blocco di provenienza (DATA_MODEL §1) con FK `(fact_uid, fact_table)` e
  `(fact_uid, available_at)` verso il registro e i CHECK: tabella corretta, `available_at ≥ fetched_at`,
  coerenza `observed_at`/stato, REAL ⇒ fonte, SIMULATED ⇒ simulation_run, ESTIMATED ⇒ decisione.
- Segnali e outbox (solo schema): `signal`, `signal_version`, `allowed_signal_transition` (popolata
  dalla migrazione), `signal_transition` (FK sulla coppia ammessa), `outbox_event`, `delivery`, `delivery_attempt`.

## Trigger (`db/ddl.py`)
- Append-only (UPDATE/DELETE → errore `append-only: <tabella>`) su registro, fatti, decisioni,
  input, versioni e transizioni del segnale.
- Fencing su `decision`: se `cycle_id` è valorizzato, `fencing_token` deve coincidere con il token
  corrente della lease del ciclo.

## Migrazioni
`fq db upgrade` / `fq db downgrade`; programmaticamente `football_quant.db.migrate.upgrade(engine)`.
Il test AC-F0-02 verifica andata/ritorno e che lo schema migrato coincida con i metadati.
