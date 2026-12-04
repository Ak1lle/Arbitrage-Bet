# Report F0 — fondamenta

Data: 2026-12-04 · Branch: `claude/f0-foundations` · Architettura di riferimento: v0.2.1 (approvata).

## 1. Cosa è stato eseguito e dove

Risultati da esecuzioni locali nel container di sviluppo **e** dal primo run del workflow CI su
GitHub Actions (run 47395295844, commit `d59c14e`, tutti i job `success`):

| Job CI | Esito |
|---|---|
| `lint` (ruff, Python 3.12) | success |
| `sqlite` Python 3.11 / 3.12 / 3.13 | 93 passati, 1 saltato ciascuno; smoke CLI con audit `ok: true` |
| `postgres` (servizio `postgres:16`, Python 3.12) | 148 passati, 1 saltato; smoke CLI su PostgreSQL con audit `ok: true` |

Esecuzioni locali:

| Esecuzione | Ambiente | Esito |
|---|---|---|
| `ruff check src tests` | Python 3.13 | nessun problema |
| `pytest` con SQLite e PostgreSQL | Python 3.13.18, SQLite 3.53.1, PostgreSQL 16.15 | **148 passati, 1 saltato** (in 28,6 s) |
| `pytest` con SQLite e PostgreSQL | Python 3.11 (venv separato), SQLite 3.45.1, PostgreSQL 16.15 | **148 passati, 1 saltato** |
| `pytest` solo SQLite (senza `FQ_TEST_PG_URL`) | Python 3.13 | **93 passati, 1 saltato** |
| Test di lease e ingestione ripetuti 5 volte | Python 3.13, entrambi i database | 5/5 run con 38 passati |
| CLI: `fq db upgrade` → `fq simulate --cycles 2 --step 300` → `fq audit` | SQLite e PostgreSQL | 2 cicli COMPLETED, ognuno con 20 stati evento e 360 quote salvati, 0 in quarantena; audit `ok: true`, codice di uscita 0 |

Test raccolti con PostgreSQL attivo: 149 (55 parametrizzati su SQLite, 55 su PostgreSQL, 38 senza
database o con database proprio). Il test saltato è `test_ac_f0_16_integrity_tests_depend_on_sqlite_foreign_keys[postgresql]`,
specifico di SQLite per definizione. Senza PostgreSQL è saltato `test_postgres_backend_is_exercised`.

Il property test di `as_of` ha eseguito 500 esempi validi per backend (statistiche Hypothesis nel log).

## 2. Criteri di accettazione

| Criterio | Test | Stato |
|---|---|---|
| AC-F0-01 suite su SQLite e PostgreSQL | intera suite; workflow `ci.yml` (job `sqlite` con Python 3.11–3.13, job `postgres` con `postgres:16`) | Passato: in locale e in CI (run 47395295844) su entrambi i database |
| AC-F0-02 migrazioni | `test_ac_f0_02_upgrade_downgrade_roundtrip_and_schema_matches_models` | Passato (entrambi) |
| AC-F0-03 provenienza | `test_ac_f0_03_*` (introspezione + 5 vincoli) | Passato (entrambi) |
| AC-F0-04 tempi | `unit/test_time_and_values.py`, `unit/test_usability.py`, `test_ac_f0_04_available_before_fetched_rejected_by_database`, `test_quarantine_clock_skew_and_missing_observed` | Passato |
| AC-F0-05 as_of | `test_ac_f0_05_as_of_matches_brute_force` (500 esempi, correzioni e parità di `available_at`) | Passato (entrambi) |
| AC-F0-06 leakage | `test_ac_f0_06_output_identical_with_and_without_poisoned_future`, `test_ac_f0_06_future_fact_cannot_be_recorded_as_input` | Passato (entrambi) |
| AC-F0-07 ricostruzione R1/R2 | `test_ac_f0_07_*` (4) | Passato (entrambi). R2 "ambiente diverso" è simulato passando un'impronta diversa: non è stato confrontato un secondo ambiente reale |
| AC-F0-08 natura P1–P4 | `unit/test_nature_policies.py` (6) | Passato |
| AC-F0-09 stati del valore | `test_value_status_categories_are_distinct`, `test_source_time_requires_consistent_status`, quote MISSING in ingestione | Passato |
| AC-F0-10 lease | `test_ac_f0_10_*` (7, incluso heartbeat reale con orologio del database e 8 contendenti concorrenti) | Passato (entrambi) |
| AC-F0-11 ingestione idempotente | `test_ac_f0_11_*` (3) | Passato (entrambi) |
| AC-F0-12 outbox minimo | `test_ac_f0_12_*` (4), `test_sending_logic_absent_in_f0` | Passato (entrambi) |
| AC-F0-13 contratto provider | `contract/test_provider_contract.py` (11) | Passato |
| AC-F0-14 sicurezza e architettura | `architecture/test_architecture.py` (8) | Passato |
| AC-F0-15 documentazione | `docs/modules/*`, TRACEABILITY con ID reali, questo report | Da rivedere (revisione dell'utente) |
| AC-F0-16 integrità lineage | `test_ac_f0_16_*` (7, inclusa la controprova con FK di SQLite disattivate) | Passato |
| AC-F0-17 crash e fencing | `test_ac_f0_17_*` (4): zombie, scadenza durante la transazione, acquisizione bloccata, **crash reale** di un sottoprocesso (`os._exit`) a metà fase decisionale | Passato (entrambi) |

### Note sui criteri
- **AC-F0-17 (d)**: il test verifica il caso in cui il blocco conta, cioè quando la lease scade mentre la
  transazione con fencing è aperta. L'altro processo attende, la transazione rileva la scadenza al
  commit e annulla, poi l'altro processo ottiene il token 2. Se invece la lease è ancora valida,
  l'acquisizione concorrente non la ottiene in nessun caso: su PostgreSQL riceve subito `None`, su
  SQLite dopo l'attesa del lock. Rispetto a FLOWS §2 il comportamento è più prudente: una transazione
  che scopre la scadenza al commit viene annullata invece di confermata.
- **AC-F0-17 (a)**: il recupero dopo crash è verificato con un processo reale terminato a metà transazione
  (nessuna riga parziale; ciclo RUNNING → ABANDONED dal detentore successivo con token + 1).

## 3. Difetti trovati dai test e corretti

1. **`HeartbeatThread` su Python 3.11**: l'attributo `_stop` sovrascriveva un metodo interno di
   `threading.Thread`, e `stop()` falliva. Rinominato in `_stop_event`. Su Python 3.13 non si manifestava.
2. **Esito del ciclo con lease persa**: se la lease si perdeva ma le fasi non sollevavano eccezioni,
   `CycleRunner` restituiva COMPLETED. Ora restituisce FAILED ("lease persa durante il ciclo").
3. **Fixture di test SQLite**: il checkpoint del WAL dentro una transazione `BEGIN IMMEDIATE` falliva.
   Sostituito con la chiusura del motore, che esegue il checkpoint.

## 4. Fuori perimetro e limiti

- Nessun motore di arbitraggio, modello statistico, segnale operativo, dashboard o invio Telegram (F1/F2).
- Nessun provider reale, nessuna API acquistata, nessuna credenziale richiesta.
- Il codice del prototipo v0.1 è stato rimosso da questo branch e resta sul branch `claude/football-quant-phase1`.
  La PR #1 non è stata toccata.
- I valori della lease (60 s / 20 s / 5 s) sono proposte non misurate (OI-20).
- Le prestazioni non sono state misurate (OI-18 riguarda F1).

## 5. Decisioni ancora aperte

- ADR-026 (PR #1 chiusa senza merge) e ADR-027 (UNCERTAIN senza reinvio automatico): **proposte, non decise**.
- OI-01: nessuna fonte reale approvata.
- OI-17: proposta PostgreSQL 16 e Python 3.11–3.13 per la CI, da approvare.
