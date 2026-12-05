"""Matrice #18 (scenario): ruleset incompatibili, ignoti, incompleti, differenza minima (SQLite e PostgreSQL)."""

import pytest

from tests.f1_db_helpers import bare_bookmaker, evaluations, quote, run, sa_quotes, seeded, set_ruleset


@pytest.mark.parametrize("override", [
    {"postponement_deadline_hours": 72},          # differenza minima sul termine di rinvio
    {"abandonment_rule": "RESULT_STANDS"},
    {"extra_time_included": True},
    {"push_rule": "VOID"},
], ids=["deadline", "abandonment", "extra_time", "push"])
def test_non_identical_rulesets_never_combined(db, override):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_ruleset(s, fw, "SIM_B", **override)
        sa_quotes(s, fw, fw.events["E0"])
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []


def test_identical_ruleset_with_different_code_is_combined(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_ruleset(s, fw, "SIM_B", code="ALTRO_CODICE")
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["RULESET"][0] == "PASS" and e.arb_class == "VALIDATED_ARB"


def test_incomplete_ruleset_is_unknown(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_ruleset(s, fw, "SIM_B", postponement_deadline_hours=None)
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["RULESET"][0] == "UNKNOWN" and (e.arb_class, e.class_reason) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")


def test_missing_ruleset_is_unknown_and_coverage_unknown(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        bare_bookmaker(s, fw, "SIM_NORS")
        ev = fw.events["E0"]
        quote(s, fw, ev, "SIM_A", "HOME", "2.10")
        quote(s, fw, ev, "SIM_NORS", "DRAW", "3.60")
        quote(s, fw, ev, "SIM_C", "AWAY", "4.20")
    run(db)
    (e,) = evaluations(db)
    assert e.checks["RULESET"][0] == "UNKNOWN" and e.checks["COVERAGE"][0] == "UNKNOWN"
    assert e.class_reason == "CHECK_UNKNOWN"


def test_unverified_ruleset_is_unknown(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        for b in ("SIM_A", "SIM_B", "SIM_C"):
            set_ruleset(s, fw, b, verification_status="UNVERIFIED")
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["RULESET"][0] == "UNKNOWN" and e.arb_class == "THEORETICAL_ARB"
