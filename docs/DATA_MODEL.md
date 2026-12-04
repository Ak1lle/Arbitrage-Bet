# Schema dati — v0.2

Data: 2026-12-04. Schema **di progetto**: nessuna migrazione è ancora scritta. Tipi indicati in forma
logica; la traduzione per SQLite/PostgreSQL è al §10.

## 1. Convenzioni

- Tutti i tempi in UTC, timezone-aware; i valori naive sono rifiutati.
- Tabelle **fatto** (`*_fact`): append-only (ADR-008). Tabelle **cache** (`*_current`): derivate, ricostruibili.
- Ogni fatto porta il **blocco di provenienza** standard:

| Colonna | Tipo | Vincoli | Note |
|---|---|---|---|
| `id` | bigint | PK | |
| `data_nature` | enum REAL/SIMULATED/ESTIMATED | NOT NULL | ADR-009 |
| `source_id` | FK `source` | NOT NULL per REAL | |
| `ingestion_run_id` | FK `ingestion_run` | NOT NULL per REAL e SIMULATED | |
| `simulation_run_id` | FK `simulation_run` | NOT NULL se SIMULATED | |
| `estimation_decision_id` | FK `decision` | NOT NULL se ESTIMATED | lineage della stima |
| `observed_at` | timestamptz | NULL ammesso | NULL ⇒ `observed_at_status = MISSING` |
| `observed_at_status` | enum value_status | NOT NULL | |
| `time_precision` | enum EXACT/MINUTE/HOUR/DAY/UNKNOWN | NOT NULL | ADR-020 |
| `fetched_at` | timestamptz | NOT NULL | |
| `available_at` | timestamptz | NOT NULL, ≥ `fetched_at` | commit dell'ingestione |
| `availability_basis` | enum RECORDED/ASSUMED | NOT NULL | ASSUMED per storico importato |
| `quality_flags` | json | NOT NULL default `[]` | es. CLOCK_SKEW |

- I campi di contenuto che possono mancare hanno una colonna gemella `<campo>_status` (value_status).

## 2. Riferimento e configurazione versionata

| Tabella | Colonne principali | Note |
|---|---|---|
| `competition` | id, code, name, country, kind (LEAGUE/CUP), active | registro ADR-002 |
| `team` | id, canonical_name, country | nessuna creazione implicita |
| `team_alias` | team_id, alias_normalized, source_id, method (EXACT/MANUAL/FUZZY), confidence, valid_from, valid_to | |
| `bookmaker` | id, code, name, kind (BOOKMAKER/EXCHANGE), role (PLAYABLE/REFERENCE), adm_license_id, adm_verified_at, active | ADR-013 |
| `source` | id, code, kind, approval_status (PROPOSED/APPROVED/REVOKED), approved_at, approved_by, terms_url | ADR-006 |
| `market_def` | code, type, period, has_line, enabled, enabled_at, enable_criteria_ref | ADR-004 |
| `settlement_ruleset` | id, bookmaker_id, market_type, version, rules (json: periodo, supplementari, rinvio, abbandono, push), valid_from, valid_to, source_doc, verification_status (VERIFIED/UNVERIFIED) | ADR-011 |
| `fee_schedule` | id, bookmaker_id, operation (BACK/LAY), basis (NET_MARKET_WINNINGS/GROSS_WINNINGS/STAKE/NONE), rate (decimal), min_fee, valid_from, valid_to, source_doc, verification_status | ADR-012 |
| `config_version` | id, hash, content (json), created_at | soglie e parametri usati dalle decisioni |

## 3. Ingestione

| Tabella | Colonne principali | Note |
|---|---|---|
| `ingestion_run` | id, source_id, cycle_id, request_fingerprint, response_hash, started_at, fetched_at, committed_at, provider_status (OK/DEGRADED/DOWN/RATE_LIMITED/ERROR), error, records_in, records_stored, records_quarantined | UNIQUE(source_id, request_fingerprint, response_hash) ⇒ idempotenza |
| `simulation_run` | id, seed, base_time, generator_version | |
| `quarantine_item` | id, ingestion_run_id, reason_code, raw (json), created_at, resolved_at, resolution | |

## 4. Eventi e quote

| Tabella | Colonne principali | Chiave logica per `as_of` |
|---|---|---|
| `event` | id (identità stabile), competition_id, home_team_id, away_team_id, created_at | — |
| `event_external_ref` | event_id, source_id, external_id, confidence, method | |
| `event_state_fact` | + provenienza; event_id, kickoff_at, phase (SCHEDULED/LIVE/HT/FT/POSTPONED/ABANDONED/CANCELLED), minute (+status), score_home/away (+status) | (event_id) |
| `odds_quote_fact` | + provenienza; event_id, bookmaker_id, market_def, period, line (decimal, lato casa), selection, side (BACK/LAY), odds (decimal), availability (OPEN/SUSPENDED/CLOSED), max_stake (+`limit_status` KNOWN/UNKNOWN), available_liquidity (+status), settlement_ruleset_id (+status) | (event_id, bookmaker_id, market, line, selection, side) |
| `odds_quote_current` | cache: ultima versione per chiave logica | ricostruibile |
| `result_fact` | + provenienza; event_id, period, score_home, score_away, status (OFFICIAL/PROVISIONAL/CORRECTED) | (event_id, period) |
| `closing_line_fact` | event_id, bookmaker_id, market, line, selection, odds, quote_fact_id, closing_rule (es. ultima versione con `observed_at ≤ kickoff`), kickoff_at | derivata, `data_nature` uguale alla quota |

## 5. Lineage

| Tabella | Colonne | Note |
|---|---|---|
| `cycle` | id, started_at, finished_at, status (RUNNING/COMPLETED/FAILED/SKIPPED), lock_owner | |
| `decision` | id, cycle_id, kind (ARB_EVALUATION/SIGNAL_TRANSITION/PREDICTION/VALUE_EVALUATION/ESTIMATE/EVALUATION), decision_at, code_version, config_version_id, inputs_hash, nature_composition (json), created_at | ADR-007 |
| `decision_input` | decision_id, fact_table, fact_id, role (es. LEG_0, CONSENSUS, EVENT_STATE, TRAINING_SET), available_at, data_nature | vincolo verificato: `available_at ≤ decision.decision_at` |

`inputs_hash` = SHA-256 dell'elenco ordinato (fact_table, fact_id). Ricostruzione: rileggere i fatti
referenziati e rieseguire la funzione pura con la `config_version` registrata.

## 6. Arbitraggio

| Tabella | Colonne principali | Note |
|---|---|---|
| `arb_opportunity` | id, event_id, cover_type, market_family, line, opportunity_key (hash di evento, copertura, bookmaker e selezioni), first_seen_at, last_seen_at, current_class, expired_at, expiry_reason | un'istanza per apparizione continua |
| `arb_evaluation` | id, opportunity_id, decision_id, decision_at, class (THEORETICAL/VALIDATED/SUSPICIOUS/EXPIRED), S (decimal), margin, roi_theoretical, net_profit_min, total_stake_units, checks (json: nome → PASS/WARN/FAIL/UNKNOWN + dettaglio), flags (json), residual_risks (json), max_leg_time_gap_s, nature_composition | immutabile; una per ciclo in cui l'opportunità è valutata |
| `arb_leg` | evaluation_id, leg_index, quote_fact_id (versione esatta), bookmaker_id, selection, side, odds, effective_odds, stake_units, liability_units, fee_schedule_id, settlement_ruleset_id | storico per gamba |

## 7. Segnali e valutazione

| Tabella | Colonne principali | Note |
|---|---|---|
| `signal` | id, kind (ARBITRAGE/VALUE), opportunity_id \| prediction_ref, status, version (int, per CAS), created_at, closed_at | |
| `signal_version` | id, signal_id, version, status, decision_id, payload (json completo: gambe, quote, versioni dei fatti, puntate, condizioni, scadenza, rischi, composizione), valid_until, created_at | immutabile |
| `signal_transition` | id, signal_id, from_status, to_status, reason_code, reason_detail, decision_id, at | solo transizioni della tabella in ARCHITECTURE §3.6 |
| `leg_outcome` | id, signal_version_id, leg_index, result_fact_id, ruleset_id, outcome (WIN/LOSS/PUSH/HALF_WIN/HALF_LOSS/VOID), return_units, computed_at | |
| `signal_evaluation` | id, signal_id, evaluated_version_id, kind, theoretical_profit_units, expected_vs_realized (json), persistence (json: lifespan_s, survived_30/60/120, confirmations, margin_path), clv_fair, clv_price, clv_status (DEFINED/UNDEFINED_NO_CLOSE/UNDEFINED_SUSPENDED), devig_method, closing_line_fact_id, latency_s, computed_at | metriche separate |
| `value_price_track` | signal_id, quote_fact_id, role (INITIAL/SUBSEQUENT/CLOSING), odds, observed_at | quote iniziali, successive e di chiusura |

**CLV (Value Engine).** Per un segnale value a quota `o_s`:
- `p_close_fair` = probabilità equa della selezione dalla chiusura di riferimento, margine rimosso con
  il metodo registrato (`devig_method`) su tutte le selezioni del mercato della stessa fonte;
- `CLV_fair = o_s · p_close_fair − 1` (metrica principale); `CLV_price = o_s / o_close − 1`;
- chiusura = ultima versione con `observed_at ≤ kickoff_at` e disponibilità OPEN; se assente o se il
  mercato era sospeso, `clv_status = UNDEFINED_*` e il valore resta NULL (mai 0).

## 8. Previsioni (F6–F7, schema anticipato)

| Tabella | Colonne principali |
|---|---|
| `model_version` | id, family (POISSON/DIXON_COLES/ELO), params_hash, hyperparams, trained_at, train_decision_id |
| `prediction` | id, event_id, model_version_id, decision_id, decision_at, status (OK/INSUFFICIENT_SAMPLE), lambda_home, lambda_away, rho, tail_mass, grid_max_goals, renormalized (bool), xg_nature_used |
| `prediction_market` | prediction_id, market, line, selection, p, p_low, p_high |
| `xg_fact` | + provenienza; event_id, team_id, xg, xg_nature (REAL/ESTIMATED) |

## 9. Outbox, notifiche e concorrenza

| Tabella | Colonne principali | Note |
|---|---|---|
| `outbox_event` | event_id (UUID, UNIQUE), signal_id, signal_version_id, event_type, channel (LIVE/DEMO), payload, created_at | scritto nella transazione della transizione |
| `delivery` | id, event_id, target_hash, status (PENDING/SENDING/SENT/RETRY_WAIT/FAILED/UNCERTAIN), attempts, lease_owner, lease_until, next_attempt_at, telegram_message_id, last_error, retry_after_s, sent_at | UNIQUE(event_id, target_hash) |
| `delivery_attempt` | delivery_id, attempt_no, started_at, finished_at, outcome (OK/HTTP_ERROR/TIMEOUT/CRASH_RECOVERED), http_status | |
| `cycle_lock` | name (PK), owner, acquired_at, lease_until | solo SQLite; su PostgreSQL advisory lock |

**Dati storici senza orario.** Righe importate con sola data: `time_precision = DAY`,
`observed_at` = inizio del giorno UTC solo come convenzione di ordinamento, `availability_basis = ASSUMED`,
`available_at` = fine del giorno + ritardo configurato. Sono escluse dalle decisioni live e dai
backtest a granularità intragiornaliera; usabili per addestramento a granularità giornaliera e per valutazioni.

## 10. SQLite vs PostgreSQL

| Aspetto | SQLite (sviluppo) | PostgreSQL (CI, produzione) | Mitigazione |
|---|---|---|---|
| Scrittori concorrenti | Uno alla volta (lock del file), WAL | MVCC, molti scrittori | Lock di ciclo; test di concorrenza su PostgreSQL |
| Lock di ciclo | Riga `cycle_lock` con lease | `pg_try_advisory_lock` | Interfaccia comune, test su entrambi |
| Timestamp con fuso | Non nativo (testo) | `timestamptz` | Tipo personalizzato che rifiuta valori naive e normalizza in UTC |
| Decimali | Nessun NUMERIC esatto | `NUMERIC(p,s)` | Tipo personalizzato su stringa; test di round-trip |
| JSON | Testo con funzioni JSON1 | `JSONB` indicizzabile | Nessuna query sul contenuto JSON nei percorsi decisionali |
| Isolamento | Serializable di fatto | Read committed di default | Fase decisionale in transazione `REPEATABLE READ` su PostgreSQL |
| Funzioni finestra | Supportate (≥ 3.25) | Supportate | Verifica versione all'avvio |
| `SELECT … FOR UPDATE SKIP LOCKED` | Non supportato | Supportato | Lease con UPDATE condizionale, valido su entrambi |
| Vincoli / FK | Da abilitare (`PRAGMA foreign_keys`) | Sempre attivi | Abilitato alla connessione; test di introspezione |
| Migrazioni DDL | ALTER limitato (batch mode) | Completo | Alembic con batch mode; test upgrade/downgrade su entrambi |

## 11. Indici principali

- `odds_quote_fact (event_id, bookmaker_id, market_def, line, selection, side, available_at DESC, id DESC)`
- `event_state_fact (event_id, available_at DESC, id DESC)`
- `decision_input (decision_id)`, `decision_input (fact_table, fact_id)`
- `delivery (status, next_attempt_at)`, `outbox_event (event_id)` UNIQUE
