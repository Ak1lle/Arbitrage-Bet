"""Matrice #15: quote obsolete, non sincronizzate, CLOCK_SKEW, observed_at mancante (SQLite e PostgreSQL)."""

import pytest

from tests.f1_db_helpers import evaluations, quote, run, seeded


def _legs(db, ages=(5, 5, 5), **kw):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        for b, sel, o, age in zip(("SIM_A", "SIM_B", "SIM_C"), ("HOME", "DRAW", "AWAY"), ("2.10", "3.60", "4.20"),
                                  ages, strict=True):
            quote(s, fw, fw.events["E0"], b, sel, o, age_s=age, **(kw if sel == "DRAW" else {}))
    run(db)
    (e,) = evaluations(db)
    return e


@pytest.mark.parametrize("ages,check,status", [
    ((5, 125, 5), "FRESHNESS", "FAIL"),     # età alla fonte 126 s > 120 s
    ((5, 40, 5), "ALIGNMENT", "FAIL"),      # gambe a 35 s di distanza > 30 s
    ((5, 30, 5), "ALIGNMENT", "PASS"),      # 25 s: entro la soglia
])
def test_age_and_alignment(db, ages, check, status):
    e = _legs(db, ages)
    assert e.checks[check][0] == status
    assert (e.arb_class == "VALIDATED_ARB") == (status == "PASS")


def test_clock_skew_fails(db):
    e = _legs(db, flags=["CLOCK_SKEW"])
    assert e.checks["CLOCK_SKEW"][0] == "FAIL" and e.class_reason == "CHECK_FAILED"


def test_missing_observed_at_is_unknown(db):
    e = _legs(db, observed=False)
    assert e.checks["FRESHNESS"][0] == "UNKNOWN" and e.checks["ALIGNMENT"][0] == "UNKNOWN"
    assert e.class_reason == "CHECK_UNKNOWN"
