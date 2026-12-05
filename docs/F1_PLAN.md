# F1 — Piano e decisioni matematiche (rev. 3)

Data: 2026-12-04 · Base: F0 approvata · Architettura v0.2.1 + ADR rev. 0.2.3.

**Stato attuale (2026-12-05)**: piano **approvato** e **implementato** sul branch `claude/f1-arbitrage`;
F1 in revisione finale ([F1_REPORT.md](F1_REPORT.md)). Unica modifica successiva all'approvazione:
`K_top` per ruleset (ADR-033), registrata nella §10 senza riscrivere il testo approvato.
*Stato alla data della rev. 3 (storico)*: piano rivisto in attesa di approvazione esplicita; nessun
codice F1 scritto.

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
| 11 | Capitale massimo dopo arrotondamento: si scarta ogni candidato con `K̂ > T`, verificato in razionali esatti; T non si modifica | Recepito (rev. 3) | ADR-024 rev., ADR-029 rev., §1.9, E4, E5, AC-F1-16, AC-F1-28 |
| 12 | Passo e minimo ignoti: nessun default numerico; `ROUNDING` / `MIN_STAKE` = UNKNOWN ⇒ mai VALIDATED; profili SIMULATION dichiarano passo e minimo | Recepito (rev. 3) | ADR-022 rev., §1.9, §M7, AC-F1-29 |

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
| Capitale impegnato | `K = Σ_{BACK} s_j + Σ_{LAY} L_j = Σ_j k_j s_j`, con `k_j = 1` (BACK) e `k_j = o_j − 1` (LAY). Vincolo: `K = T` nel programma continuo, **`K̂ ≤ T` dopo l'arrotondamento** (§1.9) |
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

### 1.9 Arrotondamento con capitale massimo (enumerazione completa)

**Dati richiesti.** Ogni gamba ha passo `δ_j > 0` e minimo `m_j > 0` in unità teoriche, **dichiarati
esplicitamente** (§M7, ADR-022). Non esistono default numerici:
- passo con stato UNKNOWN ⇒ l'arrotondamento non si esegue; `ROUNDING = UNKNOWN` e `NET_PROFIT = UNKNOWN`, perché il netto su puntate effettive non è calcolabile;
- minimo con stato UNKNOWN ⇒ `MIN_STAKE = UNKNOWN`. L'arrotondamento si esegue sul passo noto e senza alcun filtro di minimo inventato, ma il controllo resta UNKNOWN.

In entrambi i casi la classe è al massimo THEORETICAL (`CHECK_UNKNOWN`, o `NET_NOT_POSITIVE` se
precede nella tabella): **mai VALIDATED né SUSPICIOUS**.

**Procedura** (tutto in razionali esatti, nessuna tolleranza):
1. **Candidati**: `C = Π_j { ⌊s*_j/δ_j⌋ δ_j , ⌈s*_j/δ_j⌉ δ_j }`, con i duplicati rimossi quando `s*_j` è già sulla griglia. Tutti i candidati vengono generati.
2. **Capitale esatto** di ciascun candidato: `K̂ = Σ_{BACK} ŝ_j + Σ_{LAY} ŝ_j (o_j − 1)`.
3. **Esclusioni**, ciascuna registrata con il suo motivo:
   - `K̂ > T` ⇒ `CAPITAL_EXCEEDED`;
   - `ŝ_j = 0` per una gamba della struttura ⇒ `STRUCTURE_NOT_REALIZED`;
   - `0 < ŝ_j < m_j` con minimo noto ⇒ `BELOW_MIN_STAKE`.
4. **Profitto**: per ogni candidato ammissibile si ricalcola esattamente `N̂(ω)` in ogni scenario (MAIN e IRREGULAR) e `P̂_min = min_{Ω_main} N̂(ω)`.
5. **Scelta**: tra gli ammissibili, `P̂_min` massimo. A parità vince `K̂` minore, poi l'ordine lessicografico delle puntate.
6. **Nessun candidato ammissibile** ⇒ `NET_PROFIT = FAIL`, oppure `MIN_STAKE = FAIL` o `CAPITAL = FAIL` secondo la causa ⇒ nessuna opportunità VALIDATED.

**Proprietà (dimostrazione).**
- (a) **Copertura completa**: per ADR-030 `n ∈ {2, 3}`, quindi `|C| ≤ 2³ = 8 ≤ 64`. Tutti i candidati sono enumerati. Una guardia restituisce `ROUNDING = UNKNOWN` se `n > 6`, che è impossibile con il perimetro F1, o se un candidato non può essere valutato. Nessun troncamento silenzioso.
- (b) **Esiste sempre un candidato entro il capitale**: il candidato "tutto per difetto" ha `ŝ_j ≤ s*_j` e `k_j > 0`, quindi `K̂ ≤ Σ k_j s*_j = T`. Il vincolo `K̂ ≤ T` da solo non svuota mai `C`; possono svuotarlo solo puntate nulle o sotto il minimo.
- (c) **Il capitale non supera mai T**: ogni valore salvato ha `K̂ ≤ T`, verificato in razionali esatti. T non viene mai modificato.

**Valori salvati**, sempre ricalcolati in Decimal esatto sulle puntate arrotondate:
- `N̂(ω)` per ogni scenario, con `G`, `F_op`, `F_mkt`;
- `P̂_min`, `K̂`, ROI `P̂_min / K̂`;
- tutti i candidati, con `K̂`, `P̂_min` e motivo di esclusione.

`net_positive ⇔ P̂_min > 0` (stretto).

**Limite dichiarato.** `C` è l'intorno a reticolo dell'ottimo continuo, non la ricerca globale su
tutta la griglia. Le conseguenze possono solo essere conservative (opportunità persa), mai un
profitto sovrastimato.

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

Profili di arrotondamento usati negli esempi, **dichiarati esplicitamente** come in un profilo
SIMULATION (nessun default):
- profilo P1: passo 1, minimo 1;
- profilo P001: passo 0,01, minimo 0,01;
- E7: minimo 25 sulla gamba "2".

In ogni esempio, il candidato scelto ha `K̂ ≤ 100` (verificato in frazioni).

**E1 — S-A senza commissioni (= A1).** Profilo P1.
- Quote: 2,10 / 3,60 / 4,20; `S = 0,992063`.
- Puntate: 48 / 28 / 24; `N(ω) = 0,800000` in ogni scenario; ROI 0,008.
- Le puntate sono già sulla griglia: un solo candidato, `K̂ = 100`, `P̂_min = 4/5 = 0,80` ⇒ `net_positive`.
- Motore semplificato e generale coincidono esattamente: `t* = 4/5`.

**E2 — S-A con commissione, lordo positivo e netto negativo (= A2).** Gamba D BACK su exchange al 5% sul netto di mercato, unica nel gruppo. Profilo P001.
- Lordo: `t*_lordo = 4/5 = 0,800000` ⇒ `gross_positive`.
- Netto ottimo continuo: `t* = −120/487 = −0,246407` (ROI −0,002464); puntate 47,501711 / 28,747433 / 23,750856.
- Scenario D: `G = 3,490760`, `F_mkt = 3,737166`, `N = −0,246407`.
- Motore semplificato con `o' = 3,47`: `T(1/S_net − 1) = −120/487`, identico.
- Con base `WINNINGS_PER_BET` (E2b) il risultato è identico, come atteso per una sola gamba.
- Arrotondamento: 8 candidati, 4 esclusi per `K̂ > 100`. Migliore 47,50 / 28,75 / 23,75 con `K̂ = 100` e `P̂_min = −1/4 = −0,250000`.
- ⇒ THEORETICAL / `NET_NOT_POSITIVE`, **mai VALIDATED**.

**E3 — Base della commissione (A4 all'ottimo).** "1" 2,10 su bookmaker; "X" 3,70 e "2" 4,50 BACK sullo **stesso** mercato dell'exchange, 5%. Profilo P001.

| | Puntate | `P_min` | `K` |
|---|---|---|---|
| Puntate fisse 48 / 28 / 24, base corretta (netto di mercato) | — | 0,80 | 100 |
| Puntate fisse 48 / 28 / 24, base sbagliata (per puntata) | — | −0,18 | 100 |
| Ottimo continuo, base netto di mercato | 48,516332 / 28,253233 / 23,230436 | `25210/13379 = 1,884296` | 100 |
| Arrotondato, base netto di mercato (4 candidati su 8 esclusi per `K̂ > 100`) | 48,51 / 28,25 / 23,23 | `1881/1000 = 1,881000` | 99,99 |
| Ottimo continuo, base per puntata | 48,201844 / 28,393793 / 23,404363 | 1,223872 | 100 |
| Arrotondato, base per puntata (4 candidati su 8 esclusi; il candidato escluso 48,21 / 28,40 / 23,41 avrebbe dato 1,221 con `K̂ = 100,02`) | 48,20 / 28,39 / 23,40 | `243/200 = 1,215000` | 99,99 |

Lordo `t*_lordo = 3650/1129 = 3,232950`. Il motore semplificato non si applica: due gambe nello stesso
gruppo.

**E4 — S-B BACK + LAY con liability (= A3, normalizzato a K = 100).** Profilo P001.
- BACK "1" a 2,20 (senza commissione) e LAY "1" a 2,10 su exchange, 5% sul netto di mercato.
- Ottimo continuo: `s_BACK = 45,861298`, `s_LAY = 49,217002`, **liability `L = 49,217002 × 1,10 = 54,138702`**, `K = 45,861298 + 54,138702 = 100`.
- `N = 400/447 = 0,894855` in H, D e A. Scenari D e A: `G = 3,355705`, `F_mkt = 2,460850`.
- ROI 0,008949, uguale all'identità LAY ↔ BACK complementare (quota effettiva 1,863636).
- Arrotondamento, capitale esatto di ogni candidato:

| BACK / LAY | Liability | `K̂` | `P̂_min` | Esito |
|---|---|---|---|---|
| 45,86 / 49,21 | 54,131 | `99991/1000 = 99,991` | `1779/2000 = 0,889500` | **scelto** |
| 45,86 / 49,22 | 54,142 | 100,002 | 0,890000 | escluso: `CAPITAL_EXCEEDED` |
| 45,87 / 49,21 | 54,131 | 100,001 | 0,879500 | escluso: `CAPITAL_EXCEEDED` |
| 45,87 / 49,22 | 54,142 | 100,012 | 0,889000 | escluso: `CAPITAL_EXCEEDED` |

- Risultato: `P̂_min = 0,889500` su `K̂ = 99,991` (ROI 0,008896) ⇒ `net_positive`.
- La rev. 2 sceglieva 45,86 / 49,22 con `K̂ = 100,002`, oltre T: corretto.
- Gli scenari D e A danno vincoli identici (degenerazione): i pesi duali tra D e A non sono unici; il primale sì.

**E5 — Il capitale massimo annulla un arbitraggio teorico (= A5 corretto).** Profilo P1.
- Quote 2,05 / 3,70 / 4,30; `t* = 3055/3231 = 0,945528` ⇒ `gross_positive`.
- Otto candidati:

| Puntate | `K̂` | `P̂_min` | Esito |
|---|---|---|---|
| 49 / 27 / 23 | 99 | −0,10 | ammissibile, **scelto** (pari con il successivo, `K̂` minore) |
| 49 / 27 / 24 | 100 | −0,10 | ammissibile |
| 49 / 28 / 23 | 100 | −1,10 | ammissibile |
| 50 / 27 / 23 | 100 | −1,10 | ammissibile |
| 49 / 28 / 24 | 101 | −0,55 | escluso: `CAPITAL_EXCEEDED` |
| 50 / 27 / 24 | 101 | −1,10 | escluso: `CAPITAL_EXCEEDED` |
| 50 / 28 / 23 | 101 | −2,10 | escluso: `CAPITAL_EXCEEDED` |
| 50 / 28 / 24 | 102 | +0,50 | escluso: `CAPITAL_EXCEEDED` |

- Risultato: `P̂_min = −1/10` ⇒ `net_positive` falso ⇒ THEORETICAL / `NET_NOT_POSITIVE`.
- La soluzione +0,50 della rev. 2 (e dell'Appendice A5 dell'architettura) richiedeva `K̂ = 102 > T` ed è ora esclusa.

**E6 — Arrotondamento che annulla un arbitraggio teorico (entro il capitale).** Profilo P1.
- Quote 2,00 / 3,60 / 4,55: `t*_lordo = t*_netto = 200/817 = 0,244798` ⇒ `gross_positive`.
- Otto candidati:

| Puntate | `K̂` | `P̂_min` | Esito |
|---|---|---|---|
| 50 / 27 / 22 | 99 | −1,80 | ammissibile |
| 50 / 27 / 23 | 100 | −2,80 | ammissibile |
| 50 / 28 / 22 | 100 | **0,00** | ammissibile, scelto |
| 51 / 27 / 22 | 100 | −2,80 | ammissibile |
| 50 / 28 / 23 | 101 | −1,00 | escluso: `CAPITAL_EXCEEDED` |
| 51 / 27 / 23 | 101 | −3,80 | escluso: `CAPITAL_EXCEEDED` |
| 51 / 28 / 22 | 101 | −0,90 | escluso: `CAPITAL_EXCEEDED` |
| 51 / 28 / 23 | 102 | −1,20 | escluso: `CAPITAL_EXCEEDED` |

- Massimo tra gli ammissibili = 0 ⇒ `net_positive` falso (confronto stretto) ⇒ THEORETICAL / `NET_NOT_POSITIVE`.

**E7 — Puntata minima.** Quote di E1, passo 1, minimo 25 dichiarato sulla gamba "2".
- L'unico candidato (48 / 28 / 24, `K̂ = 100`) ha 24 < 25 ⇒ escluso `BELOW_MIN_STAKE`.
- Nessun candidato ammissibile ⇒ `MIN_STAKE = FAIL`, `NET_PROFIT = FAIL` ⇒ THEORETICAL.

**E7u — Passo o minimo sconosciuti.** Quote di E1.
- (a) Passo UNKNOWN sulla gamba "X": nessun arrotondamento, `ROUNDING = UNKNOWN`, `NET_PROFIT = UNKNOWN` ⇒ THEORETICAL / `CHECK_UNKNOWN`. Nessun passo 0,01 sostituito.
- (b) Passo 1 noto e minimo UNKNOWN: arrotondamento eseguito (`P̂_min = 0,80`, `K̂ = 100`), ma `MIN_STAKE = UNKNOWN` ⇒ THEORETICAL / `CHECK_UNKNOWN`. Nessun minimo 0 sostituito.
- In entrambi i casi: mai VALIDATED.

**E8 — S-B lordo positivo, netto negativo.** Profilo P001.
- BACK 2,20 e LAY 2,16 al 5%.
- Lordo `t*_lordo = 500/589 = 0,848896`.
- Netto continuo `t* = −1000/2331 = −0,429000` (liability 54,740455), uguale all'identità complementare.
- Arrotondamento: 3 candidati su 4 esclusi per `K̂ > 100`. Scelto 45,25 / 47,19 con `K̂ = 99,9904` e `P̂_min = −0,440400`.
- ⇒ THEORETICAL / `NET_NOT_POSITIVE`.

**E9 — Quote identiche (degenere).** 3,00 / 3,00 / 3,00: `S = 1` esatto, `t* = 0` ⇒ nessun arbitraggio,
niente registrato. L'arrotondamento non viene eseguito perché manca il lordo positivo. Per verifica:
il migliore candidato entro T dà `P̂_min = 0` con `K̂ = 99,99`.

**E10 — S-B senza margine (degenere).** BACK 2,00 e LAY 2,00 senza commissioni: `t* = 0`, puntate
50 / 50, liability 50, `K = 100` ⇒ nessun arbitraggio.

**E11 — Margine negativo.** 1,25 / 6,00 / 15,00: `S = 1,033333`, `t* = −100/31 = −3,225806` ⇒ nessun
arbitraggio. Per verifica: il migliore candidato entro T dà −3,2375 con `K̂ = 100`.

**Verifica finale (rev. 3).** Tutti gli esempi E1–E11 sono stati ricalcolati in frazioni:
- nessun candidato scelto supera `T = 100`;
- gli esempi con `net_positive` dopo l'arrotondamento sono E1, E3 (entrambe le basi) ed E4, tutti con passo e minimo noti (P1/P001). Sono gli unici che potrebbero diventare VALIDATED, se anche tutti gli altri controlli fossero PASS;
- nessun esempio con passo o minimo ignoto può superare THEORETICAL (E7u).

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
  - passo di puntata: **obbligatorio per arrotondare**; UNKNOWN ⇒ `ROUNDING = UNKNOWN` (bloccante);
  - puntata minima: UNKNOWN ⇒ `MIN_STAKE = UNKNOWN` (bloccante);
  - puntata massima (limite);
  - liquidità disponibile (exchange; per una LAY si confronta la puntata accettata `s_j`, mentre la liability è mostrata separatamente).
- Denominazione `SIM_UNITS` (profili simulati) oppure una valuta; in F1 solo `SIM_UNITS`.
- **Profili SIMULATION**: ogni bookmaker simulato del simulatore di riferimento dichiara passo e minimo con stato KNOWN. Un test lo verifica sul profilo caricato. Nessun valore viene inserito dal codice come default. Profili con passo o minimo UNKNOWN esistono solo nei dati di test dedicati (E7u), marcati come tali.
- Conversione da valuta a unità solo con `unit_value` dichiarato in `config_version`; senza dichiarazione il vincolo è UNKNOWN.
- Esiti:
  - liquidità nota insufficiente ⇒ `LIQUIDITY = FAIL`;
  - limite noto insufficiente ⇒ `LIMIT = FAIL`;
  - liquidità o limite ignoti ⇒ WARN "capacità non nota" (ADR-022, invariato: non entrano nel calcolo del profitto, solo nella capacità);
  - passo o minimo ignoti ⇒ UNKNOWN bloccante: entrano nel calcolo del profitto netto su puntate effettive, quindi nessun default (ADR-022 rev. 0.2.3).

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
  *[2026-12-05: sostituito da ADR-033 — `K_top` applicato separatamente in un pool per ogni ruleset completo; vedi §10.]*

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
  - `SOLVER`, `ROUNDING`, `CAPITAL`, `LIQUIDITY`, `LIMIT`, `MIN_STAKE`;
  - `NET_PROFIT`.
- Controlli non bloccanti (WARN): liquidità o limite non noti, disponibilità operativa UNKNOWN o LIMITED. Passo e minimo ignoti **non** sono WARN: sono UNKNOWN bloccanti.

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
| 1 | Esempi E1–E11 ed E7u esatti (rev. 3), A1–A4; A5 secondo E5 | `unit/test_examples_f1.py` | unit | — | AC-F1-02, 22 |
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
| 12 | Arrotondamento: E2–E8 con tutti i candidati e i motivi di esclusione; P7; guardia `n > 6` ⇒ UNKNOWN | `unit/test_rounding.py`, `property/test_rounding.py` | unit + property | — | AC-F1-16 |
| 36 | **Capitale massimo**: per ogni valutazione salvata `K̂ ≤ T` in razionali esatti; E4 (scelto `K̂ = 99,991`, esclusi 100,002 / 100,001 / 100,012) ed E5 (+0,50 con `K̂ = 102` escluso ⇒ THEORETICAL); property su input casuali (S-A, S-B, commissioni, passi 0,01…5): nessun candidato scelto con `K̂ > T`, il candidato "tutto per difetto" è sempre entro T, T invariato; CHECK del database `capital_units <= total_stake_target` | `property/test_capital_cap.py`, `scenario/test_capital_cap.py`, `integration/test_arb_eval_check.py::test_capital_cap_constraint` | property + scenario + DB | sì | AC-F1-28 |
| 37 | **Passo sconosciuto** (E7u-a): nessun arrotondamento, nessun 0,01 sostituito; `ROUNDING = UNKNOWN`, `NET_PROFIT = UNKNOWN` ⇒ THEORETICAL / `CHECK_UNKNOWN`, mai VALIDATED; valutazione salvata senza candidati | `scenario/test_unknown_step.py` | scenario | sì | AC-F1-29 |
| 38 | **Minimo sconosciuto** (E7u-b): arrotondamento sul passo noto, nessun minimo 0 sostituito; `MIN_STAKE = UNKNOWN` ⇒ THEORETICAL / `CHECK_UNKNOWN`, mai VALIDATED | `scenario/test_unknown_min_stake.py` | scenario | sì | AC-F1-29 |
| 39 | Profilo SIMULATION di riferimento: ogni bookmaker simulato ha passo e minimo KNOWN e dichiarati; nessun default nel codice (test di architettura: nessuna costante di passo o minimo nei moduli del motore) | `contract/test_sim_profiles.py`, `architecture/test_no_capacity_defaults.py` | contratto + architettura | sì | AC-F1-29 |
| 40 | Property: ogni valutazione VALIDATED o SUSPICIOUS ha passo e minimo KNOWN su tutte le gambe e `K̂ ≤ T` | `property/test_validated_requirements.py` | property + DB | sì | AC-F1-28, 29 |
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

AC-F1-01…17 di PLAN.md restano validi, con queste precisazioni (che prevalgono sul testo di PLAN.md):
- AC-F1-02 include E1–E11;
- AC-F1-10 rimanda alla specifica M15;
- **AC-F1-16 (riformulato, rev. 3)**: profitto salvato = profitto ricalcolato sulle puntate arrotondate; tutti i candidati enumerati e registrati con `K̂` e motivo di esclusione; scelta = miglior `P̂_min` tra i candidati con `K̂ ≤ T` (P7); esempio A5/E5: −0,10 scelto, +0,50 escluso perché `K̂ = 102 > T`; passo ignoto ⇒ `ROUNDING = UNKNOWN` (non più WARN);
- AC-F1-14 richiede uguaglianza esatta.

Nuovi criteri:

| ID | Criterio |
|---|---|
| AC-F1-18 | Tutti i casi richiesti nella revisione (righe 5, 8–10, 11, 13, 14, 16, 17 della matrice) hanno test che passano su SQLite e su PostgreSQL |
| AC-F1-19 | Ogni soluzione ha un certificato primale-duale verificato in razionali esatti; simplesso ≡ enumerazione dei vertici su ≥ 500 problemi, inclusi i degeneri; nessun float nei moduli del motore |
| AC-F1-20 | Valutazioni identiche byte per byte tra SQLite e PostgreSQL, tra Python 3.11/3.12/3.13 e tra due esecuzioni; ricostruzione R1 dalla lineage |
| AC-F1-21 | Nessun segnale, evento di outbox o notifica prodotto in F1; tutti gli output SIMULATED con `context = SIMULATION` e `real_world_eligible = false` |
| AC-F1-22 | Gli esempi E1–E11 ed E7u sono riprodotti esattamente (valori razionali di §2, rev. 3) |
| AC-F1-23 | Ogni struttura diversa da S-A e S-B è rifiutata con errore esplicito e nessuna riga salvata |
| AC-F1-24 | Regimi di licenza: il database rifiuta licenze SIMULATION su bookmaker reali, licenze ADM su bookmaker simulati, `SIMULATED_ACTIVE` in regime ADM e `VERIFIED_*` in regime SIMULATION |
| AC-F1-25 | Nessuna conversione monetaria implicita: output in unità teoriche; vincolo in valuta senza `unit_value` dichiarato ⇒ UNKNOWN |
| AC-F1-26 | Ogni decisione referenzia la `config_version` delle soglie, marcata `UNCALIBRATED_HYPOTHESIS` |
| AC-F1-27 | Superamento del budget di tempo ⇒ nessuna valutazione salvata e ciclo FAILED `DECISION_BUDGET_EXCEEDED`; mai VALIDATED da un calcolo incompleto |
| AC-F1-28 | **Capitale massimo**: nessuna valutazione salvata ha `K̂ > T` (verifica in razionali esatti nel motore e vincolo CHECK nel database); E4 ed E5 riprodotti esattamente come in §2 (rev. 3); `T` costante (100) in tutte le valutazioni F1 |
| AC-F1-29 | **Passo e minimo**: nessun default numerico nel codice; passo UNKNOWN ⇒ `ROUNDING = UNKNOWN`; minimo UNKNOWN ⇒ `MIN_STAKE = UNKNOWN`; in entrambi i casi mai VALIDATED né SUSPICIOUS, su SQLite e PostgreSQL; tutti i profili SIMULATION di riferimento dichiarano passo e minimo KNOWN |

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
- `arb_evaluation` (`context`, `real_world_eligible`, certificato, candidati con `K̂` e motivo di esclusione, `candidates_excluded_by_k_top`; CHECK `capital_units <= total_stake_target`);
- `arb_leg` (puntata, liability);
- `arb_scenario_result` (`G`, `F_op`, `F_mkt`, `N`);
- vincoli CHECK e trigger.

La migrazione includerà anche la nuova colonna di natura dei bookmaker. Fine lavori: CI e report F1.

---

## 7. Problemi ancora aperti

| # | Problema | Effetto | Quando |
|---|---|---|---|
| P1 | Testi da allineare: ARCHITECTURE §3.3.3 (solutore in virgola mobile); §3.3.4 (passo ignoto 0,01 + WARN; nessun limite `K̂ ≤ T`); Appendice A5 (+0,50 con K = 102); PLAN.md AC-F1-16 (A5 +0,50; passo ignoto ⇒ WARN); DATA_MODEL §6 (schema v0.2.1) | Incoerenza documentale; questo piano (rev. 3) e gli ADR rev. 0.2.3 prevalgono | Non modificati in questa revisione (istruzione: solo F1_PLAN.md e ADR.md); allineamento all'inizio di F1, se approvato |
| P2 | L'arrotondamento esplora l'intorno a reticolo (≤ 8 candidati), non tutta la griglia | Possibili opportunità perse; mai sovrastimate | Eventuale ricerca globale da valutare dopo F1 |
| P3 | `K_top = 3` limita le combinazioni esplorate | Possibili opportunità perse (conteggio salvato); mai false | Da rivedere con dati reali (F3). *2026-12-05: la perdita dovuta a ruleset diversi è eliminata da ADR-033; resta il limite di 3 quote per (selezione, lato) in ciascun pool* |
| P1 (stato) | Allineamento dei testi | — | *2026-12-05: chiuso (ARCHITECTURE, PLAN, DATA_MODEL v0.2.2)* |
| P4 | Soglie M11 e M12 non calibrate | Classi simulate non indicative della realtà | F3 (OI-16) |
| P5 | Ruleset, commissioni, passi, minimi e limiti reali sconosciuti | Nessuna opportunità reale può essere VALIDATED | F3 (OI-03, OI-04, OI-22) |
| P6 | Live disabilitato | Solo pre-partita | OI-07 |
| P7 | Runner CI standard: le risorse possono variare tra esecuzioni | Misura di prestazioni rumorosa | Si riportano mediana e massimo; eventuale margine da decidere |
| P8 | ADR-026 (PR #1) e ADR-027 (UNCERTAIN) | Nessun effetto su F1 | Decisione dell'utente |

---

## 8. Modifiche della rev. 3

| Sezione | Modifica |
|---|---|
| Intestazione, §0 | rev. 3; decisioni 11 (capitale massimo) e 12 (passo e minimo senza default) |
| §1.2 | `K = T` nel programma continuo, `K̂ ≤ T` dopo l'arrotondamento |
| §1.9 | Riscritta: dati obbligatori senza default; procedura in 6 passi con capitale esatto ed esclusione `K̂ > T`; motivi di esclusione; dimostrazioni di copertura completa, non vuotezza (candidato per difetto) e `K̂ ≤ T` |
| §2 | Profili P1 e P001 dichiarati; E2, E3 ed E8 con arrotondamento; E4 ricalcolato (`K̂ = 99,991`, `P̂_min = 0,889500`); E5 ricalcolato (−0,10, THEORETICAL; +0,50 escluso); E6 con `K̂` ed esclusioni; nuovo E7u (passo o minimo sconosciuti); E9 ed E11 con verifica; verifica finale |
| §3 M7 | Passo e minimo obbligatori, UNKNOWN bloccante; profili SIMULATION con valori KNOWN; nessun default nel codice |
| §3 M10 | Nuovo controllo `CAPITAL`; passo e minimo ignoti tolti dai WARN |
| §4 | Riga 1 e riga 12 aggiornate; nuove righe 36–40 (capitale massimo, passo sconosciuto, minimo sconosciuto, profili, requisiti di VALIDATED) su SQLite e PostgreSQL |
| §5 | AC-F1-16 riformulato; AC-F1-22 esteso; nuovi AC-F1-28 e AC-F1-29 |
| §6 | CHECK `capital_units <= total_stake_target` su `arb_evaluation` |
| §7 | P1 esteso ai testi da allineare |

## 9. Conferma (alla data della rev. 3)

Nessun codice F1 è stato scritto. Gli esempi numerici sono stati verificati con uno script temporaneo
nello scratchpad della sessione, esterno al repository e non parte dell'applicazione. Nessun modulo
applicativo è stato modificato.

---

## 10. Revisioni successive all'approvazione

Il testo delle sezioni 0–9 è quello approvato (rev. 3) ed è conservato; le modifiche successive sono
registrate qui e negli ADR.

| Data | Modifica | Riferimento | Effetto |
|---|---|---|---|
| 2026-12-05 | Implementazione completata; P1 chiuso (documenti allineati) | F1_REPORT §1–§8 | Nessuna decisione cambiata |
| 2026-12-05 | `K_top` per ruleset: un pool per ogni ruleset completo (con le quote a ruleset ignoto), `K_top = 3` per (selezione, lato) in ciascun pool, combinazioni solo dentro un pool | ADR-033; F1_REPORT §8.2, §9 | Sostituisce la regola di M9; payoff, commissioni, netto e classificazione invariati; con ruleset unico risultato identico |
