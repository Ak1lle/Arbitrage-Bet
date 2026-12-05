"""Matrici #21 e #36 (DB): vincoli CHECK di arb_evaluation e append-only delle tabelle F1 (AC-F1-04, AC-F1-28)."""

from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from football_quant.core.enums import DecisionKind, Reproducibility
from football_quant.db.models import ArbEvaluation
from football_quant.lineage.decisions import DecisionRecorder
from tests.f1_db_helpers import T0, evaluations, run, sa_quotes, seeded


def _base(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    return e


def _copy(db, e, **changes):
    cols = {c.key for c in ArbEvaluation.__mapper__.column_attrs} - {"id", "decision_id"}
    data = {k: getattr(e, k) for k in cols} | changes
    with db.sf() as s, s.begin():
        d = DecisionRecorder(kind=DecisionKind.TEST, decision_at=T0, reproducibility=Reproducibility.R1).record(
            s, output={"test": True}, created_at=T0)
        s.add(ArbEvaluation(decision_id=d.id, **data))
        s.flush()


def test_valid_copy_is_accepted(db):
    _copy(db, _base(db))


@pytest.mark.parametrize("changes", [
    {"capital_units": Decimal("100.01")},                                   # K̂ > T
    {"total_stake_target": Decimal(99), "capital_units": Decimal(99)},     # T diverso da 100
    {"arb_class": "VALIDATED_ARB", "net_positive": False},                  # lordo > 0, netto ≤ 0
    {"arb_class": "SUSPICIOUS_ARB", "net_positive": None},
    {"arb_class": "VALIDATED_ARB", "gross_positive": False},
    {"real_world_eligible": True},
    {"net_min_profit": None},                                               # profitto senza capitale
], ids=["capital_over_T", "T_not_100", "validated_net_false", "suspicious_net_null", "validated_gross_false",
        "real_world", "profit_without_capital"])
def test_check_constraints_reject(db, changes):
    e = _base(db)
    with pytest.raises(DBAPIError):
        _copy(db, e, **changes)


def test_context_must_be_simulation(db):
    e = _base(db)
    with db.sf() as s, pytest.raises(DBAPIError), s.begin():
        s.execute(text("UPDATE arb_opportunity SET context = 'REAL'"))
    with db.sf() as s, pytest.raises(DBAPIError), s.begin():
        s.execute(text(f"UPDATE arb_evaluation SET context = 'REAL' WHERE id = {e.id}"))


@pytest.mark.parametrize("table", ["arb_evaluation", "arb_leg", "arb_scenario_result",
                                   "settlement_ruleset", "fee_schedule", "bookmaker_capacity", "bookmaker_role",
                                   "bookmaker_operational_note"])
def test_f1_tables_append_only(db, table):
    _base(db)
    with db.sf() as s, pytest.raises(DBAPIError), s.begin():
        s.execute(text(f"DELETE FROM {table}"))


def test_cycle_phase_metric_append_only(db):
    from football_quant.db.models import Cycle, CyclePhaseMetric
    with db.sf() as s, s.begin():
        c = Cycle(lease_name="t", owner_id="t", fencing_token=1, started_at=T0, status="COMPLETED")
        s.add(c)
        s.flush()
        s.add(CyclePhaseMetric(cycle_id=c.id, phase="arbitrage", metrics={"n": 1}, created_at=T0))
    for stmt in ("DELETE FROM cycle_phase_metric", "UPDATE cycle_phase_metric SET phase = 'x'"):
        with db.sf() as s, pytest.raises(DBAPIError), s.begin():
            s.execute(text(stmt))
