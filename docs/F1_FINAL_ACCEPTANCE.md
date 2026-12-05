# FOOTBALL QUANT — Verbale finale di accettazione F1

Data: 2026-12-05 (rev. 1; rev. 2 in §9; rev. 3 in §10) · Fase: F1 (arbitraggi 1X2 teorici) · Contesto: **SIMULATION**

Questo verbale chiude la verifica della fase F1 e prepara il rilascio.
Non contiene modifiche al motore, ai payoff, alle commissioni, agli arrotondamenti, alle classificazioni o alle soglie.
Non esegue merge, non pubblica tag e non avvia F2.

---

## 1. Versione verificata

| Voce | Atteso (istruzione) | Rilevato | Esito |
|---|---|---|---|
| Branch | `claude/f1-arbitrage` | `claude/f1-arbitrage`, allineato a `origin` | OK |
| Commit revisionato | `0a7c34d` | `0a7c34d5e31fb1b1c36f5a4394083ea539aabd22` presente sul branch | OK |
| Testa del branch | — | `0334a02` (un commit dopo `0a7c34d`) | **Discrepanza D-1** (§6) |
| CI | run `47518834819` | `success` su `0a7c34d5…`, evento `push`, branch `claude/f1-arbitrage` | OK |
| ADR-033 | inclusa | `docs/ADR.md` v0.2.5, sezione ADR-033, approvata il 2026-12-05 | OK |
| Contesto | SIMULATION | solo provider `Sim*`; F1_PLAN dichiara il perimetro SIMULATION | OK |
| Working tree | pulito | pulito (`git status`: nessuna modifica, nessun file non tracciato) prima della stesura di questo verbale | OK |
| Tag esistenti | — | nessun tag nel repository locale né su `origin` | OK |

Differenza tra `0a7c34d` e `0334a02`: solo `docs/F1_REPORT.md`, 31 righe aggiunte e 1 rimossa.
È la tabella §9.6 con i risultati della CI.
Codice, test, CI e `pyproject.toml` sono identici (`git diff --quiet 0a7c34d 0334a02 -- src tests .github pyproject.toml`).
Anche la run `47519801079` su `0334a02` è verde.

---

## 2. Esito dei controlli

| # | Controllo | Evidenza | Esito |
|---|---|---|---|
| 1 | Working tree pulito | `git status --short --branch` vuoto su `claude/f1-arbitrage` | **OK** |
| 2 | Commit corrispondente alla versione revisionata | `0a7c34d` presente sul branch; codice identico alla testa | **OK, con D-1** |
| 3 | CI completamente verde | run `47518834819`: `lint`, `sqlite (3.11)`, `sqlite (3.12)`, `sqlite (3.13)`, `postgres`, `determinism` tutti `success` | **OK** |
| 4 | Suite di test e risultati documentati | CI e riesecuzione locale (§3) coincidono con F1_REPORT §9.5–§9.6 | **OK** |
| 5 | Determinismo SQLite/PostgreSQL e Python 3.11/3.12/3.13 | due scenari con digest identici in tutte le combinazioni (§3.2) | **OK** |
| 6 | Ricostruzione R1 senza differenze | CLI: `r1_rebuilt` 837, `r1_mismatches` vuoto su SQLite (3.11, 3.12, 3.13) e PostgreSQL; nei test R1 su ogni valutazione | **OK** |
| 7 | Audit senza anomalie | `fq audit`: `ok: true`, orfani 0, hash non corrispondenti 0, input futuri 0, nature non corrispondenti 0 | **OK** |
| 8 | ADR-033 e documentazione aggiornata | ADR v0.2.5, F1_PLAN (intestazione e §10), TRACEABILITY v0.2.2, ARCHITECTURE v0.2.3, DATA_MODEL, PLAN, F1_REPORT §9 | **OK, con D-2** |
| 9 | Nessuna funzionalità F2 implementata | §4.1 | **OK** |
| 10 | Nessun provider reale, API, account o credenziale | §4.2 | **OK** |

---

## 3. Test e CI

### 3.1 CI — run `47518834819` sul commit `0a7c34d`

I conteggi sono stati letti dai log dei job della run, non dal report.

| Job | Esito | Test | Smoke CLI |
|---|---|---|---|
| `lint` | success | `ruff check src tests`: All checks passed | — |
| `sqlite (3.11)` | success | 942 passati, 1 saltato | `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true` |
| `sqlite (3.12)` | success | 942 passati, 1 saltato | `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true` |
| `sqlite (3.13)` | success | 942 passati, 1 saltato | `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true` |
| `postgres` (3.12, PostgreSQL 16) | success | 1117 passati, 1 saltato | su PostgreSQL: `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true` |
| `determinism` | success | confronto dei digest (§3.2) e controllo delle prestazioni su tutti i backend | — |

Il test saltato è un test F0 legato al backend: nei job solo SQLite richiede PostgreSQL; nel job `postgres` è la variante PostgreSQL di un test specifico di SQLite (F1_REPORT §3).

### 3.2 Determinismo (job `determinism`)

| Scenario | Digest | Valutazioni | Combinazioni verificate |
|---|---|---|---|
| `rich` (ruleset unico) | `dccd82154d9d1a73af9bcba730496399a0769e0a31c1a17f26896f47715ad66c` | 278 | 3.11 SQLite · 3.12 SQLite (due job) · 3.12 PostgreSQL · 3.13 SQLite |
| `rich_mixed_rulesets` | `f80f1d03508ab49fc98f1082c4ecb1387f6a8e839bd15fdbdc6c58c188a5fe8c` | 254 | come sopra |

Esito del job: `determinismo: OK`.

In CI PostgreSQL gira solo con Python 3.12.
In locale PostgreSQL è verificato anche con Python 3.13 (§3.3).

### 3.3 Riesecuzione locale (2026-12-05, codice identico a `0a7c34d`)

Il codice eseguito è quello della testa del branch, identico a `0a7c34d` per `src`, `tests`, `.github` e `pyproject.toml`.

| Verifica | Risultato |
|---|---|
| `ruff check src tests` | All checks passed |
| Suite completa, Python 3.13.18, SQLite + PostgreSQL 16 | **1117 passati, 1 saltato**, 0 falliti, uscita 0. Saltato: `test_schema_migrations.py:125`, specifico di SQLite, nella variante PostgreSQL |
| Suite completa, Python 3.11.18, solo SQLite | **942 passati, 1 saltato**, 0 falliti, uscita 0. Saltato: `test_schema_migrations.py:116`, richiede PostgreSQL |
| Determinismo `rich` | `dccd82154d9d…` (278) su 3.13 SQLite, 3.13 PostgreSQL e 3.11 SQLite: uguale alla CI |
| Determinismo `rich_mixed_rulesets` | `f80f1d03508a…` (254) sulle stesse tre combinazioni: uguale alla CI |
| Smoke CLI su SQLite (`fq db upgrade`, `fq simulate --cycles 2 --step 300`, `fq arb --cycles 2 --verify`, `fq audit`) | `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true`, tutti i contatori a 0 |
| Smoke CLI su PostgreSQL 16 (database nuovo) | `r1_rebuilt` 837, `r1_mismatches` [] · audit `ok: true`, tutti i contatori a 0 |
| Prestazioni, mondo di riferimento: mediana / massimo | SQLite 3.13: 3,61 / 3,89 s · PostgreSQL 3.13: 5,24 / 5,80 s · SQLite 3.11: 4,96 / 5,47 s |
| Prestazioni, ruleset misti per ruleset (prima): massimo | SQLite 3.13: 2,51 s (1,73) · PostgreSQL 3.13: 3,66 s (2,11) · SQLite 3.11: 2,96 s (1,90) |

I risultati locali coincidono con F1_REPORT §9.5 e con la CI.

### 3.4 Prestazioni (ADR-032, budget 10 s vincolante)

Massimi in CI della fase decisionale (fonte: log del job `determinism`):

| Backend/Python | Mondo di riferimento: mediana / massimo | Ruleset misti, K_top per ruleset: massimo | Controllo |
|---|---|---|---|
| postgresql/3.12 | 6,57 / 7,99 s | 3,71 s | OK (80% del budget) |
| sqlite/3.11 | 6,60 / 7,29 s | 4,36 s | avviso REGRESSION (+35% sul riferimento 5,39 s) |
| sqlite/3.12 | 4,23–5,09 / 4,81–5,53 s | 3,12–3,35 s | OK |
| sqlite/3.13 | 4,30 / 4,57 s | 3,13 s | OK |

Il budget di 10 s non è mai superato.

L'avviso su sqlite/3.11 non blocca il job: OVER_BUDGET è l'unico esito bloccante.
Nel mondo di riferimento le combinazioni e il digest sono uguali a prima di ADR-033, e il tempo in più è nelle valutazioni pure.
Lo attribuisco al runner (P7), come in F1_REPORT §9.6.

Margine minimo sul budget: circa 2 s (PostgreSQL).

---

## 4. Perimetro

### 4.1 Nessuna funzionalità F2

- Nessun codice di invio notifiche, retry, UNCERTAIN, Telegram, dashboard o esecuzione di scommesse.
- `notify/outbox.py` è la sola scrittura transazionale dell'outbox di F0 (ADR-016). Il docstring dichiara che consegna e Telegram arrivano in F2.
- La colonna `telegram_message_id` è uno schema F0 senza scritture.
- In F1 non si scrivono né segnali né righe di outbox: lo verifica `architecture/test_f1_scope.py` (RQ-44).
- Lo scopo `OPERATIONAL_SIGNAL` della lineage richiede dati REAL e non è mai raggiunto in F1.

### 4.2 Nessun provider reale, API, account o credenziale

- `providers/` contiene solo il contratto, il registro e i provider simulati (`SimFixturesProvider`, `SimOddsProvider`, `SimF1FixturesProvider`, `SimF1OddsProvider`).
- Il registro accetta un provider REAL solo se produce dati REAL.
- Un provider parte solo se la sua fonte è registrata e `APPROVED` (`ProviderNotApprovedError`). Nessuna fonte reale è approvata e nessun provider reale esiste nel codice.
- Dipendenze: solo `sqlalchemy`, `alembic`, `pydantic`, `pydantic-settings`, più `psycopg` facoltativo. Non ci sono librerie di rete o HTTP.
- `src` non importa `requests`, `httpx`, `aiohttp`, `urllib3`, `socket` o `urllib.request`. Lo verifica anche `architecture/test_architecture.py`.
- Non ci sono chiavi, token o password nel codice.
- L'unica lettura dell'ambiente in `src` è l'impronta dei thread (`core/env.py`).
- La sola credenziale presente è quella del PostgreSQL di test usato in CI (`postgres:postgres` su localhost).

---

## 5. Verbale di chiusura

### 5.1 Perimetro effettivamente completato

- **Motori:**
  - motore semplificato all-BACK;
  - motore generale a matrice di payoff BACK/LAY con solutore lineare in `Fraction` esatte e certificato (ADR-024, ADR-028);
  - equivalenza esatta tra i due motori.
- **Strutture e mercato:** S-A e S-B (ADR-030) sul mercato 1X2, tempo regolamentare, solo pre-partita.
- **Commissioni e capitale:**
  - commissioni per base;
  - LAY con liability;
  - capitale in unità teoriche con `K̂ ≤ T = 100` (ADR-029);
  - arrotondamento a reticolo con tutti i candidati registrati.
  - Passo o minimo ignoti ⇒ UNKNOWN (ADR-022).
- **Ruleset:**
  - identità stretta;
  - nessuna combinazione tra ruleset completi diversi;
  - ruleset assente o incompleto ⇒ UNKNOWN;
  - `K_top = 3` per (selezione, lato) in ogni pool di ruleset (ADR-033).
- **Classificazione:**
  - quattro classi, con controlli di freschezza, allineamento, disponibilità, capacità, licenza e ruolo;
  - soglie versionate `UNCALIBRATED_HYPOTHESIS` (ADR-031).
- **Fase decisionale:** sotto lease, atomica, con budget di 10 s (ADR-032), lineage completa, R1 e audit.
- **Esecuzione e verifica:**
  - CLI `fq simulate`, `fq arb --verify`, `fq audit`;
  - CI su Python 3.11/3.12/3.13 × SQLite/PostgreSQL;
  - controllo di regressione delle prestazioni.

### 5.2 Requisiti verificati

- **AC-F1-01…29 (PLAN.md):** ogni criterio ha almeno un test eseguito e passato, in locale e in CI. La matrice di copertura è in F1_REPORT §3; nessun criterio risulta non superato.
- **TRACEABILITY v0.2.2:**
  - RQ-42…RQ-50 e le righe F1 di RQ-01…RQ-41 sono marcate "F1 verificato in CI" solo dove un test le copre;
  - le parti F2 e F6 restano "pianificate".
  - Eccezione: D-2.

### 5.3 Commit e branch

| Commit | Contenuto |
|---|---|
| `1f7173f` | report F1 (implementazione F1 nei commit precedenti dello stesso branch) |
| `ac7d8b0` | chiusura tecnica: allineamento documentale, test di K_top e delle commissioni LAY, controllo delle prestazioni |
| `b8a8c70` | report: esito CI della chiusura tecnica |
| **`0a7c34d`** | **K_top per ruleset (ADR-033), test e benchmark prima/dopo, chiusura documentale D1 — versione revisionata** |
| `0334a02` | report §9.6: risultati CI (solo documentazione) |
| commit successivo | questo verbale, `docs/F1_FINAL_ACCEPTANCE.md` (solo documentazione; non etichettato) |

Il branch `claude/f1-arbitrage` contiene `origin/main` (`11611f1`) ed è 21 commit avanti, comprese le fasi F0 e F1.
Non è stato eseguito nessun merge.
La PR #1 (`claude/football-quant-phase1`) non è stata toccata.

### 5.4 ADR incluse

| ADR | Stato | Note |
|---|---|---|
| ADR-001…ADR-025 | invariate | ADR-022…025 rev. 0.2.2–0.2.4 su cui si basa F1 |
| ADR-026 | PROPOSTA, non decisa | PR #1 (P8) |
| ADR-027 | PROPOSTA, non decisa | consegne UNCERTAIN, rilevante per F2 (P8) |
| ADR-028 | accettata | con nota di stato di implementazione aggiunta in fondo; decisione invariata |
| ADR-029…ADR-032 | accettate | invariate |
| ADR-033 | accettata il 2026-12-05 | K_top per ruleset completo |

### 5.5 Limiti ancora presenti

- **Solo dati simulati.** Nessuna valutazione F1 dice nulla sull'esistenza o sull'eseguibilità di opportunità reali.
- **Soglie non calibrate:** le soglie M11 e M12 sono `UNCALIBRATED_HYPOTHESIS`, quindi la distribuzione delle classi non è indicativa della realtà.
- **Solo 1X2 pre-partita** con S-A e S-B; live disabilitato.
- **Possibili opportunità perse, mai sovrastimate:** arrotondamento sull'intorno a reticolo (P2) e `K_top = 3` in ogni pool (P3).
- **Margine sul budget:** su PostgreSQL in CI il margine è di circa 2 s, con runner variabili (P7).
- **Concorrenza su SQLite:** il writer concorrente attende il commit della fase (N1). Su PostgreSQL l'inserimento è davvero concorrente.

### 5.6 Punti aperti P2–P8 (F1_PLAN §7)

| # | Punto | Stato | Quando |
|---|---|---|---|
| P2 | Arrotondamento su intorno a reticolo (≤ 8 candidati), non sulla griglia intera | aperto | ricerca globale da valutare dopo F1 |
| P3 | `K_top = 3` per (selezione, lato) | parzialmente risolto: la perdita dovuta a ruleset diversi è eliminata da ADR-033; resta il limite di 3 quote per pool | F3, con dati reali |
| P4 | Soglie M11/M12 non calibrate | aperto | F3 (OI-16) |
| P5 | Ruleset, commissioni, passi, minimi e limiti reali sconosciuti | aperto: nessuna opportunità reale può essere VALIDATED | F3 (OI-03, OI-04, OI-22) |
| P6 | Live disabilitato | aperto | OI-07 |
| P7 | Variabilità dei runner CI | aperto: avviso REGRESSION ricorrente su sqlite/3.11, margine di circa 2 s su PostgreSQL | decisione dell'utente su un eventuale margine |
| P8 | ADR-026 (PR #1) e ADR-027 (UNCERTAIN) | non decisi | decisione dell'utente; ADR-027 prima della consegna F2 |

### 5.7 Dipendenze per F3 e fasi successive

- **F2** (segnali, Notifier, dashboard minima) dipende da F1 e dalla decisione su ADR-027. Telegram arriva solo con il token dell'utente in `.env`.
- **F3** (dati reali in sola lettura) richiede:
  - F2;
  - un **confronto delle fonti approvato** dall'utente: oggi nessuna fonte è approvata e nessun acquisto è autorizzato;
  - i profili dei ruleset ADM compilati dai regolamenti (OI-03);
  - le commissioni Betfair Italia verificate (OI-04);
  - i passi e le puntate minime reali (OI-22);
  - la calibrazione delle soglie (OI-16).
  - Senza questi elementi nessuna opportunità reale può diventare VALIDATED.
- **Live** richiede la misura della latenza raggiungibile (OI-07).
- **F4** (Over/Under, BTTS) dipende da F1, e da F3 per i dati reali.
- **F5** (valutazione degli esiti) dipende da F2 e dai risultati.
- **F6** (Statistical Engine) dipende da F0 e dallo storico dei risultati; eventuali fonti storiche richiedono approvazione.

---

## 6. Discrepanze

| # | Discrepanza | Impatto | Proposta |
|---|---|---|---|
| D-1 | La testa del branch è `0334a02`, non `0a7c34d`. Il commit successivo aggiunge solo la tabella §9.6 di F1_REPORT, già consegnata con il report revisionato | Nessuno su codice, test o CI (codice identico, run `47519801079` verde). Un tag su `0a7c34d` non include né §9.6 né questo verbale | decisione dell'utente (§7) |
| D-2 | AC-F1-08 (chiavi deterministiche), AC-F1-18 (casi su SQLite e PostgreSQL) e AC-F1-22 (esempi E1–E11, E7u) sono coperti da test passati ma non compaiono in nessuna riga di TRACEABILITY | Solo documentale. La copertura è in F1_REPORT §3 (righe 29, 5 e 1) e i test sono `unit/test_opportunity_key.py`, `property/test_general_engine.py::test_n_outcomes_abstract_scenarios` e i test DB su entrambi i backend, `unit/test_examples_f1.py` | aggiungere i tre riferimenti in TRACEABILITY, previa autorizzazione; non modificato qui |
| D-3 | Avviso REGRESSION su sqlite/3.11 (+35%), entro il budget | Non bloccante; già riportato in F1_REPORT §9.6 | nessuna azione; resta in P7 |

Nessun'altra verifica differisce dal report.

---

## 7. Versionamento e tag

- **Convenzioni del repository:**
  - nessun tag esistente, né locale né su `origin`;
  - versione del pacchetto `0.2.1.dev0` in `pyproject.toml` (PEP 440, legata alla revisione dell'architettura);
  - documenti versionati internamente (ADR v0.2.5, TRACEABILITY v0.2.2).
  - Non c'è una convenzione per i tag di fase.
- **Coerenza:** un tag di fase `f1.0.0` non entra in conflitto con nessuna convenzione esistente e non modifica la versione del pacchetto. È il primo tag del repository.
- **Tag preparato:** tag annotato **`f1.0.0`** sul commit revisionato `0a7c34d5e31fb1b1c36f5a4394083ea539aabd22`.
  - È creato **solo nel repository locale** della sessione e **non è stato pubblicato** su `origin`.
  - Il container della sessione è temporaneo: se viene rimosso, il tag locale va ricreato con lo stesso comando.
- **Comandi per la pubblicazione, da eseguire solo dopo approvazione esplicita:**

  ```
  git tag -a f1.0.0 0a7c34d5e31fb1b1c36f5a4394083ea539aabd22 -m "F1 verificata in SIMULATION (ADR-033 inclusa); CI 47518834819"   # se il tag locale non esiste più
  git push origin refs/tags/f1.0.0
  ```

- **Decisione richiesta (D-1):** confermare `0a7c34d`, come da istruzione, oppure indicare un commit di sola documentazione successivo (con §9.6 e questo verbale). Il tag non viene spostato né sovrascritto senza istruzione.

---

## 8. Dichiarazione finale

**F1 è verificata in contesto SIMULATION.**
I risultati di F1 sono teorici, in unità teoriche, su quote e bookmaker simulati.
F1 **non certifica l'esistenza né l'eseguibilità di opportunità reali** e non produce segnali operativi.
Nessuna classe VALIDATED ottenuta in F1 ha valore su bookmaker reali.

Non sono stati:
- collegati provider reali, bookmaker, API, account o credenziali;
- acquistati servizi;
- eseguiti merge;
- implementate funzionalità F2.

---

## Stato della revisione 1 (storico)

**REQUIRES_USER_DECISION**

Tutti i dieci controlli sono superati.
Prima del rilascio servono tre decisioni esplicite dell'utente:
1. il commit da etichettare (D-1; preparato su `0a7c34d`);
2. la pubblicazione del tag;
3. l'eventuale completamento di TRACEABILITY (D-2).

Nessun merge o altra operazione definitiva sarà eseguita senza approvazione.

---

## 9. Revisione 2 — chiusura (2026-12-05)

Operazioni autorizzate dall'utente: risoluzione di D-1 e D-2, verifiche finali, preparazione del tag `f1.0.0` sul commit definitivo, senza pubblicazione e senza merge.
Il testo delle sezioni 1–8 è conservato come revisione 1.

### 9.1 D-2 — risolta

`TRACEABILITY.md` v0.2.3 aggiunge tre righe nuove, che collegano ogni criterio solo a test già esistenti:

| Riga | Criterio | Test già esistenti |
|---|---|---|
| RQ-51 | AC-F1-08 | `unit/test_opportunity_key.py` (2 test) |
| RQ-52 | AC-F1-18 | righe 5, 8–10, 11, 13, 14, 16, 17 della matrice F1_PLAN §4 (dettaglio sotto) |
| RQ-53 | AC-F1-22 | `unit/test_examples_f1.py` (23 casi) |

Per RQ-52:
- **Test con DB**, su SQLite e PostgreSQL tramite la fixture `db`: `test_solver_failure`, `test_margins`, `test_capacity`, `test_leg_unavailable`, `test_concurrent_quote_change`, `test_postponed`.
- **Test puri**, che il piano marca senza DB: `test_n_outcomes_abstract_scenarios`, `test_fee_bases`.

Nessun requisito, test o stato precedente è stato modificato e non è stato aggiunto nessun test.

Verifica locale (Python 3.13, SQLite e PostgreSQL 16): gli 83 casi di questi file passano tutti, 0 falliti.
Per ogni file con DB il numero di casi SQLite è uguale a quello PostgreSQL:

| File | SQLite | PostgreSQL |
|---|---|---|
| `test_solver_failure` | 7 | 7 |
| `test_margins` | 5 | 5 |
| `test_capacity` | 5 | 5 |
| `test_leg_unavailable` | 5 | 5 |
| `test_concurrent_quote_change` | 1 | 1 |
| `test_postponed` | 3 | 3 |

### 9.2 D-1 — testa del branch e commit definitivo

- **Testa verificata** prima di questa revisione: `6d3ad8a`, allineata a `origin/claude/f1-arbitrage`.
- **Commit definitivo:** il commit che introduce questa revisione 2 del verbale e TRACEABILITY v0.2.3. Contiene:
  - F1_REPORT aggiornato (§9.6);
  - F1_FINAL_ACCEPTANCE;
  - TRACEABILITY completata.
- **Hash:** un documento non può contenere l'hash del commit che lo introduce, quindi l'hash è riportato nel riepilogo di consegna.
- **Dal commit revisionato `0a7c34d` al commit definitivo cambiano solo:**
  - `docs/F1_REPORT.md`;
  - `docs/F1_FINAL_ACCEPTANCE.md`;
  - `docs/TRACEABILITY.md`.
- **Non sono modificati** `src/`, `tests/`, `.github/` e `pyproject.toml`.

### 9.3 Nuova evidenza: superamento del budget in CI sul codice di F1 (BLOCCANTE)

La run CI `47522486361` sul commit `6d3ad8a`, che contiene solo documentazione e ha codice identico a `0a7c34d`, è **fallita**.

**Esito per job**

| Job | Esito | Dettaglio |
|---|---|---|
| `lint` | success | — |
| `sqlite` 3.11 / 3.12 / 3.13 | success | 942 passati, 1 saltato; R1 692 ricostruite, 0 differenze; audit `ok: true` |
| `postgres` | **failure** | 1 fallito, 1116 passati, 1 saltato |
| `determinism` | skipped | dipende dal job `postgres` |

**Test fallito**

- Test: `performance/test_decision_budget.py::test_decision_phase_performance[postgresql]`, mondo di riferimento.
- Errore: `DECISION_BUDGET_EXCEEDED: 10.003 s > 10 s`.
- La fase decisionale ha superato il budget vincolante di ADR-032 di 3 ms e il ciclo è stato registrato FAILED, come previsto da ADR-032.
- Il controllo delle prestazioni del job ha poi segnalato `nessuna misura PostgreSQL`.

**Velocità del runner** rispetto alla run verde `47518834819`, sugli stessi test:

| Misura | Run verde `47518834819` | Run `47522486361` |
|---|---|---|
| Durata della suite `postgres` | 493 s | 740 s |
| PostgreSQL, ruleset misti: massimo | 3,71 s | 6,22 s |
| SQLite 3.12 nel job `postgres`, riferimento: massimo | 5,53 s | 8,05 s (NEAR_BUDGET) |

**Lettura**
- Il codice non è cambiato: la differenza nasce dalla velocità del runner (P7).
- Il margine di circa 2 s dichiarato in §3.4 non basta su un runner standard lento.
- Su un runner di questo tipo, il profilo di riferimento può superare il budget di 10 s su PostgreSQL.
- Il meccanismo di sicurezza di ADR-032 ha funzionato: il ciclo fallisce senza scrivere decisioni parziali.
- Il criterio AC-F1-10 (budget sul profilo di riferimento) **non è però garantito su ogni runner CI**.

Non ho rieseguito la CI per ottenere un esito verde: il superamento è un'evidenza da valutare, non un errore da nascondere.
Il codice, le soglie e il budget non sono stati modificati, come da istruzione.

### 9.4 Tag

- **Tag preesistente:** il repository locale della sessione contiene già un tag annotato `f1.0.0` sul commit `0a7c34d`.
  - L'ho creato nella revisione 1 come preparazione.
  - Non è pubblicato: `origin` non ha tag.
- **Tag non preparato:** l'istruzione vieta di spostare o sovrascrivere tag esistenti, quindi `f1.0.0` **non è stato preparato sul commit definitivo**.
- **Per farlo serve un'autorizzazione esplicita** a rimuovere il tag locale non pubblicato:

  ```
  git tag -d f1.0.0
  git tag -a f1.0.0 <commit definitivo> -m "F1 verificata in SIMULATION (ADR-033 inclusa)"
  ```

- Anche con questa autorizzazione, il tag andrebbe preparato solo dopo una CI verde sul commit definitivo e dopo una decisione su §9.3.

### 9.5 Decisioni richieste all'utente

1. **Esito di §9.3**, una tra:
   - accettare il superamento come variabilità del runner (P7) e richiedere una nuova run CI verde sul commit definitivo;
   - autorizzare un intervento sulle prestazioni della fase decisionale;
   - decidere un margine o un runner dedicato per la misura.
   - ADR-032 e le soglie restano invariati fino a una decisione.
2. **Tag:** autorizzare la rimozione del tag locale `f1.0.0` su `0a7c34d`, mai pubblicato, e la sua ricreazione sul commit definitivo.

---

## Stato finale (revisione 2)

**BLOCKED**

Cause:
- **(a)** la CI sul codice di F1 non è verde in modo stabile: il budget di 10 s è stato superato su PostgreSQL nella run `47522486361` (§9.3);
- **(b)** il tag `f1.0.0` esiste già localmente su `0a7c34d` e non può essere spostato senza autorizzazione (§9.4).

D-1 e D-2 sono risolte.
Nessun tag pubblicato, nessun merge, nessuna modifica a codice, test, CI o soglie; F2 non è stata avviata.

---

## 10. Revisione 3 — integrazione dell'ottimizzazione delle prestazioni (2026-12-05)

Revisione richiesta dall'approvazione dell'utente del rapporto F1_PERFORMANCE_OPTIMIZATION_REPORT:
integrazione di C1 + C2 + I2 (commit `86b00fb` del branch `claude/f1-perf-optimization`) in `claude/f1-arbitrage`.
Risponde alla decisione 1 di §9.5 ("autorizzare un intervento sulle prestazioni della fase decisionale").

### 10.1 Integrazione

| Voce | Valore |
|---|---|
| Base | `716804e` (testa di `claude/f1-arbitrage`, allineata a `origin`, working tree pulito) |
| Modo | avanzamento rapido (`git merge --ff-only`): i commit `985cb20` (C1), `c41e25a` (C2), `86b00fb` (I2) sono integrati senza modifiche |
| Commit definitivo | il commit che introduce questa revisione 3 (aggiorna solo `docs/F1_REPORT.md` §10 e questo verbale); l'hash è nel riepilogo di consegna, per la stessa ragione di §9.2 |
| Da `716804e` al commit definitivo | `src/football_quant/arbitrage/phase.py`, `src/football_quant/lineage/decisions.py`, `tests/persist_legacy.py` e `tests/integration/test_persist_batch_equivalence.py` (nuovi), `.github/scripts/runner_info.py` (nuovo), `.github/workflows/ci.yml`, `docs/F1_REPORT.md`, `docs/F1_FINAL_ACCEPTANCE.md` |
| C3 | non applicato |
| TRACEABILITY | invariata (v0.2.3): nessun requisito nuovo o modificato; AC-F1-10 resta collegato a RQ-49 e ai test di prestazioni esistenti |

**Non modificati:** payoff, commissioni, arrotondamenti, classificazioni, soglie, solutore, regole dei ruleset,
K_top e ADR-033, budget di 10 s, AC-F1-10 e ADR-032, asserzioni dei test esistenti.

### 10.2 Equivalenza e verifiche

Dettagli in F1_REPORT §10.2. In sintesi:

- dump completo di 40 tabelle, R1 e audit identici a `716804e` su SQLite e PostgreSQL, 4 carichi;
- digest di determinismo invariati: `rich` = `dccd82154d9d…715ad66c` (278), `rich_mixed_rulesets` = `f80f1d03508a…c188a5fe8c` (254);
- test di equivalenza nel repository, con controllo di mutazione;
- rollback e budget di ADR-032 (`DECISION_BUDGET_EXCEEDED`, ciclo FAILED senza scritture parziali): test esistenti superati, invariati.

### 10.3 Effetto su §9.3 (superamento del budget)

| Misura, PostgreSQL riferimento in CI | Prima (`0a7c34d`…`716804e`) | Dopo (`86b00fb`, run `47543408433`, 3 tentativi) |
|---|---|---|
| Massimo | 6,97–9,74 s, una run oltre 10 s (FAILED) | 3,53 / 3,67 / 5,15 s |
| % del budget, caso peggiore | > 100% | 52% (runner lento Xeon 8573C a 3,0 GHz) |

La causa di §9.3 (variabilità della velocità dei runner, P7) resta, ma il caso peggiore osservato passa da oltre il
budget a circa metà del budget, con lo stesso criterio AC-F1-10 e lo stesso budget di ADR-032.
La causa (a) del blocco della revisione 2 è risolta, a condizione di una CI verde sul commit definitivo
(riportata nel riepilogo di consegna).

### 10.4 Tag

Invariato rispetto a §9.4: `f1.0.0` resta locale su `0a7c34d`, non pubblicato, non spostato.
Per il rilascio serve l'autorizzazione a rimuoverlo e ricrearlo sul commit definitivo, poi a pubblicarlo.

---

## Stato finale (revisione 3)

**READY_FOR_F1_RELEASE**, subordinato alla CI verde sul commit definitivo (riepilogo di consegna).

- Causa (a) della revisione 2: risolta dall'ottimizzazione (§10.3).
- Causa (b): il tag richiede ancora l'autorizzazione dell'utente (§10.4); non è un difetto della versione.

Nessun merge su `main`, nessun tag pubblicato o spostato, F2 non avviata.
