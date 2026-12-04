# FOOTBALL QUANT — Architettura tecnica e piano di sviluppo

Stato: **proposta (v0.1)**, nessun codice applicativo ancora scritto.
Data: 2026-12-04.

> Il sistema analizza, stima e segnala. **Non** piazza scommesse, non si collega a conti
> di gioco, non gestisce denaro. Ogni "puntata" mostrata è una distribuzione teorica in unità.

---

## 1. Analisi dei requisiti

### 1.1 Requisiti funzionali

| # | Requisito | Modulo |
|---|-----------|--------|
| F1 | Raccogliere fixtures, risultati, statistiche, xG, quote, formazioni, indisponibili, notizie | Data Engine, News |
| F2 | Stimare probabilità 1X2, Over/Under, BTTS con Poisson, Dixon-Coles, Elo | Statistical Engine |
| F3 | Confrontare quote tra bookmaker e rilevare arbitraggi con distribuzione teorica delle puntate | Arbitrage Engine |
| F4 | Calcolare quota equa ed EV, confrontare modello e mercato, rilevare value | Value Engine |
| F5 | Generare, aggiornare, far scadere e revocare segnali con istruzioni, condizioni e scadenze | Signal Engine |
| F6 | Registrare e valutare ogni segnale, inclusi quelli scartati e revocati | Signal Engine, Backtest |
| F7 | Dashboard web (overview, partite, opportunità, arbitraggio, statistiche, storico, performance, config) | Dashboard |
| F8 | Notifiche Telegram (nuovo segnale, aggiornamento quote, scadenza, revoca) | Telegram |

### 1.2 Requisiti non funzionali (derivati dalle regole)

| Regola | Traduzione tecnica |
|--------|--------------------|
| Non inventare dati mancanti | Campi mancanti restano `NULL`; nessun default "plausibile". Un'imputazione esplicita è `ESTIMATED` e porta il metodo usato. |
| Fonte e timestamp per ogni dato | Ogni record di dato ha `source_id`, `observed_at` (validità alla fonte), `fetched_at` (acquisizione), `ingestion_run_id`. Vincoli `NOT NULL` a livello DB. |
| Reale / simulato / stimato | Enum `DataNature = REAL \| SIMULATED \| ESTIMATED` su ogni record; propagazione: un output derivato prende la natura "peggiore" dei suoi input. La UI mostra un banner quando compaiono dati non reali. |
| Quote obsolete, API giù | TTL per quota configurabile per mercato; `ProviderResult` con stato `OK \| PARTIAL \| UNAVAILABLE \| RATE_LIMITED`; circuit breaker per provider; health in dashboard. |
| Niente segnali con dati insufficienti | **Data Quality Gate** obbligatorio prima di ogni segnale; sotto soglia → segnale `REJECTED` con motivo, mai emesso. |
| Probabilità ≠ certezza | Ogni probabilità ha intervallo di incertezza; linguaggio dei messaggi vincolato ("stima", mai "sicuro"); metriche di calibrazione visibili. |
| No leakage | Query *point-in-time* (`as_of`) ovunque; `Clock` iniettabile; modelli versionati con `trained_until`; backtest walk-forward; test automatici anti-leakage. |
| Registrare negativi e revocati | Tabella `signal` + `signal_event` append-only; nessuna cancellazione fisica. |
| Nessuna esecuzione automatica | Nessun modulo di esecuzione; nessuna dipendenza da API di conto; test che verifica l'assenza di client "betting/placement". |
| Nessuna API key nel codice | Segreti solo da variabili d'ambiente (`pydantic-settings`), `.env` in `.gitignore`, `.env.example` senza valori; scansione segreti in CI. |

### 1.3 Limiti reali da tenere presenti

- **Arbitraggio**: le opportunità vere sono rare, brevi e spesso dovute a quote ritardate o errori palesi
  (che i bookmaker annullano). Regole di settlement diverse tra operatori (es. ritiro, sospensione,
  "tempi regolamentari") possono rompere la copertura. Il sistema deve segnalarle come *teoriche* con
  questi rischi esplicitati.
- **Value betting**: un EV positivo stimato dipende interamente dalla calibrazione del modello. Contro un
  mercato efficiente (es. quote di chiusura degli operatori più sharp) il modello deve **dimostrare**
  in backtest di battere il mercato, altrimenti i segnali di value restano in modalità osservazione.
- **Metrica chiave**: oltre a ROI teorico, la *Closing Line Value* (CLV), molto meno rumorosa del ROI
  su campioni piccoli.

---

## 2. Architettura

### 2.1 Vista a strati

```
                    ┌────────────────────────────┐   ┌─────────────────────┐
                    │  Dashboard (Streamlit)     │   │  Telegram notifier  │
                    └─────────────┬──────────────┘   └──────────┬──────────┘
                                  │ legge (read-only)            │ consuma eventi
┌─────────────────────────────────┴──────────────────────────────┴──────────┐
│                           APPLICATION / ORCHESTRAZIONE                     │
│   Scheduler (cicli) ── Pipeline ingest ── Pipeline analisi ── Outbox eventi │
└───────┬───────────────────┬────────────────────┬───────────────────┬───────┘
        │                   │                    │                   │
┌───────▼──────┐  ┌─────────▼────────┐  ┌────────▼────────┐  ┌───────▼────────┐
│ DATA ENGINE  │  │ STATISTICAL ENG. │  │ ARBITRAGE / VAL │  │ SIGNAL ENGINE  │
│ ingest, ER,  │  │ Poisson, DC, Elo │  │ devig, EV, arb  │  │ gate, ciclo di │
│ quality      │  │ calibrazione     │  │                 │  │ vita, audit    │
└───────┬──────┘  └─────────┬────────┘  └────────┬────────┘  └───────┬────────┘
        │                   │                    │                   │
┌───────▼───────────────────▼────────────────────▼───────────────────▼───────┐
│              REPOSITORY LAYER (SQLAlchemy 2.0, query point-in-time)         │
│                 SQLite (sviluppo)  ⇄  PostgreSQL (produzione)               │
└───────▲─────────────────────────────────────────────────────────────────────┘
        │ DTO normalizzati (Pydantic) con source / timestamp / data_nature
┌───────┴─────────────────────────────────────────────────────────────────────┐
│ PROVIDER (plugin indipendenti): simulated/* │ csv_storico │ odds_api │ news… │
└─────────────────────────────────────────────────────────────────────────────┘
```

Principi:

1. **Motore centrale indipendente dai provider**: i provider producono solo DTO standard; il resto del
   sistema non conosce mai il formato della fonte.
2. **Funzioni pure per la matematica**: stats, arbitraggio e value sono funzioni pure (input →
   output), senza I/O, quindi testabili con property-based testing.
3. **Append-only per i fatti**: quote, eventi dei segnali, notizie non si sovrascrivono; si aggiunge
   una nuova osservazione. Questo rende possibile la ricostruzione point-in-time.
4. **Dashboard e Telegram solo in lettura/consumo**: non contengono logica di business.
5. **Outbox per le notifiche**: il Signal Engine scrive eventi in tabella; il notifier li consuma.
   Se Telegram è giù, nulla si perde e nulla si duplica (idempotenza per `event_id`).

### 2.2 Stack

| Ambito | Scelta | Motivo |
|--------|--------|--------|
| Linguaggio | Python 3.12 | richiesto; tipizzazione moderna |
| Modelli dati / config | Pydantic v2, pydantic-settings | validazione DTO, segreti da env |
| ORM / migrazioni | SQLAlchemy 2.0 + Alembic | stesso schema su SQLite e PostgreSQL |
| Calcolo | NumPy, SciPy (`optimize.minimize`, `stats.poisson`), Pandas | richiesto |
| ML futuro | scikit-learn | richiesto, fase successiva |
| HTTP | httpx + tenacity | timeout, retry con backoff, rispetto di `Retry-After` |
| Scheduler | APScheduler (MVP: comando CLI `fq cycle`) | semplice, nessun broker |
| Dashboard | Streamlit | richiesto |
| Telegram | chiamate dirette Bot API via httpx (`sendMessage`, `editMessageText`) | nessuna dipendenza pesante, solo invio |
| Log | structlog (JSON) | tracciabilità per run |
| Qualità | pytest, hypothesis, ruff, mypy, pre-commit, CI GitHub Actions | richiesto + verificabilità |

### 2.3 Flusso di un ciclo

```
1. Scheduler avvia ciclo (run_id)
2. Data Engine: per ogni provider abilitato → health → fetch → DTO → validazione
   → entity resolution (squadre/partite) → persistenza append-only → quality report
3. Statistical Engine: per partite in finestra, usa il modello attivo (addestrato con cutoff
   < kickoff) → matrice punteggi → probabilità mercati + intervalli
4. Value Engine: ultima quota valida per (partita, mercato, selezione, bookmaker) entro TTL
   → devig consenso → EV vs modello
5. Arbitrage Engine: best price per selezione tra bookmaker con quote fresche e mercato
   equivalente → somma implicite → stake teoriche → margine netto
6. Signal Engine: candidati → Data Quality Gate → regole → CREATE / UPDATE / REVOKE / EXPIRE
   → ogni transizione = signal_event + outbox
7. Notifier: consuma outbox → Telegram → notification_log
8. Settlement (job separato): risultati finali → esito teorico, CLV
```

---

## 3. Moduli

### 3.1 DATA ENGINE
- **Provider registry**: provider dichiarati in config (`providers.yaml`), caricati per nome; abilitazione
  per ambiente. Aggiungere un provider = nuovo pacchetto in `providers/` + voce di config.
- **Entity resolution**: mappatura nomi/ID esterni → entità interne (`team_alias`, `match_source_ref`).
  Corrispondenze incerte finiscono in **quarantena** (mai indovinate) e sono visibili in dashboard.
- **Data quality**: per partita calcola freschezza, completezza, numero di fonti di quote, confidenza ER.
- **Resilienza**: timeout, retry con backoff, circuit breaker, rate limit per provider, stato persistito
  in `provider_health`.

### 3.2 STATISTICAL ENGINE
- **Poisson indipendente**: attacco/difesa per squadra + vantaggio casa, stima MLE con pesi di decadimento
  temporale `exp(-ξ·Δt)`; vincolo di identificabilità (somma attacchi = 0).
- **Dixon-Coles**: correzione τ(ρ) sui punteggi bassi (0-0, 1-0, 0-1, 1-1) + decadimento temporale.
- **Elo**: rating con vantaggio casa e moltiplicatore per scarto reti; usato come feature e come modello
  di confronto (1X2 tramite regressione ordinale sulla differenza Elo).
- **Variante xG** (quando i dati xG reali esistono): stessa struttura su xG invece che gol; mai mischiare
  xG stimati e reali senza marcatura.
- **Mercati**: dalla matrice punteggi (0..10 × 0..10) → 1X2, Over/Under su linee .5, BTTS.
- **Incertezza**: intervalli via bootstrap parametrico o Hessiana inversa.
- **Valutazione**: log-loss, Brier, RPS (1X2), curve di calibrazione; confronto con probabilità di
  mercato senza margine come benchmark.

### 3.3 ARBITRAGE ENGINE
- Probabilità implicita `p_i = 1/o_i` (con commissione exchange: `o_eff = 1 + (o-1)(1-c)`).
- Arbitraggio se `Σ p_i < 1`; margine `m = 1/Σp_i − 1`.
- Stake teoriche per capitale nominale `S`: `s_i = S · p_i / Σp_i` (payoff uguale su ogni esito);
  arrotondamento ai tagli e ricalcolo del margine *dopo* l'arrotondamento.
- Controlli: stessa definizione di mercato (stessa linea, stessa regola di settlement), età massima di
  ogni gamba, scarto temporale massimo tra gambe, margine minimo, **margine sospetto** (oltre soglia =
  probabile quota errata → segnalato come "da verificare", non come opportunità).

### 3.4 VALUE ENGINE
- Quota equa `= 1/p_model`; `EV = p_model · o − 1`.
- Rimozione margine dal mercato: moltiplicativo, potenza, Shin; consenso = media/mediana dei
  bookmaker freschi (o riferimento sharp se disponibile).
- Value se: `EV ≥ soglia` **sul limite inferiore** dell'intervallo di `p_model`, quota ≥ quota minima,
  divergenza modello–mercato sotto un tetto (divergenza estrema = più probabile errore del modello →
  `REJECTED: MODEL_MARKET_DIVERGENCE`).
- Kelly frazionato mostrato **solo come indicatore teorico in unità**, disattivabile.

### 3.5 NEWS INTELLIGENCE
- Ingest da fonti configurate (inizialmente RSS/fonti ufficiali dopo verifica ToS).
- Deduplicazione (hash contenuto, URL canonico), estrazione entità (squadra/giocatore tramite alias).
- Classificazione MVP a regole + dizionari (INJURY, SUSPENSION, LINEUP, COACH, TRANSFER, OTHER),
  con affidabilità della fonte. Fase successiva: classificatore scikit-learn.
- Effetto: le notizie **non** modificano automaticamente le probabilità nell'MVP; generano flag sul
  segnale (es. "notizia di indisponibilità non incorporata nel modello") e possono causarne la revoca.

### 3.6 SIGNAL ENGINE
Ciclo di vita:

```
CANDIDATE ──gate KO──▶ REJECTED (motivo)
    │
    └─gate OK─▶ ACTIVE ──quota/probabilità cambia──▶ ACTIVE (UPDATED, nuova versione)
                  │
                  ├── condizione invalidante (quota < minima, notizia, quota obsoleta) ─▶ REVOKED
                  ├── scadenza (valid_until / kickoff − buffer) ─────────────────────────▶ EXPIRED
                  └── partita conclusa ─▶ SETTLED (esito teorico, CLV)
```
Ogni segnale contiene: tipo (ARB/VALUE), partita, mercato, selezione/gambe, quota osservata e
bookmaker, **quota minima accettabile**, probabilità con intervallo, EV o margine, **condizioni di
validità**, `valid_until`, punteggio qualità dati, versione modello, natura dei dati, motivazione.
Deduplicazione per chiave (partita, mercato, selezione, tipo); aggiornamenti con isteresi per evitare
spam.

### 3.7 DASHBOARD (Streamlit, multipage)
Overview (salute provider, banner natura dati, segnali attivi) · Partite (dettaglio, probabilità,
quote, notizie) · Opportunità (value) · Arbitraggio · Statistiche modello (calibrazione, metriche) ·
Storico segnali (inclusi REJECTED/REVOKED con motivo) · Performance (ROI teorico in unità, CLV,
hit-rate, per tipo/mercato/campionato) · Configurazioni (sola lettura nell'MVP; segreti mai mostrati).

### 3.8 TELEGRAM
Messaggi: 🆕 nuovo segnale · 🔄 aggiornamento quota · ⏳ in scadenza · ❌ revoca · ✅ esito.
Ogni messaggio indica natura dei dati (es. **[SIMULATO]**), timestamp della quota, scadenza, quota
minima, e la dicitura che si tratta di una stima. Token e chat id solo da env; invio idempotente.

---

## 4. Schema dati

Convenzioni: tutti i timestamp in UTC (`timestamptz` in PostgreSQL); colonne di provenienza
obbligatorie su ogni tabella di fatti: `source_id`, `observed_at`, `fetched_at`, `ingestion_run_id`,
`data_nature`.

### 4.1 Provenienza e operatività
| Tabella | Campi principali |
|---------|------------------|
| `data_source` | id, name, kind (fixtures/odds/stats/news…), is_paid, tos_notes, enabled |
| `ingestion_run` | id, source_id, started_at, finished_at, status, records_in, records_rejected, error |
| `provider_health` | source_id, checked_at, status, latency_ms, last_error |

### 4.2 Anagrafiche
| Tabella | Campi principali |
|---------|------------------|
| `competition`, `season` | id, name, country / competition_id, label, start, end |
| `team` / `team_alias` | id, name, country / team_id, source_id, external_name, external_id, confidence |
| `player` / `player_alias` | id, name, team_id / come sopra |
| `bookmaker` | id, name, kind (BOOKMAKER/EXCHANGE), commission, region, active |
| `match` | id, competition_id, season_id, home_team_id, away_team_id, kickoff_utc, status |
| `match_source_ref` | match_id, source_id, external_id |
| `entity_quarantine` | source_id, raw_payload, reason, created_at, resolved_at |

### 4.3 Fatti (append-only)
| Tabella | Campi principali |
|---------|------------------|
| `match_result` | match_id, home_goals, away_goals, ht_home, ht_away, final (bool) + provenienza |
| `team_match_stats` | match_id, team_id, xg, shots, shots_on_target, possession… (nullable) + provenienza |
| `odds_snapshot` | match_id, bookmaker_id, market (1X2/OU/BTTS), line, selection, price, is_closing + provenienza |
| `lineup` | match_id, team_id, player_id, role, is_starter, confirmed + provenienza |
| `availability` | player_id, team_id, status (OUT/DOUBTFUL/SUSPENDED), reason, expected_return + provenienza |
| `news_item` | id, url, title, body_hash, published_at, category, reliability, entities(json) + provenienza |

Indice chiave: `odds_snapshot(match_id, market, line, selection, bookmaker_id, observed_at DESC)`.

### 4.4 Modelli e segnali
| Tabella | Campi principali |
|---------|------------------|
| `model_run` | id, model_name, version, params(json), **trained_until**, trained_at, metrics(json), data_nature |
| `prediction` | id, model_run_id, match_id, market, line, selection, prob, prob_low, prob_high, created_at, inputs_as_of |
| `arbitrage_opportunity` | id, match_id, market, line, sum_implied, margin, oldest_leg_age_s, detected_at |
| `arbitrage_leg` | opportunity_id, selection, bookmaker_id, odds_snapshot_id, price, stake_fraction |
| `signal` | id, type, status, match_id, market, line, selection, prediction_id?, opportunity_id?, price, min_price, ev_or_margin, quality_score, valid_until, conditions(json), reason, data_nature, version, created_at, updated_at |
| `signal_event` | id, signal_id, event_type (CREATED/UPDATED/REJECTED/REVOKED/EXPIRED/SETTLED), at, payload(json) |
| `signal_outcome` | signal_id, settled_at, result (WIN/LOSS/PUSH/VOID), closing_price, clv, pnl_units |
| `outbox` / `notification_log` | event_id, channel, payload, status, attempts, sent_at, external_message_id |

---

## 5. Interfacce standard dei provider

```python
# providers/base.py (bozza di contratto, non implementazione)
class DataNature(StrEnum): REAL = "REAL"; SIMULATED = "SIMULATED"; ESTIMATED = "ESTIMATED"
class ProviderStatus(StrEnum): OK; PARTIAL; UNAVAILABLE; RATE_LIMITED; AUTH_ERROR

class Provenance(BaseModel):          # obbligatoria su ogni DTO
    source: str
    observed_at: datetime             # tz-aware, UTC
    fetched_at: datetime
    data_nature: DataNature

class ProviderResult(BaseModel, Generic[T]):
    status: ProviderStatus
    items: list[T]
    errors: list[str]
    retry_after_s: float | None

class ProviderMeta(BaseModel):
    name: str; capabilities: set[Capability]; is_paid: bool
    data_nature: DataNature; rate_limit_per_min: int | None

class Provider(ABC):
    meta: ProviderMeta
    def healthcheck(self) -> ProviderHealth: ...

class FixturesProvider(Provider):     def fixtures(self, competition, date_from, date_to) -> ProviderResult[FixtureDTO]
class ResultsProvider(Provider):      def results(self, competition, date_from, date_to) -> ProviderResult[ResultDTO]
class StatsProvider(Provider):        def team_match_stats(self, match_refs) -> ProviderResult[TeamStatsDTO]
class OddsProvider(Provider):         def odds(self, match_refs, markets) -> ProviderResult[OddsQuoteDTO]
class LineupProvider(Provider):       def lineups(self, match_refs) -> ProviderResult[LineupDTO]
class AvailabilityProvider(Provider): def availability(self, teams) -> ProviderResult[AvailabilityDTO]
class NewsProvider(Provider):         def news(self, since) -> ProviderResult[NewsDTO]
```

Regole del contratto:
- Un provider **non** scrive nel DB, **non** risolve entità interne, **non** completa campi mancanti.
- Un provider che fallisce restituisce `UNAVAILABLE` con errore, non solleva eccezioni non gestite.
- Ogni provider ha test di contratto comuni (stessa suite applicata a tutti: timestamp tz-aware,
  provenienza presente, quote > 1.0, nessun campo inventato).

---

## 6. Struttura del repository

Il progetto vive alla radice del repository dedicato `Arbitrage-Bet` (decisione D1).

```
Arbitrage-Bet/
├── pyproject.toml            # dipendenze, ruff, mypy, pytest
├── README.md
├── .env.example              # solo nomi variabili, nessun valore
├── config/
│   ├── settings.example.yaml # soglie, TTL, campionati, mercati
│   └── providers.example.yaml
├── docs/
│   ├── ARCHITECTURE.md       # questo documento
│   ├── DATA_SOURCES.md       # confronto fonti (da approvare)
│   ├── adr/                  # decisioni architetturali
│   └── modules/              # una pagina per modulo
├── migrations/               # Alembic
├── src/football_quant/
│   ├── core/                 # settings, clock, logging, enum, errori
│   ├── domain/               # DTO Pydantic e modelli di dominio
│   ├── db/                   # modelli SQLAlchemy, sessione, repository point-in-time
│   ├── providers/
│   │   ├── base.py  registry.py
│   │   └── simulated/        # generatore con "verità" nota (forze squadre, quote con margine)
│   ├── ingestion/            # pipeline, entity resolution, data quality
│   ├── stats/                # poisson, dixon_coles, elo, markets, calibration
│   ├── arbitrage/
│   ├── value/                # devig, ev
│   ├── news/
│   ├── signals/              # rules, gate, lifecycle
│   ├── notify/               # outbox, telegram, formatter
│   ├── backtest/             # walk-forward, metriche, CLV
│   ├── dashboard/            # app Streamlit + pages/
│   └── cli.py                # fq init-db | simulate | cycle | backtest | settle
└── tests/
    ├── unit/  property/  contract/  integration/  leakage/
    └── fixtures/
```

---

## 7. Strategia di test

| Livello | Esempi |
|---------|--------|
| Unit | formula stake arbitraggio, devig, EV, matrice punteggi → mercati (somme = 1) |
| Property (hypothesis) | per ogni insieme di quote: payoff arbitraggio uguale su tutti gli esiti; `Σp<1 ⇔ margine>0`; probabilità in [0,1] |
| Recupero parametri | dati simulati con forze note → Poisson/DC devono recuperarle entro tolleranza |
| Contratto provider | stessa suite su ogni provider |
| Leakage | un modello per partita X non vede risultati/quote con `observed_at ≥ kickoff(X)`; backtest con dati futuri "avvelenati" deve restare invariato |
| Lifecycle | transizioni ammesse/vietate, revoca su quota < minima, scadenza, rejected per qualità |
| Integrazione | ciclo completo su SQLite in-memory con provider simulati |
| Sicurezza | nessuna stringa simile a token nel repo; nessun modulo di placement |

---

## 8. Fonti dati — confronto preliminare (nessun acquisto, nessuna integrazione senza approvazione)

Informazioni da **riverificare** prima dell'approvazione (prezzi, limiti e termini cambiano spesso).

| Fonte | Dati | Costo indicativo | Note / rischi |
|-------|------|------------------|---------------|
| football-data.co.uk (CSV) | risultati storici + quote 1X2/OU di più bookmaker, incl. chiusura | gratuito | ottimo per backtest; non real-time |
| football-data.org | fixtures, risultati, classifiche | piano gratuito limitato | poche competizioni nel free tier, rate limit basso |
| API-Football (api-sports) | fixtures, formazioni, infortuni, statistiche, quote | free tier ridotto, poi a pagamento | copertura ampia; quote limitate a alcuni bookmaker |
| The Odds API | quote pre-match multi-bookmaker (incl. regione EU) | free tier a crediti, poi a pagamento | adatto a value/arbitraggio; credito per richiesta |
| Betfair Exchange API | prezzi exchange (riferimento "fair") | chiave con condizioni | in Italia giurisdizione separata; verificare idoneità |
| Understat / FBref | xG, statistiche avanzate | gratuito via scraping | **ToS e rate limit da verificare**; nessuna API ufficiale |
| Feed RSS testate / siti club | notizie | gratuito | verificare ToS; affidabilità variabile |
| Sportmonks, Opta/Stats Perform | dati completi | a pagamento | solo dopo validazione del sistema |

Proposta: prima fonte reale = **football-data.co.uk** (gratuita, storica) per validare i modelli; quote
live solo dopo che il backtest mostra calibrazione accettabile.

---

## 9. Piano di sviluppo

Ogni fase si chiude con: test verdi, documentazione del modulo, revisione con te prima della fase successiva.

| Fase | Contenuto | Uscita verificabile |
|------|-----------|---------------------|
| **F0 Fondamenta** | struttura repo, settings, Clock, enum, DTO, schema DB + Alembic, contratto provider, registry, CI | `fq init-db` crea lo schema su SQLite; test di contratto e anti-segreti verdi |
| **F1 Simulatore** | provider simulati con verità nota (forze squadre, risultati, quote con margine, quote obsolete, API giù, arbitraggi iniettati) | stagione sintetica riproducibile da seed, tutto marcato SIMULATED |
| **F2 Statistical Engine** | Poisson, Dixon-Coles, Elo, mercati, calibrazione, backtest walk-forward | recupero parametri entro tolleranza; test anti-leakage verdi |
| **F3 Arbitrage + Value** | devig, EV, rilevamento arb, stake teoriche, controlli di freschezza | property test verdi; arbitraggi iniettati trovati, falsi positivi assenti |
| **F4 Signal Engine** | data quality gate, regole, ciclo di vita, audit, settlement, CLV | storico completo inclusi REJECTED/REVOKED; ciclo `fq cycle` end-to-end |
| **F5 Dashboard** | pagine Streamlit in sola lettura | dashboard su dati simulati con banner SIMULATO |
| **F6 Telegram** | outbox, formatter, invio idempotente, modalità dry-run | messaggi verificati in dry-run; invio reale solo con token da env |
| **F7 News** | ingest, dedup, classificazione a regole, flag/revoche | test su corpus di esempio |
| **F8 Prima fonte reale** *(dopo approvazione)* | provider CSV storico, entity resolution reale | backtest su dati reali con report calibrazione vs mercato |
| **F9 Produzione** | PostgreSQL, scheduler, Docker, monitoraggio | deploy documentato |
| **F10 ML** | feature store point-in-time, modelli scikit-learn | confronto vs Dixon-Coles in walk-forward |

**MVP = F0–F6 su dati simulati.**

---

## 10. Decisioni aperte

- **D1 Collocazione** — *decisa*: repository dedicato `Ak1lle/Arbitrage-Bet`.
- **D2 Campionati iniziali**: proposta Serie A + Premier League (+ eventualmente top 5).
- **D3 Mercati MVP**: 1X2, Over/Under 2.5 (+1.5/3.5), BTTS. Handicap asiatico rimandato.
- **D4 Bookmaker di riferimento**: quali operatori considerare (es. solo licenza ADM per l'Italia)?
- **D5 Soglie iniziali**: TTL quote (proposta 120 s pre-match live / 15 min per partite lontane), EV
  minimo (proposta 3% sul limite inferiore), margine arb minimo (proposta 1%), margine sospetto (> 8%).
- **D6 Telegram**: una sola chat privata o un canale?
