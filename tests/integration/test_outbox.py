"""AC-F0-12: outbox — schema, scrittura transazionale, identificativi univoci. Nessun invio in F0."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from football_quant.core.enums import (
    SIGNAL_NONE,
    DecisionKind,
    OutboxChannel,
    Reproducibility,
    SignalKind,
    SignalStatus,
)
from football_quant.db.models import Delivery, OutboxEvent, Signal, SignalTransition, SignalVersion
from football_quant.lineage.decisions import DecisionRecorder
from football_quant.notify.outbox import write_outbox_event
from tests.conftest import T0


def transition(s, *, to=SignalStatus.CANDIDATE, frm=SIGNAL_NONE):
    d = DecisionRecorder(kind=DecisionKind.TEST, decision_at=T0, reproducibility=Reproducibility.R1).record(
        s, output={"t": to}, created_at=T0)
    sig = Signal(kind=SignalKind.ARBITRAGE, status=to, version=1, created_at=T0)
    s.add(sig)
    s.flush()
    sv = SignalVersion(signal_id=sig.id, version=1, status=to, decision_id=d.id, payload={"x": 1}, created_at=T0)
    s.add(sv)
    s.add(SignalTransition(signal_id=sig.id, from_status=frm, to_status=to, reason_code="TEST", decision_id=d.id,
                           at=T0))
    s.flush()
    return sv


def count(db, model):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_ac_f0_12_event_committed_with_transition(db):
    with db.session() as s, s.begin():
        sv = transition(s)
        ev = write_outbox_event(s, signal_version=sv, event_type="SIGNAL_CANDIDATE", channel=OutboxChannel.DEMO,
                                payload={"b": 2, "a": 1}, created_at=T0)
        eid = ev.event_id
    assert uuid.UUID(eid).version == 4
    with db.session() as s:
        stored = s.get(OutboxEvent, eid)
        assert stored.payload == '{"a":1,"b":2}'
    assert count(db, Delivery) == 0  # nessuna consegna in F0


def test_ac_f0_12_rollback_discards_event_and_transition_together(db):
    with db.session() as s:
        with pytest.raises(RuntimeError), s.begin():
            sv = transition(s)
            write_outbox_event(s, signal_version=sv, event_type="SIGNAL_CANDIDATE", channel=OutboxChannel.DEMO,
                               payload={}, created_at=T0)
            raise RuntimeError("errore dopo la scrittura")
    assert count(db, OutboxEvent) == 0 and count(db, SignalTransition) == 0 and count(db, SignalVersion) == 0


def test_ac_f0_12_unique_per_version_type_channel(db):
    with db.session() as s, s.begin():
        sv = transition(s)
        write_outbox_event(s, signal_version=sv, event_type="SIGNAL_CANDIDATE", channel=OutboxChannel.DEMO,
                           payload={}, created_at=T0)
        write_outbox_event(s, signal_version=sv, event_type="SIGNAL_CANDIDATE", channel=OutboxChannel.LIVE,
                           payload={}, created_at=T0)
        svid = sv.id
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            sv = s.get(SignalVersion, svid)
            write_outbox_event(s, signal_version=sv, event_type="SIGNAL_CANDIDATE", channel=OutboxChannel.DEMO,
                               payload={}, created_at=T0)
    assert count(db, OutboxEvent) == 2


def test_ac_f0_12_requires_open_transaction(db):
    with db.session() as s:
        with pytest.raises(RuntimeError, match="dentro la transazione"):
            write_outbox_event(s, signal_version=SignalVersion(id=1, signal_id=1), event_type="X",
                               channel=OutboxChannel.DEMO, payload={}, created_at=T0)


def test_signal_transition_must_be_allowed(db):
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            transition(s, frm=SignalStatus.REJECTED, to=SignalStatus.ACTIVE)
