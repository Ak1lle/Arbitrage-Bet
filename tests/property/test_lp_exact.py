"""Solutore esatto (AC-F1-19, matrice riga 6): certificato primale-duale verificato in razionali
esatti; simplesso ≡ enumerazione dei vertici su ≥ 500 problemi casuali, inclusi generatori degeneri
(quote uguali, vincoli duplicati, commissioni nulle, aliquote al 100%)."""

from __future__ import annotations

import random
from fractions import Fraction as F

import pytest

from football_quant.arbitrage.general import build_program, solve_general
from football_quant.arbitrage.lp import LinearProgram, LPStatus, Row, solve, verify_certificate
from football_quant.fees.schedule import NO_FEE, FeeSpec
from tests.f1_engine_helpers import leg
from tests.lp_reference import vertex_optimum

N_GENERIC = 400
N_ARBITRAGE = 200


def _rand_frac(r: random.Random, lo: int, hi: int, den: int = 4) -> F:
    return F(r.randint(lo * den, hi * den), den)


def random_bounded_lp(r: random.Random, degenerate: bool) -> LinearProgram:
    n = r.randint(2, 4)
    free = {j for j in range(n) if r.random() < 0.25}
    ub = []
    for j in range(n):  # box: rende il politopo limitato
        up = [F(0)] * n
        up[j] = F(1)
        ub.append(Row(tuple(up), _rand_frac(r, 1, 6), f"box+{j}"))
        if j in free:
            lo = [F(0)] * n
            lo[j] = F(-1)
            ub.append(Row(tuple(lo), _rand_frac(r, 0, 6), f"box-{j}"))
    for k in range(r.randint(1, 3)):
        coeffs = tuple(_rand_frac(r, -3, 3) for _ in range(n))
        rhs = F(0) if degenerate and r.random() < 0.5 else _rand_frac(r, -2, 6)
        ub.append(Row(coeffs, rhs, f"c{k}"))
        if degenerate and r.random() < 0.5:
            ub.append(Row(coeffs, rhs, f"c{k}dup"))  # vincolo duplicato
    eq = ()
    if r.random() < 0.4:
        coeffs = tuple(_rand_frac(r, 0, 2) for _ in range(n))
        eq = (Row(coeffs, _rand_frac(r, 0, 3), "eq"),)
    obj = tuple(F(0) if degenerate and r.random() < 0.3 else _rand_frac(r, -3, 3) for _ in range(n))
    return LinearProgram(tuple(f"x{j}" for j in range(n)), obj, tuple(ub), eq, frozenset(free))


def random_arbitrage_legs(r: random.Random):
    """S-A o S-B casuali con commissioni varie; generatori degeneri inclusi."""
    def odds():
        return F(r.randint(105, 900), 100)

    def fee():
        roll = r.random()
        if roll < 0.3:
            return NO_FEE, None
        rate = r.choice([F(0), F(1), F(r.randint(1, 10), 100)])  # aliquote nulle e al 100%
        basis = r.choice(["WINNINGS_PER_BET", "NET_MARKET_WINNINGS", "STAKE"])
        return FeeSpec.from_values(basis, rate, "CHARGED" if basis == "STAKE" else None, "0"), "EX"
    if r.random() < 0.6:
        same = r.random() < 0.2  # quote uguali
        o = odds()
        out = []
        for uid, sel in enumerate(("HOME", "DRAW", "AWAY"), 1):
            f, g = fee()
            out.append(leg(sel, "BACK", o if same else odds(), f"B{uid}", uid, f, g))
        return out
    sel = r.choice(["HOME", "DRAW", "AWAY"])
    o = odds()
    f, _ = fee()
    lay_fee = f if f.basis != "STAKE" else NO_FEE
    return [leg(sel, "BACK", o, "B1", 1), leg(sel, "LAY", o if r.random() < 0.2 else odds(), "EX", 2, lay_fee, "EX")]


@pytest.mark.parametrize("seed", range(N_GENERIC))
def test_simplex_matches_vertex_enumeration_generic(seed):
    r = random.Random(seed)
    lp = random_bounded_lp(r, degenerate=seed % 2 == 0)
    res = solve(lp)
    ref, _ = vertex_optimum(lp)
    if ref is None:
        assert res.status == LPStatus.INFEASIBLE
        return
    assert res.status == LPStatus.OPTIMAL, res.detail
    assert res.value == ref
    cert = verify_certificate(lp, res.x, res.y_ub, res.mu_eq)
    assert cert.ok and cert.primal_value == cert.dual_value == ref


@pytest.mark.parametrize("seed", range(N_ARBITRAGE))
def test_simplex_matches_vertex_enumeration_arbitrage(seed):
    r = random.Random(10_000 + seed)
    legs = random_arbitrage_legs(r)
    for with_fees in (False, True):
        canon = sorted(legs, key=lambda x: x.sort_key())
        lp, _ = build_program(canon, with_fees=with_fees)
        ref, _ = vertex_optimum(lp)
        sol = solve_general(legs, with_fees=with_fees)
        assert sol.status == LPStatus.OPTIMAL
        assert sol.t == ref
        res = solve(lp)
        assert res.certificate.ok and res.certificate.primal_value == res.certificate.dual_value


def test_certificate_detects_corruption():
    lp, _ = build_program([leg("HOME", "BACK", "2.10", "A", 1), leg("DRAW", "BACK", "3.60", "B", 2),
                           leg("AWAY", "BACK", "4.20", "C", 3)], with_fees=False)
    res = solve(lp)
    assert res.certificate.ok
    bad_y = (res.y_ub[0] + F(1, 1000),) + res.y_ub[1:]
    assert not verify_certificate(lp, res.x, bad_y, res.mu_eq).ok
    bad_x = tuple(v + (F(1, 10) if i == 0 else 0) for i, v in enumerate(res.x))
    assert not verify_certificate(lp, bad_x, res.y_ub, res.mu_eq).ok


def test_float_coefficients_rejected():
    with pytest.raises(TypeError):
        LinearProgram(("x",), (0.5,), (), (), frozenset())  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        LinearProgram.build(("x",), [0.5])
