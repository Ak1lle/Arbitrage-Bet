"""Ciclo completo: eventi → quote → rilevamento → validazione → segnali → notifiche.

Ogni ciclo è registrato in `cycles` con il tempo dell'orologio (reale o simulato). Un provider
che fallisce non interrompe il ciclo: il suo stato è registrato in `ingestion_runs`.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased, sessionmaker

from football_quant.arbitrage.detector import detect, leg_input
from football_quant.arbitrage.models import BoardQuote, EventContext, Opportunity
from football_quant.arbitrage.validation import validate
from football_quant.collectors.events import collect_events
from football_quant.collectors.odds import collect_odds
from football_quant.core.clock import Clock
from football_quant.core.enums import DataNature, EventPhase, OpportunityStatus, QuoteStatus
from football_quant.core.settings import Settings
from football_quant.db.models import (
    ArbitrageLeg,
    ArbitrageOpportunity,
    Bookmaker,
    Competition,
    Cycle,
    Event,
    EventSourceRef,
    Market,
    OddsCurrent,
    Team,
)
from football_quant.markets.labels import OUTCOME_CODES
from football_quant.markets.spec import MarketSpec
from football_quant.notify import dispatcher
from football_quant.providers.base import EventProvider, OddsProvider, Provider
from football_quant.reference.registry import seed_reference
from football_quant.signals.engine import PersistedOpportunity, SignalEngine


@dataclass
class CycleReport:
    cycle_id: int
    at: datetime
    providers: dict[str, str]
    events: int
    quotes: int
    opportunities: int
    verified: int
    signal_events: dict[str, int]
    notifications: dict[str, int]
    seconds: float


def load_event_contexts(session: Session, phases: tuple[EventPhase, ...] | None = None) -> dict[str, EventContext]:
    home, away = aliased(Team), aliased(Team)
    q = (
        select(Event, Competition.name, home.name, away.name)
        .join(Competition, Event.competition_id == Competition.id)
        .join(home, Event.home_team_id == home.id)
        .join(away, Event.away_team_id == away.id)
    )
    if phases:
        q = q.where(Event.phase.in_([str(p) for p in phases]))
    conf: dict[str, dict[str, float]] = defaultdict(dict)
    for ref in session.execute(select(EventSourceRef.event_id, EventSourceRef.source, EventSourceRef.confidence)):
        conf[ref.event_id][ref.source] = ref.confidence
    out = {}
    for ev, comp, hn, an in session.execute(q):
        out[ev.id] = EventContext(
            event_id=ev.id, phase=EventPhase(ev.phase), kickoff_utc=ev.kickoff_utc, home_name=hn, away_name=an,
            competition_name=comp, source_confidence=dict(conf.get(ev.id, {})), data_nature=DataNature(ev.data_nature),
            minute=ev.minute, home_score=ev.home_score, away_score=ev.away_score,
        )
    return out


def load_board(session: Session, event_ids: list[str] | None = None) -> list[BoardQuote]:
    q = select(
        OddsCurrent.id, OddsCurrent.history_id, OddsCurrent.event_id, OddsCurrent.selection, OddsCurrent.price,
        OddsCurrent.status, OddsCurrent.min_stake, OddsCurrent.max_stake, OddsCurrent.source_updated_at,
        OddsCurrent.fetched_at, OddsCurrent.source, OddsCurrent.data_nature, Market.key, Bookmaker.id.label("bm_id"),
        Bookmaker.code, Bookmaker.name, Bookmaker.commission_rate, Bookmaker.fixed_cost_per_bet, Bookmaker.stake_step,
        Bookmaker.settlement_profile,
    ).join(Market, OddsCurrent.market_id == Market.id).join(Bookmaker, OddsCurrent.bookmaker_id == Bookmaker.id)
    if event_ids is not None:
        q = q.where(OddsCurrent.event_id.in_(event_ids))
    specs: dict[str, MarketSpec] = {}
    out = []
    for r in session.execute(q):
        spec = specs.get(r.key) or specs.setdefault(r.key, MarketSpec.from_key(r.key))
        out.append(BoardQuote(
            event_id=r.event_id, bookmaker_id=r.bm_id, bookmaker_code=r.code, bookmaker_name=r.name, spec=spec,
            selection=r.selection, price=r.price, status=QuoteStatus(r.status), source_updated_at=r.source_updated_at,
            fetched_at=r.fetched_at, source=r.source, data_nature=DataNature(r.data_nature), commission=r.commission_rate,
            fixed_cost=r.fixed_cost_per_bet, stake_step=r.stake_step, min_stake=r.min_stake, max_stake=r.max_stake,
            settlement_profile=r.settlement_profile, quote_id=r.id, history_id=r.history_id,
        ))
    return out


def persist_opportunity(session: Session, opp: Opportunity, cycle_id: int | None, now: datetime) -> int:
    calc = opp.calc
    market_ids = {m.key: m.id for m in session.scalars(select(Market).where(Market.key.in_([q.spec.key for q in opp.legs])))}
    row = ArbitrageOpportunity(
        cycle_id=cycle_id, event_id=opp.event.event_id, cover_key=opp.cover.key, cover_kind=opp.cover.kind,
        market_label=opp.cover.label, phase=str(opp.phase), status=str(opp.status), implied_sum=calc.implied_sum_gross,
        implied_sum_net=calc.implied_sum_net, margin=calc.margin_gross, roi_gross=calc.roi_gross, roi_net=calc.roi_net,
        min_profit=calc.min_profit, min_roi=calc.min_roi, total_stake=calc.total_stake_rounded,
        quality_score=opp.quality_score,
        checks=[{"name": c.name, "status": str(c.status), "detail": c.detail} for c in opp.checks],
        outcomes=[
            {"legs": ", ".join(f"{leg.selection}: {OUTCOME_CODES[c]}" for leg, c in zip(opp.legs, o.leg_codes)),
             "sample_score": f"{o.sample_score[0]}-{o.sample_score[1]}" if o.sample_score[1] >= 0 else "",
             "gross_return": round(o.gross_return, 4), "commission": round(o.commission_paid, 4),
             "fixed_costs": o.fixed_costs, "profit": round(o.profit, 4), "roi": round(o.roi, 6)}
            for o in calc.outcomes
        ],
        data_nature=str(opp.data_nature), detected_at=now,
    )
    for q, stake, rounded in zip(opp.legs, calc.stakes, calc.stakes_rounded):
        row.legs.append(ArbitrageLeg(
            bookmaker_id=q.bookmaker_id, market_id=market_ids[q.spec.key], odds_quote_id=q.history_id, selection=q.selection,
            price=q.price, effective_price=leg_input(q).effective, stake=stake, stake_rounded=rounded,
            quote_age_s=q.age_s(now), source_updated_at=q.source_updated_at,
        ))
    session.add(row)
    session.flush()
    return row.id


class Pipeline:
    def __init__(self, settings: Settings, sessions: sessionmaker[Session], providers: list[Provider], clock: Clock,
                 telegram_client=None) -> None:
        self.settings = settings
        self.sessions = sessions
        self.providers = providers
        self.clock = clock
        self.signals = SignalEngine(settings)
        self.telegram_client = telegram_client
        with sessions() as s:
            seed_reference(s, clock.now())

    def run_cycle(self) -> CycleReport:
        t0 = time.perf_counter()
        now = self.clock.now()
        with self.sessions() as session:
            cycle = Cycle(started_at=now, stats={})
            session.add(cycle)
            session.flush()
            provider_status: dict[str, str] = {}
            # 1. eventi (il provider principale per primo, come da configurazione)
            for p in self.providers:
                if isinstance(p, EventProvider):
                    run = collect_events(session, p, now, self.settings, cycle.id)
                    provider_status[f"{p.name}:events"] = run.status
            session.flush()
            # 2. quote
            n_quotes = 0
            for p in self.providers:
                if isinstance(p, OddsProvider) and not getattr(p, "creates_events", False):
                    run = collect_odds(session, p, now, cycle.id)
                    provider_status[f"{p.name}:odds"] = run.status
                    n_quotes += run.items_stored
            session.flush()
            session.expire_all()
            # 3. rilevamento e validazione
            contexts = load_event_contexts(session)
            active = {eid: c for eid, c in contexts.items() if c.phase in (EventPhase.PRE_MATCH, EventPhase.LIVE)}
            board = load_board(session, list(active))
            by_event: dict[str, list[BoardQuote]] = defaultdict(list)
            for q in board:
                by_event[q.event_id].append(q)
            lookup = {q.board_key: q for q in board}
            persisted: list[PersistedOpportunity] = []
            for eid, ctx in active.items():
                for opp in detect(ctx, by_event.get(eid, []), now, self.settings):
                    validate(opp, now, self.settings, lookup.get)
                    persisted.append(PersistedOpportunity(opp, persist_opportunity(session, opp, cycle.id, now)))
            # 4. segnali
            history = self.signals.process(session, persisted, contexts, now)
            # 5. notifiche
            dispatcher.enqueue(session, history, now)
            notif = dispatcher.dispatch(session, self.settings, now, client=self.telegram_client)

            sig_counts: dict[str, int] = defaultdict(int)
            for h in history:
                sig_counts[h.event_type] += 1
            verified = sum(1 for p in persisted if p.opp.status is OpportunityStatus.VERIFIED)
            report = CycleReport(
                cycle_id=cycle.id, at=now, providers=provider_status, events=len(active), quotes=n_quotes,
                opportunities=len(persisted), verified=verified, signal_events=dict(sig_counts), notifications=notif,
                seconds=round(time.perf_counter() - t0, 2),
            )
            cycle.stats = {k: v for k, v in report.__dict__.items() if k not in ("at", "cycle_id")}
            cycle.finished_at = now
            session.commit()
        return report
