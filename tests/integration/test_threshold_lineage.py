"""Matrice #25, AC-F1-26: soglie versionate in config_version, marcate UNCALIBRATED_HYPOTHESIS, referenziate
da ogni decisione; configurazione invariata ⇒ stessa versione; soglie diverse ⇒ nuova versione."""

from datetime import timedelta

from sqlalchemy import func, select

from football_quant.arbitrage.config import Thresholds
from football_quant.db.models import ConfigVersion, Decision
from tests.f1_db_helpers import T0, run, sa_quotes, seeded


def test_thresholds_in_lineage(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)
    run(db, T0 + timedelta(seconds=10))  # stessa configurazione: nessuna nuova versione
    with db.sf() as s:
        assert s.scalar(select(func.count()).select_from(ConfigVersion)) == 1
        cv = s.scalar(select(ConfigVersion))
        th = cv.content["thresholds"]
        assert th["f1_hypothesis"]["calibration_status"] == "UNCALIBRATED_HYPOTHESIS" and th["empirical"] == {}
        assert th["f1_hypothesis"]["max_source_age_s"] == 120 and th["f1_hypothesis"]["anomaly_jump"] == "3/20"
        assert set(cv.content["bookmakers"]) >= {"SIM_A", "SIM_B", "SIM_C"}
        decisions = list(s.scalars(select(Decision)))
        assert decisions and all(d.config_version_id == cv.id for d in decisions)
    run(db, T0 + timedelta(seconds=20), thresholds=Thresholds(max_leg_alignment_s=10))
    with db.sf() as s:
        assert s.scalar(select(func.count()).select_from(ConfigVersion)) == 2
        last = s.scalar(select(Decision).order_by(Decision.id.desc()).limit(1))
        content = s.get(ConfigVersion, last.config_version_id).content
        assert content["thresholds"]["f1_hypothesis"]["max_leg_alignment_s"] == 10


def test_threshold_change_changes_classification(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], age_s=20)
    rep = run(db, thresholds=Thresholds(max_source_age_s=10))
    assert rep.by_class == {"THEORETICAL_ARB": 1}
