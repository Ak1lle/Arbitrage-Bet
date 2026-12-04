"""Decimal per quote, commissioni e importi (ADR-023). Nessun float in ingresso implicito."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

Numberish = Decimal | int | str


def to_decimal(value: Numberish) -> Decimal:
    """Converte in Decimal. I float sono rifiutati: la loro rappresentazione binaria è inesatta."""
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError(f"valore non ammesso per Decimal: {value!r} (usare str o Decimal)")
    try:
        d = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"decimale non valido: {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"decimale non finito: {value!r}")
    return d


def canonical_decimal(value: Decimal) -> str:
    """Stringa canonica senza esponente e senza zeri finali: Decimal('2.10') -> '2.1'."""
    d = to_decimal(value)
    if d == 0:
        return "0"
    text = format(d.normalize(), "f")
    return text
