"""AC-F0-13: contratto dei provider e approvazione delle fonti."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from football_quant.core.enums import ApprovalStatus, DataNature, ProviderStatus, SourceKind
from football_quant.db.models import Source
from football_quant.ingestion.reference import seed_reference, seed_simulated_sources
from football_quant.providers.contract import Provider, ProviderBatch
from football_quant.providers.registry import ProviderNotApprovedError, ProviderRegistry
from football_quant.providers.simulated import SimFixturesProvider, SimOddsProvider, SimWorld
from tests.conftest import T0

WORLD = SimWorld.build(42, T0)
PROVIDERS = [SimFixturesProvider(WORLD), SimOddsProvider(WORLD)]


@pytest.mark.parametrize("provider", PROVIDERS, ids=lambda p: p.code)
class TestContractKit:
    """Kit di conformità: ogni provider (oggi solo simulati) deve superarlo."""

    def test_batch_is_valid_and_utc(self, provider):
        b = provider.fetch(T0)
        assert isinstance(b, ProviderBatch) and b.usable
        assert b.fetched_at == T0 and b.fetched_at.utcoffset() == timedelta(0)
        for dto in (*b.events, *b.quotes, *b.results):
            assert dto.data_nature == provider.data_nature
            if dto.time.observed_at is not None:
                assert dto.time.observed_at.utcoffset() == timedelta(0)

    def test_deterministic_and_fingerprinted(self, provider):
        a, b = provider.fetch(T0), provider.fetch(T0)
        assert a.request_fingerprint == b.request_fingerprint and a.response_hash == b.response_hash
        assert provider.fetch(T0 + timedelta(minutes=5)).request_fingerprint != a.request_fingerprint

    def test_simulated_declares_simulation(self, provider):
        assert provider.kind == SourceKind.SIMULATED and provider.data_nature == DataNature.SIMULATED
        assert provider.fetch(T0).simulation is not None

    def test_naive_time_rejected(self, provider):
        with pytest.raises(Exception):  # noqa: B017 - NaiveDatetimeError o ValidationError
            provider.fetch(datetime(2026, 12, 4, 10, 0))


def test_unavailable_batch_cannot_carry_data():
    good = PROVIDERS[1].fetch(T0)
    with pytest.raises(ValidationError):
        ProviderBatch(status=ProviderStatus.DOWN, fetched_at=T0, request_fingerprint="x", quotes=good.quotes[:1])


def test_registry_rejects_nature_mismatch():
    class Liar(Provider):
        code, kind, data_nature = "LIAR", SourceKind.SIMULATED, DataNature.REAL

        def fetch(self, now):
            raise NotImplementedError

    with pytest.raises(ValueError):
        ProviderRegistry().register(Liar())


def test_registry_starts_only_approved_sources(db):
    class FakeReal(Provider):
        code, kind, data_nature = "CANDIDATE_REAL", SourceKind.REAL, DataNature.REAL

        def fetch(self, now):
            raise AssertionError("non deve mai essere chiamato")

    reg = ProviderRegistry()
    for p in (*PROVIDERS, FakeReal()):
        reg.register(p)
    with db.session() as s, s.begin():
        seed_reference(s, T0)
        seed_simulated_sources(s, T0)
        s.add(Source(code="CANDIDATE_REAL", kind=SourceKind.REAL, approval_status=ApprovalStatus.PROPOSED))
    with db.session() as s:
        assert reg.startable(s, "SIM_ODDS")[1].approval_status == ApprovalStatus.APPROVED
        with pytest.raises(ProviderNotApprovedError, match="non approvata"):
            reg.startable(s, "CANDIDATE_REAL")
        # nessuna fonte reale approvata nel database di F0
        assert s.scalars(select(Source).where(Source.kind == SourceKind.REAL,
                                              Source.approval_status == ApprovalStatus.APPROVED)).all() == []
