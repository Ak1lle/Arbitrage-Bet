"""Rilevamento: per ogni insieme di copertura sceglie la quota migliore per esito e calcola S.

Per ogni esito sono considerate solo quote AVAILABLE. Tra queste si preferiscono quelle fresche;
una quota obsoleta è usata solo se per quell'esito non ne esiste una fresca, così l'opportunità
viene registrata ma il Validation Engine non la verificherà. Nessuna quota viene mai inventata:
se un esito non ha quote, l'insieme non è valutato.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from football_quant.arbitrage.calculator import LegInput, calculate
from football_quant.arbitrage.models import BoardQuote, EventContext, Opportunity
from football_quant.core.enums import EventPhase, QuoteStatus
from football_quant.core.settings import Settings
from football_quant.markets.covers import CoverSet, candidate_covers
from football_quant.markets.settlement import score_scenarios, settle

SCENARIOS = score_scenarios()


def max_age_for(phase: EventPhase, settings: Settings) -> float:
    return settings.max_quote_age_live_s if phase is EventPhase.LIVE else settings.max_quote_age_prematch_s


def leg_input(q: BoardQuote) -> LegInput:
    return LegInput(
        price=q.price,
        commission=q.commission,
        fixed_cost=q.fixed_cost,
        min_stake=q.min_stake,
        max_stake=q.max_stake,
        stake_step=q.stake_step,
    )


def payoff_table(cover: CoverSet):
    return [(score, [settle(leg.spec, leg.selection, *score) for leg in cover.legs]) for score in SCENARIOS]


def calculate_for(cover: CoverSet, legs: Sequence[BoardQuote], total_stake: float):
    return calculate([leg_input(q) for q in legs], payoff_table(cover), total_stake)


def detect(
    event: EventContext,
    quotes: Sequence[BoardQuote],
    now: datetime,
    settings: Settings,
) -> list[Opportunity]:
    if event.phase not in (EventPhase.PRE_MATCH, EventPhase.LIVE):
        return []
    max_age = max_age_for(event.phase, settings)
    by_leg: dict[tuple[str, str], list[BoardQuote]] = defaultdict(list)
    for q in quotes:
        if q.event_id == event.event_id and q.status is QuoteStatus.AVAILABLE:
            by_leg[(q.spec.key, q.selection)].append(q)

    def rank(q: BoardQuote) -> tuple[int, float]:
        age = q.age_s(now)
        fresh = age is not None and 0 <= age <= max_age
        return (1 if fresh else 0, leg_input(q).effective)

    available = {(qs[0].spec, sel) for (_, sel), qs in by_leg.items()}
    found: list[Opportunity] = []
    for cover in candidate_covers(available):
        legs = [max(by_leg[(leg.spec.key, leg.selection)], key=rank) for leg in cover.legs]
        s_gross = sum(1.0 / q.price for q in legs)
        if s_gross >= 1.0:
            continue
        calc = calculate_for(cover, legs, settings.total_stake)
        found.append(Opportunity(event=event, cover=cover, legs=legs, phase=event.phase, detected_at=now, calc=calc))
    return found
