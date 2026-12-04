# F1 — Piano e decisioni matematiche (rev. 2)

Data: 2026-12-04 · Base: F0 approvata · Architettura v0.2.1 + ADR rev. 0.2.2.
**Stato: piano rivisto in attesa di approvazione esplicita. Nessun codice F1 è stato scritto.**

Perimetro: arbitraggio 1X2 (tempo regolamentare) in **contesto SIMULATION**, con risultati teorici
in unità teoriche. F1 non comprende:
- bookmaker reali, API reali, acquisti o abbonamenti, credenziali;
- scommesse, collegamenti a conti di gioco;
- segnali operativi, notifiche Telegram, dashboard, qualunque parte di F2.

---

## 0. Decisioni recepite (revisione dell'utente)

| # | Decisione | Esito | Dove |
|---|---|---|---|
| 1 | Solutore interno in razionali esatti; certificato primale-duale; degenerazione deterministica; nessun float | Approvato | ADR-028, ADR-023 rev., ADR-024 rev., §M1–M2 |
| 2 | Equivalenza stretta dei ruleset; nessuna equivalenza dedotta | Approvato | ADR-011 rev., §M5 |
| 3 | Unità teoriche (T = 100); valuta e conversione solo come parametri espliciti; vincoli di capacità separati | Modificato come richiesto | ADR-029, ADR-022 rev., §M7 |
| 4 | Regime SIMULATION separato da ADM; licenza simulata con stato distinto; mai "opportunità reale verificata" | Modificato come richiesto | ADR-013 rev., §M13 |
| 5 | Solo S-A e S-B; ogni altra struttura rifiutata esplicitamente | Approvato con perimetro | ADR-030, §M9 |
| 6 | Soglie configurabili, versionate, nella lineage, marcate come ipotesi non calibrate | Approvato con vincoli | ADR-031, §M11–M12 |
| 7 | ≤ 10 s con specifica di hardware, carico, misura e superamento | Approvato con specifica | ADR-032, §M15 |
| 8 | Grandezze distinte; profitto sempre ricalcolato sulle puntate arrotondate; enumerazione completa dimostrata | Precisato | §1, §M8 |
| 9 | Esempi e test aggiuntivi su SQLite e PostgreSQL | Aggiunti | §2, §4 |
| 10 | Confini del progetto | Confermati | intestazione, AC-F1-21 |

---

## 1. Formule

### 1.1 Notazione

- Evento `e`, mercato 1X2 FT_REGULAR.
- Scenari principali `Ω_main = {H, D, A}`; scenari irregolari `Ω_irr` dal ruleset (§M4).
- Gambe `j = 1…n`. Ogni gamba ha:
  - lato `σ_j ∈ {BACK, LAY}`, quota `o_j > 1` (Decimal → Fraction esatta);
  - puntata `s_j ≥ 0` in unità teoriche (per una LAY: la puntata del giocatore accettata);
  - esito della selezione nello scenario `ω`: `r_j(ω) ∈ {WIN, LOSS, VOID, HALF_WIN, HALF_LOSS}`, dal ruleset.
- `T = 100` unità teoriche: capitale impegnato di riferimento (ADR-029).

### 1.2 Grandezze distinte

| Grandezza | Formula |
|---|---|
| Puntate BACK | `s_j`, per `σ_j = BACK` |
| Puntata LAY accettata | `s_j`, per `σ_j = LAY` |
| Liability LAY | `L_j = s_j (o_j − 1)` |
| Capitale impegnato | `K = Σ_{BACK} s_j + Σ_{LAY} L_j = Σ_j k_j s_j`, con `k_j = 1` (BACK) e `k_j = o_j − 1` (LAY) |
| Payoff di gamba | `π_j(ω) = b_j(ω) · s_j`, coefficienti in tabella 1.3 |
| Payoff lordo dello scenario | `G(ω) = Σ_j π_j(ω)` |
| Commissione per operazione | `F_op(ω) = Σ_{j ∈ OP} φ_j(ω)` (tabella 1.4) |
| Commissione sul netto positivo del mercato | `F_mkt(ω) = Σ_g c_g · max(0, Σ_{j∈g} π_j(ω))`, con `g` = (exchange, evento, mercato, periodo) |
| Costi fissi noti | `C(ω)` (nessuno in F1: 0) |
| Profitto netto dello scenario | `N(ω) = G(ω) − F_op(ω) − F_mkt(ω) − C(ω)` |
| Profitto netto minimo | `P_min = min_{ω ∈ Ω_main} N(ω)` |
| ROI netto | `P_min / K` |

### 1.3 Coefficienti di payoff `b_j(ω)`

| `r_j(ω)` | BACK | LAY |
|---|---|---|
| WIN | `o_j − 1` | `−(o_j − 1)` |
| LOSS | `−1` | `+1` |
| VOID | `0` | `0` |
| HALF_WIN | `(o_j − 1)/2` | `−(o_j − 1)/2` |
| HALF_LOSS | `−1/2` | `+1/2` |

Per una LAY, "WIN" e "LOSS" si riferiscono alla selezione, non al giocatore: la LAY perde
`L_j` se la selezione vince.

### 1.4 Commissioni per operazione `φ_j(ω)`

La fee schedule vale per bookmaker, operazione (BACK/LAY) e periodo. Aliquote BACK e LAY distinte.

| Base | `φ_j(ω)` | Linearità |
|---|---|---|
| `WINNINGS_PER_BET` | `c_j · max(0, π_j(ω))` = `c_j · max(0, b_j(ω)) · s_j` | lineare: il segno di `b_j(ω)` è noto per esito |
| `STAKE` | `c_j · s_j` se `r_j(ω) ≠ VOID`; se VOID, secondo il campo obbligatorio `stake_fee_on_void ∈ {CHARGED, REFUNDED}` della schedule | lineare |
| `NONE` | `0` | — |
| `NET_MARKET_WINNINGS` | non per gamba: entra in `F_mkt` | lineare a tratti (§1.6) |

- `min_fee > 0` non è lineare: è ignorata dal solutore e applicata nel ricalcolo in Decimal (flag `MIN_FEE_APPLIED` se cambia il risultato). Nei profili simulati F1 vale `min_fee = 0`.
- Schedule assente o campo obbligatorio mancante ⇒ `FEES = UNKNOWN` (bloccante).

### 1.5 Motore semplificato all-BACK (S-A senza commissioni di mercato condivise)

Condizioni d'uso (ARCHITECTURE §3.3.2); fuori da queste il motore **solleva un errore**:
- tre gambe BACK su H, D, A distinti;
- esiti solo WIN/LOSS;
- commissioni `WINNINGS_PER_BET` o `NONE`, oppure `NET_MARKET_WINNINGS` con una sola gamba per gruppo.

```
o'_j = 1 + (o_j − 1)(1 − c_j)        (o'_j = o_j senza commissione)
S = Σ_j 1/o_j         S_net = Σ_j 1/o'_j
s_j = T · (1/o'_j) / S_net           (puntate esatte, razionali)
t*_lordo = T (1/S − 1)               gross_positive ⇔ S < 1
t*_netto (prima dell'arrotondamento) = T (1/S_net − 1)
```

### 1.6 Motore generale: programma lineare primale (P)

Variabili:
- `s ∈ ℚⁿ_{≥0}`;
- `f_{g,ω} ≥ 0` per ogni gruppo `NET_MARKET_WINNINGS` e scenario;
- `t ∈ ℚ` libero.

Con `a_j(ω) = b_j(ω) − (coefficiente di φ_j(ω))`:

```
(P)  max t
     t − Σ_j a_j(ω) s_j + Σ_g f_{g,ω}   ≤ −C(ω)        ∀ ω ∈ Ω_main         [moltiplicatore y_ω]
     Σ_{j∈g} c_g b_j(ω) s_j − f_{g,ω}   ≤ 0            ∀ g, ω               [moltiplicatore z_{g,ω}]
     Σ_j k_j s_j                        = T                                 [moltiplicatore μ]
     s ≥ 0, f ≥ 0
```

**Profitto lordo**: stesso programma con `c = 0` e `C = 0`, senza `f` ⇒ `t*_lordo`;
`gross_positive ⇔ t*_lordo > 0`, confronto stretto in razionali esatti.

### 1.7 Programma duale (D) e certificato

```
(D)  min  T μ − Σ_ω C(ω) y_ω
     Σ_ω y_ω = 1                                                          (colonna t, libera)
     −Σ_ω a_j(ω) y_ω + Σ_{g∋j, ω} c_g b_j(ω) z_{g,ω} + k_j μ ≥ 0     ∀ j  (colonne s_j ≥ 0)
     y_ω − z_{g,ω} ≥ 0                                               ∀ g, ω  (colonne f ≥ 0)
     y ≥ 0, z ≥ 0, μ libero
```

`y` è una distribuzione sugli scenari: lo scenario "peggiore" pesato. **Certificato di ottimalità**,
verificato in razionali esatti per ogni soluzione:
1. ammissibilità primale di `(s*, f*, t*)`;
2. ammissibilità duale di `(y*, z*, μ*)`;
3. `t* = T μ* − Σ C y*`, uguaglianza esatta.

Certificato non verificato ⇒ esito `CERTIFICATE_FAILED` ⇒ `SOLVER = UNKNOWN`. La formulazione del duale
è stata verificata sugli esempi E2, E3, E4 ed E8 (§2): valori primale e duale identici come frazioni.

### 1.8 Determinismo, degenerazione, esiti del solutore (ADR-028)

- **Ordine canonico**: gambe ordinate per (selezione, lato, codice bookmaker, `fact_uid`), scenari in ordine H, D, A, poi gli irregolari in ordine alfabetico. Il risultato è invariante all'ordine di ingresso (P9).
- **Simplesso a due fasi con regola di Bland**: la terminazione è garantita anche con basi degeneri.
- **Ottimi multipli**: secondo stadio con `t = t*` fissato, `max Σ_{ω∈Ω_main} N(ω)`. Se resta un pareggio decide la base finale di Bland, che è deterministica.
- **Ammissibilità e limitatezza per costruzione**: `T > 0` e `k_j > 0` rendono (P) sempre ammissibile, e `s` è limitato da `Σ k_j s_j = T`, quindi (P) è sempre limitato. INFEASIBLE o UNBOUNDED indicano un errore di costruzione: vengono registrati come tali.
- **Esiti non ottimali**: INFEASIBLE, UNBOUNDED, ITERATION_LIMIT (limite configurabile, 500 pivot) e CERTIFICATE_FAILED ⇒ `SOLVER = UNKNOWN` ⇒ **nessuna opportunità** nuova; un'istanza aperta riceve THEORETICAL / `CHECK_UNKNOWN`; mai VALIDATED.
- **Gamba con puntata ottima nulla**: la struttura non è realizzata ⇒ `COVERAGE = INCOMPLETE` ⇒ nessuna opportunità.

### 1.9 Arrotondamento (enumerazione completa)

- Ogni gamba ha passo `δ_j > 0` e minimo `m_j ≥ 0` in unità teoriche (§M7). Passo ignoto ⇒ `δ_j = 0,01` e WARN; minimo ignoto ⇒ `m_j = 0` e WARN.
- **Insieme dei candidati**: `C = Π_j { ⌊s*_j/δ_j⌋ δ_j , ⌈s*_j/δ_j⌉ δ_j }`, con i duplicati rimossi quando `s*_j` è già sulla griglia.
- **Dimostrazione di copertura**: per ADR-030 `n ∈ {2, 3}` (S-B 2 gambe, S-A 3 gambe), quindi `|C| ≤ 2³ = 8 ≤ 64`. L'enumerazione è sempre completa sull'insieme definito. Una guardia esplicita restituisce `ROUNDING = UNKNOWN` (mai VALIDATED) se `n > 6` o se un candidato non può essere valutato. Nessun troncamento silenzioso.
- **Candidato ammissibile**: ogni gamba della struttura ha `ŝ_j > 0`, oppure `ŝ_j ≥ m_j` se `m_j` è noto. Se `ŝ_j = 0` la struttura non è realizzata e il candidato si scarta.
- **Scelta**: il candidato ammissibile con `P̂_min` massimo (AC-F1-16); a parità vince `K̂` minore, poi l'ordine lessicografico delle puntate.
- **Valori salvati, sempre ricalcolati in Decimal sulle puntate arrotondate**: `N̂(ω)` per ogni scenario (MAIN e IRREGULAR), `P̂_min`, `K̂`, ROI. Vengono salvati anche tutti i candidati valutati, con il loro `P̂_min` o il motivo di esclusione.
- `net_positive ⇔ P̂_min > 0` (stretto). Nessun candidato ammissibile ⇒ `NET_PROFIT = FAIL` (con `MIN_STAKE = FAIL` se la causa è il minimo).
- **Limite dichiarato**: `C` è l'intorno a reticolo dell'ottimo continuo, non la ricerca globale su tutta la griglia. Le conseguenze possono solo essere conservative, cioè un'opportunità persa, mai un profitto sovrastimato: ogni valore salvato è calcolato su puntate effettive.

### 1.10 Copertura e scenari irregolari

`COVERAGE = COMPLETE` ⇔ valgono tutte le condizioni seguenti:
- `Ω_main` è una partizione (property test);
- `r_j(ω)` è definito per ogni `j` e ogni `ω ∈ Ω_main ∪ Ω_irr`;
- la struttura è S-A o S-B;
- nessuna gamba ha puntata nulla.

Inoltre `IRREGULAR = PASS` ⇔ `N̂(ω) ≥ 0` per ogni `ω ∈ Ω_irr`. Le sigle:
- `UNKNOWN`: un esito non è definito;
- `INCOMPLETE`: la struttura non copre `Ω_main`. Non nasce nessuna opportunità.

### 1.11 Identità LAY ↔ BACK complementare (property P3)

Una LAY a quota `o` con commissione `c` sul netto di mercato, unica gamba nel suo gruppo, equivale a
una BACK sull'esito complementare con quota effettiva `1 + (1 − c)/(o − 1)`.

### 1.12 Classificazione (tabella di ARCHITECTURE §3.3.5, invariata)

Classe ammessa solo se `gross_positive ∧ net_positive ∧ (tutti i controlli bloccanti = PASS)`:
- VALIDATED senza indizi di anomalia;
- SUSPICIOUS con indizi di anomalia.

Altrimenti:
- THEORETICAL (`NET_NOT_POSITIVE` / `CHECK_FAILED` / `CHECK_UNKNOWN`);
- EXPIRED per un'istanza aperta;
- nessuna registrazione se non è lordo e non c'è un'istanza aperta.

Vincolo CHECK nel database: `class ∉ {VALIDATED, SUSPICIOUS} ∨ (gross_positive ∧ net_positive)`.
In F1, inoltre, ogni valutazione ha `context = 'SIMULATION'` e `real_world_eligible = false`
(vincolo CHECK).

---

## 2. Esempi numerici verificati

Gli esempi sono calcolati in razionali esatti da uno **script di verifica indipendente**: enumerazione
esaustiva dei vertici del programma lineare, eseguita nello scratchpad della sessione, non nel
repository e non codice F1. Sono mostrati a 6 decimali, con il valore esatto dove serve. Tutte le
quote sono inventate a scopo illustrativo. Esempi E2, E3, E4 ed E8: primale = duale come frazioni.
`T = 100`, unità teoriche.

**E1 — S-A senza commissioni (= A1).**
- Quote: 2,10 / 3,60 / 4,20; `S = 0,992063`.
- Puntate: 48 / 28 / 24; `N(ω) = 0,800000` in ogni scenario; ROI 0,008.
- Passo 1: le puntate sono già sulla griglia, un solo candidato, `P̂_min = 0,80`.
- Motore semplificato e generale coincidono esattamente: `t* = 4/5`.

**E2 — S-A con commissione, lordo positivo e netto negativo (= A2).** Gamba D BACK su exchange al 5% sul netto di mercato, unica nel gruppo.
- Lordo: `t*_lordo = 4/5 = 0,800000` ⇒ `gross_positive`.
- Netto ottimo: `t* = −120/487 = −0,246407` (ROI −0,002464).
- Puntate: 47,501711 / 28,747433 / 23,750856.
- Scenario D: `G = 3,490760`, `F_mkt = 3,737166`, `N = −0,246407`.
- Motore semplificato con `o' = 3,47`: `T(1/S_net − 1) = −120/487`, identico.
- Con base `WINNINGS_PER_BET` (E2b) il risultato è identico, come atteso per una sola gamba.
- ⇒ THEORETICAL / `NET_NOT_POSITIVE`, **mai VALIDATED**.

**E3 — Base della commissione (A4 all'ottimo).** "1" 2,10 su bookmaker; "X" 3,70 e "2" 4,50 BACK sullo **stesso** mercato dell'exchange, 5%.

| | Puntate | `P_min` |
|---|---|---|
| Puntate fisse 48 / 28 / 24, base corretta (netto di mercato) | — | 0,80 |
| Puntate fisse 48 / 28 / 24, base sbagliata (per puntata) | — | −0,18 |
| Ottimo, base netto di mercato | 48,516332 / 28,253233 / 23,230436 | `25210/13379 = 1,884296` |
| Ottimo, base per puntata | 48,201844 / 28,393793 / 23,404363 | 1,223872 |

Lordo `t*_lordo = 3,232950`. Il motore semplificato non si applica: due gambe nello stesso gruppo.

**E4 — S-B BACK + LAY con liability (= A3, normalizzato a K = 100).**
- BACK "1" a 2,20 (senza commissione) e LAY "1" a 2,10 su exchange, 5% sul netto di mercato.
- Ottimo: `s_BACK = 45,861298`, `s_LAY = 49,217002`, **liability `L = 49,217002 × 1,10 = 54,138702`**, `K = 45,861298 + 54,138702 = 100`.
- `N = 400/447 = 0,894855` in H, D e A. Scenari D e A: `G = 3,355705`, `F_mkt = 2,460850`.
- ROI 0,008949, uguale all'identità LAY ↔ BACK complementare (quota effettiva 1,863636).
- Passo 0,01, quattro candidati con `P̂_min` 0,889500 / **0,890000** / 0,879500 / 0,889000.
- Scelta: 45,86 / 49,22 (liability 54,142, `K̂ = 100,002`), `P̂_min = 0,890000`.
- Gli scenari D e A danno vincoli identici (degenerazione): i pesi duali tra D e A non sono unici; il primale sì.

**E5 — Arrotondamento che peggiora e ricerca che recupera (= A5).**
- Quote 2,05 / 3,70 / 4,30; `t* = 0,945528`.
- Passo 1, otto candidati: il più vicino 49 / 27 / 23 dà −0,10; il migliore 50 / 28 / 24 (`K̂ = 102`) dà **+0,50**.

**E6 — Arrotondamento che annulla un arbitraggio teorico.**
- Quote 2,00 / 3,60 / 4,55: `t*_lordo = t*_netto = 200/817 = 0,244798` ⇒ `gross_positive`.
- Passo 1, otto candidati:

| Puntate | `P̂_min` |
|---|---|
| 50 / 27 / 22 | −1,80 |
| 50 / 27 / 23 | −2,80 |
| 50 / 28 / 22 | **0,00** |
| 50 / 28 / 23 | −1,00 |
| 51 / 27 / 22 | −2,80 |
| 51 / 27 / 23 | −3,80 |
| 51 / 28 / 22 | −0,90 |
| 51 / 28 / 23 | −1,20 |

- Massimo = 0 ⇒ `net_positive` falso (confronto stretto) ⇒ THEORETICAL / `NET_NOT_POSITIVE`.

**E7 — Puntata minima.**
- Quote di E1, passo 1, minimo 25 sulla gamba "2": l'unico candidato (48 / 28 / 24) ha 24 < 25 ⇒ inammissibile.
- ⇒ `MIN_STAKE = FAIL`, `NET_PROFIT = FAIL` ⇒ THEORETICAL.

**E8 — S-B lordo positivo, netto negativo.**
- BACK 2,20 e LAY 2,16 al 5%.
- Lordo `t*_lordo = 500/589 = 0,848896`.
- Netto `t* = −1000/2331 = −0,429000` (liability 54,740455), uguale all'identità complementare.
- ⇒ THEORETICAL / `NET_NOT_POSITIVE`.

**E9 — Quote identiche (degenere).** 3,00 / 3,00 / 3,00: `S = 1` esatto, `t* = 0` ⇒ nessun arbitraggio, niente registrato.

**E10 — S-B senza margine (degenere).** BACK 2,00 e LAY 2,00 senza commissioni: `t* = 0`, puntate 50 / 50, liability 50 ⇒ nessun arbitraggio.

**E11 — Margine negativo.** 1,25 / 6,00 / 15,00: `S = 1,033333`, `t* = −3,225806` ⇒ nessun arbitraggio.

---

## 3. Specifiche di implementazione (M1–M15)

**M1 Aritmetica.**
- Decimal → `Fraction` esatta; float rifiutati con errore.
- Ritorno in Decimal solo sulle puntate a griglia (esatte) e per i profitti ricalcolati (esatti).
- I valori razionali non decimali, come `t*`, si salvano come `p/q` nel payload canonico e come Decimal quantizzato a 10 cifre (ROUND_HALF_EVEN) solo per la visualizzazione. Le decisioni usano sempre il valore esatto.
- Un test di architettura vieta `float` nei moduli del motore.

**M2 Solutore.** §1.6–1.8. Il simplesso è validato contro l'enumerazione dei vertici su ≥ 500 problemi casuali, inclusi generatori degeneri: quote uguali, vincoli duplicati, commissioni nulle, aliquote al 100%.

**M3 Motori.** §1.5–1.6. Il motore semplificato rifiuta ogni LAY con errore di programma. Un test di
architettura verifica che il modulo semplificato non accetti il lato LAY.

**M4 Scenari.**
- `Ω_main(1X2) = {H, D, A}`, partizione dei punteggi 0..20 × 0..20 verificata da property test.
- `Ω_irr` dai campi del ruleset: `POSTPONED_VOID`, `ABANDONED_VOID`, `ABANDONED_RESULT_STANDS`.

**M5 Ruleset (ADR-011).** Si confronta la forma canonica completa, non solo l'hash. Campi
obbligatori: periodo, supplementari, regola e termine di rinvio, regola e soglia di abbandono, push.
Ruleset assente o incompleto ⇒ UNKNOWN o FAIL ⇒ mai VALIDATED. In simulazione: almeno tre profili
`SIMULATION`, di cui due che differiscono solo per il termine del rinvio, per verificare che nessuna
equivalenza venga dedotta.

**M6 Commissioni.** §1.4 e ADR-012.

**M7 Unità e vincoli di capacità (ADR-029, ADR-022).**
- Quattro vincoli separati per bookmaker o quota, ognuno con `{valore, denominazione, stato, fonte}`:
  - passo di puntata;
  - puntata minima;
  - puntata massima (limite);
  - liquidità disponibile (exchange; per una LAY si confronta la puntata accettata `s_j`, mentre la liability è mostrata separatamente).
- Denominazione `SIM_UNITS` (profili simulati) oppure una valuta; in F1 solo `SIM_UNITS`.
- Conversione da valuta a unità solo con `unit_value` dichiarato in `config_version`; senza dichiarazione il vincolo è UNKNOWN.
- Esiti:
  - liquidità nota insufficiente ⇒ `LIQUIDITY = FAIL`;
  - limite noto insufficiente ⇒ `LIMIT = FAIL`;
  - liquidità o limite ignoti ⇒ WARN "capacità non nota".

**M8 Arrotondamento.** §1.9.

**M9 Strutture (ADR-030).**
- Il classificatore restituisce S-A, S-B oppure `UNSUPPORTED_STRUCTURE` ⇒ errore esplicito, nessun output.
- Strutture rifiutate (elenco testato):
  - 2 BACK + 1 LAY;
  - 4 gambe;
  - LAY isolata;
  - BACK e LAY su selezioni diverse;
  - LAY su bookmaker non exchange;
  - due BACK sulla stessa selezione;
  - S-A con un esito mancante (⇒ `INCOMPLETE`).
- Esclusione a monte, prima di formare le combinazioni:
  - mercato disabilitato;
  - bookmaker UNAVAILABLE, REFERENCE o DISABLED come gamba;
  - ruleset non identico;
  - natura non ammessa;
  - evento non pre-partita.
- Le quote sospese, obsolete o non allineate restano nel pool: diventano THEORETICAL / `CHECK_FAILED`, oppure EXPIRED se c'è un'istanza aperta.
- **Selezione dichiarata, non silenziosa**: per (selezione, lato) si prendono le migliori `K_top = 3` quote per quota effettiva, con pareggi risolti da (codice bookmaker, `fact_uid`). Il numero di quote escluse da `K_top` è salvato nella valutazione (`candidates_excluded_by_k_top`). Effetto possibile: solo un'opportunità persa, mai una falsa opportunità.

**M10 Classificazione e istanze.**
- §1.12.
- `opportunity_key` = hash canonico di (evento, mercato, periodo, struttura, gambe ordinate come (bookmaker, selezione, lato)).
- Istanza aperta fino a EXPIRED.
- Controlli bloccanti:
  - identità ed evento;
  - stato dell'evento;
  - `RULESET`, `COVERAGE`, `IRREGULAR`, `FEES`;
  - natura;
  - `FRESHNESS`, `ALIGNMENT`, `CLOCK_SKEW`, `AVAILABILITY`;
  - `ROLE`, `LICENSE_REGIME`;
  - `SOLVER`, `ROUNDING`, `LIQUIDITY`, `LIMIT`, `MIN_STAKE`;
  - `NET_PROFIT`.
- Controlli non bloccanti (WARN): capacità non nota, passo o minimo ignoti, disponibilità operativa UNKNOWN o LIMITED.

**M11 Validazione temporale (ADR-031, ipotesi non calibrate).**
- Età alla fonte `≤ 120 s`; età della copia `≤ 180 s`; allineamento tra le gambe `≤ 30 s`; pre-partita `≤ kickoff − 60 s`. Il live è disabilitato.
- `observed_at` mancante ⇒ `FRESHNESS = UNKNOWN`; `CLOCK_SKEW` ⇒ FAIL; quota SUSPENDED ⇒ `AVAILABILITY = FAIL`.
- Quote che cambiano durante il calcolo: vale solo `as_of(decision_at)`.
- Evento rinviato (POSTPONED): nessuna nuova opportunità; un'istanza aperta ⇒ EXPIRED / `EVENT_STATE`.

**M12 Anomalie (ADR-031, ipotesi non calibrate).**
- ROI netto > 5%;
- quota oltre il 20% dalla mediana di ≥ 3 bookmaker;
- vantaggio da un solo bookmaker fuori consenso;
- salto della quota > 15% in 10 minuti.

**M13 Regimi di licenza (ADR-013).**
- Bookmaker reale ↔ regime ADM e stati VERIFIED_*/NOT_LICENSED/UNVERIFIED.
- Bookmaker simulato (`nature = SIMULATED`, codice `SIM_*`) ↔ regime SIMULATION e stato `SIMULATED_ACTIVE`.
- Vincoli CHECK e trigger impediscono incroci e la conversione da un regime all'altro.
- Ruolo e disponibilità restano tabelle separate.
- Ogni testo prodotto riporta "simulazione — non verificato su bookmaker reali, non eseguibile". Un test di linguaggio vieta: "garantito", "sicuro", "certo", "verificato" riferito a un'opportunità simulata, "reale".

**M14 Persistenza e lineage.** Una `decision` R1 per valutazione, con input:
- versioni esatte delle quote e stato dell'evento;
- ruleset e fee schedule;
- `config_version` delle soglie.

Il resto della persistenza:
- tabelle `arb_evaluation`, `arb_leg` e `arb_scenario_result`, quest'ultima con `G`, `F_op`, `F_mkt` e `N` per ogni scenario;
- candidati di arrotondamento; certificato del solutore (valori di `y`, `z`, `μ`);
- trigger append-only.

**M15 Prestazioni (ADR-032).**

| Voce | Specifica |
|---|---|
| Hardware di riferimento | Runner GitHub Actions `ubuntu-24.04` standard. Si misura anche in locale e si riportano entrambe le misure |
| Eventi | 30 eventi pre-partita |
| Mercati | 1 (1X2 FT_REGULAR) |
| Bookmaker | 12 simulati: 10 solo BACK e 2 exchange BACK/LAY |
| Quote correnti | 30 × (10×3 + 2×6) = 1.260 |
| Storico letto da `as_of` | circa 20.000 righe (circa 16 versioni per quota) |
| Combinazioni analizzate | S-A ≤ 3³ = 27 per evento; S-B ≤ 3 selezioni × 3 BACK × 2 LAY = 18 per evento; totale **≤ 1.350 per ciclo**. Ognuna: programma lordo; se lordo positivo, programma netto e ≤ 8 candidati di arrotondamento |
| Disturbi | 10% quote obsolete, 5% sospese, 2 eventi rinviati, 1 errore palese |
| Misura | `time.perf_counter` dall'inizio della fase decisionale (prima di `as_of`) al commit; 1 ciclo di riscaldamento + 5 cicli misurati; si riportano mediana e massimo, con conteggi di quote lette, combinazioni, programmi risolti, pivot e candidati. Le metriche sono salvate nel ciclo |
| Criterio | massimo ≤ 10 s nel job CI |
| Superamento | Controllo del budget tra una combinazione e l'altra. Se superato: rollback dell'intera transazione della fase, nessuna valutazione salvata, ciclo FAILED con `DECISION_BUDGET_EXCEEDED`, istanze aperte invariate. Un test con budget forzato a 0 verifica che non resti alcuna riga |

---

## 4. Matrice dei test

Esecuzione:
- Tutti i test girano nei due job CI: SQLite e SQLite + PostgreSQL 16.
- I test del motore puro non toccano il database ma sono eseguiti in entrambi i job.
- Ogni caso con persistenza ha una variante parametrizzata sul backend (`db` fixture): sqlite, postgresql.
- La colonna "DB" indica la variante con persistenza.

| # | Caso | File di test pianificato | Tipo | DB | AC |
|---|---|---|---|---|---|
| 1 | Esempi E1–E11 ed A1–A5 esatti | `unit/test_examples_f1.py` | unit | — | AC-F1-02, 22 |
| 2 | Motore semplificato P1, P9, P10 | `property/test_simple_engine.py` | property | — | AC-F1-01 |
| 3 | Equivalenza semplificato ≡ generale, uguaglianza esatta (P2) | `property/test_engine_equivalence.py` | property | — | AC-F1-14 |
| 4 | LAY ≡ BACK complementare (P3); monotonia (P4); netto ≤ lordo (P6); liability e K (P8) | `property/test_general_engine.py` | property | — | AC-F1-14 |
| 5 | Due, tre e più esiti (n = 2…6 su scenari astratti) | `property/test_general_engine.py::test_n_outcomes` | property | — | AC-F1-18 |
| 6 | Solutore: certificato primale-duale; simplesso ≡ enumerazione vertici (≥ 500) | `property/test_lp_exact.py` | property | — | AC-F1-19 |
| 7 | Casi degeneri: `t* = 0`, vincoli duplicati, ottimi multipli e secondo stadio, puntata nulla, pareggi | `unit/test_lp_degenerate.py` | unit | — | AC-F1-19 |
| 8 | Solutore non convergente (limite 1 pivot; solutore finto ITERATION_LIMIT; certificato corrotto) | `scenario/test_solver_failure.py` | scenario | sì | AC-F1-18 |
| 9 | Quote identiche (E9) e pareggi deterministici nella scelta | `scenario/test_identical_odds.py` | scenario | sì | AC-F1-18 |
| 10 | Margini positivi, nulli, negativi (E1, E9, E11) | `scenario/test_margins.py` | scenario | sì | AC-F1-18 |
| 11 | Commissioni differenti: basi, aliquote BACK ≠ LAY, A4/E3, `stake_fee_on_void` | `unit/test_fee_bases.py` | unit | — | AC-F1-02, 18 |
| 12 | Arrotondamento: E5, E6, E7; P7; guardia `n > 6` ⇒ UNKNOWN; passo ignoto ⇒ WARN | `unit/test_rounding.py`, `property/test_rounding.py` | unit + property | — | AC-F1-16 |
| 13 | Liquidità insufficiente, limite insufficiente, capacità ignota | `scenario/test_capacity.py` | scenario | sì | AC-F1-18 |
| 14 | Gamba non disponibile: SUSPENDED; bookmaker UNAVAILABLE; istanza aperta ⇒ EXPIRED | `scenario/test_leg_unavailable.py` | scenario | sì | AC-F1-05, 18 |
| 15 | Quote obsolete, non sincronizzate, CLOCK_SKEW, `observed_at` mancante | `scenario/test_staleness_alignment.py` | scenario | sì | AC-F1-05 |
| 16 | Quote che cambiano durante il calcolo (inserimento concorrente in un thread) | `integration/test_concurrent_quote_change.py` | integrazione | sì | AC-F1-07, 18 |
| 17 | Evento rinviato prima e dopo l'apertura; scenario `POSTPONED_VOID` | `scenario/test_postponed.py` | scenario | sì | AC-F1-18 |
| 18 | Ruleset incompatibili, ruleset ignoto o incompleto, differenza minima non equivalente | `property/test_no_mixed_rulesets.py`, `scenario/test_ruleset_unknown.py` | property + scenario | sì | AC-F1-03 |
| 19 | Copertura incompleta (2 esiti su 3) e scenario non coperto (esito non definito) | `scenario/test_coverage.py`, `property/test_scenario_partition.py` | scenario + property | sì | AC-F1-15 |
| 20 | Strutture non supportate rifiutate senza output | `unit/test_structure_scope.py` | unit | sì | AC-F1-23 |
| 21 | Lordo positivo e netto non positivo mai VALIDATED: E2, E6, E8; P11; CHECK del DB rifiuta la riga | `property/test_net_not_positive.py`, `integration/test_arb_eval_check.py` | property + DB | sì | AC-F1-04 |
| 22 | Tabella di classificazione (≥ 14 scenari, ogni `class_reason`) | `scenario/test_classification_table.py` | scenario | sì | AC-F1-04 |
| 23 | Bookmaker: tre dimensioni; regimi ADM e SIMULATION non incrociabili; REFERENCE e DISABLED mai gamba | `scenario/test_bookmaker_dimensions.py`, `integration/test_license_regime.py` | scenario + DB | sì | AC-F1-17, 24 |
| 24 | Unità teoriche: nessuna valuta implicita; vincolo in valuta senza `unit_value` ⇒ UNKNOWN | `unit/test_units_currency.py` | unit | sì | AC-F1-25 |
| 25 | Soglie: versionate, nella lineage, marcate UNCALIBRATED_HYPOTHESIS | `integration/test_threshold_lineage.py` | integrazione | sì | AC-F1-26 |
| 26 | Storico delle gambe e ricostruzione R1 byte per byte | `integration/test_leg_history.py` | integrazione | sì | AC-F1-06, 20 |
| 27 | Determinismo tra backend, versioni di Python ed esecuzioni | `integration/test_cross_backend_determinism.py` + confronto artefatti CI | integrazione | sì | AC-F1-20 |
| 28 | Anti-leakage con quote future avvelenate | `leakage/test_arb_poisoned.py` | leakage | sì | AC-F1-07 |
| 29 | Chiavi deterministiche | `unit/test_opportunity_key.py` | unit | — | AC-F1-08 |
| 30 | Linguaggio: "teorico", "simulazione", nessun termine vietato | `unit/test_language.py` | unit | — | AC-F1-09 |
| 31 | Prestazioni e superamento del budget | `performance/test_decision_budget.py` (marcato `slow`) | prestazioni | sì | AC-F1-10, 27 |
| 32 | Errori palesi ⇒ SUSPICIOUS | `scenario/test_palpable_errors.py` | scenario | sì | AC-F1-11 |
| 33 | Solo SIMULATED; nessun segnale, outbox o notifica | `architecture/test_f1_scope.py` | architettura | sì | AC-F1-12, 21 |
| 34 | Solo 1X2 abilitato | `scenario/test_market_enablement.py` | scenario | sì | AC-F1-13 |
| 35 | Nessun float nel motore; il semplificato rifiuta la LAY | `architecture/test_engine_purity.py` | architettura | — | AC-F1-19, 14 |

---

## 5. Criteri di accettazione

AC-F1-01…17 di PLAN.md restano validi, con queste precisazioni:
- AC-F1-02 include E1–E11;
- AC-F1-10 rimanda alla specifica M15;
- AC-F1-14 richiede uguaglianza esatta.

Nuovi criteri:

| ID | Criterio |
|---|---|
| AC-F1-18 | Tutti i casi richiesti nella revisione (righe 5, 8–10, 11, 13, 14, 16, 17 della matrice) hanno test che passano su SQLite e su PostgreSQL |
| AC-F1-19 | Ogni soluzione ha un certificato primale-duale verificato in razionali esatti; simplesso ≡ enumerazione dei vertici su ≥ 500 problemi, inclusi i degeneri; nessun float nei moduli del motore |
| AC-F1-20 | Valutazioni identiche byte per byte tra SQLite e PostgreSQL, tra Python 3.11/3.12/3.13 e tra due esecuzioni; ricostruzione R1 dalla lineage |
| AC-F1-21 | Nessun segnale, evento di outbox o notifica prodotto in F1; tutti gli output SIMULATED con `context = SIMULATION` e `real_world_eligible = false` |
| AC-F1-22 | Gli esempi E1–E11 sono riprodotti esattamente (valori razionali di §2) |
| AC-F1-23 | Ogni struttura diversa da S-A e S-B è rifiutata con errore esplicito e nessuna riga salvata |
| AC-F1-24 | Regimi di licenza: il database rifiuta licenze SIMULATION su bookmaker reali, licenze ADM su bookmaker simulati, `SIMULATED_ACTIVE` in regime ADM e `VERIFIED_*` in regime SIMULATION |
| AC-F1-25 | Nessuna conversione monetaria implicita: output in unità teoriche; vincolo in valuta senza `unit_value` dichiarato ⇒ UNKNOWN |
| AC-F1-26 | Ogni decisione referenzia la `config_version` delle soglie, marcata `UNCALIBRATED_HYPOTHESIS` |
| AC-F1-27 | Superamento del budget di tempo ⇒ nessuna valutazione salvata e ciclo FAILED `DECISION_BUDGET_EXCEEDED`; mai VALIDATED da un calcolo incompleto |

---

## 6. Piano di lavoro e schema

| # | Blocco (priorità) | Moduli |
|---|---|---|
| W5 | Ruleset e scenari (5) | `markets/spec.py`, `markets/scenarios.py`, `markets/rulesets.py` |
| W1 | Motore semplificato (1) | `arbitrage/simple.py` |
| W2 | Solutore esatto e motore generale (2) | `arbitrage/lp.py`, `arbitrage/general.py`, `arbitrage/structures.py` |
| W3 | Commissioni (3) | `fees/schedule.py` |
| W4 | Arrotondamenti e capacità (4) | `arbitrage/rounding.py`, `arbitrage/capacity.py` |
| W7 | Validazione temporale (7) | `arbitrage/validation.py` |
| W6 | Classificazione (6) | `arbitrage/checks.py`, `arbitrage/classify.py`, `arbitrage/opportunities.py` |
| W9 | Integrazione: fase decisionale sotto lease, simulatore esteso, CLI `fq arb` | `arbitrage/phase.py`, `providers/simulated.py`, `cli.py` |
| W8 | Test (8) | scritti insieme a ogni blocco |

Migrazione `0002_f1_arbitrage`:
- `market_def`;
- `settlement_ruleset` (con `verification_status` e `SIMULATION`);
- `fee_schedule` (con `stake_fee_on_void`);
- `bookmaker_capacity` (quattro vincoli separati);
- `bookmaker_license` (con `regime`);
- `bookmaker_role`, `bookmaker_operational_note`;
- `arb_opportunity`;
- `arb_evaluation` (`context`, `real_world_eligible`, certificato, candidati, `candidates_excluded_by_k_top`);
- `arb_leg` (puntata, liability);
- `arb_scenario_result` (`G`, `F_op`, `F_mkt`, `N`);
- vincoli CHECK e trigger.

La migrazione includerà anche la nuova colonna di natura dei bookmaker. Fine lavori: CI e report F1.

---

## 7. Problemi ancora aperti

| # | Problema | Effetto | Quando |
|---|---|---|---|
| P1 | ARCHITECTURE §3.3.3 e §3.3.4 e DATA_MODEL §6 descrivono ancora il solutore in virgola mobile e lo schema v0.2.1 | Incoerenza documentale; questo piano e gli ADR rev. 0.2.2 prevalgono | Allineamento (v0.2.2 dell'architettura) all'inizio di F1, se approvato |
| P2 | L'arrotondamento esplora l'intorno a reticolo (≤ 8 candidati), non tutta la griglia | Possibili opportunità perse; mai sovrastimate | Eventuale ricerca globale da valutare dopo F1 |
| P3 | `K_top = 3` limita le combinazioni esplorate | Possibili opportunità perse (conteggio salvato); mai false | Da rivedere con dati reali (F3) |
| P4 | Soglie M11 e M12 non calibrate | Classi simulate non indicative della realtà | F3 (OI-16) |
| P5 | Ruleset, commissioni, passi, minimi e limiti reali sconosciuti | Nessuna opportunità reale può essere VALIDATED | F3 (OI-03, OI-04, OI-22) |
| P6 | Live disabilitato | Solo pre-partita | OI-07 |
| P7 | Runner CI standard: le risorse possono variare tra esecuzioni | Misura di prestazioni rumorosa | Si riportano mediana e massimo; eventuale margine da decidere |
| P8 | ADR-026 (PR #1) e ADR-027 (UNCERTAIN) | Nessun effetto su F1 | Decisione dell'utente |

---

## 8. Conferma

Nessun codice F1 è stato scritto. Gli esempi numerici sono stati verificati con uno script temporaneo
nello scratchpad della sessione, esterno al repository e non parte dell'applicazione. Nessun modulo
applicativo è stato modificato.
