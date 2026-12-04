# Criticità ancora aperte — v0.2

Data: 2026-12-04. Ogni voce indica chi deve decidere e quale fase blocca.

| ID | Criticità | Perché conta | Decide | Blocca |
|---|---|---|---|---|
| OI-01 | **Approvazione delle fonti Fase A** (odss-api, OddsPapi, football-data.org, Betfair delayed facoltativo) | Senza fonti approvate niente dati reali | Utente | F3 |
| OI-02 | Prezzi, limiti e copertura delle API **non verificati direttamente** (fonti in parte di parte, dati in conflitto) | Non si può stimare il costo della Fase B | Verifica sulle pagine ufficiali + utente | F3 (piano a pagamento) |
| OI-03 | **Profili dei ruleset** dei bookmaker ADM da compilare a mano dai regolamenti (supplementari, rinvii, abbandono, push) | Senza ruleset nessuna opportunità può essere VALIDATED con dati reali | Lavoro manuale da pianificare | F3 |
| OI-04 | **Commissioni Betfair Italia** e costo della chiave live: informazioni in conflitto | Fee sconosciuta ⇒ non VALIDATED | Verifica sulla documentazione ufficiale | F3 (se Betfair) |
| OI-05 | **Riferimento di chiusura** per il CLV in Italia (Pinnacle non accessibile; alternative: consenso ADM senza margine, Betfair) | Definisce `p_close_fair` | Utente, su proposta | F7 |
| OI-06 | **Trattamento fiscale** delle vincite in Italia | Non è modellato né dichiarato; il sistema non lo considera | Fuori perimetro salvo decisione | — |
| OI-07 | **Latenza raggiungibile** per il live con fonti a polling | Il live potrebbe essere non utilizzabile senza streaming | Misura in F3 | Abilitazione live |
| OI-08 | **Fonte xG** (reale) da scegliere | Senza fonte solo xG stimati o nessuno | Utente | F6 |
| OI-09 | **Stima della fattibilità esecutiva** (probabilità che tutte le gambe siano giocabili in tempo) | Oggi solo rischi qualitativi; un modello richiede dati di persistenza | Dopo F5 | — |
| OI-10 | **Destino della PR #1** (unire come storico dello spike o chiudere) | Chiarezza del ramo principale | Utente | F0 (punto di partenza) |
| OI-11 | **Rinvii e re-identificazione** degli eventi tra fonti (orario cambiato, ID esterni diversi) | Rischio di eventi duplicati o gambe su partite diverse | Regole in F1, verifica in F3 | F3 |
| OI-12 | **Limiti di invio Telegram** effettivi per chat/bot | Dimensionamento di backoff e raggruppamento | Verifica sulla documentazione ufficiale | F2 |
| OI-13 | **Politica UNCERTAIN** di default (reinvio con possibile duplicato o nessun reinvio) | Duplicati vs messaggi persi | Utente | F2 |
| OI-14 | **Hosting, backup, conservazione** dei fatti append-only (crescita stimata non ancora misurata) | Costi e prestazioni | Utente | F9 |
| OI-15 | **Condizioni d'uso** delle fonti (uso personale, conservazione dello storico) e aspetti legali dell'arbitraggio | Conformità | Utente (eventualmente con un legale) | F3 |
| OI-16 | **Soglie** (freschezza, allineamento, ROI sospetto, isteresi, TTL) da calibrare su dati reali | Valori attuali sono ipotesi del prototipo | Misura in F3 | VALIDATED su dati reali |
| OI-17 | **Versione di PostgreSQL** e servizio CI (GitHub Actions con servizio o container) | Riproducibilità della CI | Proposta in F0 | F0 |
| OI-18 | **Obiettivo di prestazioni** di AC-F1-10 da fissare | Criterio misurabile | Proposta in F0 | F1 |
