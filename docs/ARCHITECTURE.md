# FOOTBALL QUANT — Architettura tecnica e piano di sviluppo

Versione: **0.2.3** · Data: 2026-12-05 · Sostituisce: v0.2.2

> v0.2.2 è un **allineamento documentale**: riporta nel testo le decisioni già accettate in
> [F1_PLAN.md](F1_PLAN.md) rev. 3 e negli ADR rev. 0.2.3–0.2.4 (ADR-022, 024, 028–032) e descrive il
> comportamento implementato in F1. Non introduce nuove decisioni architetturali (§12.1).
> v0.2.3 recepisce ADR-033 (`K_top` per ruleset), approvato dall'utente il 2026-12-05 (§3.3.6-bis, §12.0).

> Il sistema analizza, stima e segnala. **Non** piazza scommesse, **non** si collega a conti di
> gioco, **non** gestisce denaro. Ogni importo mostrato è espresso in **unità teoriche**.
> Un arbitraggio matematico non è mai presentato come opportunità operativamente garantita.

Documenti collegati (parte integrante della v0.2.1):

| Documento | Contenuto |
|---|---|
| [ADR.md](ADR.md) | Registro delle decisioni architetturali |
| [DATA_MODEL.md](DATA_MODEL.md) | Schema dati |
| [FLOWS.md](FLOWS.md) | Diagrammi dei flussi e macchine a stati |
| [PLAN.md](PLAN.md) | Piano di sviluppo, dipendenze, criteri di accettazione F0, F1 e consegna F2 |
| [TRACEABILITY.md](TRACEABILITY.md) | Matrice requisiti → moduli → test |
| [OPEN_ISSUES.md](OPEN_ISSUES.md) | Criticità aperte e decisioni proposte |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Confronto delle fonti reali (nessuna approvata) |

---

## 0. Stato del progetto e rapporto con il prototipo

- Esiste un **prototipo** del motore di arbitraggio (PR #1, branch `claude/football-quant-phase1`),
  costruito sulla v0.1 su dati simulati. Al 2026-12-04 i suoi 137 test sono stati eseguiti e superati,
  ma **verificano la semantica v0.1, non i requisiti v0.2/v0.2.1**.
- Il prototipo è trattato come *spike* (ADR-021); il suo codice potrà essere riusato solo dopo
  l'adeguamento e il superamento dei criteri di accettazione v0.2.1. Proposta (non decisa) sul
  destino della PR #1: ADR-026.
- **F0** (fondamenta) è implementata e approvata: report in [F0_REPORT.md](F0_REPORT.md).
- **F1** (arbitraggio 1X2 su dati simulati, piano [F1_PLAN.md](F1_PLAN.md) rev. 3) è implementata sul
  branch `claude/f1-arbitrage` ed è **in revisione**: report in [F1_REPORT.md](F1_REPORT.md). F2 non è
  iniziata.
- I test citati in questo documento come eseguiti sono quelli elencati nei report F0 e F1, con i
  relativi esiti di CI; gli altri restano pianificati. Gli esempi dell'Appendice A (A1–A4, A5 corretto
  come E5) sono riprodotti da `tests/unit/test_examples_f1.py`; l'Appendice B è verificata solo con un
  calcolo aritmetico a parte (Statistical Engine non iniziato).

---

## 1. Analisi dei requisiti

### 1.1 Requisiti funzionali

| # | Requisito | Modulo | Priorità |
|---|-----------|--------|----------|
| F1 | Raccogliere eventi, quote, risultati; in seguito statistiche, xG, formazioni, indisponibili, notizie | Data Engine, News | Alta (eventi, quote, risultati) |
| F2 | Rilevare, classificare e validare arbitraggi tra bookmaker europei, con gambe BACK e LAY | Arbitrage Engine | **Massima** |
| F3 | Generare, aggiornare, revocare, far scadere segnali; conservare candidati e respinti | Signal Engine | Massima |
| F4 | Valutare ogni segnale: esito per gamba ed esito complessivo, persistenza, CLV (value) | Evaluation | Alta |
| F5 | Stimare probabilità 1X2, Over/Under, BTTS con Poisson, Dixon-Coles, Elo | Statistical Engine | Media (dopo validazione arbitraggio) |
| F6 | Quota equa, EV, confronto con il mercato, value | Value Engine | Media |
| F7 | Dashboard web con composizione dei dati visibile | Dashboard | Alta |
| F8 | Notifiche Telegram con consegna tracciata | Notifier | Alta |

### 1.2 Requisiti non funzionali

| Regola | Traduzione tecnica |
|---|---|
| Non inventare dati | Ogni valore ha `value_status` ∈ {PRESENT, MISSING, UNAVAILABLE, NOT_APPLICABLE}; una stima è un dato `ESTIMATED` con metodo e input registrati (§2.5) |
| Fonte e timestamp | Quattro tempi distinti: `observed_at`, `fetched_at`, `available_at`, `decision_at` (§2.4) |
| Reale / simulato / stimato | `data_nature` per ogni fatto; i derivati portano la **composizione** degli input (§2.5) |
| Quote obsolete, API giù | Freschezza su `observed_at` e `fetched_at`; stato del provider registrato; nessun dato sostitutivo |
| Niente segnali con dati insufficienti | Validazione obbligatoria; esito REJECTED conservato con motivo |
| Probabilità ≠ certezza | Intervalli di incertezza; vincoli di linguaggio verificati da test; rischi residui sempre esposti |
| No leakage | Query point-in-time formali; lineage con integrità referenziale; test con dati futuri avvelenati |
| Registrare negativi e revocati | Candidati, respinti, revocati, scaduti e ogni versione sono conservati |
| Nessuna esecuzione | Nessun modulo di esecuzione né credenziali di conti; test di architettura |
| Nessuna API key nel codice | Segreti solo da ambiente; scansione nei test |
| Robustezza | Lock con lease, heartbeat e fencing token; idempotenza; transazioni; outbox transazionale; test su PostgreSQL |

### 1.3 Limiti reali

- **Arbitraggio**: le opportunità reali sono rare, brevi, spesso dovute a quote in ritardo o errate
  (annullabili dal bookmaker). Tra la prima e l'ultima giocata la quota può cambiare o la puntata
  può essere rifiutata o limitata. Regolamenti diversi possono rompere la copertura. Questi rischi
  residui sono parte di ogni segnale.
- **Value betting**: dipende dalla calibrazione; va dimostrato con CLV e calibrazione fuori campione.
- **Operatori**: per un utente in Italia sono giocabili solo i bookmaker con licenza ADM; la licenza
  è condizione necessaria, **non** garanzia di accesso o di accettazione delle puntate (§3.1, ADR-013).
  I bookmaker possono limitare o chiudere i conti di chi pratica arbitraggio.

---

## 2. Architettura

### 2.1 Vista a strati

```
      Dashboard (sola lettura)             Notifier (consuma outbox, F2)
                 │                                   │
┌────────────────┴───────────────────────────────────┴──────────────────┐
│ ORCHESTRAZIONE: lock di ciclo (lease + heartbeat + fencing token)      │
│ fase ingestione · fase decisione (decision_at fisso) · valutazione     │
└───┬───────────────┬────────────────┬────────────────┬─────────────────┘
    │               │                │                │
 DATA ENGINE    ARBITRAGE ENGINE  SIGNAL ENGINE   EVALUATION    (poi: STATISTICAL, VALUE, NEWS)
 ingestione,    equivalenza,      ciclo di vita,  esiti gamba,
 identità,      payoff BACK/LAY,  versioni,       persistenza,
 qualità        classificazione   transizioni     CLV (value)
    │               │                │                │
┌───┴───────────────┴────────────────┴────────────────┴─────────────────┐
│ REPOSITORY POINT-IN-TIME: as_of(T) su fatti append-only + lineage      │
│ registro dei fatti con integrità referenziale (fact_registry)          │
│            SQLite (sviluppo/test)  ·  PostgreSQL (CI e produzione)     │
└───▲────────────────────────────────────────────────────────────────────┘
    │ DTO con provenienza
 PROVIDER (plugin): simulati · reali solo dopo approvazione
```

Principi:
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
| Numeri | `Decimal` per quote, commissioni, puntate e profitti; float solo nei modelli statistici e nel solutore lineare, sempre seguito da rivalutazione in Decimal (ADR-023, ADR-024) |
| Calcolo | NumPy, SciPy (incluso un solutore di programmazione lineare), Pandas; scikit-learn in fase successiva |
| Test | pytest, hypothesis; PostgreSQL in CI (servizio o container) |
| Dashboard / notifiche | Streamlit; Telegram Bot API |

### 2.3 Flusso di un ciclo

Diagrammi completi in [FLOWS.md](FLOWS.md).

```
1. Acquisizione del lease di ciclo → fencing token; heartbeat periodico per tutta la durata
2. INGESTIONE: per ogni provider, transazione propria che verifica il fencing token
   fetch → validazione contratto → identità → fatti append-only con observed_at/fetched_at
   → commit: available_at = istante del commit
3. DECISIONE: decision_at = clock.now() fissato una sola volta; una transazione che verifica il token
   lettura con as_of(decision_at) → rilevamento → payoff → classificazione → validazione
   → transizioni dei segnali → lineage → eventi in outbox
4. Rilascio del lease
5. VALUTAZIONE (asincrona): esiti per gamba quando esiste un risultato ufficiale; persistenza; CLV
6. CONSEGNA (F2): il notifier consuma l'outbox (at-least-once, deduplicazione best-effort)
```

### 2.4 Modello temporale, point-in-time e lineage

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
  `availability_basis ∈ {RECORDED, ASSUMED}`. Un backtest dichiara quali ammette.
- Precisione temporale ridotta (`time_precision ∈ {EXACT, MINUTE, HOUR, DAY, UNKNOWN}`): un dato a
  precisione DAY è utilizzabile per decisioni solo con `decision_at ≥` fine del giorno UTC + ritardo
  di pubblicazione configurato; UNKNOWN solo per valutazioni ex post (ADR-020).
- Incoerenze temporali (`observed_at > fetched_at + tolleranza`) → flag `CLOCK_SKEW`, dato non
  utilizzabile per decisioni finché non chiarito.

**Lineage.** Ogni decisione registra una riga `decision` (tipo, `decision_at`, versione del codice,
hash della configurazione, impronta dell'ambiente, fencing token) e una riga `decision_input` per ogni
fatto utilizzato (id del fatto, ruolo, `available_at`, natura). L'insieme degli input è riassunto da
`inputs_hash`.

**Integrità referenziale della lineage** (ADR-025). Il riferimento polimorfico
`fact_table + fact_id` è sostituito da un **registro dei fatti**:
- ogni fatto, in qualsiasi tabella, ha prima una riga in `fact_registry(fact_uid, fact_table,
  available_at, data_nature)`; la tabella concreta usa `fact_uid` come chiave primaria con chiave
  esterna composta `(fact_uid, fact_table) → fact_registry` e un vincolo `CHECK (fact_table = '<nome>')`:
  un fatto non può esistere senza registro né essere registrato con la tabella sbagliata;
- `decision_input.fact_uid` è una **chiave esterna vera** verso `fact_registry`: un riferimento a un
  fatto inesistente è rifiutato dal database (SQLite con `PRAGMA foreign_keys=ON`, PostgreSQL sempre);
- `decision_input` copia `available_at` e `decision_at` con chiavi esterne composte
  (`(fact_uid, available_at) → fact_registry`, `(decision_id, decision_at) → decision`) e un vincolo di
  riga `CHECK (available_at <= decision_at)`: il divieto di input futuri è dichiarativo, non solo applicativo;
- trigger che vietano UPDATE e DELETE su `fact_registry`, tabelle di fatti e `decision_input`;
- un job di audit (eseguito in CI e periodicamente) verifica: nessun fatto concreto senza registro e
  viceversa, `inputs_hash` ricalcolato uguale a quello salvato, nessun input con `available_at > decision_at`.

**Livelli di riproducibilità** (ADR-025). La ricostruzione bit-identica non è promessa in generale:

| Livello | Si applica a | Garanzia | Condizioni |
|---|---|---|---|
| **R1 — esatta** | Funzioni deterministiche su Decimal: valutazione dei payoff dati le puntate salvate, classificazione, liquidazione, CLV | Output identico byte per byte nella serializzazione canonica | Stessa `code_version` e `config_version`; serializzazione canonica (JSON con chiavi ordinate, Decimal come stringa normalizzata) |
| **R2 — condizionata** | Calcoli in virgola mobile: modelli statistici, ottimizzazione, bootstrap, **solutore lineare** delle puntate | Bit-identica **solo** se l'impronta d'ambiente coincide; altrimenti riproduzione entro tolleranze dichiarate (es. 1e-9 relativo sulle probabilità) ed etichettata "riproduzione con tolleranza" | Seed registrato; versioni di Python e librerie (hash del lockfile); architettura CPU e libreria BLAS; numero di thread = 1; float serializzati in forma esadecimale esatta |

Per l'arbitraggio le puntate prodotte dal solutore (R2) sono **salvate**; la valutazione del profitto
a partire da quelle puntate è R1. La ricostruzione di una valutazione non richiede di rieseguire il solutore.

### 2.5 Natura del dato e stato del valore

`data_nature` **non è una scala**: REAL, SIMULATED ed ESTIMATED sono categorie con regole diverse.

| Natura | Significato | Obblighi |
|---|---|---|
| REAL | Proviene da una fonte esterna approvata | `source_id`, `ingestion_run_id` |
| SIMULATED | Generato dal simulatore | `simulation_run_id`, seed |
| ESTIMATED | Calcolato dal sistema a partire da altri dati | `estimation_decision_id` (lineage degli input) |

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
`{"REAL": 6, "ESTIMATED": 1}` più i riferimenti di lineage. Le regole d'uso sono **politiche**:
- P1: un segnale operativo richiede tutte le gambe e l'evento `REAL`.
- P2: SIMULATED e REAL non si combinano mai nella stessa decisione.
- P3: un output con input SIMULATED è etichettato simulato e notificato solo sul canale demo.
- P4: input ESTIMATED ammessi nei modelli statistici, con dichiarazione; non ammessi come quote di una gamba.

La dashboard mostra la composizione di ogni segnale, opportunità e previsione.

---

## 3. Moduli

### 3.1 DATA ENGINE
- Ingestione per provider in transazione propria (con verifica del fencing token); idempotenza su
  (fonte, impronta della richiesta, hash della risposta); fatti append-only con provenienza completa;
  quarantena per dati non identificabili o non normalizzabili.
- Identità: registro di riferimento autorevole; alias con metodo, confidenza e periodo di validità;
  nessuna creazione implicita di squadre o competizioni.
- Eventi: stato (fase, punteggio, minuto) come fatti nel tempo. Rinvii e cambi di orario sono nuove
  versioni dell'evento, non nuovi eventi.
- Provider: stato (OK, DEGRADED, DOWN, RATE_LIMITED, ERROR) registrato per ogni chiamata; se un
  provider è giù le sue quote invecchiano e diventano obsolete, non vengono sostituite.

**Bookmaker: tre dimensioni separate** (ADR-013):

| Dimensione | Valori | Chi la stabilisce | Effetto nel motore |
|---|---|---|---|
| **Stato della licenza ADM** (`bookmaker_license`, versionata) | VERIFIED_ACTIVE, VERIFIED_INACTIVE, NOT_LICENSED, UNVERIFIED; con numero di concessione, data e fonte della verifica | Verifica manuale sull'elenco ufficiale ADM | Requisito necessario per il ruolo PLAYABLE; nient'altro |
| **Ruolo nel motore** (`bookmaker_role`, versionato) | PLAYABLE, REFERENCE, DISABLED | Configurazione dell'utente | Solo PLAYABLE può essere gamba di un'opportunità VALIDATED; REFERENCE serve a consenso e plausibilità. PLAYABLE ammesso solo con licenza VERIFIED_ACTIVE |
| **Disponibilità operativa e limitazioni note** (`bookmaker_operational_note`, versionata) | UNKNOWN (default), NO_KNOWN_LIMITATION, LIMITED, UNAVAILABLE; più note su mercati o importi | **Solo dichiarazione manuale dell'utente** (`source = USER_DECLARED`); il sistema non accede a conti | UNKNOWN → rischio residuo "accessibilità non verificata" esposto; LIMITED → controllo WARN; UNAVAILABLE → bookmaker escluso dalle gambe |

Nessun testo del sistema presenta la licenza come garanzia di accesso, di accettazione delle puntate
o di assenza di limiti (verificato dal test di linguaggio).

### 3.2 STATISTICAL ENGINE (dopo la validazione dell'arbitraggio)
- **Una sola distribuzione congiunta dei punteggi** per (partita, modello, `decision_at`): tutti i
  mercati (1X2, Over/Under, BTTS) derivano da essa (ADR-019).
- **Massa residua: nessuna massa persa, inventata o assegnata arbitrariamente.** Formule complete ed
  esempio in **Appendice B**. In sintesi:
  - la griglia `0..G × 0..G` è calcolata cella per cella; la massa fuori griglia è divisa in tre
    regioni disgiunte con massa calcolata **esattamente** dalle marginali: `T_H` (casa > G, ospite ≤ G),
    `T_A` (casa ≤ G, ospite > G), `T_HA` (entrambe > G); `tail_mass = m_H + m_A + m_HA`;
  - ogni mercato assegna ciascuna regione all'esito che essa determina **logicamente**: `T_H` è
    vittoria casa, `T_A` vittoria ospite; con linee `≤ G + 0,5` tutta la coda è Over; BTTS si
    decompone con le marginali;
  - l'unica massa non attribuibile è `m_HA` (ordine tra due punteggi > G): resta esplicita come
    `unresolved_mass` e le probabilità 1X2 sono riportate come intervalli `[p, p + m_HA]`; G è scelto
    in modo che `m_HA ≤ ε_u` (proposta 1e-12) e `G ≥` linea massima richiesta;
  - nessuna rinormalizzazione: la somma di ogni mercato, inclusa `unresolved_mass`, è 1 entro la
    tolleranza numerica (1e-12).
- Invarianti (sostituiscono quelli della v0.2):
  `Σ_griglia + tail_mass = 1`; `P(1) + P(X) + P(2) + unresolved_mass = 1`;
  `P(Over L) + P(Under L) = 1` (linee .5) e `+ P(push) = 1` (linee intere) per `L ≤ G + 0,5`;
  `P(BTTS sì) + P(BTTS no) = 1`; `P(BTTS no) = P(H=0) + P(A=0) − P(0,0)`; marginali di Dixon-Coles
  uguali a quelle di Poisson; aumentare G non cambia nessuna probabilità oltre 1e-12.
- **Condizione di validità**: la decomposizione esatta della coda richiede che fuori da un blocco
  finito di punteggi bassi la distribuzione congiunta sia il prodotto delle marginali (vero per
  Poisson indipendente e per Dixon-Coles con G ≥ 1, perché τ agisce solo sulle celle con punteggi ≤ 1).
  Un modello che non soddisfa questa condizione deve fornire la propria decomposizione della coda,
  altrimenti non è ammesso.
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
  parametrico, propagata ai mercati per campionamento → intervalli. Ogni campione usa la stessa
  decomposizione della coda.
- **xG**: `xg_nature ∈ {REAL, ESTIMATED}`, o assente. Ogni variante di modello dichiara quali nature
  accetta; mai mescolate in silenzio.
- **Addestramento point-in-time**: un modello usato a `decision_at` è addestrato solo su partite con
  risultato `available_at ≤ decision_at`; il set di addestramento è registrato nella lineage.
- Riproducibilità: livello R2 (§2.4).
- Valutazione: log-loss, Brier, RPS, curve di calibrazione, confronto con il mercato senza margine.

### 3.3 ARBITRAGE ENGINE (priorità)

Formule complete ed esempi calcolati a mano in **Appendice A** (ADR-024).

**3.3.1 Scenari e copertura.** Per ogni evento e famiglia di mercato si definisce un insieme di
scenari di liquidazione:
- `Ω_main`: **partizione** degli esiti regolari (per 1X2 tempo regolamentare: {1, X, 2}; per mercati
  con linee: classi di punteggio dalla griglia di liquidazione, F4);
- `Ω_irr`: scenari irregolari previsti dai ruleset (partita abbandonata, rinviata oltre il termine).

La **copertura è completa** solo se: (a) `Ω_main` è una partizione (verificato da property test sul
generatore di scenari); (b) per ogni gamba e ogni scenario il ruleset definisce l'esito della
selezione (WIN, LOSS, VOID, HALF_WIN, HALF_LOSS); (c) il profitto netto minimo su `Ω_main` è > 0;
(d) in ogni scenario di `Ω_irr` il profitto netto è ≥ 0. Un esito non definito in un qualsiasi
scenario produce `COVERAGE = UNKNOWN` (controllo bloccante).

**3.3.2 Motore semplificato (solo BACK).** Si applica **solo** se tutte le gambe sono BACK, coprono
esiti di `Ω_main` mutuamente esclusivi ed esaustivi (una gamba per esito), nessuna gamba ha esiti
parziali (push, mezze vincite) e ogni commissione è per singola puntata, oppure è sulla vincita netta
di mercato con una sola gamba per mercato dell'exchange. Formule originali, invariate:

```
S = Σ 1/o_i          arbitraggio lordo  ⇔  S < 1
margine lordo = 1 − S        ROI lordo = 1/S − 1        s_i = T · (1/o_i) / S
```

Con commissione `c_i` sulla vincita: `o'_i = 1 + (o_i − 1)(1 − c_i)`, `S_net = Σ 1/o'_i`.
In ogni altro caso si usa il motore generale. Il motore semplificato è un caso particolare del
generale: i due coincidono **esattamente** dove entrambi si applicano (property test P2).

*Implementazione F1* (`arbitrage/simple.py`, ADR-030): il motore semplificato accetta solo tre BACK su
H, D, A distinti con esiti WIN/LOSS e commissioni `NONE`, `WINNINGS_PER_BET` o `NET_MARKET_WINNINGS`
con una sola gamba per gruppo; fuori da queste condizioni solleva un errore (nessun risultato
parziale). Nella fase decisionale il **lordo** della struttura S-A è calcolato in forma chiusa
(`t*_lordo = T (1/S − 1)`, razionali esatti); il lordo di S-B e **ogni netto** sono calcolati dal
motore generale (§3.3.3).

**3.3.3 Motore generale (matrice dei payoff BACK/LAY).** Per ogni gamba `j` con quota `o_j` e
puntata `s_j ≥ 0` (per una LAY, `s_j` è la puntata del giocatore accettata):

| Esito della selezione nello scenario ω | Payoff BACK `π_j(ω)` | Payoff LAY `π_j(ω)` |
|---|---|---|
| WIN | `s_j (o_j − 1)` | `−s_j (o_j − 1) = −L_j` |
| LOSS | `−s_j` | `+s_j` |
| VOID | 0 | 0 |
| HALF_WIN | `s_j (o_j − 1) / 2` | `−L_j / 2` |
| HALF_LOSS | `−s_j / 2` | `+s_j / 2` |

- **Liability** di una gamba LAY: `L_j = s_j (o_j − 1)`.
- **Capitale impegnato** (unità teoriche): `K = Σ_BACK s_j + Σ_LAY L_j`.
- **Commissioni** secondo la `fee_schedule` valida per bookmaker, operazione (BACK/LAY) e periodo:
  - base `WINNINGS_PER_BET`: `fee_j(ω) = c_j · max(0, π_j(ω))`;
  - base `NET_MARKET_WINNINGS` (exchange): per ogni gruppo `g` = (exchange, mercato),
    `fee_g(ω) = c_g · max(0, Σ_{j∈g} π_j(ω))`; le aliquote possono essere diverse per BACK e LAY
    solo se la fee schedule della fonte lo prevede, e allora la base va definita nella fee schedule;
  - fee sconosciuta → controllo `FEES = UNKNOWN` (bloccante).
- **Profitto netto per scenario**: `P(ω) = Σ_j π_j(ω) − Σ fee(ω) − costi fissi noti`.
- **Profitto minimo**: `P_min = min_{ω ∈ Ω_main} P(ω)`; **ROI netto** = `P_min / K`.
- Base `STAKE`: `fee_j = c_j · s_j`, con regola obbligatoria `stake_fee_on_void` (CHARGED/REFUNDED)
  negli scenari VOID; `NONE`: nessuna commissione. `min_fee > 0` non è lineare: è ignorata dal
  solutore e applicata nel ricalcolo esatto (flag `MIN_FEE_APPLIED` se cambia il risultato).
- **Puntate ottime**: programma lineare `max t` con `P(ω) ≥ t ∀ω ∈ Ω_main`,
  `fee ≥ c·(somma dei payoff della base)`, `fee ≥ 0`, `K = T`, `s ≥ 0` (formulazione primale e duale
  in F1_PLAN §1.6–1.7). **Solutore interno in razionali esatti** (`fractions.Fraction`, ADR-028):
  simplesso a due fasi con regola di Bland, secondo stadio a `t = t*` fissato che massimizza
  `Σ_{Ω_main} N(ω)`, limite di 500 pivot, **certificato primale-duale** verificato in razionali esatti
  per ogni soluzione. Nessun float nei moduli del motore (test di architettura); le decisioni F1 sono
  quindi **R1**. INFEASIBLE, UNBOUNDED, ITERATION_LIMIT o certificato non verificato ⇒
  `SOLVER = UNKNOWN` ⇒ nessuna nuova opportunità (un'istanza aperta riceve THEORETICAL /
  `CHECK_UNKNOWN`). Una gamba con puntata ottima nulla ⇒ struttura non realizzata ⇒ nessuna
  opportunità.
- Le puntate continue sono arrotondate (§3.3.4) e **tutti i profitti vengono ricalcolati in
  razionali esatti** sulle puntate arrotondate; si salvano in Decimal canonico solo i valori
  ricalcolati.
- **Profitto lordo** = stesso calcolo con commissioni e costi a zero e puntate non arrotondate
  (per il motore semplificato coincide con `S < 1`).
- Una LAY da sola nel proprio mercato dell'exchange equivale a una BACK sull'esito complementare con
  quota `o/(o−1)` e commissione sulla vincita: identità verificata da property test (esempio A3).

**3.3.4 Arrotondamenti e capitale massimo** (F1_PLAN §1.9, ADR-022, ADR-024, ADR-029).
Passo `δ_j` e minimo `m_j` di ogni gamba sono letti da `bookmaker_capacity` (valore, denominazione,
stato e fonte), point-in-time a `decision_at`. **Nessun default numerico**:
- passo UNKNOWN ⇒ nessun arrotondamento; `ROUNDING = UNKNOWN` e `NET_PROFIT = UNKNOWN`;
- minimo UNKNOWN ⇒ arrotondamento sul passo noto senza filtro di minimo; `MIN_STAKE = UNKNOWN`;
- in entrambi i casi la classe è al massimo THEORETICAL, mai VALIDATED né SUSPICIOUS.

Procedura, interamente in razionali esatti:
1. candidati `C = Π_j {⌊s*_j/δ_j⌋ δ_j, ⌈s*_j/δ_j⌉ δ_j}` senza duplicati (`|C| ≤ 2³ = 8` con S-A/S-B;
   guardia `ROUNDING = UNKNOWN` oltre 6 gambe, irraggiungibile in F1);
2. capitale esatto `K̂ = Σ_BACK ŝ_j + Σ_LAY ŝ_j (o_j − 1)`;
3. esclusioni registrate: `K̂ > T` ⇒ `CAPITAL_EXCEEDED`; `ŝ_j = 0` ⇒ `STRUCTURE_NOT_REALIZED`;
   `0 < ŝ_j < m_j` (minimo noto) ⇒ `BELOW_MIN_STAKE`;
4. profitto `N̂(ω)` ricalcolato in ogni scenario (MAIN e IRREGULAR), `P̂_min` su `Ω_main`;
5. scelta: `P̂_min` massimo; a parità `K̂` minore, poi ordine lessicografico delle puntate;
6. nessun candidato ammissibile ⇒ `NET_PROFIT = FAIL` (e `MIN_STAKE` / `CAPITAL = FAIL` secondo la causa).

Il candidato "tutto per difetto" ha sempre `K̂ ≤ T`; ogni valore salvato ha `K̂ ≤ T` (verificato
anche dal vincolo CHECK `capital_units <= total_stake_target`); `T = 100` non viene mai modificato.
Sono salvati tutti i candidati con `K̂`, `P̂_min` e motivo di esclusione. `net_positive ⇔ P̂_min > 0`.
Mai un profitto calcolato su puntate non arrotondate viene presentato come netto. Limite dichiarato:
`C` è l'intorno a reticolo dell'ottimo continuo, non la griglia intera (effetto solo conservativo).

**3.3.5 Classificazione lordo/netto** (ADR-010, revisionato). Quattro grandezze distinte:

| Grandezza | Definizione |
|---|---|
| Arbitraggio **lordo** (`gross_positive`) | Profitto minimo > 0 con quote grezze, senza commissioni, costi e arrotondamenti (all-BACK: `S < 1`) |
| Profitto **netto** (`net_positive`) | `P̂_min > 0` dopo commissioni, costi e arrotondamenti (§3.3.3–3.3.4); `NULL` se non calcolabile (es. passo UNKNOWN) |
| Controlli bloccanti | Tutti PASS (elenco §3.3.6; `NET_PROFIT` è uno di essi) |
| Indizi di anomalia | ≥ 1 flag di sospetto |

Tabella di decisione, valutata **in quest'ordine**:

| # | Condizione | Classe | `class_reason` |
|---|---|---|---|
| 1 | Istanza già aperta e (non più lordo, oppure gamba sospesa/chiusa/oltre l'età di scadenza, oppure evento non più giocabile) | **EXPIRED_ARB** (terminale) | `GROSS_GONE`, `LEG_UNAVAILABLE`, `STALE`, `KICKOFF`, `EVENT_STATE` |
| 2 | Non lordo e nessuna istanza aperta | nessuna opportunità (nulla registrato) | — |
| 3 | Lordo ma `net_positive` falso | **THEORETICAL_ARB** | `NET_NOT_POSITIVE` |
| 4 | Lordo, netto positivo, almeno un controllo bloccante FAIL o UNKNOWN | **THEORETICAL_ARB** | `CHECK_FAILED` / `CHECK_UNKNOWN` |
| 5 | Lordo, netto positivo, tutti i controlli PASS, ≥ 1 indizio di anomalia | **SUSPICIOUS_ARB** | `SUSPICION_FLAGS` |
| 6 | Lordo, netto positivo, tutti i controlli PASS, nessun indizio | **VALIDATED_ARB** | `ALL_CHECKS_PASSED` |

Conseguenza esplicita: **margine lordo positivo con profitto netto minimo ≤ 0 non può essere
VALIDATED né SUSPICIOUS** (esempio A2). La soglia minima di ROI netto per notificare è una regola del
Signal Engine (CANDIDATE → REJECTED, motivo `BELOW_THRESHOLD`), non una classe.

**3.3.6 Controlli** (implementati in `arbitrage/evaluate.py`, nome → esito PASS/WARN/FAIL/UNKNOWN):
`IDENTITY`, `EVENT_STATE`, `RULESET` (identità stretta, ADR-011), `COVERAGE` (§3.3.1), `IRREGULAR`
(profitto ≥ 0 negli scenari irregolari), `FEES`, `NATURE` (politiche §2.5), `FRESHNESS` (età alla
fonte e della copia), `ALIGNMENT` (massima distanza tra gli `observed_at` delle gambe), `CLOCK_SKEW`,
`AVAILABILITY` (nessuna gamba sospesa), `ROLE` (PLAYABLE), `LICENSE_REGIME` (ADR-013),
`OPERATIONAL` (disponibilità dichiarata), `SOLVER`, `ROUNDING`, `CAPITAL`, `LIQUIDITY`, `LIMIT`,
`MIN_STAKE`, `NET_PROFIT`. Un controllo assente vale UNKNOWN.
- FAIL e UNKNOWN sono sempre bloccanti.
- WARN è ammesso (non bloccante) solo per `LIQUIDITY` e `LIMIT` (valore non noto, ADR-022) e per
  `OPERATIONAL` (disponibilità UNKNOWN o LIMITED). Ogni altro WARN è bloccante.
- Passo e minimo ignoti **non** sono WARN: sono UNKNOWN bloccanti (§3.3.4).

**Indizi di anomalia** (soglie in `config_version`, marcate `UNCALIBRATED_HYPOTHESIS`, ADR-031):
`NET_ROI_ABOVE_THRESHOLD` (ROI netto > 5%), `ODDS_OUT_OF_CONSENSUS` (oltre il 20% dalla mediana di
≥ 3 bookmaker), `SINGLE_OUTLIER_ADVANTAGE` (vantaggio da un solo bookmaker fuori consenso),
`ODDS_JUMP` (salto > 15% in 10 minuti).

**3.3.6-bis Pool e combinazioni** (F1_PLAN M9, `arbitrage/pool.py`). Prima di formare le
combinazioni si escludono: bookmaker non PLAYABLE o UNAVAILABLE, natura diversa da SIMULATED, LAY su
bookmaker non exchange, mercati disabilitati, eventi non pre-partita (le istanze aperte sono
rivalutate a parte). Le combinazioni con ruleset **completi e diversi** non sono formate; un ruleset
assente o incompleto non è escluso a monte e produce `RULESET = UNKNOWN`. **Pool per ruleset**
(ADR-033): un pool distinto per ogni ruleset completo dell'evento, con le quote di quel ruleset e quelle
con ruleset assente o incompleto (un solo pool se nessun ruleset è completo); le combinazioni si
formano solo dentro un pool e una combinazione presente in più pool è valutata una volta. In ogni pool,
per ogni (selezione, lato), si tengono le migliori `K_top = 3` quote ordinate per **quota effettiva**
(BACK `1 + (o − 1)(1 − c)`, più alta è migliore; LAY `1 + (o − 1)/(1 − c)`, più bassa è migliore;
quota nominale se la commissione è ignota o non è sulla vincita), pareggi per (codice bookmaker,
`fact_uid`). La quota effettiva serve **solo all'ordinamento**: payoff e profitto netto sono sempre
calcolati dalla quota nominale e dalla fee schedule (§3.3.3). Il numero di quote escluse da `K_top`
è salvato in `candidates_excluded_by_k_top` (conteggio del pool che ha prodotto la combinazione).
Con ruleset unico il risultato coincide con la regola precedente (K_top sull'intero pool). Strutture ammesse: solo S-A e S-B (ADR-030); ogni altra
è rifiutata con errore esplicito.

**3.3.7 Linguaggio e rischi residui**: ogni opportunità mostra "teorico" e l'elenco dei rischi
residui (variazione di quota tra le giocate, rifiuto o limitazione della puntata, annullamento per
errore palese, differenze di regolamento, sospensione, accessibilità del bookmaker non verificata).
Parole come "garantito", "sicuro", "certo" sono vietate nei testi (verificato da test).

**3.3.8 Storico delle gambe**: ogni valutazione salva per ogni gamba il `fact_uid` della **versione
esatta** della quota, lato, quota nominale, puntata continua e arrotondata, liability, fee schedule,
ruleset e stato di passo e minimo; l'opportunità conserva la sequenza delle valutazioni nel tempo.

**3.3.9 Fase decisionale F1** (`arbitrage/phase.py`, ADR-032). Una sola transazione sotto lease con
fencing: lettura point-in-time a `decision_at` (quote, stato dell'evento, configurazione dei
bookmaker), formazione delle combinazioni, rivalutazione delle istanze aperte, valutazione e
persistenza. Ogni valutazione è una `decision` R1 con input `LEG_i`, `EVENT_STATE`, `CONS_j`
(consenso), `JUMP_j` (riferimenti per il salto) e la `config_version` (soglie, configurazione dei
bookmaker, `unit_value`). Il budget di 10 s è controllato tra una combinazione e l'altra; se superato
⇒ rollback dell'intera fase, nessuna valutazione salvata, ciclo FAILED `DECISION_BUDGET_EXCEEDED`.
Contesto sempre `SIMULATION`, `real_world_eligible = false`; nessun segnale, evento di outbox o
notifica in F1.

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
| — | CANDIDATE | Nuova opportunità (qualsiasi classe tranne EXPIRED) valutata dalle regole di segnalazione |
| CANDIDATE | REJECTED | Classe diversa da VALIDATED, politica di natura, soglia di ROI netto, qualità (motivo obbligatorio) |
| CANDIDATE | ACTIVE | Classe VALIDATED e conforme alle regole |
| ACTIVE, UPDATED | UPDATED | Cambiano gambe, quote, puntate o metriche oltre isteresi, restando VALIDATED |
| ACTIVE, UPDATED | REVOKED | L'opportunità non è più VALIDATED (diventa THEORETICAL o SUSPICIOUS) prima della scadenza |
| ACTIVE, UPDATED | EXPIRED | Opportunità EXPIRED_ARB, scadenza del segnale o evento non più giocabile |

  REJECTED, REVOKED ed EXPIRED sono terminali: una ricomparsa genera un nuovo CANDIDATE.
- **Versioni immutabili**: ogni transizione crea una `signal_version` con il contenuto completo
  (gambe, `fact_uid` delle quote, puntate, liability, condizioni, scadenza, rischi, composizione,
  riferimento di lineage). Ricostruzione al livello R1.
- Concorrenza: transizioni con compare-and-set sulla versione del segnale e verifica del fencing token.
- La **valutazione** (esiti) non è uno stato del ciclo di vita (ADR-014).

### 3.7 DASHBOARD
Pagine: Overview, Live Opportunities, Pre-Match Opportunities, Matches, Bookmakers, Historical
Signals, Performance, Settings, più **Data Lineage**. Visualizza: classe e `class_reason`, profitto
lordo e netto separati, composizione dei dati, rischi residui, le tre dimensioni del bookmaker
(licenza, ruolo, disponibilità dichiarata), versioni del segnale, metriche separate (ROI teorico,
persistenza, CLV, calibrazione). Banner fisso con dati non reali.

### 3.8 TELEGRAM / NOTIFIER
Confine di fase (ADR-016): **F0** realizza solo lo schema dell'outbox, la scrittura transazionale e
gli identificativi; **F2** realizza il Notifier completo.

- **Outbox transazionale** (F0): gli eventi sono scritti nella stessa transazione delle transizioni;
  `event_id` UUID univoco; chiave di idempotenza `UNIQUE(signal_version_id, event_type, channel)`.
- Consegna **at-least-once**, deduplicazione **best-effort** (F2): Telegram `sendMessage` non è
  idempotente, quindi la consegna esatta una sola volta non è garantita né promessa.
- Stati di consegna (F2): PENDING → SENDING (con lease) → SENT | RETRY_WAIT | FAILED | **UNCERTAIN**.
  UNCERTAIN = richiesta inviata senza esito noto (timeout, crash, lease scaduto durante l'invio).
- **Default proposto per UNCERTAIN** (ADR-027, da approvare): **nessun reinvio automatico**; il caso
  resta in coda di riconciliazione manuale con tre azioni registrate (confermato consegnato → SENT;
  non consegnato, reinvia → PENDING; abbandona → FAILED). Un reinvio automatico potrà essere reso
  configurabile in futuro. Il testo dei messaggi include un riferimento breve all'`event_id` per
  riconoscere i duplicati.
- Backoff esponenziale, rispetto di `retry_after`, numero massimo di tentativi.
- Si conservano `event_id`, `message_id` di Telegram, chat di destinazione (in forma hash nei log) e
  ogni tentativo.

### 3.9 EVALUATION
- **Esito per gamba**: esito della selezione (WIN, LOSS, PUSH, HALF_WIN, HALF_LOSS, VOID) dal
  risultato ufficiale e dal ruleset del bookmaker; payoff della gamba (BACK o LAY) secondo la
  tabella §3.3.3.
- **Esito dell'opportunità**: profitto teorico netto in unità se tutte le gambe fossero state giocate
  alle quote e puntate segnalate, con le commissioni dello scenario realizzato; confronto con il
  profitto previsto per quello scenario (scostamenti = rischio di regolamento).
- **Arbitraggio — persistenza e qualità**: durata, conferme successive, sopravvivenza a +30/+60/+120 s,
  evoluzione del margine lordo e netto, quota di SUSPICIOUS poi rivelatisi errori, latenza
  `observed_at → notifica`, contributo per bookmaker. Il CLV non si usa per l'arbitraggio.
- **Value — CLV** (definizione in [DATA_MODEL.md](DATA_MODEL.md) §7): quota del segnale, quote
  successive e quota di chiusura conservate; `CLV_fair = o_segnale · p_chiusura_equa − 1` (metrica
  principale) e `CLV_prezzo = o_segnale / o_chiusura − 1`. Senza chiusura valida il CLV è
  **non definito**, non zero.
- ROI teorico, CLV, calibrazione e qualità delle opportunità sono riportati **separatamente**.

---

## 4. Schema dati

Schema completo in [DATA_MODEL.md](DATA_MODEL.md). Novità v0.2.1: `fact_registry` e chiavi esterne
reali per la lineage; vincolo dichiarativo contro input futuri; `env_fingerprint` e livelli di
riproducibilità; tre tabelle separate per licenza, ruolo e disponibilità del bookmaker; colonne
lordo/netto, motore, liability e `class_reason` nelle valutazioni di arbitraggio; lease con heartbeat
e fencing token; `unresolved_mass` e regioni della coda nelle previsioni; riconciliazione manuale
delle consegne UNCERTAIN.

## 5. Interfacce standard dei provider

Invariate nell'impostazione v0.1 (EventProvider, OddsProvider, ResultsProvider, …, `ProviderResult`
con stato). Requisiti:
- ogni DTO dichiara `observed_at` (o `value_status=MISSING` per il timestamp), `time_precision`, `data_nature`;
- le quote dichiarano `side` (BACK/LAY), limiti con stato (`KNOWN`/`UNKNOWN`), stato di disponibilità;
- il provider restituisce l'impronta della richiesta e l'hash della risposta (idempotenza);
- un provider reale esiste nel registro solo con `approval_status = APPROVED` (ADR-006);
  **in questa revisione nessuna fonte reale è approvata**;
- suite di test di contratto comune, eseguita su risposte registrate.

## 6. Struttura del repository

Repository autonomo `Ak1lle/Arbitrage-Bet` (ADR-001). Struttura (F0 e F1 implementati; le altre cartelle sono previste):

```
migrations/                 Alembic (obbligatorio)
src/football_quant/
  core/        settings, clock, tempi, enum, decimal, serializzazione canonica, impronta d'ambiente
  lineage/     fact_registry, decision, decision_input, composizione, audit di integrità
  repository/  query point-in-time (unico accesso ai fatti per i motori)
  orchestration/ lease di ciclo, heartbeat, fencing
  providers/   contratto, registro con stato di approvazione, simulati
  ingestion/   pipeline, identità, quarantena, idempotenza
  markets/     MarketSpec, ruleset, scenari di liquidazione, equivalenza
  fees/        fee schedule per bookmaker, operazione e base
  arbitrage/   simple, lp (simplesso esatto + certificato), general, structures, rounding, capacity,
               pool (K_top), evaluate (controlli, classificazione), opportunities, phase, rebuild (R1), profile
  signals/     ciclo di vita, versioni, transizioni
  evaluation/  esiti per gamba, persistenza, CLV
  notify/      outbox (F0), consegna e Telegram (F2)
  stats/ value/ news/   (fasi successive)
  dashboard/  cli.py
tests/ unit/ property/ scenario/ contract/ leakage/ integration/ postgres/ architecture/
```

## 7. Strategia di test

| Livello | Contenuto |
|---|---|
| Unit | formule, payoff BACK/LAY, liquidazione, equivalenza, fee, transizioni |
| Property (hypothesis) | motore semplificato (ritorni uguali, segno di S, somma puntate), equivalenza semplificato ↔ generale, LAY ↔ BACK complementare, netto ≤ lordo, monotonia rispetto a commissioni e quote, invarianza all'ordine delle gambe, partizione degli scenari, `as_of` contro riferimento, invarianti della matrice dei punteggi e della coda |
| Esempi a mano | Appendice A (A1–A4; A5 come E5) ed esempi E1–E11, E7u di F1_PLAN §2 riprodotti esattamente in razionali (F1); Appendice B in F6 |
| Scenario | tabella di classificazione, casi limite (obsolete, sospese, skew, limiti, arrotondamenti) |
| Contract | stessa suite per ogni provider, su risposte registrate |
| **Leakage** | fatti futuri "avvelenati": output identici con e senza veleno; nessun input futuro accettato dal database |
| Integrità | riferimenti orfani, tabella sbagliata, input futuro, UPDATE/DELETE su fatti: rifiutati dal database; audit a zero anomalie |
| Concorrenza e crash | lease, heartbeat, scadenza, fencing di processi "zombie", recupero dopo crash, su SQLite **e** PostgreSQL |
| Integration | ciclo completo su SQLite e PostgreSQL; outbox transazionale (F0); valutazioni identiche byte per byte tra backend e versioni di Python, ricostruzione R1 (F1); consegna con crash simulati (F2) |
| Performance | fase decisionale F1 sul carico di riferimento M15: massimo ≤ 10 s; budget forzato a 0 ⇒ nessuna riga |
| Architecture | i motori non importano modelli ORM dei fatti; nessun codice di esecuzione; nessun segreto |
| Language | nessun termine di certezza; nessuna licenza presentata come garanzia |

Nessun test è dichiarato superato se non eseguito; i report di CI sono l'unica evidenza.

## 8. Fonti dati

Vedi [DATA_SOURCES.md](DATA_SOURCES.md). Nessuna fonte reale è collegata né approvata in questa
revisione; ogni integrazione richiede approvazione preventiva (ADR-006). Prezzi e caratteristiche
delle API esterne non sono verificati direttamente.

## 9. Piano di sviluppo

Piano completo con dipendenze e criteri di accettazione in [PLAN.md](PLAN.md). Sequenza:
**F0** fondamenta → **F1** motore di arbitraggio 1X2 su dati simulati → **F2** segnali, Notifier
completo, dashboard minima → **F3** dati reali in sola lettura (dopo approvazione) → **F4**
Over/Under e BTTS → **F5** valutazione dell'arbitraggio → **F6** Statistical Engine → **F7** Value
Engine e CLV → **F8** News → **F9** produzione PostgreSQL → **F10** ML.

## 10. Decisioni

- Registro: [ADR.md](ADR.md) (ADR-001 … ADR-033). ADR-026 e ADR-027 sono **proposte**.
- Criticità aperte: [OPEN_ISSUES.md](OPEN_ISSUES.md).

## 11. Divario tra prototipo (PR #1) e v0.2.1

| Area | Prototipo v0.1 | Richiesto v0.2.1 |
|---|---|---|
| Tempi | `source_updated_at`, `fetched_at` | + `available_at`, `decision_at`, `time_precision`, `availability_basis` |
| Point-in-time | Tabella corrente letta direttamente | Repository `as_of`; test con dati avvelenati |
| Lineage | Solo id della quota nelle gambe | `fact_registry`, `decision`, `decision_input` con chiavi esterne e vincolo anti-futuro |
| Natura | Precedenza "peggiore" | Composizione + politiche; `value_status` |
| Motore | Solo all-BACK con quota effettiva | Semplificato all-BACK + generale a matrice di payoff BACK/LAY con LP |
| Classificazione | VERIFIED / UNVERIFIED | Lordo/netto + THEORETICAL / VALIDATED / SUSPICIOUS / EXPIRED con `class_reason` |
| Equivalenza | Profilo regolamento unico per bookmaker | Ruleset versionato per bookmaker e tipo di mercato |
| Commissioni | Un'aliquota sulla vincita per puntata | Fee schedule per operazione e base (per puntata, netto per mercato) |
| Arrotondamenti | Assenti | Passo per bookmaker, ricerca tra combinazioni, ricalcolo in Decimal |
| Bookmaker | Flag giocabile implicito | Licenza, ruolo, disponibilità dichiarata separati |
| Numeri | float | Decimal / razionali esatti; nessun float nel motore di arbitraggio (ADR-028); float ammesso solo nei modelli statistici futuri (R2) |
| Segnali | ACTIVE/UPDATED/REVOKED/EXPIRED | + CANDIDATE/REJECTED; versioni immutabili; CAS |
| Valutazione | Assente | Esiti per gamba BACK/LAY, persistenza, CLV (value) |
| Outbox | PENDING/SENT/DRY_RUN/FAILED | F0: outbox transazionale; F2: lease, UNCERTAIN senza reinvio automatico |
| Concorrenza | Nessun lock | Lease con heartbeat e fencing token; idempotenza |
| Database | `create_all`, solo SQLite | Alembic, trigger append-only, test su PostgreSQL |
| Mercati | Tutti attivi | 1X2 attivo; gli altri disattivati fino alla validazione (ADR-004) |

## 12. Modifiche

### 12.0-bis v0.2.2 → v0.2.3
1. §3.3.6-bis: `K_top` applicato in un pool per ogni ruleset completo (ADR-033, decisione dell'utente
   del 2026-12-05). Payoff, commissioni, netto e classificazione invariati.

### 12.0 v0.2.1 → v0.2.2 (allineamento documentale, nessuna nuova decisione)
1. §0: stato aggiornato (F0 approvata, F1 implementata e in revisione).
2. §3.3.2: uso effettivo del motore semplificato (lordo S-A in forma chiusa; netti dal motore generale).
3. §3.3.3: solutore in razionali esatti con certificato primale-duale al posto della virgola mobile
   (ADR-028); base `STAKE` e `min_fee` descritte come implementate.
4. §3.3.4: arrotondamento con capitale massimo `K̂ ≤ T` e passo/minimo ignoti ⇒ UNKNOWN, senza
   default (F1_PLAN §1.9, ADR-022, ADR-024, ADR-029).
5. §3.3.6: elenco dei controlli come implementato (`CAPITAL`, `MIN_STAKE`, `SOLVER`, `LICENSE_REGIME`,
   `OPERATIONAL`); WARN ammesso solo per `LIQUIDITY`, `LIMIT`, `OPERATIONAL`; nuovo §3.3.6-bis (pool,
   `K_top`, quota effettiva solo per l'ordinamento); nuovo §3.3.9 (fase decisionale).
6. Appendice A5 sostituita dall'esito corretto di E5 (−0,10, THEORETICAL); +0,50 escluso perché `K̂ = 102 > T`.
7. §6, §7, §10, §11 aggiornati alla struttura e ai test effettivi.

### 12.1 v0.2 → v0.2.1
1. Arbitraggio: motore semplificato solo all-BACK; motore generale a matrice di payoff con LAY,
   liability, commissioni per base, profitto per scenario, minimo e verifica di copertura; esempi a
   mano (App. A) e property test (§3.3, ADR-024).
2. Massa residua: decomposizione esatta della coda in tre regioni, `unresolved_mass` esplicita,
   invarianti corretti (1X2 + unresolved = 1; O/U = 1) ed esempio (§3.2, App. B, ADR-019).
3. Classificazione lordo/netto univoca con tabella di decisione ordinata; netto ≤ 0 mai VALIDATED (§3.3.5, ADR-010).
4. Lineage: `fact_registry` con chiavi esterne reali, vincolo dichiarativo anti-futuro, trigger
   append-only, audit; riproducibilità R1/R2 al posto della bit-identicità incondizionata (§2.4, ADR-025).
5. Lock: lease con owner univoco, heartbeat, scadenza, fencing token, recupero dopo crash (ADR-018).
6. Confine F0/F2: in F0 solo schema e scrittura transazionale dell'outbox; consegna completa in F2 (§3.8, PLAN).
7. Bookmaker: licenza, ruolo e disponibilità separati; la licenza non è una garanzia (§3.1, ADR-013).
8. Decisioni operative registrate come **proposte**: PR #1 (ADR-026), UNCERTAIN senza reinvio
   automatico (ADR-027); nessuna fonte approvata (OI-01).

### 12.2 v0.1 → v0.2 (sintesi)
Quattro tempi e point-in-time; natura come composizione; quattro classi di opportunità; equivalenza
con ruleset; fee per operazione; segnali con CANDIDATE/REJECTED e versioni; valutazione separata;
CLV per il value e persistenza per l'arbitraggio; outbox at-least-once; lock, idempotenza, Alembic e
PostgreSQL in CI; piano con arbitraggio 1X2 prima dei motori statistici.

---

## Appendice A — Esempi di arbitraggio calcolati a mano

Unità teoriche, `T = 100` salvo indicazione. Valori arrotondati a 6 decimali solo per la
presentazione; i test li riproducono in razionali esatti, senza tolleranza (`tests/unit/test_examples_f1.py`). Le quote sono inventate a scopo
illustrativo (dati di esempio, non osservati).

**A1 — All-BACK, senza commissioni (motore semplificato).** Quote 1 = 2,10 (bookmaker A),
X = 3,60 (B), 2 = 4,20 (C).
`S = 0,476190 + 0,277778 + 0,238095 = 0,992063`; margine lordo `0,007937`; ROI lordo `1/S − 1 = 0,008000`.
Puntate `48 / 28 / 24`; ritorno in ogni esito `100,80` (48·2,10 = 28·3,60 = 24·4,20); profitto `0,80`
in ogni scenario. Lordo positivo e netto positivo.

**A2 — Lordo positivo, netto negativo.** Come A1, ma la gamba X è una BACK su exchange a 3,60 con
commissione 5% sulla vincita netta di mercato (unica gamba in quel mercato).
Quota effettiva `1 + 2,60·0,95 = 3,47`; `S_net = 0,476190 + 0,288184 + 0,238095 = 1,002470 > 1`;
ROI netto ottimo `−0,002464`. Con le puntate di A1, nello scenario X: payoff `72,80 − 48 − 24 = 0,80`,
commissione `3,64`, profitto `−2,84`.
⇒ `gross_positive = vero`, `net_positive = falso` ⇒ **THEORETICAL_ARB**, `class_reason = NET_NOT_POSITIVE`;
mai VALIDATED.

**A3 — BACK + LAY sulla stessa selezione.** BACK "1" a 2,20 presso bookmaker (nessuna commissione);
LAY "1" su exchange a 2,10, commissione 5% sulla vincita netta di mercato. Scenari: {1, non-1}.
Puntata BACK `b`, puntata LAY `l`, liability `L = 1,10·l`.
- Scenario 1: `+1,20·b − 1,10·l` (exchange in perdita, commissione 0).
- Scenario non-1: `−b + l − 0,05·l = 0,95·l − b`.
- Uguagliando: `l = 2,20·b / 2,05`. Con `b = 100`: `l = 107,317073`, `L = 118,048780`.
- Profitto in entrambi gli scenari `1,951220`; capitale impegnato `K = 218,048780`; ROI netto `0,008949`.
- Controllo di equivalenza: la LAY equivale a una BACK su "non-1" con quota effettiva
  `1 + 0,95/1,10 = 1,863636`; `S = 1/2,20 + 1/1,863636 = 0,991131`; `1/S − 1 = 0,008949`. Coincide.
(La formula `S = Σ 1/o` applicata direttamente a 2,20 e 2,10 non ha significato.)

**A4 — Base della commissione: per puntata vs netto per mercato.** "1" a 2,10 su bookmaker;
"X" a 3,70 e "2" a 4,50 entrambe BACK sullo **stesso** mercato dell'exchange, commissione 5%.
Puntate 48 / 28 / 24.

| Scenario | Payoff gambe | Commissione netto mercato | Profitto | Commissione per puntata | Profitto |
|---|---|---|---|---|---|
| 1 | +52,80 / −28 / −24 | 0 | **0,80** | 0 | 0,80 |
| X | −48 / +75,60 / −24 | 5%·51,60 = 2,58 | 1,02 | 5%·75,60 = 3,78 | **−0,18** |
| 2 | −48 / −28 / +84,00 | 5%·56,00 = 2,80 | 5,20 | 5%·84,00 = 4,20 | 3,80 |

Minimo: `0,80` con la base corretta (netto per mercato), `−0,18` con la base sbagliata. Il motore
semplificato non si applica (due gambe sullo stesso mercato dell'exchange).

**A5 — Arrotondamento.** Quote 2,05 / 3,70 / 4,30; `S = 0,990633`, ROI lordo `0,009455`; puntate
esatte `49,241721 / 27,282575 / 23,475704`, ritorno `100,945528` in ogni esito.
Passo ipotetico 1 unità, minimo 1, `T = 100` (= esempio E5 di F1_PLAN §2, rev. 3):
- otto candidati per difetto/eccesso; quattro hanno `K̂ ≤ 100` e il migliore è `49 / 27 / 23`
  (`K̂ = 99`): ritorni 100,45 / 99,90 / 98,90 → minimo **−0,10** (a pari minimo con `49 / 27 / 24`,
  vince `K̂` minore);
- `50 / 28 / 24` darebbe minimo +0,50 ma richiede `K̂ = 102 > T` ⇒ escluso `CAPITAL_EXCEEDED`.
Esito: `gross_positive = vero`, `net_positive = falso` ⇒ **THEORETICAL_ARB** / `NET_NOT_POSITIVE`.
Profitto netto salvato: `−0,10` su `K̂ = 99`, mai `0,9455` né `+0,50`. (La v0.2.1 indicava +0,50 con
K = 102: superato da ADR-024 rev. e F1_PLAN rev. 3.)

**Property test dei motori** (implementati ed eseguiti in F1, F1_REPORT §3): (P1) all-BACK: ritorni uguali e `Σ s = T`; `S < 1 ⇔` profitto
lordo > 0; (P2) semplificato e generale coincidono dove entrambi si applicano; (P3) LAY isolata ≡
BACK complementare a `o/(o−1)`; (P4) aumentare una commissione non aumenta mai `P_min`; aumentare una
quota BACK o ridurre una quota LAY non riduce mai il `P_min` ottimo; (P5) gli scenari formano una
partizione, esito non definito ⇒ `COVERAGE = UNKNOWN`; (P6) netto ≤ lordo; (P7) profitto salvato =
profitto ricalcolato sulle puntate arrotondate; la combinazione scelta è la migliore tra i candidati;
con `K̂ ≤ T`; (P8) `L = s(o−1) ≥ 0` e `K = Σ s_BACK + Σ L`; (P9) invarianza all'ordine delle gambe; (P10) prima
dell'arrotondamento, scalare T scala linearmente i profitti; (P11) per ogni input con
`net_positive = falso` la classe non è VALIDATED né SUSPICIOUS.

## Appendice B — Massa residua della matrice dei punteggi

**Definizioni.** `p(h,a)` distribuzione congiunta su ℕ², marginali `P_H`, `P_A`, griglia `0..G`.
Ipotesi di forma prodotto fuori dal blocco basso (§3.2). Allora:
- `m_H = P(H > G) · P(A ≤ G)`, `m_A = P(H ≤ G) · P(A > G)`, `m_HA = P(H > G) · P(A > G)`;
- `tail_mass = m_H + m_A + m_HA = 1 − Σ_griglia`.

**Mercati.**
- 1X2: `P(1) = Σ_{griglia, h>a} + m_H`, `P(X) = Σ_{griglia, h=a}`, `P(2) = Σ_{griglia, h<a} + m_A`,
  `unresolved_mass = m_HA`; intervalli `[P(·), P(·) + m_HA]`; `P(1)+P(X)+P(2)+m_HA = 1`.
  In `T_H` la casa ha più di G gol e l'ospite al massimo G: vittoria casa per definizione, nessun pareggio possibile.
- Over/Under linea `n + 0,5` con `n ≤ G`: ogni cella della coda ha almeno G+1 gol totali, quindi
  `P(Over) = Σ_{griglia, h+a>n} + tail_mass`, `P(Under) = Σ_{griglia, h+a≤n}`; somma 1.
  Linee intere `n ≤ G`: la coda è tutta Over, il push è solo in griglia.
- BTTS: `P(no) = Σ_{griglia, h=0 ∨ a=0} + P(H>G)·P(A=0) + P(H=0)·P(A>G)`; `P(sì) = 1 − P(no)` calcolato
  per regioni (non per differenza): `Σ_{griglia, h≥1 ∧ a≥1} + P(H>G)·P(1≤A≤G) + P(1≤H≤G)·P(A>G) + m_HA`.
  Controllo: `P(no) = P_H(0) + P_A(0) − p(0,0)`.

**Esempio** (Poisson indipendente, λ = 1,5, μ = 1,1, G = 10; ricontrollato con aritmetica Decimal a 50 cifre):

| Grandezza | Valore |
|---|---|
| P(H > 10) | 5,5175e-07 |
| P(A > 10) | 2,6174e-08 |
| tail_mass | 5,7793e-07 |
| m_HA = unresolved_mass | 1,4441e-14 |
| 1X2 solo griglia | 0,4642436340 / 0,2576672148 / 0,2780885733 (somma 0,9999994221: massa persa) |
| 1X2 con coda | 0,4642441858 / 0,2576672148 / 0,2780885994 (+ 1,4e-14 non attribuita; somma 1) |
| 1X2 esatto (griglia 0..109) | 0,4642441858 / 0,2576672148 / 0,2780885994 |
| Under 2,5 / Over 2,5 | 0,5184295759 / 0,4815704241 (somma 1; Under = CDF di Poisson(2,6) in 2) |
| BTTS no / sì | 0,4817276656 / 0,5182723344 (il calcolo per regioni coincide con la formula delle marginali) |

Ignorare la coda avrebbe sottratto ~5,5e-07 a "1" senza dichiararlo; rinormalizzare l'avrebbe
distribuita anche su X e 2, che nella coda `T_H` hanno probabilità zero.
