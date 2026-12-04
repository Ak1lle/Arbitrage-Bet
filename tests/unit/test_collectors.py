from datetime import timedelta

import pytest
from sqlalchemy import func, select

from football_quant.collectors.events import collect_events
from football_quant.collectors.odds import collect_odds
from football_quant.core.enums import DataNature, EventPhase, ProviderStatus, QuoteStatus
from football_quant.db.models import Event, EventSourceRef, OddsCurrent, OddsQuote, Quarantine
from football_quant.providers.base import (
    EventProvider,
    OddsProvider,
    ProviderBookmaker,
    ProviderEvent,
    ProviderQuote,
    ProviderResult,
)
from football_quant.reference.registry import seed_reference
from tests.conftest import NOW

SIM = DataNature.SIMULATED
KO = NOW + timedelta(hours=3)


class StubProvider(EventProvider, OddsProvider):
    data_nature = SIM

    def __init__(self, name, events=(), quotes=(), creates=False, status=ProviderStatus.OK):
        self.name = name
        self.display_name = name
        self.creates_events = creates
        self.events = list(events)
        self.quotes = list(quotes)
        self.status = status

    def fetch_events(self, now):
        return ProviderResult(status=self.status, items=self.events if self.status is ProviderStatus.OK else [])

    def fetch_bookmakers(self, now):
        return ProviderResult(status=ProviderStatus.OK, items=[ProviderBookmaker(source=self.name, code="BK", name="BK (SIM)", data_nature=SIM)])

    def fetch_odds(self, now):
        if self.status is not ProviderStatus.OK:
            return ProviderResult(status=self.status, errors=["giù"])
        return ProviderResult(status=self.status, items=self.quotes)


def ev(source, ext, home, away, comp="Serie A", ko=KO):
    return ProviderEvent(source=source, external_id=ext, competition=comp, home=home, away=away, kickoff_utc=ko,
                         phase=EventPhase.PRE_MATCH, fetched_at=NOW, data_nature=SIM)


def q(source, ext, market, sel, price, line=None, **kw):
    return ProviderQuote(source=source, event_external_id=ext, bookmaker_code="BK", market=market, selection=sel,
                         line=line, price=price, updated_at=NOW, fetched_at=NOW, data_nature=SIM, **kw)


@pytest.fixture
def s(sessions, settings):
    s = sessions()
    seed_reference(s, NOW)
    master = StubProvider("master", [ev("master", "M1", "FC Internazionale Milano", "AC Milan")], creates=True)
    collect_events(s, master, NOW, settings)
    yield s
    s.close()


def test_master_creates_canonical_event(s):
    [e] = s.scalars(select(Event)).all()
    assert e.id.startswith("EV-") and e.phase == "PRE_MATCH" and e.kickoff_utc == KO and e.data_nature == "SIMULATED"


def test_other_names_link_to_same_event(s, settings):
    other = StubProvider("other", [ev("other", "X9", "Inter", "Milan", comp="Italy Serie A", ko=KO + timedelta(minutes=5))])
    run = collect_events(s, other, NOW, settings)
    assert run.items_stored == 1
    assert s.scalar(select(func.count()).select_from(Event)) == 1
    refs = s.scalars(select(EventSourceRef)).all()
    assert {r.source for r in refs} == {"master", "other"} and len({r.event_id for r in refs}) == 1


def test_fuzzy_match_recorded_with_confidence(s, settings):
    other = StubProvider("other", [ev("other", "X1", "Internazionale Milano", "Milan")])
    collect_events(s, other, NOW, settings)
    ref = s.scalar(select(EventSourceRef).where(EventSourceRef.source == "other"))
    assert ref is not None and ref.confidence <= 1.0


def test_unresolvable_team_goes_to_quarantine(s, settings):
    other = StubProvider("other", [ev("other", "X2", "Nerazzurri FC", "Milan")])
    run = collect_events(s, other, NOW, settings)
    assert run.items_rejected == 1
    assert s.scalar(select(Quarantine).where(Quarantine.kind == "TEAM")) is not None


def test_swapped_home_away_is_not_guessed(s, settings):
    other = StubProvider("other", [ev("other", "X3", "Milan", "Inter")])
    collect_events(s, other, NOW, settings)
    assert s.scalar(select(Quarantine).where(Quarantine.reason == "HOME_AWAY_SWAPPED")) is not None


def test_non_master_cannot_create_events(s, settings):
    other = StubProvider("other", [ev("other", "X4", "Juventus", "Napoli")])
    collect_events(s, other, NOW, settings)
    assert s.scalar(select(Quarantine).where(Quarantine.reason == "EVENT_NOT_FOUND")) is not None


def odds_provider(quotes, status=ProviderStatus.OK):
    return StubProvider("master", quotes=quotes, status=status)


def test_quotes_stored_with_all_fields(s):
    run = collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1, max_stake=500.0)]), NOW)
    assert run.status == "OK" and run.items_stored == 1
    [c] = s.scalars(select(OddsCurrent)).all()
    assert (c.selection, c.price, c.status, c.max_stake, c.source, c.data_nature) == ("HOME", 2.1, "AVAILABLE", 500.0, "master", "SIMULATED")
    assert c.source_updated_at == NOW and c.fetched_at == NOW


def test_history_written_only_on_change(s):
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1)]), NOW)
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1)]), NOW)
    assert s.scalar(select(func.count()).select_from(OddsQuote)) == 1
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.2)]), NOW)
    assert s.scalar(select(func.count()).select_from(OddsQuote)) == 2
    assert s.scalar(select(OddsCurrent.price)) == 2.2


def test_provider_down_stores_nothing_and_invents_nothing(s):
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1)]), NOW)
    run = collect_odds(s, odds_provider([], status=ProviderStatus.UNAVAILABLE), NOW + timedelta(minutes=5))
    assert run.status == "UNAVAILABLE" and run.error
    [c] = s.scalars(select(OddsCurrent)).all()
    assert c.source_updated_at == NOW  # la quota resta vecchia: sarà scartata come obsoleta


def test_missing_quote_in_snapshot_is_closed(s):
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1), q("master", "M1", "1X2", "X", 3.3)]), NOW)
    collect_odds(s, odds_provider([q("master", "M1", "1X2", "1", 2.1)]), NOW + timedelta(seconds=30))
    statuses = dict(s.execute(select(OddsCurrent.selection, OddsCurrent.status)).all())
    assert statuses == {"HOME": "AVAILABLE", "DRAW": str(QuoteStatus.CLOSED)}


def test_unknown_market_and_event_quarantined(s):
    run = collect_odds(s, odds_provider([q("master", "M1", "Corners", "Over", 1.9, line=9.5), q("master", "NOPE", "1X2", "1", 2.0)]), NOW)
    assert run.items_rejected == 2 and run.items_stored == 0
    reasons = set(s.scalars(select(Quarantine.reason)))
    assert {"UNKNOWN_MARKET", "EVENT_UNKNOWN"} <= reasons


def test_invalid_price_rejected_by_contract():
    with pytest.raises(ValueError):
        q("master", "M1", "1X2", "1", 1.0)
    with pytest.raises(ValueError):
        ProviderQuote(source="x", event_external_id="e", bookmaker_code="b", market="1X2", selection="1", price=2.0,
                      updated_at=NOW.replace(tzinfo=None), fetched_at=NOW, data_nature=SIM)
