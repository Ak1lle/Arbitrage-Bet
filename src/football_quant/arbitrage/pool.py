"""Pool delle quote e combinazioni candidate (F1_PLAN M9, M15). Funzioni pure, nessun database.

Esclusione a monte (prima di formare le combinazioni):
- bookmaker con ruolo diverso da PLAYABLE o disponibilità UNAVAILABLE;
- bookmaker o quota di natura diversa da SIMULATED (F1);
- evento non pre-partita (le istanze aperte sono rivalutate a parte);
- combinazioni con ruleset **completi e diversi** (provabilmente non identici). Un ruleset assente o
  incompleto non è escluso qui: la combinazione è valutata e riceve RULESET = UNKNOWN (mai VALIDATED).

Le quote sospese, obsolete o non allineate restano nel pool (diventano CHECK_FAILED o EXPIRED).

Selezione dichiarata, **per ruleset** (ADR-033, approvato il 2026-12-05; prima: K_top sull'intero pool):
- un pool distinto per ogni ruleset completo R presente nell'evento, formato dalle quote con ruleset R e
  dalle quote con ruleset assente o incompleto (che non sono escluse a monte e producono RULESET = UNKNOWN);
- se nessun ruleset è completo, un solo pool con tutte le quote;
- in ogni pool, per (selezione, lato), le migliori `K_top` quote per quota effettiva (BACK: la più alta;
  LAY: la più bassa), pareggi risolti da (codice bookmaker, fact_uid);
- combinazioni S-A e S-B formate solo all'interno di un pool, quindi mai tra ruleset completi diversi;
- una combinazione presente in più pool (solo gambe con ruleset assente/incompleto) è tenuta una volta,
  dal primo pool in ordine canonico. Il numero di quote escluse è quello del pool che l'ha prodotta.
La quota effettiva serve solo all'ordinamento: payoff e profitti usano quota nominale e fee schedule.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from football_quant.arbitrage.exact import to_fraction
from football_quant.arbitrage.inputs import BookmakerConfig, QuoteView
from football_quant.core.enums import (
    BookmakerKind,
    BookmakerNature,
    BookmakerRole,
    DataNature,
    FeeBasis,
    OperationalAvailability,
    Side,
)
from football_quant.fees.schedule import FeeSpec
from football_quant.markets.rulesets import Ruleset
from football_quant.markets.spec import SELECTIONS_1X2, selection_rank


def leg_eligible(cfg: BookmakerConfig | None, q: QuoteView) -> bool:
    return (cfg is not None and cfg.role == BookmakerRole.PLAYABLE
            and cfg.operational != OperationalAvailability.UNAVAILABLE
            and cfg.nature == BookmakerNature.SIMULATED and q.data_nature == DataNature.SIMULATED
            and (q.side == Side.BACK or cfg.kind == BookmakerKind.EXCHANGE))


def _fee(cfg: BookmakerConfig, side: str) -> FeeSpec | None:
    d = cfg.fees.get(side)
    if d is None:
        return None
    spec = FeeSpec.from_values(d.get("basis"), d.get("rate"), d.get("stake_fee_on_void"), d.get("min_fee"),
                               d.get("code", ""))
    return spec if spec.complete else None


def effective_price(q: QuoteView, cfg: BookmakerConfig) -> Fraction:
    """Quota effettiva per l'ordinamento. Commissione sconosciuta o non sulla vincita ⇒ quota nominale.

    BACK: o' = 1 + (o − 1)(1 − c). LAY: prezzo equivalente 1 + (o − 1)/(1 − c) (c < 1): più basso è migliore.
    """
    o = to_fraction(q.odds)
    fee = _fee(cfg, q.side)
    if fee is None or fee.basis not in (FeeBasis.WINNINGS_PER_BET, FeeBasis.NET_MARKET_WINNINGS) or fee.rate == 0:
        return o
    if q.side == Side.BACK:
        return 1 + (o - 1) * (1 - fee.rate)
    return o if fee.rate >= 1 else 1 + (o - 1) / (1 - fee.rate)


@dataclass(frozen=True)
class TopQuotes:
    chosen: tuple[QuoteView, ...]
    excluded: int


def top_k(quotes: Iterable[QuoteView], configs: dict[str, BookmakerConfig], side: str, k: int) -> TopQuotes:
    qs = list(quotes)
    sign = -1 if side == Side.BACK else 1
    qs.sort(key=lambda q: (sign * effective_price(q, configs[q.bookmaker]), q.bookmaker, q.fact_uid))
    return TopQuotes(tuple(qs[:k]), max(0, len(qs) - k))


def canonical_legs(legs: Iterable[QuoteView]) -> tuple[QuoteView, ...]:
    return tuple(sorted(legs, key=lambda q: (selection_rank(q.selection), q.side, q.bookmaker, q.fact_uid)))


def _ruleset_key(cfg: BookmakerConfig) -> str | None:
    if cfg.ruleset is None:
        return None
    r = Ruleset.from_dict(cfg.ruleset)
    return r.canonical() if r.complete else None


def rulesets_compatible(legs: Iterable[QuoteView], configs: dict[str, BookmakerConfig]) -> bool:
    keys = {k for k in (_ruleset_key(configs[q.bookmaker]) for q in legs) if k is not None}
    return len(keys) <= 1


@dataclass(frozen=True)
class Combination:
    legs: tuple[QuoteView, ...]  # ordine canonico
    excluded_by_k_top: int


def ruleset_pools(pool: list[QuoteView], configs: dict[str, BookmakerConfig]) -> list[tuple[str | None, list[QuoteView]]]:
    """Pool per ruleset completo (chiave canonica ordinata); le quote senza ruleset completo entrano in ognuno."""
    keyed = [(_ruleset_key(configs[q.bookmaker]), q) for q in pool]
    keys = sorted({key for key, _ in keyed if key is not None})
    if not keys:
        return [(None, list(pool))]
    return [(r, [q for key, q in keyed if key in (r, None)]) for r in keys]


def _pool_combinations(pool: list[QuoteView], configs: dict[str, BookmakerConfig], k: int) -> list[Combination]:
    tops: dict[tuple[str, str], TopQuotes] = {}
    for sel in SELECTIONS_1X2:
        for side in (Side.BACK, Side.LAY):
            tops[(sel, side)] = top_k((q for q in pool if q.selection == sel and q.side == side), configs, side, k)
    out: list[Combination] = []
    # S-A: tre BACK su H, D, A
    sa_excluded = sum(tops[(s, Side.BACK)].excluded for s in SELECTIONS_1X2)
    for legs in product(*(tops[(s, Side.BACK)].chosen for s in SELECTIONS_1X2)):
        if rulesets_compatible(legs, configs):
            out.append(Combination(canonical_legs(legs), sa_excluded))
    # S-B: BACK + LAY sulla stessa selezione (LAY solo da exchange)
    for sel in SELECTIONS_1X2:
        excl = tops[(sel, Side.BACK)].excluded + tops[(sel, Side.LAY)].excluded
        for b, lay in product(tops[(sel, Side.BACK)].chosen, tops[(sel, Side.LAY)].chosen):
            if rulesets_compatible((b, lay), configs):
                out.append(Combination(canonical_legs((b, lay)), excl))
    return out


def combinations(quotes: list[QuoteView], configs: dict[str, BookmakerConfig], k: int) -> list[Combination]:
    """Combinazioni S-A e S-B di un evento (mercato 1X2, periodo fissato), K_top per ruleset, ordine deterministico."""
    eligible = [q for q in quotes if leg_eligible(configs.get(q.bookmaker), q)]
    out: list[Combination] = []
    seen: set[tuple[int, ...]] = set()
    for _, pool in ruleset_pools(eligible, configs):
        for c in _pool_combinations(pool, configs, k):
            key = tuple(q.fact_uid for q in c.legs)
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out
