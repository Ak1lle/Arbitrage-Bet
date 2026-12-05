"""Solutore lineare interno in aritmetica razionale esatta (ADR-028, F1_PLAN §1.6–1.8, M2).

Problema in forma generale (massimizzazione):

    max  c·x
    s.t. A_ub x ≤ b_ub       (moltiplicatori y ≥ 0)
         A_eq x = b_eq       (moltiplicatori μ liberi)
         x_j ≥ 0 per j ∉ free, x_j libero per j ∈ free

Duale:  min b_ub·y + b_eq·μ   con   (A_ubᵀ y + A_eqᵀ μ)_j ≥ c_j (j ≥ 0),  = c_j (j libero),  y ≥ 0.

Metodo: simplesso a due fasi su tableau di `fractions.Fraction`, regola di Bland per la variabile
entrante (indice minimo con costo ridotto positivo) e per quella uscente (rapporto minimo, pareggi
risolti dall'indice di base minimo): terminazione garantita anche con basi degeneri, risultato
deterministico. Nessun float in alcun passo.

Ogni soluzione OPTIMAL riceve un **certificato** verificato in razionali esatti sul problema
originale: ammissibilità primale, ammissibilità duale e uguaglianza esatta dei valori obiettivo.
Certificato non verificato ⇒ esito CERTIFICATE_FAILED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction

from football_quant.arbitrage.exact import to_fraction

DEFAULT_MAX_PIVOTS = 500
ZERO = Fraction(0)


class LPStatus(StrEnum):
    OPTIMAL = "OPTIMAL"
    INFEASIBLE = "INFEASIBLE"
    UNBOUNDED = "UNBOUNDED"
    ITERATION_LIMIT = "ITERATION_LIMIT"
    CERTIFICATE_FAILED = "CERTIFICATE_FAILED"


@dataclass(frozen=True)
class Row:
    coeffs: tuple[Fraction, ...]
    rhs: Fraction
    name: str


@dataclass(frozen=True)
class LinearProgram:
    """Programma lineare in forma generale. Le variabili hanno un nome (ordine canonico fissato
    dal chiamante); `free` contiene gli indici delle variabili libere."""

    var_names: tuple[str, ...]
    objective: tuple[Fraction, ...]
    ub: tuple[Row, ...] = ()
    eq: tuple[Row, ...] = ()
    free: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        n = len(self.var_names)
        if len(self.objective) != n:
            raise ValueError("obiettivo di lunghezza errata")
        for r in (*self.ub, *self.eq):
            if len(r.coeffs) != n:
                raise ValueError(f"vincolo {r.name} di lunghezza errata")
            for v in (*r.coeffs, r.rhs):
                if not isinstance(v, Fraction):
                    raise TypeError(f"coefficiente non razionale in {r.name}: {type(v).__name__}")
        for v in self.objective:
            if not isinstance(v, Fraction):
                raise TypeError("obiettivo non razionale")

    @classmethod
    def build(cls, var_names, objective, ub=(), eq=(), free=()) -> LinearProgram:
        def fr(seq):
            return tuple(to_fraction(v) for v in seq)
        return cls(tuple(var_names), fr(objective),
                   tuple(Row(fr(a), to_fraction(b), name) for a, b, name in ub),
                   tuple(Row(fr(a), to_fraction(b), name) for a, b, name in eq),
                   frozenset(free))


@dataclass(frozen=True)
class Certificate:
    primal_feasible: bool
    dual_feasible: bool
    objectives_equal: bool
    primal_value: Fraction | None
    dual_value: Fraction | None

    @property
    def ok(self) -> bool:
        return self.primal_feasible and self.dual_feasible and self.objectives_equal


@dataclass(frozen=True)
class LPResult:
    status: LPStatus
    x: tuple[Fraction, ...] | None = None
    value: Fraction | None = None
    y_ub: tuple[Fraction, ...] | None = None
    mu_eq: tuple[Fraction, ...] | None = None
    pivots: int = 0
    certificate: Certificate | None = None
    detail: str = ""

    @property
    def optimal(self) -> bool:
        return self.status == LPStatus.OPTIMAL


# --------------------------------------------------------------------------------------------
# Certificato
# --------------------------------------------------------------------------------------------


def _dot(a, b) -> Fraction:
    return sum((u * v for u, v in zip(a, b, strict=True)), ZERO)


def verify_certificate(lp: LinearProgram, x, y_ub, mu_eq) -> Certificate:
    """Verifica esatta: ammissibilità primale e duale, uguaglianza dei valori obiettivo."""
    n = len(lp.var_names)
    primal = (len(x) == n
              and all(x[j] >= 0 for j in range(n) if j not in lp.free)
              and all(_dot(r.coeffs, x) <= r.rhs for r in lp.ub)
              and all(_dot(r.coeffs, x) == r.rhs for r in lp.eq))
    dual = len(y_ub) == len(lp.ub) and len(mu_eq) == len(lp.eq) and all(y >= 0 for y in y_ub)
    if dual:
        for j in range(n):
            col = sum((r.coeffs[j] * y for r, y in zip(lp.ub, y_ub, strict=True)), ZERO) + \
                sum((r.coeffs[j] * m for r, m in zip(lp.eq, mu_eq, strict=True)), ZERO)
            if (j in lp.free and col != lp.objective[j]) or (j not in lp.free and col < lp.objective[j]):
                dual = False
                break
    pv = _dot(lp.objective, x) if len(x) == n else None
    dv = (sum((r.rhs * y for r, y in zip(lp.ub, y_ub, strict=True)), ZERO)
          + sum((r.rhs * m for r, m in zip(lp.eq, mu_eq, strict=True)), ZERO)) if dual or len(y_ub) == len(lp.ub) else None
    return Certificate(primal, dual, pv is not None and dv is not None and pv == dv, pv, dv)


# --------------------------------------------------------------------------------------------
# Simplesso a due fasi (Bland)
# --------------------------------------------------------------------------------------------


class _IterationLimit(Exception):
    pass


@dataclass
class _Tableau:
    rows: list[list[Fraction]]  # m righe: coefficienti delle colonne + termine noto in fondo
    basis: list[int]
    ncols: int
    pivots: int = 0
    max_pivots: int = DEFAULT_MAX_PIVOTS
    barred: set[int] = field(default_factory=set)  # colonne che non possono entrare in base

    def pivot(self, r: int, c: int) -> None:
        if self.pivots >= self.max_pivots:
            raise _IterationLimit()
        self.pivots += 1
        row = self.rows[r]
        p = row[c]
        if p != 1:
            self.rows[r] = row = [v / p for v in row]
        for i, other in enumerate(self.rows):
            if i != r and other[c] != 0:
                k = other[c]
                self.rows[i] = [a - k * b for a, b in zip(other, row, strict=True)]
        self.basis[r] = c

    def reduced_costs(self, cost: list[Fraction]) -> list[Fraction]:
        d = list(cost)
        for i, b in enumerate(self.basis):
            cb = cost[b]
            if cb != 0:
                row = self.rows[i]
                for j in range(self.ncols):
                    if row[j] != 0:
                        d[j] -= cb * row[j]
        return d

    def optimize(self, cost: list[Fraction]) -> bool:
        """Massimizza cost·x dalla base corrente. False se illimitato."""
        while True:
            d = self.reduced_costs(cost)
            entering = next((j for j in range(self.ncols) if j not in self.barred and d[j] > 0), None)
            if entering is None:
                return True
            best_r, best_ratio = None, None
            for i, row in enumerate(self.rows):
                a = row[entering]
                if a > 0:
                    ratio = row[-1] / a
                    if (best_ratio is None or ratio < best_ratio
                            or (ratio == best_ratio and self.basis[i] < self.basis[best_r])):
                        best_r, best_ratio = i, ratio
            if best_r is None:
                return False
            self.pivot(best_r, entering)


def solve(lp: LinearProgram, *, max_pivots: int = DEFAULT_MAX_PIVOTS) -> LPResult:
    n = len(lp.var_names)
    # Colonne in forma standard: per ogni variabile una colonna (+, e − se libera); poi slack; poi artificiali.
    col_of: list[tuple[int, int]] = []  # (indice variabile originale, segno)
    for j in range(n):
        col_of.append((j, 1))
        if j in lp.free:
            col_of.append((j, -1))
    nstruct = len(col_of)
    m_ub, m_eq = len(lp.ub), len(lp.eq)
    m = m_ub + m_eq
    nslack = m_ub
    nart = m
    ncols = nstruct + nslack + nart
    rows: list[list[Fraction]] = []
    signs: list[int] = []
    cost2 = [ZERO] * ncols
    for k, (j, sg) in enumerate(col_of):
        cost2[k] = lp.objective[j] * sg
    for i, r in enumerate((*lp.ub, *lp.eq)):
        row = [ZERO] * (ncols + 1)
        for k, (j, sg) in enumerate(col_of):
            row[k] = r.coeffs[j] * sg
        if i < m_ub:
            row[nstruct + i] = Fraction(1)
        rhs = r.rhs
        sign = 1
        if rhs < 0:
            sign = -1
            row = [-v for v in row]
            rhs = -rhs
        row[nstruct + nslack + i] = Fraction(1)
        row[-1] = rhs
        rows.append(row)
        signs.append(sign)
    art = list(range(nstruct + nslack, ncols))
    tab = _Tableau(rows, list(art), ncols, max_pivots=max_pivots)
    try:
        # Fase 1: max −Σ artificiali
        cost1 = [ZERO] * ncols
        for a in art:
            cost1[a] = Fraction(-1)
        tab.optimize(cost1)
        if sum((tab.rows[i][-1] for i, b in enumerate(tab.basis) if b in art), ZERO) > 0:
            return LPResult(LPStatus.INFEASIBLE, pivots=tab.pivots, detail="fase 1 con artificiali positivi")
        # Porta fuori dalla base le artificiali rimaste a zero (pivot sulla prima colonna non artificiale).
        for i in range(m):
            if tab.basis[i] in art:
                c = next((j for j in range(nstruct + nslack) if tab.rows[i][j] != 0), None)
                if c is not None:
                    tab.pivot(i, c)
                # altrimenti la riga è ridondante: l'artificiale resta in base a zero e non varia più.
        tab.barred = set(art)
        if not tab.optimize(cost2):
            return LPResult(LPStatus.UNBOUNDED, pivots=tab.pivots, detail="fase 2 illimitata")
    except _IterationLimit:
        return LPResult(LPStatus.ITERATION_LIMIT, pivots=tab.pivots, detail=f"limite di {max_pivots} pivot")
    # Soluzione primale
    std = [ZERO] * ncols
    for i, b in enumerate(tab.basis):
        std[b] = tab.rows[i][-1]
    x = [ZERO] * n
    for k, (j, sg) in enumerate(col_of):
        x[j] += sg * std[k]
    # Duali: y_std = c_B B^{-1}; B^{-1} = colonne delle artificiali nel tableau corrente.
    y_std = [ZERO] * m
    for i, b in enumerate(tab.basis):
        cb = cost2[b]
        if cb != 0:
            row = tab.rows[i]
            for r in range(m):
                v = row[nstruct + nslack + r]
                if v != 0:
                    y_std[r] += cb * v
    duals = [y_std[r] * signs[r] for r in range(m)]
    y_ub, mu_eq = tuple(duals[:m_ub]), tuple(duals[m_ub:])
    cert = verify_certificate(lp, tuple(x), y_ub, mu_eq)
    value = _dot(lp.objective, x)
    status = LPStatus.OPTIMAL if cert.ok else LPStatus.CERTIFICATE_FAILED
    return LPResult(status, tuple(x), value, y_ub, mu_eq, tab.pivots, cert,
                    "" if cert.ok else "certificato primale-duale respinto")
