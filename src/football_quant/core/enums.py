"""Enumerazioni condivise. Valori stringa: sono anche quelli salvati nel database."""

from enum import StrEnum


class DataNature(StrEnum):
    """Natura del dato: obbligatoria su eventi, quote, bookmaker, opportunità e segnali."""

    REAL = "REAL"
    SIMULATED = "SIMULATED"
    ESTIMATED = "ESTIMATED"


class EventPhase(StrEnum):
    PRE_MATCH = "PRE_MATCH"
    LIVE = "LIVE"
    FINISHED = "FINISHED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"


class QuoteStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    SUSPENDED = "SUSPENDED"
    CLOSED = "CLOSED"


class ProviderStatus(StrEnum):
    OK = "OK"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_ERROR = "AUTH_ERROR"


class BookmakerKind(StrEnum):
    BOOKMAKER = "BOOKMAKER"
    EXCHANGE = "EXCHANGE"


class MarketType(StrEnum):
    MATCH_1X2 = "MATCH_1X2"
    DOUBLE_CHANCE = "DOUBLE_CHANCE"
    TOTALS = "TOTALS"
    TEAM_TOTALS = "TEAM_TOTALS"
    BTTS = "BTTS"
    EURO_HANDICAP = "EURO_HANDICAP"
    ASIAN_HANDICAP = "ASIAN_HANDICAP"
    CORRECT_SCORE = "CORRECT_SCORE"
    ODD_EVEN = "ODD_EVEN"
    EXACT_GOALS = "EXACT_GOALS"


class Period(StrEnum):
    FULL_TIME = "FT"
    FIRST_HALF = "H1"
    SECOND_HALF = "H2"


class Settlement(StrEnum):
    """Regola di liquidazione del mercato. Mercati con regole diverse non vengono mai combinati."""

    REGULAR_TIME = "REGULAR_TIME"
    INCLUDING_EXTRA_TIME = "INCL_EXTRA_TIME"


class CheckStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


class OpportunityStatus(StrEnum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"


class SignalStatus(StrEnum):
    ACTIVE = "ACTIVE"
    UPDATED = "UPDATED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"

    @property
    def is_open(self) -> bool:
        return self in (SignalStatus.ACTIVE, SignalStatus.UPDATED)


class SignalEventType(StrEnum):
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    DRY_RUN = "DRY_RUN"
    FAILED = "FAILED"
