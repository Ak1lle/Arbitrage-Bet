"""Aritmetica esatta del motore (M1, ADR-023, ADR-028).

- Decimal → Fraction esatta; i float sono rifiutati con errore.
- Fraction → Decimal solo quando la frazione ha uno sviluppo decimale finito (puntate a griglia,
  profitti ricalcolati su puntate a griglia): conversione esatta, nessun arrotondamento.
- I razionali non decimali (es. `t*`) si serializzano come "p/q"; la forma Decimal a 10 cifre
  (ROUND_HALF_EVEN) serve solo alla visualizzazione e non entra mai in una decisione.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from football_quant.core.decimal import canonical_decimal

DISPLAY_QUANTUM = Decimal("0.0000000001")


class FloatRejectedError(TypeError):
    """Un float è entrato nel motore: vietato (ADR-023)."""


def to_fraction(value: Decimal | int | str | Fraction) -> Fraction:
    if isinstance(value, bool) or isinstance(value, float):
        raise FloatRejectedError(f"valore non ammesso nel motore: {value!r} (float o bool)")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        value = Decimal(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"decimale non finito: {value!r}")
        return Fraction(value)
    raise TypeError(f"tipo non ammesso nel motore: {type(value).__name__}")


def is_terminating(q: Fraction) -> bool:
    d = q.denominator
    for p in (2, 5):
        while d % p == 0:
            d //= p
    return d == 1


def fraction_to_decimal_exact(q: Fraction) -> Decimal:
    """Conversione esatta; errore se lo sviluppo decimale non è finito."""
    if not is_terminating(q):
        raise ValueError(f"{q} non ha sviluppo decimale finito")
    den, e2, e5 = q.denominator, 0, 0
    while den % 2 == 0:
        den //= 2
        e2 += 1
    while den % 5 == 0:
        den //= 5
        e5 += 1
    k = max(e2, e5)
    scaled = q.numerator * (10 ** k // q.denominator)
    with localcontext() as ctx:
        ctx.prec = max(28, len(str(abs(scaled))) + 2)
        return Decimal(scaled).scaleb(-k)


def frac_text(q: Fraction) -> str:
    """Forma canonica "p/q" (o "p" se intero)."""
    return str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"


def parse_frac(text: str) -> Fraction:
    return Fraction(text)


def display_decimal(q: Fraction) -> str:
    """Solo visualizzazione: 10 cifre decimali, ROUND_HALF_EVEN."""
    with localcontext() as ctx:
        ctx.prec = 60
        d = Decimal(q.numerator) / Decimal(q.denominator)
        return canonical_decimal(d.quantize(DISPLAY_QUANTUM, rounding=ROUND_HALF_EVEN))


def dec_text(q: Fraction) -> str:
    """Decimale canonico esatto di una frazione a sviluppo finito."""
    return canonical_decimal(fraction_to_decimal_exact(q))
