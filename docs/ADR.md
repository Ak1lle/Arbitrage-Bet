# Registro delle decisioni architetturali (ADR)

Versione 0.2.5 (2026-12-05: nota di stato di implementazione su ADR-028; nuovo ADR-033) · v0.2.4: revisione documentale del piano F1, rev. 3 (ADR-025 e ADR-028). Formato: contesto → decisione → conseguenze. Stato: **Proposta** finché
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
| 011 | Equivalenza stretta dei ruleset (MarketSpec + ruleset identico) | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 012 | Fee schedule per bookmaker, operazione e base di calcolo | Proposta | 0.2.1 |
| 013 | Bookmaker: licenza, ruolo e disponibilità separati; regime SIMULATION distinto | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 014 | Valutazione separata dal ciclo di vita; esiti per gamba | Proposta | 0.2 |
| 015 | CLV per il value, persistenza per l'arbitraggio | Proposta | 0.2 |
| 016 | Outbox at-least-once con stato UNCERTAIN; confine F0/F2 | Proposta | 0.2.1 |
| 017 | SQLite per sviluppo, PostgreSQL per CI e produzione | Proposta | 0.2 |
| 018 | Lease di ciclo con heartbeat e fencing token; idempotenza | Proposta | 0.2.1 |
| 019 | Matrice dei punteggi unica; coda decomposta senza perdite né rinormalizzazione | Proposta | 0.2.1 |
| 020 | Dati a precisione temporale ridotta | Proposta | 0.2 |
| 021 | Il prototipo v0.1 è uno spike | Proposta | 0.2.1 |
| 022 | Limiti di puntata ignoti; vincoli di capacità separati; passo e minimo ignoti ⇒ UNKNOWN bloccante, nessun default | Accettata (decisione dell'utente, revisione F1) | 0.2.3 |
| 023 | Decimal per quote e importi; nessun float nei calcoli decisionali | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 024 | Motore semplificato all-BACK e motore generale a matrice di payoff; arrotondamento con `K̂ ≤ T` | Accettata (decisione dell'utente, revisione F1) | 0.2.3 |
| 025 | Integrità della lineage e livelli di riproducibilità | Proposta | 0.2.4 |
| 026 | PR #1: chiusura senza merge, branch conservato come storico | **Proposta, non decisa** | 0.2.1 |
| 027 | Consegne UNCERTAIN: nessun reinvio automatico per default | **Proposta, non decisa** | 0.2.1 |
| 028 | Solutore lineare interno in aritmetica razionale esatta con certificato primale-duale | Accettata (decisione dell'utente, revisione F1) | 0.2.4 |
| 029 | Unità teoriche di capitale; T = 100 è un massimo anche dopo l'arrotondamento; valuta solo come parametro esplicito | Accettata (decisione dell'utente, revisione F1) | 0.2.3 |
| 030 | Perimetro F1: solo le strutture di copertura S-A e S-B; ogni altra rifiutata | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 031 | Soglie di validazione F1 come ipotesi non calibrate, versionate e nella lineage | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 032 | Budget di tempo della fase decisionale: atomicità, nessun risultato parziale | Accettata (decisione dell'utente, revisione F1) | 0.2.2 |
| 033 | `K_top` applicato separatamente per ruleset completo | Accettata (decisione dell'utente, chiusura F1) | 0.2.5 |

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

### ADR-011 — Equivalenza stretta dei ruleset (rev. 0.2.2)
- **Contesto**: combinare quote liquidate con regole diverse (periodo, rinvio, abbandono) può trasformare un arbitraggio apparente in una perdita.
- **Decisione** (approvata dall'utente): ogni quota è associata al ruleset del bookmaker valido a `observed_at`. Due quote si combinano **solo se i ruleset sono identici** su tutti i campi che influiscono sulla liquidazione (periodo, supplementari, regola e termine di rinvio, regola e soglia di abbandono, push): l'identità è verificata confrontando la forma canonica completa (hash e contenuto), non dedotta. Ruleset assente, incompleto (un campo obbligatorio mancante) o non verificato ⇒ controllo `RULESET` UNKNOWN o FAIL ⇒ **mai VALIDATED**. Nessuna equivalenza approssimativa, parziale o inferita. I profili simulati hanno `verification_status = SIMULATION` e non possono essere associati a bookmaker reali.
- **Conseguenze**: i profili reali dei bookmaker ADM vanno compilati a mano dai regolamenti (OI-03, F3); l'opzione "compatibilità con scenari irregolari" resta esclusa salvo nuova decisione.

### ADR-012 — Fee schedule per bookmaker, operazione e base (rev. 0.2.1)
- **Decisione**: commissioni per bookmaker, operazione (BACK/LAY), base di calcolo (`WINNINGS_PER_BET`, `NET_MARKET_WINNINGS`, `STAKE`, `NONE`), aliquota, minimo, periodo di validità, fonte, stato di verifica. Con base `NET_MARKET_WINNINGS` la commissione si calcola per scenario sulla somma dei payoff di tutte le gambe nello stesso mercato dell'exchange (ARCHITECTURE §3.3.3, esempio A4).
- **Conseguenze**: il profitto si calcola per scenario nel motore generale; fee sconosciuta ⇒ controllo `FEES = UNKNOWN` ⇒ non VALIDATED.

### ADR-013 — Bookmaker: licenza, ruolo e disponibilità separati; regime SIMULATION (rev. 0.2.2)
- **Contesto**: la v0.2 legava il ruolo PLAYABLE alla licenza ADM; il piano F1 ha introdotto licenze simulate, che non devono mai essere confuse con licenze reali verificate.
- **Decisione**: tre dimensioni versionate e indipendenti: (1) **licenza**; (2) **ruolo nel motore** PLAYABLE/REFERENCE/DISABLED; (3) **disponibilità operativa**, default UNKNOWN, modificabile solo per dichiarazione dell'utente. In più, **due regimi separati e non convertibili**:
  - bookmaker con `nature = REAL` ↔ licenza solo con `regime = ADM` e stati VERIFIED_ACTIVE / VERIFIED_INACTIVE / NOT_LICENSED / UNVERIFIED (VERIFIED_* richiede data, autore e documento della verifica);
  - bookmaker con `nature = SIMULATED` (codice con prefisso `SIM_`) ↔ licenza solo con `regime = SIMULATION` e stato **`SIMULATED_ACTIVE`** (valore distinto, mai VERIFIED_ACTIVE).
  Vincoli del database impediscono ogni incrocio. PLAYABLE richiede VERIFIED_ACTIVE (reale) oppure SIMULATED_ACTIVE (simulato). Un'opportunità simulata può superare i controlli matematici ma porta sempre `context = SIMULATION` e `real_world_eligible = false` (vincolo CHECK): non è mai presentata come opportunità reale verificata o eseguibile. La licenza reale è condizione necessaria, **non** garanzia di accesso o di accettazione delle puntate.
- **Conseguenze**: UNKNOWN mostrato come rischio residuo; LIMITED come WARN; UNAVAILABLE esclude il bookmaker dalle gambe; test di linguaggio su licenza e contesto simulato.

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

### ADR-022 — Limiti ignoti; vincoli di capacità separati; nessun default per passo e minimo (rev. 0.2.3)
- **Decisione**: nessun valore sconosciuto viene inventato o sostituito con un default numerico. Liquidità dell'exchange, puntata massima, puntata minima e passo di puntata sono **quattro vincoli distinti**, ognuno con valore, denominazione (unità simulate o valuta), stato KNOWN/UNKNOWN e fonte; la conversione verso le unità teoriche segue ADR-029.
  - **Liquidità e puntata massima** UNKNOWN ⇒ controllo WARN "capacità non nota" (non concorrono al calcolo del profitto, solo alla capacità).
  - **Passo di puntata** UNKNOWN ⇒ l'arrotondamento non viene eseguito: `ROUNDING = UNKNOWN` e `NET_PROFIT = UNKNOWN` (bloccanti). Il valore 0,01 previsto dalla rev. 0.2.2 del piano è **eliminato**.
  - **Puntata minima** UNKNOWN ⇒ `MIN_STAKE = UNKNOWN` (bloccante). Il valore 0 previsto dalla rev. 0.2.2 del piano è **eliminato**.
  - Un'opportunità con passo o minimo UNKNOWN su una qualsiasi gamba non può essere VALIDATED né SUSPICIOUS.
  - Ogni bookmaker del profilo SIMULATION di riferimento dichiara passo e minimo con stato KNOWN; profili con valori UNKNOWN esistono solo nei dati di test dedicati.
- **Conseguenze**: nessun segnale dichiara una capacità che il sistema non conosce; test su SQLite e PostgreSQL per passo e minimo sconosciuti (F1_PLAN AC-F1-29); test di architettura che vieta costanti di passo o minimo nel motore. ARCHITECTURE §3.3.4 ("passo ignoto ⇒ 0,01 e WARN") è superato da questo ADR.

### ADR-023 — Decimal per quote e importi; nessun float nei calcoli decisionali (rev. 0.2.2)
- **Decisione**: quote, commissioni, puntate, liability e profitti in `Decimal` (NUMERIC su PostgreSQL). Il solutore delle puntate lavora in **razionali esatti** (ADR-028): **nessun float** in alcun calcolo che concorra a una decisione del motore di arbitraggio (lordo, netto, classe, controlli). Il float resta ammesso solo nei modelli statistici (F6, livello R2).
- **Conseguenze**: su SQLite i decimali si salvano come stringa normalizzata; i valori razionali non decimali (es. `400/447`) si salvano anche in forma esatta `p/q` nel payload canonico; test di architettura che vieta `float` nei moduli del motore.

### ADR-024 — Motore semplificato all-BACK e motore generale a matrice di payoff (rev. 0.2.3)
- **Contesto**: `S = Σ 1/o` e `S < 1` valgono solo per coperture di sole BACK su esiti mutuamente esclusivi ed esaustivi.
- **Decisione**: due motori. Il **semplificato** (formule originali, in razionali esatti) si usa solo sotto le condizioni di ARCHITECTURE §3.3.2 e **rifiuta con errore** ogni input fuori condizione, in particolare qualunque gamba LAY. Il **generale** calcola per ogni scenario payoff BACK e LAY, liability, commissioni per operazione e sul netto di mercato, profitto netto, minimo su `Ω_main`, verifica su `Ω_irr` e completezza della copertura; le puntate ottime vengono dal solutore esatto di ADR-028.
- **Arrotondamento** (rev. 0.2.3): tutti i candidati per difetto/per eccesso sono enumerati (≤ 8 in F1); per ognuno il capitale impegnato `K̂` è ricalcolato in razionali esatti e **ogni candidato con `K̂ > T` è scartato** (motivo `CAPITAL_EXCEEDED`), come quelli con puntata nulla o sotto il minimo noto; tra gli ammissibili si sceglie il `P̂_min` netto più alto, con parità risolta da `K̂` minore e ordine lessicografico. Il candidato "tutto per difetto" rispetta sempre `K̂ ≤ T`. Nessun candidato ammissibile ⇒ nessuna opportunità VALIDATED. Si salva solo il profitto ricalcolato in Decimal sulle puntate arrotondate, insieme a tutti i candidati e ai motivi di esclusione.
- **Conseguenze**: esempi E1–E11 ed E7u (F1_PLAN §2, rev. 3) e property test P1–P11 come criteri F1; l'esempio A5 di ARCHITECTURE (+0,50 con K = 102) è superato da E5 (−0,10, THEORETICAL); dove entrambi si applicano i due motori coincidono **esattamente** (uguaglianza di razionali, non tolleranza).

### ADR-025 — Integrità della lineage e livelli di riproducibilità (rev. 0.2.4)
- **Contesto**: `decision_input(fact_table, fact_id)` era un riferimento polimorfico non verificabile dal database; la v0.2 prometteva ricostruzioni bit-identiche senza condizioni.
- **Decisione**: (1) `fact_registry` come supertabella di tutti i fatti; tabelle concrete con chiave esterna composta `(fact_uid, fact_table)` e `CHECK` sul nome; `decision_input.fact_uid` chiave esterna vera; `available_at` e `decision_at` copiati con chiavi esterne composte e `CHECK (available_at <= decision_at)`; trigger contro UPDATE/DELETE; audit periodico e in CI. (2) Riproducibilità **R1** esatta per funzioni deterministiche su `Decimal` e su razionali esatti `fractions.Fraction` (solutore di ADR-028), inclusa la conversione esatta Decimal → Fraction e il ritorno a Decimal secondo regole dichiarate; **R2** condizionata per calcoli in virgola mobile: bit-identica solo con stessa impronta d'ambiente (seed, versioni, lockfile, CPU/BLAS, thread), altrimenti entro tolleranze dichiarate ed etichettata.
- **Conseguenze**: confronto di timestamp su SQLite affidabile solo con formato testuale UTC a larghezza fissa (garantito dal tipo personalizzato, verificato da test); `decision.env_fingerprint` obbligatorio.

### ADR-026 — PR #1: chiusura senza merge (PROPOSTA, non decisa)
- **Contesto**: la PR #1 contiene lo spike v0.1, non conforme alla v0.2.1.
- **Proposta**: chiudere la PR #1 senza merge, conservando il branch `claude/football-quant-phase1` come storico dello spike; F0 partirebbe da un branch nuovo che riprende modulo per modulo ciò che supera i criteri.
- **Stato**: in attesa di decisione dell'utente. Nessuna azione sulla PR #1 è stata eseguita.

### ADR-027 — Consegne UNCERTAIN senza reinvio automatico (PROPOSTA, non decisa)
- **Contesto**: un reinvio dopo esito incerto può duplicare il messaggio; non reinviare può perderlo.
- **Proposta**: default senza reinvio automatico; coda di riconciliazione manuale con azioni registrate (confermato consegnato → SENT; reinvia → PENDING; abbandona → FAILED), con autore e istante; un'opzione di reinvio automatico potrà essere aggiunta in futuro come configurazione esplicita.
- **Stato**: in attesa di decisione dell'utente; si applica in F2.

### ADR-028 — Solutore lineare interno in aritmetica razionale esatta (rev. 0.2.4)
- **Contesto**: il piano v0.2.1 prevedeva un solutore in virgola mobile (R2), con tolleranze nella decisione `> 0` e risultati dipendenti dall'ambiente.
- **Decisione** (approvata dall'utente): simplesso a due fasi scritto nel progetto, su `fractions.Fraction`, senza dipendenze numeriche aggiuntive. Requisiti: (1) conversione Decimal → Fraction esatta (`Fraction(Decimal)`), float rifiutati; (2) **certificato**: per ogni soluzione OPTIMAL si verificano esattamente ammissibilità primale, ammissibilità duale e **uguaglianza esatta** dei valori obiettivo primale e duale; certificato non verificato ⇒ esito `CERTIFICATE_FAILED`; (3) degenerazione e soluzioni multiple: ordine canonico di variabili e vincoli, regola di Bland (terminazione garantita), secondo stadio lessicografico a `t = t*` fissato (massimizzare `Σ_{ω∈Ω_main} N(ω)`, con `N(ω)` profitto netto dello scenario definito in F1_PLAN §1.2, come nel secondo stadio di F1_PLAN §1.8), poi la base finale di Bland: risultato unico e deterministico; (4) esiti diversi da OPTIMAL con certificato (INFEASIBLE, UNBOUNDED, ITERATION_LIMIT, CERTIFICATE_FAILED) ⇒ controllo `SOLVER` UNKNOWN ⇒ **nessuna opportunità** nuova e mai VALIDATED; (5) nessun float in nessun passo decisionale.
- **Riproducibilità**: l'output dipende solo da input esatti e da regole deterministiche (nessuna iterazione su insiemi non ordinati, nessun seme, nessuna dipendenza da piattaforma o librerie numeriche): obiettivo: livello **R1** su qualunque macchina, database e versione di Python supportata. **Non ancora verificato**: il codice F1 non esiste. Criterio da verificare durante F1, in CI: confronto byte per byte delle valutazioni tra SQLite e PostgreSQL e tra Python 3.11–3.13, e con la ricostruzione dalla lineage. Finché quei test non sono stati eseguiti e superati, la riproducibilità del solutore resta un requisito, non un risultato.
- **Conseguenze**: ADR-023 rev. 0.2.2 e ADR-024 rev. 0.2.3; ARCHITECTURE §3.3.3 ("il solutore lavora in virgola mobile") va allineato nella prossima revisione dell'architettura.
- **Stato di implementazione** (nota aggiunta il 2026-12-05, v0.2.5; decisione e testo precedente invariati): implementato in F1 (`arbitrage/lp.py`, `arbitrage/general.py`). Il criterio di riproducibilità sopra indicato come "non ancora verificato" è stato **verificato** in CI: valutazioni identiche byte per byte tra SQLite e PostgreSQL e tra Python 3.11, 3.12 e 3.13 (job `determinism`), ricostruzione R1 dalla lineage senza differenze, certificato verificato su ogni soluzione e simplesso ≡ enumerazione dei vertici su 600 problemi (F1_REPORT §3, §5, §8). ARCHITECTURE §3.3.3 è allineato nella v0.2.2.

### ADR-029 — Unità teoriche di capitale; T come massimo; valuta solo come parametro esplicito (rev. 0.2.3)
- **Decisione** (approvata dall'utente): il motore lavora in **unità teoriche** con capitale impegnato di riferimento `T = 100`, che è anche il **massimo**: `K = T` nel programma continuo e `K̂ ≤ T` dopo l'arrotondamento, verificato in razionali esatti, senza tolleranze; T non viene mai modificato per adattarlo ai risultati. Nessuna conversione monetaria è implicita o intrinseca al motore. Valuta (`currency`) e valore dell'unità (`unit_value`) sono parametri **espliciti** di configurazione, senza default; un vincolo espresso in valuta si converte in unità solo se `unit_value` è dichiarato per quella valuta, altrimenti è UNKNOWN (con gli effetti di ADR-022). In F1 i vincoli dei bookmaker simulati sono dichiarati direttamente in **unità simulate** (`SIM_UNITS`), senza valuta. Ogni risultato è etichettato "teorico" e "simulato".
- **Conseguenze**: nessun importo in euro appare negli output F1; vincolo CHECK `capital_units <= total_stake_target` su `arb_evaluation`; il test di linguaggio verifica le etichette.

### ADR-030 — Perimetro F1: strutture di copertura supportate
- **Decisione** (approvata dall'utente): in F1 sono supportate **solo** S-A (tre BACK su 1, X, 2 in tre gambe distinte) e S-B (BACK + LAY sulla stessa selezione, LAY su exchange). Il classificatore di struttura restituisce `UNSUPPORTED_STRUCTURE` per qualunque altra combinazione e il motore **rifiuta** l'input senza produrre risultati parziali. Estensioni richiedono una nuova approvazione.
- **Conseguenze**: numero di gambe ≤ 3 in F1 (S-A 3, S-B 2); test espliciti di rifiuto.

### ADR-031 — Soglie di validazione F1 come ipotesi non calibrate
- **Decisione** (approvata dall'utente): le soglie di freschezza, allineamento, prossimità al calcio d'inizio e anomalia sono configurabili, versionate in `config_version`, referenziate da ogni `decision` (lineage) e marcate `calibration_status = UNCALIBRATED_HYPOTHESIS` in un insieme separato (`thresholds.f1_hypothesis`) dai futuri parametri empirici (`thresholds.empirical`, F3). Non sono mai presentate come soglie scientificamente validate.

### ADR-032 — Budget di tempo della fase decisionale
- **Decisione** (approvata dall'utente): obiettivo ≤ 10 s per la fase decisionale sul simulatore di riferimento (F1_PLAN §M15). Il budget è controllato durante il calcolo; se viene superato la fase si interrompe e **l'intera transazione della fase viene annullata**: nessuna valutazione, nessuna classe, nessun VALIDATED derivante da un calcolo incompleto; il ciclo è registrato come FAILED con motivo `DECISION_BUDGET_EXCEEDED`. Le istanze aperte restano nello stato precedente fino al ciclo successivo completo.

### ADR-033 — `K_top` applicato separatamente per ruleset completo (rev. 0.2.5)
- **Contesto**: F1_PLAN rev. 3 (M9) selezionava le migliori `K_top = 3` quote per (selezione, lato) sull'intero pool dell'evento. La misura di F1_REPORT §8.2 ha mostrato che, con ruleset diversi nello stesso evento, le migliori quote di un ruleset occupano i posti e le combinazioni che le contengono vengono poi scartate come incompatibili: opportunità matematicamente valide perse (mai false opportunità).
- **Decisione** (approvata dall'utente il 2026-12-05): (1) un pool distinto per ogni ruleset completo R presente nell'evento, con le quote di ruleset R e quelle con ruleset assente o incompleto; se nessun ruleset è completo, un unico pool; (2) in ogni pool `K_top = 3` per (selezione, lato), con la quota effettiva per l'ordinamento e pareggi per (codice bookmaker, `fact_uid`) come prima; (3) combinazioni solo all'interno di un pool: mai tra ruleset completi diversi; (4) ruleset assente o incompleto ⇒ `RULESET = UNKNOWN`, mai VALIDATED né SUSPICIOUS; (5) una combinazione presente in più pool è valutata una volta (primo pool in ordine canonico). Payoff, commissioni e profitto netto invariati.
- **Sostituisce**: la regola "K_top per (selezione, lato) sull'intero pool" di F1_PLAN rev. 3 M9 (il testo del piano resta come storico, con rimando a questo ADR). Non modifica ADR-011.
- **Conseguenze**: con un solo ruleset (profilo SIMULATION di riferimento) il risultato è identico al precedente (stesso digest di determinismo). Con `n` ruleset completi le combinazioni per evento sono al più `n` volte quelle del limite M15; il budget di 10 s (ADR-032) resta vincolante. Verifica: `property/test_k_top_scope.py`, `property/test_no_mixed_rulesets.py`, `integration/test_cross_backend_determinism.py` (variante a ruleset misti), `performance/test_decision_budget.py` (benchmark prima/dopo).
