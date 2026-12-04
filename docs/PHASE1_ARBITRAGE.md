# Fase 1 — European Multi-Bookmaker Arbitrage Engine

> **Nota v0.2 (2026-12-04)**: questo documento descrive il **prototipo v0.1** (PR #1), trattato come
> spike (ADR-021). Non riflette i requisiti dell'architettura v0.2: vedi [ARCHITECTURE.md](ARCHITECTURE.md) §11.

Configurazione: competizioni europee · arbitraggio puro · tutti i mercati supportati con
normalizzazione rigorosa · modalità esclusivamente informativa · Streamlit · Telegram.

## 1. Architettura

```
 Provider (plugin)                Collector                     Motore                         Uscite
┌──────────────────┐   DTO    ┌────────────────────┐      ┌─────────────────────┐       ┌──────────────┐
│ sim_fixtures     │────────▶ │ Event Collector     │      │ Detector            │       │ Dashboard    │
│ sim_oddsfeed_eu  │ fonte +  │  ID canonico, alias │      │  insiemi di esiti   │       │ (sola        │
│ sim_exchange_hub │ timestamp│  quarantena         │      │  migliore quota     │       │  lettura)    │
│ (reali: dopo     │ + natura │ Odds Collector      │─DB─▶ │  S = Σ 1/quota      │       ├──────────────┤
│  approvazione)   │          │  Market Normalizer  │      │ Calculator          │       │ Outbox →     │
└──────────────────┘          │  storico + corrente │      │  puntate, profitto  │       │ Telegram     │
                              └────────────────────┘      │  per esito, costi   │       └──────────────┘
                                                          │ Validation Engine   │              ▲
                                                          │  14 controlli       │              │
                                                          │ Signal Engine ──────┼── storico ───┘
                                                          └─────────────────────┘
```

Un ciclo (`Pipeline.run_cycle`): eventi da tutti i provider (il calendario crea gli eventi, gli
altri si collegano) → quote → tabellone corrente → rilevamento per evento → validazione →
persistenza di tutte le opportunità (verificate e non) → segnali (crea/aggiorna/revoca/scade) →
outbox notifiche → invio o dry-run.

Principi: provider intercambiabili dietro un contratto unico; matematica in funzioni pure; fatti
append-only; nessun dato inventato (mancante = assente, non stimato); orologio iniettabile.

## 2. Struttura dei file

```
src/football_quant/
  core/          enums, settings (FQ_*), clock iniettabile, normalizzazione nomi
  providers/     base.py (contratto e DTO), registry.py (nome → factory)
  simulation/    world.py (verità simulata), bookmakers.py (prezzi), providers.py (3 provider SIM)
  reference/     teams.json (registro competizioni/squadre/alias), registry.py (seed)
  collectors/    entity_resolution.py, events.py, odds.py, quarantine.py
  markets/       spec.py (MarketSpec), normalizer.py, settlement.py, covers.py, labels.py
  arbitrage/     calculator.py (formule), detector.py, validation.py, models.py
  signals/       engine.py (ciclo di vita)
  notify/        formatter.py, telegram.py (client), dispatcher.py (outbox)
  db/            models.py (schema), session.py, types.py (UTC)
  dashboard/     app.py, common.py, queries.py, views/ (8 pagine)
  pipeline.py    orchestrazione del ciclo
  cli.py         fq init-db | simulate | cycle | run | status | dashboard
tests/unit/        calcolo, esiti, normalizzazione, insiemi, validazione, segnali, collector, telegram, sicurezza
tests/integration/ pipeline su simulatore, dashboard (AppTest)
```

## 3. Schema del database

| Tabella | Contenuto | Note |
|---|---|---|
| `competitions` | competizioni europee del registro | codice, paese (`EU` per le coppe) |
| `teams`, `team_aliases` | squadre e nomi alternativi | alias globali (registro) o per fonte (fuzzy, con confidenza) |
| `events` | eventi canonici | ID deterministico; fase PRE_MATCH/LIVE/FINISHED/POSTPONED/CANCELLED; minuto e punteggio |
| `event_source_refs` | ID esterni per fonte | nomi grezzi, orario dichiarato, confidenza |
| `bookmakers` | bookmaker ed exchange | commissione, costo fisso, taglio puntata, regolamento, fonte, natura |
| `markets` | mercati canonici | chiave = tipo · periodo · linea · squadra · regola di liquidazione |
| `odds_quotes` | storico quote (append-only) | una riga per variazione di quota/stato/limiti |
| `odds_current` | ultima quota per chiave | evento · bookmaker · mercato · esito; timestamp bookmaker e di acquisizione |
| `arbitrage_opportunities`, `arbitrage_legs` | ogni opportunità con S < 1 | verificata o no, controlli, profitto per esito, puntate |
| `signals` | segnali | stato ACTIVE/UPDATED/REVOKED/EXPIRED, versione, gambe, scadenza, motivazione |
| `signal_history` | ogni transizione (append-only) | istantanea completa a ogni evento |
| `notifications` | outbox | idempotente per (voce di storico, canale) |
| `ingestion_runs`, `cycles` | esecuzioni | stato di ogni provider a ogni ciclo |
| `quarantine` | dati non identificati / non normalizzabili | aggregati per impronta con contatore |

Ogni quota ha: evento, bookmaker, mercato, esito, linea (nella chiave del mercato), quota decimale,
timestamp di aggiornamento, fonte, limiti di puntata (se forniti), stato di disponibilità, natura.
Dettagli: [modules/database.md](modules/database.md).

## 4. Piano di implementazione (eseguito)

| # | Passo | Stato |
|---|---|---|
| 1 | Fondamenta: enum, settings, clock, schema DB | ✅ |
| 2 | Market Normalizer: specifiche, regole di liquidazione, sinonimi, prospettiva delle linee | ✅ |
| 3 | Calcolatore: S, margine, ROI, puntate, commissioni, costi, arrotondamenti, limiti, profitto per esito | ✅ |
| 4 | Insiemi di esiti (2, 3, N esiti; doppia chance + 1X2; numero esatto di gol) | ✅ |
| 5 | Validation Engine (14 controlli) e punteggio di qualità | ✅ |
| 6 | Simulatore realistico (mondo, 10 bookmaker, 3 provider con dialetti diversi) | ✅ |
| 7 | Event e Odds Collector con identificazione e quarantena | ✅ |
| 8 | Signal Engine con storico e notifiche | ✅ |
| 9 | Telegram (client, formatter, outbox, dry-run) | ✅ |
| 10 | Dashboard (8 pagine) | ✅ |
| 11 | Test automatici (137) | ✅ |
| 12 | Documentazione dei moduli | ✅ |

## 5. Mercati supportati

1X2 · Doppia chance · Over/Under (linee .5, intere e quarti) · Over/Under di squadra · BTTS ·
Handicap europeo (3 vie) · Handicap asiatico (inclusi quarti di linea) · Draw No Bet (= AH 0) ·
Risultato esatto · Pari/Dispari · Numero esatto di gol; per 90' e 1° tempo; regola "supplementari
inclusi" distinta. Il risultato esatto è normalizzato e salvato ma non genera arbitraggi: senza un
esito "altro risultato" con definizione identica non esiste una copertura completa.

## 6. Limiti noti

- Dati esclusivamente simulati; nessuna fonte reale collegata.
- La compatibilità dei regolamenti è modellata con un "profilo" per bookmaker: con dati reali andrà
  compilato e mantenuto a mano dai regolamenti ufficiali.
- Le sospensioni/variazioni intermedie tra due cicli non sono osservabili (dipende dalla frequenza del provider).
- Live: la copertura degli esiti è verificata su tutti i risultati possibili (non solo quelli ancora raggiungibili): approccio prudente.
- Schema creato con `create_all`; le migrazioni Alembic sono previste per il passaggio a PostgreSQL.
