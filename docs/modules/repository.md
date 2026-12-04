# repository (point-in-time)

`as_of(session, model, T, key_filters)` restituisce per ogni chiave logica (`__logical_key__` del
modello) l'ultima versione con `available_at ≤ T`; a parità di `available_at` vince il `fact_uid`
maggiore. Implementazione: `ROW_NUMBER()` partizionato sulla chiave logica. I filtri sono ammessi
solo su colonne della chiave logica (`InvalidFilterError` altrimenti), perché filtrare prima della
finestra restituirebbe versioni superate.

`PointInTimeRepository` è l'unico accesso previsto per i motori (`odds`, `event_states`, `results`).

`decision_blockers(fact, T, policy)` elenca i motivi per cui un fatto non può contribuire a una
decisione: `NOT_YET_AVAILABLE`, `CLOCK_SKEW`, `TIME_PRECISION_UNKNOWN`, `DAY_PRECISION_NOT_YET_USABLE`
(un dato con precisione giornaliera è utilizzabile solo dopo fine giorno UTC + ritardo di
pubblicazione), `ASSUMED_AVAILABILITY_NOT_ALLOWED`.
