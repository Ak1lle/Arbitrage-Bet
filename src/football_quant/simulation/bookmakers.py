"""Bookmaker simulati (nomi di fantasia, marcati SIM) e formazione del prezzo.

Il prezzo nasce dalla quota equa del mondo simulato, a cui si applicano:
- margine del bookmaker;
- distorsione persistente per (bookmaker, partita, mercato, esito) e rumore per aggiornamento;
- ritardo: il bookmaker aggiorna solo ogni `interval` secondi, con lo stato del mondo di allora;
- rare anomalie (quota "in ritardo" di qualche punto) ed errori palesi (quota sbagliata);
- sospensioni dopo i gol in live e sospensioni casuali;
- limiti di puntata (non tutti i provider li forniscono).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from football_quant.core.enums import BookmakerKind, EventPhase, MarketType, QuoteStatus
from football_quant.markets.spec import MarketSpec
from football_quant.simulation.world import SimMatch, SimWorld, rng, seed_of

EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
ALL_MARKETS = frozenset(MarketType)


@dataclass(frozen=True)
class SimBookmaker:
    code: str
    name: str
    margin: float
    kind: BookmakerKind = BookmakerKind.BOOKMAKER
    commission: float = 0.0
    stake_step: float = 0.01
    settlement_profile: str = "STANDARD"
    max_stake_base: float | None = 2000.0
    min_stake: float | None = None
    prematch_interval_s: int = 45
    live_interval_s: int = 6
    offers_live: bool = True
    bias_sigma: float = 0.012
    tick_sigma: float = 0.006
    anomaly_rate: float = 0.0006
    error_rate: float = 0.00005
    suspend_rate: float = 0.01
    coverage: frozenset[MarketType] = field(default=ALL_MARKETS)

    def tick_start(self, t: datetime, live: bool) -> tuple[int, datetime]:
        interval = self.live_interval_s if live else self.prematch_interval_s
        offset = int(rng("offset", self.code).integers(0, interval))
        elapsed = (t - EPOCH).total_seconds() - offset
        idx = math.floor(elapsed / interval)
        return idx, EPOCH + timedelta(seconds=idx * interval + offset)


_MARKET_STAKE_FACTOR = {
    MarketType.MATCH_1X2: 1.0,
    MarketType.TOTALS: 0.8,
    MarketType.ASIAN_HANDICAP: 0.8,
    MarketType.CORRECT_SCORE: 0.1,
    MarketType.EXACT_GOALS: 0.15,
}


@dataclass(frozen=True)
class SimPrice:
    price: float
    status: QuoteStatus
    updated_at: datetime
    max_stake: float | None
    min_stake: float | None


def price_quote(
    world: SimWorld,
    book: SimBookmaker,
    match: SimMatch,
    spec: MarketSpec,
    selection: str,
    tick_idx: int,
    tick_time: datetime,
    matrix_cache: dict,
) -> SimPrice | None:
    """Prezzo che il bookmaker espone per un esito all'ultimo aggiornamento (tick)."""
    ck = (match.match_id, tick_time, spec.period)
    if ck not in matrix_cache:
        matrix_cache[ck] = world.score_matrix(match, tick_time, spec.period)
    matrix = matrix_cache[ck]
    if matrix is None:
        return None
    fair = world.fair_odds(matrix, spec, selection)
    if fair is None or fair < 1.02:
        return None
    bias = rng(world.seed, "bias", book.code, match.match_id, spec.key, selection).normal(0, book.bias_sigma)
    noise = rng(world.seed, "tick", book.code, match.match_id, spec.key, selection, tick_idx).normal(0, book.tick_sigma)
    price = fair / (1.0 + book.margin) * math.exp(bias + noise)

    ar = rng(world.seed, "anomaly", book.code, match.match_id, spec.key, tick_idx // 4)
    if ar.random() < book.anomaly_rate * 4:
        # quota "in ritardo": colpisce solo alcuni esiti del mercato
        target = int(ar.integers(0, 3))
        if seed_of(selection) % 3 == target:
            price *= 1.0 + float(ar.uniform(0.025, 0.06))
    er = rng(world.seed, "error", book.code, match.match_id, spec.key, selection, tick_idx // 10)
    if er.random() < book.error_rate * 10:
        price *= 1.6  # errore palese: deve essere marcato sospetto dal Validation Engine

    price = round(price, 2) if price < 10 else round(price * 4) / 4
    if price < 1.01:
        return None
    price = min(price, 501.0)

    state = world.state(match, tick_time)
    live = state.phase is EventPhase.LIVE
    status = QuoteStatus.AVAILABLE
    if live and state.last_goal_real_minute is not None:
        since_goal = (tick_time - match.kickoff).total_seconds() / 60 - state.last_goal_real_minute
        if 0 <= since_goal < 1.5:
            status = QuoteStatus.SUSPENDED
    if rng(world.seed, "suspend", book.code, match.match_id, spec.key, tick_idx).random() < book.suspend_rate:
        status = QuoteStatus.SUSPENDED

    max_stake = None
    if book.max_stake_base is not None:
        factor = _MARKET_STAKE_FACTOR.get(spec.market_type, 0.4) * (0.3 if live else 1.0)
        max_stake = round(book.max_stake_base * factor, 0)
    return SimPrice(price, status, tick_time, max_stake, book.min_stake)
