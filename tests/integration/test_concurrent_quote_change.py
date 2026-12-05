"""Matrice #16, AC-F1-07: una quota inserita da un altro thread mentre la fase decisionale è in corso non entra
nella decisione (vale solo as_of(decision_at)); è visibile al ciclo successivo."""

import threading
import time
from datetime import timedelta

from sqlalchemy import select

from football_quant.arbitrage.phase import decide
from football_quant.db.models import ArbLeg, DecisionInput
from tests.f1_db_helpers import T0, quote, run, sa_quotes, seeded


def test_quote_inserted_during_phase_is_ignored(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    inserted: dict[str, int] = {}

    def writer():
        with db.sf() as s, s.begin():
            q = quote(s, fw, fw.events["E0"], "SIM_A", "HOME", "2.40", available_at=T0 + timedelta(seconds=1))
            inserted["uid"] = q.fact_uid

    calls = {"n": 0}
    threads = []

    def timer():
        calls["n"] += 1
        if calls["n"] == 2:  # dopo le letture, prima della prima valutazione
            t = threading.Thread(target=writer)
            t.start()
            threads.append(t)
            time.sleep(0.2 if db.backend == "postgresql" else 0)
        return time.perf_counter()

    with db.sf() as s, s.begin():
        decide(s, T0, timer=timer)
    for t in threads:
        t.join(timeout=30)
    assert "uid" in inserted
    with db.sf() as s:
        uids = set(s.scalars(select(DecisionInput.fact_uid)))
        assert inserted["uid"] not in uids
    run(db, T0 + timedelta(seconds=30))
    with db.sf() as s:
        home = s.scalars(select(ArbLeg.fact_uid).where(ArbLeg.selection == "HOME").order_by(ArbLeg.id)).all()
        assert home[-1] == inserted["uid"]
