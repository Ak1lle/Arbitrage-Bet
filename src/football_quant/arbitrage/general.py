"""Motore generale a matrice di payoff BACK/LAY (F1_PLAN §1.6–1.8, ADR-024, ADR-028).

(P)  max t
     t − Σ_j a_j(ω) s_j + Σ_g f_{g,ω} ≤ −C(ω)     ∀ ω ∈ Ω_main      [y_ω]
     Σ_{j∈g} c_g b_j(ω) s_j − f_{g,ω}   ≤ 0        ∀ g, ω           [z_{g,ω}]
     Σ_j k_j s_j                         = T                         [μ]
     s ≥ 0, f ≥ 0, t libero

Profitto lordo: stesso programma con commissioni e costi a zero, senza f.
Ottimi multipli: secondo stadio con t = t* fissato e obiettivo max Σ_{ω∈Ω_main} N(ω); se resta un
pareggio decide la base finale di Bland. Le gambe sono ordinate canonicamente prima della
costruzione: il risultato non dipende dall'ordine di ingresso (P9).
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from football_quant.arbitrage.exact import frac_text
from football_quant.arbitrage.lp import DEFAULT_MAX_PIVOTS, LinearProgram, LPResult, LPStatus, Row, solve
from football_quant.arbitrage.model import T_UNITS, ZERO, Leg, net_coef, payoff_coef
from football_quant.core.enums import FeeBasis
from football_quant.markets.scenarios import MAIN_SCENARIOS


class UndefinedOutcomeError(ValueError):
    """Esito non definito per una gamba in uno scenario principale: il programma non si costruisce."""


@dataclass(frozen=True)
class GeneralSolution:
    status: LPStatus
    t: Fraction | None
    stakes: tuple[Fraction, ...] | None  # nell'ordine delle gambe in ingresso
    y: dict[str, Fraction] | None
    z: dict[str, Fraction] | None
    mu: Fraction | None
    pivots: int
    stage2_status: LPStatus | None
    detail: str = ""

    @property
    def optimal(self) -> bool:
        return self.status == LPStatus.OPTIMAL

    def certificate_dict(self) -> dict | None:
        if not self.optimal:
            return None
        return {"t": frac_text(self.t), "mu": frac_text(self.mu),
                "y": {k: frac_text(v) for k, v in self.y.items()},
                "z": {k: frac_text(v) for k, v in self.z.items()}}


def _groups(legs: list[Leg], with_fees: bool) -> list[str]:
    if not with_fees:
        return []
    return sorted({leg.group for leg in legs if leg.fee.basis == FeeBasis.NET_MARKET_WINNINGS})


def build_program(legs: list[Leg], *, with_fees: bool, total: Fraction = T_UNITS,
                  fixed_costs: dict[str, Fraction] | None = None,
                  scenarios: tuple[str, ...] = MAIN_SCENARIOS) -> tuple[LinearProgram, list[str]]:
    """Costruisce (P) per gambe già in ordine canonico. Restituisce il programma e i nomi dei gruppi.
    `scenarios` = Ω_main (H, D, A per l'1X2; scenari astratti solo nei test a n esiti)."""
    MAIN = scenarios
    n = len(legs)
    groups = _groups(legs, with_fees)
    gw = [(g, w) for g in groups for w in MAIN]
    names = [f"s{j}" for j in range(n)] + ["t"] + [f"f[{g}|{w}]" for g, w in gw]
    nv = len(names)
    costs = fixed_costs or {}
    ub: list[Row] = []
    for w in MAIN:
        a = [ZERO] * nv
        a[n] = Fraction(1)
        for j, leg in enumerate(legs):
            o = leg.outcomes.get(w)
            if o is None:
                raise UndefinedOutcomeError(f"esito non definito per la gamba {j} nello scenario {w}")
            a[j] = -(net_coef(leg, o) if with_fees else payoff_coef(leg, o))
        for k, (_g, ww) in enumerate(gw):
            if ww == w:
                a[n + 1 + k] = Fraction(1)
        ub.append(Row(tuple(a), -costs.get(w, ZERO) if with_fees else ZERO, f"y[{w}]"))
    for k, (g, w) in enumerate(gw):
        a = [ZERO] * nv
        a[n + 1 + k] = Fraction(-1)
        for j, leg in enumerate(legs):
            if leg.fee.basis == FeeBasis.NET_MARKET_WINNINGS and leg.group == g:
                a[j] = leg.fee.rate * payoff_coef(leg, leg.outcomes[w])
        ub.append(Row(tuple(a), ZERO, f"z[{g}|{w}]"))
    eq = (Row(tuple([leg.k for leg in legs] + [ZERO] * (nv - n)), total, "mu"),)
    obj = tuple([ZERO] * n + [Fraction(1)] + [ZERO] * len(gw))
    return LinearProgram(tuple(names), obj, tuple(ub), eq, frozenset({n})), groups


def _second_stage(lp: LinearProgram, n: int, t_star: Fraction) -> LinearProgram:
    """max Σ_ω (Σ_j a_j(ω) s_j − Σ_g f_{g,ω}) con t = t* fissato (equivale a max Σ N(ω) su Ω_main)."""
    nv = len(lp.var_names)
    obj = [ZERO] * nv
    for row in lp.ub:
        if row.name.startswith("y["):
            for j in range(nv):
                if j != n:
                    obj[j] -= row.coeffs[j]
    fix = [ZERO] * nv
    fix[n] = Fraction(1)
    return LinearProgram(lp.var_names, tuple(obj), lp.ub, (*lp.eq, Row(tuple(fix), t_star, "t_fixed")), lp.free)


def solve_general(legs: list[Leg], *, with_fees: bool = True, total: Fraction = T_UNITS,
                  max_pivots: int = DEFAULT_MAX_PIVOTS, second_stage: bool = True,
                  fixed_costs: dict[str, Fraction] | None = None, solver=solve,
                  scenarios: tuple[str, ...] = MAIN_SCENARIOS) -> GeneralSolution:
    if total <= 0:
        raise ValueError("T deve essere positivo")
    order = sorted(range(len(legs)), key=lambda i: legs[i].sort_key())
    canon = [legs[i] for i in order]
    lp, groups = build_program(canon, with_fees=with_fees, total=total, fixed_costs=fixed_costs, scenarios=scenarios)
    n = len(canon)
    r1: LPResult = solver(lp, max_pivots=max_pivots)
    if not r1.optimal:
        return GeneralSolution(r1.status, None, None, None, None, None, r1.pivots, None, r1.detail)
    t_star = r1.x[n]
    pivots = r1.pivots
    x = r1.x
    s2_status = None
    if second_stage:
        r2 = solver(_second_stage(lp, n, t_star), max_pivots=max_pivots)
        pivots += r2.pivots
        s2_status = r2.status
        if not r2.optimal:
            return GeneralSolution(r2.status, None, None, None, None, None, pivots, r2.status,
                                   f"secondo stadio: {r2.detail}")
        if r2.x[n] != t_star:
            return GeneralSolution(LPStatus.CERTIFICATE_FAILED, None, None, None, None, None, pivots, r2.status,
                                   "secondo stadio: t diverso da t*")
        x = r2.x
    canon_stakes = x[:n]
    stakes = [ZERO] * n
    for pos, i in enumerate(order):
        stakes[i] = canon_stakes[pos]
    y = {w: r1.y_ub[i] for i, w in enumerate(scenarios)}
    gw = [(g, w) for g in groups for w in scenarios]
    z = {f"{g}|{w}": r1.y_ub[len(scenarios) + k] for k, (g, w) in enumerate(gw)}
    return GeneralSolution(LPStatus.OPTIMAL, t_star, tuple(stakes), y, z, r1.mu_eq[0], pivots, s2_status)
