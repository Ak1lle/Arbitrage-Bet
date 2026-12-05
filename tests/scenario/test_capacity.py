"""Matrice #13: liquidità insufficiente, limite insufficiente, capacità ignota (SQLite e PostgreSQL)."""

from tests.f1_db_helpers import evaluations, prof, run
from tests.scenario._sb import sb_world


def test_liquidity_sufficient_validated(db):
    sb_world(db)
    run(db)
    (e,) = evaluations(db)
    assert (e.arb_class, e.class_reason) == ("VALIDATED_ARB", "ALL_CHECKS_PASSED")
    assert e.checks["LIQUIDITY"][0] == "PASS" and str(e.capital_units).rstrip("0") == "99.991"


def test_liquidity_insufficient_fails(db):
    sb_world(db, liquidity="10")
    run(db)
    (e,) = evaluations(db)
    assert e.checks["LIQUIDITY"][0] == "FAIL"
    assert (e.arb_class, e.class_reason) == ("THEORETICAL_ARB", "CHECK_FAILED")


def test_limit_insufficient_fails(db):
    sb_world(db, back_kw={"max_stake": "20"})
    run(db)
    (e,) = evaluations(db)
    assert e.checks["LIMIT"][0] == "FAIL" and e.arb_class == "THEORETICAL_ARB"


def test_declared_max_stake_in_profile_fails(db):
    sb_world(db, profiles=[prof("SIM_A", step="0.01", max_stake="30"), prof("SIM_X", "EXCHANGE", step="0.01")])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["LIMIT"][0] == "FAIL" and e.class_reason == "CHECK_FAILED"


def test_unknown_capacity_is_warning_only(db):
    sb_world(db, liquidity=None)
    run(db)
    (e,) = evaluations(db)
    assert e.checks["LIQUIDITY"][0] == "WARN" and e.checks["LIMIT"][0] == "WARN"
    assert any(w.startswith("LIQUIDITY") for w in e.warnings) and any(w.startswith("LIMIT") for w in e.warnings)
    assert e.arb_class == "VALIDATED_ARB"
