# Simulatore

File: `src/football_quant/simulation/`. Tutti i dati prodotti sono `SIMULATED` e i nomi dei
bookmaker terminano con "(SIM)". Deterministico a parità di seed e ancora temporale.

**Mondo (`world.py`)**: 50 squadre reali del registro con forze casuali; 8 competizioni (7
campionati + Champions League); calendario su ~36 ore, la prima partita di ogni competizione già
in corso; gol con minuto; una partita rinviata. Probabilità vere da matrice di Poisson condizionata
al punteggio e al tempo rimanente.

**Bookmaker (`bookmakers.py`)**: 10 operatori di fantasia con margine 0.8–6.5%, distorsione
persistente e rumore, aggiornamento a intervalli (il prezzo riflette lo stato del mondo al
momento dell'aggiornamento: ritardo realistico in live), rare quote "in ritardo" (+2.5–6%), rarissimi
errori palesi (+60%), sospensioni dopo i gol e casuali, limiti di puntata, un exchange con
commissione 5%, un bookmaker con regolamento diverso.

**Provider (`providers.py`)**
| Provider | Ruolo | Particolarità |
|---|---|---|
| sim_fixtures | calendario | crea gli eventi, include le partite rinviate |
| sim_oddsfeed_eu | 5 bookmaker | "1X2", "Over/Under", AH con linea dal lato dell'esito, limiti forniti, mercati "Corners" e "Any Other" non normalizzabili |
| sim_exchange_hub | 5 bookmaker | nomi squadra come esiti, linea nell'esito ("Over 2.5"), handicap europeo sul lato ospite, Draw No Bet, orari a volte sfasati di 5', due nomi squadra non riconoscibili, limiti assenti |

Disservizi casuali per minuto (2–8%) per verificare la gestione dei provider non disponibili.
