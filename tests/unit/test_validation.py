from datetime import timedelta

import pytest

from football_quant.arbitrage.detector import detect
from football_quant.arbitrage.models import Opportunity
from football_quant.arbitrage.validation import validate
from football_quant.core.enums import CheckStatus, DataNature, EventPhase, MarketType, OpportunityStatus, QuoteStatus
from football_quant.markets.covers import CoverLeg, CoverSet
from football_quant.markets.spec import MarketSpec
from tests.conftest import NOW, OU25, X12, make_event, quote


def checks(opp):
    return {c.name: c.status for c in opp.checks}


def run(quotes, settings, event=None, lookup=None):
    ev = event or make_event()
    opps = detect(ev, quotes, NOW, settings)
    for o in opps:
        validate(o, NOW, settings, lookup)
    return opps


def two_way(**kw):
    a = kw.pop("a", {})
    b = kw.pop("b", {})
    return [quote(OU25, "OVER", kw.get("p1", 2.10), "B1", **a), quote(OU25, "UNDER", kw.get("p2", 2.05), "B2", **b)]


def test_fresh_two_way_arbitrage_is_verified(settings):
    [opp] = run(two_way(), settings)
    assert opp.status is OpportunityStatus.VERIFIED
    assert opp.calc.implied_sum_gross < 1
    assert opp.quality_score > 80


def test_three_way_arbitrage(settings):
    q = [quote(X12, "HOME", 2.9, "B1"), quote(X12, "DRAW", 3.5, "B2"), quote(X12, "AWAY", 3.0, "B3")]
    [opp] = run(q, settings)
    assert opp.status is OpportunityStatus.VERIFIED and len(opp.legs) == 3


def test_no_opportunity_when_sum_not_below_one(settings):
    assert run(two_way(p1=1.95, p2=1.95), settings) == []


def test_missing_outcome_is_never_invented(settings):
    q = [quote(X12, "HOME", 4.0, "B1"), quote(X12, "AWAY", 4.0, "B2")]  # nessuna quota per il pareggio
    assert run(q, settings) == []


def test_stale_quote_fails_freshness(settings):
    [opp] = run(two_way(a={"age_s": 600}), settings)
    assert checks(opp)["QUOTES_FRESH"] is CheckStatus.FAIL
    assert opp.status is OpportunityStatus.UNVERIFIED


def test_live_uses_stricter_freshness(settings):
    ev = make_event(EventPhase.LIVE, kickoff=NOW - timedelta(minutes=30))
    [opp] = run(two_way(a={"age_s": 30}, b={"age_s": 30}), settings, ev)
    assert checks(opp)["QUOTES_FRESH"] is CheckStatus.FAIL


def test_detector_prefers_fresh_quote_over_better_stale_one(settings):
    q = two_way() + [quote(OU25, "OVER", 2.50, "B9", age_s=900)]
    [opp] = run(q, settings)
    assert opp.legs[0].bookmaker_code == "B1"
    assert opp.status is OpportunityStatus.VERIFIED


def test_misaligned_quotes(settings):
    [opp] = run(two_way(a={"age_s": 1}, b={"age_s": 110}), settings)
    assert checks(opp)["QUOTES_ALIGNED"] is CheckStatus.FAIL


def test_incompatible_bookmaker_rules(settings):
    [opp] = run(two_way(b={"profile": "ABANDON_ALL_STAND"}), settings)
    assert checks(opp)["RULES_COMPATIBLE"] is CheckStatus.FAIL


def test_incompatible_markets_are_rejected(settings):
    """Gamba di una linea diversa forzata nell'insieme: SAME_MARKET deve fallire."""
    ou225 = MarketSpec(MarketType.TOTALS, line=2.25)
    legs = [quote(OU25, "OVER", 2.10, "B1"), quote(ou225, "UNDER", 2.05, "B2")]
    cover = CoverSet("SINGLE_MARKET", (CoverLeg(OU25, "OVER"), CoverLeg(OU25, "UNDER")))
    from football_quant.arbitrage.detector import calculate_for

    opp = Opportunity(make_event(), cover, legs, EventPhase.PRE_MATCH, NOW, calculate_for(cover, legs, 100))
    validate(opp, NOW, settings)
    assert checks(opp)["SAME_MARKET"] is CheckStatus.FAIL


def test_incomplete_outcomes_detected_by_scenarios(settings):
    cs = MarketSpec(MarketType.CORRECT_SCORE)
    cover = CoverSet("SINGLE_MARKET", tuple(CoverLeg(cs, s) for s in ("0-0", "1-0", "0-1")))
    legs = [quote(cs, s, 9.0, f"B{i}") for i, s in enumerate(("0-0", "1-0", "0-1"))]
    from football_quant.arbitrage.detector import calculate_for

    opp = Opportunity(make_event(), cover, legs, EventPhase.PRE_MATCH, NOW, calculate_for(cover, legs, 100))
    validate(opp, NOW, settings)
    assert checks(opp)["OUTCOMES_COMPLETE"] is CheckStatus.FAIL


def test_suspended_or_dropped_quote_fails_availability(settings):
    q = two_way()
    current = {x.board_key: x for x in q}
    from dataclasses import replace

    current[q[1].board_key] = replace(q[1], status=QuoteStatus.SUSPENDED)
    [opp] = run(q, settings, lookup=current.get)
    assert checks(opp)["AVAILABILITY"] is CheckStatus.FAIL
    current[q[1].board_key] = replace(q[1], price=1.80)
    [opp] = run(q, settings, lookup=current.get)
    assert "scesa" in [c for c in opp.checks if c.name == "AVAILABILITY"][0].detail


def test_suspended_quotes_are_not_used(settings):
    assert run(two_way(b={"status": QuoteStatus.SUSPENDED}), settings) == []


def test_unknown_limits_are_warning_not_invented(settings):
    [opp] = run(two_way(a={"max_stake": None}), settings)
    assert checks(opp)["STAKE_LIMITS"] is CheckStatus.WARN
    assert opp.status is OpportunityStatus.VERIFIED


def test_infeasible_limits_fail(settings):
    [opp] = run(two_way(a={"min_stake": 500, "max_stake": 1000}, b={"max_stake": 5}), settings)
    assert checks(opp)["STAKE_LIMITS"] is CheckStatus.FAIL


def test_commission_and_rounding_can_fail_net_profit(settings):
    [opp] = run(two_way(p1=2.03, p2=2.0, b={"commission": 0.05}), settings)
    assert opp.calc.is_arbitrage
    assert checks(opp)["NET_PROFIT"] is CheckStatus.FAIL


def test_suspicious_margin_flagged(settings):
    [opp] = run(two_way(p1=3.5, p2=2.05), settings)
    assert checks(opp)["PLAUSIBILITY"] is CheckStatus.FAIL


def test_mixed_real_and_simulated_rejected(settings):
    [opp] = run(two_way(b={"nature": DataNature.REAL}), settings)
    assert checks(opp)["DATA_NATURE"] is CheckStatus.FAIL


def test_low_entity_confidence_rejected(settings):
    [opp] = run(two_way(), settings, make_event(conf=0.85))
    assert checks(opp)["SAME_EVENT"] is CheckStatus.FAIL


def test_prematch_after_kickoff_rejected(settings):
    [opp] = run(two_way(), settings, make_event(kickoff=NOW - timedelta(minutes=1)))
    assert checks(opp)["EVENT_STATE"] is CheckStatus.FAIL


def test_missing_timestamp_is_essential(settings):
    from dataclasses import replace

    q = two_way()
    q[0] = replace(q[0], source_updated_at=None)
    [opp] = run(q, settings)
    assert checks(opp)["DATA_COMPLETE"] is CheckStatus.FAIL


def test_asian_quarter_line_profit_per_outcome(settings):
    ah = MarketSpec(MarketType.ASIAN_HANDICAP, line=-0.25)
    [opp] = run([quote(ah, "HOME", 2.12, "B1"), quote(ah, "AWAY", 2.04, "B2")], settings)
    codes = {o.leg_codes for o in opp.calc.outcomes}
    assert ("HL", "HW") in codes  # pareggio: mezza perdita / mezza vincita
    assert all(o.profit > -0.02 for o in opp.calc.outcomes)
    draw = [o for o in opp.calc.outcomes if o.leg_codes == ("HL", "HW")][0]
    assert draw.profit < max(o.profit for o in opp.calc.outcomes)  # profitto ridotto sul pareggio


def test_single_bookmaker_arbitrage_warns(settings):
    [opp] = run([quote(OU25, "OVER", 2.10, "B1"), quote(OU25, "UNDER", 2.05, "B1")], settings)
    assert checks(opp)["SINGLE_BOOKMAKER"] is CheckStatus.WARN


@pytest.mark.parametrize("phase", [EventPhase.FINISHED, EventPhase.POSTPONED])
def test_finished_events_not_scanned(settings, phase):
    assert run(two_way(), settings, make_event(phase)) == []
