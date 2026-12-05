"""Matrice #23 (scenario), AC-F1-17: tre dimensioni separate (licenza, ruolo, disponibilità);
REFERENCE e DISABLED mai gamba; REFERENCE usato solo come consenso."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from football_quant.db.models import DecisionInput
from tests.f1_db_helpers import CFG_AT, evaluations, prof, quote, run, sa_quotes, seeded, set_role


@pytest.mark.parametrize("role", ["REFERENCE", "DISABLED"])
def test_non_playable_never_a_leg(db, role):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_role(s, fw, "SIM_B", role)
        sa_quotes(s, fw, fw.events["E0"])
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []


def test_reference_bookmaker_is_not_consensus_either(db):
    """Il consenso usa solo il pool giocabile: un REFERENCE non entra nemmeno come CONS_j."""
    fw = seeded(db, [prof("SIM_A"), prof("SIM_B"), prof("SIM_C"), prof("SIM_R")])
    with db.sf() as s, s.begin():
        set_role(s, fw, "SIM_R", "REFERENCE")
        sa_quotes(s, fw, fw.events["E0"])
        r = quote(s, fw, fw.events["E0"], "SIM_R", "HOME", "2.00").fact_uid
    run(db)
    with db.sf() as s:
        assert r not in set(s.scalars(select(DecisionInput.fact_uid)))


def test_license_role_availability_are_independent(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        set_role(s, fw, "SIM_A", "DISABLED")
        set_role(s, fw, "SIM_A", "PLAYABLE", at=CFG_AT + timedelta(minutes=1))  # vale l'ultima versione
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["ROLE"][0] == "PASS" and e.checks["LICENSE_REGIME"][0] == "PASS"
