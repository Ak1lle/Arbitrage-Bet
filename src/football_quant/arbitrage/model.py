"""Gamba, payoff e profitto esatto per scenario (F1_PLAN §1.2–1.4, §1.10).

Tutte le grandezze sono `Fraction`; nessun float. Funzioni pure, usate sia dal solutore (coefficienti)
sia dal ricalcolo esatto sulle puntate arrotondate.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from football_quant.arbitrage.exact import to_fraction
from football_quant.core.enums import FeeBasis, Side, StakeFeeOnVoid
from football_quant.fees.schedule import FeeSpec
from football_quant.markets.scenarios import Outcome

ZERO = Fraction(0)
HALF = Fraction(1, 2)
#: Capitale impegnato di riferimento, unità teoriche (ADR-029): massimo, mai modificato.
T_UNITS = Fraction(100)


@dataclass(frozen=True)
class Leg:
    """Gamba nel motore. `outcomes[ω]` = esito della selezione nello scenario (None = non definito)."""

    selection: str
    side: str
    odds: Fraction
    bookmaker: str
    fact_uid: int
    fee: FeeSpec
    group: str | None  # gruppo NET_MARKET_WINNINGS: (exchange, evento, mercato, periodo)
    outcomes: dict[str, Outcome | None]

    def __post_init__(self) -> None:
        if not isinstance(self.odds, Fraction):
            object.__setattr__(self, "odds", to_fraction(self.odds))
        if self.odds <= 1:
            raise ValueError(f"quota non valida: {self.odds}")
        Side(self.side)

    @property
    def k(self) -> Fraction:
        """Coefficiente di capitale: 1 per BACK, o − 1 per LAY (liability per unità di puntata)."""
        return Fraction(1) if self.side == Side.BACK else self.odds - 1

    def sort_key(self) -> tuple:
        from football_quant.markets.spec import SELECTION_ORDER
        return (SELECTION_ORDER.get(self.selection, len(SELECTION_ORDER)), self.selection, self.side,
                self.bookmaker, self.fact_uid)


def payoff_coef(leg: Leg, outcome: Outcome) -> Fraction:
    """b_j(ω): payoff per unità di puntata (tabella §1.3)."""
    w = leg.odds - 1
    if leg.side == Side.BACK:
        table = {Outcome.WIN: w, Outcome.LOSS: Fraction(-1), Outcome.VOID: ZERO,
                 Outcome.HALF_WIN: w * HALF, Outcome.HALF_LOSS: -HALF}
    else:
        table = {Outcome.WIN: -w, Outcome.LOSS: Fraction(1), Outcome.VOID: ZERO,
                 Outcome.HALF_WIN: -w * HALF, Outcome.HALF_LOSS: HALF}
    return table[outcome]


def op_fee_coef(leg: Leg, outcome: Outcome) -> Fraction:
    """Coefficiente lineare di φ_j(ω) per unità di puntata (tabella §1.4); 0 per NET_MARKET e NONE."""
    f = leg.fee
    if f.basis == FeeBasis.WINNINGS_PER_BET:
        return f.rate * max(ZERO, payoff_coef(leg, outcome))
    if f.basis == FeeBasis.STAKE:
        if outcome == Outcome.VOID and f.stake_fee_on_void == StakeFeeOnVoid.REFUNDED:
            return ZERO
        return f.rate
    return ZERO


def net_coef(leg: Leg, outcome: Outcome) -> Fraction:
    """a_j(ω) = b_j(ω) − coefficiente di φ_j(ω)."""
    return payoff_coef(leg, outcome) - op_fee_coef(leg, outcome)


@dataclass(frozen=True)
class ScenarioProfit:
    scenario: str
    kind: str  # MAIN / IRREGULAR
    gross: Fraction  # G(ω)
    fee_op: Fraction  # F_op(ω)
    fee_mkt: Fraction  # F_mkt(ω)
    net: Fraction  # N(ω)
    min_fee_applied: bool = False


def capital(legs: list[Leg], stakes: list[Fraction]) -> Fraction:
    """K = Σ_BACK s_j + Σ_LAY s_j (o_j − 1), esatto."""
    return sum((leg.k * s for leg, s in zip(legs, stakes, strict=True)), ZERO)


def liabilities(legs: list[Leg], stakes: list[Fraction]) -> list[Fraction | None]:
    return [s * (leg.odds - 1) if leg.side == Side.LAY else None for leg, s in zip(legs, stakes, strict=True)]


def scenario_profits(legs: list[Leg], stakes: list[Fraction], scenarios: list[tuple[str, str]],
                     fixed_costs: dict[str, Fraction] | None = None, *, with_fees: bool = True,
                     apply_min_fee: bool = True) -> list[ScenarioProfit]:
    """Ricalcolo esatto di G, F_op, F_mkt, N per scenario. Richiede esiti definiti."""
    out = []
    for scen, kind in scenarios:
        gross = fee_op = ZERO
        groups: dict[str, list] = {}
        min_fee_hit = False
        for leg, s in zip(legs, stakes, strict=True):
            o = leg.outcomes[scen]
            if o is None:
                raise ValueError(f"esito non definito per {leg.selection} in {scen}")
            pi = payoff_coef(leg, o) * s
            gross += pi
            if not with_fees:
                continue
            f = leg.fee
            if f.basis in (FeeBasis.WINNINGS_PER_BET, FeeBasis.STAKE):
                phi = op_fee_coef(leg, o) * s
                if apply_min_fee and f.min_fee and phi > 0 and phi < f.min_fee:
                    phi, min_fee_hit = f.min_fee, True
                fee_op += phi
            elif f.basis == FeeBasis.NET_MARKET_WINNINGS:
                g = groups.setdefault(leg.group, [f.rate, ZERO, f.min_fee])
                g[1] += pi
        fee_mkt = ZERO
        for rate, total, min_fee in groups.values():
            fee = rate * max(ZERO, total)
            if apply_min_fee and min_fee and fee > 0 and fee < min_fee:
                fee, min_fee_hit = min_fee, True
            fee_mkt += fee
        cost = (fixed_costs or {}).get(scen, ZERO)
        out.append(ScenarioProfit(scen, kind, gross, fee_op, fee_mkt, gross - fee_op - fee_mkt - cost, min_fee_hit))
    return out
