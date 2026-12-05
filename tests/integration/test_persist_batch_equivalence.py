"""C1/C2 (ottimizzazione F1): la registrazione in blocco produce ESATTAMENTE le righe della registrazione
riga per riga di 716804e (tests/persist_legacy.py), su SQLite e PostgreSQL.

Per ciascun workload si eseguono due volte gli stessi cicli, ciascuno su un database nuovo: una con
`phase.persist_batch` (produzione), una con `legacy_persist_batch`. Si confrontano:
- il contenuto completo di TUTTE le tabelle (righe ordinate per chiave primaria, ogni colonna, id compresi);
- la ricostruzione R1 di ogni valutazione (payload ricostruito, byte per byte) e l'audit di integrità.
Esclusi solo i tempi di parete nelle metriche di fase e l'identità casuale del processo titolare del lease
con i suoi istanti di orologio reale: non sono risultati della fase.

Dati di test SIMULATED. I cicli ricevono `budget_s` alto (parametro esistente) per non dipendere dalla
velocità della macchina: il budget è verificato altrove (performance/test_decision_budget.py).
"""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import MetaData, select

from football_quant.arbitrage import phase as phase_module
from football_quant.arbitrage.rebuild import rebuild_evaluation
from football_quant.core.settings import get_settings
from football_quant.db.engine import make_engine, make_session_factory
from football_quant.db.migrate import upgrade
from football_quant.db.models import ArbEvaluation
from football_quant.lineage.audit import run_audit
from football_quant.orchestration.f1_simulation import F1Simulation
from tests.conftest import BACKENDS, DB, create_pg_database, drop_pg_database
from tests.f1_rich import build_rich
from tests.performance.test_decision_budget import START, _apply_mixed_rulesets
from tests.persist_legacy import legacy_persist_batch

VOLATILE_KEYS = {"cycle_phase_metric": {"metrics": ("elapsed_s", "read_s", "evaluate_s", "persist_s")}}
VOLATILE_COLUMNS = {"cycle": {"owner_id"}, "cycle_lease": {"owner_id", "acquired_at", "heartbeat_at", "lease_until"}}


def _canon(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (dict, list)):
        return json.loads(json.dumps(v, sort_keys=True, default=str))
    return v


def snapshot(db: DB) -> dict:
    md = MetaData()
    md.reflect(bind=db.engine)
    tables = {}
    with db.engine.connect() as c:
        for name in sorted(md.tables):
            t = md.tables[name]
            rows = []
            for r in c.execute(select(t).order_by(*(list(t.primary_key.columns) or list(t.columns)))):
                d = {k: ("<processo>" if k in VOLATILE_COLUMNS.get(name, ()) else _canon(v))
                     for k, v in r._mapping.items()}
                for col, keys in VOLATILE_KEYS.get(name, {}).items():
                    if isinstance(d.get(col), dict):
                        d[col] = {k: ("<tempo>" if k in keys else v) for k, v in d[col].items()}
                rows.append(d)
            tables[name] = rows
    with db.sf() as s:
        ids = list(s.scalars(select(ArbEvaluation.id).order_by(ArbEvaluation.id)))
        r1 = [rebuild_evaluation(s, i) for i in ids]
        audit = run_audit(s)
    assert all(x.identical for x in r1), "R1 non identico"
    assert audit.ok
    return {"tables": tables, "r1": [x.rebuilt for x in r1]}


def _fresh(backend: str, tmp_path, sqlite_template, name: str) -> DB:
    if backend == "sqlite":
        path = tmp_path / f"{name}.db"
        shutil.copy(sqlite_template, path)
        url = f"sqlite:///{path}"
    else:
        url = create_pg_database("fq_c1")
    eng = make_engine(url)
    if backend == "postgresql":
        upgrade(eng)
    return DB(backend, url, eng, make_session_factory(eng))


def _simulation(db: DB, *, mixed: bool) -> None:
    sim = F1Simulation.setup(db.engine, db.sf, get_settings(), START)
    if mixed:
        _apply_mixed_rulesets(sim)
    for _ in range(3):
        assert sim.cycle(decide=False).status == "COMPLETED"
        sim.clock.advance(60)
    for _ in range(4):  # ciclo 1: tutte nuove; poi rivalutazioni delle aperte, scadenze e nuove
        out = sim.cycle(budget_s=1e9)
        assert out.status == "COMPLETED", out.error
        sim.clock.advance(60)


WORKLOADS = {
    "simulation": lambda db: _simulation(db, mixed=False),
    "simulation_mixed_rulesets": lambda db: _simulation(db, mixed=True),
    "rich": lambda db: build_rich(db),
    "rich_mixed_rulesets": lambda db: build_rich(db, mixed_rulesets=True),
}


@pytest.mark.parametrize("workload", sorted(WORKLOADS))
@pytest.mark.parametrize("backend", BACKENDS)
def test_batch_persistence_identical_to_row_by_row(backend, workload, tmp_path, sqlite_template, monkeypatch):
    snaps = {}
    for mode in ("row_by_row", "batch"):
        db = _fresh(backend, tmp_path, sqlite_template, mode)
        try:
            with monkeypatch.context() as m:
                if mode == "row_by_row":
                    m.setattr(phase_module, "persist_batch", legacy_persist_batch)
                WORKLOADS[workload](db)
            snaps[mode] = snapshot(db)
        finally:
            db.engine.dispose()
            if backend == "postgresql":
                drop_pg_database(db.url)
    a, b = snaps["row_by_row"], snaps["batch"]
    # il workload esercita davvero aperture, rivalutazioni e scadenze
    ev = a["tables"]["arb_evaluation"]
    assert ev and any(r["open_instance_before"] for r in ev) and any(not r["open_instance_before"] for r in ev)
    if workload.startswith("simulation"):
        assert any(r["status"] == "EXPIRED" for r in a["tables"]["arb_opportunity"])
    assert set(a["tables"]) == set(b["tables"])
    for name in sorted(a["tables"]):
        assert len(a["tables"][name]) == len(b["tables"][name]), name
        for i, (x, y) in enumerate(zip(a["tables"][name], b["tables"][name], strict=True)):
            assert x == y, f"{name}[{i}]"
    assert a["r1"] == b["r1"]
