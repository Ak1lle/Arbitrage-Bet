"""Matematica dell'arbitraggio (funzioni pure, nessun I/O).

    S = Σ 1/odds_i            somma delle probabilità implicite
    S < 1                     potenziale arbitraggio
    margine teorico = 1 - S
    ROI teorico     = 1/S - 1 (profitto / capitale impegnato)
    puntata_i       = T · (1/odds_i) / S     (stesso ritorno lordo su ogni esito)

Le commissioni sulle vincite (exchange) si applicano con la quota effettiva
    odds_eff = 1 + (odds - 1) · (1 - commissione)
I costi fissi per puntata si sottraggono dal profitto. Dopo l'arrotondamento delle puntate ai tagli
del bookmaker il profitto è ricalcolato per ogni classe di esiti, sui ritorni reali (incluse mezze
vincite, rimborsi e mezze perdite delle linee asiatiche).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from football_quant.markets.settlement import Outcome


class InvalidQuote(ValueError):
    pass


def _check_price(price: float) -> None:
    if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 1.0:
        raise InvalidQuote(f"quota decimale non valida: {price!r} (deve essere > 1)")


def effective_price(price: float, commission: float = 0.0) -> float:
    _check_price(price)
    if not 0.0 <= commission < 1.0:
        raise InvalidQuote(f"commissione non valida: {commission!r}")
    return 1.0 + (price - 1.0) * (1.0 - commission)


def implied_sum(prices: Sequence[float]) -> float:
    if len(prices) < 2:
        raise InvalidQuote("servono almeno 2 esiti")
    for p in prices:
        _check_price(p)
    return math.fsum(1.0 / p for p in prices)


def is_arbitrage(prices: Sequence[float]) -> bool:
    return implied_sum(prices) < 1.0


def optimal_stakes(prices: Sequence[float], total: float) -> list[float]:
    """Distribuzione che rende uguale il ritorno lordo su ogni esito (mercati a partizione)."""
    s = implied_sum(prices)
    return [total * (1.0 / p) / s for p in prices]


def round_stake(stake: float, step: float, max_stake: float | None = None) -> float:
    if step <= 0:
        return stake
    d_step = Decimal(str(step))
    rounded = (Decimal(str(stake)) / d_step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * d_step
    if max_stake is not None and rounded > Decimal(str(max_stake)):
        rounded = (Decimal(str(max_stake)) / d_step).quantize(Decimal(1), rounding=ROUND_FLOOR) * d_step
    return float(rounded)


@dataclass(frozen=True)
class LegInput:
    price: float
    commission: float = 0.0
    fixed_cost: float = 0.0
    min_stake: float | None = None
    max_stake: float | None = None
    stake_step: float = 0.01

    @property
    def effective(self) -> float:
        return effective_price(self.price, self.commission)


@dataclass(frozen=True)
class OutcomeProfit:
    """Profitto in una classe di esiti (risultati con lo stesso esito di ogni gamba)."""

    leg_codes: tuple[str, ...]  # W, L, P (rimborso), HW, HL per ogni gamba
    sample_score: tuple[int, int]
    gross_return: float
    commission_paid: float
    fixed_costs: float
    profit: float
    roi: float


@dataclass
class ArbitrageCalculation:
    implied_sum_gross: float
    implied_sum_net: float
    margin_gross: float
    margin_net: float
    roi_gross: float
    roi_net: float
    requested_stake: float
    total_stake: float  # dopo i limiti
    stakes: list[float]
    stakes_rounded: list[float]
    total_stake_rounded: float
    min_total_stake: float
    max_total_stake: float | None
    stake_feasible: bool
    limited_by_max_stake: bool
    raised_to_min_stake: bool
    outcomes: list[OutcomeProfit] = field(default_factory=list)

    @property
    def min_profit(self) -> float:
        return min(o.profit for o in self.outcomes) if self.outcomes else float("nan")

    @property
    def max_profit(self) -> float:
        return max(o.profit for o in self.outcomes) if self.outcomes else float("nan")

    @property
    def min_roi(self) -> float:
        return self.min_profit / self.total_stake_rounded if self.total_stake_rounded > 0 else float("nan")

    @property
    def is_arbitrage(self) -> bool:
        return self.implied_sum_gross < 1.0


def calculate(
    legs: Sequence[LegInput],
    payoffs: Sequence[tuple[tuple[int, int], Sequence[Outcome]]] | None,
    total_stake: float,
) -> ArbitrageCalculation:
    """Calcolo completo.

    `payoffs`: per ogni risultato possibile, l'esito di ciascuna gamba. Se None si assume una
    partizione semplice (esattamente una gamba vince, le altre perdono).
    """
    if total_stake <= 0:
        raise InvalidQuote("capitale nominale deve essere > 0")
    gross = [leg.price for leg in legs]
    eff = [leg.effective for leg in legs]
    s_gross = implied_sum(gross)
    s_net = implied_sum(eff)
    weights = [(1.0 / e) / s_net for e in eff]

    min_total = max((leg.min_stake / w for leg, w in zip(legs, weights) if leg.min_stake), default=0.0)
    maxes = [leg.max_stake / w for leg, w in zip(legs, weights) if leg.max_stake is not None]
    max_total = min(maxes) if maxes else None
    feasible = max_total is None or min_total <= max_total + 1e-9

    total = total_stake
    limited = raised = False
    if max_total is not None and total > max_total:
        total, limited = max_total, True
    if total < min_total:
        total, raised = min_total, True

    stakes = [total * w for w in weights]
    rounded = [round_stake(st, leg.stake_step, leg.max_stake) for st, leg in zip(stakes, legs)]
    total_rounded = math.fsum(rounded)

    if payoffs is None:
        n = len(legs)
        from football_quant.markets.settlement import LOSS, WIN

        payoffs = [((i, -1), [WIN if j == i else LOSS for j in range(n)]) for i in range(n)]

    classes: dict[tuple[str, ...], OutcomeProfit] = {}
    for score, outs in payoffs:
        codes = tuple(o.code for o in outs)
        if codes in classes:
            continue
        gross_ret = math.fsum(st * o.unit_return(leg.price) for st, o, leg in zip(rounded, outs, legs))
        commission = math.fsum(
            st * o.win * (leg.price - 1.0) * leg.commission for st, o, leg in zip(rounded, outs, legs)
        )
        fixed = math.fsum(leg.fixed_cost for st, leg in zip(rounded, legs) if st > 0)
        profit = gross_ret - commission - fixed - total_rounded
        classes[codes] = OutcomeProfit(
            leg_codes=codes,
            sample_score=score,
            gross_return=gross_ret,
            commission_paid=commission,
            fixed_costs=fixed,
            profit=profit,
            roi=profit / total_rounded if total_rounded > 0 else float("nan"),
        )

    return ArbitrageCalculation(
        implied_sum_gross=s_gross,
        implied_sum_net=s_net,
        margin_gross=1.0 - s_gross,
        margin_net=1.0 - s_net,
        roi_gross=1.0 / s_gross - 1.0,
        roi_net=1.0 / s_net - 1.0,
        requested_stake=total_stake,
        total_stake=total,
        stakes=stakes,
        stakes_rounded=rounded,
        total_stake_rounded=total_rounded,
        min_total_stake=min_total,
        max_total_stake=max_total,
        stake_feasible=feasible,
        limited_by_max_stake=limited,
        raised_to_min_stake=raised,
        outcomes=sorted(classes.values(), key=lambda o: o.profit),
    )
