# Provider

File: `src/football_quant/providers/base.py`, `registry.py`.

## Contratto
- `EventProvider.fetch_events(now) -> ProviderResult[ProviderEvent]`
- `OddsProvider.fetch_bookmakers(now) -> ProviderResult[ProviderBookmaker]`
- `OddsProvider.fetch_odds(now) -> ProviderResult[ProviderQuote]`

`ProviderResult.status`: `OK`, `PARTIAL`, `UNAVAILABLE`, `RATE_LIMITED`, `AUTH_ERROR`.

I DTO sono Pydantic immutabili con `extra="forbid"`: timestamp obbligatoriamente con fuso orario,
quota decimale > 1 e finita, `source` e `data_nature` obbligatori. `ProviderQuote` usa il
vocabolario del provider (mercato, esito, linea, squadra della linea, periodo, supplementari): la
traduzione al modello canonico la fa il Market Normalizer, non il provider.

## Regole
Un provider non scrive nel DB, non risolve entità, non completa campi mancanti, non solleva
eccezioni non gestite (in ogni caso il collector le intercetta e registra `UNAVAILABLE`).
`creates_events = True` solo per la fonte del calendario.

## Aggiungere un provider
1. Classe che implementa `EventProvider` e/o `OddsProvider`.
2. `register("nome")(factory)` in un modulo caricato dal registro.
3. Aggiungere il nome a `FQ_PROVIDERS`.
4. Test di contratto (stesse verifiche di `tests/unit/test_collectors.py`) con risposte registrate.

Credenziali solo da variabili d'ambiente. Nessun provider reale/pagamento senza approvazione.
