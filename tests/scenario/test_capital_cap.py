"""Matrice #36 (scenario): E4 ed E5 su database; K̂ ≤ T per ogni valutazione salvata; T = 100."""

from fractions import Fraction

from tests.f1_db_helpers import evaluations, prof, run, sa_quotes, seeded
from tests.scenario._sb import sb_world


def test_e4_capital_cap_on_db(db):
    sb_world(db)
    run(db)
    (e,) = evaluations(db)
    assert Fraction(str(e.capital_units)) == Fraction("99.991") and Fraction(str(e.net_min_profit)) == Fraction("0.8895")
    rejected = {tuple(c["stakes"]): c for c in e.rounding["candidates"] if c["exclusions"]}
    assert len(rejected) == 3 and all(c["exclusions"] == ["CAPITAL_EXCEEDED"] for c in rejected.values())
    assert sorted(c["capital"] for c in rejected.values()) == ["100.001", "100.002", "100.012"]


def test_e5_capital_cap_cancels_arbitrage_on_db(db):
    fw = seeded(db, [prof("SIM_A"), prof("SIM_B"), prof("SIM_C")])
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], odds=("2.05", "3.70", "4.30"))
    run(db)
    (e,) = evaluations(db)
    assert (e.arb_class, e.class_reason) == ("THEORETICAL_ARB", "NET_NOT_POSITIVE")
    assert Fraction(str(e.net_min_profit)) == Fraction("-0.1") and e.capital_units == 99
    big = [c for c in e.rounding["candidates"] if c["stakes"] == ["50", "28", "24"]]
    assert big[0]["capital"] == "102" and big[0]["exclusions"] == ["CAPITAL_EXCEEDED"]


def test_every_saved_evaluation_within_target(db):
    fw = seeded(db, [prof("SIM_A", step="0.5"), prof("SIM_B", step="0.01"), prof("SIM_C", step="5")], events=2)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
        sa_quotes(s, fw, fw.events["E1"], odds=("2.30", "3.40", "4.40"))
    run(db)
    rows = evaluations(db)
    assert rows
    for e in rows:
        assert e.total_stake_target == 100
        assert e.capital_units is None or Fraction(str(e.capital_units)) <= 100
