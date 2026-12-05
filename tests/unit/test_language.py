"""Linguaggio (AC-F1-09, M13; matrice riga 30): "teorico", contesto di simulazione e rischi residui
sempre presenti; nessun termine vietato nei testi prodotti (esclusa la dicitura obbligatoria)."""

from __future__ import annotations

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.text import RESIDUAL_RISKS, SIMULATION_NOTICE, forbidden_terms
from tests.f1_engine_helpers import bk, e1_input


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def test_forbidden_terms_detected():
    assert forbidden_terms("profitto garantito") and forbidden_terms("Opportunità sicura")
    assert forbidden_terms("è certo") and forbidden_terms("arbitraggio verificato") and forbidden_terms("quote reali")
    assert not forbidden_terms(SIMULATION_NOTICE)
    assert not forbidden_terms("certificato primale-duale")


def test_every_output_is_clean_and_labelled():
    cases = [e1_input(), e1_input(bookmakers=[bk("SIM_A", step=None), bk("SIM_B"), bk("SIM_C")]),
             e1_input(bookmakers=[bk("SIM_A", fee_back=None), bk("SIM_B"), bk("SIM_C")]),
             e1_input(bookmakers=[bk("SIM_A", role="REFERENCE"), bk("SIM_B"), bk("SIM_C", license_status="NONE")])]
    for inp in cases:
        e = evaluate(inp)
        p = e.payload
        assert p["label"] == "teorico" and p["notice"] == SIMULATION_NOTICE
        assert p["residual_risks"] == list(RESIDUAL_RISKS) and p["context"] == "SIMULATION"
        assert p["real_world_eligible"] is False
        for text in _strings(p):
            assert not forbidden_terms(text), text
    assert any("licenza non implica" in r for r in RESIDUAL_RISKS)
