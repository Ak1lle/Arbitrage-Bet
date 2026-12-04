# FOOTBALL QUANT — Architettura tecnica e piano di sviluppo

Versione: **0.2 (proposta, in attesa di approvazione)** · Data: 2026-12-04 · Sostituisce: v0.1

> Il sistema analizza, stima e segnala. **Non** piazza scommesse, **non** si collega a conti di
> gioco, **non** gestisce denaro. Ogni importo mostrato è espresso in **unità teoriche**.
> Un arbitraggio matematico non è mai presentato come opportunità operativamente garantita.

Documenti collegati (parte integrante della v0.2):

| Documento | Contenuto |
|---|---|
| [ADR.md](ADR.md) | Registro delle decisioni architetturali |
| [DATA_MODEL.md](DATA_MODEL.md) | Schema dati aggiornato |
| [FLOWS.md](FLOWS.md) | Diagrammi dei flussi e macchine a stati |
| [PLAN.md](PLAN.md) | Piano di sviluppo rivisto, dipendenze, criteri di accettazione F0 e F1 |
| [TRACEABILITY.md](TRACEABILITY.md) | Matrice requisiti → moduli → test |
| [OPEN_ISSUES.md](OPEN_ISSUES.md) | Criticità ancora aperte |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Confronto delle fonti reali (da approvare) |

---

## 0. Stato del progetto e rapporto con il prototipo

- Esiste un **prototipo** del motore di arbitraggio (PR #1, branch `claude/football-quant-phase1`),
  costruito sulla v0.1 su dati simulati. Al 2026-12-04 i suoi 137 test sono stati eseguiti e superati,
  ma **verificano la semantica v0.1, non i requisiti v0.2**.
- La v0.2 introduce requisiti che il prototipo **non soddisfa** (vedi §11). Il prototipo è trattato
  come *spike* (ADR-021): il suo codice potrà essere riusato in F0/F1 solo dopo l'adeguamento e il
  superamento dei criteri di accettazione v0.2.
- Questa revisione non contiene codice applicativo. Nessun test v0.2 è stato scritto né eseguito:
  tutti i test citati sono **pianificati**.

---

## 1. Analisi dei requisiti

### 1.1 Requisiti funzionali

| # | Requisito | Modulo | Priorità |
|---|-----------|--------|----------|
| F1 | Raccogliere eventi, quote, risultati; in seguito statistiche, xG, formazioni, indisponibili, notizie | Data Engine, News | Alta (eventi, quote, risultati) |
| F2 | Rilevare, classificare e validare arbitraggi tra bookmaker europei | Arbitrage Engine | **Massima** |
| F3 | Generare, aggiornare, revocare, far scadere segnali; conservare candidati e respinti | Signal Engine | Massima |
| F4 | Valutare ogni segnale: esito per gamba ed esito complessivo, persistenza, CLV (value) | Evaluation | Alta |
| F5 | Stimare probabilità 1X2, Over/Under, BTTS con Poisson, Dixon-Coles, Elo | Statistical Engine | Media (dopo validazione arbitraggio) |
| F6 | Quota equa, EV, confronto con il mercato, value | Value Engine | Media |
| F7 | Dashboard web con composizione dei dati visibile | Dashboard | Alta |
| F8 | Notifiche Telegram con consegna tracciata | Notifier | Alta |

### 1.2 Requisiti non funzionali

| Regola | Traduzione tecnica v0.2 |
|---|---|
| Non inventare dati | Ogni valore ha `value_status` ∈ {PRESENT, MISSING, UNAVAILABLE, NOT_APPLICABLE}; una stima è un dato `ESTIMATED` con metodo e input registrati (§2.5) |
| Fonte e timestamp | Quattro tempi distinti: `observed_at`, `fetched_at`, `available_at`, `decision_at` (§2.4) |
| Reale / simulato / stimato | `data_nature` per ogni fatto; i derivati portano la **composizione** degli input, non un valore "peggiore" (§2.5) |
| Quote obsolete, API giù | Freschezza su `observed_at` e `fetched_at`; stato del provider registrato; nessun dato sostitutivo |
| Niente segnali con dati insufficienti | Validazione obbligatoria; esito REJECTED conservato con motivo |
| Probabilità ≠ certezza | Intervalli di incertezza; vincoli di linguaggio verificati da test; rischi residui sempre esposti |
| No leakage | Query point-in-time formali; lineage degli input; test con dati futuri avvelenati |
| Registrare negativi e revocati | Candidati, respinti, revocati, scaduti e ogni versione sono conservati |
| Nessuna esecuzione | Nessun modulo di esecuzione né credenziali di conti; test di architettura |
| Nessuna API key nel codice | Segreti solo da ambiente; scansione nei test |
| Robustezza | Lock di ciclo, idempotenza, transazioni, outbox transazionale, test su PostgreSQL |

### 1.3 Limiti reali

- **Arbitraggio**: le opportunità reali sono rare, brevi, spesso dovute a quote in ritardo o errate
  (annullabili dal bookmaker). Tra la prima e l'ultima giocata la quota può cambiare o la puntata
  può essere rifiutata o limitata. Regolamenti diversi possono rompere la copertura. Questi rischi
  residui sono parte di ogni segnale.
- **Value betting**: dipende dalla calibrazione; va dimostrato con CLV e calibrazione fuori campione.
- **Operatori**: per un utente in Italia sono giocabili solo i bookmaker con licenza ADM (ADR-013);
  gli altri servono solo come riferimento di prezzo. I bookmaker possono limitare o chiudere i conti
  di chi pratica arbitraggio (vedi [DATA_SOURCES.md](DATA_SOURCES.md) §6).

---

## 2. Architettura

### 2.1 Vista a strati

```
      Dashboard (sola lettura)             Notifier (consuma outbox)
                 │                                   │
┌────────────────┴───────────────────────────────────┴──────────────────┐
│ ORCHESTRAZIONE: scheduler + lock di ciclo · fase ingestione · fase     │
│ decisione (decision_at fisso) · fase valutazione · outbox transazionale│
└───┬───────────────┬────────────────┬────────────────┬─────────────────┘
    │               │                │                │
 DATA ENGINE    ARBITRAGE ENGINE  SIGNAL ENGINE   EVALUATION    (poi: STATISTICAL, VALUE, NEWS)
 ingestione,    equivalenza,      ciclo di vita,  esiti gamba,
 identità,      calcolo,          versioni,       persistenza,
 qualità        classificazione   transizioni     CLV (value)
    │               │                │                │
┌───┴───────────────┴────────────────┴────────────────┴─────────────────┐
│ REPOSITORY POINT-IN-TIME: as_of(T) su fatti append-only + lineage      │
│            SQLite (sviluppo/test)  ·  PostgreSQL (CI e produzione)     │
└───▲────────────────────────────────────────────────────────────────────┘
    │ DTO con provenienza
 PROVIDER (plugin): simulati · reali solo dopo approvazione
```

Principi (invariati dalla v0.1, rafforzati):
1. Motore indipendente dai provider (contratto unico, DTO standard).
2. Matematica in funzioni pure, verificata con property-based testing.
3. Fatti append-only; le tabelle "correnti" sono cache derivate e ricostruibili (ADR-008).
4. **I motori non leggono le tabelle direttamente**: solo tramite il repository point-in-time,
   che restituisce anche i riferimenti per la lineage (ADR-007).
5. Dashboard e Notifier non contengono logica decisionale.

### 2.2 Stack

| Ambito | Scelta |
|---|---|
| Linguaggio | Python ≥ 3.11 |
| Validazione / config | Pydantic v2, pydantic-settings |
| ORM / migrazioni | SQLAlchemy 2.0 + **Alembic** (obbligatorio da F0) |
| Database | SQLite (sviluppo e test rapidi), **PostgreSQL** (CI e produzione) |
| Numeri | `Decimal` per quote, commissioni e importi; float solo nei modelli statistici (ADR-023) |
| Calcolo | NumPy, SciPy, Pandas; scikit-learn in fase successiva |
| Test | pytest, hypothesis; PostgreSQL in CI (servizio o container) |
| Dashboard / notifiche | Streamlit; Telegram Bot API |

### 2.3 Flusso di un ciclo

Diagrammi completi in [FLOWS.md](FLOWS.md).

```
1. Acquisizione del lock di ciclo (se occupato: ciclo saltato e registrato)
2. INGESTIONE: per ogni provider, transazione propria
   fetch → validazione contratto → identità → fatti append-only con observed_at/fetched_at
   → commit: available_at = istante del commit
3. DECISIONE: decision_at = clock.now() fissato una sola volta
   lettura con as_of(decision_at) → rilevamento → classificazione → validazione
   → transizioni dei segnali → lineage → eventi in outbox, tutto nella stessa transazione
4. VALUTAZIONE (asincrona): esiti per gamba quando esiste un risultato ufficiale; persistenza; CLV
5. CONSEGNA: il notifier consuma l'outbox (at-least-once, deduplicazione best-effort)
```

### 2.4 Modello temporale e point-in-time (nuovo)

| Tempo | Definizione | Chi lo fissa |
|---|---|---|
| `observed_at` | Istante in cui il fatto era vero alla fonte (es. ultimo aggiornamento della quota dichiarato dal bookmaker) | La fonte; può mancare o essere impreciso |
| `fetched_at` | Istante in cui il sistema ha ricevuto la risposta | Orologio del sistema |
| `available_at` | Istante da cui il dato è utilizzabile per decisioni = commit della transazione di ingestione | Orologio del sistema; `available_at ≥ fetched_at` |
| `decision_at` | Istante logico della decisione (valutazione, previsione, transizione) | Fissato all'inizio della fase decisionale |

**Regola fondamentale**: un fatto `f` può contribuire a una decisione `d` solo se
`f.available_at ≤ d.decision_at`. Per la freschezza delle quote si usa `decision_at − observed_at`
(età alla fonte) e si controlla anche `decision_at − fetched_at` (età della nostra copia).
Se `observed_at` manca, la quota non supera il controllo di freschezza alla fonte (non si sostituisce
con `fetched_at`).

**Query point-in-time.** Per una tabella di fatti con chiave logica `k` e versioni successive:

```
as_of(T) = { v ∈ versions(k) : v.available_at ≤ T
             ∧ ∄ v' ∈ versions(k) : v.available_at < v'.available_at ≤ T }   (parità risolta da id)
```

Implementazione di riferimento (SQL):

```sql
SELECT * FROM (
  SELECT f.*, ROW_NUMBER() OVER (PARTITION BY <chiave logica>
                                 ORDER BY available_at DESC, id DESC) AS rn
  FROM odds_quote_fact f
  WHERE f.available_at <= :decision_at AND <filtri>
) x WHERE rn = 1;
```

- Le correzioni di una fonte sono nuove versioni: `as_of(T)` restituisce ciò che era noto a T.
- Le cache "correnti" possono servire la fase live solo se ogni riga rispetta la regola; backtest e
  ricostruzioni usano sempre i fatti.
- Disponibilità **registrata** (live) e **presunta** (storico importato) sono distinte:
  `availability_basis ∈ {RECORDED, ASSUMED}`. Un backtest dichiara quali ammette; mai mescolate in
  silenzio.
- Dati con precisione temporale ridotta (`time_precision ∈ {EXACT, MINUTE, HOUR, DAY, UNKNOWN}`):
  un dato a precisione DAY è utilizzabile per decisioni solo con `decision_at ≥` fine del giorno
  UTC + ritardo di pubblicazione configurato; UNKNOWN solo per valutazioni ex post (ADR-020).
- Incoerenze temporali (`observed_at > fetched_at + tolleranza`) → flag `CLOCK_SKEW`, dato non
  utilizzabile per decisioni finché non chiarito.

**Lineage.** Ogni decisione registra una riga `decision` (tipo, `decision_at`, versione del codice,
hash della configurazione) e una riga `decision_input` per ogni fatto utilizzato (tabella, id della
versione esatta, ruolo, `available_at`, natura). L'insieme degli input è anche riassunto da un hash.
Da queste righe ogni previsione, valutazione di arbitraggio e versione di segnale è ricostruibile.

### 2.5 Natura del dato e stato del valore (nuovo)

`data_nature` **non è una scala**: REAL, SIMULATED ed ESTIMATED sono categorie con regole diverse.

| Natura | Significato | Obblighi |
|---|---|---|
| REAL | Proviene da una fonte esterna approvata | `source_id`, `ingestion_run_id` |
| SIMULATED | Generato dal simulatore | `simulation_run_id`, seed |
| ESTIMATED | Calcolato dal sistema a partire da altri dati | `estimation_method`, lineage degli input |

`value_status` è indipendente dalla natura:

| Stato | Significato |
|---|---|
| PRESENT | Valore presente |
| MISSING | La fonte ha risposto ma il campo atteso non c'era |
| UNAVAILABLE | La fonte non era raggiungibile, non copre il dato o non è stata interrogata |
| NOT_APPLICABLE | Il campo non ha senso in quel contesto (es. minuto per una partita non iniziata) |

Un dato mancante **non** diventa mai stimato automaticamente: la stima è una decisione esplicita
di un modulo, registrata come nuovo fatto ESTIMATED.

**Composizione.** Ogni output derivato conserva la composizione dei propri input, es.
`{"REAL": 6, "ESTIMATED": 1}` più i riferimenti di lineage. Le regole d'uso sono **politiche**
esplicite, non una precedenza:
- P1: un segnale operativo richiede tutte le gambe e l'evento `REAL`.
- P2: SIMULATED e REAL non si combinano mai nella stessa decisione.
- P3: un output con input SIMULATED è etichettato simulato e notificato solo sul canale demo.
- P4: input ESTIMATED ammessi nei modelli statistici, con dichiarazione; non ammessi come quote di una gamba.

La dashboard mostra la composizione di ogni segnale, opportunità e previsione.

---

## 3. Moduli

### 3.1 DATA ENGINE
- Ingestione per provider in transazione propria; idempotenza su (fonte, impronta della richiesta,
  hash della risposta); fatti append-only con provenienza completa; quarantena per dati non
  identificabili o non normalizzabili.
- Identità: registro di riferimento autorevole; alias con metodo, confidenza e periodo di validità;
  nessuna creazione implicita di squadre o competizioni.
- Eventi: stato (fase, punteggio, minuto) come fatti nel tempo, non come campi sovrascritti.
  Rinvii e cambi di orario sono nuove versioni dell'evento, non nuovi eventi.
- Bookmaker: ruolo **PLAYABLE** (licenza ADM, giocabile dall'Italia) o **REFERENCE** (solo riferimento).
- Provider: stato (OK, DEGRADED, DOWN, RATE_LIMITED) registrato per ogni chiamata; se un provider è
  giù le sue quote invecchiano e diventano obsolete, non vengono sostituite.

### 3.2 STATISTICAL ENGINE (dopo la validazione dell'arbitraggio)
- **Una sola distribuzione congiunta dei punteggi** per (partita, modello, `decision_at`): tutti i
  mercati (1X2, Over/Under, BTTS) derivano da essa → coerenza per costruzione (ADR-019).
- **Probabilità residua**: la matrice è troncata a G gol; G si sceglie in modo che la massa esclusa
  sia < ε (es. 1e-9, calcolata con le CDF marginali); la massa residua è salvata (`tail_mass`).
  Nessuna rinormalizzazione silenziosa: se applicata, è dichiarata e identica per tutti i mercati.
- Invarianti verificate: P(1)+P(X)+P(2)=1−tail; P(Over L)+P(Under L)=1 per linee .5;
  P(BTTS sì) = 1 − P(H=0) − P(A=0) + P(0,0); coerenza 1X2 ↔ doppia chance.
- **Poisson**: attacco/difesa + vantaggio casa, decadimento temporale, **regolarizzazione L2**
  (shrinkage verso la media) con iperparametri scelti in walk-forward.
- **Dixon-Coles**: correzione τ(ρ) con vincolo che garantisce probabilità non negative
  (ρ ∈ [max(−1/λ, −1/μ), min(1/(λμ), 1)]). Limiti documentati: indipendenza oltre i punteggi bassi,
  forze statiche nella finestra, nessuna informazione su formazioni, identificabilità debole tra
  campionati senza avversari comuni (coppe europee), neopromosse e inizio stagione. Condizioni d'uso:
  campione minimo per squadra (es. ≥ 10 partite nella finestra, da calibrare); altrimenti esito
  `INSUFFICIENT_SAMPLE` e nessuna previsione.
- **Elo**: con vantaggio casa e moltiplicatore per scarto; 1X2 tramite regressione ordinale; non
  produce da solo Over/Under.
- **Incertezza parametrica**: covarianza da Hessiana (approssimazione di Laplace) o bootstrap
  parametrico, propagata ai mercati per campionamento → intervalli.
- **xG**: `xg_nature ∈ {REAL (fornito da una fonte), ESTIMATED (calcolato dal sistema)}`, o assente.
  Ogni variante di modello dichiara quali nature accetta; mai mescolate in silenzio.
- **Addestramento point-in-time**: un modello usato a `decision_at` è addestrato solo su partite con
  risultato `available_at ≤ decision_at`; il set di addestramento è registrato nella lineage.
- Valutazione: log-loss, Brier, RPS, curve di calibrazione, confronto con il mercato senza margine.

### 3.3 ARBITRAGE ENGINE (priorità)
**Formule (invariate, verificate con property-based testing):**
`S = Σ 1/quota_i`; arbitraggio matematico se `S < 1`; margine teorico `1 − S`; ROI teorico
`1/S − 1`; puntata `s_i = T · (1/quota_i)/S` (stesso ritorno lordo su ogni esito).
Con commissioni si usa la quota effettiva della gamba e si ricalcola il profitto netto per ogni
esito (scenari di liquidazione); l'opportunità vale per il **minimo** profitto netto tra gli esiti.

**Equivalenza** (ADR-011): due quote sono combinabili solo se hanno la stessa classe di equivalenza
= `MarketSpec` (tipo, periodo, linea dal lato casa, squadra) + **ruleset di liquidazione** del
bookmaker per quel tipo di mercato (tempo regolamentare/supplementari/rigori, partita sospesa o
rinviata, gestione del push). Ruleset sconosciuto → l'opportunità non può essere VALIDATED.

**Commissioni e costi** (ADR-012): tabella `fee_schedule` per bookmaker e **tipo di operazione**
(BACK, LAY), base di calcolo (vincita netta per mercato, vincita lorda, puntata), aliquota, minimo,
periodo di validità, fonte e stato di verifica. Per gli exchange la commissione si applica alla
vincita netta sul mercato, non alla singola puntata. Le gambe LAY (banca su exchange) sono supportate
con responsabilità (liability) e commissione propria. Commissione sconosciuta → non VALIDATED.
**Arrotondamenti**: puntate arrotondate al passo del bookmaker (se noto, altrimenti a 0,01 unità) e
profitto ricalcolato dopo l'arrotondamento; minimo di puntata noto → controllo.

**Classificazione delle opportunità** (ADR-010), distinta dal ciclo di vita del segnale:

| Classe | Condizione |
|---|---|
| THEORETICAL_ARB | `S < 1` sulle migliori quote disponibili a `decision_at`; validazione non superata o non ancora eseguita |
| VALIDATED_ARB | Tutti i controlli bloccanti superati e nessun indizio di anomalia |
| SUSPICIOUS_ARB | Controlli bloccanti superati ma ≥ 1 indizio di anomalia (ROI oltre soglia, quota fuori consenso o riferimento sharp, unico bookmaker, salto recente di quota) |
| EXPIRED_ARB | Un'opportunità prima osservata non è più valida (quota cambiata/sospesa/obsoleta, calcio d'inizio, evento non giocabile) — stato terminale dell'istanza |

**Validazione**: dati essenziali, stesso evento (confidenza di identità), stato dell'evento,
equivalenza di mercato e ruleset, natura dei dati (politiche §2.5), freschezza alla fonte e della
copia, **allineamento temporale** tra le gambe (massima distanza tra gli `observed_at`), stima dello
scostamento d'orologio della fonte, disponibilità (sospensioni), completezza degli esiti su tutti i
risultati possibili, limiti noti (limiti ignoti = capacità "non nota", ADR-022), profitto netto dopo
commissioni, costi e arrotondamenti, plausibilità. Esiti di ogni controllo: PASS, WARN, FAIL, UNKNOWN.

**Linguaggio**: ogni opportunità mostra "teorico" e l'elenco dei **rischi residui** (variazione di
quota tra le giocate, rifiuto o limitazione della puntata, annullamento per errore palese,
differenze di regolamento, sospensione). Parole come "garantito", "sicuro", "certo" sono vietate
nei testi (verificato da test).

**Storico delle gambe**: ogni valutazione referenzia la **versione esatta** del fatto-quota di ogni
gamba; l'opportunità conserva la sequenza delle valutazioni nel tempo.

### 3.4 VALUE ENGINE (dopo lo Statistical Engine)
- Quota equa `1/p`, `EV = p·o − 1` sul limite inferiore dell'intervallo di `p`.
- Rimozione del margine (moltiplicativo, potenza, Shin) con metodo registrato.
- Tetto alla divergenza modello–mercato; `INSUFFICIENT_SAMPLE` propagato.
- Valutazione tramite CLV (§3.9) e calibrazione, mai solo ROI.

### 3.5 NEWS INTELLIGENCE (fase successiva)
Invariata nell'impostazione v0.1; ogni notizia ha `published_at` (= observed_at), `fetched_at`,
`available_at`; può causare revoche ma non modifica probabilità senza un modello dichiarato.

### 3.6 SIGNAL ENGINE
- Stati del ciclo di vita: **CANDIDATE, REJECTED, ACTIVE, UPDATED, REVOKED, EXPIRED**.
  Transizioni ammesse (tutte le altre vietate e rifiutate dal codice):

| Da | A | Condizione |
|---|---|---|
| — | CANDIDATE | Nuova opportunità valutata dalle regole di segnalazione |
| CANDIDATE | REJECTED | Non VALIDATED, SUSPICIOUS, politica di natura, soglie, qualità (motivo obbligatorio) |
| CANDIDATE | ACTIVE | VALIDATED e conforme alle regole |
| ACTIVE, UPDATED | UPDATED | Cambiano gambe, quote, puntate o metriche oltre isteresi |
| ACTIVE, UPDATED | REVOKED | Condizione di validità violata prima della scadenza |
| ACTIVE, UPDATED | EXPIRED | Scadenza raggiunta o evento non più giocabile |

  REJECTED, REVOKED ed EXPIRED sono terminali: una ricomparsa genera un nuovo CANDIDATE.
- **Versioni immutabili**: ogni transizione crea una `signal_version` con il contenuto completo
  (gambe, quote, versioni dei fatti, puntate teoriche, condizioni, scadenza, rischi, composizione,
  riferimento di lineage). Ogni versione è ricostruibile.
- Concorrenza: transizioni con controllo ottimistico di versione (compare-and-set).
- La **valutazione** (esiti) non è uno stato del ciclo di vita (ADR-014).

### 3.7 DASHBOARD
Pagine: Overview, Live Opportunities, Pre-Match Opportunities, Matches, Bookmakers, Historical
Signals, Performance, Settings, più **Data Lineage** (dettaglio input di un segnale o previsione).
Visualizza: classe dell'opportunità, composizione dei dati, rischi residui, versioni del segnale,
metriche separate (ROI teorico, persistenza, CLV, calibrazione). Banner fisso con dati non reali.

### 3.8 TELEGRAM / NOTIFIER
- **Outbox transazionale** (ADR-016): gli eventi sono scritti nella stessa transazione delle
  transizioni; ogni evento ha un `event_id` univoco.
- Consegna **at-least-once**, deduplicazione **best-effort**: Telegram `sendMessage` non è
  idempotente, quindi la consegna esatta una sola volta non è garantita né promessa.
- Stati di consegna: PENDING → SENDING (con lease) → SENT | RETRY_WAIT | FAILED | **UNCERTAIN**.
  UNCERTAIN = richiesta inviata senza risposta (timeout, crash): un nuovo invio può duplicare il
  messaggio, quindi segue una politica configurabile e il testo include il riferimento `event_id`
  per riconoscere i duplicati.
- Backoff esponenziale, rispetto di `retry_after`, numero massimo di tentativi, coda dei falliti.
- Si conservano `event_id`, `message_id` di Telegram e chat di destinazione (in forma hash nei log).

### 3.9 EVALUATION (nuovo modulo)
- **Esito per gamba**: per ogni gamba di un arbitraggio, esito della selezione (WIN, LOSS, PUSH,
  HALF_WIN, HALF_LOSS, VOID) calcolato dal risultato ufficiale e dal ruleset del bookmaker.
- **Esito dell'opportunità**: profitto teorico in unità se tutte le gambe fossero state giocate alle
  quote segnalate; confronto tra esito previsto e realizzato (scostamenti = rischio di regolamento).
- **Arbitraggio — metriche di persistenza e qualità**: durata, conferme successive, sopravvivenza a
  +30/+60/+120 s, evoluzione del margine, quota di SUSPICIOUS poi rivelatisi errori, latenza
  `observed_at → notifica`, contributo per bookmaker. Il CLV non si usa per l'arbitraggio.
- **Value — CLV** (definizione in [DATA_MODEL.md](DATA_MODEL.md) §7): quota del segnale, quote
  successive e **quota di chiusura** conservate; `CLV_fair = o_segnale · p_chiusura_equa − 1`
  (metrica principale) e `CLV_prezzo = o_segnale / o_chiusura − 1`. Senza chiusura valida il CLV è
  **non definito**, non zero.
- ROI teorico, CLV, calibrazione e qualità delle opportunità sono riportati **separatamente**.

---

## 4. Schema dati

Schema completo in [DATA_MODEL.md](DATA_MODEL.md). Variazioni principali rispetto alla v0.1:
colonne temporali e di provenienza standard su ogni fatto; `value_status`, `time_precision`,
`availability_basis`; ruleset e fee schedule versionati; classificazione e valutazioni delle
opportunità; versioni e transizioni dei segnali; esiti per gamba; closing line; lineage
(`decision`, `decision_input`); outbox con consegne; lock di ciclo; quote in `Decimal`.

## 5. Interfacce standard dei provider

Invariate nell'impostazione v0.1 (EventProvider, OddsProvider, ResultsProvider, …, `ProviderResult`
con stato). Aggiunte v0.2:
- ogni DTO dichiara `observed_at` (o `value_status=MISSING` per il timestamp), `time_precision`, `data_nature`;
- le quote dichiarano `side` (BACK/LAY), limiti con stato (`KNOWN`/`UNKNOWN`), stato di disponibilità;
- il provider restituisce l'impronta della richiesta e l'hash della risposta (idempotenza);
- un provider reale esiste nel registro solo con `approval_status = APPROVED` (ADR-006);
- suite di test di contratto comune, eseguita su risposte registrate.

## 6. Struttura del repository

Repository autonomo `Ak1lle/Arbitrage-Bet` (ADR-001). Struttura v0.1 mantenuta, con aggiunte:

```
migrations/                 Alembic (obbligatorio)
src/football_quant/
  core/        settings, clock, tempi (observed/fetched/available/decision), enum, decimal
  lineage/     decision, decision_input, composizione della natura
  repository/  query point-in-time (unico accesso ai fatti per i motori)
  providers/   contratto, registro con stato di approvazione, simulati
  ingestion/   pipeline, identità, quarantena, idempotenza
  markets/     MarketSpec, ruleset, equivalenza, liquidazione
  fees/        fee schedule per bookmaker e operazione
  arbitrage/   calcolo, rilevamento, classificazione, validazione
  signals/     ciclo di vita, versioni, transizioni
  evaluation/  esiti per gamba, persistenza, CLV
  notify/      outbox, consegna, Telegram
  stats/ value/ news/   (fasi successive)
  dashboard/  cli.py
tests/ unit/ property/ contract/ leakage/ integration/ postgres/ architecture/
```

## 7. Strategia di test

| Livello | Contenuto |
|---|---|
| Unit | formule, liquidazione, equivalenza, fee, transizioni |
| Property (hypothesis) | arbitraggio (ritorni uguali, segno di S, somma puntate, monotonia delle commissioni), `as_of` contro implementazione di riferimento, invarianti della matrice dei punteggi |
| Contract | stessa suite per ogni provider, su risposte registrate |
| **Leakage** | fatti futuri "avvelenati" (quote assurde, risultati falsi con `available_at > decision_at`): output identici con e senza veleno; lineage priva di input futuri |
| Integration | ciclo completo su SQLite **e** PostgreSQL; concorrenza di cicli; crash simulati dell'outbox |
| Architecture | i motori non importano modelli ORM dei fatti; nessun codice di esecuzione; nessun segreto |
| Language | i testi non contengono termini di certezza |

Nessun test è dichiarato superato se non eseguito; i report di CI sono l'unica evidenza.

## 8. Fonti dati

Vedi [DATA_SOURCES.md](DATA_SOURCES.md). Nessuna fonte reale è collegata; ogni integrazione richiede
approvazione preventiva (ADR-006). Prezzi e caratteristiche delle API esterne non sono verificati
direttamente e vanno ricontrollati prima della decisione.

## 9. Piano di sviluppo

Piano completo con dipendenze e criteri di accettazione in [PLAN.md](PLAN.md). Sequenza:
**F0** fondamenta → **F1** motore di arbitraggio 1X2 su dati simulati → **F2** segnali, outbox,
dashboard minima → **F3** dati reali in sola lettura (dopo approvazione) → **F4** Over/Under e BTTS
→ **F5** valutazione dell'arbitraggio → **F6** Statistical Engine → **F7** Value Engine e CLV →
**F8** News → **F9** produzione PostgreSQL → **F10** ML.

## 10. Decisioni

- Decisioni prese: [ADR.md](ADR.md) (ADR-001 … ADR-023).
- Criticità aperte: [OPEN_ISSUES.md](OPEN_ISSUES.md).

## 11. Divario tra prototipo (PR #1) e v0.2

| Area | Prototipo v0.1 | Richiesto v0.2 |
|---|---|---|
| Tempi | `source_updated_at`, `fetched_at` | + `available_at`, `decision_at`, `time_precision`, `availability_basis` |
| Point-in-time | Tabella corrente letta direttamente | Repository `as_of`; test con dati avvelenati |
| Lineage | Solo id della quota nelle gambe | `decision` + `decision_input` per ogni decisione |
| Natura | Precedenza "peggiore" (`Opportunity.data_nature`) | Composizione + politiche; `value_status` |
| Classificazione | VERIFIED / UNVERIFIED | THEORETICAL / VALIDATED / SUSPICIOUS / EXPIRED |
| Equivalenza | `MarketSpec` + profilo regolamento unico per bookmaker | Ruleset versionato per bookmaker e tipo di mercato |
| Commissioni | Un'aliquota sulla vincita per puntata | Fee schedule per operazione (BACK/LAY) e base (netto per mercato) |
| Gambe LAY | Assenti | Supportate |
| Numeri | float | Decimal |
| Segnali | ACTIVE/UPDATED/REVOKED/EXPIRED; storico istantanee | + CANDIDATE/REJECTED; versioni immutabili; transizioni formali con CAS |
| Valutazione | Assente | Esiti per gamba, persistenza, CLV (value) |
| Outbox | PENDING/SENT/DRY_RUN/FAILED, senza lease | Transazionale, lease, UNCERTAIN, at-least-once |
| Concorrenza | Nessun lock | Lock di ciclo, idempotenza dell'ingestione |
| Database | `create_all`, solo SQLite | Alembic, test su PostgreSQL |
| Mercati | Tutti attivi | 1X2 attivo; gli altri disattivati fino alla validazione (ADR-004) |

## 12. Modifiche rispetto alla v0.1

Elenco sintetico; dettagli nelle sezioni e negli ADR.
1. Modello temporale a quattro tempi, query point-in-time formali, lineage, test anti-leakage (§2.4).
2. Natura del dato come composizione con politiche; `value_status` separato (§2.5).
3. Arbitraggio: classificazione in 4 classi, equivalenza con ruleset, fee per operazione, gambe LAY,
   allineamento temporale, arrotondamenti, rischi residui, storico per gamba (§3.3).
4. Statistica: matrice unica e coerenza, massa residua, regolarizzazione, incertezza, limiti
   Dixon-Coles, xG reali/stimati, addestramento point-in-time (§3.2).
5. Segnali: CANDIDATE/REJECTED, transizioni formali, versioni immutabili, valutazione separata (§3.6, §3.9).
6. CLV formalizzato per il value; metriche di persistenza per l'arbitraggio (§3.9).
7. Outbox at-least-once con stato UNCERTAIN e identificativi conservati (§3.8).
8. Resilienza: lock, idempotenza, transazioni, Alembic, PostgreSQL in CI, dati senza orario (§2.4, DATA_MODEL §9).
9. Piano riordinato: arbitraggio 1X2 validato prima dei motori statistici (PLAN.md).
10. Decisioni formalizzate in ADR; criticità aperte elencate.
