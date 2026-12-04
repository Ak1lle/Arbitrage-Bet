# Confronto delle fonti dati reali (proposta, da approvare)

Data della ricerca: 4 dicembre 2026. **Nessuna fonte è stata acquistata, registrata o collegata.**
Prezzi e limiti cambiano spesso: molte cifre vengono da siti di confronto scritti da concorrenti
(quindi di parte) e vanno ricontrollate sulla pagina ufficiale prima di qualsiasi decisione. Le cifre
incerte o in conflitto tra fonti sono segnate con ⚠️.

## 1. Il criterio decisivo: bookmaker utilizzabili dall'Italia

Un arbitraggio serve solo se **ogni gamba** si può giocare su un operatore a cui hai accesso legale.
Per un residente in Italia significa bookmaker con **licenza ADM** (Snai, Sisal, Lottomatica,
Eurobet, Goldbet, Planetwin365, BetFlag, AdmiralBet, Betsson IT, LeoVegas IT, 888 IT, Betfair
Exchange Italia…). Molti aggregatori "europei" coprono soprattutto siti .com (Pinnacle, 1xBet,
Marathonbet) **non utilizzabili dall'Italia**: utili come riferimento di prezzo, non come gambe di un
arbitraggio. Il sistema dovrà quindi distinguere bookmaker "giocabili" e "solo riferimento"
(nuovo campo in `bookmakers`).

Altri criteri, in ordine di importanza per l'arbitraggio:
1. **Freschezza**: timestamp di aggiornamento per singolo bookmaker; WebSocket/streaming per il live.
2. **Mercati**: almeno 1X2, Over/Under, handicap asiatico, BTTS, doppia chance.
3. **Costo per volume di chiamate** (vedi stima al §4).
4. **Stato e limiti**: indicazione di quote sospese; limiti di puntata (quasi nessuno li fornisce).
5. **Condizioni d'uso**: uso personale, conservazione dello storico.

## 2. Fonti di quote

| Fonte | Bookmaker ADM italiani | Copertura totale | Gratis | A pagamento | Live / streaming | Note |
|---|---|---|---|---|---|---|
| **odds-api.io** | Sì: Snai, Sisal, Goldbet, Eurobet, Lottomatica, Planetwin365, BetFlag, AdmiralBet, Stanleybet, Quigioco | 500+ | Nuove chiavi gratuite sospese dal 27/08/2026 ⚠️ | Da £49/mese (2 bookmaker) a £229 (15); 5.000 richieste/ora; tutti i mercati ⚠️ (una pagina indica "da $65") | Live dal piano a pagamento | Il prezzo dipende dal **numero di bookmaker** scelti |
| **odss-api.com** | Sì, dichiara 40+ ADM | Italia + bet365/Pinnacle come riferimento | Sì, permanente (quota mensile non trovata) | Prezzi pubblici ma non letti ⚠️ | Non verificato | Specializzato Italia; timestamp per bookmaker; fornitore piccolo, affidabilità da verificare |
| **OddsPapi** | Parziale: AdmiralBet, BetFlag, Lottomatica, Planetwin365, LeoVegas, PokerStars, Betsson, 888 IT (Snai/Sisal/Eurobet non trovati) | 300–370 | 250 richieste/mese, tutti i bookmaker, storico incluso; **niente live né WebSocket** | Su preventivo; "da ~$49" secondo terzi ⚠️ | WebSocket solo piano B2B | Include Pinnacle, Betfair Exchange, SBOBet come riferimento |
| **The Odds API** | No (regione `eu` = soprattutto .com: Pinnacle, Unibet, 1xBet, Betfair…) | ~40 per regione | 500 crediti/mese | $30 (20k crediti), $59 (100k), $119 (5M), $249 (15M) | Polling; nessuno streaming | Costo = mercati × regioni per chiamata. Pinnacle ripreso dal sito pubblico, con ritardo |
| **Betfair Exchange API (Italia)** | Sì (è un exchange con licenza ADM) | Solo Betfair | Chiave "delayed" gratuita per sviluppo | Chiave live: £499 una tantum, ma la pagina italiana dice "nessuna commissione di attivazione" ⚠️ | Sì (Stream API) | Serve un **conto Betfair.it a tuo nome**; commissione sulle vincite (il sistema la gestisce già) |
| **API-Football (api-sports)** | Non verificato | "140+ bookmaker", 42 mercati | 100 richieste/giorno | Da ~$19/€19 al mese; quote premium ~€129 ⚠️ | Quote live "limitate" | Più adatto a calendario e statistiche che all'arbitraggio |
| **Sportmonks (Odds add-on)** | Non verificato | 42 mercati | No | Base da €29 + add-on quote €129–199/mese ⚠️ | — | Prezzi trasparenti ma costoso per il nostro uso |
| **SharpAPI** | Non verificato | 15–30+ bookmaker USA/globali | 12 richieste/minuto | Da ~$45–50 a $229/mese ⚠️ | Streaming come add-on | Orientato agli USA |
| **OpticOdds / OddsJam** | — | Molto ampia | Solo demo | Su preventivo (stime da $299 a ~$5.000/mese) ⚠️ | Sì | Livello enterprise: sproporzionato ora |
| **Pinnacle API ufficiale** | — | — | — | — | — | **Chiusa al pubblico dal 23/07/2025**. Gli scraper non ufficiali vanno evitati |

## 3. Fonti per calendario ed eventi

| Fonte | Gratis | Note |
|---|---|---|
| **football-data.org** | 12 competizioni (top 5 campionati, Champions League…), 10 richieste/minuto, risultati in ritardo | Sufficiente come calendario "ufficiale" (ruolo di `sim_fixtures`); il live richiede un piano a pagamento ⚠️ |
| Eventi forniti dagli stessi aggregatori di quote | Inclusi | Già gestiti dal nostro collector come seconda fonte |

## 4. Stima del consumo (pre-match)

Esempio: 8 competizioni, 1X2 + Over/Under + handicap asiatico, scansione ogni 2 minuti:
- 720 scansioni al giorno × 8 competizioni ≈ **5.800 chiamate al giorno** (≈ 175.000 al mese) se una chiamata restituisce tutte le partite e tutti i mercati di una competizione;
- con The Odds API ogni chiamata costa *mercati × regioni* crediti → ≈ 17.000 crediti al giorno (≈ 520.000 al mese): piano da $119;
- i piani gratuiti (250–500 chiamate/crediti al mese) bastano solo per **test di integrazione**, non per il monitoraggio continuo.

Il live richiede aggiornamenti in pochi secondi: in pratica serve uno streaming (Betfair Stream API, piani B2B) e va affrontato dopo il pre-match.

## 5. Raccomandazione

**Fase A: gratuita, per validare il sistema con dati reali (nessun costo)**
1. **odss-api.com** (piano gratuito): unica fonte gratuita che dichiara copertura ampia dei bookmaker ADM.
2. **OddsPapi** (piano gratuito): seconda fonte indipendente con alcuni bookmaker ADM e riferimenti sharp (Pinnacle, Betfair). Serve a verificare identificazione degli eventi e coerenza delle quote tra fonti.
3. **football-data.org** (gratuito): calendario ufficiale.
4. *(Facoltativo)* **Betfair Exchange Italia**, chiave delayed: solo se hai già o vuoi aprire un conto Betfair.it.

Obiettivo: misurare per 1–2 settimane in sola lettura la freschezza reale dei timestamp, i mercati
effettivamente presenti, gli errori di identificazione e quanti arbitraggi verificati compaiono sui
soli bookmaker ADM. Con i limiti gratuiti le scansioni saranno rade: è una verifica, non un servizio.

**Fase B: a pagamento, solo se la Fase A è convincente**
- **odds-api.io** piano Starter/Growth (£99–179/mese ⚠️) con i 5–10 bookmaker ADM più utili, *oppure*
  il piano a pagamento di odss-api se si dimostra affidabile.
- Per il live: Betfair Stream API (se c'è il conto) o un piano con streaming, da valutare dopo.

**Da evitare**: scraping dei siti dei bookmaker (vietato dalle condizioni d'uso), scraper non ufficiali
di Pinnacle, fornitori enterprise (costo sproporzionato), aggregatori con soli siti .com come fonte primaria.

## 6. Nota legale e operativa (non è consulenza legale)

Le fonti consultate concordano che l'arbitraggio (surebet) non è vietato in modo esplicito dalla legge
italiana, ma i bookmaker ADM possono **limitare le puntate o chiudere il conto** di chi lo pratica con
regolarità, e i regolamenti cambiano da operatore a operatore. L'uso di conti intestati ad altri può
avere rilievo penale. Prima di usare i segnali conviene leggere i termini di ogni operatore e, in caso
di dubbio, chiedere ad ADM o a un legale. Il sistema resta solo informativo.

## 7. Cosa serve per procedere con la Fase A

- La tua **approvazione** delle fonti della Fase A.
- **Registrazione a tuo nome** sui siti scelti (le chiavi sono personali e legate alle loro condizioni d'uso).
  Le chiavi andranno solo nel file `.env` (`FQ_ODSS_API_KEY`, `FQ_ODDSPAPI_KEY`, `FQ_FOOTBALL_DATA_KEY`):
  mai in chat né nel codice.
- Poi implemento i provider reali con test basati su risposte registrate, marcati `REAL`, separati dai dati simulati.

## Fonti consultate

- The Odds API: [prezzi e limiti (recensione)](https://sportsapis.dev/apis/the-odds-api), [bookmaker per regione](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html), [documentazione v4](https://the-odds-api.com/liveapi/guides/v4/), [confronto prezzi 2026](https://oddspapi.io/blog/odds-api-pricing-2026-comparison/)
- odds-api.io: [prezzi](https://odds-api.io/pricing), [bookmaker italiani](https://odds-api.io/sportsbooks/italy), [Snai](https://odds-api.io/sportsbooks/snai-it), [piano gratuito](https://odds-api.io/pricing/free)
- odss-api.com: [API quote Italia](https://odss-api.com/odds-api-italy), [pagina principale](https://odss-api.com/en)
- OddsPapi: [piano gratuito](https://oddspapi.io/blog/free-odds-api-350-bookmakers/), [bookmaker](https://oddspapi.io/sportsbooks), [recensione prezzi](https://sportsapis.dev/apis/oddspapi), [alternativa (concorrente)](https://sharpapi.io/compare/oddspapi-alternative)
- Betfair: [FAQ Exchange API](https://developer.betfair.com/en/exchange-api/faq/), [Exchange italiano](https://docs.developer.betfair.com/display/1smk3cen4v3lu3yomq5qye0ni/Betting+On+Italian+Exchange), [accesso Italia](https://support.developer.betfair.com/hc/en-us/articles/26096487231644-How-Do-I-Access-Betfair-Italy-Exchange-via-the-API)
- API-Football: [guida ufficiale](https://www.api-football.com/news/post/how-to-get-started-with-api-football-the-complete-beginners-guide), [recensione](https://www.apisports.net/providers/apifootball)
- Sportmonks / OpticOdds / OddsJam: [confronto fornitori](https://sportsgameodds.com/blog/comparing-odds-api-providers), [OpticOdds](https://odds-api.io/compare/optic-odds), [Sportmonks betting API](https://www.sportmonks.com/football-api/solutions/sports-betting-api/)
- SharpAPI: [prezzi](https://sharpapi.io/pricing), [documentazione prezzi](https://docs.sharpapi.io/pricing)
- Pinnacle: [documentazione (chiusura API)](https://github.com/pinnacleapi/pinnacleapi-documentation), [alternative](https://odds-api.io/blog/pinnacle-api-shutdown-alternatives)
- football-data.org: [limiti piano gratuito](https://www.thestatsapi.com/blog/football-data-org-free-tier-limits-2026), [policy API](https://docs.football-data.org/general/v4/policies.html)
- Aspetti legali: [Diretta.it – surebet](https://www.diretta.it/scommesse/guida/surebet-cose-e-come-funziona/), [Goal.com – surebet](https://www.goal.com/it/scommesse/surebet/blteb6a1c269977a913), [deQuo – multi-account](https://www.dequo.it/articoli/matched-betting-multi-account)
