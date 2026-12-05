"""P5 (AC-F1-15; matrice riga 19): Ω_main(1X2) è una partizione dei punteggi 0..20 × 0..20; esito non
definito in uno scenario ⇒ COVERAGE = UNKNOWN e mai VALIDATED; scenario irregolare con profitto < 0 ⇒ FAIL."""

from __future__ import annotations

from football_quant.arbitrage.evaluate import evaluate
from football_quant.markets.scenarios import MAIN_SCENARIOS, main_outcome, scenario_of_score
from tests.f1_engine_helpers import SIM_RULESET, bk, e1_input


def test_main_scenarios_partition_scores():
    for h in range(21):
        for a in range(21):
            hits = [w for w in MAIN_SCENARIOS if scenario_of_score(h, a) == w]
            assert len(hits) == 1
            winners = [s for s in ("HOME", "DRAW", "AWAY") if main_outcome(s, hits[0]) == "WIN"]
            assert len(winners) == 1


def test_undefined_outcome_means_coverage_unknown():
    rs = dict(SIM_RULESET, abandonment_rule=None)  # regola di abbandono mancante
    e = evaluate(e1_input(bookmakers=[bk(c, step="1", min_stake="1", ruleset=rs) for c in ("SIM_A", "SIM_B", "SIM_C")]))
    assert e.payload["checks"]["COVERAGE"][0] == "UNKNOWN" and e.payload["checks"]["RULESET"][0] == "UNKNOWN"
    assert e.arb_class == "THEORETICAL_ARB"


def test_irregular_negative_profit_fails():
    stake_fee = {"code": "STK", "basis": "STAKE", "rate": "0.001", "stake_fee_on_void": "CHARGED", "min_fee": "0"}
    bks = [bk("SIM_A", step="1", min_stake="1", fee_back=stake_fee), bk("SIM_B", step="1", min_stake="1"),
           bk("SIM_C", step="1", min_stake="1")]
    e = evaluate(e1_input(bookmakers=bks))
    assert e.payload["checks"]["IRREGULAR"][0] == "FAIL"  # rinvio ⇒ VOID con commissione addebitata ⇒ N < 0
    assert e.arb_class == "THEORETICAL_ARB" and e.class_reason == "CHECK_FAILED"
