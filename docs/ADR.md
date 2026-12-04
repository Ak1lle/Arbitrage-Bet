# Registro delle decisioni architetturali (ADR)

Versione 0.2.1 · 2026-12-04. Formato: contesto → decisione → conseguenze. Stato: **Proposta** finché
l'architettura non è approvata; poi **Accettata**. Un ADR *accettato* non si modifica: si sostituisce
con uno nuovo (`Sostituisce` / `Sostituito da`). Gli ADR ancora in stato Proposta possono essere
rivisti: la colonna "Rev." indica l'ultima revisione.

Gli stati "Accettata (decisione dell'utente)" riflettono istruzioni esplicite dell'utente;
non sostituiscono l'approvazione complessiva dell'architettura.

| ID | Titolo | Stato | Rev. |
|---|---|---|---|
| 001 | Repository dedicato e autonomo | Accettata (decisione dell'utente) | 0.2 |
| 002 | Universo: Europa | Accettata (decisione dell'utente) | 0.2 |
| 003 | Priorità iniziale: arbitraggio | Accettata (decisione dell'utente) | 0.2 |
| 004 | Mercati: prima 1X2, poi Over/Under e BTTS | Accettata (decisione dell'utente) | 0.2 |
| 005 | Nessuna esecuzione, nessun conto, unità teoriche | Accettata (decisione dell'utente) | 0.2 |
| 006 | Fonti reali e integrazioni esterne solo con approvazione | Accettata (decisione dell'utente) | 0.2 |
| 007 | Quattro tempi e query point-in-time | Proposta | 0.2.1 |
| 008 | Fatti append-only, cache ricostruibili | Proposta | 0.2 |
| 009 | Natura del dato come composizione; `value_status` separato | Proposta | 0.2 |
| 010 | Lordo/netto e quattro classi di opportunità, distinte dal ciclo di vita del segnale | Proposta | 0.2.1 |
| 011 | Equivalenza di mercato = MarketSpec + ruleset | Proposta | 0.2 |
| 012 | Fee schedule per bookmaker, operazione e base di calcolo | Proposta | 0.2.1 |
| 013 | Bookmaker: licenza, ruolo e disponibilità separati | Proposta | 0.2.1 |
| 014 | Valutazione separata dal ciclo di vita; esiti per gamba | Proposta | 0.2 |
| 015 | CLV per il value, persistenza per l'arbitraggio | Proposta | 0.2 |
| 016 | Outbox at-least-once con stato UNCERTAIN; confine F0/F2 | Proposta | 0.2.1 |
| 017 | SQLite per sviluppo, PostgreSQL per CI e produzione | Proposta | 0.2 |
| 018 | Lease di ciclo con heartbeat e fencing token; idempotenza | Proposta | 0.2.1 |
| 019 | Matrice dei punteggi unica; coda decomposta senza perdite né rinormalizzazione | Proposta | 0.2.1 |
| 020 | Dati a precisione temporale ridotta | Proposta | 0.2 |
| 021 | Il prototipo v0.1 è uno spike | Proposta | 0.2.1 |
| 022 | Limiti di puntata ignoti | Proposta | 0.2 |
| 023 | Decimal per quote e importi | Proposta | 0.2.1 |
| 024 | Motore semplificato all-BACK e motore generale a matrice di payoff | Proposta | 0.2.1 |
| 025 | Integrità della lineage e livelli di riproducibilità | Proposta | 0.2.1 |
| 026 | PR #1: chiusura senza merge, branch conservato come storico | **Proposta, non decisa** | 0.2.1 |
| 027 | Consegne UNCERTAIN: nessun reinvio automatico per default | **Proposta, non decisa** | 0.2.1 |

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
- **Decisione**: `observed_at`, `fetched_at`, `available_at`, `decision_at` (ARCHITECTURE §2.4). I motori leggono solo tramite `as_of(decision_at)`. Ogni decisione registra i propri input in `decision_input`, che referenzia `fact_registry` (ADR-025).
- **Conseguenze**: query con funzioni finestra; indici su (chiave logica, `available_at`); test con dati futuri avvelenati obbligatori; il divieto di input futuri è anche un vincolo del database.

### ADR-008 — Fatti append-only, cache ricostruibili
- **Decisione**: le tabelle di fatti non si aggiornano né si cancellano (correzioni = nuove versioni). Le tabelle correnti sono cache derivate e devono essere ricostruibili dai fatti (test di ricostruzione).
- **Conseguenze**: crescita dei dati; politica di conservazione e partizionamento rimandata a F9 (vedi OPEN_ISSUES).

### ADR-009 — Natura del dato come composizione
- **Contesto**: la v0.1 trattava REAL > ESTIMATED > SIMULATED come scala e propagava il "peggiore".
- **Decisione**: `data_nature` è una categoria; i derivati conservano la composizione e la lineage; l'uso è regolato da politiche esplicite (P1–P4). `value_status` distingue PRESENT, MISSING, UNAVAILABLE, NOT_APPLICABLE.
- **Conseguenze**: la dashboard mostra la composizione; i test verificano ogni politica.

### ADR-010 — Lordo/netto e quattro classi di opportunità (rev. 0.2.1)
- **Contesto**: la v0.2 non distingueva in modo univoco l'arbitraggio sulle quote grezze dal profitto dopo costi.
- **Decisione**: si calcolano separatamente `gross_positive` (quote grezze, senza costi né arrotondamenti) e `net_positive` (profitto minimo > 0 dopo commissioni, costi e arrotondamenti). Classi THEORETICAL_ARB, VALIDATED_ARB, SUSPICIOUS_ARB, EXPIRED_ARB assegnate con la tabella di decisione ordinata di ARCHITECTURE §3.3.5, con `class_reason`. **Lordo positivo e netto ≤ 0 ⇒ THEORETICAL (`NET_NOT_POSITIVE`), mai VALIDATED né SUSPICIOUS.** Solo VALIDATED può generare un segnale ACTIVE; SUSPICIOUS è conservato e mostrato, mai notificato come operativo. La soglia minima di ROI per notificare è una regola del Signal Engine, non una classe.
- **Conseguenze**: `arb_evaluation` salva entrambe le grandezze, classe, motivo, controlli e flag; property test P11.

### ADR-011 — Equivalenza di mercato = MarketSpec + ruleset
- **Decisione**: ogni quota è associata al ruleset di liquidazione del bookmaker valido a `observed_at`. Gambe con ruleset non equivalenti non si combinano; ruleset sconosciuto impedisce VALIDATED.
- **Conseguenze**: i profili dei ruleset per i bookmaker ADM vanno compilati a mano dai regolamenti (OPEN_ISSUES).

### ADR-012 — Fee schedule per bookmaker, operazione e base (rev. 0.2.1)
- **Decisione**: commissioni per bookmaker, operazione (BACK/LAY), base di calcolo (`WINNINGS_PER_BET`, `NET_MARKET_WINNINGS`, `STAKE`, `NONE`), aliquota, minimo, periodo di validità, fonte, stato di verifica. Con base `NET_MARKET_WINNINGS` la commissione si calcola per scenario sulla somma dei payoff di tutte le gambe nello stesso mercato dell'exchange (ARCHITECTURE §3.3.3, esempio A4).
- **Conseguenze**: il profitto si calcola per scenario nel motore generale; fee sconosciuta ⇒ controllo `FEES = UNKNOWN` ⇒ non VALIDATED.

### ADR-013 — Bookmaker: licenza, ruolo e disponibilità separati (rev. 0.2.1)
- **Contesto**: la v0.2 legava il ruolo PLAYABLE alla licenza ADM come se fosse una sola informazione.
- **Decisione**: tre dimensioni versionate e indipendenti: (1) **stato della licenza ADM** verificato manualmente sull'elenco ufficiale, con data e fonte; (2) **ruolo nel motore** PLAYABLE/REFERENCE/DISABLED scelto in configurazione, con PLAYABLE ammesso solo se la licenza è VERIFIED_ACTIVE; (3) **disponibilità operativa e limitazioni note**, default UNKNOWN, modificabile solo per dichiarazione manuale dell'utente (il sistema non accede a conti). La licenza è condizione necessaria, **non** garanzia di accesso o di accettazione delle puntate.
- **Conseguenze**: UNKNOWN mostrato come rischio residuo; LIMITED come WARN; UNAVAILABLE esclude il bookmaker dalle gambe; test di linguaggio sulla licenza.

### ADR-014 — Valutazione separata dal ciclo di vita
- **Decisione**: gli esiti (per gamba e complessivi) stanno in `leg_outcome` e `signal_evaluation`, non negli stati del segnale. Esito di una selezione ≠ esito dell'opportunità.
- **Conseguenze**: un segnale EXPIRED ha comunque una valutazione quando arriva il risultato ufficiale.

### ADR-015 — CLV per il value, persistenza per l'arbitraggio
- **Decisione**: il CLV (definizione in DATA_MODEL §7) misura solo il Value Engine; l'arbitraggio si misura con persistenza, sopravvivenza, tasso di SUSPICIOUS, latenza. ROI teorico, CLV, calibrazione e qualità sono metriche separate.
- **Conseguenze**: conservazione di quote iniziali, successive e di chiusura; CLV non definito senza chiusura.

### ADR-016 — Outbox at-least-once con stato UNCERTAIN; confine F0/F2 (rev. 0.2.1)
- **Decisione**: outbox transazionale; consegna con lease; stati PENDING, SENDING, SENT, RETRY_WAIT, FAILED, UNCERTAIN. Nessuna promessa di exactly-once. **F0** realizza solo schema dell'outbox, scrittura nella stessa transazione delle transizioni, `event_id` univoco e chiave di idempotenza; **F2** realizza consegna, retry, UNCERTAIN, riconciliazione e Telegram. Politica di default per UNCERTAIN: ADR-027 (proposta).
- **Conseguenze**: possibili duplicati, resi riconoscibili dal riferimento `event_id` nel messaggio; i criteri di consegna sono in F2 (PLAN AC-F2-01…07).

### ADR-017 — SQLite in sviluppo, PostgreSQL in CI e produzione
- **Decisione**: lo stesso schema via Alembic su entrambi; la CI esegue la suite di integrazione su PostgreSQL; nessun rilascio in produzione senza quella suite verde. Differenze documentate in DATA_MODEL §10.
- **Conseguenze**: niente SQL specifico di un solo database fuori dal livello repository.

### ADR-018 — Lease di ciclo con heartbeat e fencing token; idempotenza (rev. 0.2.1)
- **Contesto**: la v0.2 prevedeva un lock senza heartbeat, scadenza né protezione da processi che continuano a scrivere dopo aver perso il lock.
- **Decisione**: un meccanismo unico su SQLite e PostgreSQL basato sulla riga `cycle_lease` (l'advisory lock di PostgreSQL non è usato come meccanismo primario perché legato alla sessione e privo di token):
  - **owner univoco**: UUID generato all'avvio di ogni processo (più host e pid solo informativi);
  - **acquisizione**: UPDATE atomico che riesce solo se la lease è libera o scaduta e incrementa `fencing_token`; il token ottenuto identifica la proprietà;
  - **tempo**: scadenze calcolate con l'orologio del database, non del processo; TTL e intervallo di heartbeat configurabili (proposta 60 s e 20 s);
  - **heartbeat**: rinnovo con UPDATE condizionato a owner e token; se non aggiorna righe, la lease è persa e il ciclo si interrompe con rollback;
  - **fencing**: ogni transazione di scrittura del ciclo (ingestione per provider, fase decisionale) inizia bloccando la riga della lease (`SELECT … FOR UPDATE` su PostgreSQL; `BEGIN IMMEDIATE` su SQLite) e verificando owner, token e `lease_until > now`; finché la transazione è aperta nessun altro processo può acquisire la lease, quindi un processo con lease scaduta non può più scrivere. Il token è salvato in `cycle`, `ingestion_run` e `decision`; un trigger rifiuta righe `decision` con token diverso da quello corrente (difesa in profondità);
  - **recupero dopo crash**: alla scadenza un nuovo processo acquisisce con token + 1 e marca ABANDONED i cicli RUNNING con token inferiore; le transazioni del processo caduto o sono state committate interamente (fatti validi e idempotenti) o sono state annullate dal database; la fase decisionale è una sola transazione, quindi non lascia risultati parziali;
  - **durata**: una transazione che supererebbe il margine residuo della lease viene interrotta prima del commit.
  Ingestione idempotente su (fonte, impronta richiesta, hash risposta); transizioni dei segnali con compare-and-set.
- **Conseguenze**: test di mutua esclusione, heartbeat, scadenza, processo "zombie" e crash su entrambi i database (AC-F0-10, AC-F0-17). Il Notifier (F2) usa lease separate per consegna.

### ADR-019 — Matrice dei punteggi unica; coda senza perdite (rev. 0.2.1)
- **Contesto**: la v0.2 dichiarava sia "1X2 = 1 − tail" sia "Over + Under = 1" senza dire dove andasse la coda.
- **Decisione**: tutti i mercati derivano da un'unica distribuzione congiunta. La massa fuori griglia è divisa nelle regioni `T_H`, `T_A`, `T_HA` con masse esatte dalle marginali; ogni mercato attribuisce ogni regione all'esito che essa determina logicamente; solo `m_HA` resta non attribuita come `unresolved_mass` esplicita (≤ ε_u) e produce intervalli 1X2. Nessuna rinormalizzazione. Richiede forma prodotto fuori da un blocco basso finito (Poisson, Dixon-Coles); altri modelli devono fornire la propria decomposizione (ARCHITECTURE §3.2, Appendice B).
- **Conseguenze**: invarianti `1X2 + unresolved = 1`, `O/U = 1`, `BTTS = 1`, stabilità al variare di G.

### ADR-020 — Dati a precisione temporale ridotta
- **Decisione**: `time_precision` per ogni fatto; dati a precisione DAY usabili per decisioni solo dopo la fine del giorno + ritardo; UNKNOWN solo per valutazioni ex post. Lo storico importato ha `availability_basis = ASSUMED`.
- **Conseguenze**: i backtest dichiarano la base di disponibilità ammessa.

### ADR-021 — Il prototipo v0.1 è uno spike
- **Decisione**: il codice della PR #1 è un riferimento, non la base consegnata. Può essere riusato modulo per modulo solo se supera i criteri v0.2.1 (ARCHITECTURE §11).
- **Conseguenze**: il destino della PR #1 è oggetto della proposta ADR-026; la PR #1 non viene modificata.

### ADR-022 — Limiti di puntata ignoti
- **Decisione**: i limiti sono `KNOWN` solo se forniti dalla fonte; altrimenti `UNKNOWN` → controllo WARN "capacità non nota", mai inventati.
- **Conseguenze**: nessun segnale dichiara una capacità che il sistema non conosce.

### ADR-023 — Decimal per quote e importi (rev. 0.2.1)
- **Decisione**: quote, commissioni, puntate, liability e profitti in `Decimal` (NUMERIC su PostgreSQL). Float ammesso solo nei modelli statistici e nel solutore lineare delle puntate; ogni risultato del solutore è convertito in Decimal, arrotondato e rivalutato (ADR-024).
- **Conseguenze**: su SQLite i decimali si salvano come stringa normalizzata; test di round-trip.

### ADR-024 — Motore semplificato all-BACK e motore generale a matrice di payoff
- **Contesto**: `S = Σ 1/o` e `S < 1` valgono solo per coperture di sole BACK su esiti mutuamente esclusivi ed esaustivi.
- **Decisione**: due motori. Il **semplificato** (formule originali) si usa solo sotto le condizioni di ARCHITECTURE §3.3.2. Il **generale** calcola per ogni scenario il payoff di ogni gamba BACK o LAY, la liability delle LAY, le commissioni secondo la base della fee schedule, il profitto netto per scenario, il minimo su `Ω_main`, la verifica su `Ω_irr` e la completezza della copertura; le puntate ottime vengono da un programma lineare (float), poi convertite, arrotondate e rivalutate in Decimal.
- **Conseguenze**: esempi A1–A5 e property test P1–P11 come criteri F1; i due motori devono coincidere dove entrambi si applicano.

### ADR-025 — Integrità della lineage e livelli di riproducibilità
- **Contesto**: `decision_input(fact_table, fact_id)` era un riferimento polimorfico non verificabile dal database; la v0.2 prometteva ricostruzioni bit-identiche senza condizioni.
- **Decisione**: (1) `fact_registry` come supertabella di tutti i fatti; tabelle concrete con chiave esterna composta `(fact_uid, fact_table)` e `CHECK` sul nome; `decision_input.fact_uid` chiave esterna vera; `available_at` e `decision_at` copiati con chiavi esterne composte e `CHECK (available_at <= decision_at)`; trigger contro UPDATE/DELETE; audit periodico e in CI. (2) Riproducibilità **R1** esatta per funzioni deterministiche su Decimal; **R2** condizionata per calcoli in virgola mobile: bit-identica solo con stessa impronta d'ambiente (seed, versioni, lockfile, CPU/BLAS, thread), altrimenti entro tolleranze dichiarate ed etichettata.
- **Conseguenze**: confronto di timestamp su SQLite affidabile solo con formato testuale UTC a larghezza fissa (garantito dal tipo personalizzato, verificato da test); `decision.env_fingerprint` obbligatorio.

### ADR-026 — PR #1: chiusura senza merge (PROPOSTA, non decisa)
- **Contesto**: la PR #1 contiene lo spike v0.1, non conforme alla v0.2.1.
- **Proposta**: chiudere la PR #1 senza merge, conservando il branch `claude/football-quant-phase1` come storico dello spike; F0 partirebbe da un branch nuovo che riprende modulo per modulo ciò che supera i criteri.
- **Stato**: in attesa di decisione dell'utente. Nessuna azione sulla PR #1 è stata eseguita.

### ADR-027 — Consegne UNCERTAIN senza reinvio automatico (PROPOSTA, non decisa)
- **Contesto**: un reinvio dopo esito incerto può duplicare il messaggio; non reinviare può perderlo.
- **Proposta**: default senza reinvio automatico; coda di riconciliazione manuale con azioni registrate (confermato consegnato → SENT; reinvia → PENDING; abbandona → FAILED), con autore e istante; un'opzione di reinvio automatico potrà essere aggiunta in futuro come configurazione esplicita.
- **Stato**: in attesa di decisione dell'utente; si applica in F2.
