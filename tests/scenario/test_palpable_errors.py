"""Matrice #32: errori palesi ⇒ SUSPICIOUS (quota fuori consenso, vantaggio da un solo bookmaker, salto)."""

from datetime import timedelta

from tests.f1_db_helpers import T0, evaluations, prof, quote, run, sa_quotes, seeded

PROFILES = [prof(f"SIM_{c}") for c in "ABCDEF"]


def test_outlier_odds_is_suspicious(db):
    fw = seeded(db, PROFILES)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        quote(s, fw, ev, "SIM_A", "HOME", "6.00")  # errore palese: le altre HOME sono 1,90
        for b in "BCD":
            quote(s, fw, ev, f"SIM_{b}", "HOME", "1.90")
        quote(s, fw, ev, "SIM_E", "DRAW", "3.40")
        quote(s, fw, ev, "SIM_F", "AWAY", "4.00")
    run(db)
    best = [e for e in evaluations(db) if e.arb_class != "EXPIRED_ARB"]
    sus = [e for e in best if e.arb_class == "SUSPICIOUS_ARB"]
    assert sus, [(e.arb_class, e.class_reason) for e in best]
    flags = set(sus[0].flags)
    assert {"ODDS_OUT_OF_CONSENSUS", "SINGLE_OUTLIER_ADVANTAGE", "NET_ROI_ABOVE_THRESHOLD"} <= flags
    assert all(e.arb_class != "VALIDATED_ARB" for e in best)


def test_odds_jump_is_suspicious(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        quote(s, fw, ev, "SIM_A", "HOME", "1.80", available_at=T0 - timedelta(seconds=700))
        sa_quotes(s, fw, ev)  # HOME passa da 1,80 a 2,10 (+16,7%) entro 10 minuti
    run(db)
    (e,) = evaluations(db)
    assert "ODDS_JUMP" in e.flags and e.arb_class == "SUSPICIOUS_ARB"
