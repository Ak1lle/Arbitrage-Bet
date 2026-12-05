"""P11 (AC-F1-04; matrice riga 21): per ogni input con net_positive = falso (o non noto) la classe non è
VALIDATED né SUSPICIOUS. Variante con vincolo CHECK nel database in tests/integration/test_arb_eval_check.py."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from football_quant.arbitrage.evaluate import classify, evaluate
from tests.f1_engine_helpers import FEE_EX5, bk, combo, qv

odds = st.integers(min_value=101, max_value=900).map(lambda v: f"{v / 100:.2f}")
steps = st.sampled_from(["0.01", "1", "5", None])
statuses = st.sampled_from(["PASS", "WARN", "FAIL", "UNKNOWN"])


@given(odds, odds, odds, steps, st.booleans())
def test_p11_engine(o1, ox, o2, step, exchange_fee):
    bks = [bk("SIM_A", step=step), bk("SIM_B", "EXCHANGE", fee_back=FEE_EX5 if exchange_fee else None,
                                       fee_lay=FEE_EX5), bk("SIM_C")]
    e = evaluate(combo([qv(1, "SIM_A", "HOME", "BACK", o1), qv(2, "SIM_B", "DRAW", "BACK", ox),
                        qv(3, "SIM_C", "AWAY", "BACK", o2)], bks))
    if e is not None and e.net_positive is not True:
        assert e.arb_class not in ("VALIDATED_ARB", "SUSPICIOUS_ARB")
    if e is not None and e.arb_class in ("VALIDATED_ARB", "SUSPICIOUS_ARB"):
        assert e.gross_positive and e.net_positive
        assert all(e.payload["checks"][c][0] == "PASS" for c in ("ROUNDING", "MIN_STAKE", "CAPITAL", "NET_PROFIT"))


@given(st.booleans(), st.sampled_from([True, False, None]), st.dictionaries(
    st.sampled_from(["SOLVER", "ROUNDING", "MIN_STAKE", "LIMIT", "NET_PROFIT"]), statuses), st.booleans())
def test_p11_table(gross, net, checks, flagged):
    cls = classify(open_instance=False, expired_reason=None, gross_positive=gross, net_positive=net,
                   checks={k: (v, "") for k, v in checks.items()}, flags=["X"] if flagged else [])
    if cls and cls[0] in ("VALIDATED_ARB", "SUSPICIOUS_ARB"):
        assert gross and net is True
