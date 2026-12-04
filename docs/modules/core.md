# core

- `core/time.py`: `require_utc` rifiuta i datetime naive (`NaiveDatetimeError`) e normalizza in UTC;
  `to_fixed`/`from_fixed` producono il formato testuale a larghezza fissa
  `YYYY-MM-DDTHH:MM:SS.ffffffZ` (27 caratteri), in cui l'ordine lessicografico coincide con l'ordine
  temporale; `end_of_utc_day`; `SystemClock` e `ManualClock` (test e simulazione).
- `core/decimal.py`: `to_decimal` rifiuta float, bool e valori non finiti; `canonical_decimal`
  produce una stringa canonica (`2.10` → `2.1`).
- `core/canonical.py`: JSON canonico per hash e ricostruzione: chiavi ordinate, Decimal come
  `{"$dec": "…"}`, float come `{"$f64": float.hex()}` (esatto), datetime come `{"$ts": formato fisso}`.
  Tipi non previsti → `TypeError`.
- `core/env.py`: `env_fingerprint()` = hash di versione Python, piattaforma, versioni dei pacchetti
  numerici, variabili dei thread BLAS e versione del codice. Serve al livello R2 (ADR-025).
- `core/enums.py`: tutte le enumerazioni (natura, stato del valore, precisione, stati di ciclo,
  segnale, outbox, …) e le transizioni di segnale ammesse.
- `core/settings.py`: impostazioni `FQ_*` (database, lease, tolleranza CLOCK_SKEW, ritardo di
  pubblicazione dei dati DAY, soglie di risoluzione delle entità, seme della simulazione).
  Nessun campo di credenziale.
