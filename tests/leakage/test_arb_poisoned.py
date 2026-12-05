"""Matrice #28, AC-F1-07: il contenuto delle quote future (disponibili dopo ogni decision_at) non influisce.

Due varianti con le stesse quote future nelle stesse posizioni (stessi fact_uid): quota avvelenata 50,00
contro 1,01. Le valutazioni devono essere identiche byte per byte, senza input futuri nella lineage."""

import shutil

from sqlalchemy import select

from football_quant.db.engine import make_engine, make_session_factory
from football_quant.db.models import Decision, DecisionInput
from tests.conftest import DB
from tests.f1_rich import build_rich, digest


def test_poisoned_future_quotes_change_nothing(db, sqlite_template, tmp_path):
    build_rich(db, poison="50.00")
    poisoned = digest(db)
    with db.sf() as s:
        bad = s.execute(select(DecisionInput.fact_uid).join(Decision, Decision.id == DecisionInput.decision_id)
                        .where(DecisionInput.available_at > Decision.decision_at)).all()
        assert bad == []
    path = tmp_path / "neutral.db"
    shutil.copy(sqlite_template, path)
    eng = make_engine(f"sqlite:///{path}")
    neutral_db = DB("sqlite", "", eng, make_session_factory(eng))
    build_rich(neutral_db, poison="1.01")
    neutral = digest(neutral_db)
    eng.dispose()
    assert poisoned == neutral
