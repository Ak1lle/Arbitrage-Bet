"""Registro dei provider (ADR-006): un provider si avvia solo se la sua fonte è APPROVED.

Nessuna fonte reale è approvata in questa fase: i soli provider avviabili sono i simulati.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.enums import ApprovalStatus, DataNature, SourceKind
from football_quant.db.models import Source
from football_quant.providers.contract import Provider


class ProviderNotApprovedError(RuntimeError):
    pass


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, Provider] = {}

    def register(self, provider: Provider) -> None:
        if provider.code in self._providers:
            raise ValueError(f"provider già registrato: {provider.code}")
        if provider.kind == SourceKind.SIMULATED and provider.data_nature != DataNature.SIMULATED:
            raise ValueError("un provider simulato deve produrre dati SIMULATED")
        if provider.kind == SourceKind.REAL and provider.data_nature != DataNature.REAL:
            raise ValueError("un provider reale deve produrre dati REAL")
        self._providers[provider.code] = provider

    def codes(self) -> list[str]:
        return sorted(self._providers)

    def startable(self, session: Session, code: str) -> tuple[Provider, Source]:
        provider = self._providers[code]
        source = session.scalar(select(Source).where(Source.code == code))
        if source is None:
            raise ProviderNotApprovedError(f"{code}: fonte non registrata")
        if source.approval_status != ApprovalStatus.APPROVED:
            raise ProviderNotApprovedError(f"{code}: fonte non approvata ({source.approval_status})")
        if source.kind != provider.kind:
            raise ProviderNotApprovedError(f"{code}: tipo di fonte {source.kind} diverso dal provider {provider.kind}")
        return provider, source
