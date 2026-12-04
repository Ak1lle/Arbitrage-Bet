from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select

from football_quant.arbitrage.detector import detect
from football_quant.arbitrage.validation import validate
from football_quant.collectors.odds import MarketCache
from football_quant.core.enums import EventPhase, SignalStatus
from football_quant.db.models import Bookmaker, Competition, Event, Signal, SignalHistory, Team
from football_quant.pipeline import persist_opportunity
from football_quant.reference.registry import seed_reference
from football_quant.signals.engine import PersistedOpportunity, SignalEngine
from tests.conftest import NOW, OU25, make_event, quote


@pytest.fixture
def db(sessions):
    s = sessions()
    seed_reference(s, NOW)
    comp = s.scalar(select(Competition).where(Competition.code == "ITA-SA"))
    inter = s.scalar(select(Team).where(Team.code == "INT"))
    milan = s.scalar(select(Team).where(Team.code == "MIL"))
    s.add(Event(id="EV-TEST", competition_id=comp.id, home_team_id=inter.id, away_team_id=milan.id,
                kickoff_utc=NOW + timedelta(hours=2), phase="PRE_MATCH", data_nature="SIMULATED", phase_source="t",
                created_at=NOW, updated_at=NOW))
    for i, code in enumerate(["B1", "B2", "B3"], start=1):
        s.add(Bookmaker(id=i, code=code, name=code, kind="BOOKMAKER", source="t", data_nature="SIMULATED", updated_at=NOW))
    MarketCache(s).get(OU25)
    s.flush()
    yield s
    s.close()


BM = {"B1": 1, "B2": 2, "B3": 3}


def legs(p1=2.10, p2=2.05, b1="B1", b2="B2", age=5.0, now=NOW):
    q1 = quote(OU25, "OVER", p1, b1, bm_id=BM[b1], age_s=age)
    q2 = quote(OU25, "UNDER", p2, b2, bm_id=BM[b2], age_s=age)
    shift = now - NOW
    return [replace(q1, source_updated_at=q1.source_updated_at + shift, fetched_at=now),
            replace(q2, source_updated_at=q2.source_updated_at + shift, fetched_at=now)]


def cycle(db, settings, quotes, now, event=None):
    ev = event or make_event()
    persisted = []
    for o in detect(ev, quotes, now, settings):
        validate(o, now, settings)
        persisted.append(PersistedOpportunity(o, persist_opportunity(db, o, None, now)))
    return SignalEngine(settings).process(db, persisted, {ev.event_id: ev}, now)


def only_signal(db):
    [sig] = db.scalars(select(Signal)).all()
    return sig


def test_creation_with_all_fields(db, settings):
    hist = cycle(db, settings, legs(), NOW)
    assert [h.event_type for h in hist] == ["CREATED"]
    sig = only_signal(db)
    assert sig.id.startswith("SIG-") and sig.status == "ACTIVE" and sig.version == 1
    assert sig.market_label.startswith("Over/Under 2.5")
    assert [leg["bookmaker_code"] for leg in sig.legs] == ["B1", "B2"]
    assert [leg["price"] for leg in sig.legs] == [2.10, 2.05]
    assert sum(leg["stake_rounded"] for leg in sig.legs) == pytest.approx(sig.total_stake)
    assert sig.margin == pytest.approx(1 - (1 / 2.10 + 1 / 2.05))
    assert sig.profit > 0 and sig.roi > 0
    assert sig.created_at == NOW and NOW < sig.valid_until <= NOW + timedelta(seconds=settings.max_quote_age_prematch_s)
    assert "verificato" in sig.reason


def test_unchanged_opportunity_does_not_spam(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    hist = cycle(db, settings, legs(now=later), later)
    assert hist == []
    sig = only_signal(db)
    assert sig.status == "ACTIVE" and sig.valid_until > NOW + timedelta(seconds=100)


def test_price_change_produces_update(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    hist = cycle(db, settings, legs(p1=2.14, now=later), later)
    assert [h.event_type for h in hist] == ["UPDATED"]
    sig = only_signal(db)
    assert sig.status == "UPDATED" and sig.version == 2 and sig.legs[0]["price"] == 2.14
    assert "2.10 → 2.14" in hist[0].reason


def test_bookmaker_change_produces_update(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    hist = cycle(db, settings, legs(b2="B3", now=later), later)
    assert hist[0].event_type == "UPDATED" and "B2" in hist[0].reason and "B3" in hist[0].reason


def test_revoked_when_arbitrage_disappears(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    hist = cycle(db, settings, legs(p1=1.90, now=later), later)
    assert [h.event_type for h in hist] == ["REVOKED"]
    sig = only_signal(db)
    assert sig.status == "REVOKED" and sig.closed_at == later and "non più presente" in sig.reason


def test_revoked_with_failed_check_reason(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    bad = legs(now=later)
    bad[1] = replace(bad[1], settlement_profile="ABANDON_ALL_STAND")
    hist = cycle(db, settings, bad, later)
    assert hist[0].event_type == "REVOKED" and "RULES_COMPATIBLE" in hist[0].reason


def test_expired_when_quotes_not_confirmed(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=settings.max_quote_age_prematch_s + 30)
    hist = cycle(db, settings, [], later)
    assert [h.event_type for h in hist] == ["EXPIRED"]
    assert only_signal(db).status == "EXPIRED"


def test_prematch_signal_expires_at_kickoff(db, settings):
    cycle(db, settings, legs(), NOW)
    later = NOW + timedelta(seconds=20)
    live = make_event(EventPhase.LIVE, kickoff=NOW + timedelta(seconds=10))
    hist = cycle(db, settings, [], later, event=live)
    assert hist[0].event_type == "EXPIRED" and "iniziata" in hist[0].reason


def test_history_is_append_only_and_complete(db, settings):
    cycle(db, settings, legs(), NOW)
    t2 = NOW + timedelta(seconds=20)
    cycle(db, settings, legs(p1=2.14, now=t2), t2)
    t3 = NOW + timedelta(seconds=40)
    cycle(db, settings, legs(p1=1.90, now=t3), t3)
    t4 = NOW + timedelta(seconds=60)
    cycle(db, settings, legs(now=t4), t4)  # riappare: nuovo segnale, non riapertura del vecchio
    rows = db.scalars(select(SignalHistory).order_by(SignalHistory.id)).all()
    assert [r.event_type for r in rows] == ["CREATED", "UPDATED", "REVOKED", "CREATED"]
    statuses = {s.status for s in db.scalars(select(Signal))}
    assert statuses == {str(SignalStatus.REVOKED), str(SignalStatus.ACTIVE)}


def test_unverified_opportunity_never_creates_signal(db, settings):
    stale = legs(age=1000)
    assert cycle(db, settings, stale, NOW) == []
    assert db.scalars(select(Signal)).all() == []
