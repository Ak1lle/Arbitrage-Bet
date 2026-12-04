from football_quant.core.enums import MarketType, Period
from football_quant.markets.covers import candidate_covers
from football_quant.markets.settlement import score_scenarios, settle
from football_quant.markets.spec import MarketSpec
from football_quant.simulation.world import SimWorld

X12 = MarketSpec(MarketType.MATCH_1X2)
DC = MarketSpec(MarketType.DOUBLE_CHANCE)


def test_market_needs_all_outcomes():
    assert candidate_covers({(X12, "HOME"), (X12, "AWAY")}) == []  # manca il pareggio: nessun insieme
    covers = candidate_covers({(X12, "HOME"), (X12, "DRAW"), (X12, "AWAY")})
    assert len(covers) == 1 and len(covers[0].legs) == 3


def test_double_chance_combined_only_with_complement_same_period():
    covers = candidate_covers({(DC, "HOME_DRAW"), (X12, "AWAY"), (MarketSpec(MarketType.MATCH_1X2, Period.FIRST_HALF), "HOME")})
    assert [c.kind for c in covers] == ["DC_1X2"]
    h1 = MarketSpec(MarketType.MATCH_1X2, Period.FIRST_HALF)
    assert candidate_covers({(DC, "HOME_DRAW"), (h1, "AWAY")}) == []


def test_exact_goals_partitions_and_correct_score_never_covered():
    eg = MarketSpec(MarketType.EXACT_GOALS)
    avail = {(eg, s) for s in ["0", "1", "2", "3", "4", "5+", "5", "6+"]}
    kinds = sorted(len(c.legs) for c in candidate_covers(avail))
    assert kinds == [6, 7]
    cs = MarketSpec(MarketType.CORRECT_SCORE)
    assert candidate_covers({(cs, f"{h}-{a}") for h in range(5) for a in range(5)}) == []


def test_every_generated_cover_is_complete_on_all_scores():
    """Ogni insieme generato dal catalogo completo copre tutti i risultati possibili."""
    from datetime import UTC, datetime

    from football_quant.simulation.providers import catalog

    world = SimWorld(1, datetime(2026, 12, 5, tzinfo=UTC), 2)
    avail = {(spec, sel) for spec, sels in catalog(world.matches[0], 6) for sel in sels}
    covers = candidate_covers(avail)
    assert len(covers) > 20
    for cover in covers:
        for h, a in score_scenarios():
            outs = [settle(leg.spec, leg.selection, h, a) for leg in cover.legs]
            assert any(o.win > 0 or o.refund > 0 for o in outs), (cover.key, h, a)
