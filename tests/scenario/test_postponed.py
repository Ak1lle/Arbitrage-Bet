"""Matrice #17: evento rinviato prima e dopo l'apertura; scenario POSTPONED_VOID (SQLite e PostgreSQL)."""

from datetime import timedelta

from sqlalchemy import select

from football_quant.core.enums import EventPhase
from football_quant.db.models import ArbScenarioResult
from tests.f1_db_helpers import T0, evaluations, last_class, run, sa_quotes, seeded
from tests.helpers import add_state

T1 = T0 + timedelta(seconds=60)


def test_postponed_before_opening_creates_nothing(db):
    fw = seeded(db, phase=EventPhase.POSTPONED)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []


def test_postponed_after_opening_expires(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    with db.sf() as s, s.begin():
        add_state(s, fw.w, fw.events["E0"], kickoff=T0 + timedelta(days=3), available_at=T1 - timedelta(seconds=5),
                  phase=EventPhase.POSTPONED)
    run(db, T1)
    assert last_class(db) == ("EXPIRED_ARB", "EVENT_STATE")


def test_postponed_void_scenario_refunds_stakes(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    with db.sf() as s:
        rows = {r.scenario: r for r in s.scalars(select(ArbScenarioResult))}
    assert {"H", "D", "A", "POSTPONED_VOID", "ABANDONED_VOID"} <= set(rows)
    pv = rows["POSTPONED_VOID"]
    assert (pv.kind, pv.gross, pv.net) == ("IRREGULAR", 0, 0)
    assert evaluations(db)[0].checks["IRREGULAR"][0] == "PASS"
