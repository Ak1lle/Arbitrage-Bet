# FOOTBALL QUANT — Report F1 (arbitraggi teorici su dati simulati)

> **Simulazione — non verificato su bookmaker reali, non eseguibile.**
> Gli importi sono **unità teoriche**: non c'è nessuna valuta.
> F1 non si collega a bookmaker reali, non usa API reali o a pagamento e non richiede credenziali.
> Non piazza scommesse, non produce segnali operativi o notifiche e non include alcuna dashboard.

| Voce | Valore |
|---|---|
| Branch | `claude/f1-arbitrage` |
| Riferimenti approvati | `docs/F1_PLAN.md` rev. 3; ADR rev. 0.2.4 (ADR-024 rev. 0.2.3) |
| Perimetro | solo F1; F2 non iniziata |
| Decisioni architetturali | nessuna modificata. Le scelte di implementazione non fissate dal piano sono elencate nella §6 |

---

## 1. Commit

| Commit | Contenuto |
|---|---|
| `53faa32` | ADR-028: il riferimento corretto è ADR-024 rev. 0.2.3 (approvazione documentale) |
| `c8eefd7` | Motore esatto e relativi test, senza database: solutore `Fraction` con certificato, motori semplificato e generale, commissioni, arrotondamento con capitale massimo, strutture, scenari, ruleset |
| `6f35a02` | Schema e migrazione `0002_f1_arbitrage`: tabelle, CHECK, trigger append-only, trigger di licenza e di ruolo, catalogo dei mercati |
| `a2d64e0` | Fase decisionale sotto lease, profilo simulato, ricostruzione R1, test di scenario su SQLite e PostgreSQL |
| `9c1b71a` | Simulatore `f1-1`, CLI `fq arb`, test di integrazione, determinismo, leakage, prestazioni e budget |
| `dd4d9b1` | CI: artefatti di determinismo e prestazioni, job di confronto, smoke test di `fq arb` |
| (questo report) | `docs/F1_REPORT.md` |

## 2. File modificati

Totale: 88 file, +6.687 / −5 righe rispetto a `53faa32`, più questo report.

### Codice nuovo

- **`arbitrage/`**
  - `exact.py`: razionali esatti e testo canonico.
  - `lp.py`: simplesso a due fasi in `Fraction`, regola di Bland, certificato primale-duale.
  - `model.py`: gambe, profitti per scenario, `T = 100`.
  - `simple.py` e `general.py`: motore semplificato e motore generale.
  - `structures.py`: classificazione S-A / S-B.
  - `rounding.py`: arrotondamento con capitale massimo.
  - `capacity.py`, `config.py`, `inputs.py`, `text.py`, `opportunities.py`.
  - `evaluate.py`: controlli, classificazione e payload.
  - `pool.py`: K_top e combinazioni.
  - `profile.py`: configurazione point-in-time e profilo SIMULATION.
  - `phase.py`: fase decisionale con budget e persistenza.
  - `rebuild.py`: ricostruzione R1.
- **`fees/schedule.py`**.
- **`markets/`**: `spec.py`, `scenarios.py`, `rulesets.py`.
- **`orchestration/f1_simulation.py`**.
- **`migrations/versions/0002_f1_arbitrage.py`**.

### Codice modificato

- `core/enums.py`: enum F1.
- `db/models.py`: 12 tabelle F1 e colonna calcolata `bookmaker.nature`.
- `db/ddl.py`: trigger F1.
- `repository/pit.py`: `market_odds`, `recorded_odds`, `recorded_event_state`, `odds_row_count`.
- `providers/simulated.py`: mondo e provider F1, generatore `f1-1`. Il generatore F0 è invariato.
- `ingestion/reference.py`: fonti simulate F1.
- `cli.py`: comando `fq arb`.

### Test, CI e documenti

- **Test**: 46 nuovi file (elenco nella §3).
  - Helper: `f1_engine_helpers.py`, `f1_db_helpers.py`, `f1_rich.py`, `lp_reference.py`, `scenario/_sb.py`.
  - `conftest.py`: `market_def` aggiunta a `KEEP_TABLES`.
- **CI**: `.github/workflows/ci.yml`.
- **Documenti**: questo report. ARCHITECTURE, PLAN e DATA_MODEL non sono stati toccati (vedi §7, P1).

## 3. Test eseguiti (in questo ambiente)

| Esecuzione | Esito |
|---|---|
| Suite completa, Python 3.13, SQLite + PostgreSQL 16 | **1.081 passati, 1 saltato.** Il salto è un test F0 specifico di SQLite nella variante PostgreSQL |
| Suite completa, Python 3.11, solo SQLite | **909 passati, 1 saltato.** Il salto è un test F0 che richiede PostgreSQL |
| Test F1 (46 file) | 816 test sul solo SQLite; 933 con le varianti PostgreSQL. Tutti passati |
| `ruff check src tests` | pulito |
| `fq db upgrade` → `fq arb --cycles 2 --verify` → `fq audit` (SQLite) | 738 valutazioni, **0 differenze R1**; audit `ok: true` |
| Python 3.12 | non disponibile in locale: coperto solo dalla CI (§4) |

### Copertura della matrice del piano (§4)

Ogni riga ha almeno un test eseguito e passato. Le righe con "DB" girano su SQLite e su PostgreSQL.

| # | Test | # | Test |
|---|---|---|---|
| 1 | `unit/test_examples_f1.py` (E1–E11, E7u, A1–A4) | 21 | `property/test_net_not_positive.py`, `integration/test_arb_eval_check.py` |
| 2 | `property/test_simple_engine.py` | 22 | `scenario/test_classification_table.py`: 19 casi, ogni `class_reason` |
| 3 | `property/test_engine_equivalence.py` | 23 | `scenario/test_bookmaker_dimensions.py`, `integration/test_license_regime.py` |
| 4–5 | `property/test_general_engine.py` | 24 | `unit/test_units_currency.py` |
| 6 | `property/test_lp_exact.py`: 600 problemi contro l'enumerazione dei vertici | 25 | `integration/test_threshold_lineage.py` |
| 7 | `unit/test_lp_degenerate.py` | 26 | `integration/test_leg_history.py` |
| 8 | `scenario/test_solver_failure.py` | 27 | `integration/test_cross_backend_determinism.py` + job CI `determinism` |
| 9–10 | `scenario/test_margins.py`: quote identiche e pareggi sono qui, non in un `test_identical_odds.py` separato | 28 | `leakage/test_arb_poisoned.py` |
| 11 | `unit/test_fee_bases.py` | 29 | `unit/test_opportunity_key.py` |
| 12 | `unit/test_rounding.py`, `property/test_rounding.py` | 30 | `unit/test_language.py` |
| 13 | `scenario/test_capacity.py` | 31 | `performance/test_decision_budget.py` |
| 14 | `scenario/test_leg_unavailable.py` | 32 | `scenario/test_palpable_errors.py` |
| 15 | `scenario/test_staleness_alignment.py` | 33 | `architecture/test_f1_scope.py` |
| 16 | `integration/test_concurrent_quote_change.py` | 34 | `scenario/test_market_enablement.py` |
| 17 | `scenario/test_postponed.py` | 35 | `architecture/test_engine_purity.py` |
| 18 | `property/test_no_mixed_rulesets.py`, `scenario/test_ruleset_unknown.py` | 36 | `property/test_capital_cap.py`, `scenario/test_capital_cap.py`, `integration/test_arb_eval_check.py` |
| 19 | `scenario/test_coverage.py`, `property/test_scenario_partition.py` | 37–38 | `scenario/test_unknown_step.py`, `scenario/test_unknown_min_stake.py` |
| 20 | `unit/test_structure_scope.py` | 39–40 | `contract/test_sim_profiles.py`, `architecture/test_no_capacity_defaults.py`, `property/test_validated_requirements.py` |

### Punti di attenzione richiesti

- **Solutore `Fraction` e certificato**
  - Ogni soluzione OPTIMAL ha un certificato verificato sul problema originale.
  - Certificato corrotto ⇒ `CERTIFICATE_FAILED`. Un'istanza nuova non viene salvata; un'istanza aperta diventa THEORETICAL / `CHECK_UNKNOWN`.
  - Il simplesso coincide con l'enumerazione dei vertici su 600 problemi.
- **Equivalenza esatta tra semplificato e generale**: uguaglianza di `Fraction`, senza tolleranza (P2).
- **Capitale `T = 100`**
  - Nel motore: verifica esatta e difesa in profondità.
  - Nel database: CHECK `capital_units <= total_stake_target` e `total_stake_target = 100`, entrambi testati.
  - E4: scelto `K̂ = 99,991`; esclusi 100,001, 100,002 e 100,012.
  - E5: scelto −0,10; escluso +0,50 con `K̂ = 102`.
  - Property: ogni valutazione salvata ha `K̂ ≤ T`.
- **Arrotondamento e commissioni**
  - Tutti i candidati sono salvati con `K̂` e il motivo di esclusione.
  - Basi `WINNINGS_PER_BET`, `STAKE`, `NONE`, `NET_MARKET_WINNINGS`; `min_fee` nel ricalcolo.
- **Passo o minimo sconosciuti**
  - Passo ignoto: `ROUNDING` e `NET_PROFIT` = UNKNOWN, nessun candidato, puntate nulle nel DB.
  - Minimo ignoto: `MIN_STAKE` = UNKNOWN.
  - In entrambi i casi la classe è THEORETICAL / `CHECK_UNKNOWN`, su SQLite e su PostgreSQL. Nessun default nel codice (test di architettura).
- **Ruleset rigorosamente identici**
  - Ruleset completi e diversi non vengono mai combinati: property con 200 esempi e 4 differenze minime su DB.
  - Ruleset assente, incompleto o non verificato ⇒ `RULESET` = UNKNOWN.
- **Riproducibilità**
  - Il digest delle valutazioni dello scenario ricco è identico su SQLite e PostgreSQL, su Python 3.11 e 3.13 e tra due esecuzioni: `dccd82154d9d…ad66c`, 278 valutazioni.
  - Ricostruzione R1 byte per byte di ogni valutazione.
- **Budget di 10 s**
  - Il budget è controllato tra una combinazione e l'altra e prima del commit.
  - Con budget 0 si ottengono `DecisionBudgetExceeded` e rollback completo: conteggi di valutazioni, decisioni e istanze aperte invariati. Il ciclo è FAILED con `DECISION_BUDGET_EXCEEDED`.
- **Nessuna valutazione parziale**
  - Una sola transazione con fencing per l'intera fase: qualunque eccezione fa rollback di tutto.
  - Un'istanza nuova senza ottimo certificato non viene salvata (§1.8).

## 4. Prestazioni (M15)

Profilo F1:
- 30 eventi;
- 12 bookmaker simulati (10 BACK, 2 exchange);
- 1.260 quote correnti;
- storico da 22.680 a 27.720 righe.

Si esegue 1 ciclo di riscaldamento, poi 5 cicli misurati. Il tempo va dall'inizio della fase al commit.

| Ambiente | Mediana | Massimo | Combinazioni per ciclo | Esito |
|---|---|---|---|---|
| Locale, Python 3.13, SQLite | 3,86 s | 4,51 s | 1.221–1.227 (≤ 1.350) | ≤ 10 s ✔ |
| Locale, Python 3.13, PostgreSQL 16 | 5,18 s | 5,62 s | 1.221–1.227 | ≤ 10 s ✔ |
| CI `ubuntu-24.04`, Python 3.11, SQLite | 4,90 s | 5,39 s | 1.221–1.227 | ≤ 10 s ✔ |
| CI `ubuntu-24.04`, Python 3.12, SQLite | 6,46 s | 7,14 s | 1.221–1.227 | ≤ 10 s ✔ |
| CI `ubuntu-24.04`, Python 3.13, SQLite | 4,94 s | 5,77 s | 1.221–1.227 | ≤ 10 s ✔ |
| CI `ubuntu-24.04`, Python 3.12, PostgreSQL 16 | 7,52 s | 7,63 s | 1.221–1.227 | ≤ 10 s ✔ (margine 2,4 s) |

- Per ciclo: circa 930–1.060 programmi risolti, 6.000–7.000 pivot, 1.300–1.650 candidati di arrotondamento, 230–270 istanze aperte rivalutate.
- Le metriche sono salvate in `cycle_phase_metric`.
- I conteggi per classe sono identici tra SQLite e PostgreSQL.

## 5. Risultati CI

Esecuzione `47506798326` sul commit `dd4d9b1`: **tutti i job sono verdi**.

| Job | Esito | Dettaglio |
|---|---|---|
| `lint` | success | `ruff check src tests` |
| `sqlite (3.11)` | success | 909 passati, 1 saltato; smoke `fq simulate`, `fq arb --verify`, `fq audit` |
| `sqlite (3.12)` | success | 909 passati, 1 saltato; smoke come sopra |
| `sqlite (3.13)` | success | 909 passati, 1 saltato; smoke: 738 valutazioni, 0 differenze R1, audit ok |
| `postgres` (3.12) | success | 1.081 passati, 1 saltato; smoke su PostgreSQL: 667 valutazioni, 0 differenze R1, audit ok |
| `determinism` | success | digest `dccd82154d9d…ad66c` (278 valutazioni) identico in 5 risultati: 3.11, 3.12 e 3.13 su SQLite; 3.12 su SQLite e su PostgreSQL |

Il saltato è lo stesso di F0: un test che richiede PostgreSQL nei job solo SQLite, oppure è specifico di SQLite nella variante PostgreSQL. Lo stato del commit di questo report è riportato nel messaggio di consegna.

## 6. Scelte di implementazione non fissate dal piano (da rivedere)

Nessuna di queste modifica una decisione approvata. Le segnalo perché il piano non le specifica.

1. **Moduli**
   - Il piano (W6, W7) prevede `validation.py`, `checks.py` e `classify.py`. Controlli temporali, controlli e classificazione stanno invece in `arbitrage/evaluate.py`; la tabella di classificazione è nella funzione `classify()`.
   - In più: `pool.py`, `profile.py`, `rebuild.py`, `orchestration/f1_simulation.py`.
2. **K_top**
   - Si applica a (selezione, lato) sull'intero pool idoneo dell'evento, non separatamente per classe di ruleset.
   - Effetto possibile: soltanto opportunità perse (P3). Le escluse sono contate in `candidates_excluded_by_k_top`.
3. **Quota effettiva per l'ordinamento**
   - BACK: `1 + (o − 1)(1 − c)`.
   - LAY: prezzo equivalente `1 + (o − 1)/(1 − c)`, il più basso è il migliore.
   - Commissione ignota o non sulla vincita ⇒ quota nominale.
4. **Esclusione a monte per ruleset**
   - Si escludono solo le combinazioni con ruleset *completi e diversi*.
   - Un ruleset assente o incompleto resta nel pool e la combinazione diventa `RULESET` = UNKNOWN, mai VALIDATED. Così ADR-011 (UNKNOWN) e M9 (esclusione) restano coerenti.
5. **Stato dell'evento**
   - Senza stato dell'evento non si creano nuove combinazioni; le istanze aperte vengono comunque rivalutate.
   - La vicinanza al calcio d'inizio non è filtrata a monte: produce `EVENT_STATE` = FAIL per le istanze nuove ed EXPIRED / `KICKOFF` per quelle aperte.
6. **Consenso e salto**
   - Il consenso usa solo il pool giocabile: i bookmaker REFERENCE non vi entrano.
   - Il riferimento per `ODDS_JUMP` è la versione valida a `decision_at − 600 s` (`as_of` a quell'istante).
7. **Configurazione point-in-time**
   - Si considerano le righe con `valid_from ≤ decision_at` e `created_at ≤ decision_at`.
   - L'istantanea della configurazione dei bookmaker e delle soglie è salvata in `config_version`, una per mercato, e riusata se identica.
8. **Profilo SIMULATION di riferimento**
   - Ruleset identico; passo 0,01 o 0,5; minimo 1 o 2 `SIM_UNITS`.
   - Exchange `NET_MARKET_WINNINGS` 5% e 2%.
   - Tutti valori simulati, dichiarati come dati e non come costanti del motore.
9. **Mondo simulato F1**
   - Il registro di riferimento fornisce al massimo 25 partite: si aggiungono 5 gare di ritorno per arrivare a 30 eventi.
   - Gli ultimi 2 eventi sono rinviati; l'errore palese è la HOME di `SIM_F1_B03` sul primo evento, con quota triplicata.

## 7. Problemi aperti e criteri non superati

| # | Problema | Stato |
|---|---|---|
| P1 | ARCHITECTURE §3.3.3–3.3.4, Appendice A5, PLAN AC-F1-16 e DATA_MODEL §6 non sono allineati a F1_PLAN rev. 3 | **Non fatto**: non ho modificato documenti approvati senza un'istruzione esplicita. Prevalgono F1_PLAN rev. 3 e gli ADR |
| C1 | AC-F1-20 per Python 3.12 | **Superato in CI** (job `determinism`); in locale verificato su 3.11 e 3.13 |
| C2 | AC-F1-10 su runner CI | **Superato**: massimo 7,63 s (PostgreSQL). Il margine sul budget di 10 s è di 2,4 s e i runner standard sono rumorosi (P7) |
| N1 | Concorrenza su SQLite | Il writer concorrente resta bloccato finché la fase non fa commit (lock di SQLite). Il test verifica comunque che la quota non entri nella decisione. Su PostgreSQL l'inserimento è davvero concorrente |
| N2 | Storico delle prestazioni | 22–28k righe invece di "circa 20.000", per effetto dei cicli di riscaldamento e misura |
| P2–P8 | Invariati (F1_PLAN §7) | Aperti |

**Nessun criterio di accettazione F1 risulta non superato**, né nei test locali né in CI.

Resta aperto un punto documentale: P1, cioè l'allineamento di ARCHITECTURE, PLAN e DATA_MODEL. Attende un'istruzione.
