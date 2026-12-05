"""Fee schedule per bookmaker, operazione e base (ADR-012, F1_PLAN §1.4, M6).

Basi: WINNINGS_PER_BET (per gamba sulla vincita), STAKE (per gamba sulla puntata, con regola
obbligatoria `stake_fee_on_void`), NONE, NET_MARKET_WINNINGS (sul netto positivo del gruppo
(exchange, evento, mercato, periodo), calcolata per scenario). Schedule assente o campo obbligatorio
mancante ⇒ FEES = UNKNOWN (bloccante). `min_fee > 0` non è lineare: ignorata dal solutore, applicata
nel ricalcolo esatto (flag MIN_FEE_APPLIED se cambia il risultato).
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from football_quant.arbitrage.exact import to_fraction
from football_quant.core.enums import FeeBasis, StakeFeeOnVoid


@dataclass(frozen=True)
class FeeSpec:
    basis: str | None
    rate: Fraction | None
    stake_fee_on_void: str | None
    min_fee: Fraction | None
    schedule_code: str = ""

    @property
    def complete(self) -> bool:
        if self.basis is None:
            return False
        if self.basis == FeeBasis.NONE:
            return True
        if self.rate is None or self.min_fee is None or not (0 <= self.rate <= 1) or self.min_fee < 0:
            return False
        return not (self.basis == FeeBasis.STAKE and self.stake_fee_on_void is None)

    def as_dict(self) -> dict:
        from football_quant.arbitrage.exact import frac_text
        return {"basis": self.basis, "rate": None if self.rate is None else frac_text(self.rate),
                "stake_fee_on_void": self.stake_fee_on_void,
                "min_fee": None if self.min_fee is None else frac_text(self.min_fee),
                "schedule_code": self.schedule_code}

    @classmethod
    def from_values(cls, basis, rate, stake_fee_on_void, min_fee, schedule_code: str = "") -> FeeSpec:
        return cls(None if basis is None else FeeBasis(basis).value,
                   None if rate is None else to_fraction(rate),
                   None if stake_fee_on_void is None else StakeFeeOnVoid(stake_fee_on_void).value,
                   None if min_fee is None else to_fraction(min_fee), schedule_code)

    @classmethod
    def none(cls) -> FeeSpec:
        return cls(FeeBasis.NONE.value, Fraction(0), None, Fraction(0), "NONE")


NO_FEE = FeeSpec.none()


def fees_check(specs: list[FeeSpec | None]) -> tuple[str, str]:
    from football_quant.core.enums import CheckStatus
    if any(s is None for s in specs):
        return CheckStatus.UNKNOWN, "fee schedule assente"
    if any(not s.complete for s in specs):
        return CheckStatus.UNKNOWN, "fee schedule incompleta"
    return CheckStatus.PASS, "fee note"
