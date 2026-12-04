# Criticità aperte e decisioni proposte — v0.2.1

Data: 2026-12-04. Ogni voce indica chi deve decidere e quale fase blocca.

## 1. Decisioni proposte (non decise)

| ID | Proposta | Riferimento | Stato |
|---|---|---|---|
| OI-10 | **PR #1**: chiusura senza merge, branch `claude/football-quant-phase1` conservato come storico dello spike | ADR-026 | Proposta; nessuna azione eseguita sulla PR #1 |
| OI-13 | **Consegne UNCERTAIN**: nessun reinvio automatico per default; riconciliazione manuale; reinvio automatico eventualmente configurabile in futuro | ADR-027 | Proposta; si applica in F2 |
| OI-01 | **Fonti reali**: nessuna approvazione in questa revisione. Le fonti della Fase A in DATA_SOURCES.md restano candidate. Nessun provider reale collegato, nessuna API acquistata, nessuna credenziale richiesta | ADR-006 | Nessuna approvazione |

## 2. Criticità aperte

| ID | Criticità | Perché conta | Decide | Blocca |
|---|---|---|---|---|
| OI-02 | Prezzi, limiti e copertura delle API **non verificati direttamente** | Non si può stimare il costo della Fase B | Verifica sulle pagine ufficiali + utente | F3 (piano a pagamento) |
| OI-03 | **Profili dei ruleset** dei bookmaker ADM, inclusi gli scenari irregolari (abbandono, rinvio), da compilare a mano dai regolamenti | Senza ruleset nessuna opportunità reale può essere VALIDATED | Lavoro manuale da pianificare | F3 |
| OI-04 | **Commissioni Betfair Italia** (aliquote BACK/LAY, base) e costo della chiave live: informazioni in conflitto | Fee sconosciuta ⇒ non VALIDATED; le gambe LAY reali dipendono da questo | Verifica sulla documentazione ufficiale | F3 (se exchange) |
| OI-05 | **Riferimento di chiusura** per il CLV in Italia | Definisce `p_close_fair` | Utente, su proposta | F7 |
| OI-06 | **Trattamento fiscale** delle vincite | Non modellato né dichiarato | Fuori perimetro salvo decisione | — |
| OI-07 | **Latenza raggiungibile** per il live con fonti a polling | Il live potrebbe non essere utilizzabile senza streaming | Misura in F3 | Abilitazione live |
| OI-08 | **Fonte xG** reale | Senza fonte solo xG stimati o nessuno | Utente | F6 |
| OI-09 | **Stima della fattibilità esecutiva** (tutte le gambe giocabili in tempo) | Oggi solo rischi qualitativi | Dopo F5 | — |
| OI-11 | **Rinvii e re-identificazione** degli eventi tra fonti | Rischio di gambe su partite diverse | Regole in F1, verifica in F3 | F3 |
| OI-12 | **Limiti di invio Telegram** effettivi | Dimensionamento di backoff e raggruppamento | Verifica sulla documentazione ufficiale | F2 |
| OI-14 | **Hosting, backup, conservazione** dei fatti append-only | Costi e prestazioni | Utente | F9 |
| OI-15 | **Condizioni d'uso** delle fonti e aspetti legali dell'arbitraggio | Conformità | Utente (eventualmente con un legale) | F3 |
| OI-16 | **Soglie** (freschezza, allineamento, ROI sospetto, isteresi, TTL dei segnali) da calibrare su dati reali | Valori attuali sono ipotesi del prototipo | Misura in F3 | VALIDATED su dati reali |
| OI-17 | **Versione di PostgreSQL** e servizio CI. Proposta F0: PostgreSQL 16 (immagine `postgres:16` nel job CI; in locale 16.15) e Python 3.11–3.13 | Riproducibilità della CI | Utente (approvazione della proposta) | — |
| OI-18 | **Obiettivo di prestazioni** di AC-F1-10 | Criterio misurabile | Proposta in F0 | F1 |
| OI-19 | **Solutore lineare** per il motore generale (SciPy o alternativa), tolleranze e comportamento su problemi degeneri | Le puntate sono R2; serve un comportamento definito se il solutore non converge (proposta: nessuna opportunità, controllo UNKNOWN) | Proposta in F1 | F1 |
| OI-20 | **Valori di TTL e heartbeat** della lease (proposta 60 s / 20 s / margine di commit 5 s, impostazioni `FQ_LEASE_*`) e durata massima della fase decisionale; non ancora misurati su carichi reali | Troppo breve ⇒ cicli interrotti; troppo lungo ⇒ recupero lento | Misura in F0/F1 | F0 |
| OI-21 | **ε_u** per `unresolved_mass` (proposta 1e-12) e trattamento di modelli senza forma prodotto della coda | Precisione degli intervalli 1X2 | Proposta in F6 | F6 |
| OI-22 | **Passi di puntata e puntate minime** reali dei bookmaker ADM | Gli arrotondamenti possono annullare il profitto (esempio A5) | Raccolta manuale con fonte | F3 |
| OI-23 | **Disponibilità operativa dei bookmaker**: unica fonte ammessa è la dichiarazione dell'utente; senza dichiarazione resta UNKNOWN | Ogni segnale reale mostrerà "accessibilità non verificata" finché l'utente non dichiara | Utente | — |
| OI-24 | **Verifica delle licenze ADM** sull'elenco ufficiale (data e frequenza di riverifica) | Prerequisito del ruolo PLAYABLE | Lavoro manuale | F3 |

## 3. Risolte in questa revisione (v0.2.1)

| Problema | Soluzione | Riferimento |
|---|---|---|
| Formula `S < 1` applicata anche alle LAY | Motore semplificato con condizioni d'uso + motore generale a matrice di payoff | ADR-024 |
| Incoerenza della massa residua | Decomposizione esatta della coda, `unresolved_mass` esplicita | ADR-019 |
| Classificazione lordo/netto ambigua | Tabella di decisione ordinata, vincolo CHECK | ADR-010 |
| Riferimento polimorfico della lineage | `fact_registry` con chiavi esterne reali e vincolo anti-futuro | ADR-025 |
| Bit-identicità promessa senza condizioni | Livelli R1/R2 | ADR-025 |
| Lock senza heartbeat né fencing | Lease con token, heartbeat, recupero dopo crash | ADR-018 |
| AC-F0-12 oltre il perimetro di F0 | Outbox minimo in F0; consegna in F2 (AC-F2-01…05) | ADR-016, PLAN |
| Licenza confusa con accessibilità | Tre dimensioni separate | ADR-013 |
