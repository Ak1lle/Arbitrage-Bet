"""Tabella di classificazione (ARCHITECTURE §3.3.5, F1_PLAN §1.12, matrice #22): ogni class_reason
prodotto dalla fase decisionale su database, SQLite e PostgreSQL."""

from datetime import timedelta

import pytest

from football_quant.core.enums import EventPhase, QuoteAvailability
from tests.f1_db_helpers import (
    T0,
    count,
    evaluations,
    last_class,
    prof,
    run,
    sa_quotes,
    seeded,
    set_fee,
)
from tests.helpers import add_state

T1 = T0 + timedelta(seconds=60)


def _new(db, profiles=None, **qkw):
    fw = seeded(db, profiles)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], **qkw)
    return fw


# ------------------------------------------------------------------ istanze nuove

NEW_CASES = [
    ("validated", {}, None, ("VALIDATED_ARB", "ALL_CHECKS_PASSED")),
    ("suspicious_roi", {"odds": ("2.50", "3.60", "4.20")}, None, ("SUSPICIOUS_ARB", "SUSPICION_FLAGS")),
    ("net_not_positive_e6", {"odds": ("2.00", "3.60", "4.55")}, None, ("THEORETICAL_ARB", "NET_NOT_POSITIVE")),
    ("suspended_leg", {"availability": QuoteAvailability.SUSPENDED}, None, ("THEORETICAL_ARB", "CHECK_FAILED")),
    ("clock_skew", {"flags": ["CLOCK_SKEW"]}, None, ("THEORETICAL_ARB", "CHECK_FAILED")),
    ("stale", {"age_s": 200}, None, ("THEORETICAL_ARB", "CHECK_FAILED")),
    ("observed_missing", {"observed": False}, None, ("THEORETICAL_ARB", "CHECK_UNKNOWN")),
    ("step_unknown", {}, [prof("SIM_A"), prof("SIM_B", step=None), prof("SIM_C")], ("THEORETICAL_ARB", "CHECK_UNKNOWN")),
    ("min_unknown", {}, [prof("SIM_A"), prof("SIM_B", min_stake=None), prof("SIM_C")],
     ("THEORETICAL_ARB", "CHECK_UNKNOWN")),
]


@pytest.mark.parametrize("name,qkw,profiles,expected", NEW_CASES, ids=[c[0] for c in NEW_CASES])
def test_new_instance_classes(db, name, qkw, profiles, expected):
    _new(db, profiles, **qkw)
    rep = run(db)
    assert rep.evaluations == 1
    assert last_class(db) == expected
    e = evaluations(db)[-1]
    assert e.open_instance_before is False
    if expected[0] in ("VALIDATED_ARB", "SUSPICIOUS_ARB"):
        assert e.gross_positive is True and e.net_positive is True


def test_fees_unknown_is_check_unknown(db):
    fw = _new(db)
    with db.sf() as s, s.begin():
        set_fee(s, fw, "SIM_B", "BACK", None, None, min_fee=None)
    run(db)
    assert last_class(db) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")
    assert evaluations(db)[-1].checks["FEES"][0] == "UNKNOWN"


@pytest.mark.parametrize("odds", [("1.25", "6.00", "15.00"), ("3.00", "3.00", "3.00")], ids=["e11_negative", "e9_zero"])
def test_gross_not_positive_records_nothing(db, odds):
    _new(db, odds=odds)
    rep = run(db)
    assert rep.combinations == 1 and rep.evaluations == 0 and evaluations(db) == []


# ------------------------------------------------------------------ istanze aperte


def _open_then(db, mutate, at=T1):
    fw = _new(db)
    run(db)
    assert last_class(db) == ("VALIDATED_ARB", "ALL_CHECKS_PASSED")
    with db.sf() as s, s.begin():
        mutate(s, fw)
    rep = run(db, at)
    assert rep.open_reevaluated == 1 and rep.combinations == 0
    e = evaluations(db)[-1]
    assert e.open_instance_before is True and e.opportunity_id == evaluations(db)[0].opportunity_id
    return fw


def _fresh(s, fw, odds=("2.10", "3.60", "4.20"), **kw):
    sa_quotes(s, fw, fw.events["E0"], odds=odds, at=T1, **kw)


OPEN_CASES = [
    ("continues", lambda s, fw: _fresh(s, fw), T1, ("VALIDATED_ARB", "ALL_CHECKS_PASSED")),
    ("gross_gone", lambda s, fw: _fresh(s, fw, odds=("1.90", "3.60", "4.20")), T1, ("EXPIRED_ARB", "GROSS_GONE")),
    ("leg_unavailable", lambda s, fw: _fresh(s, fw, availability=QuoteAvailability.SUSPENDED), T1,
     ("EXPIRED_ARB", "LEG_UNAVAILABLE")),
    ("stale", lambda s, fw: None, T0 + timedelta(seconds=200), ("EXPIRED_ARB", "STALE")),
    ("kickoff", lambda s, fw: None, T0 + timedelta(hours=2) - timedelta(seconds=30), ("EXPIRED_ARB", "KICKOFF")),
    ("event_state", lambda s, fw: add_state(s, fw.w, fw.events["E0"], kickoff=T0 + timedelta(hours=2),
                                            available_at=T1 - timedelta(seconds=10), phase=EventPhase.POSTPONED),
     T1, ("EXPIRED_ARB", "EVENT_STATE")),
]


@pytest.mark.parametrize("name,mutate,at,expected", OPEN_CASES, ids=[c[0] for c in OPEN_CASES])
def test_open_instance_classes(db, name, mutate, at, expected):
    _open_then(db, mutate, at)
    assert last_class(db) == expected
    from football_quant.db.models import ArbOpportunity
    with db.sf() as s:
        (opp,) = s.query(ArbOpportunity).all()
        assert (opp.status == "EXPIRED") == (expected[0] == "EXPIRED_ARB")
        assert (opp.expired_at is not None) == (expected[0] == "EXPIRED_ARB")


def test_expired_instance_is_not_reevaluated_and_reopens_as_new(db):
    fw = _open_then(db, lambda s, fw: _fresh(s, fw, odds=("1.90", "3.60", "4.20")))
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], at=T1 + timedelta(seconds=60))
    rep = run(db, T1 + timedelta(seconds=60))
    assert rep.open_reevaluated == 0 and rep.opened == 1
    from football_quant.db.models import ArbOpportunity
    assert count(db, ArbOpportunity) == 2
