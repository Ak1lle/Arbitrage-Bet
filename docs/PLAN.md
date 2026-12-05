# Piano di sviluppo rivisto — v0.2.2

Data: 2026-12-05 (v0.2.1: 2026-12-04). v0.2.2 allinea il testo a [F1_PLAN.md](F1_PLAN.md) rev. 3 e
agli ADR accettati, senza nuove decisioni.

**Stato delle fasi**:
- **F0**: implementata e approvata ([F0_REPORT.md](F0_REPORT.md)).
- **F1**: implementata sul branch `claude/f1-arbitrage`, **in revisione** ([F1_REPORT.md](F1_REPORT.md));
  i criteri di §4 sono verificati dai test elencati nel report, ma la fase si considera chiusa solo
  con l'approvazione finale dell'utente.
- **F2 e successive**: non iniziate.

Decisione successiva all'approvazione del piano F1: `K_top` per ruleset (ADR-033, 2026-12-05).

Ogni fase parte solo dopo l'approvazione esplicita dell'utente. Ogni fase si chiude quando **tutti** i
suoi criteri di accettazione sono verificati da test eseguiti in CI (report allegato).

## 1. Fasi e dipendenze

| Fase | Contenuto | Dipende da | Richiede approvazione esterna |
|---|---|---|---|
| **F0** | Fondamenta: tempi, provenienza, `fact_registry` e lineage con integrità, repository point-in-time, contratto provider, **schema e scrittura transazionale dell'outbox**, lease con heartbeat e fencing, Alembic, SQLite + PostgreSQL, CI | Approvazione dell'architettura | No |
| **F1** | Arbitraggio 1X2 su dati simulati: scenari, ruleset, fee, motore semplificato e generale (BACK/LAY), arrotondamenti, classificazione lordo/netto, validazione, tre dimensioni del bookmaker, storico gambe, anti-leakage | F0 | No |
| **F2** | Segnali (CANDIDATE…EXPIRED, versioni), **Notifier completo** (consegna, retry, UNCERTAIN, riconciliazione, Telegram), dashboard minima con composizione e lineage | F1 | Telegram solo con token dell'utente in `.env`; politica UNCERTAIN da decidere (ADR-027) |
| **F3** | Dati reali Fase A in sola lettura: provider approvati, test di contratto su risposte registrate, misure di freschezza | F2 + **approvazione fonti** (oggi nessuna) | **Sì** |
| **F4** | Over/Under e BTTS (scenari dalla griglia, push, linee), poi eventuale riattivazione di AH/DNB/DC | F1 (F3 per dati reali) | No |
| **F5** | Valutazione arbitraggio: esiti per gamba BACK/LAY, persistenza, report di qualità | F2, risultati (F3 per reali) | No |
| **F6** | Statistical Engine: Poisson, Dixon-Coles, Elo, matrice unica con coda decomposta, incertezza, backtest walk-forward | F0, storico risultati | Sì, se servono fonti storiche/xG |
| **F7** | Value Engine e CLV | F6, closing line (F3) | No |
| **F8** | News Intelligence | F2 | Sì (fonti) |
| **F9** | Produzione: PostgreSQL, scheduler, backup, monitoraggio, conservazione dati | F2 (+ fasi attive) | Sì (hosting) |
| **F10** | ML (calibrazione, modelli supervisionati) | F6, F7 con storico sufficiente | No |

```mermaid
flowchart LR
    AP{{Approvazione architettura}} --> F0
    F0 --> F1 --> F2 --> F3
    F1 --> F4
    F2 --> F5
    F3 --> F5
    F0 --> F6 --> F7
    F3 --> F7
    F2 --> F8
    F2 --> F9
    F6 --> F10
    F7 --> F10
    A1{{Approvazione fonti}} --> F3
```

La raccolta di risultati e closing line parte con F3 anche se F6/F7 arrivano dopo (ADR-003).

## 2. Riuso del prototipo (ADR-021; destino della PR #1 proposto in ADR-026)

| Componente del prototipo | Destino | Condizione |
|---|---|---|
| `markets/spec.py`, `settlement.py`, `covers.py` | Candidati al riuso in F1 | Decimal; ruleset per bookmaker; generatore di scenari con property test di partizione |
| `arbitrage/calculator.py` | Riuso parziale in F1 come motore semplificato | Condizioni d'uso esplicite; il motore generale è nuovo |
| `arbitrage/validation.py`, `detector.py` | Riscrittura parziale in F1 | Lordo/netto, 4 classi, `as_of`, lineage, allineamento temporale |
| `collectors/*`, `entity_resolution.py` | Riuso in F0/F1 | Quattro tempi, idempotenza, transazione per provider con fencing |
| `simulation/*` | Riuso in F0 | `observed_at`, `time_precision`, errori palesi iniettabili, quote LAY simulate |
| `signals/engine.py` | Riscrittura in F2 | Nuova macchina a stati e versioni |
| `notify/*` | Riscrittura: outbox in F0, consegna in F2 | Lease, UNCERTAIN, riconciliazione |
| `db/models.py` | Sostituito in F0 | Alembic, `fact_registry`, trigger |
| `dashboard/*` | Adattamento in F2 | Composizione, lineage, lordo/netto, dimensioni del bookmaker |

## 3. Criteri di accettazione F0

| ID | Criterio | Verifica |
|---|---|---|
| AC-F0-01 | La suite completa passa su SQLite **e** PostgreSQL (versione da fissare, OI-17) | Job CI con matrice di database; report |
| AC-F0-02 | `alembic upgrade head` e `downgrade base` funzionano su entrambi; lo schema migrato coincide con i metadati | Test di migrazione + confronto schema |
| AC-F0-03 | Ogni tabella fatto ha il blocco di provenienza completo con i vincoli di DATA_MODEL §1 | Test di introspezione dello schema |
| AC-F0-04 | Datetime naive rifiutati; `available_at ≥ fetched_at`; `observed_at` futuro → CLOCK_SKEW; dati a precisione DAY non utilizzabili prima di fine giorno + ritardo; formato testuale a larghezza fissa su SQLite | Unit test |
| AC-F0-05 | `as_of(T)` coincide con un'implementazione di riferimento a forza bruta su storie generate casualmente (incluse correzioni e parità di `available_at`) | Property test, ≥ 500 esempi |
| AC-F0-06 | Con fatti futuri avvelenati (`available_at > T`) l'output di una decisione di prova è identico a quello senza veleno | Test leakage |
| AC-F0-07 | Ricostruzione: (a) R1 — una decisione di prova deterministica su Decimal è ricostruita con serializzazione canonica identica byte per byte; (b) R2 — una decisione di prova in virgola mobile con seed fisso è identica nello stesso ambiente CI (stesso `env_fingerprint`); con impronta diversa il confronto usa la tolleranza dichiarata e il risultato è etichettato | Test di ricostruzione |
| AC-F0-08 | Composizione della natura corretta; politiche P1–P4 applicate (mix REAL+SIMULATED rifiutato) | Unit test per ogni politica |
| AC-F0-09 | MISSING, UNAVAILABLE, NOT_APPLICABLE ed ESTIMATED distinti; nessun valore mancante riempito | Unit test |
| AC-F0-10 | Lease: con N processi concorrenti uno solo acquisisce; heartbeat estende `lease_until`; heartbeat fallito interrompe il ciclo con rollback; rilascio corretto; scadenze calcolate con la sorgente di tempo del database | Test di concorrenza su entrambi i database |
| AC-F0-11 | Ingestione della stessa risposta due volte = un solo insieme di fatti; errore a metà provider ⇒ nessun fatto parziale | Test di idempotenza e rollback |
| AC-F0-12 | **Outbox minimo**: tabelle `outbox_event` e `delivery` migrate; un evento è scritto solo se la transazione della transizione fa commit (rollback ⇒ nessun evento); `event_id` UUID univoco; seconda scrittura della stessa (versione, tipo, canale) rifiutata; nessuna logica di invio presente in F0 | Test di integrazione su entrambi i database |
| AC-F0-13 | Kit di test di contratto applicato ai provider simulati; un provider non approvato non si avvia | Test di contratto |
| AC-F0-14 | Nessun segreto nel repository; nessuna dipendenza o endpoint di piazzamento; i motori non importano modelli ORM dei fatti | Test di sicurezza e architettura |
| AC-F0-15 | Documentazione dei moduli F0 aggiornata; matrice di tracciabilità aggiornata con gli ID dei test reali | Revisione |
| AC-F0-16 | **Integrità della lineage**: rifiutati dal database (entrambi) un `decision_input` verso fatto inesistente, un fatto con `fact_table` errato, un input con `available_at > decision_at`, UPDATE/DELETE su fatti, registro e `decision_input`; con `PRAGMA foreign_keys` disattivato su SQLite un test fallisce; il job di audit riporta zero anomalie su un dataset valido e le rileva su uno corrotto artificialmente | Test di integrità |
| AC-F0-17 | **Crash e fencing**: (a) processo che smette il heartbeat ⇒ dopo il TTL un altro acquisisce con token + 1 e marca ABANDONED il ciclo precedente; (b) processo "zombie" con token vecchio che tenta di scrivere ⇒ verifica fallita, nessuna riga scritta; (c) crash simulato durante la fase decisionale ⇒ nessun risultato parziale; (d) un'acquisizione concorrente attende la fine di una transazione in corso con lease valida; (e) trigger rifiuta `decision` con token non corrente | Test di crash recovery su entrambi i database |

## 4. Criteri di accettazione F1

Testo allineato a F1_PLAN rev. 3 §5, che prevale in caso di differenza. Test eseguiti per ogni riga
della matrice del piano: [F1_REPORT.md](F1_REPORT.md) §3 (le righe F1 di TRACEABILITY.md non sono
ancora aggiornate: vedi F1_REPORT §8).

| ID | Criterio | Verifica |
|---|---|---|
| AC-F1-01 | Motore semplificato: ritorni lordi uguali su ogni esito; `Σ s = T`; `S < 1 ⇔` profitto lordo > 0 (P1); invarianza all'ordine (P9); linearità in T prima dell'arrotondamento (P10) | Property test |
| AC-F1-02 | Gli esempi A1–A4 di ARCHITECTURE Appendice A, A5 nella forma corretta E5, ed E1–E11 di F1_PLAN §2 sono riprodotti esattamente in razionali (nessuna tolleranza) | Unit test |
| AC-F1-03 | Quote con ruleset non equivalenti non si combinano mai; ruleset o fee sconosciuti ⇒ mai VALIDATED | Unit + property test |
| AC-F1-04 | Tabella di classificazione: almeno 14 scenari coprono tutte le 6 righe di ARCHITECTURE §3.3.5 e ogni `class_reason`, incluso "lordo positivo, netto ≤ 0 ⇒ THEORETICAL/NET_NOT_POSITIVE"; property test P11: per ogni input con `net_positive = falso` la classe non è VALIDATED né SUSPICIOUS; il vincolo CHECK di `arb_evaluation` rifiuta una riga incoerente | Test a scenari + property + DB |
| AC-F1-05 | Scenari limite: quota obsoleta, sospesa, gambe non allineate, CLOCK_SKEW, limite massimo o liquidità ignoti (WARN), limite noto insufficiente, provider giù | Test a scenari |
| AC-F1-06 | Ogni `arb_leg` referenzia il `fact_uid` della versione esatta; `arb_scenario_result` contiene un profitto per ogni scenario e il minimo su MAIN coincide con `net_min_profit`; la storia di un'opportunità su più cicli è ricostruibile (R1) | Test di integrazione |
| AC-F1-07 | Anti-leakage: quote future avvelenate non cambiano nessuna valutazione | Test leakage |
| AC-F1-08 | `opportunity_key` e `inputs_hash` deterministici tra esecuzioni e processi | Unit test |
| AC-F1-09 | Nessun testo contiene "garantito", "sicuro", "certo" (e varianti); ogni opportunità espone "teorico" e i rischi residui; nessun testo presenta la licenza come garanzia di accesso o accettazione | Test di linguaggio |
| AC-F1-10 | Un ciclo con il simulatore di riferimento (specifica F1_PLAN M15: 30 eventi, 12 bookmaker simulati, ≈ 20.000 righe di storico) completa la fase decisionale con massimo ≤ 10 s (ADR-032); mediana e massimo riportati | Test di prestazioni con misura riportata |
| AC-F1-11 | Errori palesi iniettati dal simulatore sono classificati SUSPICIOUS e non generano segnali ACTIVE (in F1 non viene prodotto alcun segnale, AC-F1-21) | Test a scenari |
| AC-F1-12 | Tutti gli output di F1 sono SIMULATED e lo dichiarano; nessun dato REAL presente | Test |
| AC-F1-13 | Solo 1X2 abilitato; quote di mercati disabilitati vengono salvate ma non valutate | Test |
| AC-F1-14 | Motore generale: coincide con il semplificato dove entrambi si applicano (P2); LAY isolata ≡ BACK complementare (P3); monotonia rispetto a commissioni e quote (P4); netto ≤ lordo (P6); liability e capitale impegnato corretti (P8); il motore semplificato rifiuta input fuori dalle sue condizioni | Property test |
| AC-F1-15 | Copertura: il generatore di scenari produce una partizione di `Ω_main` (P5); esito non definito per una gamba in uno scenario ⇒ `COVERAGE = UNKNOWN` e mai VALIDATED; scenario irregolare con profitto < 0 ⇒ controllo FAIL | Property + scenario |
| AC-F1-16 | Arrotondamenti (rev. 3): profitto salvato = profitto ricalcolato sulle puntate arrotondate; tutti i candidati enumerati e registrati con `K̂` e motivo di esclusione; scelta = miglior `P̂_min` tra i candidati con `K̂ ≤ T` (P7); esempio A5/E5: −0,10 scelto, +0,50 escluso perché `K̂ = 102 > T`; passo ignoto ⇒ `ROUNDING = UNKNOWN` | Unit + property |
| AC-F1-17 | Bookmaker: gamba su REFERENCE o DISABLED mai in una VALIDATED; ruolo PLAYABLE rifiutato senza licenza VERIFIED_ACTIVE (regime ADM) o SIMULATED_ACTIVE (regime SIMULATION); disponibilità UNKNOWN ⇒ rischio residuo esposto; LIMITED ⇒ WARN; UNAVAILABLE ⇒ escluso | Test a scenari + trigger su entrambi i database |
| AC-F1-18 | Tutti i casi richiesti nella revisione del piano hanno test che passano su SQLite e su PostgreSQL | Test DB su entrambi |
| AC-F1-19 | Ogni soluzione ha un certificato primale-duale verificato in razionali esatti; simplesso ≡ enumerazione dei vertici su ≥ 500 problemi, inclusi i degeneri; nessun float nei moduli del motore | Property + architettura |
| AC-F1-20 | Valutazioni identiche byte per byte tra SQLite e PostgreSQL, tra Python 3.11/3.12/3.13 e tra due esecuzioni; ricostruzione R1 dalla lineage | Integrazione + CI |
| AC-F1-21 | Nessun segnale, evento di outbox o notifica in F1; output SIMULATED con `context = SIMULATION` e `real_world_eligible = false` | Test + vincoli CHECK |
| AC-F1-22 | Esempi E1–E11 ed E7u riprodotti esattamente | Unit test |
| AC-F1-23 | Strutture diverse da S-A e S-B rifiutate con errore esplicito e nessuna riga salvata | Unit + DB |
| AC-F1-24 | Regimi di licenza: il database rifiuta incroci tra ADM e SIMULATION e tra regime e stato | Test DB su entrambi |
| AC-F1-25 | Nessuna conversione monetaria implicita; vincolo in valuta senza `unit_value` dichiarato ⇒ UNKNOWN | Unit test |
| AC-F1-26 | Ogni decisione referenzia la `config_version` delle soglie, marcata `UNCALIBRATED_HYPOTHESIS` | Integrazione |
| AC-F1-27 | Budget superato ⇒ nessuna valutazione salvata, ciclo FAILED `DECISION_BUDGET_EXCEEDED` | Test con budget 0 |
| AC-F1-28 | Capitale massimo: nessuna valutazione con `K̂ > T` (motore e CHECK del database); E4, E5 esatti; `T = 100` costante | Unit + property + DB |
| AC-F1-29 | Passo e minimo: nessun default numerico; passo UNKNOWN ⇒ `ROUNDING = UNKNOWN`; minimo UNKNOWN ⇒ `MIN_STAKE = UNKNOWN`; mai VALIDATED né SUSPICIOUS; profili SIMULATION di riferimento con passo e minimo KNOWN | Scenario + contratto su entrambi |

## 5. Criteri di accettazione F2 (consegna; spostati da F0 nella v0.2.1)

Solo i criteri relativi a consegna e segnali; gli altri criteri di F2 saranno dettagliati prima dell'avvio di F2.

| ID | Criterio | Verifica |
|---|---|---|
| AC-F2-01 | Macchina a stati della consegna: tutte e sole le transizioni di FLOWS §7 | Unit test con trasporto finto |
| AC-F2-02 | Retry: backoff esponenziale, rispetto di `retry_after`, numero massimo di tentativi, poi FAILED | Unit test con orologio manuale |
| AC-F2-03 | UNCERTAIN: crash simulato dopo l'invio o lease scaduto in SENDING ⇒ UNCERTAIN (mai PENDING); con la politica di default (se approvata, ADR-027) nessun reinvio automatico; le tre azioni di riconciliazione sono registrate con autore e istante | Test di integrazione con crash simulati |
| AC-F2-04 | `event_id`, `telegram_message_id` e ogni tentativo sono salvati; il testo contiene il riferimento all'`event_id` | Test |
| AC-F2-05 | Lease di consegna: due notifier concorrenti non inviano lo stesso `delivery` contemporaneamente | Test di concorrenza |
| AC-F2-06 | Transizioni del segnale: tutte le coppie (da, a) non ammesse sono rifiutate (codice e tabella `allowed_signal_transition`); CAS rifiuta aggiornamenti concorrenti | Unit + integrazione |
| AC-F2-07 | Ogni `signal_version` è ricostruibile (R1) e la dashboard mostra composizione, lordo/netto e le tre dimensioni del bookmaker | Integrazione + AppTest |

## 6. Regole di avanzamento

- F0 non inizia senza approvazione esplicita dell'architettura.
- Una fase non inizia se la precedente da cui dipende non ha tutti i criteri verificati.
- Ogni criterio è collegato a test con ID nella matrice ([TRACEABILITY.md](TRACEABILITY.md)).
- Un criterio non verificato resta "non verificato": nessuna dichiarazione di superamento senza report.
- F3, F6 (se servono fonti), F8, F9 richiedono approvazione esplicita dell'utente prima di iniziare.
