"""Matrice #38 (E7u-b): minimo sconosciuto ⇒ arrotondamento sul passo noto, nessun minimo sostituito; mai VALIDATED."""

from tests.f1_db_helpers import evaluations, prof, run, sa_quotes, seeded


def test_unknown_min_stake(db):
    fw = seeded(db, [prof("SIM_A"), prof("SIM_B", min_stake=None), prof("SIM_C")])
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    (e,) = evaluations(db)
    assert e.checks["MIN_STAKE"][0] == "UNKNOWN" and e.checks["ROUNDING"][0] == "PASS"
    assert (e.arb_class, e.class_reason) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")
    assert e.capital_units == 100 and str(e.net_min_profit).rstrip("0").rstrip(".") == "0.8"
