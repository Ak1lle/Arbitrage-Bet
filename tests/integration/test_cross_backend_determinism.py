"""Matrice #27, AC-F1-20: valutazioni identiche byte per byte tra backend, esecuzioni e versioni di Python.

- su ogni backend lo scenario ricco produce lo stesso digest degli hash dei payload;
- due esecuzioni sullo stesso backend (database nuovo) producono lo stesso digest;
- ogni valutazione si ricostruisce R1 dalla lineage, byte per byte;
- con FQ_DETERMINISM_OUT il digest è scritto su file: la CI lo confronta tra Python 3.11, 3.12 e 3.13.
"""

import json
import os
import platform
import shutil

from sqlalchemy import select

from football_quant.arbitrage.rebuild import rebuild_evaluation
from football_quant.db.engine import make_engine, make_session_factory
from football_quant.db.models import ArbEvaluation
from tests.conftest import DB
from tests.f1_rich import build_rich, digest

DIGESTS: dict[str, str] = {}


def test_rich_scenario_digest_and_r1(db):
    build_rich(db)
    h, hashes, classes = digest(db)
    assert len(hashes) > 100 and len(classes) >= 5
    DIGESTS[db.backend] = h
    with db.sf() as s:
        for eid in s.scalars(select(ArbEvaluation.id).order_by(ArbEvaluation.id)):
            r = rebuild_evaluation(s, eid)
            assert r.identical, eid
    out = os.environ.get("FQ_DETERMINISM_OUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"python": platform.python_version(), "backend": db.backend, "digest": h,
                                "evaluations": len(hashes), "classes": classes}, sort_keys=True) + "\n")


def test_backends_agree():
    assert DIGESTS, "nessun digest calcolato"
    assert len(set(DIGESTS.values())) == 1, DIGESTS


def test_two_runs_identical(sqlite_template, tmp_path):
    digests = []
    for i in range(2):
        path = tmp_path / f"run{i}.db"
        shutil.copy(sqlite_template, path)
        eng = make_engine(f"sqlite:///{path}")
        build_rich(DB("sqlite", f"sqlite:///{path}", eng, make_session_factory(eng)))
        digests.append(digest(DB("sqlite", "", eng, make_session_factory(eng)))[0])
        eng.dispose()
    assert digests[0] == digests[1]
