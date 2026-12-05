"""Fase decisionale F1 su database: E1 salvato, lineage completa, ricostruzione R1 (SQLite e PostgreSQL)."""

from sqlalchemy import select

from football_quant.arbitrage.rebuild import rebuild_evaluation
from football_quant.db.models import ArbLeg, ArbOpportunity, ArbScenarioResult, Decision, DecisionInput
from tests.f1_db_helpers import E1_PROFILES, count, evaluations, new_event, run, sa_quotes, setup_world


def test_e1_end_to_end(db):
    with db.sf() as s, s.begin():
        fw = setup_world(s, E1_PROFILES)
        ev = new_event(s, fw)
        sa_quotes(s, fw, ev)
    rep = run(db)
    assert rep.combinations == 1 and rep.evaluations == 1 and rep.opened == 1
    (e,) = evaluations(db)
    assert (e.arb_class, e.class_reason) == ("VALIDATED_ARB", "ALL_CHECKS_PASSED")
    assert e.context == "SIMULATION" and e.real_world_eligible is False
    assert str(e.net_min_profit) in ("0.8", "0.8000000000") and e.capital_units == 100
    assert count(db, ArbLeg) == 3 and count(db, ArbScenarioResult) == 5 and count(db, ArbOpportunity) == 1
    with db.sf() as s:
        roles = sorted(i.role for i in s.scalars(select(DecisionInput)))
        assert roles == ["EVENT_STATE", "LEG_0", "LEG_1", "LEG_2"]
        d = s.scalar(select(Decision))
        assert d.reproducibility == "R1" and d.config_version_id is not None
        r = rebuild_evaluation(s, e.id)
        assert r.identical, (r.stored, r.rebuilt)
