"""Riferimento indipendente per i test: ottimo di un PL per enumerazione esatta dei vertici.

Non usa il solutore del progetto. Le variabili non negative diventano vincoli −x_j ≤ 0; il
politopo deve essere limitato (i generatori dei test lo garantiscono con vincoli di box).
"""

from __future__ import annotations

from fractions import Fraction as F
from itertools import combinations


def _solve_square(a, b):
    n = len(a)
    m = [list(r) + [bb] for r, bb in zip(a, b, strict=True)]
    for c in range(n):
        p = next((r for r in range(c, n) if m[r][c] != 0), None)
        if p is None:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c and m[r][c] != 0:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c], strict=True)]
    return [m[i][n] / m[i][i] for i in range(n)]


def vertex_optimum(lp):
    """(valore ottimo, x) oppure (None, None) se inammissibile."""
    n = len(lp.var_names)
    ineq = [(list(r.coeffs), r.rhs) for r in lp.ub]
    for j in range(n):
        if j not in lp.free:
            row = [F(0)] * n
            row[j] = F(-1)
            ineq.append((row, F(0)))
    eqs = [(list(r.coeffs), r.rhs) for r in lp.eq]
    need = n - len(eqs)
    best = bx = None
    for act in combinations(range(len(ineq)), need):
        a = [e[0] for e in eqs] + [ineq[i][0] for i in act]
        b = [e[1] for e in eqs] + [ineq[i][1] for i in act]
        x = _solve_square(a, b)
        if x is None:
            continue
        if all(sum(ai * xi for ai, xi in zip(r, x, strict=True)) <= rhs for r, rhs in ineq) and \
                all(sum(ai * xi for ai, xi in zip(r, x, strict=True)) == rhs for r, rhs in eqs):
            v = sum(c * xi for c, xi in zip(lp.objective, x, strict=True))
            if best is None or v > best:
                best, bx = v, x
    return best, bx
