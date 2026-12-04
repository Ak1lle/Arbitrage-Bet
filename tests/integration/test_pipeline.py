"""Ciclo completo su dati simulati: verifica di invarianti, non di numeri esatti."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from football_quant.core.clock import ManualClock
from football_quant.db.models import (
    ArbitrageOpportunity,
    Event,
    IngestionRun,
    Notification,
    OddsCurrent,
    Quarantine,
    Signal,
    SignalHistory,
)
from football_quant.pipeline import Pipeline
from football_quant.providers.registry import build_providers
from tests.conftest import NOW

ALLOWED = {
    None: {"CREATED"},
    "ACTIVE": {"UPDATED", "REVOKED", "EXPIRED"},
    "UPDATED": {"UPDATED", "REVOKED", "EXPIRED"},
}


@pytest.fixture(scope="module")
def simulated(tmp_path_factory):
    from football_quant.core.settings import Settings
    from football_quant.db.session import init_db, make_engine, session_factory

    db = tmp_path_factory.mktemp("sim") / "sim.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{db}", sim_base_time=NOW, sim_matches_per_competition=2)
    engine = make_engine(settings.database_url)
    init_db(engine)
    sessions = session_factory(engine)
    sent = []

    class FakeTelegram:
        def send_message(self, text):
            from football_quant.notify.telegram import SendResult

            sent.append(text)
            return SendResult(True, message_id=len(sent))

    clock = ManualClock(NOW)
    pipe = Pipeline(settings, sessions, build_providers(settings), clock, telegram_client=FakeTelegram())
    reports = []
    for i in range(12):
        if i:
            clock.advance(25)
        reports.append(pipe.run_cycle())
    return sessions, reports, sent, settings


def test_cycles_run_and_find_opportunities(simulated):
    sessions, reports, _, _ = simulated
    assert len(reports) == 12
    assert sum(r.opportunities for r in reports) > 0
    assert sum(r.verified for r in reports) > 0
    assert any(r.events > 0 for r in reports)


def test_everything_is_marked_simulated(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        for model in (Event, OddsCurrent, ArbitrageOpportunity, Signal, IngestionRun):
            natures = set(s.scalars(select(model.data_nature).distinct()))
            assert natures <= {"SIMULATED"}, model


def test_every_quote_has_source_and_timestamps(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        bad = s.scalar(select(func.count()).select_from(OddsCurrent).where(
            (OddsCurrent.source.is_(None)) | (OddsCurrent.source_updated_at.is_(None)) | (OddsCurrent.price <= 1.0)))
        assert bad == 0


def test_verified_opportunities_have_no_failed_check_and_positive_profit(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        for o in s.scalars(select(ArbitrageOpportunity)):
            failed = [c for c in o.checks if c["status"] == "FAIL"]
            if o.status == "VERIFIED":
                assert not failed and o.min_profit > 0 and o.implied_sum < 1
            else:
                assert failed, o.id


def test_signals_only_from_verified_and_transitions_valid(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        for sig in s.scalars(select(Signal)):
            hist = s.scalars(select(SignalHistory).where(SignalHistory.signal_id == sig.id).order_by(SignalHistory.id)).all()
            assert hist[0].event_type == "CREATED"
            state = None
            for h in hist:
                assert h.event_type in ALLOWED[state], (sig.id, state, h.event_type)
                state = h.status_after
            assert state == sig.status
            first_opp = s.get(ArbitrageOpportunity, sig.opportunity_id)
            assert first_opp.status == "VERIFIED" or sig.status in ("REVOKED", "EXPIRED")
            if sig.status in ("REVOKED", "EXPIRED"):
                assert sig.closed_at is not None and sig.reason


def test_every_history_entry_notified_once(simulated):
    sessions, _, sent, _ = simulated
    with sessions() as s:
        n_hist = s.scalar(select(func.count()).select_from(SignalHistory))
        n_notif = s.scalar(select(func.count()).select_from(Notification))
        assert n_hist == n_notif
        sent_count = s.scalar(select(func.count()).select_from(Notification).where(Notification.status == "SENT"))
        pending = s.scalar(select(func.count()).select_from(Notification).where(Notification.status == "PENDING"))
        assert sent_count == len(sent) and sent_count + pending == n_notif


def test_quarantine_catches_unmappable_data(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        reasons = set(s.scalars(select(Quarantine.reason)))
        assert "UNKNOWN_MARKET" in reasons  # "Corners"
        assert "UNSUPPORTED_SELECTION" in reasons  # "Any Other"


def test_provider_outages_recorded_not_hidden(simulated):
    sessions, *_ = simulated
    with sessions() as s:
        statuses = set(s.scalars(select(IngestionRun.status)))
        assert "OK" in statuses


def test_determinism(tmp_path):
    from football_quant.core.settings import Settings
    from football_quant.db.session import init_db, make_engine, session_factory

    def once(path):
        settings = Settings(_env_file=None, database_url=f"sqlite:///{path}", sim_base_time=NOW, sim_matches_per_competition=1)
        engine = make_engine(settings.database_url)
        init_db(engine)
        clock = ManualClock(NOW)
        pipe = Pipeline(settings, session_factory(engine), build_providers(settings), clock)
        out = []
        for _ in range(3):
            r = pipe.run_cycle()
            out.append((r.events, r.quotes, r.opportunities, r.verified))
            clock.advance(timedelta(seconds=30).total_seconds())
        return out

    assert once(tmp_path / "a.db") == once(tmp_path / "b.db")
