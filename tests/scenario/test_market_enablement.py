"""Matrice #34: solo 1X2 FT_REGULAR abilitato; altri mercati ignorati anche se abilitati nel catalogo."""

from sqlalchemy import select, update

from football_quant.core.enums import MarketType
from football_quant.db.models import MarketDef
from tests.f1_db_helpers import evaluations, quote, run, sa_quotes, seeded


def test_catalog_enables_only_1x2(db):
    with db.sf() as s:
        enabled = [(m.market, m.period) for m in s.scalars(select(MarketDef).where(MarketDef.enabled.is_(True)))]
        assert enabled == [("MATCH_1X2", "FT_REGULAR")]
        assert s.query(MarketDef).count() == 12


def test_disabled_1x2_produces_nothing(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
        s.execute(update(MarketDef).values(enabled=False))
    rep = run(db)
    assert rep.markets == [] and evaluations(db) == []


def test_other_market_quotes_ignored_even_if_enabled(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        s.execute(update(MarketDef).values(enabled=True))
        ev = fw.events["E0"]
        for b, sel, o in (("SIM_A", "HOME", "2.50"), ("SIM_B", "DRAW", "4.00"), ("SIM_C", "AWAY", "5.00")):
            quote(s, fw, ev, b, sel, o, market=MarketType.DOUBLE_CHANCE)
    rep = run(db)
    assert rep.markets == [["MATCH_1X2", "FT_REGULAR"]] and evaluations(db) == []
