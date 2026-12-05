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
from football_quant.db.models import ArbEvaluation, ArbLeg, Bookmaker, ConfigVersion, Decision
from football_quant.markets.rulesets import Ruleset
from tests.conftest import DB
from tests.f1_rich import build_rich, digest

DIGESTS: dict[str, str] = {}
MIXED_DIGESTS: dict[str, str] = {}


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


def _leg_rulesets(s, ev: ArbEvaluation) -> list[dict | None]:
    content = s.get(ConfigVersion, s.get(Decision, ev.decision_id).config_version_id).content
    codes = {b.id: b.code for b in s.scalars(select(Bookmaker))}
    legs = s.scalars(select(ArbLeg).where(ArbLeg.evaluation_id == ev.id).order_by(ArbLeg.leg_index))
    return [content["bookmakers"][codes[leg.bookmaker_id]]["ruleset"] for leg in legs]


def test_rich_mixed_rulesets_digest_r1_and_no_false_validated(db):
    """ADR-033 su database: K_top per ruleset con due ruleset completi diversi e uno incompleto.
    Digest identico tra backend (e tra Python in CI), R1 byte per byte, mai ruleset completi diversi in una
    combinazione, mai VALIDATED/SUSPICIOUS con un ruleset ignoto o incompleto."""
    build_rich(db, mixed_rulesets=True)
    h, hashes, classes = digest(db)
    assert len(hashes) > 100
    MIXED_DIGESTS[db.backend] = h
    seen = {"VALIDATED": 0, "UNKNOWN_RULESET": 0}
    with db.sf() as s:
        for ev in s.scalars(select(ArbEvaluation).order_by(ArbEvaluation.id)):
            assert rebuild_evaluation(s, ev.id).identical, ev.id
            rs = [None if r is None else Ruleset.from_dict(r) for r in _leg_rulesets(s, ev)]
            complete = {r.canonical() for r in rs if r is not None and r.complete}
            assert len(complete) <= 1, ev.id
            unknown = any(r is None or not r.complete for r in rs)
            seen["UNKNOWN_RULESET"] += unknown
            if ev.arb_class in ("VALIDATED_ARB", "SUSPICIOUS_ARB"):
                seen["VALIDATED"] += 1
                assert not unknown and ev.checks["RULESET"][0] == "PASS", ev.id
    assert seen["VALIDATED"] > 0 and seen["UNKNOWN_RULESET"] > 0, seen  # entrambi i casi esercitati
    out = os.environ.get("FQ_DETERMINISM_OUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"python": platform.python_version(), "backend": db.backend, "digest": h,
                                "evaluations": len(hashes), "classes": classes,
                                "scenario": "rich_mixed_rulesets"}, sort_keys=True) + "\n")


def test_backends_agree_mixed_rulesets():
    assert MIXED_DIGESTS, "nessun digest calcolato"
    assert len(set(MIXED_DIGESTS.values())) == 1, MIXED_DIGESTS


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
