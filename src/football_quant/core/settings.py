"""Configurazione da variabili d'ambiente (prefisso FQ_) o file .env. Nessun segreto nel codice."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FQ_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///data/football_quant.db"

    # Provider abilitati, nell'ordine di elaborazione (il primo crea gli eventi).
    providers: list[str] = Field(
        default_factory=lambda: ["sim_fixtures", "sim_oddsfeed_eu", "sim_exchange_hub"]
    )

    # Freschezza delle quote (secondi, misurata sul timestamp di aggiornamento del bookmaker)
    max_quote_age_prematch_s: float = 120.0
    max_quote_age_live_s: float = 15.0
    max_leg_skew_prematch_s: float = 90.0
    max_leg_skew_live_s: float = 10.0

    # Soglie dell'arbitraggio
    min_net_roi: float = 0.002  # profitto minimo garantito dopo costi e arrotondamenti (0.2%)
    suspicious_roi: float = 0.08  # oltre questa soglia la quota è probabilmente errata
    total_stake: float = 100.0  # capitale nominale per le puntate indicative (unità teoriche)

    # Identificazione eventi
    min_entity_confidence: float = 0.90
    kickoff_tolerance_s: float = 2 * 3600

    # Segnali
    signal_ttl_prematch_s: float = 300.0
    signal_ttl_live_s: float = 30.0
    prematch_cutoff_s: float = 60.0  # un segnale pre-match scade questo numero di secondi prima del calcio d'inizio
    update_roi_threshold: float = 0.001  # variazione di ROI che genera un UPDATED

    # Telegram (dry-run se non abilitato o senza credenziali)
    telegram_enabled: bool = False
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

    # Simulatore
    sim_seed: int = 42
    sim_base_time: datetime | None = None  # ancora temporale del mondo simulato
    sim_matches_per_competition: int = 4

    @property
    def telegram_ready(self) -> bool:
        return bool(
            self.telegram_enabled
            and self.telegram_bot_token
            and self.telegram_bot_token.get_secret_value()
            and self.telegram_chat_id
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
