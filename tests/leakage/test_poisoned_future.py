"""AC-F0-06: i fatti futuri "avvelenati" non cambiano l'output e non possono diventare input."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from football_quant.core.canonical import canonical_json
from football_quant.core.enums import DecisionKind, Reproducibility
from football_quant.db.models import DecisionInput
from football_quant.lineage.decisions import DecisionRecorder, FutureInputError
from football_quant.lineage.facts import FactRef
from football_quant.repository.pit import PointInTimeRepository
from tests.conftest import T0
from tests.helpers import add_quote, add_result, add_state, make_event, make_world

T = T0 + timedelta(minutes=10)


def engine_output(session, decision_at):
    """Motore fittizio deterministico: usa solo il repository point-in-time."""
    repo = PointInTimeRepository(session)
    odds = sorted((q.event_id, q.bookmaker_id, q.selection, q.odds) for q in repo.odds(decision_at))
    states = sorted((e.event_id, e.phase) for e in repo.event_states(decision_at))
    results = sorted((r.event_id, r.score_home, r.score_away) for r in repo.results(decision_at))
    return canonical_json({"odds": [list(x) for x in odds], "states": [list(x) for x in states],
                           "results": [list(x) for x in results]})


def seed_past(s, w, ev):
    add_state(s, w, ev, kickoff=T0 + timedelta(hours=2), available_at=T0)
    for i, sel in enumerate(["HOME", "DRAW", "AWAY"]):
        add_quote(s, w, ev, odds=f"{2 + i}.10", available_at=T0 + timedelta(minutes=1), selection=sel)


def seed_poison(s, w, ev):
    for i, sel in enumerate(["HOME", "DRAW", "AWAY"]):
        add_quote(s, w, ev, odds=f"{50 + i}.00", available_at=T + timedelta(microseconds=1), selection=sel)
    add_result(s, w, ev, home=7, away=0, available_at=T + timedelta(hours=3))


def test_ac_f0_06_output_identical_with_and_without_poisoned_future(db):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
        seed_past(s, w, ev)
    with db.session() as s:
        clean = engine_output(s, T)
    with db.session() as s, s.begin():
        seed_poison(s, w, ev)
    with db.session() as s:
        poisoned = engine_output(s, T)
        later = engine_output(s, T + timedelta(hours=4))
    assert clean == poisoned
    assert later != clean  # i fatti avvelenati esistono davvero e sono visibili dopo


def test_ac_f0_06_future_fact_cannot_be_recorded_as_input(db):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
        seed_past(s, w, ev)
        seed_poison(s, w, ev)
        future = add_quote(s, w, ev, odds="9.99", available_at=T + timedelta(seconds=1), bookmaker=1)
        ref = FactRef.of(future)
    rec = DecisionRecorder(kind=DecisionKind.TEST, decision_at=T, reproducibility=Reproducibility.R1)
    with pytest.raises(FutureInputError):  # livello applicativo
        rec.add_input(ref, "LEG_0")
    with db.session() as s, s.begin():
        d = DecisionRecorder(kind=DecisionKind.TEST, decision_at=T, reproducibility=Reproducibility.R1).record(
            s, output={"x": 1}, created_at=T)
        did = d.id
    # livello database: vincoli anche se l'applicazione venisse aggirata
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():  # available_at copiato onestamente: CHECK
            s.add(DecisionInput(decision_id=did, decision_at=T, fact_uid=ref.fact_uid,
                                available_at=ref.available_at, role="LEG_0", data_nature=ref.data_nature))
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():  # available_at falsificato: FK composita
            s.add(DecisionInput(decision_id=did, decision_at=T, fact_uid=ref.fact_uid,
                                available_at=T, role="LEG_0", data_nature=ref.data_nature))
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():  # decision_at falsificato: FK composita
            s.add(DecisionInput(decision_id=did, decision_at=T + timedelta(hours=1), fact_uid=ref.fact_uid,
                                available_at=ref.available_at, role="LEG_0", data_nature=ref.data_nature))
