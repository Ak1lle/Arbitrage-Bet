"""Configurazione da variabili d'ambiente FQ_* o file .env. Nessun segreto nel codice."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FQ_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///data/football_quant.db"

    # Lease del ciclo (ADR-018). Valori proposti, da confermare (OI-20).
    lease_name: str = "main-cycle"
    lease_ttl_s: float = Field(default=60.0, gt=0)
    lease_heartbeat_s: float = Field(default=20.0, gt=0)
    lease_commit_margin_s: float = Field(default=5.0, ge=0)

    # Tempo
    clock_skew_tolerance_s: float = Field(default=5.0, ge=0)
    day_publication_lag_s: float = Field(default=6 * 3600, ge=0)

    # Identità delle entità
    fuzzy_min_ratio: float = 0.88
    fuzzy_min_gap: float = 0.05
    event_match_window_s: float = 3 * 3600

    # Simulazione
    sim_seed: int = 42


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
