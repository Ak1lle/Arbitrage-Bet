# Piano di sviluppo rivisto — v0.2

Data: 2026-12-04. Nessuna fase è iniziata con la semantica v0.2. Ogni fase si chiude solo quando
**tutti** i suoi criteri di accettazione sono verificati da test eseguiti in CI (report allegato).

## 1. Fasi e dipendenze

| Fase | Contenuto | Dipende da | Richiede approvazione esterna |
|---|---|---|---|
| **F0** | Fondamenta: tempi, provenienza, lineage, repository point-in-time, contratto provider, outbox (scheletro), lock, Alembic, SQLite + PostgreSQL, CI | — | No |
| **F1** | Arbitraggio 1X2 su dati simulati: ruleset, fee, calcolo, 4 classi, validazione, storico gambe, test anti-leakage | F0 | No |
| **F2** | Segnali v0.2 (CANDIDATE…EXPIRED, versioni), outbox Telegram completa, dashboard minima con composizione e lineage | F1 | No (Telegram solo con token dell'utente in `.env`) |
| **F3** | Dati reali Fase A in sola lettura: provider approvati, test di contratto su risposte registrate, misure di freschezza | F2 + **approvazione fonti** | **Sì** |
| **F4** | Over/Under e BTTS (ruleset, push, linee), poi eventuale riattivazione di AH/DNB/DC | F1 (F3 per dati reali) | No |
| **F5** | Valutazione arbitraggio: esiti per gamba, persistenza, report di qualità | F2, risultati (F3 per reali) | No |
| **F6** | Statistical Engine: Poisson, Dixon-Coles, Elo, matrice unica, incertezza, backtest walk-forward | F0, storico risultati | Sì, se servono fonti storiche/xG |
| **F7** | Value Engine e CLV | F6, closing line (F3) | No |
| **F8** | News Intelligence | F2 | Sì (fonti) |
| **F9** | Produzione: PostgreSQL, scheduler, backup, monitoraggio, conservazione dati | F2 (+ fasi attive) | Sì (hosting) |
| **F10** | ML (calibrazione, modelli supervisionati) | F6, F7 con storico sufficiente | No |

```mermaid
flowchart LR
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

## 2. Riuso del prototipo (ADR-021)

| Componente del prototipo | Destino | Condizione |
|---|---|---|
| `markets/spec.py`, `settlement.py`, `covers.py` | Candidati al riuso in F1 | Passaggio a Decimal; ruleset per bookmaker; test v0.2 |
| `arbitrage/calculator.py` | Riuso in F1 | Fee per operazione, gambe LAY, arrotondamenti; property test |
| `arbitrage/validation.py`, `detector.py` | Riscrittura parziale in F1 | 4 classi, `as_of`, lineage, allineamento temporale |
| `collectors/*`, `entity_resolution.py` | Riuso in F0/F1 | Quattro tempi, idempotenza, transazione per provider |
| `simulation/*` | Riuso in F0 | Emissione di `observed_at`, `time_precision`, palpable error iniettabili |
| `signals/engine.py` | Riscrittura in F2 | Nuova macchina a stati e versioni |
| `notify/*` | Riscrittura in F2 | Lease, UNCERTAIN |
| `db/models.py` | Sostituito in F0 | Alembic e nuovo schema |
| `dashboard/*` | Adattamento in F2 | Composizione, lineage, classi |

## 3. Criteri di accettazione F0

| ID | Criterio | Verifica |
|---|---|---|
| AC-F0-01 | La suite completa passa su SQLite **e** PostgreSQL (versione da fissare, es. 16) | Job CI con matrice di database; report |
| AC-F0-02 | `alembic upgrade head` e `downgrade base` funzionano su entrambi; lo schema migrato coincide con i metadati | Test di migrazione + confronto schema |
| AC-F0-03 | Ogni tabella fatto ha il blocco di provenienza completo con i vincoli NOT NULL di DATA_MODEL §1 | Test di introspezione dello schema |
| AC-F0-04 | Datetime naive rifiutati; `available_at ≥ fetched_at` garantito; `observed_at` futuro → flag CLOCK_SKEW | Unit test |
| AC-F0-05 | `as_of(T)` coincide con un'implementazione di riferimento a forza bruta su storie generate casualmente (incluse correzioni e parità di `available_at`) | Property test (hypothesis), ≥ 500 esempi |
| AC-F0-06 | Con fatti futuri avvelenati (`available_at > T`) l'output di una decisione fittizia è identico a quello senza veleno | Test leakage |
| AC-F0-07 | Da `decision` + `decision_input` si ricostruisce l'output di una decisione fittizia in modo bit-identico; tutti gli input hanno `available_at ≤ decision_at` | Test di ricostruzione |
| AC-F0-08 | La composizione della natura è calcolata correttamente; le politiche P1–P4 sono applicate (mix REAL+SIMULATED rifiutato) | Unit test per ogni politica |
| AC-F0-09 | MISSING, UNAVAILABLE, NOT_APPLICABLE ed ESTIMATED sono distinti e nessun valore mancante viene riempito | Unit test |
| AC-F0-10 | Due cicli avviati in parallelo: uno solo esegue, l'altro è SKIPPED; un lease scaduto viene ripreso | Test di concorrenza su entrambi i database |
| AC-F0-11 | Ingestione della stessa risposta due volte = un solo insieme di fatti; un errore a metà provider non lascia fatti parziali | Test di idempotenza e rollback |
| AC-F0-12 | Macchina a stati della consegna: tutte e sole le transizioni di FLOWS §6; crash simulato dopo l'invio → UNCERTAIN; `retry_after` rispettato | Test con trasporto finto |
| AC-F0-13 | Kit di test di contratto applicato ai provider simulati; un provider non approvato non si avvia | Test di contratto |
| AC-F0-14 | Nessun segreto nel repository; nessuna dipendenza o endpoint di piazzamento; i motori non importano modelli ORM dei fatti | Test di sicurezza e architettura |
| AC-F0-15 | Documentazione dei moduli F0 aggiornata; matrice di tracciabilità aggiornata con gli ID dei test reali | Revisione |

## 4. Criteri di accettazione F1

| ID | Criterio | Verifica |
|---|---|---|
| AC-F1-01 | Calcolatore: ritorni lordi uguali su ogni esito (tolleranza decimale definita); somma puntate = T; `S < 1 ⇔` ROI teorico > 0; commissioni più alte ⇒ profitto non maggiore | Property test |
| AC-F1-02 | Gambe LAY e commissioni (BACK, LAY, netto per mercato) coincidono con almeno 6 esempi calcolati a mano e documentati | Unit test |
| AC-F1-03 | Quote con ruleset non equivalenti non si combinano mai; ruleset o fee sconosciuti ⇒ mai VALIDATED | Unit + property test |
| AC-F1-04 | Almeno 12 scenari di classificazione coprono le 4 classi e i passaggi THEORETICAL→VALIDATED, VALIDATED→SUSPICIOUS, *→EXPIRED | Test a scenari |
| AC-F1-05 | Scenari: quota obsoleta, sospesa, gambe non allineate, CLOCK_SKEW, limiti ignoti (WARN), limite noto insufficiente, arrotondamento che annulla il profitto, provider giù | Test a scenari |
| AC-F1-06 | Ogni `arb_leg` referenzia la versione esatta del fatto-quota; la storia di un'opportunità su più cicli è ricostruibile | Test di integrazione |
| AC-F1-07 | Anti-leakage: quote future avvelenate non cambiano nessuna valutazione; nessun `decision_input` con `available_at > decision_at` | Test leakage |
| AC-F1-08 | `opportunity_key` e `inputs_hash` deterministici tra esecuzioni e processi | Unit test |
| AC-F1-09 | Nessun testo prodotto contiene "garantito", "sicuro", "certo" (e varianti); ogni opportunità espone "teorico" e i rischi residui | Test di linguaggio |
| AC-F1-10 | Un ciclo con il simulatore di riferimento (≈ 30 eventi, ≈ 20.000 quote) completa la fase decisionale entro un tempo obiettivo da fissare in F0 (proposta: 10 s su SQLite in CI) | Test di prestazioni (misura riportata, non stimata) |
| AC-F1-11 | Errori palesi iniettati dal simulatore sono classificati SUSPICIOUS e non generano segnali ACTIVE | Test a scenari |
| AC-F1-12 | Tutti gli output di F1 sono SIMULATED e lo dichiarano; nessun dato REAL presente | Test |
| AC-F1-13 | Solo 1X2 abilitato; quote di mercati disabilitati vengono salvate ma non valutate | Test |

## 5. Regole di avanzamento

- Una fase non inizia se la precedente da cui dipende non ha tutti i criteri verificati.
- Ogni criterio è collegato a test con ID nella matrice ([TRACEABILITY.md](TRACEABILITY.md)).
- Un criterio non verificato resta "non verificato": nessuna dichiarazione di superamento senza report.
- F3, F6 (se servono fonti), F8, F9 richiedono approvazione esplicita dell'utente prima di iniziare.
