# Matrice requisiti → moduli → test — v0.2.3

Data: 2026-12-05 (v0.2.1 del 2026-12-04, aggiornata a fine F0). v0.2.3 (chiusura F1, D-2 di
F1_FINAL_ACCEPTANCE): nuove righe RQ-51…RQ-53 che collegano AC-F1-08, AC-F1-18 e AC-F1-22 ai test
già esistenti e verificati; nessun test, requisito o stato precedente modificato. v0.2.2: righe F1 aggiornate ai test
reali dopo l'implementazione di F1 e la chiusura tecnica; nuove righe RQ-42…RQ-50 per i requisiti
introdotti dal piano F1 rev. 3 e da ADR-033. I requisiti esistenti non sono stati riformulati.

Stati:
- **verificato in CI**: test scritti ed eseguiti in locale su SQLite 3.53.1 e PostgreSQL 16.15
  (Python 3.13 e 3.11) **e verificato in CI** (GitHub Actions run 47395295844 sul commit
  `d59c14e`: SQLite con Python 3.11–3.13, PostgreSQL 16). Dettagli in [F0_REPORT.md](F0_REPORT.md).
- **F1 verificato in CI**: test F1 scritti ed eseguiti in locale (Python 3.13 su SQLite e PostgreSQL 16,
  Python 3.11 su SQLite) e in CI (SQLite con Python 3.11–3.13, PostgreSQL 16 con Python 3.12, job
  `determinism`); esecuzioni e run in [F1_REPORT.md](F1_REPORT.md) §3, §5, §8 e §9. F1 è in attesa
  dell'approvazione finale dell'utente.
- **pianificato**: test non ancora scritti (fasi successive). I nomi dei file sono proposte.

Per F0 e F1 i nomi indicati sono quelli reali (file di test sotto `tests/`). Dove una riga copre più
fasi, lo stato è indicato per fase.

Origine: **R** = regola dell'utente, **C** = correzione della revisione v0.2 (C1–C8),
**K** = correzione finale v0.2.1 (K1–K8), **D** = decisione formalizzata.

| Req | Requisito | Origine | Moduli | Test | Criterio | Stato |
|---|---|---|---|---|---|---|
| RQ-01 | Nessuna esecuzione, nessun conto, unità teoriche | R, D | tutto il sistema | `architecture/test_architecture.py::test_no_network_or_betting_libraries_imported`, `::test_no_betting_or_network_dependencies_declared`, `::test_no_placement_endpoints_or_functions`; F1: `unit/test_units_currency.py`, `unit/test_language.py`, `architecture/test_f1_scope.py` | AC-F0-14, AC-F1-09 | F0 e F1 verificati in CI |
| RQ-02 | Nessuna API key nel codice | R | core/settings | `architecture/test_architecture.py::test_no_secrets_in_repository`, `::test_no_env_file_committed`, `::test_settings_have_no_credential_defaults` | AC-F0-14 | verificato in CI |
| RQ-03 | Fonti reali solo con approvazione | R, D | providers/registry | `contract/test_provider_contract.py::test_registry_starts_only_approved_sources`, `::test_registry_rejects_nature_mismatch`, `::TestContractKit` | AC-F0-13 | verificato in CI |
| RQ-04 | Ogni dato ha fonte e quattro tempi | R, C1 | core, ingestion, db | `unit/test_time_and_values.py`, `integration/test_schema_migrations.py::test_ac_f0_03_*`, `::test_ac_f0_04_available_before_fetched_rejected_by_database`, `integration/test_ingestion.py::test_quarantine_clock_skew_and_missing_observed` | AC-F0-03, AC-F0-04 | verificato in CI |
| RQ-05 | Query point-in-time corrette | C1 | repository | `property/test_as_of_reference.py::test_ac_f0_05_as_of_matches_brute_force` (500 esempi per backend) | AC-F0-05 | verificato in CI |
| RQ-06 | Nessun leakage (dati futuri avvelenati) | R, C1 | repository, arbitrage, stats | `leakage/test_poisoned_future.py::test_ac_f0_06_*`; F1: `leakage/test_arb_poisoned.py`, `integration/test_concurrent_quote_change.py` | AC-F0-06, AC-F1-07 | F0 e F1 verificati in CI |
| RQ-07 | Lineage: input registrati e decisioni ricostruibili con livelli R1/R2 | C1, C5, K4 | lineage | `integration/test_lineage.py::test_ac_f0_07_*` (4 test); F1: `integration/test_leg_history.py`, `integration/test_cross_backend_determinism.py` (R1 di ogni valutazione), smoke `fq arb --verify` | AC-F0-07, AC-F1-06 | F0 e F1 verificati in CI |
| RQ-08 | Natura come composizione, politiche P1–P4 | R, C4 | lineage, arbitrage, signals | `unit/test_nature_policies.py` (6 test); F1: `architecture/test_f1_scope.py`, `integration/test_license_regime.py` | AC-F0-08, AC-F1-12 | F0 e F1 verificati in CI; parte segnali (F2) pianificata |
| RQ-09 | Distinguere mancante, non disponibile, stimato, simulato | R, C4 | core, ingestion | `unit/test_time_and_values.py::test_value_status_categories_are_distinct`, `::test_source_time_requires_consistent_status`, `integration/test_ingestion.py::test_quarantine_clock_skew_and_missing_observed` | AC-F0-09 | verificato in CI |
| RQ-10 | Motore semplificato all-BACK con formule originali | C2, K1 | arbitrage/simple | `property/test_simple_engine.py` (P1, P9, P10), `architecture/test_engine_purity.py` | AC-F1-01 | F1 verificato in CI |
| RQ-11 | Commissioni per operazione e base, arrotondamenti | C2, K1 | fees, arbitrage | `unit/test_fee_bases.py`, `unit/test_lay_fee_ordering.py`, `unit/test_rounding.py`, `property/test_rounding.py` (P7), `unit/test_examples_f1.py` | AC-F1-02, AC-F1-16 | F1 verificato in CI |
| RQ-12 | Equivalenza di mercato e regolamento | C2 | markets | `property/test_no_mixed_rulesets.py`, `property/test_k_top_scope.py`, `scenario/test_ruleset_unknown.py`, `integration/test_cross_backend_determinism.py` (variante a ruleset misti) | AC-F1-03 | F1 verificato in CI |
| RQ-13 | Quattro classi di opportunità | C2 | arbitrage/classification | `scenario/test_classification_table.py`, `scenario/test_palpable_errors.py` | AC-F1-04, AC-F1-11 | F1 verificato in CI |
| RQ-14 | Quote obsolete, sospensioni, limiti, sincronizzazione | R, C2 | arbitrage/validation | `scenario/test_staleness_alignment.py`, `scenario/test_leg_unavailable.py`, `scenario/test_capacity.py`, `scenario/test_postponed.py` | AC-F1-05 | F1 verificato in CI |
| RQ-15 | Mai presentare un arbitraggio come garantito | R, C2 | arbitrage, notify, dashboard | `unit/test_language.py` | AC-F1-09 | F1 verificato in CI (arbitrage); notify e dashboard pianificati (F2) |
| RQ-16 | Storico di ogni gamba e profitto per scenario | C2, K1 | arbitrage, db | `integration/test_leg_history.py`, `integration/test_arb_eval_check.py` | AC-F1-06 | F1 verificato in CI |
| RQ-17 | Transizioni del segnale formali; candidati e respinti conservati | R, C5 | signals | `unit/test_signal_transitions.py` (tutte le coppie) | AC-F2-06 | pianificato |
| RQ-18 | Versioni del segnale ricostruibili | C5 | signals, lineage | `integration/test_signal_versions.py` | AC-F2-07 | pianificato |
| RQ-19 | Esito per gamba ≠ esito dell'opportunità, BACK e LAY | C5, K1 | evaluation | `unit/test_leg_outcome.py` | F5 (criteri da definire prima di F5) | pianificato |
| RQ-20 | CLV formalizzato; non definito senza chiusura | C6 | evaluation | `unit/test_clv.py` | F7 (da definire) | pianificato |
| RQ-21 | Metriche separate: ROI teorico, CLV, calibrazione, qualità | C6 | evaluation, dashboard | `unit/test_metrics_separation.py` | F5, F7 (da definire) | pianificato |
| RQ-22 | Outbox: schema, scrittura transazionale, identificativi (F0) | C7, K6 | notify/outbox | `integration/test_outbox.py::test_ac_f0_12_*` (4 test), `architecture/test_architecture.py::test_sending_logic_absent_in_f0` | AC-F0-12 | verificato in CI |
| RQ-23 | Consegna at-least-once, retry, UNCERTAIN, riconciliazione, ID conservati (F2) | C7, K6, K8 | notify/delivery | `unit/test_delivery_state_machine.py`, `integration/test_delivery_crash.py`, `integration/test_delivery_concurrency.py` | AC-F2-01 … AC-F2-05 | pianificato |
| RQ-24 | Cicli concorrenti, idempotenza, transazioni | C8 | orchestration, ingestion | `integration/test_lease.py::test_ac_f0_10_*` (7 test), `integration/test_ingestion.py::test_ac_f0_11_*` (3 test), `::test_end_to_end_cycles_under_lease` | AC-F0-10, AC-F0-11 | verificato in CI |
| RQ-25 | Test di integrazione PostgreSQL prima della produzione | C8 | db | intera suite parametrizzata sul backend (`tests/conftest.py::db`), `integration/test_schema_migrations.py::test_ac_f0_02_*`; job CI `postgres` | AC-F0-01, AC-F0-02 | verificato in CI (job `postgres`) e in locale |
| RQ-26 | Storico senza orario gestito | C8 | ingestion, repository | `unit/test_usability.py::test_day_precision_only_after_end_of_day_plus_lag` | AC-F0-04 | verificato in CI |
| RQ-27 | Coda della matrice: nessuna massa persa, inventata o assegnata arbitrariamente | C3, K2 | stats | `property/test_score_matrix_tail.py`, `unit/test_tail_example_b.py` | F6 (criteri da definire prima di F6) | pianificato |
| RQ-28 | Regolarizzazione, campione insufficiente, incertezza | C3 | stats | `unit/test_insufficient_sample.py`, `unit/test_uncertainty.py` | F6 | pianificato |
| RQ-29 | Vincoli e limiti di Dixon-Coles | C3 | stats | `property/test_dixon_coles_rho_bounds.py`, `property/test_dc_marginals.py` | F6 | pianificato |
| RQ-30 | xG reali distinti da stimati | C3 | stats, ingestion | `unit/test_xg_nature.py` | F6 | pianificato |
| RQ-31 | 1X2 prima, poi O/U e BTTS | D | markets registry | `scenario/test_market_enablement.py` | AC-F1-13 | F1 verificato in CI (solo 1X2); O/U e BTTS pianificati (F4) |
| RQ-32 | Composizione dei dati visibile in dashboard | C4 | dashboard | `integration/test_dashboard_composition.py` (AppTest) | AC-F2-07 | pianificato |
| RQ-33 | Niente segnali con qualità insufficiente | R | arbitrage, signals | `scenario/test_classification_table.py`, `property/test_validated_requirements.py`, `scenario/test_unknown_step.py`, `scenario/test_unknown_min_stake.py`; F2: `scenario/test_rejected_low_quality.py` | AC-F1-04, AC-F2-06 | F1 (classificazione: mai VALIDATED con qualità insufficiente) verificato in CI; segnali pianificati (F2) |
| RQ-34 | Probabilità stimata ≠ certezza | R | stats, value, notify | `unit/test_language.py`; F6: `unit/test_uncertainty.py` | AC-F1-09, F6 | F1 (linguaggio) verificato in CI; F6 pianificato |
| RQ-35 | Motore generale a matrice di payoff BACK/LAY, liability, profitto minimo | K1 | arbitrage/general | `property/test_general_engine.py` (P2, P3, P4, P6, P8), `property/test_engine_equivalence.py`, `unit/test_examples_f1.py` (A1–A4, E1–E11, E7u) | AC-F1-02, AC-F1-14 | F1 verificato in CI |
| RQ-36 | Verifica della copertura completa | K1 | markets/scenarios, arbitrage | `property/test_scenario_partition.py` (P5), `scenario/test_coverage.py` | AC-F1-15 | F1 verificato in CI |
| RQ-37 | Lordo positivo e netto ≤ 0 mai VALIDATED | K3 | arbitrage/classification, db | `property/test_net_not_positive.py` (P11), `integration/test_arb_eval_check.py` | AC-F1-04 | F1 verificato in CI |
| RQ-38 | Integrità referenziale della lineage | K4 | lineage, db | `integration/test_lineage.py::test_ac_f0_16_*` (5 test), `integration/test_schema_migrations.py::test_ac_f0_16_*` (2 test), `leakage/test_poisoned_future.py::test_ac_f0_06_future_fact_cannot_be_recorded_as_input` | AC-F0-16 | verificato in CI |
| RQ-39 | Lease con heartbeat, scadenza, owner univoco, fencing, crash recovery | K5 | orchestration | `integration/test_lease.py::test_ac_f0_10_*`, `::test_ac_f0_17_*` (4 test, incluso crash reale di un sottoprocesso) | AC-F0-10, AC-F0-17 | verificato in CI |
| RQ-40 | Licenza, ruolo e disponibilità del bookmaker separati; licenza non è garanzia | K7 | bookmaker, arbitrage, dashboard | `scenario/test_bookmaker_dimensions.py`, `integration/test_license_regime.py`, `unit/test_language.py` | AC-F1-17, AC-F1-09 | F1 verificato in CI; dashboard pianificata (F2) |
| RQ-41 | Decisioni operative registrate come proposte, nessuna fonte approvata | K8 | documentazione | Revisione documentale | — | registrato (ADR-026, ADR-027, OI-01) |
| RQ-42 | Solutore esatto in razionali con certificato primale-duale; nessun float nel motore | F1 rev. 3, ADR-028 | arbitrage/lp, general | `property/test_lp_exact.py` (600 problemi), `unit/test_lp_degenerate.py`, `scenario/test_solver_failure.py`, `architecture/test_engine_purity.py` | AC-F1-19 | F1 verificato in CI |
| RQ-43 | Valutazioni identiche tra backend, versioni di Python ed esecuzioni; R1 dalla lineage | F1 rev. 3, ADR-025, ADR-028 | arbitrage/phase, rebuild | `integration/test_cross_backend_determinism.py` (scenario ricco e variante a ruleset misti), job CI `determinism`, smoke `fq arb --verify` | AC-F1-20 | F1 verificato in CI |
| RQ-44 | Solo SIMULATION in F1; nessun segnale, outbox o notifica | F1 rev. 3, ADR-013 | arbitrage, db | `architecture/test_f1_scope.py`, `integration/test_arb_eval_check.py` (CHECK `context`, `real_world_eligible`) | AC-F1-12, AC-F1-21 | F1 verificato in CI |
| RQ-45 | Solo strutture S-A e S-B; ogni altra rifiutata senza output | ADR-030 | arbitrage/structures | `unit/test_structure_scope.py` | AC-F1-23 | F1 verificato in CI |
| RQ-46 | Regimi di licenza ADM e SIMULATION non incrociabili | ADR-013 | db, bookmaker | `integration/test_license_regime.py`, `scenario/test_bookmaker_dimensions.py` | AC-F1-24 | F1 verificato in CI |
| RQ-47 | Unità teoriche; nessuna conversione monetaria implicita | ADR-029 | arbitrage/capacity | `unit/test_units_currency.py` | AC-F1-25 | F1 verificato in CI |
| RQ-48 | Soglie versionate, nella lineage, `UNCALIBRATED_HYPOTHESIS` | ADR-031 | arbitrage/config, phase | `integration/test_threshold_lineage.py` | AC-F1-26 | F1 verificato in CI |
| RQ-49 | Budget di 10 s, atomicità, prestazioni sul profilo di riferimento e controllo di regressione | ADR-032 | arbitrage/phase | `performance/test_decision_budget.py` (riferimento e ruleset misti), `performance/test_perf_gate.py`, `tests/performance/perf_gate.py` in CI | AC-F1-10, AC-F1-27 | F1 verificato in CI |
| RQ-50 | Capitale massimo `K̂ ≤ T`; passo e minimo senza default; `K_top` per ruleset | ADR-022, ADR-024, ADR-029, ADR-033 | arbitrage/rounding, pool | `property/test_capital_cap.py`, `scenario/test_capital_cap.py`, `scenario/test_unknown_step.py`, `scenario/test_unknown_min_stake.py`, `contract/test_sim_profiles.py`, `architecture/test_no_capacity_defaults.py`, `property/test_validated_requirements.py`, `property/test_k_top_scope.py` | AC-F1-16, AC-F1-28, AC-F1-29 | F1 verificato in CI |
| RQ-51 | `opportunity_key` e `inputs_hash` deterministici: indipendenti dall'ordine delle gambe e identici tra processi | F1 rev. 3 (matrice riga 29) | arbitrage/opportunities, lineage/decisions | `unit/test_opportunity_key.py::test_key_independent_of_leg_order`, `::test_keys_identical_across_processes` (sottoprocesso separato); a livello di fase anche RQ-43 (digest tra backend e versioni di Python) | AC-F1-08 | F1 verificato in CI |
| RQ-52 | Casi richiesti nella revisione del piano (matrice F1_PLAN §4, righe 5, 8–10, 11, 13, 14, 16, 17) passano su SQLite e su PostgreSQL | F1 rev. 3 (§4, §5) | arbitrage, db | Con DB, eseguiti su entrambi i backend tramite la fixture `db`: `scenario/test_solver_failure.py` (r. 8), `scenario/test_margins.py` (r. 9–10, quote identiche incluse), `scenario/test_capacity.py` (r. 13), `scenario/test_leg_unavailable.py` (r. 14), `integration/test_concurrent_quote_change.py` (r. 16), `scenario/test_postponed.py` (r. 17). Puri, senza DB (colonna DB "—" nel piano), eseguiti in tutti i job: `property/test_general_engine.py::test_n_outcomes_abstract_scenarios` (r. 5), `unit/test_fee_bases.py` (r. 11) | AC-F1-18 | F1 verificato in CI |
| RQ-53 | Esempi E1–E11 ed E7u riprodotti esattamente con i valori razionali di F1_PLAN §2 (rev. 3) | F1 rev. 3 (§2; matrice riga 1) | arbitrage/simple, general, model, rounding, evaluate | `unit/test_examples_f1.py`: un test per E1…E11 ed E7u, `test_final_check_rev3_chosen_within_T` (parametrizzato), `test_a1_to_a4_appendix` | AC-F1-22 | F1 verificato in CI |

## Copertura delle correzioni

| Correzione | Requisiti |
|---|---|
| C1 Point-in-time e lineage | RQ-04, 05, 06, 07 |
| C2 Arbitrage engine | RQ-10 … RQ-16 |
| C3 Statistical engine | RQ-27 … RQ-30 |
| C4 DataNature e provenienza | RQ-08, 09, 32 |
| C5 Signal engine | RQ-07, 17, 18, 19 |
| C6 CLV e valutazione | RQ-20, 21 |
| C7 Outbox e notifiche | RQ-22, 23 |
| C8 Resilienza e database | RQ-24, 25, 26 |
| K1 Separazione BACK/LAY | RQ-10, 11, 16, 19, 35, 36 |
| K2 Massa residua | RQ-27 |
| K3 Lordo/netto | RQ-13, 37 |
| K4 Integrità della lineage | RQ-07, 38 |
| K5 Lock e crash recovery | RQ-39 |
| K6 Confine F0/F2 | RQ-22, 23 |
| K7 Bookmaker PLAYABLE | RQ-40 |
| K8 Decisioni operative | RQ-23, 41 |
| Piano F1 rev. 3 e ADR-028…033 | RQ-42 … RQ-53 |
