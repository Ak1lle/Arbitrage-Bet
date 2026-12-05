"""Enumerazioni condivise. I valori sono salvati come testo nel database (con vincolo CHECK)."""

from __future__ import annotations

from enum import StrEnum


class DataNature(StrEnum):
    """Categoria del dato (ADR-009). NON è una scala: nessuna natura "vale più" di un'altra."""

    REAL = "REAL"
    SIMULATED = "SIMULATED"
    ESTIMATED = "ESTIMATED"


class ValueStatus(StrEnum):
    PRESENT = "PRESENT"
    MISSING = "MISSING"  # la fonte ha risposto ma il campo atteso non c'era
    UNAVAILABLE = "UNAVAILABLE"  # fonte non raggiungibile, dato non coperto o non interrogato
    NOT_APPLICABLE = "NOT_APPLICABLE"


class TimePrecision(StrEnum):
    EXACT = "EXACT"
    MINUTE = "MINUTE"
    HOUR = "HOUR"
    DAY = "DAY"
    UNKNOWN = "UNKNOWN"


class AvailabilityBasis(StrEnum):
    RECORDED = "RECORDED"  # available_at registrato al commit dell'ingestione
    ASSUMED = "ASSUMED"  # storico importato: available_at presunto


class QualityFlag(StrEnum):
    CLOCK_SKEW = "CLOCK_SKEW"


class ProviderStatus(StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"
    RATE_LIMITED = "RATE_LIMITED"
    ERROR = "ERROR"


class IngestionOutcome(StrEnum):
    STORED = "STORED"
    FAILED = "FAILED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"


class SourceKind(StrEnum):
    SIMULATED = "SIMULATED"
    REAL = "REAL"


class ApprovalStatus(StrEnum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    REVOKED = "REVOKED"


class CompetitionKind(StrEnum):
    LEAGUE = "LEAGUE"
    CUP = "CUP"


class BookmakerKind(StrEnum):
    BOOKMAKER = "BOOKMAKER"
    EXCHANGE = "EXCHANGE"


class KnownStatus(StrEnum):
    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"


class AliasMethod(StrEnum):
    REFERENCE = "REFERENCE"
    MANUAL = "MANUAL"
    EXACT = "EXACT"
    FUZZY = "FUZZY"


class EventPhase(StrEnum):
    SCHEDULED = "SCHEDULED"
    LIVE = "LIVE"
    HT = "HT"
    FT = "FT"
    POSTPONED = "POSTPONED"
    ABANDONED = "ABANDONED"
    CANCELLED = "CANCELLED"


class MarketType(StrEnum):
    """Mercati riconosciuti. In F1 è abilitato solo MATCH_1X2 (ADR-004)."""

    MATCH_1X2 = "MATCH_1X2"
    OVER_UNDER = "OVER_UNDER"
    BTTS = "BTTS"
    ASIAN_HANDICAP = "ASIAN_HANDICAP"
    DOUBLE_CHANCE = "DOUBLE_CHANCE"
    DRAW_NO_BET = "DRAW_NO_BET"


class Period(StrEnum):
    FT_REGULAR = "FT_REGULAR"  # tempo regolamentare
    FIRST_HALF = "FIRST_HALF"


class Side(StrEnum):
    BACK = "BACK"
    LAY = "LAY"


class QuoteAvailability(StrEnum):
    OPEN = "OPEN"
    SUSPENDED = "SUSPENDED"
    CLOSED = "CLOSED"


class ResultStatus(StrEnum):
    OFFICIAL = "OFFICIAL"
    PROVISIONAL = "PROVISIONAL"
    CORRECTED = "CORRECTED"


class CycleStatus(StrEnum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ABANDONED = "ABANDONED"


class DecisionKind(StrEnum):
    ARB_EVALUATION = "ARB_EVALUATION"
    SIGNAL_TRANSITION = "SIGNAL_TRANSITION"
    PREDICTION = "PREDICTION"
    VALUE_EVALUATION = "VALUE_EVALUATION"
    ESTIMATE = "ESTIMATE"
    EVALUATION = "EVALUATION"
    TEST = "TEST"  # decisioni fittizie usate solo dai test di F0


class Reproducibility(StrEnum):
    R1 = "R1"  # esatta: funzioni deterministiche su Decimal
    R2 = "R2"  # condizionata: virgola mobile, identica solo con la stessa impronta d'ambiente


class SignalKind(StrEnum):
    ARBITRAGE = "ARBITRAGE"
    VALUE = "VALUE"


class SignalStatus(StrEnum):
    CANDIDATE = "CANDIDATE"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    UPDATED = "UPDATED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


#: Stato fittizio di partenza per la transizione di creazione (— → CANDIDATE).
SIGNAL_NONE = "NONE"

#: Transizioni ammesse (ARCHITECTURE §3.6). Seminate nella tabella allowed_signal_transition.
ALLOWED_SIGNAL_TRANSITIONS: tuple[tuple[str, str], ...] = (
    (SIGNAL_NONE, SignalStatus.CANDIDATE),
    (SignalStatus.CANDIDATE, SignalStatus.REJECTED),
    (SignalStatus.CANDIDATE, SignalStatus.ACTIVE),
    (SignalStatus.ACTIVE, SignalStatus.UPDATED),
    (SignalStatus.UPDATED, SignalStatus.UPDATED),
    (SignalStatus.ACTIVE, SignalStatus.REVOKED),
    (SignalStatus.UPDATED, SignalStatus.REVOKED),
    (SignalStatus.ACTIVE, SignalStatus.EXPIRED),
    (SignalStatus.UPDATED, SignalStatus.EXPIRED),
)


class OutboxChannel(StrEnum):
    LIVE = "LIVE"
    DEMO = "DEMO"


class DeliveryStatus(StrEnum):
    PENDING = "PENDING"
    SENDING = "SENDING"
    SENT = "SENT"
    RETRY_WAIT = "RETRY_WAIT"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


class ReconciliationAction(StrEnum):
    CONFIRMED_DELIVERED = "CONFIRMED_DELIVERED"
    RESEND = "RESEND"
    ABANDON = "ABANDON"


class DeliveryAttemptOutcome(StrEnum):
    OK = "OK"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT = "TIMEOUT"
    CRASH_RECOVERED = "CRASH_RECOVERED"
    LEASE_EXPIRED = "LEASE_EXPIRED"


# --------------------------------------------------------------------------------------------
# F1 — arbitraggio (F1_PLAN rev. 3, ADR-010…013, ADR-022, ADR-024, ADR-028…032)
# --------------------------------------------------------------------------------------------


class BookmakerNature(StrEnum):
    """Natura del bookmaker (ADR-013): REAL ↔ regime ADM, SIMULATED (codice SIM_*) ↔ regime SIMULATION."""

    REAL = "REAL"
    SIMULATED = "SIMULATED"


class LicenseRegime(StrEnum):
    ADM = "ADM"
    SIMULATION = "SIMULATION"


class LicenseStatus(StrEnum):
    VERIFIED_ACTIVE = "VERIFIED_ACTIVE"
    VERIFIED_INACTIVE = "VERIFIED_INACTIVE"
    NOT_LICENSED = "NOT_LICENSED"
    UNVERIFIED = "UNVERIFIED"
    SIMULATED_ACTIVE = "SIMULATED_ACTIVE"  # solo regime SIMULATION, mai confuso con VERIFIED_ACTIVE


class BookmakerRole(StrEnum):
    PLAYABLE = "PLAYABLE"
    REFERENCE = "REFERENCE"
    DISABLED = "DISABLED"


class OperationalAvailability(StrEnum):
    UNKNOWN = "UNKNOWN"
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    UNAVAILABLE = "UNAVAILABLE"


class RulesetVerification(StrEnum):
    SIMULATION = "SIMULATION"
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"


class FeeBasis(StrEnum):
    WINNINGS_PER_BET = "WINNINGS_PER_BET"
    STAKE = "STAKE"
    NONE = "NONE"
    NET_MARKET_WINNINGS = "NET_MARKET_WINNINGS"


class StakeFeeOnVoid(StrEnum):
    CHARGED = "CHARGED"
    REFUNDED = "REFUNDED"


class CapacityKind(StrEnum):
    STAKE_STEP = "STAKE_STEP"
    MIN_STAKE = "MIN_STAKE"
    MAX_STAKE = "MAX_STAKE"


class Structure(StrEnum):
    S_A = "S_A"  # tre BACK su 1, X, 2
    S_B = "S_B"  # BACK + LAY sulla stessa selezione, LAY su exchange


class ArbClass(StrEnum):
    THEORETICAL_ARB = "THEORETICAL_ARB"
    VALIDATED_ARB = "VALIDATED_ARB"
    SUSPICIOUS_ARB = "SUSPICIOUS_ARB"
    EXPIRED_ARB = "EXPIRED_ARB"


class ClassReason(StrEnum):
    GROSS_GONE = "GROSS_GONE"
    LEG_UNAVAILABLE = "LEG_UNAVAILABLE"
    STALE = "STALE"
    KICKOFF = "KICKOFF"
    EVENT_STATE = "EVENT_STATE"
    NET_NOT_POSITIVE = "NET_NOT_POSITIVE"
    CHECK_FAILED = "CHECK_FAILED"
    CHECK_UNKNOWN = "CHECK_UNKNOWN"
    SUSPICION_FLAGS = "SUSPICION_FLAGS"
    ALL_CHECKS_PASSED = "ALL_CHECKS_PASSED"


class CheckStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class OpportunityStatus(StrEnum):
    OPEN = "OPEN"
    EXPIRED = "EXPIRED"


class EvaluationContext(StrEnum):
    SIMULATION = "SIMULATION"
