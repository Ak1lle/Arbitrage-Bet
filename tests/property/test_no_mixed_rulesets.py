"""Matrice #18 (property), AC-F1-03: il pool non combina mai ruleset completi e diversi; ogni combinazione con
ruleset tutti completi ha ruleset identici. Ruleset ignoti o incompleti restano (⇒ RULESET UNKNOWN)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from football_quant.arbitrage.pool import combinations
from football_quant.markets.rulesets import Ruleset, identical
from tests.f1_engine_helpers import SIM_RULESET, bk, qv

VARIANTS = [SIM_RULESET, {**SIM_RULESET, "postponement_deadline_hours": 72}, {**SIM_RULESET, "push_rule": "VOID"},
            {**SIM_RULESET, "code": "ALTRO"}, {**SIM_RULESET, "abandonment_rule": None}, None]


@settings(max_examples=200, deadline=None)
@given(st.lists(st.integers(0, len(VARIANTS) - 1), min_size=6, max_size=6),
       st.lists(st.integers(180, 450), min_size=9, max_size=9))
def test_no_mixed_complete_rulesets(choice, odds):
    codes = [f"SIM_{i}" for i in range(6)]
    configs = {c: bk(c, ruleset=VARIANTS[v]) for c, v in zip(codes, choice, strict=True)}
    quotes, uid = [], 0
    for j, sel in enumerate(("HOME", "DRAW", "AWAY")):
        for k in range(3):
            uid += 1
            c = codes[(j * 2 + k) % 6]
            o = odds[j * 3 + k]
            quotes.append(qv(uid, c, sel, "BACK", f"{o // 100}.{o % 100:02d}"))
    for comb in combinations(quotes, configs, 3):
        rs = [configs[q.bookmaker].ruleset for q in comb.legs]
        complete = [Ruleset.from_dict(r) for r in rs if r is not None and Ruleset.from_dict(r).complete]
        assert all(identical(complete[0], r) for r in complete[1:])


@settings(max_examples=300, deadline=None)
@given(st.lists(st.integers(0, len(VARIANTS) - 1), min_size=8, max_size=8),
       st.lists(st.integers(180, 450), min_size=24, max_size=24))
def test_no_mixed_complete_rulesets_with_lay_per_ruleset_pools(choice, odds):
    """K_top per ruleset (ADR-033), con exchange BACK/LAY: ogni combinazione S-A e S-B ha al più un ruleset
    completo; le combinazioni sono uniche; nessuna combinazione usa due ruleset completi diversi."""
    from tests.f1_engine_helpers import FEE_EX5
    codes = [f"SIM_{i}" for i in range(6)] + ["SIM_X1", "SIM_X2"]
    configs = {c: (bk(c, "EXCHANGE", fee_back=FEE_EX5, fee_lay=FEE_EX5, ruleset=VARIANTS[v]) if "X" in c
                   else bk(c, ruleset=VARIANTS[v])) for c, v in zip(codes, choice, strict=True)}
    quotes, uid = [], 0
    for j, sel in enumerate(("HOME", "DRAW", "AWAY")):
        for k, c in enumerate(codes):
            uid += 1
            o = odds[(j * 8 + k) % 24]
            quotes.append(qv(uid, c, sel, "BACK", f"{o // 100}.{o % 100:02d}"))
            if "X" in c:
                uid += 1
                quotes.append(qv(uid, c, sel, "LAY", f"{(o + 3) // 100}.{(o + 3) % 100:02d}"))
    combos = combinations(quotes, configs, 3)
    keys = [tuple(q.fact_uid for q in c.legs) for c in combos]
    assert len(keys) == len(set(keys))
    for comb in combos:
        rs = [configs[q.bookmaker].ruleset for q in comb.legs]
        complete = {Ruleset.from_dict(r).canonical() for r in rs if r is not None and Ruleset.from_dict(r).complete}
        assert len(complete) <= 1
