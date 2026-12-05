# Schema dati — v0.2.2

Data: 2026-12-05 (v0.2.1: 2026-12-04). Tipi indicati in forma logica; la traduzione per
SQLite/PostgreSQL è al §10.

**Stato**: le tabelle F0 sono migrate da `0001` (F0 approvata). Le tabelle di configurazione dei
bookmaker e dell'arbitraggio (§2 e §6) sono migrate da `0002_f1_arbitrage` (F1 in revisione) e
descritte qui **come implementate** (F1_PLAN rev. 3 §6, ADR-011, 012, 013, 022, 029, 030). Le
tabelle delle fasi successive (§7–§8, consegna in §9) restano di progetto. In caso di differenza
prevale lo schema migrato, verificato dal test di confronto tra migrazione e metadati.

## 1. Convenzioni

- Tutti i tempi in UTC, timezone-aware; i valori naive sono rifiutati. Su SQLite sono salvati come
  testo ISO-8601 UTC a **larghezza fissa** (`YYYY-MM-DDTHH:MM:SS.ffffffZ`), così che il confronto
  testuale coincida con quello temporale (necessario per i vincoli `CHECK` del §5).
- Tabelle **fatto** (`*_fact`): append-only (ADR-008), protette da trigger contro UPDATE e DELETE.
  Tabelle **cache** (`*_current`): derivate, ricostruibili.
- Ogni fatto è registrato in `fact_registry` (§5) e usa `fact_uid` come chiave primaria.
- Ogni fatto porta il **blocco di provenienza** standard:

| Colonna | Tipo | Vincoli | Note |
|---|---|---|---|
| `fact_uid` | bigint | PK; FK `(fact_uid, fact_table) → fact_registry` | |
| `fact_table` | text | NOT NULL, `CHECK (fact_table = '<nome tabella>')` | impedisce registrazioni incrociate |
| `data_nature` | enum REAL/SIMULATED/ESTIMATED | NOT NULL | ADR-009 |
| `source_id` | FK `source` | NOT NULL se REAL | |
| `ingestion_run_id` | FK `ingestion_run` | NOT NULL se REAL o SIMULATED | |
| `simulation_run_id` | FK `simulation_run` | NOT NULL se SIMULATED | |
| `estimation_decision_id` | FK `decision` | NOT NULL se ESTIMATED | lineage della stima |
| `observed_at` | timestamptz | NULL ammesso | NULL ⇒ `observed_at_status = MISSING` |
| `observed_at_status` | enum value_status | NOT NULL | |
| `time_precision` | enum EXACT/MINUTE/HOUR/DAY/UNKNOWN | NOT NULL | ADR-020 |
| `fetched_at` | timestamptz | NOT NULL | |
| `available_at` | timestamptz | NOT NULL, `≥ fetched_at`, uguale a `fact_registry.available_at` (FK composta) | commit dell'ingestione |
| `availability_basis` | enum RECORDED/ASSUMED | NOT NULL | ASSUMED per storico importato |
| `quality_flags` | json | NOT NULL default `[]` | es. CLOCK_SKEW |

- I campi di contenuto che possono mancare hanno una colonna gemella `<campo>_status` (value_status).
- Valori monetari e quote: Decimal (§10).

## 2. Riferimento e configurazione versionata

| Tabella | Colonne principali | Note |
|---|---|---|
| `competition` | id, code, name, country, kind (LEAGUE/CUP), active | ADR-002 |
| `team` | id, canonical_name, country | nessuna creazione implicita |
| `team_alias` | team_id, alias_normalized, source_id, method (EXACT/MANUAL/FUZZY), confidence, valid_from, valid_to | |
| `bookmaker` | id, code (UNIQUE), name, kind (BOOKMAKER/EXCHANGE), **nature** (colonna calcolata: `SIMULATED` se `code` inizia con `SIM_`, altrimenti `REAL`), stake_step, stake_step_status, min_stake, min_stake_status | identità; `stake_step` / `min_stake` (F0) **non** sono letti dal motore F1, che usa `bookmaker_capacity` |
| `bookmaker_capacity` | id, bookmaker_id, kind (STAKE_STEP/MIN_STAKE/MAX_STAKE), value (decimal, NULL ⇔ UNKNOWN), denomination (`SIM_UNITS` o codice valuta, NULL ⇔ value NULL), status (KNOWN/UNKNOWN), source, valid_from, created_at | ADR-022, M7: vincoli separati, nessun default; CHECK `value > 0`; append-only |
| `bookmaker_license` | id, bookmaker_id, **regime** (ADM/SIMULATION), status (VERIFIED_ACTIVE/VERIFIED_INACTIVE/NOT_LICENSED/UNVERIFIED/SIMULATED_ACTIVE), verified_at, verified_by, document_ref, source, valid_from, created_at | ADR-013, dimensione 1; CHECK: SIMULATION ⇔ SIMULATED_ACTIVE, ADM ⇔ stati `VERIFIED_*`/NOT_LICENSED/UNVERIFIED; `VERIFIED_*` richiede verified_at, verified_by, document_ref; trigger `trg_bookmaker_license_regime`: regime SIMULATION solo per bookmaker `nature = SIMULATED`, ADM solo per `REAL`; append-only |
| `bookmaker_role` | id, bookmaker_id, role (PLAYABLE/REFERENCE/DISABLED), reason, valid_from, created_at | dimensione 2; trigger `trg_bookmaker_role_playable`: PLAYABLE solo se l'ultima licenza con `valid_from ≤` quello del ruolo è VERIFIED_ACTIVE o SIMULATED_ACTIVE; append-only |
| `bookmaker_operational_note` | id, bookmaker_id, availability (UNKNOWN/AVAILABLE/LIMITED/UNAVAILABLE), declared_by, note, valid_from, created_at | dimensione 3; UNKNOWN in assenza di righe; nessun dato di conto; append-only |
| `source` | id, code, kind, approval_status (PROPOSED/APPROVED/REVOKED), approved_at, approved_by, terms_url | ADR-006; nessuna fonte reale APPROVED oggi |
| `market_def` | id, market (MATCH_1X2/OVER_UNDER/BTTS/ASIAN_HANDICAP/DOUBLE_CHANCE/DRAW_NO_BET), period (FT_REGULAR/FIRST_HALF), enabled | ADR-004; UNIQUE(market, period); 12 righe, abilitata solo MATCH_1X2 / FT_REGULAR |
| `settlement_ruleset` | id, code, bookmaker_id, market, period, verification_status (SIMULATION/VERIFIED/UNVERIFIED), extra_time_included, postponement_rule, postponement_deadline_hours, abandonment_rule, abandonment_threshold_minutes, push_rule, source, valid_from, created_at | ADR-011; campi di regola nulli ⇒ ruleset incompleto ⇒ `RULESET = UNKNOWN`; equivalenza = identità stretta della forma canonica; append-only |
| `fee_schedule` | id, code, bookmaker_id, side (BACK/LAY), market, period, basis (WINNINGS_PER_BET/NET_MARKET_WINNINGS/STAKE/NONE), rate, stake_fee_on_void (CHARGED/REFUNDED, obbligatorio con STAKE), min_fee, verification_status, source, valid_from, created_at | ADR-012; CHECK `0 ≤ rate ≤ 1`, `min_fee ≥ 0`; campo obbligatorio mancante ⇒ `FEES = UNKNOWN`; append-only |
| `config_version` | id, hash (UNIQUE), content (json canonico), created_at | per F1: soglie `f1_hypothesis` marcate `UNCALIBRATED_HYPOTHESIS`, configurazione dei bookmaker letta a `decision_at`, `unit_values` |

**Lettura point-in-time della configurazione** (F1): per ogni (bookmaker, chiave) vale l'ultima riga
con `valid_from ≤ decision_at` e `created_at ≤ decision_at`, a parità l'`id` maggiore. Una modifica è
una nuova riga (tabelle append-only, nessun `valid_to`). Nessuna riga ⇒ valore assente (UNKNOWN), mai
un default.

## 3. Ingestione

| Tabella | Colonne principali | Note |
|---|---|---|
| `ingestion_run` | id, source_id, cycle_id, fencing_token, request_fingerprint, response_hash, started_at, fetched_at, committed_at, provider_status (OK/DEGRADED/DOWN/RATE_LIMITED/ERROR), error, records_in, records_stored, records_quarantined | UNIQUE(source_id, request_fingerprint, response_hash) ⇒ idempotenza |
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
| `closing_line_fact` | + provenienza (ESTIMATED o natura della quota); event_id, bookmaker_id, market, line, selection, odds, quote_fact_uid (FK fact_registry), closing_rule, kickoff_at | (event_id, bookmaker_id, market, line, selection) |

## 5. Lineage e integrità referenziale (ADR-025)

| Tabella | Colonne | Vincoli |
|---|---|---|
| `fact_registry` | fact_uid (PK), fact_table, available_at, data_nature, created_at | UNIQUE(fact_uid, fact_table); UNIQUE(fact_uid, available_at); trigger: nessun UPDATE/DELETE |
| `cycle` | id, started_at, finished_at, status (RUNNING/COMPLETED/FAILED/SKIPPED/ABANDONED), owner_id, fencing_token | |
| `decision` | id, cycle_id, fencing_token, kind (ARB_EVALUATION/SIGNAL_TRANSITION/PREDICTION/VALUE_EVALUATION/ESTIMATE/EVALUATION), decision_at, code_version, config_version_id, env_fingerprint, reproducibility (R1/R2), seed, inputs_hash, nature_composition (json), created_at | UNIQUE(id, decision_at); trigger: `fencing_token` = token corrente della lease (per decisioni di ciclo) |
| `decision_input` | decision_id, decision_at, fact_uid, available_at, role (LEG_0…, CONSENSUS, EVENT_STATE, TRAINING_SET, …), data_nature | PK(decision_id, fact_uid, role); FK(decision_id, decision_at) → decision(id, decision_at); FK(fact_uid, available_at) → fact_registry(fact_uid, available_at); **CHECK (available_at <= decision_at)**; trigger: nessun UPDATE/DELETE |
| `integrity_audit_run` | id, started_at, finished_at, orphans_concrete, orphans_registry, hash_mismatches, future_inputs, role_license_violations, status | risultato del job di audit |

Effetti:
- un `decision_input` verso un fatto inesistente fallisce per chiave esterna (SQLite richiede
  `PRAGMA foreign_keys = ON` a ogni connessione: verificato da test);
- un fatto non può essere registrato con la tabella sbagliata (FK composta + CHECK);
- un input con `available_at > decision_at` è rifiutato dal database, non solo dal codice;
- `inputs_hash` = SHA-256 della lista ordinata dei `fact_uid` con ruolo; l'audit lo ricalcola.

`env_fingerprint` = hash canonico di: versione di Python, hash del lockfile delle dipendenze, sistema
e architettura CPU, libreria BLAS, numero di thread, versione del codice.

**Ricostruzione.** R1: rileggere i fatti referenziati e rieseguire la funzione pura con la
`config_version` registrata ⇒ serializzazione canonica identica. R2: identica solo con lo stesso
`env_fingerprint`, altrimenti confronto con tolleranza dichiarata (ARCHITECTURE §2.4).

## 6. Arbitraggio

| Tabella | Colonne principali | Note |
|---|---|---|
| `arb_opportunity` | id, opportunity_key (SHA-256 canonico di evento, mercato, periodo, struttura e gambe ordinate come (bookmaker, selezione, lato)), event_id, market, period, structure (S_A/S_B), status (OPEN/EXPIRED), context (SIMULATION), legs (json), opened_at, expired_at | un'istanza per apparizione continua; indice UNIQUE parziale su `opportunity_key` con `status = 'OPEN'` (al più un'istanza aperta per chiave); CHECK `context = 'SIMULATION'`, `(status = 'EXPIRED') = (expired_at IS NOT NULL)`; unica tabella F1 aggiornabile (OPEN → EXPIRED) |
| `arb_evaluation` | id, decision_id (UNIQUE), opportunity_id, cycle_id, decision_at, structure, context, real_world_eligible, gross_positive, gross_t (razionale esatto `p/q`), net_positive, net_t (ottimo continuo `p/q`), net_min_profit (`P̂_min` su puntate arrotondate), capital_units (`K̂`), total_stake_target (`T`), roi (`P̂_min / K̂`, `p/q`), class (THEORETICAL_ARB/VALIDATED_ARB/SUSPICIOUS_ARB/EXPIRED_ARB), class_reason, checks (json: nome → [esito, dettaglio]), flags (json), warnings (json), certificate (json: `t*`, `μ`, variabili duali `y` e `z` del programma netto, verificati in razionali esatti), rounding (json: tutti i candidati con `K̂`, `P̂_min`, motivo di esclusione, scelto), candidates_excluded_by_k_top (quote escluse da `K_top` nel pool di ruleset che ha prodotto la combinazione, ADR-033), open_instance_before, missing_slots (json), payload_hash, created_at | append-only; una `decision` R1 per valutazione, il cui `output_payload` è il JSON canonico della valutazione. CHECK: `context = 'SIMULATION'`; `real_world_eligible IS FALSE`; classe VALIDATED/SUSPICIOUS ⇒ `gross_positive AND net_positive`; `capital_units <= total_stake_target`; `total_stake_target = 100`; `(net_min_profit IS NULL) = (capital_units IS NULL)` |
| `arb_leg` | id, evaluation_id, leg_index, fact_uid (FK fact_registry, versione esatta della quota), bookmaker_id, selection, side (BACK/LAY), odds (nominale), stake_continuous (`p/q`), stake (arrotondata), liability, fee_schedule_code, ruleset_code, stake_step_status, min_stake_status | UNIQUE(evaluation_id, leg_index); append-only. La quota effettiva (ordinamento di `K_top`) non è una colonna e non entra mai nei payoff: per le BACK con commissione sulla vincita è riportata solo nel payload (`effective_odds`) a titolo informativo, per le LAY è `null` |
| `arb_scenario_result` | id, evaluation_id, scenario, kind (MAIN/IRREGULAR), gross (`G`), fee_op (`F_op`), fee_mkt (`F_mkt`), net (`N`) | UNIQUE(evaluation_id, scenario); valori sulle puntate arrotondate; il minimo di `net` su MAIN = `net_min_profit`; append-only |
| `cycle_phase_metric` | id, cycle_id, phase, metrics (json: conteggi di quote, righe di storico, combinazioni, programmi, pivot, candidati, classi, tempo), created_at | M15; salvata nella transazione della fase; append-only |

**Lineage F1.** Input della `decision` di una valutazione: `LEG_i` (versioni esatte delle quote, in
ordine canonico), `EVENT_STATE`, `CONS_j` (quote di consenso), `JUMP_j` (riferimenti per il salto di
quota); la configurazione dei bookmaker (ruleset, fee, capacità, licenza, ruolo, disponibilità) e le
soglie sono nella `config_version` referenziata. La ricostruzione R1 (`arbitrage/rebuild.py`) rilegge
questi elementi e confronta byte per byte il JSON canonico.

## 7. Segnali e valutazione

| Tabella | Colonne principali | Note |
|---|---|---|
| `signal` | id, kind (ARBITRAGE/VALUE), opportunity_id \| prediction_id, status, version (int, per CAS), created_at, closed_at | |
| `signal_version` | id, signal_id, version, status, decision_id, payload (json canonico: gambe, `fact_uid`, lati, puntate, liability, condizioni, scadenza, rischi, composizione), valid_until, created_at | immutabile |
| `signal_transition` | id, signal_id, from_status, to_status, reason_code, reason_detail, decision_id, at | solo transizioni di ARCHITECTURE §3.6 (vincolo su tabella di coppie ammesse) |
| `allowed_signal_transition` | from_status, to_status | tabella di riferimento; FK da `signal_transition` |
| `leg_outcome` | id, signal_version_id, leg_index, side, result_fact_uid, ruleset_id, selection_outcome (WIN/LOSS/PUSH/HALF_WIN/HALF_LOSS/VOID), payoff_units (con segno BACK/LAY), computed_at | esito della **selezione** |
| `signal_evaluation` | id, signal_id, evaluated_version_id, kind, realized_scenario, opportunity_profit_units (con commissioni), expected_profit_units, expected_vs_realized (json), persistence (json: lifespan_s, survived_30/60/120, confirmations, margin_path lordo e netto), clv_fair, clv_price, clv_status (DEFINED/UNDEFINED_NO_CLOSE/UNDEFINED_SUSPENDED), devig_method, closing_line_fact_uid, latency_s, computed_at | esito dell'**opportunità**; metriche separate |
| `value_price_track` | signal_id, quote_fact_uid, role (INITIAL/SUBSEQUENT/CLOSING), odds, observed_at | quote iniziali, successive e di chiusura |

**CLV (Value Engine).** Per un segnale value a quota `o_s`:
- `p_close_fair` = probabilità equa della selezione dalla chiusura di riferimento, margine rimosso con
  il metodo registrato (`devig_method`) su tutte le selezioni del mercato della stessa fonte;
- `CLV_fair = o_s · p_close_fair − 1` (metrica principale); `CLV_price = o_s / o_close − 1`;
- chiusura = ultima versione con `observed_at ≤ kickoff_at` e disponibilità OPEN; se assente o se il
  mercato era sospeso, `clv_status = UNDEFINED_*` e il valore resta NULL (mai 0).

## 8. Previsioni (F6–F7, schema anticipato)

| Tabella | Colonne principali |
|---|---|
| `model_version` | id, family (POISSON/DIXON_COLES/ELO), params_hash, hyperparams, trained_at, train_decision_id, tail_decomposition (PRODUCT_OUTSIDE_LOW_BLOCK/CUSTOM) |
| `prediction` | id, event_id, model_version_id, decision_id, decision_at, status (OK/INSUFFICIENT_SAMPLE), lambda_home, lambda_away, rho, grid_max_goals (G), tail_mass, mass_tail_home (m_H), mass_tail_away (m_A), unresolved_mass (m_HA), xg_nature_used |
| `prediction_market` | prediction_id, market, line, selection, p, p_upper (= p + quota di `unresolved_mass` attribuibile, per 1X2), p_low, p_high (incertezza parametrica) |
| `xg_fact` | + provenienza; event_id, team_id, xg, xg_nature (REAL/ESTIMATED) |

Vincoli verificati da test: `grid_max_goals ≥` linea massima − 0,5; `unresolved_mass ≤ ε_u`;
nessuna colonna `renormalized` (la rinormalizzazione non esiste).

## 9. Outbox, notifiche e concorrenza

| Tabella | Colonne principali | Fase | Note |
|---|---|---|---|
| `outbox_event` | event_id (UUID, PK), signal_id, signal_version_id, event_type, channel (LIVE/DEMO), payload (json canonico), created_at, decision_id | **F0** | UNIQUE(signal_version_id, event_type, channel); scritto nella transazione della transizione |
| `delivery` | id, event_id, target_hash, status (PENDING/SENDING/SENT/RETRY_WAIT/FAILED/UNCERTAIN), attempts, lease_owner, lease_until, next_attempt_at, telegram_message_id, last_error, retry_after_s, sent_at, reconciliation_action (CONFIRMED_DELIVERED/RESEND/ABANDON), reconciled_by, reconciled_at | **F2** (in F0 solo la tabella vuota e l'enum) | UNIQUE(event_id, target_hash) |
| `delivery_attempt` | delivery_id, attempt_no, started_at, finished_at, outcome (OK/HTTP_ERROR/TIMEOUT/CRASH_RECOVERED/LEASE_EXPIRED), http_status | F2 | |
| `cycle_lease` | name (PK), owner_id, fencing_token (bigint, solo crescente), acquired_at, heartbeat_at, lease_until | **F0** | stesso meccanismo su SQLite e PostgreSQL (ADR-018) |

**Lease (ADR-018).**
- Acquisizione: `UPDATE cycle_lease SET owner_id=:me, fencing_token=fencing_token+1, acquired_at=now, heartbeat_at=now, lease_until=now+TTL WHERE name=:n AND (owner_id IS NULL OR lease_until < now)`; 1 riga ⇒ acquisita, poi lettura del token.
- Heartbeat: `UPDATE … SET heartbeat_at=now, lease_until=now+TTL WHERE name=:n AND owner_id=:me AND fencing_token=:tok`; 0 righe ⇒ lease persa ⇒ interruzione e rollback.
- Fencing in ogni transazione di scrittura: blocco della riga (`FOR UPDATE` / `BEGIN IMMEDIATE`) e verifica `owner_id=:me AND fencing_token=:tok AND lease_until > now`.
- `now` = orologio del database; nei test una sorgente di tempo iniettabile.
- Rilascio: `UPDATE … SET owner_id=NULL, lease_until=now WHERE owner_id=:me AND fencing_token=:tok`.

**Dati storici senza orario.** Righe importate con sola data: `time_precision = DAY`, `observed_at` =
inizio del giorno UTC solo come convenzione di ordinamento, `availability_basis = ASSUMED`,
`available_at` = fine del giorno + ritardo configurato. Escluse dalle decisioni live e dai backtest a
granularità intragiornaliera; usabili per addestramento a granularità giornaliera e per valutazioni.

## 10. SQLite vs PostgreSQL

| Aspetto | SQLite (sviluppo) | PostgreSQL (CI, produzione) | Mitigazione |
|---|---|---|---|
| Scrittori concorrenti | Uno alla volta (lock del file), WAL | MVCC, molti scrittori | Lease di ciclo; test di concorrenza su entrambi |
| Lease e fencing | `BEGIN IMMEDIATE` serializza i writer | `SELECT … FOR UPDATE` sulla riga della lease | Interfaccia comune, test su entrambi |
| Timestamp con fuso | Non nativo (testo) | `timestamptz` | Tipo personalizzato: rifiuta naive, UTC, testo a larghezza fissa |
| Decimali | Nessun NUMERIC esatto | `NUMERIC(p,s)` | Tipo personalizzato su stringa normalizzata; test di round-trip |
| JSON | Testo con funzioni JSON1 | `JSONB` | Nessuna query sul contenuto JSON nei percorsi decisionali |
| Isolamento | Serializable di fatto | Read committed di default | Fase decisionale in `REPEATABLE READ` su PostgreSQL |
| Funzioni finestra | Supportate (≥ 3.25) | Supportate | Verifica versione all'avvio |
| `SKIP LOCKED` | Non supportato | Supportato | Lease con UPDATE condizionale, valido su entrambi |
| Chiavi esterne | Da abilitare (`PRAGMA foreign_keys`) | Sempre attive | Abilitate alla connessione; test che fallisce se disattivate |
| Trigger | Supportati (`RAISE(ABORT)`) | Supportati (PL/pgSQL) | Stessa semantica; test su entrambi |
| CHECK tra colonne temporali | Confronto testuale | Confronto nativo | Formato a larghezza fissa obbligatorio |
| Migrazioni DDL | ALTER limitato (batch mode) | Completo | Alembic con batch mode; test upgrade/downgrade su entrambi |

## 11. Indici principali

- `odds_quote_fact (event_id, bookmaker_id, market_def, line, selection, side, available_at DESC, fact_uid DESC)`
- `event_state_fact (event_id, available_at DESC, fact_uid DESC)`
- `decision_input (decision_id)`, `decision_input (fact_uid)`
- `fact_registry (fact_table, fact_uid)`
- `delivery (status, next_attempt_at)`
- F1, lettura point-in-time della configurazione: `settlement_ruleset (bookmaker_id, market, period, valid_from, id)`,
  `fee_schedule (bookmaker_id, side, market, period, valid_from, id)`, `bookmaker_capacity (bookmaker_id, kind, valid_from, id)`,
  `bookmaker_license / bookmaker_role / bookmaker_operational_note (bookmaker_id, valid_from, id)`
- F1, opportunità: `arb_opportunity (opportunity_key) WHERE status = 'OPEN'` (UNIQUE), `arb_opportunity (opportunity_key, id)`,
  `arb_evaluation (opportunity_id, decision_at, id)`
