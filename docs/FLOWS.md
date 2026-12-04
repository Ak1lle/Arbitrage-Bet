# Diagrammi dei flussi — v0.2.1

Diagrammi Mermaid (GitHub li mostra come grafici). Descrivono il progetto, non codice esistente.

## 1. Ciclo completo con lease

```mermaid
flowchart TD
    S([Scheduler]) --> L{Lease acquisita?<br/>UPDATE condizionato<br/>token = token + 1}
    L -- no --> SK[cycle.status = SKIPPED] --> E([Fine])
    L -- sì --> AB[Cicli RUNNING con token inferiore<br/>→ ABANDONED]
    AB --> HB[[Heartbeat ogni TTL/3<br/>se fallisce: interruzione]]
    AB --> I[INGESTIONE<br/>una transazione per provider<br/>con verifica del token]
    I --> D[DECISIONE<br/>decision_at = clock.now&#40;&#41;<br/>una transazione con verifica del token]
    D --> R[Rilascio lease] --> E
    D -.eventi in outbox.-> N[[Notifier — F2<br/>processo separato]]
    V[[Valutazione<br/>asincrona]] -.legge risultati e chiusure.-> DB[(Fatti)]
```

## 2. Fencing di una transazione di scrittura

```mermaid
sequenceDiagram
    participant P1 as Processo A (token 7)
    participant DB as Database
    participant P2 as Processo B
    P1->>DB: BEGIN, blocca riga lease, verifica owner=A, token=7, lease valida
    Note over P1: pausa lunga (GC, rete)
    P2->>DB: UPDATE lease … WHERE lease_until < now
    Note over DB: bloccato finché la transazione di A è aperta
    P1->>DB: COMMIT (scritture valide: lease ancora sua all'inizio)
    DB-->>P2: lease acquisita, token 8
    P1->>DB: BEGIN, verifica token=7
    DB-->>P1: verifica fallita (token corrente 8)
    P1->>DB: ROLLBACK, nessuna scrittura, processo si ferma
```

## 3. Ingestione di un provider (transazione propria)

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
    T --> W[BEGIN + fencing<br/>INSERT fact_registry + fatti]
    T1 --> W
    W --> K[COMMIT<br/>available_at = istante del commit]
    K --> U[Aggiorna cache *_current]
```

## 4. Valutazione di un'opportunità di arbitraggio

```mermaid
flowchart TD
    A[decision_at fissato] --> B[as_of&#40;decision_at&#41;<br/>quote, stati evento, ruleset, fee,<br/>licenza, ruolo, disponibilità bookmaker]
    B --> C[Gruppi per evento ×<br/>classe di equivalenza]
    C --> SC[Scenari Ω_main e Ω_irr<br/>dal ruleset]
    SC --> M{Condizioni del<br/>motore semplificato?<br/>solo BACK, una gamba per esito,<br/>niente esiti parziali, fee compatibili}
    M -- sì --> MS[Motore semplificato<br/>S = Σ 1/o]
    M -- no --> MG[Motore generale<br/>payoff BACK/LAY, liability,<br/>fee per base, LP]
    MS --> GR{Lordo positivo?}
    MG --> GR
    GR -- no --> GX{Istanza aperta?}
    GX -- sì --> EX[EXPIRED_ARB<br/>GROSS_GONE]
    GX -- no --> Z([nessuna opportunità])
    GR -- sì --> EXP{Gamba sospesa/chiusa,<br/>oltre età di scadenza,<br/>evento non giocabile,<br/>con istanza aperta?}
    EXP -- sì --> EX2[EXPIRED_ARB<br/>LEG_UNAVAILABLE / STALE /<br/>KICKOFF / EVENT_STATE]
    EXP -- no --> RD[Arrotondamento:<br/>miglior combinazione,<br/>ricalcolo in Decimal]
    RD --> NT{Profitto netto<br/>minimo > 0?}
    NT -- no --> TH1[THEORETICAL_ARB<br/>NET_NOT_POSITIVE]
    NT -- sì --> CK{Tutti i controlli<br/>bloccanti PASS?}
    CK -- no --> TH2[THEORETICAL_ARB<br/>CHECK_FAILED / CHECK_UNKNOWN]
    CK -- sì --> FL{Indizi di anomalia?}
    FL -- sì --> SU[SUSPICIOUS_ARB]
    FL -- no --> VA[VALIDATED_ARB]
    EX --> LIN
    EX2 --> LIN
    TH1 --> LIN
    TH2 --> LIN
    SU --> LIN
    VA --> LIN
    LIN[arb_evaluation + arb_leg +<br/>arb_scenario_result +<br/>decision + decision_input] --> SIG[Signal Engine]
```

Nota: un'opportunità senza istanza aperta che risulta già "non giocabile" non viene creata (nessun
EXPIRED senza istanza precedente).

## 5. Ciclo di vita del segnale

```mermaid
stateDiagram-v2
    [*] --> CANDIDATE
    CANDIDATE --> REJECTED: classe ≠ VALIDATED / politica / soglia ROI netto
    CANDIDATE --> ACTIVE: VALIDATED e conforme
    ACTIVE --> UPDATED: variazione oltre isteresi, resta VALIDATED
    UPDATED --> UPDATED: nuova variazione
    ACTIVE --> REVOKED: diventa THEORETICAL o SUSPICIOUS
    UPDATED --> REVOKED: diventa THEORETICAL o SUSPICIOUS
    ACTIVE --> EXPIRED: EXPIRED_ARB / scadenza / evento non giocabile
    UPDATED --> EXPIRED: EXPIRED_ARB / scadenza / evento non giocabile
    REJECTED --> [*]
    REVOKED --> [*]
    EXPIRED --> [*]
```

Ogni freccia crea `signal_version` + `signal_transition` + (se notificabile) `outbox_event`
nella **stessa transazione**, con compare-and-set su `signal.version` e verifica del fencing token.

## 6. Valutazione (separata dal ciclo di vita)

```mermaid
flowchart LR
    R[result_fact OFFICIAL] --> SCN[Scenario realizzato]
    SCN --> LO[leg_outcome per gamba:<br/>esito della selezione +<br/>payoff BACK o LAY]
    LO --> OE[Esito opportunità:<br/>profitto netto nello scenario realizzato<br/>vs profitto previsto]
    Q[Sequenza arb_evaluation] --> P[Persistenza:<br/>durata, sopravvivenza 30/60/120 s,<br/>margine lordo e netto]
    CL[closing_line_fact] --> CLV[CLV value<br/>DEFINED / UNDEFINED]
    OE --> SE[signal_evaluation]
    P --> SE
    CLV --> SE
```

## 7. Outbox (F0) e consegna delle notifiche (F2)

F0 — scrittura transazionale:

```mermaid
flowchart LR
    T[Transizione del segnale] --> TX{{Stessa transazione}}
    TX --> SV[signal_version + signal_transition]
    TX --> OB[outbox_event<br/>event_id UUID<br/>UNIQUE version+tipo+canale]
    TX -- rollback --> NONE[nessun evento]
```

F2 — consegna (default proposto ADR-027: nessun reinvio automatico da UNCERTAIN):

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> SENDING: lease acquisito
    SENDING --> SENT: risposta OK, message_id salvato
    SENDING --> RETRY_WAIT: errore con risposta (429, 5xx)
    SENDING --> FAILED: errore permanente (400, 403)
    SENDING --> UNCERTAIN: timeout, crash o lease scaduto dopo l'invio
    RETRY_WAIT --> SENDING: next_attempt_at raggiunto
    RETRY_WAIT --> FAILED: tentativi esauriti
    UNCERTAIN --> SENT: riconciliazione manuale — consegnato
    UNCERTAIN --> PENDING: riconciliazione manuale — reinvia
    UNCERTAIN --> FAILED: riconciliazione manuale — abbandona
    SENT --> [*]
    FAILED --> [*]
```

## 8. Query point-in-time e test anti-leakage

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
    O1 --> C{A == B e<br/>nessun decision_input futuro?}
    F -. tentativo di registrarlo come input .-> DBX[(CHECK available_at ≤ decision_at<br/>→ rifiutato dal database)]
```

## 9. Massa residua della matrice dei punteggi

```mermaid
flowchart TD
    J[Distribuzione congiunta p&#40;h,a&#41;] --> GRD[Griglia 0..G<br/>celle esplicite]
    J --> TH[T_H: casa > G, ospite ≤ G<br/>m_H = P&#40;H>G&#41;·P&#40;A≤G&#41;]
    J --> TA[T_A: casa ≤ G, ospite > G<br/>m_A = P&#40;H≤G&#41;·P&#40;A>G&#41;]
    J --> THA[T_HA: entrambe > G<br/>m_HA = P&#40;H>G&#41;·P&#40;A>G&#41;]
    TH --> X1[1X2: vittoria casa<br/>O/U: Over<br/>BTTS: per marginali]
    TA --> X2[1X2: vittoria ospite<br/>O/U: Over<br/>BTTS: per marginali]
    THA --> X3[1X2: unresolved_mass ≤ ε_u<br/>O/U: Over<br/>BTTS: sì]
```
