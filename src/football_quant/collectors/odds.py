"""Odds Collector: quote dai provider → normalizzazione → storico + tabellone corrente.

- `odds_quotes`: append-only, una riga solo quando cambiano quota, stato o limiti.
- `odds_current`: una riga per (evento, bookmaker, mercato, esito) con l'ultima conferma.
- Se il provider non risponde, non si scrive nulla: le quote esistenti invecchiano e vengono
  scartate dal Validation Engine. Nessuna quota sostitutiva viene generata.
- Se il provider risponde con successo, le quote disponibili che non compaiono più nel suo
  snapshot vengono marcate CLOSED.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from football_quant.collectors.quarantine import quarantine
from football_quant.core.enums import ProviderStatus, QuoteStatus
from football_quant.db.models import Bookmaker, EventSourceRef, IngestionRun, Market, OddsCurrent, OddsQuote
from football_quant.markets.normalizer import NormalizationError, RawMarket, normalize
from football_quant.markets.spec import MarketSpec
from football_quant.providers.base import OddsProvider


def upsert_bookmakers(session: Session, provider: OddsProvider, now: datetime) -> dict[str, int]:
    result = provider.fetch_bookmakers(now)
    ids: dict[str, int] = {}
    existing = {b.code: b for b in session.scalars(select(Bookmaker))}
    for pb in result.items if result.usable else []:
        b = existing.get(pb.code)
        if b is not None and b.source != provider.name:
            quarantine(session, provider.name, "BOOKMAKER", "CODE_CONFLICT", f"{pb.code} già fornito da {b.source}", now)
            continue
        if b is None:
            b = Bookmaker(code=pb.code, source=provider.name)
            session.add(b)
        b.name, b.kind, b.commission_rate = pb.name, str(pb.kind), pb.commission_rate
        b.fixed_cost_per_bet, b.stake_step, b.settlement_profile = pb.fixed_cost_per_bet, pb.stake_step, pb.settlement_profile
        b.data_nature, b.updated_at = str(pb.data_nature), now
        session.flush()
        ids[pb.code] = b.id
    for code, b in existing.items():
        if b.source == provider.name:
            ids.setdefault(code, b.id)
    return ids


class MarketCache:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.ids = {m.key: m.id for m in session.scalars(select(Market))}

    def get(self, spec: MarketSpec) -> int:
        mid = self.ids.get(spec.key)
        if mid is None:
            m = Market(key=spec.key, market_type=str(spec.market_type), period=str(spec.period), line=spec.line,
                       team=spec.team, settlement=str(spec.settlement), label=spec.label)
            self.session.add(m)
            self.session.flush()
            mid = self.ids[spec.key] = m.id
        return mid


def collect_odds(session: Session, provider: OddsProvider, now: datetime, cycle_id: int | None = None) -> IngestionRun:
    run = IngestionRun(cycle_id=cycle_id, source=provider.name, kind="ODDS", started_at=now, status="RUNNING",
                       data_nature=str(provider.data_nature))
    session.add(run)
    session.flush()
    try:
        books = upsert_bookmakers(session, provider, now)
        result = provider.fetch_odds(now)
    except Exception as exc:
        run.status, run.error, run.finished_at = str(ProviderStatus.UNAVAILABLE), f"eccezione: {exc!r}", now
        return run
    run.status = str(result.status)
    if not result.usable:
        run.error = "; ".join(result.errors) or "provider non disponibile"
        run.finished_at = now
        return run

    refs = {
        r.external_id: r
        for r in session.scalars(select(EventSourceRef).where(EventSourceRef.source == provider.name))
    }
    markets = MarketCache(session)
    board = {
        (c.event_id, c.bookmaker_id, c.market_id, c.selection): c
        for c in session.scalars(select(OddsCurrent).where(OddsCurrent.source == provider.name))
    }
    run.items_in = len(result.items)
    batch: dict[tuple, dict] = {}
    for q in result.items:
        ref = refs.get(q.event_external_id)
        if ref is None:
            quarantine(session, provider.name, "QUOTE", "EVENT_UNKNOWN", q.event_external_id, now)
            run.items_rejected += 1
            continue
        bm_id = books.get(q.bookmaker_code)
        if bm_id is None:
            quarantine(session, provider.name, "QUOTE", "BOOKMAKER_UNKNOWN", q.bookmaker_code, now)
            run.items_rejected += 1
            continue
        try:
            ns = normalize(
                RawMarket(q.market, q.selection, q.line, q.period, q.line_team, q.includes_extra_time),
                home_name=ref.raw_home,
                away_name=ref.raw_away,
            )
        except NormalizationError as err:
            quarantine(session, provider.name, "MARKET", err.code, f"{q.market} / {q.selection} / {q.line}: {err.detail}", now)
            run.items_rejected += 1
            continue
        key = (ref.event_id, bm_id, markets.get(ns.spec), ns.selection)
        prev = batch.get(key)
        if prev is not None and prev["source_updated_at"] >= q.updated_at:
            quarantine(session, provider.name, "QUOTE", "DUPLICATE", f"{key}", now)
            run.items_rejected += 1
            continue
        batch[key] = dict(
            event_id=key[0], bookmaker_id=bm_id, market_id=key[2], selection=ns.selection, price=q.price,
            status=str(q.status), min_stake=q.min_stake, max_stake=q.max_stake, source_updated_at=q.updated_at,
            fetched_at=q.fetched_at, source=provider.name, data_nature=str(q.data_nature),
            raw_market=q.market, raw_selection=q.selection, ingestion_run_id=run.id,
        )

    # quote non più presenti nello snapshot del provider → CLOSED
    for key, cur in board.items():
        if key not in batch and cur.status != str(QuoteStatus.CLOSED):
            batch[key] = dict(
                event_id=cur.event_id, bookmaker_id=cur.bookmaker_id, market_id=cur.market_id, selection=cur.selection,
                price=cur.price, status=str(QuoteStatus.CLOSED), min_stake=cur.min_stake, max_stake=cur.max_stake,
                source_updated_at=now, fetched_at=now, source=provider.name, data_nature=cur.data_nature,
                raw_market="(chiusa)", raw_selection=cur.selection, ingestion_run_id=run.id,
            )

    changed = []
    for key, row in batch.items():
        cur = board.get(key)
        if cur is None or (cur.price, cur.status, cur.min_stake, cur.max_stake) != (row["price"], row["status"], row["min_stake"], row["max_stake"]):
            changed.append(key)
    history_ids: dict[tuple, int] = {}
    if changed:
        ids = session.scalars(
            insert(OddsQuote).returning(OddsQuote.id, sort_by_parameter_order=True), [batch[k] for k in changed]
        ).all()
        history_ids = dict(zip(changed, ids))

    cur_fields = ("price", "status", "min_stake", "max_stake", "source_updated_at", "fetched_at", "data_nature")
    new_rows, upd_rows = [], []
    for key, row in batch.items():
        cur = board.get(key)
        values = {f: row[f] for f in cur_fields}
        if cur is None:
            new_rows.append({**values, "event_id": key[0], "bookmaker_id": key[1], "market_id": key[2],
                             "selection": key[3], "source": provider.name, "history_id": history_ids[key]})
        else:
            upd = {"id": cur.id, **values}
            if key in history_ids:
                upd["history_id"] = history_ids[key]
            upd_rows.append(upd)
    if new_rows:
        session.execute(insert(OddsCurrent), new_rows)
    if upd_rows:
        session.execute(update(OddsCurrent), upd_rows)
    run.items_stored = len(batch)
    run.finished_at = now
    return run
