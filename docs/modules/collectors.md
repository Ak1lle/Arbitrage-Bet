# Event Collector e Odds Collector

File: `src/football_quant/collectors/`.

## Event Collector (`events.py`)
1. Competizione: nome o alias del registro (`reference/teams.json`); sconosciuta → quarantena.
2. Squadre (`entity_resolution.py`), cercate solo tra le squadre del paese della competizione
   (tutte per le coppe UEFA):
   - alias esatto dopo normalizzazione (`core/text.py`: accenti, punteggiatura, sigle societarie);
   - somiglianza testuale ≥ 0.88 con distacco ≥ 0.05 dal secondo candidato → alias per fonte con
     metodo `FUZZY` e confidenza salvata;
   - altrimenti quarantena (`UNRESOLVED` / `AMBIGUOUS`). Il registro è l'unica autorità.
3. Evento: un ID esterno già noto si ricollega; altrimenti si cerca un evento con stesse squadre,
   stesso ordine casa/trasferta e calcio d'inizio entro `FQ_KICKOFF_TOLERANCE_S` (default 2 h).
   - Squadre invertite → `HOME_AWAY_SWAPPED` in quarantena (mai corretto in automatico).
   - Solo il provider del calendario crea eventi; gli altri → `EVENT_NOT_FOUND`.
   - ID canonico: `EV-` + hash(competizione, casa, trasferta, data del calcio d'inizio).
4. Fase (PRE_MATCH / LIVE / FINISHED / POSTPONED / CANCELLED), minuto e punteggio: decide il
   provider del calendario; gli altri aggiornano solo se il calendario tace da oltre 120 s.

## Odds Collector (`odds.py`)
- Bookmaker aggiornati dal provider (codice univoco; conflitti → quarantena).
- Ogni quota: evento noto per quella fonte → normalizzazione → chiave
  (evento, bookmaker, mercato, esito).
- `odds_quotes` (storico): nuova riga solo se cambiano quota, stato o limiti.
- `odds_current`: aggiornata a ogni conferma (timestamp del bookmaker e di acquisizione).
- Provider non disponibile → nessuna scrittura; le quote invecchiano e la validazione le scarta.
- Snapshot riuscito → le quote precedenti non più presenti diventano `CLOSED`.
- Quote duplicate nello stesso snapshot → si tiene la più recente, l'altra in quarantena.

## Quarantena (`quarantine.py`)
Raggruppata per impronta (fonte, tipo, motivo, dettaglio) con contatore e date. Visibile nella
pagina Overview. Un alias si aggiunge al registro solo dopo revisione umana.
