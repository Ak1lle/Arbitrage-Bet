"""Matrice #33, AC-F1-12/21: in F1 solo dati SIMULATED; nessun segnale, evento di outbox o notifica.

- dopo la fase decisionale le tabelle di segnali e outbox restano vuote;
- i moduli F1 non importano notifiche, outbox o segnali;
- ogni valutazione ha context = SIMULATION e real_world_eligible = false; le quote REAL non entrano mai."""

import ast
from pathlib import Path

from sqlalchemy import func, select

from football_quant.core.enums import DataNature
from football_quant.db.models import Delivery, OutboxEvent, Signal, SignalTransition, SignalVersion
from tests.f1_db_helpers import evaluations, run, sa_quotes, seeded
from tests.f1_rich import build_rich

SRC = Path(__file__).resolve().parents[2] / "src" / "football_quant"
F1_MODULES = [*(SRC / "arbitrage").glob("*.py"), *(SRC / "fees").glob("*.py"), *(SRC / "markets").glob("*.py")]
FORBIDDEN = ("football_quant.notify", "telegram", "Signal", "OutboxEvent", "Delivery")


def test_f1_modules_do_not_touch_signals_or_notifications():
    for path in F1_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = {a.name for a in node.names}
                assert not node.module.startswith("football_quant.notify"), path
                assert not names & {"Signal", "SignalVersion", "SignalTransition", "OutboxEvent", "Delivery"}, path
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith(("football_quant.notify", "telegram")) for a in node.names), path


def test_phase_produces_no_signal_or_outbox(db):
    build_rich(db)
    with db.sf() as s:
        for model in (Signal, SignalVersion, SignalTransition, OutboxEvent, Delivery):
            assert s.scalar(select(func.count()).select_from(model)) == 0, model.__tablename__
    rows = evaluations(db)
    assert rows and all(e.context == "SIMULATION" and e.real_world_eligible is False for e in rows)


def test_real_quotes_never_enter(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], nature=DataNature.REAL)
    rep = run(db)
    assert rep.combinations == 0 and evaluations(db) == []
