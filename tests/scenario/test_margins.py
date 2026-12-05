"""Matrici #9 e #10: margini positivi, nulli, negativi; quote identiche e pareggi deterministici."""

import pytest

from football_quant.arbitrage.config import Thresholds
from football_quant.db.models import ArbLeg
from tests.f1_db_helpers import evaluations, prof, quote, run, sa_quotes, seeded


@pytest.mark.parametrize("odds,saved", [(("2.10", "3.60", "4.20"), 1), (("3.00", "3.00", "3.00"), 0),
                                        (("1.25", "6.00", "15.00"), 0)], ids=["e1_positive", "e9_zero", "e11_negative"])
def test_margins(db, odds, saved):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], odds=odds)
    rep = run(db)
    assert rep.evaluations == saved
    if saved:
        assert str(evaluations(db)[0].net_min_profit).rstrip("0").rstrip(".") == "0.8"


def test_identical_odds_tie_break_by_bookmaker_code(db):
    profiles = [prof("SIM_A"), prof("SIM_B"), prof("SIM_C"), prof("SIM_D")]
    fw = seeded(db, profiles)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        sa_quotes(s, fw, ev)
        quote(s, fw, ev, "SIM_D", "HOME", "2.10")  # stessa quota di SIM_A sulla HOME
    rep = run(db, thresholds=Thresholds(k_top=1))
    assert rep.combinations == 1
    (e,) = evaluations(db)
    assert e.candidates_excluded_by_k_top == 1
    with db.sf() as s:
        home = s.query(ArbLeg).filter(ArbLeg.evaluation_id == e.id, ArbLeg.selection == "HOME").one()
        assert home.bookmaker_id == fw.bk["SIM_A"]  # pareggio risolto dal codice bookmaker


def test_k_top_counts_excluded_quotes(db):
    profiles = [prof(f"SIM_{c}") for c in "ABCDE"]
    fw = seeded(db, profiles)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        for i, b in enumerate("ABCDE"):
            quote(s, fw, ev, f"SIM_{b}", "HOME", f"2.1{i}")
        quote(s, fw, ev, "SIM_A", "DRAW", "3.60")
        quote(s, fw, ev, "SIM_A", "AWAY", "4.20")
    rep = run(db)
    assert rep.combinations == 3  # top 3 HOME × 1 × 1
    assert {e.candidates_excluded_by_k_top for e in evaluations(db)} == {2}
