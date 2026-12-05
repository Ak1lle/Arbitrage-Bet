"""Casi degeneri del solutore (AC-F1-19, matrice riga 7): t* = 0, vincoli duplicati, ottimi multipli
e secondo stadio, puntata nulla, pareggi, limite di pivot."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F

from football_quant.arbitrage.general import solve_general
from football_quant.arbitrage.lp import LinearProgram, LPStatus, Row, solve
from football_quant.fees.schedule import FeeSpec
from tests.f1_engine_helpers import sa, sb


def test_t_star_zero_identical_odds():
    sol = solve_general(sa("3.00", "3.00", "3.00"))
    assert sol.status == LPStatus.OPTIMAL and sol.t == 0 and sol.stakes == (F(100, 3),) * 3


def test_duplicate_constraints_and_degenerate_vertex():
    row = Row((F(1), F(1)), F(1), "a")
    lp = LinearProgram(("x", "y"), (F(1), F(1)), (row, Row(row.coeffs, row.rhs, "a_dup"),
                                                  Row((F(1), F(0)), F(1), "b"), Row((F(0), F(1)), F(1), "c")), (),
                       frozenset())
    res = solve(lp)
    assert res.status == LPStatus.OPTIMAL and res.value == 1 and res.certificate.ok


def test_multiple_optima_second_stage_is_deterministic():
    # E4: scenari D e A danno vincoli identici (duali non unici, primale unico)
    a, b = solve_general(sb("2.20", "2.10")), solve_general(sb("2.20", "2.10"))
    assert a.stakes == b.stakes and a.t == F(400, 447)
    # Ottimi multipli veri: commissione STAKE al 100% su una gamba la rende inutile; il secondo stadio
    # massimizza Σ N(ω) a t = t* fissato e sceglie sempre la stessa soluzione.
    zero = FeeSpec.from_values("STAKE", "1", "CHARGED", "0")
    legs = sa("2.10", "3.60", "4.20", (zero, zero, zero))
    first = solve_general(legs)
    for _ in range(3):
        again = solve_general(list(reversed(legs)))
        assert again.t == first.t
        assert {x.selection: s for x, s in zip(reversed(legs), again.stakes, strict=True)} == \
            {x.selection: s for x, s in zip(legs, first.stakes, strict=True)}


def test_zero_optimal_stake_means_structure_not_realized(monkeypatch):
    """Puntata ottima nulla (§1.8): la struttura non è realizzata ⇒ COVERAGE INCOMPLETE ⇒ nessuna
    opportunità nuova; con un'istanza aperta ⇒ THEORETICAL (NET_NOT_POSITIVE precede CHECK_FAILED nella
    tabella, perché nessun candidato con tutte le gambe realizzate è ammissibile). Con il perimetro S-A/S-B e
    K = T ogni gamba concorre all'ottimo, quindi il caso si ottiene con un solutore sostituito."""
    import football_quant.arbitrage.evaluate as ev
    from tests.f1_engine_helpers import e1_input

    real = ev.solve_general

    def zero_first(legs, **kw):
        sol = real(legs, **kw)
        if kw.get("with_fees") and sol.optimal:
            return replace(sol, stakes=(F(0), sol.stakes[1], 100 - sol.stakes[1]))
        return sol
    monkeypatch.setattr(ev, "solve_general", zero_first)
    assert ev.evaluate(e1_input()) is None
    e = ev.evaluate(e1_input(open_instance=True))
    assert e.payload["checks"]["COVERAGE"][0] == "FAIL" and e.payload["checks"]["NET_PROFIT"][0] == "FAIL"
    assert e.class_reason == "NET_NOT_POSITIVE"
    assert e.arb_class == "THEORETICAL_ARB"


def test_iteration_limit_reported():
    sol = solve_general(sa("2.10", "3.60", "4.20"), max_pivots=1)
    assert sol.status == LPStatus.ITERATION_LIMIT and sol.stakes is None


def test_infeasible_and_unbounded_reported():
    infeasible = LinearProgram(("x",), (F(1),), (Row((F(1),), F(-1), "neg"),), (), frozenset())
    assert solve(infeasible).status == LPStatus.INFEASIBLE
    unbounded = LinearProgram(("x",), (F(1),), (), (), frozenset())
    assert solve(unbounded).status == LPStatus.UNBOUNDED
