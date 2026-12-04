# Matrice requisiti → moduli → test — v0.2

Data: 2026-12-04. **Tutti i test elencati sono pianificati: nessuno è scritto né eseguito.**
La colonna "Stato" passerà a "verificato" solo con un report CI. I nomi dei file di test sono
proposte; saranno confermati in F0 (AC-F0-15).

Legenda origine: **R** = regola dell'utente, **C** = correzione richiesta nella revisione (C1–C8),
**D** = decisione formalizzata.

| Req | Requisito | Origine | Moduli | Test pianificati | Criterio | Stato |
|---|---|---|---|---|---|---|
| RQ-01 | Nessuna esecuzione, nessun conto, unità teoriche | R, D | tutto il sistema | `architecture/test_no_execution.py`, `test_units_label` | AC-F0-14, AC-F1-09 | pianificato |
| RQ-02 | Nessuna API key nel codice | R | core/settings | `architecture/test_no_secrets.py` | AC-F0-14 | pianificato |
| RQ-03 | Fonti reali solo con approvazione | R, D | providers/registry | `contract/test_registry_approval.py` | AC-F0-13 | pianificato |
| RQ-04 | Ogni dato ha fonte e quattro tempi | R, C1 | core, ingestion, db | `unit/test_time_model.py`, `integration/test_schema_provenance.py` | AC-F0-03, AC-F0-04 | pianificato |
| RQ-05 | Query point-in-time corrette | C1 | repository | `property/test_as_of_reference.py` | AC-F0-05 | pianificato |
| RQ-06 | Nessun leakage (dati futuri avvelenati) | R, C1 | repository, arbitrage, stats | `leakage/test_poisoned_future.py`, `leakage/test_arb_poisoned.py` | AC-F0-06, AC-F1-07 | pianificato |
| RQ-07 | Lineage: input registrati e decisioni ricostruibili | C1, C5 | lineage | `integration/test_lineage_rebuild.py` | AC-F0-07, AC-F1-06 | pianificato |
| RQ-08 | Natura come composizione, politiche P1–P4 | R, C4 | lineage, arbitrage, signals | `unit/test_nature_policies.py` | AC-F0-08, AC-F1-12 | pianificato |
| RQ-09 | Distinguere mancante, non disponibile, stimato, simulato; niente dati inventati | R, C4 | core, ingestion | `unit/test_value_status.py` | AC-F0-09 | pianificato |
| RQ-10 | Formule di arbitraggio originali corrette | C2 | arbitrage/calculator | `property/test_calculator.py` | AC-F1-01 | pianificato |
| RQ-11 | Commissioni per operazione, gambe LAY, arrotondamenti | C2 | fees, arbitrage | `unit/test_fees_lay.py`, `unit/test_rounding.py` | AC-F1-02, AC-F1-05 | pianificato |
| RQ-12 | Equivalenza di mercato e regolamento | C2 | markets | `unit/test_ruleset_equivalence.py`, `property/test_no_mixed_rulesets.py` | AC-F1-03 | pianificato |
| RQ-13 | Quattro classi di opportunità | C2 | arbitrage/classification | `scenario/test_classification.py` | AC-F1-04, AC-F1-11 | pianificato |
| RQ-14 | Quote obsolete, sospensioni, limiti, sincronizzazione | R, C2 | arbitrage/validation | `scenario/test_validation_edge_cases.py` | AC-F1-05 | pianificato |
| RQ-15 | Mai presentare un arbitraggio come garantito | R, C2 | arbitrage, notify, dashboard | `unit/test_language.py` | AC-F1-09 | pianificato |
| RQ-16 | Storico di ogni gamba | C2 | arbitrage, db | `integration/test_leg_history.py` | AC-F1-06 | pianificato |
| RQ-17 | Transizioni del segnale formali; candidati e respinti conservati | R, C5 | signals | `unit/test_signal_transitions.py` (tutte le coppie da/a) | F2 | pianificato |
| RQ-18 | Versioni del segnale ricostruibili | C5 | signals, lineage | `integration/test_signal_versions.py` | F2 | pianificato |
| RQ-19 | Esito per gamba ≠ esito dell'opportunità | C5 | evaluation | `unit/test_leg_outcome.py` | F5 | pianificato |
| RQ-20 | CLV formalizzato; non definito senza chiusura | C6 | evaluation | `unit/test_clv.py` | F7 | pianificato |
| RQ-21 | Metriche separate: ROI teorico, CLV, calibrazione, qualità | C6 | evaluation, dashboard | `unit/test_metrics_separation.py` | F5, F7 | pianificato |
| RQ-22 | Outbox at-least-once, UNCERTAIN, retry, ID conservati | C7 | notify | `unit/test_delivery_state_machine.py`, `integration/test_outbox_crash.py` | AC-F0-12, F2 | pianificato |
| RQ-23 | Cicli concorrenti, idempotenza, transazioni | C8 | orchestration, ingestion | `integration/test_cycle_lock.py`, `integration/test_idempotent_ingestion.py` | AC-F0-10, AC-F0-11 | pianificato |
| RQ-24 | Test di integrazione PostgreSQL prima della produzione | C8 | db | job CI `postgres`, `postgres/test_*` | AC-F0-01, AC-F0-02 | pianificato |
| RQ-25 | Storico senza orario gestito | C8 | ingestion, repository | `unit/test_day_precision.py` | AC-F0-04 (estensione) | pianificato |
| RQ-26 | Matrice dei punteggi coerente con massa residua | C3 | stats | `property/test_score_matrix_invariants.py` | F6 | pianificato |
| RQ-27 | Regolarizzazione, campione insufficiente, incertezza | C3 | stats | `unit/test_insufficient_sample.py`, `unit/test_uncertainty.py` | F6 | pianificato |
| RQ-28 | Vincoli e limiti di Dixon-Coles | C3 | stats | `property/test_dixon_coles_rho_bounds.py` | F6 | pianificato |
| RQ-29 | xG reali distinti da stimati | C3 | stats, ingestion | `unit/test_xg_nature.py` | F6 | pianificato |
| RQ-30 | 1X2 prima, poi O/U e BTTS | D | markets registry | `unit/test_market_enablement.py` | AC-F1-13 | pianificato |
| RQ-31 | Bookmaker giocabili e di riferimento | D | bookmaker, arbitrage | `unit/test_playable_legs.py` | F1 (scenario) | pianificato |
| RQ-32 | Composizione dei dati visibile in dashboard | C4 | dashboard | `integration/test_dashboard_composition.py` (AppTest) | F2 | pianificato |
| RQ-33 | Niente segnali con qualità insufficiente | R | arbitrage, signals | `scenario/test_rejected_low_quality.py` | AC-F1-04, F2 | pianificato |
| RQ-34 | Probabilità stimata ≠ certezza | R | stats, value, notify | `unit/test_language.py`, intervalli in `test_uncertainty.py` | AC-F1-09, F6 | pianificato |

## Copertura delle correzioni richieste

| Correzione | Requisiti |
|---|---|
| C1 Point-in-time e lineage | RQ-04, 05, 06, 07 |
| C2 Arbitrage engine | RQ-10 … RQ-16 |
| C3 Statistical engine | RQ-26 … RQ-29 |
| C4 DataNature e provenienza | RQ-08, 09, 32 |
| C5 Signal engine | RQ-07, 17, 18, 19 |
| C6 CLV e valutazione | RQ-20, 21 |
| C7 Outbox e notifiche | RQ-22 |
| C8 Resilienza e database | RQ-23, 24, 25 |
