"""Matrice #19 (scenario): copertura incompleta (2 esiti su 3) e scenario non coperto (esito non definito)."""

from tests.f1_db_helpers import evaluations, quote, run, sa_quotes, seeded, set_ruleset


def test_two_of_three_outcomes_never_evaluated(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        quote(s, fw, ev, "SIM_A", "HOME", "2.10")
        quote(s, fw, ev, "SIM_B", "DRAW", "3.60")
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []


def test_undefined_irregular_outcome_is_coverage_unknown(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        for b in ("SIM_A", "SIM_B", "SIM_C"):  # ruleset identici ma senza regola di abbandono
            set_ruleset(s, fw, b, abandonment_rule=None)
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["COVERAGE"][0] == "UNKNOWN" and e.class_reason == "CHECK_UNKNOWN"
