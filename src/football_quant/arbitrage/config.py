"""Soglie di validazione F1 (ADR-031, M11, M12, M15): ipotesi **non calibrate**.

Sono configurabili, versionate in `config_version` sotto `thresholds.f1_hypothesis` con
`calibration_status = UNCALIBRATED_HYPOTHESIS`, separate dai futuri parametri empirici
(`thresholds.empirical`, F3) e referenziate da ogni decisione. Non sono soglie validate.

Nota: qui non compaiono passo o puntata minima. Quei valori esistono solo come dati dichiarati del
profilo di capacità (ADR-022): nessun default nel motore.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from fractions import Fraction

from football_quant.arbitrage.exact import frac_text, parse_frac

CALIBRATION_STATUS = "UNCALIBRATED_HYPOTHESIS"


@dataclass(frozen=True)
class Thresholds:
    max_source_age_s: int = 120
    max_copy_age_s: int = 180
    max_leg_alignment_s: int = 30
    min_seconds_before_kickoff: int = 60
    live_enabled: bool = False
    anomaly_max_net_roi: Fraction = Fraction(5, 100)
    anomaly_consensus_deviation: Fraction = Fraction(20, 100)
    anomaly_consensus_min_bookmakers: int = 3
    anomaly_jump: Fraction = Fraction(15, 100)
    anomaly_jump_window_s: int = 600
    k_top: int = 3
    decision_budget_s: int = 10
    max_pivots: int = 500

    def as_config(self) -> dict:
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, Fraction):
                d[k] = frac_text(v)
        return {"calibration_status": CALIBRATION_STATUS, **d}

    @classmethod
    def from_config(cls, d: dict) -> Thresholds:
        if d.get("calibration_status") != CALIBRATION_STATUS:
            raise ValueError("soglie F1 senza calibration_status = UNCALIBRATED_HYPOTHESIS")
        kw = {}
        for name, f in cls.__dataclass_fields__.items():
            if name in d:
                kw[name] = parse_frac(d[name]) if f.type in ("Fraction", Fraction) else d[name]
        return cls(**kw)


def thresholds_block(th: Thresholds) -> dict:
    """Blocco per config_version: ipotesi F1 separate dai parametri empirici (vuoti in F1)."""
    return {"f1_hypothesis": th.as_config(), "empirical": {}}
