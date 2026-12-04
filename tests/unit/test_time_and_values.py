"""AC-F0-04 (tempo) e AC-F0-09 (stati del valore) — parte unitaria."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from football_quant.core.canonical import canonical_hash, canonical_json, from_canonical
from football_quant.core.decimal import canonical_decimal, to_decimal
from football_quant.core.enums import DataNature, TimePrecision, ValueStatus
from football_quant.core.time import FIXED_LEN, NaiveDatetimeError, end_of_utc_day, from_fixed, require_utc, to_fixed
from football_quant.providers.contract import SourceTime

aware = st.datetimes(min_value=datetime(1000, 1, 1), max_value=datetime(9999, 12, 30),
                     timezones=st.just(UTC))


def test_naive_datetime_rejected():
    with pytest.raises(NaiveDatetimeError):
        require_utc(datetime(2026, 1, 1, 12, 0))


def test_aware_datetime_normalized_to_utc():
    cet = timezone(timedelta(hours=1))
    assert require_utc(datetime(2026, 1, 1, 13, 0, tzinfo=cet)) == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


@given(aware, aware)
def test_fixed_format_order_equals_time_order(a, b):
    ta, tb = to_fixed(a), to_fixed(b)
    assert len(ta) == len(tb) == FIXED_LEN
    assert (ta < tb) == (a < b) and (ta == tb) == (a == b)
    assert from_fixed(ta) == a


def test_sqlite_millisecond_format_parsed():
    assert from_fixed("2026-12-04T10:00:00.123Z") == datetime(2026, 12, 4, 10, 0, 0, 123000, tzinfo=UTC)


def test_end_of_day():
    assert end_of_utc_day(datetime(2026, 12, 4, 23, 59, tzinfo=UTC)) == datetime(2026, 12, 5, tzinfo=UTC)


def test_source_time_requires_consistent_status():
    SourceTime(observed_at=None, observed_at_status=ValueStatus.MISSING, time_precision=TimePrecision.UNKNOWN)
    with pytest.raises(ValidationError):
        SourceTime(observed_at=None, observed_at_status=ValueStatus.PRESENT, time_precision=TimePrecision.EXACT)
    with pytest.raises(ValidationError):
        SourceTime(observed_at=datetime(2026, 1, 1, tzinfo=UTC), observed_at_status=ValueStatus.MISSING,
                   time_precision=TimePrecision.EXACT)
    with pytest.raises(ValidationError):  # naive
        SourceTime(observed_at=datetime(2026, 1, 1), observed_at_status=ValueStatus.PRESENT,
                   time_precision=TimePrecision.EXACT)


def test_value_status_categories_are_distinct():
    assert len({ValueStatus.PRESENT, ValueStatus.MISSING, ValueStatus.UNAVAILABLE, ValueStatus.NOT_APPLICABLE}) == 4
    # La natura ESTIMATED è una categoria della natura, non uno stato del valore.
    assert "ESTIMATED" not in {v.value for v in ValueStatus}
    assert "ESTIMATED" in {v.value for v in DataNature}


def test_decimal_rejects_float_and_canonicalizes():
    with pytest.raises(TypeError):
        to_decimal(2.1)
    assert canonical_decimal(Decimal("2.10")) == "2.1"
    assert canonical_decimal(Decimal("100")) == "100"
    assert canonical_decimal(Decimal("0.000")) == "0"


@given(st.decimals(allow_nan=False, allow_infinity=False, places=6, min_value=-10**9, max_value=10**9))
def test_canonical_decimal_roundtrip(d):
    assert Decimal(canonical_decimal(d)) == d


@given(st.floats(allow_nan=False, allow_infinity=False))
def test_canonical_json_float_is_exact(x):
    assert from_canonical(canonical_json({"x": x}))["x"] == x


def test_canonical_json_sorted_and_stable():
    a = {"b": Decimal("1.50"), "a": [1, "x"], "t": datetime(2026, 1, 1, tzinfo=UTC)}
    b = {"t": datetime(2026, 1, 1, tzinfo=UTC), "a": [1, "x"], "b": Decimal("1.5")}
    assert canonical_json(a) == canonical_json(b)
    assert canonical_hash(a) == canonical_hash(b)
    with pytest.raises(TypeError):
        canonical_json({"x": object()})
