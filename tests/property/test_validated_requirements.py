"""Matrice #40, AC-F1-28/29: ogni valutazione VALIDATED o SUSPICIOUS ha passo e minimo KNOWN su tutte le gambe
e K̂ ≤ T; nessuna valutazione con capitale oltre T. Verifica su tre semi dello scenario ricco, su database."""

from fractions import Fraction

import pytest
from sqlalchemy import select

from football_quant.db.models import ArbEvaluation, ArbLeg
from tests.f1_rich import build_rich


@pytest.mark.parametrize("seed", [3, 7, 11])
def test_validated_requirements(db, seed):
    build_rich(db, seed)
    with db.sf() as s:
        rows = list(s.scalars(select(ArbEvaluation)))
        good = [e for e in rows if e.arb_class in ("VALIDATED_ARB", "SUSPICIOUS_ARB")]
        assert good, "lo scenario deve produrre almeno una valutazione VALIDATED o SUSPICIOUS"
        for e in rows:
            assert e.total_stake_target == 100
            if e.capital_units is not None:
                assert Fraction(str(e.capital_units)) <= 100
        for e in good:
            legs = list(s.scalars(select(ArbLeg).where(ArbLeg.evaluation_id == e.id)))
            assert legs and all(leg.stake_step_status == "KNOWN" and leg.min_stake_status == "KNOWN" for leg in legs)
            assert e.net_positive is True and e.gross_positive is True
            assert all(st == "PASS" or (st == "WARN" and name in ("LIQUIDITY", "LIMIT", "OPERATIONAL"))
                       for name, (st, _d) in e.checks.items())
        unknown_legs = s.scalars(select(ArbLeg.evaluation_id).where(
            (ArbLeg.stake_step_status == "UNKNOWN") | (ArbLeg.min_stake_status == "UNKNOWN"))).all()
        assert unknown_legs, "lo scenario deve contenere gambe con passo o minimo UNKNOWN"
        assert not {e.id for e in good} & set(unknown_legs)
