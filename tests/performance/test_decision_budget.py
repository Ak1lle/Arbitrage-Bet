"""Matrice #31, AC-F1-10/27, M15: prestazioni della fase decisionale e superamento del budget.

Prestazioni (slow): profilo F1 (30 eventi, 12 bookmaker, 1.260 quote correnti), 16 cicli di ingestione
(circa 20.000 righe di storico), 1 ciclo di riscaldamento + 5 misurati; tempo dall'inizio della fase al
commit; criterio: massimo ≤ 10 s. Con FQ_PERF_OUT le misure sono scritte su file (report e CI).

Budget forzato a 0: ciclo FAILED con DECISION_BUDGET_EXCEEDED, nessuna valutazione salvata, istanze
aperte invariate (rollback dell'intera transazione della fase)."""

import json
import os
import platform
import statistics
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from football_quant.arbitrage import phase as phase_module
from football_quant.arbitrage.phase import BUDGET_ERROR, DecisionBudgetExceeded, decide
from football_quant.arbitrage.profile import SIM_F1_RULESET
from football_quant.core.enums import MarketType, Period
from football_quant.core.settings import get_settings
from football_quant.db.models import (
    ArbEvaluation,
    ArbOpportunity,
    Bookmaker,
    CyclePhaseMetric,
    Decision,
    SettlementRuleset,
)
from football_quant.orchestration.f1_simulation import F1Simulation
from tests.f1_db_helpers import T0, run, sa_quotes, seeded
from tests.k_top_legacy import legacy_global_combinations

START = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _counts(db):
    with db.sf() as s:
        return (s.scalar(select(func.count()).select_from(ArbEvaluation)),
                s.scalar(select(func.count()).select_from(Decision)),
                s.scalar(select(func.count()).select_from(ArbOpportunity).where(ArbOpportunity.status == "OPEN")))


def test_budget_zero_rolls_back_everything(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    run(db)  # un'istanza aperta
    before = _counts(db)
    with pytest.raises(DecisionBudgetExceeded, match=BUDGET_ERROR), db.sf() as s, s.begin():
        decide(s, T0, budget_s=0)
    assert _counts(db) == before


def _sim(db) -> F1Simulation:
    return F1Simulation.setup(db.engine, db.sf, get_settings(), START)


def test_budget_zero_in_cycle_marks_failed(db):
    sim = _sim(db)
    sim.cycle(decide=False)
    sim.clock.advance(60)
    sim.cycle()  # istanze aperte
    sim.clock.advance(60)
    before = _counts(db)
    outcome = sim.cycle(ingest=False, budget_s=0)
    assert outcome.status == "FAILED" and BUDGET_ERROR in outcome.error
    assert _counts(db) == before


#: Variante a ruleset misti del profilo F1 (ADR-033, solo test): metà dei bookmaker, incluso un exchange, con
#: un ruleset completo diverso. Dati simulati.
MIXED_CODES = ("SIM_F1_B02", "SIM_F1_B04", "SIM_F1_B06", "SIM_F1_B08", "SIM_F1_B10", "SIM_F1_X2")
MIXED_RULESET = {**SIM_F1_RULESET, "code": "SIM_F1_RS_ALT", "postponement_deadline_hours": 72}


def _apply_mixed_rulesets(sim: F1Simulation) -> None:
    at = sim.clock.now()
    with sim.sf() as s, s.begin():
        ids = {b.code: b.id for b in s.scalars(select(Bookmaker))}
        for code in MIXED_CODES:
            s.add(SettlementRuleset(bookmaker_id=ids[code], market=MarketType.MATCH_1X2, period=Period.FT_REGULAR,
                                    source="test: ruleset alternativo simulato", valid_from=at, created_at=at,
                                    **MIXED_RULESET))


def _measure(db, *, profile: str, k_top: str) -> dict:
    sim = _sim(db)
    if profile == "mixed_rulesets":
        _apply_mixed_rulesets(sim)
    for _ in range(16):
        assert sim.cycle(decide=False).status == "COMPLETED"
        sim.clock.advance(60)
    runs = []
    for _ in range(6):
        out = sim.cycle()
        assert out.status == "COMPLETED", out.error
        runs.append(out.results["arbitrage"])
        sim.clock.advance(60)
    measured = runs[1:]
    times = [r["elapsed_with_commit_s"] for r in measured]
    summary = {"backend": db.backend, "python": platform.python_version(), "profile": profile, "k_top": k_top,
               "median_s": statistics.median(times), "max_s": max(times), "times_s": times,
               "quotes_read": [r["quotes_read"] for r in measured],
               "odds_history_rows": [r["odds_history_rows"] for r in measured],
               "combinations": [r["combinations"] for r in measured],
               "evaluations": [r["evaluations"] for r in measured],
               "open_reevaluated": [r["open_reevaluated"] for r in measured],
               "programs": [r["programs"] for r in measured], "pivots": [r["pivots"] for r in measured],
               "candidates": [r["candidates"] for r in measured], "by_class": [r["by_class"] for r in measured],
               # scomposizione (mediane): letture, valutazioni pure, scritture, commit
               "breakdown_median_s": {k: statistics.median(r[k] for r in measured)
                                      for k in ("read_s", "evaluate_s", "persist_s", "commit_s")}}
    out_path = os.environ.get("FQ_PERF_OUT")
    if out_path:
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary, sort_keys=True) + "\n")
    print(json.dumps(summary))
    assert all(q == 1260 for q in summary["quotes_read"])
    assert all(h >= 20000 for h in summary["odds_history_rows"])
    with db.sf() as s:
        assert s.scalar(select(func.count()).select_from(CyclePhaseMetric)) == 6
    return summary


@pytest.mark.slow
def test_decision_phase_performance(db):
    """Profilo F1 di riferimento (ruleset unico): K_top per ruleset ≡ K_top globale; ≤ 1.350 combinazioni."""
    summary = _measure(db, profile="reference", k_top="per_ruleset")
    assert all(c <= 1350 for c in summary["combinations"])
    assert summary["max_s"] <= 10.0, summary


@pytest.mark.slow
def test_decision_phase_performance_mixed_rulesets(db):
    """Due ruleset completi (6 + 6 bookmaker, un exchange ciascuno): per evento al più 2 × (27 + 9) = 72
    combinazioni nuove ⇒ ≤ 2.160 per ciclo. Il budget di 10 s resta vincolante."""
    summary = _measure(db, profile="mixed_rulesets", k_top="per_ruleset")
    assert all(c <= 2160 for c in summary["combinations"])
    assert summary["max_s"] <= 10.0, summary


@pytest.mark.slow
def test_decision_phase_performance_mixed_rulesets_global_before(db, monkeypatch):
    """Termine di confronto: stesso mondo a ruleset misti con l'algoritmo precedente (solo nel test)."""
    monkeypatch.setattr(phase_module, "combinations", legacy_global_combinations)
    summary = _measure(db, profile="mixed_rulesets", k_top="global_before")
    assert summary["max_s"] <= 10.0, summary
