from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from football_quant.arbitrage.models import BoardQuote, EventContext
from football_quant.core.enums import DataNature, EventPhase, MarketType, QuoteStatus
from football_quant.core.settings import Settings
from football_quant.db.session import init_db, make_engine, session_factory
from football_quant.markets.spec import MarketSpec

NOW = datetime(2026, 12, 5, 18, 0, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, telegram_enabled=False, telegram_bot_token=None, telegram_chat_id=None)


@pytest.fixture
def sessions(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(engine)
    return session_factory(engine)


def make_event(phase: EventPhase = EventPhase.PRE_MATCH, kickoff: datetime | None = None, conf: float = 1.0,
               nature: DataNature = DataNature.SIMULATED, event_id: str = "EV-TEST") -> EventContext:
    return EventContext(
        event_id=event_id, phase=phase, kickoff_utc=kickoff or NOW + timedelta(hours=2), home_name="Inter",
        away_name="Milan", competition_name="Serie A", source_confidence={"srcA": conf, "srcB": conf}, data_nature=nature,
    )


def quote(spec: MarketSpec, selection: str, price: float, book: str = "B1", *, age_s: float = 5.0, bm_id: int | None = None,
          status: QuoteStatus = QuoteStatus.AVAILABLE, source: str = "srcA", commission: float = 0.0,
          max_stake: float | None = 1000.0, min_stake: float | None = None, profile: str = "STANDARD",
          step: float = 0.01, nature: DataNature = DataNature.SIMULATED, event_id: str = "EV-TEST") -> BoardQuote:
    return BoardQuote(
        event_id=event_id, bookmaker_id=bm_id if bm_id is not None else abs(hash(book)) % 10000, bookmaker_code=book,
        bookmaker_name=f"{book} (SIM)", spec=spec, selection=selection, price=price, status=status,
        source_updated_at=NOW - timedelta(seconds=age_s), fetched_at=NOW, source=source, data_nature=nature,
        commission=commission, stake_step=step, min_stake=min_stake, max_stake=max_stake, settlement_profile=profile,
    )


X12 = MarketSpec(MarketType.MATCH_1X2)
OU25 = MarketSpec(MarketType.TOTALS, line=2.5)
