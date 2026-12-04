# F1 — Piano e decisioni matematiche proposte

Data: 2026-12-04 · Base: F0 approvata (branch `claude/f0-foundations`) · Architettura v0.2.1.
**Stato: proposta in attesa di approvazione. Nessun codice F1 è stato scritto.**

Perimetro: arbitraggio 1X2 (tempo regolamentare) su **dati simulati**. Restano esclusi:
- F2: segnali, notifiche, Telegram e dashboard.
- Qualunque fonte reale.
- Qualunque esecuzione di scommesse o collegamento a conti.

Ogni output di F1 è `SIMULATED` e nessun segnale operativo viene generato.

---

## 1. Decisioni matematiche proposte

Ogni decisione indica la raccomandazione e l'alternativa. Quelle marcate **[da approvare]** cambiano
il comportamento o le dipendenze e richiedono il tuo sì esplicito.

### M1 — Aritmetica: razionali esatti nel solutore, Decimal ovunque fuori **[da approvare]**

**Proposta.** Il programma lineare delle puntate si risolve con un **simplesso in aritmetica razionale
esatta** (`fractions.Fraction`, regola di Bland contro i cicli), scritto nel progetto: nessuna nuova
dipendenza. Le quote Decimal sono convertite in Fraction senza perdita, i risultati tornano in Decimal
solo all'arrotondamento sul passo di puntata (valori esatti sulla griglia), e tutti i profitti
vengono ricalcolati in Decimal.

**Perché.**
- (a) L'intero motore diventa **R1**: riproducibile byte per byte su qualunque macchina, senza tolleranze e senza dipendere da `env_fingerprint`.
- (b) `gross_positive` e `net_positive` sono decisi **senza errori di arrotondamento**: con quote 3,00/3,00/3,00 si ha `S = 1` esatto, quindi nessun arbitraggio. Un float potrebbe dare 0,9999999999999999 e una falsa opportunità.
- (c) I problemi di F1 sono piccoli: al più 6 gambe, 3 scenari principali e qualche scenario irregolare. Il costo del calcolo esatto è trascurabile.
- (d) L'ottimalità è **certificata**: per ogni soluzione si verifica esattamente la soluzione duale (stesso valore e ammissibilità). Un errore del solutore non passa inosservato.

**Alternativa.** SciPy `linprog` (HiGHS) in virgola mobile: gratuito, ma è una dipendenza in più, R2,
e richiede una tolleranza per decidere `> 0`. Se la scegli, la decisione `gross_positive` richiederebbe
una banda di indecisione (`|P| < ε` ⇒ CHECK_UNKNOWN).

L'ADR-023 ammette il float nel solutore ma non lo impone: la proposta lo rende superfluo. Andrebbe
aggiornato come ADR-023 rev. 0.2.2.

### M2 — Formulazione del programma lineare (motore generale)

Variabili: puntate `s_j ≥ 0` (per una LAY, la puntata del giocatore accettata), livello `t` (libero),
commissioni di gruppo `f_g(ω) ≥ 0` solo per la base `NET_MARKET_WINNINGS`.

```
max t
P(ω) = Σ_j π_j(ω; s_j) − Σ_{j: per-bet} fee_j(ω) − Σ_g f_g(ω) − C_fix  ≥ t      ∀ ω ∈ Ω_main
f_g(ω) ≥ c_g · Σ_{j∈g} π_j(ω; s_j)                                          ∀ g, ω
Σ_BACK s_j + Σ_LAY s_j (o_j − 1) = T          (capitale impegnato K = T)
```

- `π_j` è lineare in `s_j` (tabella di §3.3.3).
- Commissioni per puntata: il segno di `π_j(ω)` è noto per esito (WIN/HALF_WIN positivo, LOSS/HALF_LOSS negativo, VOID nullo). Quindi `c·max(0, π_j)` è lineare senza variabili ausiliarie.
- Base `STAKE`: `c·s_j` in ogni scenario. Base `NONE`: 0.
- Base `NET_MARKET_WINNINGS`: le variabili `f_g` funzionano perché all'ottimo ogni vincolo `f_g(ω)` di uno scenario attivo è stretto (`max t` spinge le commissioni al minimo ammissibile). Negli scenari non attivi `f_g` può restare più alto, ma non conta: il profitto salvato è sempre **ricalcolato** con la formula esatta `c·max(0, Σπ)` sulle puntate arrotondate.
- `min_fee` (commissione minima) non è lineare. Il solutore la ignora, il ricalcolo in Decimal la applica. Se cambia il risultato, si registra il flag `MIN_FEE_APPLIED`.
- **Unicità e determinismo**: le gambe sono ordinate per una chiave canonica prima del calcolo, così vale l'invarianza all'ordine (P9). In caso di ottimi multipli si usa un secondo stadio lessicografico: a `t = t*` fissato, si massimizza `Σ_ω P(ω)`. Se il pareggio persiste decide la regola di Bland, che è deterministica.
- **Profitto lordo**: stesso programma con tutte le commissioni e i costi a zero, senza arrotondamenti. `gross_positive ⇔ t*_lordo > 0` (stretto).
- **Esiti del solutore**:
  - OPTIMAL, con certificato duale verificato.
  - INFEASIBLE e UNBOUNDED: impossibili per costruzione, quindi errore registrato.
  - ITERATION_LIMIT: limite configurabile, da 500 pivot.

  Qualunque esito diverso da OPTIMAL ⇒ controllo `SOLVER = UNKNOWN`. Non nasce nessuna opportunità nuova; un'istanza aperta riceve una valutazione THEORETICAL / `CHECK_UNKNOWN` (vedi M10).

### M3 — Motore semplificato all-BACK e confine con il generale

Condizioni di §3.3.2, verificate da una funzione che **rifiuta** (eccezione) ogni input fuori
condizione. Nessun percorso silenzioso. In particolare, una gamba LAY passata al motore semplificato è
un errore di programma, non un caso gestito.

Formule originali in Fraction:
- `S = Σ 1/o`
- `s_i = T·(1/o_i)/S`
- commissione sulla vincita: `o' = 1 + (o − 1)(1 − c)` e `S_net = Σ 1/o'`

Il motore effettivamente usato viene salvato in `arb_evaluation.engine`. Dove entrambi si applicano,
il risultato del semplificato deve coincidere esattamente (non entro una tolleranza) con il generale (P2).

**Separazione BACK/LAY.**
- Il lato è un tipo obbligatorio di ogni gamba.
- Una quota LAY non entra mai in `S = Σ 1/o`.
- Una gamba LAY entra solo nel motore generale, con payoff, liability e capitale propri.
- Un test di architettura verifica che il modulo semplificato non importi né accetti il lato LAY.

### M4 — Scenari e copertura

- `Ω_main(1X2, FT_REGULAR) = {HOME, DRAW, AWAY}`, generato dal `MarketSpec`. Un property test verifica che sia una partizione dei punteggi finali 0..20 × 0..20.
- `Ω_irr` è dato dal ruleset: {`POSTPONED_VOID`, `ABANDONED_VOID`, `ABANDONED_RESULT_STANDS`} secondo i campi del ruleset.
- Ogni gamba ha un esito definito (WIN/LOSS/VOID/HALF_*) in ogni scenario. Esito non definito ⇒ `COVERAGE = UNKNOWN`. Una struttura che non copre tutti gli scenari principali (ad esempio solo 2 BACK su 3 esiti) ⇒ `COVERAGE = INCOMPLETE` e **nessuna opportunità**.
- Copertura `COMPLETE` ⇔ i tre requisiti di §3.3.1 sono soddisfatti, con il controllo `IRREGULAR` = PASS (`P(ω) ≥ 0` in ogni scenario di `Ω_irr`).

### M5 — Equivalenza dei ruleset: equivalenza stretta in F1 **[da approvare]**

**Proposta (stretta).** Due quote si combinano solo se i loro ruleset (validi a `observed_at`)
hanno la stessa **classe di equivalenza**: hash canonico dei campi che influiscono sulla liquidazione,
cioè periodo, supplementari, regola di rinvio con termine, regola di abbandono con soglia, push e
arrotondamenti. Ruleset non equivalenti non entrano mai nella stessa combinazione. Ruleset
sconosciuto ⇒ controllo `RULESET = UNKNOWN` ⇒ mai VALIDATED.

**Alternativa (compatibilità, eventualmente in una fase futura).** Si combinano ruleset con
`Ω_main` identico ma regole irregolari diverse (per esempio rinvio "nullo dopo 24 h" contro "48 h").
Gli scenari irregolari si costruiscono come unione dei punti di rottura e l'opportunità passa solo
se `P(ω) ≥ 0` in ognuno. È più permissiva e richiede ruleset reali verificati (OI-03). La
sconsiglio per F1.

In F1 i ruleset sono **profili simulati** (natura SIMULATED, `verification_status = SIMULATED`),
almeno tre classi diverse, così l'incompatibilità può essere testata.

### M6 — Commissioni

Si usa la `fee_schedule` valida a `observed_at` per (bookmaker, operazione BACK/LAY):
- base: `WINNINGS_PER_BET`, `NET_MARKET_WINNINGS`, `STAKE` o `NONE`;
- aliquote distinte per BACK e LAY;
- la base `NET_MARKET_WINNINGS` raggruppa per (bookmaker, evento, mercato, periodo);
- schedule assente ⇒ `FEES = UNKNOWN`, bloccante.

Esempio A4: i test devono dare minimo 0,80 con la base corretta e −0,18 con la base sbagliata.

### M7 — Unità, liquidità e limiti **[da approvare]**

Le puntate sono in unità teoriche con `T = 100`. Per confrontarle con passo, puntata minima,
liquidità dell'exchange e limiti, tutti espressi in valuta, serve un fattore di conversione.

**Proposta.**
- Parametro di configurazione `unit_value_eur`, **dichiarato dall'utente** e salvato in `config_version`. Default proposto: 1 unità = 1 EUR, etichettato come ipotesi.
- Liquidità **nota** inferiore alla puntata della gamba (liability per una LAY) ⇒ `LIQUIDITY = FAIL`.
- Liquidità ignota ⇒ WARN "capacità non nota" (ADR-022).
- `max_stake` noto e insufficiente ⇒ `LIMIT = FAIL`. Limite ignoto ⇒ WARN.

**Alternativa.** Nessun fattore di conversione. Liquidità e limiti restano sempre UNKNOWN, con WARN,
e il test "liquidità insufficiente" si potrebbe scrivere solo su configurazioni di prova.

### M8 — Arrotondamento e puntate minime

- Passo e puntata minima per bookmaker, convertiti in unità tramite M7.
- Passo ignoto ⇒ 0,01 unità e `ROUNDING = WARN`. Puntata minima ignota ⇒ 0 e WARN.
- Candidati: per ogni gamba, arrotondamento per difetto o per eccesso sul suo passo, quindi 2ⁿ combinazioni (n ≤ 6, al più 64).
- Si scartano i candidati con una puntata positiva sotto il minimo.
- Si sceglie il candidato con **`P_min` massimo**, come da AC-F1-16 approvato. A parità vince `K` minore, poi l'ordine lessicografico delle puntate.
- Nessun candidato valido con `P_min > 0` ⇒ `NET_PROFIT = FAIL` (e `MIN_STAKE = FAIL` se la causa è la puntata minima).
- **Il netto salvato è sempre quello ricalcolato sulle puntate arrotondate.** `K` reale (diverso da T) e ROI netto = `P_min / K`.

### M9 — Selezione delle combinazioni (strutture di copertura 1X2)

Strutture in F1:
- **S-A**: BACK su HOME, DRAW e AWAY, tre gambe su tre esiti diversi.
- **S-B**: BACK `x` + LAY `x` sulla stessa selezione, con la LAY su exchange.

Tutte le altre combinazioni sono rinviate.

**Esclusione a monte.** Prima di formare le combinazioni si escludono le quote che non possono mai
formare un'opportunità:
- mercato disabilitato;
- bookmaker UNAVAILABLE, REFERENCE o DISABLED come gamba;
- classe di ruleset diversa;
- natura non ammessa;
- evento non pre-partita.

Le quote **sospese, obsolete o non allineate restano** nel pool: producono THEORETICAL / `CHECK_FAILED`
oppure la scadenza di un'istanza aperta. Non vengono nascoste.

**Enumerazione.** Per ogni (selezione, lato) si prendono le migliori `K_top = 3` quote per quota
effettiva, con pareggi risolti per codice bookmaker e poi `fact_uid`. Ne risultano ≤ 27 combinazioni
S-A e ≤ 27 S-B per evento. Ogni combinazione con `gross_positive`, o con un'istanza aperta, viene
valutata e registrata. Le altre non lasciano traccia (riga 2 della tabella di decisione).

### M10 — Classificazione, controlli e istanze

- Tabella di decisione di §3.3.5 invariata, valutata in ordine.
- Vincolo CHECK nel database: classe VALIDATED o SUSPICIOUS solo con `gross_positive AND net_positive`.
- Controlli bloccanti di §3.3.6, più `SOLVER`, `LIQUIDITY`, `LIMIT` e `MIN_STAKE` (M2, M7, M8).
- Identità dell'istanza: `opportunity_key` = hash canonico di (evento, mercato, periodo, struttura, gambe ordinate come (bookmaker, selezione, lato)).
- Un'istanza è **aperta** finché la sua ultima valutazione non è EXPIRED. Dopo EXPIRED, una nuova apparizione crea una nuova istanza.

### M11 — Validazione temporale

Valori ipotetici, da calibrare su dati reali (OI-16), salvati in `config_version`:
- età massima alla fonte: `decision_at − observed_at ≤ 120 s`;
- età della copia: `decision_at − available_at ≤ 180 s`;
- allineamento tra gambe: `max − min observed_at ≤ 30 s`;
- solo pre-partita: `decision_at ≤ kickoff − 60 s`. **Il live resta disabilitato in F1** (OI-07).

Altre regole:
- `observed_at` mancante ⇒ `FRESHNESS = UNKNOWN`; `CLOCK_SKEW` ⇒ FAIL.
- **Quote che cambiano durante il calcolo**: la valutazione usa solo `as_of(decision_at)`. Una nuova versione con `available_at > decision_at` è ignorata e sarà valutata al ciclo successivo, dove l'istanza viene aggiornata o scade (STALE / GROSS_GONE).
- **Evento rinviato**: lo stato POSTPONED rende l'evento non giocabile. Non nasce nessuna nuova opportunità; un'istanza aperta ⇒ EXPIRED / `EVENT_STATE`.

### M12 — Indizi di anomalia (SUSPICIOUS)

Soglie ipotetiche (OI-16):
- ROI netto > 5 %;
- quota oltre il 20 % dalla mediana di almeno 3 bookmaker, inclusi i REFERENCE;
- vantaggio dipendente da un solo bookmaker (togliendolo l'arbitraggio lordo scompare) **e** quota fuori consenso;
- salto della quota > 15 % rispetto alla versione precedente negli ultimi 10 minuti.

Il simulatore inietta errori palesi per verificare AC-F1-11.

### M13 — Bookmaker simulati e tre dimensioni **[da approvare]**

I bookmaker simulati ricevono una licenza **simulata**:
- `status = VERIFIED_ACTIVE`, `source_doc = "SIMULATION"`, natura SIMULATED;
- ruolo PLAYABLE, oppure REFERENCE per uno di essi;
- disponibilità UNKNOWN per default, LIMITED o UNAVAILABLE negli scenari di test.

Un vincolo di database impedisce una licenza `SIMULATION` su un bookmaker non simulato. Senza questa
regola nessuna opportunità simulata potrebbe mai essere VALIDATED, e la catena completa non sarebbe
testabile.

### M14 — Persistenza e riproducibilità

Ogni valutazione salva:
- `decision` (R1) con input = le versioni esatte delle quote, gli stati dell'evento, i ruleset e le fee schedule;
- `arb_evaluation`, `arb_leg` (una riga per gamba), `arb_scenario_result` (un profitto per ogni scenario, MAIN e IRREGULAR);
- i candidati di arrotondamento valutati.

Il test di ricostruzione rifà il calcolo dagli input registrati e confronta byte per byte.

---

## 2. Piano di lavoro

| # | Blocco (priorità) | Contenuto | Moduli |
|---|---|---|---|
| W1 | Motore semplificato (1) | condizioni d'uso, formule in Fraction/Decimal, rifiuto della LAY | `arbitrage/simple.py` |
| W2 | Motore generale (2) | payoff, liability, K, simplesso razionale con certificato duale, secondo stadio lessicografico | `arbitrage/lp.py`, `arbitrage/general.py` |
| W3 | Commissioni (3) | fee schedule versionata, quattro basi, gruppi di mercato, `min_fee` | `fees/`, migrazione 0002 |
| W4 | Arrotondamenti e limiti (4) | passi, minimi, 2ⁿ candidati, liquidità, limiti, `unit_value_eur` | `arbitrage/rounding.py`, `arbitrage/capacity.py` |
| W5 | Ruleset (5) | MarketSpec 1X2, scenari, classi di equivalenza, `Ω_irr` | `markets/spec.py`, `markets/scenarios.py`, `markets/rulesets.py` |
| W6 | Classificazione (6) | controlli, flag, tabella di decisione, istanze, rischi residui, linguaggio | `arbitrage/checks.py`, `arbitrage/classify.py`, `arbitrage/opportunities.py` |
| W7 | Validazione temporale (7) | freschezza, allineamento, sospensione, CLOCK_SKEW, stato evento, rinvio | `arbitrage/validation.py` |
| W8 | Test (8) | property test P1–P11, esempi A1–A5, scenari avversariali, leakage, DB, prestazioni | `tests/…` |
| W9 | Integrazione | fase decisionale del ciclo sotto lease; simulatore esteso (ruleset, fee, LAY con liquidità, sospensioni, rinvii, errori palesi); bookmaker a tre dimensioni; CLI `fq arb` | `arbitrage/phase.py`, `providers/simulated.py`, `cli.py` |

Migrazione `0002_f1_arbitrage`:
- tabelle di configurazione: `market_def`, `settlement_ruleset`, `fee_schedule`, `bookmaker_license`, `bookmaker_role`, `bookmaker_operational_note`;
- tabelle di arbitraggio: `arb_opportunity`, `arb_evaluation`, `arb_leg`, `arb_scenario_result`;
- vincoli: CHECK di classe, trigger append-only su valutazioni, gambe e scenari, FK di `arb_leg.quote_fact_uid` verso `fact_registry`.

Ordine di lavoro: W5 → W1 → W2 → W3 → W4 → W7 → W6 → W9, con i test di ogni blocco scritti insieme
al blocco (W8). Al termine: CI su SQLite e PostgreSQL e report F1.

---

## 3. Test

### 3.1 Test richiesti nella revisione

| Caso | Test proposto | Verifica |
|---|---|---|
| Due, tre e più esiti | Motore generale su insiemi di scenari astratti con n = 2…6 (property); 1X2 con 3; BACK+LAY = 2 gambe su 3 scenari | P1, P2, P6, P8 per ogni n |
| Quote identiche | 3,00/3,00/3,00 ⇒ `S = 1` esatto ⇒ nessuna opportunità; pareggi deterministici nella scelta delle quote | `gross_positive` falso; stessa scelta tra esecuzioni |
| Margini positivi, nulli, negativi | A1 (S = 0,992063); S = 1; S = 1,0333 (1,25/6,00/15,00) | classe e registrazione corrette |
| Commissioni differenti | Aliquote BACK ≠ LAY; basi per puntata, netto mercato, puntata, nessuna; A4 | 0,80 contro −0,18; P4 monotonia |
| Puntate minime e incrementi | A5 (−0,10 contro +0,50); minimo che esclude candidati; passo ignoto ⇒ WARN | P7; `MIN_STAKE` FAIL |
| Liquidità insufficiente | LAY con liability > liquidità nota | `LIQUIDITY` FAIL ⇒ mai VALIDATED |
| Una gamba non disponibile | Quota SUSPENDED; bookmaker UNAVAILABLE | THEORETICAL/`CHECK_FAILED`; istanza aperta ⇒ EXPIRED/`LEG_UNAVAILABLE`; UNAVAILABLE escluso |
| Quote che cambiano durante il calcolo | Inserimento concorrente di nuove versioni durante la valutazione (thread separato) | output identico a `as_of(decision_at)`; ciclo successivo aggiorna o fa scadere |
| Eventi rinviati | Stato POSTPONED prima e dopo l'apertura di un'istanza; scenario irregolare di rinvio | nessuna nuova opportunità; EXPIRED/`EVENT_STATE`; `P(POSTPONED_VOID) = 0` |
| Mercati con regolamenti differenti | Quote su classi di ruleset diverse (property) | mai nella stessa combinazione; ruleset ignoto ⇒ mai VALIDATED |
| Solutore non convergente | Limite di iterazioni forzato; solutore finto che restituisce ITERATION_LIMIT | `SOLVER = UNKNOWN`; nessuna nuova opportunità |
| Scenario non coperto | Esito non definito per una gamba in uno scenario; struttura con 2 esiti su 3 | `COVERAGE = UNKNOWN` (mai VALIDATED) / `INCOMPLETE` (nessuna opportunità) |
| Lordo positivo, netto non positivo | A2; property P11 su input casuali; vincolo CHECK del DB | THEORETICAL/`NET_NOT_POSITIVE`; riga incoerente rifiutata |

### 3.2 Criteri di accettazione

Restano validi AC-F1-01…17 di PLAN.md. **AC-F1-10** richiede un obiettivo di prestazioni (OI-18).
Proposta: fase decisionale ≤ 10 s su runner CI standard, con il simulatore di riferimento di circa
30 eventi e 20.000 quote.

Nuovi criteri proposti:

| ID | Criterio |
|---|---|
| AC-F1-18 | Tutti i casi della tabella 3.1 hanno almeno un test e passano su SQLite e PostgreSQL |
| AC-F1-19 | Ogni soluzione del solutore ha un certificato duale verificato in aritmetica esatta; il simplesso coincide con l'enumerazione dei vertici su ≥ 500 problemi casuali |
| AC-F1-20 | Le valutazioni sono identiche byte per byte tra SQLite e PostgreSQL, tra Python 3.11–3.13 e tra due esecuzioni (R1) |
| AC-F1-21 | Nessun segnale, outbox o notifica prodotti in F1; tutti gli output marcati SIMULATED |

---

## 4. Decisioni richieste prima di iniziare

| # | Decisione | Proposta |
|---|---|---|
| 1 | M1: solutore | Simplesso razionale esatto interno (R1, nessuna dipendenza) |
| 2 | M5: equivalenza dei ruleset | Stretta in F1 |
| 3 | M7: conversione unità ↔ valuta | `unit_value_eur` dichiarato, default 1 (ipotesi etichettata) |
| 4 | M13: licenze dei bookmaker simulati | Licenza simulata VERIFIED_ACTIVE marcata SIMULATION, vietata sui bookmaker non simulati |
| 5 | M9: strutture di copertura | Solo S-A (3 BACK) e S-B (BACK+LAY) in F1 |
| 6 | M11, M12: soglie ipotetiche | Valori indicati, da ricalibrare in F3 |
| 7 | OI-18: obiettivo di prestazioni | ≤ 10 s per la fase decisionale sul simulatore di riferimento |
| 8 | ADR-023 rev. 0.2.2 | Nessun float nel solutore (conseguenza di #1) |

Restano aperte e non bloccano F1:
- ADR-026 (PR #1) e ADR-027 (UNCERTAIN, F2);
- OI-01 (nessuna fonte reale);
- OI-03, OI-04, OI-22 (ruleset, commissioni e passi reali, F3);
- OI-17 (versioni CI, già in uso).
