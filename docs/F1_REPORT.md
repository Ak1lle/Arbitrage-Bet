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
| `1f7173f` | `docs/F1_REPORT.md` (prima versione) |
| (chiusura tecnica) | Allineamento di ARCHITECTURE, PLAN, DATA_MODEL; test K_top e commissioni LAY; controllo di regressione delle prestazioni; questo report aggiornato (§8) |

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
- **Documenti**: questo report. ARCHITECTURE, PLAN e DATA_MODEL sono allineati nella chiusura tecnica (§8.1).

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
| P1 | ARCHITECTURE §3.3.3–3.3.4, Appendice A5, PLAN AC-F1-16 e DATA_MODEL §6 non erano allineati a F1_PLAN rev. 3 | **Chiuso** nella chiusura tecnica (§8.1) |
| C1 | AC-F1-20 per Python 3.12 | **Superato in CI** (job `determinism`); in locale verificato su 3.11 e 3.13 |
| C2 | AC-F1-10 su runner CI | **Superato**: massimo 7,63 s (PostgreSQL). Il margine sul budget di 10 s è di 2,4 s e i runner standard sono rumorosi (P7) |
| N1 | Concorrenza su SQLite | Il writer concorrente resta bloccato finché la fase non fa commit (lock di SQLite). Il test verifica comunque che la quota non entri nella decisione. Su PostgreSQL l'inserimento è davvero concorrente |
| N2 | Storico delle prestazioni | 22–28k righe invece di "circa 20.000", per effetto dei cicli di riscaldamento e misura |
| P2–P8 | Invariati (F1_PLAN §7) | Aperti |

**Nessun criterio di accettazione F1 risulta non superato**, né nei test locali né in CI.

Il punto documentale P1 è chiuso nella §8.1; i punti ancora aperti sono elencati nella §8.6.

---

## 8. Chiusura tecnica (revisione F1, 2026-12-05)

Nessuna decisione architetturale modificata. Nessun bookmaker reale, nessuna API, nessuna
credenziale. F2 non iniziata. Il comportamento del motore è invariato: lo stesso digest di
determinismo `dccd82154d9d…ad66c` (278 valutazioni) prima e dopo questi interventi.

### 8.1 Documentazione allineata (punto 1)

Allineati a F1_PLAN rev. 3 e agli ADR accettati; descrivono il comportamento implementato.

| Documento | Modifiche |
|---|---|
| `ARCHITECTURE.md` (v0.2.2) | §0 stato; §3.3.2 uso effettivo del motore semplificato; §3.3.3 solutore `Fraction` con certificato (al posto della virgola mobile), base `STAKE`, `min_fee`; §3.3.4 arrotondamento con `K̂ ≤ T`, passo/minimo ignoti ⇒ UNKNOWN; §3.3.6 elenco reale dei controlli e WARN ammessi; nuovi §3.3.6-bis (pool, `K_top`, quota effettiva solo per l'ordinamento) e §3.3.9 (fase decisionale); Appendice A5 = E5 (−0,10, THEORETICAL); §6, §7, §10, §11, §12.0 |
| `PLAN.md` (v0.2.2) | stato delle fasi; AC-F1-02, 05, 10, 11, 16, 17 allineati; AC-F1-18…29 riportati da F1_PLAN §5 |
| `DATA_MODEL.md` (v0.2.2) | stato dello schema; §2 tabelle di configurazione come migrate (`bookmaker.nature`, `bookmaker_capacity`, regimi di licenza, trigger, lettura point-in-time); §6 tabelle F1 come migrate, con vincoli CHECK, `cycle_phase_metric` e lineage; §11 indici F1 |

Non modificati: `ADR.md` (ADR-028 riporta ancora "non ancora verificato: il codice F1 non esiste";
ADR accettato, non lo tocco senza istruzione), `F1_PLAN.md` (piano approvato, intestazione "nessun
codice F1"), `TRACEABILITY.md` (righe F1 ancora "pianificato" e con nomi di file di progetto).
Il diff completo è consegnato a parte.

### 8.2 K_top: pool globale contro per ruleset (punto 2)

Test `tests/property/test_k_top_scope.py`. La variante per ruleset è un'implementazione di
riferimento **solo nel test**: per ogni ruleset completo R, `pool.combinations` sul sotto-pool delle
quote con ruleset R o assente/incompleto. Il codice di produzione non è cambiato.

Dati di test: 10 bookmaker simulati (8 BACK, 2 exchange BACK/LAY), quote intere generate da
`random.Random(seed)` con rumore da −7% a +6% sulle quote eque. Il generatore è volutamente generoso
di arbitraggi lordi: i numeri assoluti **non** sono rappresentativi di dati reali, conta il confronto.

| Caso | Eventi | Combinazioni globale / per ruleset | Opportunità¹ globale / per ruleset | Perse | di cui VALIDATED | Eventi con la migliore persa² |
|---|---|---|---|---|---|---|
| Ruleset unico (come il profilo SIMULATION F1) | 60 | 2.700 / 2.700 | 2.327 / 2.327 | **0** | 0 | 0 |
| Due ruleset completi diversi + ruleset ignoto | 200 | 6.211 / 14.390 | 5.259 / 10.600 | **5.341** | 1.014 | 4 |
| Due ruleset completi diversi | 200 | 3.623 / 13.889 | 2.972 / 8.263 | **5.291** | 4.209 | 11 |

¹ combinazioni per cui `evaluate` produce una valutazione (lordo positivo). ² eventi in cui il massimo
`P̂_min` è raggiungibile solo con la variante per ruleset.

Ripartizione delle perse: caso misto 3.415 THEORETICAL/`CHECK_UNKNOWN` (ruleset ignoto), 912
`NET_NOT_POSITIVE`, 1.014 VALIDATED; caso a due ruleset 1.082 `NET_NOT_POSITIVE`, 4.209 VALIDATED.

Esito:
- **nessuna delle due varianti** forma combinazioni con ruleset completi e diversi (verificato su ogni combinazione);
- ogni combinazione globale è anche nella variante per ruleset (il sotto-pool può solo migliorare il rango);
- con un solo ruleset — il caso del profilo F1 e del simulatore di riferimento — le varianti coincidono;
- con ruleset misti il `K_top` globale perde molte combinazioni, perché le migliori quote di un ruleset occupano i posti e poi vengono scartate come incompatibili. Le perdite sono solo conservative (mai false opportunità), ma in 4–11 eventi su 200 si perde la migliore.

**Comportamento non modificato**, come richiesto. Decisione all'utente: mantenere il `K_top` globale
(P3) o applicarlo per ruleset. Il costo della variante per ruleset è al più ×(numero di ruleset) di
combinazioni per evento; rientra nel limite M15 solo se i ruleset distinti sono pochi.

### 8.3 Commissioni LAY e quota effettiva (punto 3)

Test `tests/unit/test_lay_fee_ordering.py` (19 test, eseguiti e passati):
- quota effettiva LAY esatta per base: `NONE`, `WINNINGS_PER_BET` 5%, `NET_MARKET_WINNINGS` 2% e 5%, `STAKE` (⇒ nominale), ignota (⇒ nominale), schedule incompleta (⇒ nominale), aliquota 0;
- ordinamento LAY per quota effettiva crescente, diverso da quello nominale (la LAY nominalmente migliore, 2,10 al 5%, esce da `K_top`);
- a parità di quota nominale, commissione maggiore ⇒ rango peggiore; pareggi per (codice, `fact_uid`);
- property (300 esempi): LAY effettiva ≥ nominale e crescente nell'aliquota; BACK ≤ nominale e decrescente;
- **payoff e netto**: per cinque basi la valutazione S-B è confrontata con un ricalcolo **a mano** (formule F1_PLAN §1.3–1.4) dalla quota nominale e dalla fee schedule: profitti per scenario, `P̂_min`, liability e `K̂` coincidono esattamente; la gamba salva la quota nominale e per la LAY `effective_odds = null`; sostituendo la quota effettiva il risultato sarebbe diverso;
- S-A con commissione sulla vincita: `effective_odds` nel payload è solo informativa; lordo, `F_op` e netto per scenario sono quelli della quota nominale con la commissione.

### 8.4 Prestazioni (punto 4)

Nessuna ottimizzazione del motore; budget di 10 s invariato.
- `PhaseReport` ora scompone il tempo in `read_s`, `evaluate_s`, `persist_s` e `commit_s` (solo metriche di `cycle_phase_metric`; payload, lineage e digest invariati).
- `tests/performance/perf_gate.py` confronta le misure con `tests/performance/perf_baseline.json` (valori CI della §4): OVER_BUDGET (> 10 s, errore), NEAR_BUDGET (> 8 s, avviso), REGRESSION (> +20% sul massimo di riferimento, avviso). Una misura PostgreSQL assente è un errore.
- In CI la tabella compare nel riepilogo del job `postgres` (anche se i test falliscono) e del job `determinism` (tutti i backend), con annotazioni `::warning::` / `::error::`.
- `tests/performance/test_perf_gate.py` verifica che regressione, vicinanza al budget, superamento e assenza di PostgreSQL vengano segnalati.

Misure locali dopo le modifiche (Python 3.13, 1 + 5 cicli):

| Backend | Mediana | Massimo | Letture | Valutazioni | Scritture | Commit |
|---|---|---|---|---|---|---|
| SQLite | 3,98 s | 4,18 s | 0,21 s | 1,66 s | 2,00 s | 0,04 s |
| PostgreSQL 16 | 4,73 s | 5,54 s | 0,19 s | 1,69 s | 2,83 s | 0,01 s |

Su PostgreSQL la voce dominante è la scrittura (persistenza di valutazioni, gambe, scenari e lineage).

### 8.5 Verifiche di chiusura (punto 5)

| Verifica | Esito |
|---|---|
| Suite completa, Python 3.13, SQLite + PostgreSQL 16 | **1.107 passati, 1 saltato** (test specifico di SQLite nella variante PostgreSQL) |
| Suite completa, Python 3.11, solo SQLite | **935 passati, 1 saltato** (test che richiede PostgreSQL); digest di determinismo identico `dccd82154d9d…` |
| `ruff check src tests` | pulito |
| Ricostruzione R1 da CLI (`fq arb --cycles 2 --verify`) | SQLite: 725 valutazioni, **0 differenze**; PostgreSQL: 725 valutazioni, **0 differenze**; classi identiche; `fq audit` ok su entrambi |
| Determinismo (scenario ricco) | digest `dccd82154d9d…ad66c`, 278 valutazioni, identico su SQLite e PostgreSQL (3.13) e uguale a quello registrato prima della chiusura |
| CI, run `47514286063` sul commit `ac7d8b0` | **tutti i job verdi**: `lint`; `sqlite` 3.11 / 3.12 / 3.13 con 935 passati e 1 saltato ciascuno; `postgres` con 1.107 passati e 1 saltato; smoke `fq arb --verify` con 725 valutazioni e 0 differenze R1 in tutti e quattro i job; `determinism` con un digest unico su 3.11, 3.12, 3.13 × SQLite e PostgreSQL |

Controllo delle prestazioni nella CI `47514286063` (massimo; scomposizione in mediane):

| Backend/Python | Mediana | Massimo | Riferimento | Δ | Budget | Letture | Valutazioni | Scritture | Esito |
|---|---|---|---|---|---|---|---|---|---|
| postgresql/3.12 | 7,62 s | 7,96 s | 7,63 s | +4% | 80% | 0,24 s | 2,44 s | 4,90 s | OK (soglia NEAR_BUDGET 8 s) |
| sqlite/3.11 | 7,39 s | 7,83 s | 5,39 s | +45% | 78% | 0,34 s | 4,20 s | 2,78 s | **REGRESSION** (avviso) |
| sqlite/3.12 (job sqlite) | 5,02 s | 5,84 s | 7,14 s | −18% | 58% | 0,27 s | 2,38 s | 2,34 s | OK |
| sqlite/3.12 (job postgres) | 3,68 s | 4,01 s | 7,14 s | −44% | 40% | 0,19 s | 1,75 s | 1,62 s | OK |
| sqlite/3.13 | 4,08 s | 4,52 s | 5,77 s | −22% | 45% | 0,23 s | 1,97 s | 1,97 s | OK |

Lettura: il codice del motore non è cambiato e il digest è identico. L'avviso su sqlite/3.11 viene
dalle valutazioni pure (4,20 s contro circa 2 s negli altri job), cioè con ogni probabilità da un
runner più lento (P7), non da una regressione del codice. Il controllo ha comunque reso l'avviso
visibile, come richiesto. Su PostgreSQL il massimo è 7,96 s (80% del budget, margine 2,0 s) e la
scrittura pesa circa il 64% della mediana.

### 8.6 Punti aperti dopo la chiusura

| # | Punto | Stato |
|---|---|---|
| K1 | `K_top` globale perde opportunità con ruleset misti (§8.2) | **Chiuso**: K_top per ruleset approvato e implementato (ADR-033, §9) |
| D1 | ADR-028 "non ancora verificato", intestazione di F1_PLAN, righe F1 di TRACEABILITY | **Chiuso** (§9.3) |
| P2–P8 | Invariati (F1_PLAN §7) | Aperti |

---

## 9. K_top per ruleset e chiusura della documentazione (2026-12-05)

Decisione dell'utente: `K_top` separato per ruleset completo, registrata come **ADR-033**. Nessun'altra
decisione modificata; payoff, commissioni, profitto netto e classificazione invariati. Nessun
bookmaker reale, API o credenziale; F2 non iniziata.

### 9.1 Implementazione

`arbitrage/pool.py`:
- `ruleset_pools`: un pool per ogni ruleset completo dell'evento, con le quote di quel ruleset più quelle con ruleset assente o incompleto; un solo pool se nessun ruleset è completo;
- `K_top = 3` per (selezione, lato) dentro ogni pool, con lo stesso ordinamento per quota effettiva;
- combinazioni S-A e S-B solo dentro un pool; una combinazione presente in più pool (solo gambe a ruleset ignoto) è tenuta una volta, dal primo pool in ordine canonico;
- `candidates_excluded_by_k_top` è il conteggio del pool che ha prodotto la combinazione.

Il ruleset assente o incompleto continua a dare `RULESET = UNKNOWN` (mai VALIDATED): il controllo in
`evaluate.py` non è cambiato. L'algoritmo precedente è conservato solo nei test
(`tests/k_top_legacy.py`) come termine di confronto.

### 9.2 Test e risultati prima/dopo

| Test | Cosa dimostra |
|---|---|
| `property/test_k_top_scope.py` | produzione ≡ riferimento indipendente per ruleset; ogni combinazione del comportamento precedente resta prodotta; opportunità recuperate; nessun VALIDATED/SUSPICIOUS con ruleset ignoto o non identico; con soli ruleset ignoti un unico pool, sempre THEORETICAL |
| `property/test_no_mixed_rulesets.py` | property (200 + 300 esempi, ora anche con exchange e LAY): mai due ruleset completi diversi in una combinazione; nessun duplicato |
| `integration/test_cross_backend_determinism.py` | scenario ricco a ruleset misti (2 ruleset completi + 1 incompleto) su SQLite e PostgreSQL: digest identico, R1 byte per byte di ogni valutazione, mai ruleset completi diversi, mai VALIDATED/SUSPICIOUS con ruleset ignoto |
| `scenario/test_ruleset_unknown.py` (esistente) | ruleset assente, incompleto o con differenza minima ⇒ `RULESET = UNKNOWN`, mai VALIDATED, su entrambi i database |
| `performance/test_decision_budget.py` | benchmark sul profilo di riferimento e su una variante a ruleset misti, con K_top per ruleset e con l'algoritmo precedente |

Opportunità (combinazioni con lordo positivo valutate da `evaluate`), dati di test simulati:

| Caso | Combinazioni prima → dopo | Opportunità prima → dopo | Recuperate | VALIDATED prima → dopo | Eventi con migliore recuperata |
|---|---|---|---|---|---|
| Ruleset unico, 60 eventi | 2.700 → 2.700 | 2.327 → 2.327 | 0 | 2.033 → 2.033 | 0 |
| Due ruleset + ignoto, 200 eventi | 6.211 → 14.390 (×2,32) | 5.259 → 10.600 | 5.341 | 1.037 → 2.051 | 4 |
| Due ruleset, 200 eventi | 3.623 → 13.889 (×3,83) | 2.972 → 8.263 | 5.291 | 2.492 → 6.701 | 11 |
| Solo ruleset ignoti, 40 eventi | 1.800 → 1.800 | 1.571 → 1.571 | 0 | 0 → 0 | 0 |

Nessuna valutazione VALIDATED o SUSPICIOUS ha un ruleset ignoto o diverso (0 su 2.051 e su 6.701).

### 9.3 Documentazione residua (D1)

| Documento | Modifica |
|---|---|
| `ADR.md` (v0.2.5) | ADR-028: aggiunta una nota "Stato di implementazione" (verificato in CI), testo e decisione invariati; nuovo **ADR-033** (K_top per ruleset), che sostituisce la regola di F1_PLAN M9 |
| `F1_PLAN.md` | intestazione con lo stato attuale e lo stato storico della rev. 3; rimando ad ADR-033 in M9 e P3; §9 marcata "alla data della rev. 3"; nuova §10 "Revisioni successive all'approvazione". Il testo approvato è conservato |
| `TRACEABILITY.md` (v0.2.2) | righe F1 con i test reali e lo stato "F1 verificato in CI" dove coperte; righe miste marcate per fase (es. segnali F2 pianificati); nuove RQ-42…RQ-50 |
| `ARCHITECTURE.md` (v0.2.3), `DATA_MODEL.md`, `PLAN.md` | §3.3.6-bis e changelog per ADR-033; semantica di `candidates_excluded_by_k_top`; nota in PLAN |

### 9.4 Prestazioni (budget 10 s vincolante)

Variante a ruleset misti del profilo F1 (solo test): `SIM_F1_B02/B04/B06/B08/B10` e `SIM_F1_X2` con un
ruleset completo diverso. Limite teorico con 2 ruleset: 2 × (27 + 9) = 72 combinazioni per evento,
≤ 2.160 per ciclo (verificato dal test). Misure locali, Python 3.13, 1 + 5 cicli:

| Backend | Mondo | K_top | Combinazioni/ciclo | Valutazioni/ciclo | Mediana | Massimo |
|---|---|---|---|---|---|---|
| SQLite | riferimento (ruleset unico) | per ruleset | 1.221–1.227 | 438–499 | 3,79 s | 4,44 s |
| SQLite | ruleset misti | precedente | 441–477 | 155–173 | 1,43 s | 1,70 s |
| SQLite | ruleset misti | per ruleset | 1.968–1.978 | 216–275 | 2,25 s | 2,62 s |
| PostgreSQL 16 | riferimento (ruleset unico) | per ruleset | 1.221–1.227 | 438–499 | 5,99 s | 7,82 s |
| PostgreSQL 16 | ruleset misti | precedente | 441–477 | 155–173 | 1,83 s | 2,03 s |
| PostgreSQL 16 | ruleset misti | per ruleset | 1.968–1.978 | 216–275 | 3,15 s | 3,52 s |

- Sul mondo di riferimento le combinazioni sono le stesse di prima (1.221–1.227): il cambiamento non costa nulla.
- Con ruleset misti le combinazioni crescono di circa 4,3 volte e il tempo di circa 1,6–1,7 volte, ma restano sotto il riferimento: ogni pool ha meno bookmaker e quindi meno arbitraggi lordi da valutare e salvare.
- Il massimo locale PostgreSQL sul riferimento (7,82 s) è più alto delle misure locali precedenti (5,54–5,62 s) con codice identico per quel mondo: rumore della macchina locale. Il controllo di regressione lo mostra; la voce che cresce è la scrittura.

### 9.5 Verifiche finali

| Verifica | Esito |
|---|---|
| Suite completa, Python 3.13, SQLite + PostgreSQL 16 | **1.117 passati, 1 saltato** |
| Suite completa, Python 3.11, solo SQLite | **942 passati, 1 saltato** |
| `ruff check src tests` | pulito |
| Determinismo, scenario ricco (ruleset unico) | `dccd82154d9d…ad66c`, 278 valutazioni: **invariato** rispetto a prima di ADR-033; uguale su SQLite e PostgreSQL, Python 3.11 e 3.13 |
| Determinismo, scenario ricco a ruleset misti | `f80f1d03508ab49f…`, 254 valutazioni, uguale su SQLite e PostgreSQL, Python 3.11 e 3.13 |
| R1 da CLI (`fq arb --cycles 2 --verify`) | SQLite e PostgreSQL: 837 valutazioni ricostruite, **0 differenze** |
| Audit (`fq audit`) | `ok: true` su entrambi, zero anomalie |
| CLI, vecchio e nuovo `pool.py` sullo stesso mondo | risultati identici (298 + 539 valutazioni). I totali della CLI variano tra esecuzioni (738, 667, 725, 837) perché il mondo dipende dall'ora di avvio, non dal codice |
| CI, run `47518834819` sul commit `0a7c34d` | tutti i job verdi (§9.6) |

### 9.6 CI

Run `47518834819` sul commit `0a7c34d`: **tutti i job verdi**.

| Job | Esito |
|---|---|
| `lint` | success |
| `sqlite` 3.11 / 3.12 / 3.13 | success: 942 passati, 1 saltato ciascuno; smoke CLI con 837 valutazioni, 0 differenze R1, audit ok |
| `postgres` (3.12) | success: 1.117 passati, 1 saltato; smoke CLI su PostgreSQL con 837 valutazioni, 0 differenze R1, audit ok |
| `determinism` | success: `rich` = `dccd82154d9d…ad66c` (278) e `rich_mixed_rulesets` = `f80f1d03508a…a5fe8c` (254), ciascuno identico su 3.11, 3.12, 3.13 × SQLite e PostgreSQL |

Prestazioni in CI (massimo ≤ 10 s in tutti i casi):

| Backend/Python | Mondo, K_top | Mediana | Massimo | Esito del controllo |
|---|---|---|---|---|
| postgresql/3.12 | riferimento, per ruleset | 6,57 s | 7,99 s | OK (+5% sul riferimento 7,63 s; 80% del budget) |
| postgresql/3.12 | ruleset misti, per ruleset | 3,29 s | 3,71 s | OK |
| postgresql/3.12 | ruleset misti, precedente | 2,18 s | 2,36 s | OK |
| sqlite/3.11 | riferimento, per ruleset | 6,60 s | 7,29 s | **REGRESSION** (+35%), valutazioni pure 3,81 s contro circa 2 s negli altri job |
| sqlite/3.11 | ruleset misti, per ruleset / precedente | 3,65 / 2,36 s | 4,36 / 2,48 s | OK |
| sqlite/3.12 (due job) | riferimento, per ruleset | 4,23–5,09 s | 4,81–5,53 s | OK |
| sqlite/3.12 (due job) | ruleset misti, per ruleset / precedente | 2,44–2,96 / 1,60–1,83 s | 3,12–3,35 / 1,77–1,94 s | OK |
| sqlite/3.13 | riferimento, per ruleset | 4,30 s | 4,57 s | OK (−21%) |
| sqlite/3.13 | ruleset misti, per ruleset / precedente | 2,61 / 1,57 s | 3,13 / 1,59 s | OK |

Lettura:
- sul mondo di riferimento il codice di selezione è equivalente al precedente (stesse combinazioni, stesso digest): le variazioni di tempo sono del runner;
- l'avviso su sqlite/3.11 si ripete come nella run precedente e nasce dalle valutazioni pure, con codice motore invariato: runner più lento (P7);
- PostgreSQL resta il punto più vicino al limite: 7,99 s, appena sotto la soglia di avviso di 8 s, con la scrittura come voce principale. Il budget di 10 s non è mai superato; il margine è di circa 2 s.

## 10. Ottimizzazione delle prestazioni della fase decisionale (C1 + C2 + I2, 2026-12-05)

Interventi approvati dall'utente dopo l'indagine sulle prestazioni (superamento del budget nella run
`47522486361`, §9.3 di F1_FINAL_ACCEPTANCE). Sviluppati sul branch `claude/f1-perf-optimization` e
integrati in `claude/f1-arbitrage` per avanzamento rapido (fast-forward, commit invariati).

**Non modificati:** payoff, commissioni, arrotondamenti, classificazioni, soglie, solutore, regole dei ruleset,
K_top / ADR-033, budget di 10 s, AC-F1-10, ADR-032. **C3** (intervento sul calcolo) **non applicato**.

### 10.1 Commit

| Commit | Contenuto |
|---|---|
| `985cb20` | **C1** — `persist_batch()`: per ogni mercato le valutazioni sono scritte in blocco dopo il ciclo di valutazione, nello stesso ordine (opportunità nuove, decisioni, `decision_input`, `arb_evaluation`, `arb_leg`, `arb_scenario_result`, aggiornamento delle opportunità EXPIRED). INSERT con `RETURNING` ordinato per parametro: ID identici all'inserimento riga per riga. `DecisionRecorder.values()` calcola gli stessi campi di `record()`; impronta dell'ambiente calcolata una volta per lotto (valore identico). Test di equivalenza nel repository. |
| `c41e25a` | **C2** — `render_nulls` sulle INSERT in blocco: una sola INSERT multi-riga per tabella. Statement per ciclo su PostgreSQL: 2.368 → 341 (C1) → 23. |
| `86b00fb` | **I2** — solo CI: `.github/scripts/runner_info.py` registra modello CPU, vCPU, frequenza, steal/iowait del runner nei job `sqlite` e `postgres`; non fa mai fallire un job. |

Transazione unica, `check_budget()` prima di ogni valutazione e prima del commit e rollback di ADR-032
sono invariati. La persistenza resta dentro la fase misurata: nessuna parte esclusa dal budget.

### 10.2 Equivalenza funzionale

| Verifica | Esito |
|---|---|
| Dump completo di 40 tabelle (ordinate per chiave primaria), `716804e` contro C1 e contro C2, SQLite e PostgreSQL, 4 carichi (148.671 / 106.028 / 8.109 / 7.447 righe) | 16/16 identici, 0 differenze |
| R1 ricostruita su tutte le valutazioni (2.592 / 1.334 / 278 / 254) | identica, 0 differenze |
| `run_audit` | ok, identico |
| `tests/integration/test_persist_batch_equivalence.py` | copia della `persist` di `716804e` (`tests/persist_legacy.py`) contro la produzione: snapshot, R1 e audit identici su 4 carichi × backend; un'inversione deliberata dell'ordine delle decisioni viene rilevata |
| Digest di determinismo | `rich` = `dccd82154d9d…715ad66c` (278), `rich_mixed_rulesets` = `f80f1d03508a…c188a5fe8c` (254): invariati, uguali su 3.11/3.12/3.13 × SQLite/PostgreSQL |

Colonne escluse dal confronto: solo valori volatili non di risultato (tempi in `cycle_phase_metric.metrics`,
owner e orari del lease).

### 10.3 Prestazioni

Locale (Python 3.13, PostgreSQL 16, profilo di riferimento, 6 esecuzioni × 5 cicli misurati per versione,
versioni alternate):

| Versione | Backend | Mediana | p90 | Massimo | persist (mediana) |
|---|---|---|---|---|---|
| `716804e` | PostgreSQL | 5,19 s | 5,89 s | 6,26 s | 3,21 s |
| C1 + C2 | PostgreSQL | 2,59 s | 2,78 s | 2,96 s | 0,74 s |
| `716804e` | SQLite | 3,79 s | 4,33 s | 4,53 s | 1,86 s |
| C1 + C2 | SQLite | 2,18 s | 2,43 s | 2,48 s | 0,35 s |

CI, run `47543408433` su `86b00fb`, PostgreSQL riferimento (3 tentativi del job `postgres`):

| Tentativo | Runner (I2) | Mediana | Massimo | % budget |
|---|---|---|---|---|
| 1 | Xeon 6975P-C, 3,90 GHz | 3,32 s | 3,67 s | 37% |
| 2 | Xeon Platinum 8573C, 3,0–3,1 GHz | 4,27 s | 5,15 s | 52% |
| 3 | Xeon 6975P-C, 3,89–3,92 GHz | 3,16 s | 3,53 s | 35% |

Prima dell'ottimizzazione il massimo PostgreSQL in CI era tra 6,97 s e oltre 10 s (run fallita).
Il controllo di regressione segnala −32…−54% rispetto al riferimento registrato (7,63 s, non aggiornato).
SQLite 3.11, prima in REGRESSION, è OK (4,24 / 4,68 s).

Dopo C2 il tempo residuo è dominato dal calcolo esatto (`evaluate`, circa 62% della fase), non toccato.
Rapporto completo: F1_PERFORMANCE_OPTIMIZATION_REPORT (consegnato all'utente).

### 10.4 Limiti

- Sui runner lenti il massimo può superare 5 s (5,15 s su 1 dei 3 campioni), restando al 52% del budget.
- 3 campioni CI: la variabilità dei runner standard (P7) resta; I2 la rende misurabile.
- `tests/performance/perf_baseline.json` non aggiornato (decisione dell'utente).
