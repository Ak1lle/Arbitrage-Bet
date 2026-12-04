# Matrice requisiti → moduli → test — v0.2.1

Data: 2026-12-04. **Tutti i test elencati sono pianificati: nessuno è scritto né eseguito.**
La colonna "Stato" passerà a "verificato" solo con un report CI. I nomi dei file di test sono
proposte; saranno confermati in F0 (AC-F0-15).

Origine: **R** = regola dell'utente, **C** = correzione della revisione v0.2 (C1–C8),
**K** = correzione finale v0.2.1 (K1–K8), **D** = decisione formalizzata.

| Req | Requisito | Origine | Moduli | Test pianificati | Criterio | Stato |
|---|---|---|---|---|---|---|
| RQ-01 | Nessuna esecuzione, nessun conto, unità teoriche | R, D | tutto il sistema | `architecture/test_no_execution.py`, `unit/test_units_label.py` | AC-F0-14, AC-F1-09 | pianificato |
| RQ-02 | Nessuna API key nel codice | R | core/settings | `architecture/test_no_secrets.py` | AC-F0-14 | pianificato |
| RQ-03 | Fonti reali solo con approvazione | R, D | providers/registry | `contract/test_registry_approval.py` | AC-F0-13 | pianificato |
| RQ-04 | Ogni dato ha fonte e quattro tempi | R, C1 | core, ingestion, db | `unit/test_time_model.py`, `integration/test_schema_provenance.py` | AC-F0-03, AC-F0-04 | pianificato |
| RQ-05 | Query point-in-time corrette | C1 | repository | `property/test_as_of_reference.py` | AC-F0-05 | pianificato |
| RQ-06 | Nessun leakage (dati futuri avvelenati) | R, C1 | repository, arbitrage, stats | `leakage/test_poisoned_future.py`, `leakage/test_arb_poisoned.py` | AC-F0-06, AC-F1-07 | pianificato |
| RQ-07 | Lineage: input registrati e decisioni ricostruibili con livelli R1/R2 | C1, C5, K4 | lineage | `integration/test_lineage_rebuild_r1.py`, `integration/test_lineage_rebuild_r2.py` | AC-F0-07, AC-F1-06 | pianificato |
| RQ-08 | Natura come composizione, politiche P1–P4 | R, C4 | lineage, arbitrage, signals | `unit/test_nature_policies.py` | AC-F0-08, AC-F1-12 | pianificato |
| RQ-09 | Distinguere mancante, non disponibile, stimato, simulato | R, C4 | core, ingestion | `unit/test_value_status.py` | AC-F0-09 | pianificato |
| RQ-10 | Motore semplificato all-BACK con formule originali | C2, K1 | arbitrage/simple | `property/test_simple_engine.py` (P1, P9, P10) | AC-F1-01 | pianificato |
| RQ-11 | Commissioni per operazione e base, arrotondamenti | C2, K1 | fees, arbitrage | `unit/test_fee_bases.py`, `unit/test_rounding.py`, `property/test_rounding.py` (P7) | AC-F1-02, AC-F1-16 | pianificato |
| RQ-12 | Equivalenza di mercato e regolamento | C2 | markets | `unit/test_ruleset_equivalence.py`, `property/test_no_mixed_rulesets.py` | AC-F1-03 | pianificato |
| RQ-13 | Quattro classi di opportunità | C2 | arbitrage/classification | `scenario/test_classification_table.py` | AC-F1-04, AC-F1-11 | pianificato |
| RQ-14 | Quote obsolete, sospensioni, limiti, sincronizzazione | R, C2 | arbitrage/validation | `scenario/test_validation_edge_cases.py` | AC-F1-05 | pianificato |
| RQ-15 | Mai presentare un arbitraggio come garantito | R, C2 | arbitrage, notify, dashboard | `unit/test_language.py` | AC-F1-09 | pianificato |
| RQ-16 | Storico di ogni gamba e profitto per scenario | C2, K1 | arbitrage, db | `integration/test_leg_history.py` | AC-F1-06 | pianificato |
| RQ-17 | Transizioni del segnale formali; candidati e respinti conservati | R, C5 | signals | `unit/test_signal_transitions.py` (tutte le coppie) | AC-F2-06 | pianificato |
| RQ-18 | Versioni del segnale ricostruibili | C5 | signals, lineage | `integration/test_signal_versions.py` | AC-F2-07 | pianificato |
| RQ-19 | Esito per gamba ≠ esito dell'opportunità, BACK e LAY | C5, K1 | evaluation | `unit/test_leg_outcome.py` | F5 (criteri da definire prima di F5) | pianificato |
| RQ-20 | CLV formalizzato; non definito senza chiusura | C6 | evaluation | `unit/test_clv.py` | F7 (da definire) | pianificato |
| RQ-21 | Metriche separate: ROI teorico, CLV, calibrazione, qualità | C6 | evaluation, dashboard | `unit/test_metrics_separation.py` | F5, F7 (da definire) | pianificato |
| RQ-22 | Outbox: schema, scrittura transazionale, identificativi (F0) | C7, K6 | notify/outbox | `integration/test_outbox_transactional.py` | AC-F0-12 | pianificato |
| RQ-23 | Consegna at-least-once, retry, UNCERTAIN, riconciliazione, ID conservati (F2) | C7, K6, K8 | notify/delivery | `unit/test_delivery_state_machine.py`, `integration/test_delivery_crash.py`, `integration/test_delivery_concurrency.py` | AC-F2-01 … AC-F2-05 | pianificato |
| RQ-24 | Cicli concorrenti, idempotenza, transazioni | C8 | orchestration, ingestion | `integration/test_cycle_lease.py`, `integration/test_idempotent_ingestion.py` | AC-F0-10, AC-F0-11 | pianificato |
| RQ-25 | Test di integrazione PostgreSQL prima della produzione | C8 | db | job CI `postgres`, `postgres/test_*` | AC-F0-01, AC-F0-02 | pianificato |
| RQ-26 | Storico senza orario gestito | C8 | ingestion, repository | `unit/test_day_precision.py` | AC-F0-04 | pianificato |
| RQ-27 | Coda della matrice: nessuna massa persa, inventata o assegnata arbitrariamente | C3, K2 | stats | `property/test_score_matrix_tail.py`, `unit/test_tail_example_b.py` | F6 (criteri da definire prima di F6) | pianificato |
| RQ-28 | Regolarizzazione, campione insufficiente, incertezza | C3 | stats | `unit/test_insufficient_sample.py`, `unit/test_uncertainty.py` | F6 | pianificato |
| RQ-29 | Vincoli e limiti di Dixon-Coles | C3 | stats | `property/test_dixon_coles_rho_bounds.py`, `property/test_dc_marginals.py` | F6 | pianificato |
| RQ-30 | xG reali distinti da stimati | C3 | stats, ingestion | `unit/test_xg_nature.py` | F6 | pianificato |
| RQ-31 | 1X2 prima, poi O/U e BTTS | D | markets registry | `unit/test_market_enablement.py` | AC-F1-13 | pianificato |
| RQ-32 | Composizione dei dati visibile in dashboard | C4 | dashboard | `integration/test_dashboard_composition.py` (AppTest) | AC-F2-07 | pianificato |
| RQ-33 | Niente segnali con qualità insufficiente | R | arbitrage, signals | `scenario/test_rejected_low_quality.py` | AC-F1-04, AC-F2-06 | pianificato |
| RQ-34 | Probabilità stimata ≠ certezza | R | stats, value, notify | `unit/test_language.py`, `unit/test_uncertainty.py` | AC-F1-09, F6 | pianificato |
| RQ-35 | Motore generale a matrice di payoff BACK/LAY, liability, profitto minimo | K1 | arbitrage/general | `property/test_general_engine.py` (P2, P3, P4, P6, P8), `unit/test_examples_appendix_a.py` | AC-F1-02, AC-F1-14 | pianificato |
| RQ-36 | Verifica della copertura completa | K1 | markets/scenarios, arbitrage | `property/test_scenario_partition.py` (P5), `scenario/test_coverage_unknown.py` | AC-F1-15 | pianificato |
| RQ-37 | Lordo positivo e netto ≤ 0 mai VALIDATED | K3 | arbitrage/classification, db | `property/test_net_not_positive.py` (P11), `integration/test_arb_eval_check.py` | AC-F1-04 | pianificato |
| RQ-38 | Integrità referenziale della lineage | K4 | lineage, db | `integration/test_lineage_integrity.py`, `integration/test_integrity_audit.py` | AC-F0-16 | pianificato |
| RQ-39 | Lease con heartbeat, scadenza, owner univoco, fencing, crash recovery | K5 | orchestration | `integration/test_lease_heartbeat.py`, `integration/test_fencing_zombie.py`, `integration/test_crash_recovery.py` | AC-F0-10, AC-F0-17 | pianificato |
| RQ-40 | Licenza, ruolo e disponibilità del bookmaker separati; licenza non è garanzia | K7 | bookmaker, arbitrage, dashboard | `scenario/test_bookmaker_dimensions.py`, `unit/test_language.py` | AC-F1-17, AC-F1-09 | pianificato |
| RQ-41 | Decisioni operative registrate come proposte, nessuna fonte approvata | K8 | documentazione | Revisione documentale | — | registrato (ADR-026, ADR-027, OI-01) |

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
