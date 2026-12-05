"""Provider simulati deterministici (dati SIMULATED). Nessun legame con fonti reali.

Il mondo simulato è derivato da (seed, base_time) e dal registro di riferimento: stesso input ⇒
stessi eventi, stesse quote, stessi risultati. Le opzioni di "disturbo" servono ai test della
pipeline (nomi da risolvere, squadre sconosciute, orologio sfasato, tempo mancante, fonte giù).
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from football_quant.core.enums import (
    DataNature,
    EventPhase,
    MarketType,
    Period,
    ProviderStatus,
    QuoteAvailability,
    ResultStatus,
    Side,
    SourceKind,
    TimePrecision,
    ValueStatus,
)
from football_quant.core.time import require_utc, to_fixed
from football_quant.providers.contract import (
    EventDTO,
    Provider,
    ProviderBatch,
    QuoteDTO,
    ResultDTO,
    SimulationInfo,
    SourceTime,
)
from football_quant.reference.data import load_reference

GENERATOR_VERSION = "f0-1"
MATCH_MINUTES = 105  # durata simulata (tempi + intervallo)
SIM_BOOKMAKERS: tuple[tuple[str, str, str], ...] = (
    ("SIM_BK_A", "Sim Bookmaker A", "BOOKMAKER"),
    ("SIM_BK_B", "Sim Bookmaker B", "BOOKMAKER"),
    ("SIM_BK_C", "Sim Bookmaker C", "BOOKMAKER"),
    ("SIM_BK_D", "Sim Bookmaker D", "BOOKMAKER"),
    ("SIM_EXCH", "Sim Exchange", "EXCHANGE"),
)


def _rng(*parts: object) -> random.Random:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


@dataclass(frozen=True)
class SimMatch:
    external_id: str
    competition: str
    home: str
    away: str
    home_aliases: tuple[str, ...]
    away_aliases: tuple[str, ...]
    kickoff_at: datetime
    final_home: int
    final_away: int
    goal_minutes_home: tuple[int, ...]
    goal_minutes_away: tuple[int, ...]
    p_home: float
    p_draw: float


@dataclass
class SimWorld:
    seed: int
    base_time: datetime
    matches: list[SimMatch] = field(default_factory=list)

    @classmethod
    def build(cls, seed: int, base_time: datetime, per_competition: int = 3) -> SimWorld:
        base_time = require_utc(base_time)
        ref = load_reference()
        world = cls(seed, base_time)
        teams_by_country: dict[str, list[dict]] = {}
        for t in ref["teams"]:
            teams_by_country.setdefault(t["country"], []).append(t)
        tag = to_fixed(base_time)[:13]
        slot = 0
        for comp in ref["competitions"]:
            if comp["country"] == "EU":
                continue
            teams = sorted(teams_by_country.get(comp["country"], []), key=lambda t: t["code"])
            for i in range(min(per_competition, len(teams) // 2)):
                h, a = teams[2 * i], teams[2 * i + 1]
                r = _rng(seed, tag, comp["code"], h["code"], a["code"])
                sh, sa = 0.9 + r.random() * 0.8, 0.7 + r.random() * 0.7
                fh, fa = min(int(r.expovariate(1 / sh)), 6), min(int(r.expovariate(1 / sa)), 6)
                ph = 0.25 + 0.35 * sh / (sh + sa)
                pdw = 0.22 + 0.06 * r.random()
                slot += 1
                world.matches.append(SimMatch(
                    external_id=f"SIM-{comp['code']}-{h['code']}-{a['code']}-{tag}",
                    competition=comp["name"], home=h["name"], away=a["name"],
                    home_aliases=tuple(h["aliases"]), away_aliases=tuple(a["aliases"]),
                    kickoff_at=base_time + timedelta(minutes=30 * slot),
                    final_home=fh, final_away=fa,
                    goal_minutes_home=tuple(sorted(r.randint(1, 90) for _ in range(fh))),
                    goal_minutes_away=tuple(sorted(r.randint(1, 90) for _ in range(fa))),
                    p_home=ph, p_draw=pdw,
                ))
        return world


@dataclass
class Disturbances:
    use_aliases: bool = False  # nomi alternativi invece dei canonici
    unknown_team_event: bool = False  # aggiunge un evento con squadra non nel registro
    clock_skew_quotes: int = 0  # n quote con observed_at nel futuro
    missing_observed_quotes: int = 0  # n quote senza observed_at
    unknown_bookmaker: bool = False
    status: ProviderStatus = ProviderStatus.OK


def _exact(observed: datetime) -> SourceTime:
    return SourceTime(observed_at=observed, observed_at_status=ValueStatus.PRESENT,
                      time_precision=TimePrecision.EXACT)


def _phase(m: SimMatch, now: datetime) -> tuple[EventPhase, int | None, int | None, int | None]:
    if now < m.kickoff_at:
        return EventPhase.SCHEDULED, None, None, None
    elapsed = int((now - m.kickoff_at).total_seconds() // 60)
    if elapsed >= MATCH_MINUTES:
        return EventPhase.FT, None, m.final_home, m.final_away
    minute = elapsed if elapsed <= 45 else (45 if elapsed < 60 else elapsed - 15)
    h = sum(1 for g in m.goal_minutes_home if g <= minute)
    a = sum(1 for g in m.goal_minutes_away if g <= minute)
    return (EventPhase.HT if 45 <= elapsed < 60 else EventPhase.LIVE), minute, h, a


class SimFixturesProvider(Provider):
    code = "SIM_FIXTURES"
    kind = SourceKind.SIMULATED
    data_nature = DataNature.SIMULATED
    creates_events = True

    def __init__(self, world: SimWorld, disturb: Disturbances | None = None) -> None:
        self.world = world
        self.disturb = disturb or Disturbances()

    def fetch(self, now: datetime) -> ProviderBatch:
        now = require_utc(now)
        fp = self.fingerprint(self.code, {"at": to_fixed(now), "seed": self.world.seed})
        sim = SimulationInfo(seed=self.world.seed, base_time=self.world.base_time, generator_version=GENERATOR_VERSION)
        if self.disturb.status != ProviderStatus.OK:
            return ProviderBatch(status=self.disturb.status, fetched_at=now, request_fingerprint=fp,
                                 errors=("fonte simulata non disponibile",), simulation=sim)
        events, results = [], []
        observed = now - timedelta(seconds=1)
        for m in self.world.matches:
            phase, minute, h, a = _phase(m, now)
            live = phase in (EventPhase.LIVE, EventPhase.HT)
            home = m.home_aliases[0] if self.disturb.use_aliases and m.home_aliases else m.home
            away = m.away_aliases[0] if self.disturb.use_aliases and m.away_aliases else m.away
            events.append(EventDTO(
                external_id=m.external_id, competition=m.competition, home=home, away=away,
                kickoff_at=m.kickoff_at, phase=phase,
                minute=minute if live else None,
                minute_status=ValueStatus.PRESENT if live else ValueStatus.NOT_APPLICABLE,
                score_home=h, score_away=a,
                score_status=ValueStatus.PRESENT if h is not None else ValueStatus.NOT_APPLICABLE,
                time=_exact(observed), data_nature=DataNature.SIMULATED,
            ))
            if phase == EventPhase.FT:
                results.append(ResultDTO(event_external_id=m.external_id, period=Period.FT_REGULAR,
                                         score_home=m.final_home, score_away=m.final_away,
                                         status=ResultStatus.OFFICIAL, time=_exact(observed),
                                         data_nature=DataNature.SIMULATED))
        if self.disturb.unknown_team_event:
            m0 = self.world.matches[0]
            events.append(EventDTO(
                external_id=f"SIM-UNKNOWN-{to_fixed(self.world.base_time)[:13]}", competition=m0.competition,
                home="Atletico Fantasma", away=m0.away, kickoff_at=m0.kickoff_at, phase=EventPhase.SCHEDULED,
                minute_status=ValueStatus.NOT_APPLICABLE, score_status=ValueStatus.NOT_APPLICABLE,
                time=_exact(observed), data_nature=DataNature.SIMULATED))
        return ProviderBatch(status=ProviderStatus.OK, fetched_at=now, request_fingerprint=fp,
                             events=tuple(events), results=tuple(results), simulation=sim)


def _price(p: float, margin: float, noise: float) -> Decimal:
    raw = 1.0 / (p * (1.0 + margin)) * (1.0 + noise)
    return max(Decimal("1.01"), Decimal(repr(raw)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class SimOddsProvider(Provider):
    code = "SIM_ODDS"
    kind = SourceKind.SIMULATED
    data_nature = DataNature.SIMULATED

    def __init__(self, world: SimWorld, disturb: Disturbances | None = None, bucket_s: int = 60) -> None:
        self.world = world
        self.disturb = disturb or Disturbances()
        self.bucket_s = bucket_s

    def fetch(self, now: datetime) -> ProviderBatch:
        now = require_utc(now)
        fp = self.fingerprint(self.code, {"at": to_fixed(now), "seed": self.world.seed})
        sim = SimulationInfo(seed=self.world.seed, base_time=self.world.base_time, generator_version=GENERATOR_VERSION)
        if self.disturb.status != ProviderStatus.OK:
            return ProviderBatch(status=self.disturb.status, fetched_at=now, request_fingerprint=fp,
                                 errors=("fonte simulata non disponibile",), simulation=sim)
        bucket = int(now.timestamp()) // self.bucket_s
        quotes: list[QuoteDTO] = []
        skew_left, missing_left = self.disturb.clock_skew_quotes, self.disturb.missing_observed_quotes
        bookmakers = list(SIM_BOOKMAKERS) + ([("SIM_BK_UNKNOWN", "?", "BOOKMAKER")] if self.disturb.unknown_bookmaker else [])
        for m in self.world.matches:
            if _phase(m, now)[0] == EventPhase.FT:
                continue
            probs = {"HOME": m.p_home, "DRAW": m.p_draw, "AWAY": max(0.05, 1 - m.p_home - m.p_draw)}
            for bk_code, _name, bk_kind in bookmakers:
                r = _rng(self.world.seed, m.external_id, bk_code, bucket)
                margin = 0.015 if bk_kind == "EXCHANGE" else 0.04 + 0.03 * r.random()
                lag = timedelta(seconds=r.randint(0, 20))
                for sel, p in probs.items():
                    sides = (Side.BACK, Side.LAY) if bk_kind == "EXCHANGE" else (Side.BACK,)
                    for side in sides:
                        noise = (r.random() - 0.5) * 0.04 + (0.02 if side == Side.LAY else 0.0)
                        if skew_left:
                            skew_left -= 1
                            t = _exact(now + timedelta(seconds=120))
                        elif missing_left:
                            missing_left -= 1
                            t = SourceTime(observed_at=None, observed_at_status=ValueStatus.MISSING,
                                           time_precision=TimePrecision.UNKNOWN)
                        else:
                            t = _exact(now - lag)
                        quotes.append(QuoteDTO(
                            event_external_id=m.external_id, competition=m.competition, home=m.home, away=m.away,
                            kickoff_at=m.kickoff_at, bookmaker_code=bk_code, market=MarketType.MATCH_1X2,
                            period=Period.FT_REGULAR, line=None, line_status=ValueStatus.NOT_APPLICABLE,
                            selection=sel, side=side, odds=_price(p, margin, noise),
                            availability=QuoteAvailability.OPEN, max_stake=None,
                            liquidity=Decimal(500 + r.randint(0, 5000)) if bk_kind == "EXCHANGE" else None,
                            liquidity_status=ValueStatus.PRESENT if bk_kind == "EXCHANGE" else ValueStatus.UNAVAILABLE,
                            time=t, data_nature=DataNature.SIMULATED,
                        ))
        return ProviderBatch(status=ProviderStatus.OK, fetched_at=now, request_fingerprint=fp,
                             quotes=tuple(quotes), simulation=sim)


# --------------------------------------------------------------------------------------------
# F1: mondo e quote del profilo SIMULATION di riferimento (generatore "f1-1")
# --------------------------------------------------------------------------------------------

F1_GENERATOR_VERSION = "f1-1"
#: 12 bookmaker simulati F1 (M15): 10 solo BACK, 2 exchange BACK/LAY. Codici SIM_* ⇒ natura SIMULATED.
SIM_F1_BOOKMAKERS: tuple[tuple[str, str, str], ...] = tuple(
    (f"SIM_F1_B{i:02d}", f"Sim F1 Bookmaker {i:02d}", "BOOKMAKER") for i in range(1, 11)
) + (("SIM_F1_X1", "Sim F1 Exchange 1", "EXCHANGE"), ("SIM_F1_X2", "Sim F1 Exchange 2", "EXCHANGE"))


def build_f1_world(seed: int, base_time: datetime, events: int = 30) -> SimWorld:
    """30 eventi pre-partita: le partite del registro più gare di ritorno (casa e trasferta invertite)."""
    world = SimWorld.build(seed, base_time, per_competition=5)
    base = list(world.matches)
    i = 0
    while len(world.matches) < events:
        m = base[i % len(base)]
        world.matches.append(SimMatch(
            external_id=f"{m.external_id}-R{i // len(base) + 1}", competition=m.competition, home=m.away,
            away=m.home, home_aliases=m.away_aliases, away_aliases=m.home_aliases,
            kickoff_at=base_time + timedelta(minutes=30 * (len(world.matches) + 1)), final_home=m.final_away,
            final_away=m.final_home, goal_minutes_home=m.goal_minutes_away, goal_minutes_away=m.goal_minutes_home,
            p_home=max(0.05, 1 - m.p_home - m.p_draw), p_draw=m.p_draw))
        i += 1
    del world.matches[events:]
    return world


@dataclass
class F1Disturbances:
    """Disturbi del profilo F1 (M15): quote obsolete e sospese, eventi rinviati, un errore palese."""

    stale_pct: int = 10
    suspended_pct: int = 5
    postponed_events: int = 2
    palpable_errors: int = 1


class SimF1FixturesProvider(SimFixturesProvider):
    code = "SIM_F1_FIXTURES"

    def __init__(self, world: SimWorld, disturb: F1Disturbances | None = None) -> None:
        super().__init__(world)
        self.f1 = disturb or F1Disturbances()

    def fetch(self, now: datetime) -> ProviderBatch:
        batch = super().fetch(now)
        postponed = {m.external_id for m in self.world.matches[-self.f1.postponed_events:]} \
            if self.f1.postponed_events else set()
        events = tuple(e.model_copy(update={"phase": EventPhase.POSTPONED})
                       if e.external_id in postponed and e.phase == EventPhase.SCHEDULED else e for e in batch.events)
        sim = SimulationInfo(seed=self.world.seed, base_time=self.world.base_time,
                             generator_version=F1_GENERATOR_VERSION)
        return ProviderBatch(status=batch.status, fetched_at=batch.fetched_at,
                             request_fingerprint=self.fingerprint(self.code, {"at": to_fixed(now),
                                                                              "seed": self.world.seed}),
                             events=events, results=batch.results, errors=batch.errors, simulation=sim)


class SimF1OddsProvider(Provider):
    """Quote 1X2 FT per i 12 bookmaker F1: margini variabili (arbitraggi occasionali), disturbi dichiarati."""

    code = "SIM_F1_ODDS"
    kind = SourceKind.SIMULATED
    data_nature = DataNature.SIMULATED

    def __init__(self, world: SimWorld, disturb: F1Disturbances | None = None, bucket_s: int = 60) -> None:
        self.world = world
        self.f1 = disturb or F1Disturbances()
        self.bucket_s = bucket_s

    def fetch(self, now: datetime) -> ProviderBatch:
        now = require_utc(now)
        fp = self.fingerprint(self.code, {"at": to_fixed(now), "seed": self.world.seed})
        sim = SimulationInfo(seed=self.world.seed, base_time=self.world.base_time,
                             generator_version=F1_GENERATOR_VERSION)
        bucket = int(now.timestamp()) // self.bucket_s
        quotes: list[QuoteDTO] = []
        palpable = {(m.external_id, SIM_F1_BOOKMAKERS[2][0], "HOME")
                    for m in self.world.matches[: self.f1.palpable_errors]}
        for m in self.world.matches:
            if _phase(m, now)[0] != EventPhase.SCHEDULED:
                continue
            probs = {"HOME": m.p_home, "DRAW": m.p_draw, "AWAY": max(0.05, 1 - m.p_home - m.p_draw)}
            for bk_code, _name, bk_kind in SIM_F1_BOOKMAKERS:
                r = _rng(self.world.seed, F1_GENERATOR_VERSION, m.external_id, bk_code, bucket)
                margin = 0.01 if bk_kind == "EXCHANGE" else 0.015 + 0.05 * r.random()
                for sel, p in probs.items():
                    stale = r.randrange(100) < self.f1.stale_pct
                    suspended = r.randrange(100) < self.f1.suspended_pct
                    t = _exact(now - timedelta(seconds=300 if stale else r.randint(0, 20)))
                    back = _price(p, margin, (r.random() - 0.5) * 0.06)
                    if (m.external_id, bk_code, sel) in palpable:
                        back = (back * 3).quantize(Decimal("0.01"))
                    sides = [(Side.BACK, back)]
                    if bk_kind == "EXCHANGE":
                        sides.append((Side.LAY, back + Decimal("0.02") * (1 + r.randrange(3))))
                    for side, odds in sides:
                        quotes.append(QuoteDTO(
                            event_external_id=m.external_id, competition=m.competition, home=m.home, away=m.away,
                            kickoff_at=m.kickoff_at, bookmaker_code=bk_code, market=MarketType.MATCH_1X2,
                            period=Period.FT_REGULAR, line=None, line_status=ValueStatus.NOT_APPLICABLE,
                            selection=sel, side=side, odds=odds,
                            availability=QuoteAvailability.SUSPENDED if suspended else QuoteAvailability.OPEN,
                            max_stake=None,
                            liquidity=Decimal(50 + r.randint(0, 2000)) if bk_kind == "EXCHANGE" else None,
                            liquidity_status=ValueStatus.PRESENT if bk_kind == "EXCHANGE" else ValueStatus.UNAVAILABLE,
                            time=t, data_nature=DataNature.SIMULATED))
        return ProviderBatch(status=ProviderStatus.OK, fetched_at=now, request_fingerprint=fp,
                             quotes=tuple(quotes), simulation=sim)
