"""Matrice #14: gamba SUSPENDED, bookmaker UNAVAILABLE, istanza aperta ⇒ EXPIRED (SQLite e PostgreSQL)."""

from datetime import timedelta

from football_quant.core.enums import QuoteAvailability
from tests.f1_db_helpers import T0, evaluations, last_class, run, sa_quotes, seeded, set_operational, set_role

T1 = T0 + timedelta(seconds=60)


def _open(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    return fw


def test_unavailable_bookmaker_excluded_upstream(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_operational(s, fw, "SIM_B", "UNAVAILABLE")
        sa_quotes(s, fw, fw.events["E0"])
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []


def test_limited_bookmaker_is_warning(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_operational(s, fw, "SIM_B", "LIMITED")
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    e = evaluations(db)[-1]
    assert e.checks["OPERATIONAL"][0] == "WARN" and e.arb_class == "VALIDATED_ARB"


def test_open_instance_expires_when_bookmaker_becomes_unavailable(db):
    fw = _open(db)
    with db.sf() as s, s.begin():
        set_operational(s, fw, "SIM_C", "UNAVAILABLE", at=T1 - timedelta(seconds=30))
        sa_quotes(s, fw, fw.events["E0"], at=T1)
    run(db, T1)
    assert last_class(db) == ("EXPIRED_ARB", "LEG_UNAVAILABLE")


def test_open_instance_expires_when_role_disabled(db):
    fw = _open(db)
    with db.sf() as s, s.begin():
        set_role(s, fw, "SIM_A", "DISABLED", at=T1 - timedelta(seconds=30))
        sa_quotes(s, fw, fw.events["E0"], at=T1)
    run(db, T1)
    assert last_class(db) == ("EXPIRED_ARB", "LEG_UNAVAILABLE")


def test_open_instance_expires_when_leg_suspended(db):
    fw = _open(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], at=T1, availability=QuoteAvailability.SUSPENDED)
    run(db, T1)
    assert last_class(db) == ("EXPIRED_ARB", "LEG_UNAVAILABLE")
