"""Matrice #26, AC-F1-06/20: ogni gamba salvata punta alla versione esatta della quota a decision_at;
le valutazioni passate restano ricostruibili R1 dopo l'arrivo di nuove versioni."""

from datetime import timedelta

from sqlalchemy import select

from football_quant.arbitrage.rebuild import rebuild_evaluation
from football_quant.db.models import ArbEvaluation, ArbLeg
from tests.f1_db_helpers import T0, quote, run, sa_quotes, seeded


def test_leg_versions_and_r1(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        old = quote(s, fw, ev, "SIM_A", "HOME", "2.05", age_s=90).fact_uid
        first = sa_quotes(s, fw, ev)  # HOME 2,10 sostituisce 2,05
        later = quote(s, fw, ev, "SIM_A", "HOME", "2.15", available_at=T0 + timedelta(seconds=30)).fact_uid
    run(db)
    run(db, T0 + timedelta(seconds=60))
    with db.sf() as s:
        evals = list(s.scalars(select(ArbEvaluation).order_by(ArbEvaluation.id)))
        assert len(evals) == 2
        homes = [s.scalar(select(ArbLeg.fact_uid).where(ArbLeg.evaluation_id == e.id, ArbLeg.selection == "HOME"))
                 for e in evals]
        assert homes == [first[0].fact_uid, later] and old not in homes
        for e in evals:
            assert rebuild_evaluation(s, e.id).identical
