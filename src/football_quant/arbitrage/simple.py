"""Motore semplificato all-BACK (F1_PLAN §1.5, ARCHITECTURE §3.3.2, M3).

Si applica solo a: tre gambe BACK su H, D, A distinti; esiti solo WIN/LOSS; commissioni
WINNINGS_PER_BET o NONE, oppure NET_MARKET_WINNINGS con una sola gamba per gruppo. Fuori da queste
condizioni il motore **solleva un errore** (nessun risultato parziale). Il lato LAY è sempre rifiutato.

    o'_j = 1 + (o_j − 1)(1 − c_j)
    S = Σ 1/o_j,   S_net = Σ 1/o'_j
    s_j = T · (1/o'_j) / S_net
    t*_lordo = T (1/S − 1),   t*_netto = T (1/S_net − 1)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from football_quant.arbitrage.model import T_UNITS, Leg
from football_quant.core.enums import FeeBasis, Side
from football_quant.markets.scenarios import MAIN_SCENARIOS, Outcome, main_outcome

SUPPORTED_SIDE = Side.BACK  # unico lato ammesso (verificato dal test di architettura)


class SimpleEngineInputError(ValueError):
    """Input fuori dalle condizioni del motore semplificato (errore di programma)."""


@dataclass(frozen=True)
class SimpleSolution:
    s: Fraction
    s_net: Fraction
    t_gross: Fraction
    t_net: Fraction
    stakes: tuple[Fraction, ...]  # ordine delle gambe in ingresso
    effective_odds: tuple[Fraction, ...]


def check_applicable(legs: list[Leg]) -> None:
    if len(legs) != 3:
        raise SimpleEngineInputError("servono esattamente tre gambe")
    for leg in legs:
        if leg.side != SUPPORTED_SIDE:
            raise SimpleEngineInputError("il motore semplificato rifiuta ogni gamba LAY")
    if sorted(leg.selection for leg in legs) != sorted(["HOME", "DRAW", "AWAY"]):
        raise SimpleEngineInputError("le gambe devono coprire H, D, A distinti")
    for leg in legs:
        for w in MAIN_SCENARIOS:
            if leg.outcomes.get(w) != main_outcome(leg.selection, w):
                raise SimpleEngineInputError("ammessi solo esiti WIN/LOSS su Ω_main")
            if leg.outcomes.get(w) not in (Outcome.WIN, Outcome.LOSS):
                raise SimpleEngineInputError("esiti parziali non ammessi")
    groups = Counter(leg.group for leg in legs if leg.fee.basis == FeeBasis.NET_MARKET_WINNINGS)
    for leg in legs:
        if leg.fee.basis not in (FeeBasis.WINNINGS_PER_BET, FeeBasis.NONE, FeeBasis.NET_MARKET_WINNINGS):
            raise SimpleEngineInputError(f"base di commissione non ammessa: {leg.fee.basis}")
        if leg.fee.basis == FeeBasis.NET_MARKET_WINNINGS and groups[leg.group] > 1:
            raise SimpleEngineInputError("più gambe nello stesso gruppo NET_MARKET_WINNINGS")


def effective_odds(leg: Leg) -> Fraction:
    if leg.fee.basis == FeeBasis.NONE:
        return leg.odds
    return 1 + (leg.odds - 1) * (1 - leg.fee.rate)


def gross_sum(odds: list[Fraction]) -> Fraction:
    return sum((1 / o for o in odds), Fraction(0))


def solve_simple(legs: list[Leg], *, total: Fraction = T_UNITS) -> SimpleSolution:
    check_applicable(legs)
    eff = [effective_odds(leg) for leg in legs]
    s = gross_sum([leg.odds for leg in legs])
    s_net = gross_sum(eff)
    stakes = tuple(total * (1 / o) / s_net for o in eff)
    return SimpleSolution(s, s_net, total * (1 / s - 1), total * (1 / s_net - 1), stakes, tuple(eff))
