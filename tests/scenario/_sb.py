"""Configurazione S-B condivisa dai test di scenario (dati di test)."""

from tests.f1_db_helpers import prof, quote, seeded

SB_PROFILES = [prof("SIM_A", step="0.01"), prof("SIM_X", "EXCHANGE", step="0.01")]


def sb_world(db, back="2.20", lay="2.10", *, liquidity="1000", back_kw=None, lay_kw=None, profiles=None):
    fw = seeded(db, profiles or SB_PROFILES)
    with db.sf() as s, s.begin():
        ev = fw.events["E0"]
        quote(s, fw, ev, "SIM_A", "HOME", back, **(back_kw or {}))
        quote(s, fw, ev, "SIM_X", "HOME", lay, side="LAY", liquidity=liquidity, **(lay_kw or {}))
    return fw
