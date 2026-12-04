"""AC-F0-04 / AC-F0-09: utilizzabilità di un fatto al momento della decisione (ADR-020)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from football_quant.core.enums import AvailabilityBasis, QualityFlag, TimePrecision
from football_quant.repository.pit import UsabilityPolicy, decision_blockers

POLICY = UsabilityPolicy(day_publication_lag_s=6 * 3600)
D = datetime(2026, 12, 4, tzinfo=UTC)


def fact(**kw):
    base = dict(available_at=D, observed_at=D, quality_flags=[], time_precision=TimePrecision.EXACT,
                availability_basis=AvailabilityBasis.RECORDED)
    base.update(kw)
    return SimpleNamespace(**base)


def test_exact_fact_usable():
    assert decision_blockers(fact(), D + timedelta(seconds=1), POLICY) == []


def test_day_precision_only_after_end_of_day_plus_lag():
    f = fact(time_precision=TimePrecision.DAY, observed_at=D + timedelta(hours=15))
    assert "DAY_PRECISION_NOT_YET_USABLE" in decision_blockers(f, D + timedelta(hours=23), POLICY)
    assert "DAY_PRECISION_NOT_YET_USABLE" in decision_blockers(f, D + timedelta(days=1, hours=5), POLICY)
    assert decision_blockers(f, D + timedelta(days=1, hours=6), POLICY) == []


def test_clock_skew_unknown_precision_assumed_and_future_block():
    assert decision_blockers(fact(quality_flags=[QualityFlag.CLOCK_SKEW]), D, POLICY) == ["CLOCK_SKEW"]
    assert decision_blockers(fact(time_precision=TimePrecision.UNKNOWN), D, POLICY) == ["TIME_PRECISION_UNKNOWN"]
    assert decision_blockers(fact(availability_basis=AvailabilityBasis.ASSUMED), D, POLICY) == [
        "ASSUMED_AVAILABILITY_NOT_ALLOWED"]
    assert decision_blockers(fact(availability_basis=AvailabilityBasis.ASSUMED), D,
                             UsabilityPolicy(0, allow_assumed_availability=True)) == []
    assert decision_blockers(fact(available_at=D + timedelta(seconds=1)), D, POLICY) == ["NOT_YET_AVAILABLE"]
