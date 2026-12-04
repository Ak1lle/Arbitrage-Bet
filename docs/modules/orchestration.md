# orchestration

## Lease (`orchestration/lease.py`, ADR-018)
- Riga `cycle_lease` per nome; owner = UUID del processo.
- `acquire()`: UPDATE condizionato (libera o scaduta) che incrementa `fencing_token`; restituisce il token o `None`.
- `heartbeat()`: UPDATE condizionato a owner + token + non scaduta; se fallisce la lease è marcata persa.
- `release()`: azzera l'owner.
- `fenced_session(sf)`: transazione di scrittura che blocca la riga della lease (`FOR UPDATE` su
  PostgreSQL; `BEGIN IMMEDIATE` su SQLite) e verifica owner, token e scadenza all'inizio e prima del
  commit (con margine `commit_margin_s`). Verifica fallita → `LeaseLostError` e rollback.
- Tempo: `DatabaseTimeSource` (orologio del database) in esercizio; `ManualTimeSource` nei test.
- `HeartbeatThread(lease, interval_s)`: rinnova periodicamente; al primo errore marca la lease persa.

Comportamento verificato: se la lease scade mentre una transazione con fencing è aperta, un altro
processo attende la fine di quella transazione; la transazione rileva la scadenza al commit e
annulla; solo dopo l'altro processo ottiene il token successivo. Se la lease è valida, l'altro
processo non la ottiene (su PostgreSQL riceve subito `None`, su SQLite dopo l'attesa del lock).

## Ciclo (`orchestration/cycle.py`)
`CycleRunner.run(phases)`: acquisisce la lease (altrimenti ciclo `SKIPPED`), marca `ABANDONED` i
cicli `RUNNING` con token inferiore, crea il ciclo, avvia l'heartbeat, esegue le fasi (ognuna apre le
proprie transazioni con `ctx.transaction()`), chiude il ciclo e rilascia la lease. Se la lease è
persa il ciclo risulta `FAILED` e la riga resta `RUNNING` finché il detentore successivo non la marca `ABANDONED`.

Valori proposti (OI-20, da misurare): TTL 60 s, heartbeat 20 s, margine di commit 5 s.
