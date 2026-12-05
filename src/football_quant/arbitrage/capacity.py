"""Vincoli di capacità e unità (ADR-022, ADR-029, M7).

Quattro vincoli distinti, ognuno con valore, denominazione, stato e fonte: passo di puntata, puntata
minima, puntata massima, liquidità. Il motore lavora in unità teoriche; un vincolo in `SIM_UNITS`
vale direttamente in unità; un vincolo in valuta si converte solo con `unit_value` dichiarato per
quella valuta in `config_version`, altrimenti è UNKNOWN. Nessun default numerico.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from football_quant.arbitrage.exact import to_fraction
from football_quant.core.enums import KnownStatus

SIM_UNITS = "SIM_UNITS"


@dataclass(frozen=True)
class CapacityValue:
    value: Fraction | None
    denomination: str | None
    status: str
    source: str = ""

    @classmethod
    def from_dict(cls, d: dict | None) -> CapacityValue:
        if d is None:
            return cls(None, None, KnownStatus.UNKNOWN, "assente")
        v = d.get("value")
        return cls(None if v is None else to_fraction(v), d.get("denomination"), d["status"], d.get("source", ""))


def to_units(c: CapacityValue, unit_values: dict[str, str] | None) -> Fraction | None:
    """Valore in unità teoriche, oppure None (UNKNOWN). Nessuna conversione implicita."""
    if c.status != KnownStatus.KNOWN or c.value is None:
        return None
    if c.denomination == SIM_UNITS:
        return c.value
    if c.denomination and unit_values and c.denomination in unit_values:
        unit_value = to_fraction(unit_values[c.denomination])  # valuta per unità
        if unit_value <= 0:
            return None
        return c.value / unit_value
    return None
