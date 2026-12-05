"""Matrice #8: solutore non convergente (limite di pivot, solutore finto ITERATION_LIMIT, certificato corrotto).

Istanza nuova ⇒ nessuna riga (§1.8); istanza aperta ⇒ THEORETICAL / CHECK_UNKNOWN con SOLVER = UNKNOWN.
Mai VALIDATED da un calcolo incompleto."""

from datetime import timedelta

import pytest

import football_quant.arbitrage.evaluate as evaluate_mod
import football_quant.arbitrage.lp as lp_mod
from football_quant.arbitrage.config import Thresholds
from football_quant.arbitrage.lp import Certificate, LPStatus
from tests.f1_db_helpers import T0, evaluations, last_class, run, sa_quotes, seeded
from tests.scenario._sb import sb_world

T1 = T0 + timedelta(seconds=60)


def _fake_iteration_limit(monkeypatch):
    real = evaluate_mod.solve_general

    def fake(*a, **kw):
        sol = real(*a, **kw)
        return type(sol)(LPStatus.ITERATION_LIMIT, None, None, None, None, None, sol.pivots, None, "solutore finto")

    monkeypatch.setattr(evaluate_mod, "solve_general", fake)


def _corrupt_certificate(monkeypatch):
    monkeypatch.setattr(lp_mod, "verify_certificate", lambda *a, **k: Certificate(True, False, False, None, None))


def _sa(db):
    fw = seeded(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"])
    return fw


@pytest.mark.parametrize("breaker", ["pivot_limit", "fake_iteration_limit", "corrupt_certificate"])
def test_new_instance_without_optimum_saves_nothing(db, monkeypatch, breaker):
    _sa(db)
    th = Thresholds(max_pivots=1) if breaker == "pivot_limit" else None
    if breaker == "fake_iteration_limit":
        _fake_iteration_limit(monkeypatch)
    if breaker == "corrupt_certificate":
        _corrupt_certificate(monkeypatch)
    rep = run(db, thresholds=th)
    assert rep.combinations == 1 and rep.evaluations == 0 and evaluations(db) == []


def test_gross_lp_failure_on_sb_saves_nothing(db):
    sb_world(db)
    rep = run(db, thresholds=Thresholds(max_pivots=1))
    assert rep.evaluations == 0


@pytest.mark.parametrize("breaker", ["pivot_limit", "fake_iteration_limit", "corrupt_certificate"])
def test_open_instance_without_optimum_is_check_unknown(db, monkeypatch, breaker):
    fw = _sa(db)
    run(db)
    with db.sf() as s, s.begin():
        sa_quotes(s, fw, fw.events["E0"], at=T1)
    th = Thresholds(max_pivots=1) if breaker == "pivot_limit" else None
    if breaker == "fake_iteration_limit":
        _fake_iteration_limit(monkeypatch)
    if breaker == "corrupt_certificate":
        _corrupt_certificate(monkeypatch)
    run(db, T1, thresholds=th)
    assert last_class(db) == ("THEORETICAL_ARB", "CHECK_UNKNOWN")
    e = evaluations(db)[-1]
    assert e.checks["SOLVER"][0] == "UNKNOWN" and e.capital_units is None and e.net_min_profit is None
