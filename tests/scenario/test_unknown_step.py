"""Matrice #37 (E7u-a): passo sconosciuto ⇒ nessun arrotondamento, nessun passo sostituito; mai VALIDATED."""

from football_quant.db.models import ArbLeg
from tests.f1_db_helpers import count, evaluations, prof, run, sa_quotes, seeded


def test_unknown_step(db):
    fw = seeded(db, [prof("SIM_A"), prof("SIM_B", step=None), prof("SIM_C")])
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["ROUNDING"][0] == "UNKNOWN" and e.checks["NET_PROFIT"][0] == "UNKNOWN"
    assert (e.arb_class, e.class_reason) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")
    assert e.rounding["status"] == "STEP_UNKNOWN" and e.rounding["candidates"] == []
    assert e.capital_units is None and e.net_min_profit is None
    with db.sf() as s:
        legs = s.query(ArbLeg).order_by(ArbLeg.leg_index).all()
        assert all(leg.stake is None for leg in legs)
        assert [leg.stake_step_status for leg in legs] == ["KNOWN", "UNKNOWN", "KNOWN"]  # gamba 1 = DRAW su SIM_B
    assert count(db, ArbLeg) == 3
