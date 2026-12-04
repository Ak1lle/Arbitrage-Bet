"""Registro dei provider: nome in configurazione → factory.

Solo provider simulati sono implementati in questa fase. Nessun provider reale è collegato:
aggiungerne uno richiede approvazione (vedi docs/ARCHITECTURE.md §8).
"""

from __future__ import annotations

from collections.abc import Callable

from football_quant.core.settings import Settings
from football_quant.providers.base import Provider

_FACTORIES: dict[str, Callable[[Settings], Provider]] = {}


def register(name: str) -> Callable[[Callable[[Settings], Provider]], Callable[[Settings], Provider]]:
    def deco(factory: Callable[[Settings], Provider]) -> Callable[[Settings], Provider]:
        _FACTORIES[name] = factory
        return factory

    return deco


def available() -> list[str]:
    _load_builtin()
    return sorted(_FACTORIES)


def build_providers(settings: Settings) -> list[Provider]:
    _load_builtin()
    unknown = [n for n in settings.providers if n not in _FACTORIES]
    if unknown:
        raise ValueError(f"provider sconosciuti: {unknown}; disponibili: {sorted(_FACTORIES)}")
    return [_FACTORIES[n](settings) for n in settings.providers]


def _load_builtin() -> None:
    from football_quant.simulation import providers  # noqa: F401  (registra i provider simulati)
