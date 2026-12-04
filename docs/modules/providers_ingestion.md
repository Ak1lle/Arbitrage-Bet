# providers e ingestione

## Contratto (`providers/contract.py`)
DTO Pydantic immutabili: `SourceTime` (observed_at, stato, precisione — coerenti tra loro),
`EventDTO`, `QuoteDTO`, `ResultDTO`, `SimulationInfo`, `ProviderBatch` (stato del provider,
`fetched_at`, fingerprint della richiesta, `response_hash` del contenuto). Un batch con stato
DOWN/RATE_LIMITED/ERROR non può contenere dati.

## Registro (`providers/registry.py`)
Un provider si avvia solo se la fonte con lo stesso codice esiste, è `APPROVED` e ha lo stesso tipo
(REAL/SIMULATED). La natura dichiarata dal provider deve corrispondere al tipo. **Nessuna fonte reale
è approvata**: in F0 esistono solo i provider simulati.

## Simulatori (`providers/simulated.py`)
`SimWorld.build(seed, base_time)`: 20 partite deterministiche. `SimFixturesProvider` (eventi, stati,
risultati) e `SimOddsProvider` (1X2, quattro bookmaker BACK e un exchange BACK/LAY). `Disturbances`
introduce alias, squadra sconosciuta, quote con orologio sfasato o senza `observed_at`, bookmaker
sconosciuto, fonte non disponibile.

## Ingestione (`ingestion/pipeline.py`)
`Ingestor(transaction, clock, settings, cycle_id=…, fencing_token=…).ingest(provider, source)`:
- fonte non disponibile o eccezione del provider → `ingestion_run` PROVIDER_UNAVAILABLE, nessun dato sostitutivo;
- stessa richiesta + stessa risposta già salvata → `DUPLICATE` (anche il database lo impedisce);
- un batch = una transazione con fencing: errore a metà → rollback completo e `ingestion_run`
  FAILED registrato in una transazione separata;
- risoluzione di competizione, squadre (alias e fuzzy con soglie), evento, bookmaker; ciò che non si
  risolve va in `quarantine_item` con un codice;
- `observed_at` oltre `fetched_at` + tolleranza → flag `CLOCK_SKEW`;
- `available_at` timbrato una sola volta immediatamente prima del commit, uguale per tutto il batch.
