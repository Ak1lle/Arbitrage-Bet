# lineage

- `facts.add_fact(session, fact, created_at=…)`: inserisce prima la riga in `fact_registry`, poi il
  fatto concreto con lo stesso `fact_uid`. `FactRef` identifica una versione esatta (uid, tabella,
  `available_at`, natura).
- `composition`: `NatureComposition` conta gli input per natura (nessuna gerarchia);
  `check_policies`/`enforce_policies` applicano P1 (segnale operativo solo REAL), P2 (mai REAL con
  SIMULATED), P4 (ESTIMATED mai come gamba); `channel_for` applica P3 (qualunque SIMULATED → canale DEMO).
- `decisions.DecisionRecorder`: registra decisione e input; rifiuta subito un input futuro
  (`FutureInputError`); salva `inputs_hash`, output canonico e suo hash, `env_fingerprint`, livello
  R1/R2, seme, ciclo e token. Il database ripete i controlli (CHECK, FK composite, trigger di fencing).
- `rebuild.reproduce(session, decision_id, fn)`: ricarica gli input registrati e ricalcola.
  R1, oppure R2 con stessa impronta → confronto byte per byte (`IDENTICAL`/`DIFFERENT`);
  R2 con impronta diversa → tolleranza relativa dichiarata (default 1e-9), esito `WITHIN_TOLERANCE`.
- `audit.run_audit`: cerca orfani (fatti senza registro e viceversa), `inputs_hash` non corrispondenti,
  input futuri o con tempi incoerenti, nature incoerenti. `fq audit` lo esegue, lo registra in
  `integrity_audit_run` ed esce con codice 1 in presenza di anomalie.
