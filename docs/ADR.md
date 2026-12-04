# Registro delle decisioni architetturali (ADR)

Versione 0.2 · 2026-12-04. Formato: contesto → decisione → conseguenze. Stato: **Proposta** finché
la v0.2 non è approvata; poi **Accettata**. Un ADR non si modifica: si sostituisce con uno nuovo
(`Sostituisce` / `Sostituito da`).

| ID | Titolo | Stato |
|---|---|---|
| 001 | Repository dedicato e autonomo | Accettata (decisione dell'utente) |
| 002 | Universo: Europa | Accettata (decisione dell'utente) |
| 003 | Priorità iniziale: arbitraggio | Accettata (decisione dell'utente) |
| 004 | Mercati: prima 1X2, poi Over/Under e BTTS | Accettata (decisione dell'utente) |
| 005 | Nessuna esecuzione, nessun conto, unità teoriche | Accettata (decisione dell'utente) |
| 006 | Fonti reali e integrazioni esterne solo con approvazione | Accettata (decisione dell'utente) |
| 007 | Quattro tempi e query point-in-time | Proposta |
| 008 | Fatti append-only, cache ricostruibili | Proposta |
| 009 | Natura del dato come composizione; `value_status` separato | Proposta |
| 010 | Quattro classi di opportunità, distinte dal ciclo di vita del segnale | Proposta |
| 011 | Equivalenza di mercato = MarketSpec + ruleset | Proposta |
| 012 | Fee schedule per bookmaker e tipo di operazione | Proposta |
| 013 | Bookmaker giocabili e di riferimento | Proposta |
| 014 | Valutazione separata dal ciclo di vita; esiti per gamba | Proposta |
| 015 | CLV per il value, persistenza per l'arbitraggio | Proposta |
| 016 | Outbox at-least-once con stato UNCERTAIN | Proposta |
| 017 | SQLite per sviluppo, PostgreSQL per CI e produzione | Proposta |
| 018 | Lock di ciclo e idempotenza | Proposta |
| 019 | Matrice dei punteggi unica con massa residua esplicita | Proposta |
| 020 | Dati a precisione temporale ridotta | Proposta |
| 021 | Il prototipo v0.1 è uno spike | Proposta |
| 022 | Limiti di puntata ignoti | Proposta |
| 023 | Decimal per quote e importi | Proposta |

---

### ADR-001 — Repository dedicato e autonomo
- **Contesto**: il progetto era nato dentro un repository non correlato.
- **Decisione**: FOOTBALL QUANT vive solo in `Ak1lle/Arbitrage-Bet`; nessuna dipendenza da altri repository.
- **Conseguenze**: CI, issue e rilasci propri; il branch residuo nell'altro repository va eliminato dall'utente.

### ADR-002 — Universo: Europa
- **Decisione**: competizioni europee (campionati nazionali e coppe UEFA) definite in un registro di riferimento versionato.
- **Conseguenze**: fusi orari gestiti in UTC; nomi multilingua nel registro alias. Estensioni fuori Europa richiedono un nuovo ADR.

### ADR-003 — Priorità iniziale: arbitraggio
- **Decisione**: l'Arbitrage Engine è sviluppato e validato (F0–F5) prima di Statistical e Value Engine (F6–F7), che restano nel perimetro.
- **Conseguenze**: le dipendenze di F6/F7 (risultati, storico, closing line) vengono raccolte già da F3, così da non perdere dati.

### ADR-004 — Mercati: prima 1X2, poi Over/Under e BTTS
- **Contesto**: la Fase 1 chiedeva "tutti i mercati"; il prototipo li ha attivi tutti (1X2, DC, O/U, AH, BTTS, DNB).
- **Decisione**: in F1–F3 è abilitato solo 1X2 (tempo regolamentare). O/U e BTTS in F4; handicap asiatico, DNB e doppia chance restano previsti ma disattivati finché non hanno ruleset e test dedicati. **Sostituisce** il requisito "tutti i mercati" della Fase 1 per quanto riguarda la sequenza, non il perimetro.
- **Conseguenze**: un registro dei mercati con flag `enabled` e criteri di abilitazione verificabili.

### ADR-005 — Nessuna esecuzione, nessun conto, unità teoriche
- **Decisione**: nessun modulo di piazzamento, nessuna credenziale di conti di gioco, nessuna gestione di denaro. Ogni puntata è una distribuzione in unità teoriche (`T` configurabile, default 100 unità).
- **Conseguenze**: test di architettura che falliscono se compaiono dipendenze o endpoint di piazzamento; testi con "unità teoriche".

### ADR-006 — Fonti reali solo con approvazione
- **Decisione**: nessuna fonte reale, servizio o API a pagamento è collegata senza confronto documentato e approvazione esplicita. Il registro dei provider ha `approval_status` (PROPOSED, APPROVED, REVOKED) e rifiuta l'avvio di provider non approvati.
- **Conseguenze**: F3 è bloccata fino all'approvazione delle fonti in [DATA_SOURCES.md](DATA_SOURCES.md).

### ADR-007 — Quattro tempi e query point-in-time
- **Contesto**: la v0.1 aveva solo `source_updated_at` e `fetched_at`; non si poteva dimostrare l'assenza di leakage.
- **Decisione**: `observed_at`, `fetched_at`, `available_at`, `decision_at` (ARCHITECTURE §2.4). I motori leggono solo tramite `as_of(decision_at)`. Ogni decisione registra i propri input (`decision_input`).
- **Conseguenze**: query con funzioni finestra; indici su (chiave logica, `available_at`); test con dati futuri avvelenati obbligatori.

### ADR-008 — Fatti append-only, cache ricostruibili
- **Decisione**: le tabelle di fatti non si aggiornano né si cancellano (correzioni = nuove versioni). Le tabelle correnti sono cache derivate e devono essere ricostruibili dai fatti (test di ricostruzione).
- **Conseguenze**: crescita dei dati; politica di conservazione e partizionamento rimandata a F9 (vedi OPEN_ISSUES).

### ADR-009 — Natura del dato come composizione
- **Contesto**: la v0.1 trattava REAL > ESTIMATED > SIMULATED come scala e propagava il "peggiore".
- **Decisione**: `data_nature` è una categoria; i derivati conservano la composizione e la lineage; l'uso è regolato da politiche esplicite (P1–P4). `value_status` distingue PRESENT, MISSING, UNAVAILABLE, NOT_APPLICABLE.
- **Conseguenze**: la dashboard mostra la composizione; i test verificano ogni politica.

### ADR-010 — Quattro classi di opportunità
- **Decisione**: THEORETICAL_ARB, VALIDATED_ARB, SUSPICIOUS_ARB, EXPIRED_ARB, distinte dagli stati del segnale. Solo VALIDATED può generare un segnale ACTIVE. SUSPICIOUS è conservato e mostrato, mai notificato come operativo.
- **Conseguenze**: ogni valutazione salva classe, controlli e flag; le soglie sono configurabili e versionate.

### ADR-011 — Equivalenza di mercato = MarketSpec + ruleset
- **Decisione**: ogni quota è associata al ruleset di liquidazione del bookmaker valido a `observed_at`. Gambe con ruleset non equivalenti non si combinano; ruleset sconosciuto impedisce VALIDATED.
- **Conseguenze**: i profili dei ruleset per i bookmaker ADM vanno compilati a mano dai regolamenti (OPEN_ISSUES).

### ADR-012 — Fee schedule per operazione
- **Decisione**: commissioni per bookmaker, tipo di operazione (BACK/LAY), base di calcolo, aliquota, periodo di validità, fonte, stato di verifica. Exchange: commissione sulla vincita netta per mercato.
- **Conseguenze**: calcolo del profitto per scenario; fee sconosciuta impedisce VALIDATED.

### ADR-013 — Bookmaker giocabili e di riferimento
- **Decisione**: ruolo `PLAYABLE` (licenza ADM verificata, con data) o `REFERENCE`. Le gambe di un'opportunità operativa sono solo PLAYABLE; i REFERENCE servono per consenso e controlli di plausibilità.
- **Conseguenze**: la licenza va verificata sull'elenco ufficiale ADM con data di verifica.

### ADR-014 — Valutazione separata dal ciclo di vita
- **Decisione**: gli esiti (per gamba e complessivi) stanno in `leg_outcome` e `signal_evaluation`, non negli stati del segnale. Esito di una selezione ≠ esito dell'opportunità.
- **Conseguenze**: un segnale EXPIRED ha comunque una valutazione quando arriva il risultato ufficiale.

### ADR-015 — CLV per il value, persistenza per l'arbitraggio
- **Decisione**: il CLV (definizione in DATA_MODEL §7) misura solo il Value Engine; l'arbitraggio si misura con persistenza, sopravvivenza, tasso di SUSPICIOUS, latenza. ROI teorico, CLV, calibrazione e qualità sono metriche separate.
- **Conseguenze**: conservazione di quote iniziali, successive e di chiusura; CLV non definito senza chiusura.

### ADR-016 — Outbox at-least-once con stato UNCERTAIN
- **Decisione**: outbox transazionale; consegna con lease; stati PENDING, SENDING, SENT, RETRY_WAIT, FAILED, UNCERTAIN. Nessuna promessa di exactly-once.
- **Conseguenze**: possibili duplicati, resi riconoscibili dal riferimento `event_id` nel messaggio.

### ADR-017 — SQLite in sviluppo, PostgreSQL in CI e produzione
- **Decisione**: lo stesso schema via Alembic su entrambi; la CI esegue la suite di integrazione su PostgreSQL; nessun rilascio in produzione senza quella suite verde. Differenze documentate in DATA_MODEL §10.
- **Conseguenze**: niente SQL specifico di un solo database fuori dal livello repository.

### ADR-018 — Lock di ciclo e idempotenza
- **Decisione**: un solo ciclo per volta (advisory lock su PostgreSQL, riga di lease su SQLite); ingestione idempotente su (fonte, impronta richiesta, hash risposta); transizioni con compare-and-set.
- **Conseguenze**: un ciclo che non ottiene il lock è registrato come SKIPPED; un lease scaduto può essere ripreso.

### ADR-019 — Matrice dei punteggi unica con massa residua esplicita
- **Decisione**: tutti i mercati statistici derivano da un'unica distribuzione congiunta per previsione; troncamento adattivo con `tail_mass` salvata; nessuna rinormalizzazione silenziosa.
- **Conseguenze**: coerenza 1X2/O/U/BTTS verificabile con invarianti.

### ADR-020 — Dati a precisione temporale ridotta
- **Decisione**: `time_precision` per ogni fatto; dati a precisione DAY usabili per decisioni solo dopo la fine del giorno + ritardo; UNKNOWN solo per valutazioni ex post. Lo storico importato ha `availability_basis = ASSUMED`.
- **Conseguenze**: i backtest dichiarano la base di disponibilità ammessa.

### ADR-021 — Il prototipo v0.1 è uno spike
- **Decisione**: il codice della PR #1 è un riferimento, non la base consegnata. Può essere riusato modulo per modulo solo se supera i criteri v0.2 (ARCHITECTURE §11).
- **Conseguenze**: decisione aperta se unire la PR #1 come storico o chiuderla (OPEN_ISSUES).

### ADR-022 — Limiti di puntata ignoti
- **Decisione**: i limiti sono `KNOWN` solo se forniti dalla fonte; altrimenti `UNKNOWN` → controllo WARN "capacità non nota", mai inventati.
- **Conseguenze**: nessun segnale dichiara una capacità che il sistema non conosce.

### ADR-023 — Decimal per quote e importi
- **Decisione**: quote, commissioni, puntate e profitti in `Decimal` (NUMERIC su PostgreSQL); float solo nei modelli statistici.
- **Conseguenze**: su SQLite i decimali si salvano come testo/stringa normalizzata; test di round-trip.
