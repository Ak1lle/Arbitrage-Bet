# Moduli F0 — fondamenta

Stato al 2026-12-04, branch `claude/f0-foundations`. F0 non contiene motori di arbitraggio,
statistica, segnali operativi, dashboard né invio Telegram: arrivano dalle fasi F1/F2 in poi
(PLAN.md). Il codice del prototipo v0.1 è conservato sul branch `claude/football-quant-phase1`.

| Modulo | Pacchetto | Documento |
|---|---|---|
| Tempo, Decimal, JSON canonico, impostazioni | `football_quant.core` | [core.md](core.md) |
| Schema, tipi, trigger, migrazioni | `football_quant.db`, `football_quant.migrations` | [database.md](database.md) |
| Registro dei fatti, decisioni, ricostruzione, audit | `football_quant.lineage` | [lineage.md](lineage.md) |
| Query point-in-time e utilizzabilità | `football_quant.repository` | [repository.md](repository.md) |
| Lease, fencing, ciclo | `football_quant.orchestration` | [orchestration.md](orchestration.md) |
| Contratto provider, registro, simulatori, ingestione | `football_quant.providers`, `football_quant.ingestion` | [providers_ingestion.md](providers_ingestion.md) |
| Outbox (sola scrittura) | `football_quant.notify` | [outbox.md](outbox.md) |

Comandi: `fq db upgrade|downgrade`, `fq seed`, `fq simulate --cycles N --step S`, `fq audit`, `fq env`.
