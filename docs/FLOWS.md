# Diagrammi dei flussi — v0.2

Diagrammi Mermaid (GitHub li mostra come grafici). Descrivono il progetto, non codice esistente.

## 1. Ciclo completo

```mermaid
flowchart TD
    S([Scheduler]) --> L{Lock di ciclo<br/>acquisito?}
    L -- no --> SK[cycle.status = SKIPPED] --> E([Fine])
    L -- sì --> I[INGESTIONE<br/>un provider per volta]
    I --> D[DECISIONE<br/>decision_at = clock.now&#40;&#41;]
    D --> R[Rilascio lock] --> E
    D -.eventi in outbox.-> N[[Notifier<br/>processo separato]]
    V[[Valutazione<br/>asincrona]] -.legge risultati e chiusure.-> DB[(Fatti)]
```

## 2. Ingestione di un provider (transazione propria)

```mermaid
flowchart TD
    A[Registro provider] --> B{approval_status<br/>= APPROVED<br/>o simulato?}
    B -- no --> X[Provider non avviato]
    B -- sì --> C[fetch → ProviderResult<br/>fetched_at, fingerprint, response_hash]
    C --> C2{provider_status}
    C2 -- DOWN / RATE_LIMITED / ERROR --> C3[ingestion_run registrato<br/>nessun dato sostitutivo]
    C2 -- OK / DEGRADED --> D{run con stesso<br/>fingerprint+hash<br/>già salvato?}
    D -- sì --> D1[Ignorato: idempotenza]
    D -- no --> F[Validazione contratto DTO]
    F --> G[Identità evento e squadre]
    G -- non risolto --> Q[Quarantena]
    G --> H[Normalizzazione mercato + ruleset]
    H -- non normalizzabile --> Q
    H --> T{observed_at ><br/>fetched_at + tolleranza?}
    T -- sì --> T1[flag CLOCK_SKEW]
    T --> W[INSERT fatti append-only]
    T1 --> W
    W --> K[COMMIT<br/>available_at = istante del commit]
    K --> U[Aggiorna cache *_current]
```

## 3. Decisione di arbitraggio

```mermaid
flowchart TD
    A[decision_at fissato] --> B[as_of&#40;decision_at&#41;<br/>quote, stati evento, ruleset, fee]
    B --> C[Gruppi per evento ×<br/>classe di equivalenza]
    C --> D[Migliori quote per esito<br/>solo PLAYABLE per le gambe]
    D --> E{S < 1 dopo<br/>commissioni?}
    E -- no --> E1{Opportunità<br/>aperta?}
    E1 -- sì --> EX[EXPIRED_ARB]
    E1 -- no --> Z([nessuna azione])
    E -- sì --> F[THEORETICAL_ARB]
    F --> G[Validazione: identità, stato, equivalenza,<br/>natura, freschezza, allineamento, skew,<br/>sospensioni, copertura, limiti, profitto netto]
    G -- FAIL / UNKNOWN bloccante --> F1[resta THEORETICAL]
    G -- PASS --> H{Indizi di anomalia?}
    H -- sì --> SU[SUSPICIOUS_ARB]
    H -- no --> VA[VALIDATED_ARB]
    F1 --> LIN
    SU --> LIN
    VA --> LIN
    EX --> LIN
    LIN[arb_evaluation + arb_leg<br/>decision + decision_input] --> SIG[Signal Engine]
```

## 4. Ciclo di vita del segnale

```mermaid
stateDiagram-v2
    [*] --> CANDIDATE
    CANDIDATE --> REJECTED: non VALIDATED / SUSPICIOUS / politica / soglie
    CANDIDATE --> ACTIVE: VALIDATED e conforme
    ACTIVE --> UPDATED: variazione oltre isteresi
    UPDATED --> UPDATED: nuova variazione
    ACTIVE --> REVOKED: condizione violata
    UPDATED --> REVOKED: condizione violata
    ACTIVE --> EXPIRED: scadenza / evento non giocabile
    UPDATED --> EXPIRED: scadenza / evento non giocabile
    REJECTED --> [*]
    REVOKED --> [*]
    EXPIRED --> [*]
```

Ogni freccia crea `signal_version` + `signal_transition` + (se notificabile) `outbox_event`
nella **stessa transazione**, con compare-and-set su `signal.version`.

## 5. Valutazione (separata dal ciclo di vita)

```mermaid
flowchart LR
    R[result_fact OFFICIAL] --> LO[leg_outcome per ogni gamba<br/>con ruleset del bookmaker]
    LO --> OE[Esito opportunità<br/>profitto teorico vs previsto]
    Q[Sequenza arb_evaluation] --> P[Persistenza:<br/>durata, sopravvivenza 30/60/120 s]
    CL[closing_line_fact] --> CLV[CLV value<br/>DEFINED / UNDEFINED]
    OE --> SE[signal_evaluation]
    P --> SE
    CLV --> SE
```

## 6. Consegna delle notifiche

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> SENDING: lease acquisito
    SENDING --> SENT: risposta OK, message_id salvato
    SENDING --> RETRY_WAIT: errore con risposta (429, 5xx)
    SENDING --> FAILED: errore permanente (400, 403)
    SENDING --> UNCERTAIN: timeout o crash dopo l'invio
    RETRY_WAIT --> SENDING: next_attempt_at raggiunto
    RETRY_WAIT --> FAILED: tentativi esauriti
    UNCERTAIN --> SENDING: politica = reinvio (possibile duplicato)
    UNCERTAIN --> FAILED: politica = nessun reinvio
    SENT --> [*]
    FAILED --> [*]
```

Un lease scaduto in SENDING senza esito registrato porta a UNCERTAIN (non a PENDING).

## 7. Query point-in-time e test anti-leakage

```mermaid
flowchart LR
    subgraph Dati
      P[Fatti passati<br/>available_at ≤ T]
      F[Fatti futuri avvelenati<br/>available_at > T]
    end
    P --> Q[as_of&#40;T&#41;]
    F -. esclusi .-> Q
    Q --> M[Motore]
    M --> O1[Output A]
    P --> Q2[as_of&#40;T&#41; senza veleno] --> M2[Motore] --> O2[Output B]
    O1 --> C{A == B e<br/>decision_input<br/>tutti ≤ T?}
```
