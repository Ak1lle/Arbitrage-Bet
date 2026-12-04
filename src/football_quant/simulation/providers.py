"""Provider simulati. Tutti marcati DataNature.SIMULATED e con nomi che terminano in "(SIM)".

- sim_fixtures      calendario "ufficiale" (crea gli eventi canonici), nessuna quota.
- sim_oddsfeed_eu   aggregatore quote, 5 bookmaker, vocabolario "1X2 / Over/Under",
                    handicap asiatico con linea dal punto di vista della selezione, limiti forniti.
- sim_exchange_hub  aggregatore quote, 5 bookmaker (incluso un exchange con commissione e un
                    bookmaker con regolamento diverso), vocabolario "Match Result / Total Goals",
                    nomi delle squadre come selezioni, handicap europeo espresso sulla squadra
                    ospite, limiti non forniti (tranne exchange), orari a volte sfasati di 5'.

Entrambi gli aggregatori espongono anche dati non normalizzabili (es. "Corners", "Any Other")
che devono finire in quarantena, e nomi di squadra non riconducibili al registro.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from football_quant.core.enums import BookmakerKind, DataNature, EventPhase, MarketType, Period, ProviderStatus
from football_quant.core.settings import Settings
from football_quant.markets.spec import MarketSpec
from football_quant.providers.base import (
    EventProvider,
    OddsProvider,
    ProviderBookmaker,
    ProviderEvent,
    ProviderQuote,
    ProviderResult,
)
from football_quant.providers.registry import register
from football_quant.simulation.bookmakers import SimBookmaker, price_quote
from football_quant.simulation.world import SimMatch, SimWorld, rng, seed_of

SIM = DataNature.SIMULATED
HORIZON = timedelta(days=3)
_WORLDS: dict[tuple[int, datetime, int], SimWorld] = {}


def get_world(settings: Settings, base_time: datetime) -> SimWorld:
    key = (settings.sim_seed, base_time.replace(minute=0, second=0, microsecond=0), settings.sim_matches_per_competition)
    if key not in _WORLDS:
        _WORLDS[key] = SimWorld(settings.sim_seed, key[1], settings.sim_matches_per_competition)
    return _WORLDS[key]


def catalog(match: SimMatch, exact_goals_top: int) -> list[tuple[MarketSpec, tuple[str, ...]]]:
    """Mercati canonici offerti dal mercato simulato per una partita."""
    FT, H1 = Period.FULL_TIME, Period.FIRST_HALF
    out: list[tuple[MarketSpec, tuple[str, ...]]] = []

    def add(spec: MarketSpec, sels: tuple[str, ...] | None = None) -> None:
        out.append((spec, sels or spec.fixed_selections or ()))

    add(MarketSpec(MarketType.MATCH_1X2, FT))
    add(MarketSpec(MarketType.MATCH_1X2, H1))
    add(MarketSpec(MarketType.DOUBLE_CHANCE, FT))
    for line in (0.5, 1.5, 2.5, 3.5, 4.5, 2.0, 2.25, 2.75):
        add(MarketSpec(MarketType.TOTALS, FT, line))
    for line in (0.5, 1.5):
        add(MarketSpec(MarketType.TOTALS, H1, line))
    for team in ("HOME", "AWAY"):
        for line in (0.5, 1.5):
            add(MarketSpec(MarketType.TEAM_TOTALS, FT, line, team))
    add(MarketSpec(MarketType.BTTS, FT))
    for line in (-1.0, 1.0):
        add(MarketSpec(MarketType.EURO_HANDICAP, FT, line))
    main = round(-(match.lam_home - match.lam_away) * 4) / 4
    for k in range(-2, 3):
        add(MarketSpec(MarketType.ASIAN_HANDICAP, FT, main + k * 0.25))
    add(MarketSpec(MarketType.ASIAN_HANDICAP, FT, 0.0))
    add(MarketSpec(MarketType.CORRECT_SCORE), tuple(f"{h}-{a}" for h in range(4) for a in range(4)))
    add(MarketSpec(MarketType.ODD_EVEN))
    add(MarketSpec(MarketType.EXACT_GOALS), tuple(str(i) for i in range(exact_goals_top)) + (f"{exact_goals_top}+",))
    # deduplica (la linea 0 può coincidere con una linea principale)
    seen, uniq = set(), []
    for spec, sels in out:
        if spec.key not in seen:
            seen.add(spec.key)
            uniq.append((spec, sels))
    return uniq


RawTuple = tuple[str, str, float | None, str | None, str]  # market, selection, line, line_team, period


class _SimOddsProvider(OddsProvider):
    data_nature = SIM
    books: tuple[SimBookmaker, ...] = ()
    exact_goals_top = 5
    fail_rate = 0.05
    team_names: dict[str, str] = {}
    competition_names: dict[str, str] = {}

    def __init__(self, settings: Settings, base_time: datetime | None = None) -> None:
        self.settings = settings
        self._base_time = base_time or settings.sim_base_time

    # --- da specializzare: dialetto del provider
    def to_raw(self, spec: MarketSpec, sel: str, home: str, away: str) -> RawTuple | None:  # pragma: no cover
        raise NotImplementedError

    def extra_raw(self, match: SimMatch) -> list[tuple[str, str, float | None, str | None, str]]:
        return []

    def external_id(self, match: SimMatch) -> str:
        return f"{self.name}-{seed_of(self.name, match.match_id) % 10**8:08d}"

    def kickoff_reported(self, match: SimMatch) -> datetime:
        return match.kickoff

    def team_name(self, code: str, world: SimWorld) -> str:
        return self.team_names.get(code, world.teams[code].name)

    # ---
    def _world(self, now: datetime) -> SimWorld:
        # senza base fissata, il mondo è ancorato al blocco di 6 ore corrente
        base = self._base_time or now.replace(hour=now.hour - now.hour % 6, minute=0, second=0, microsecond=0)
        return get_world(self.settings, base)

    def _down(self, now: datetime) -> ProviderResult | None:
        bucket = int(now.timestamp() // 60)
        if rng(self.settings.sim_seed, "fail", self.name, bucket).random() < self.fail_rate:
            return ProviderResult(status=ProviderStatus.UNAVAILABLE, errors=["simulato: servizio non raggiungibile (HTTP 503)"])
        return None

    def _visible(self, world: SimWorld, now: datetime) -> list[tuple[SimMatch, object]]:
        out = []
        for m in world.matches:
            st = world.state(m, now)
            if st.phase in (EventPhase.PRE_MATCH, EventPhase.LIVE) and m.kickoff - now <= HORIZON:
                out.append((m, st))
        return out

    def fetch_events(self, now: datetime) -> ProviderResult[ProviderEvent]:
        if (down := self._down(now)) is not None:
            return down
        world = self._world(now)
        items = []
        for m, st in self._visible(world, now):
            items.append(
                ProviderEvent(
                    source=self.name,
                    external_id=self.external_id(m),
                    competition=self.competition_names.get(m.competition_code, world.competitions[m.competition_code]["name"]),
                    home=self.team_name(m.home.code, world),
                    away=self.team_name(m.away.code, world),
                    kickoff_utc=self.kickoff_reported(m),
                    phase=st.phase,
                    minute=st.minute,
                    home_score=st.home_score if st.phase is EventPhase.LIVE else None,
                    away_score=st.away_score if st.phase is EventPhase.LIVE else None,
                    fetched_at=now,
                    data_nature=SIM,
                )
            )
        return ProviderResult(status=ProviderStatus.OK, items=items)

    def fetch_bookmakers(self, now: datetime) -> ProviderResult[ProviderBookmaker]:
        return ProviderResult(
            status=ProviderStatus.OK,
            items=[
                ProviderBookmaker(
                    source=self.name,
                    code=b.code,
                    name=b.name,
                    kind=b.kind,
                    commission_rate=b.commission,
                    stake_step=b.stake_step,
                    settlement_profile=b.settlement_profile,
                    data_nature=SIM,
                )
                for b in self.books
            ],
        )

    def fetch_odds(self, now: datetime) -> ProviderResult[ProviderQuote]:
        if (down := self._down(now)) is not None:
            return down
        world = self._world(now)
        cache: dict = {}
        items: list[ProviderQuote] = []
        for m, st in self._visible(world, now):
            live = st.phase is EventPhase.LIVE
            home, away = self.team_name(m.home.code, world), self.team_name(m.away.code, world)
            ext = self.external_id(m)
            for book in self.books:
                if live and not book.offers_live:
                    continue
                tick_idx, tick_time = book.tick_start(now, live)
                for spec, sels in catalog(m, self.exact_goals_top):
                    if spec.market_type not in book.coverage:
                        continue
                    for sel in sels:
                        raw = self.to_raw(spec, sel, home, away)
                        if raw is None:
                            continue
                        p = price_quote(world, book, m, spec, sel, tick_idx, tick_time, cache)
                        if p is None:
                            continue
                        market, selection, line, line_team, period = raw
                        items.append(
                            ProviderQuote(
                                source=self.name,
                                event_external_id=ext,
                                bookmaker_code=book.code,
                                market=market,
                                selection=selection,
                                line=line,
                                line_team=line_team,
                                period=period,
                                price=p.price,
                                status=p.status,
                                min_stake=p.min_stake,
                                max_stake=p.max_stake,
                                updated_at=p.updated_at,
                                fetched_at=now,
                                data_nature=SIM,
                            )
                        )
                for market, selection, line, line_team, period in self.extra_raw(m):
                    items.append(
                        ProviderQuote(
                            source=self.name, event_external_id=ext, bookmaker_code=book.code, market=market,
                            selection=selection, line=line, line_team=line_team, period=period, price=1.9,
                            updated_at=tick_time, fetched_at=now, data_nature=SIM,
                        )
                    )
        return ProviderResult(status=ProviderStatus.OK, items=items)


class SimFixturesProvider(_SimOddsProvider, EventProvider):
    """Calendario: solo eventi (incluse partite rinviate)."""

    name = "sim_fixtures"
    display_name = "Fixtures (SIM)"
    creates_events = True
    fail_rate = 0.02

    def external_id(self, match: SimMatch) -> str:
        return f"FX-{match.match_id}"

    def _visible(self, world, now):  # include anche le partite rinviate
        out = []
        for m in world.matches:
            st = world.state(m, now)
            if st.phase in (EventPhase.PRE_MATCH, EventPhase.LIVE, EventPhase.POSTPONED) and m.kickoff - now <= HORIZON:
                out.append((m, st))
        return out

    def fetch_bookmakers(self, now):
        return ProviderResult(status=ProviderStatus.OK, items=[])

    def fetch_odds(self, now):
        return ProviderResult(status=ProviderStatus.OK, items=[])


# ----------------------------------------------------------------------------- dialetto A
_A_PERIOD = {Period.FULL_TIME: "FT", Period.FIRST_HALF: "1st Half"}


class SimOddsFeedEU(_SimOddsProvider, EventProvider):
    name = "sim_oddsfeed_eu"
    display_name = "OddsFeed EU (SIM)"
    exact_goals_top = 5
    fail_rate = 0.05
    team_names = {
        "INT": "Inter", "MIL": "Milan", "JUV": "Juventus", "MCI": "Man City", "MUN": "Man Utd",
        "TOT": "Tottenham", "BAY": "Bayern Munich", "ATM": "Atl. Madrid", "PSG": "PSG",
        "BMG": "Gladbach", "AJA": "Ajax", "SCP": "Sporting Lisbon", "BAR": "Barcelona",
        "RMA": "Real Madrid", "BVB": "Dortmund", "B04": "Leverkusen",
    }
    competition_names = {
        "ITA-SA": "Italy Serie A", "ENG-PL": "England Premier League", "ESP-LL": "Spain La Liga",
        "GER-BL": "Germany Bundesliga", "FRA-L1": "France Ligue 1", "NED-ED": "Netherlands Eredivisie",
        "POR-PL": "Portugal Primeira Liga", "UEFA-CL": "Champions League",
    }
    books = (
        SimBookmaker("ALFA", "Alfa Bet (SIM)", 0.045, stake_step=0.5, min_stake=1.0, max_stake_base=3000),
        SimBookmaker("BRAVO", "Bravo Sport (SIM)", 0.055, stake_step=1.0, min_stake=2.0, max_stake_base=1500, prematch_interval_s=60),
        SimBookmaker("CHARLIE", "Charlie Odds (SIM)", 0.035, max_stake_base=5000, prematch_interval_s=30, live_interval_s=4),
        SimBookmaker(
            "DELTA", "Delta Scommesse (SIM)", 0.065, stake_step=1.0, max_stake_base=1000, offers_live=False,
            prematch_interval_s=90, anomaly_rate=0.002,
            coverage=frozenset(MarketType) - {MarketType.ASIAN_HANDICAP, MarketType.CORRECT_SCORE},
        ),
        SimBookmaker("ECHO", "Echo Bet (SIM)", 0.05, stake_step=0.1, max_stake_base=2500, live_interval_s=8),
    )

    def to_raw(self, spec, sel, home, away):
        mt, per = spec.market_type, _A_PERIOD.get(spec.period)
        if per is None:
            return None
        x12 = {"HOME": "1", "DRAW": "X", "AWAY": "2"}
        if mt is MarketType.MATCH_1X2:
            return ("1X2", x12[sel], None, None, per)
        if mt is MarketType.DOUBLE_CHANCE:
            return ("Double Chance", {"HOME_DRAW": "1X", "HOME_AWAY": "12", "DRAW_AWAY": "X2"}[sel], None, None, per)
        if mt is MarketType.TOTALS:
            return ("Over/Under", sel.title(), spec.line, None, per)
        if mt is MarketType.TEAM_TOTALS:
            return (f"{spec.team.title()} Team Over/Under", sel.title(), spec.line, None, per)
        if mt is MarketType.BTTS:
            return ("Both Teams To Score", sel.title(), None, None, per)
        if mt is MarketType.EURO_HANDICAP:
            return ("European Handicap", x12[sel], spec.line, "HOME", per)
        if mt is MarketType.ASIAN_HANDICAP:
            if spec.line == 0:
                return None  # questo provider non espone Draw No Bet
            # linea dal punto di vista della selezione
            return ("Asian Handicap", x12[sel], spec.line if sel == "HOME" else -spec.line, sel, per)
        if mt is MarketType.CORRECT_SCORE:
            return ("Correct Score", sel, None, None, per)
        if mt is MarketType.ODD_EVEN:
            return ("Odd/Even", sel.title(), None, None, per)
        if mt is MarketType.EXACT_GOALS:
            return ("Exact Goals", sel, None, None, per)
        return None

    def extra_raw(self, match):
        # mercati/esiti non normalizzabili: devono andare in quarantena, non essere indovinati
        return [("Corners Over/Under", "Over", 9.5, None, "FT"), ("Correct Score", "Any Other", None, None, "FT")]


# ----------------------------------------------------------------------------- dialetto B
_B_PERIOD = {Period.FULL_TIME: "Full Time", Period.FIRST_HALF: "First Half"}


class SimExchangeHub(_SimOddsProvider, EventProvider):
    name = "sim_exchange_hub"
    display_name = "Exchange Hub (SIM)"
    exact_goals_top = 6
    fail_rate = 0.08
    team_names = {
        "INT": "Internazionale", "MUN": "Manchester Utd", "BAY": "Bayern München",
        "OM": "OM Marseille", "BMG": "Borussia M'gladbach", "PSG": "Paris Saint-Germain",
        "ATM": "Atletico Madrid", "AJA": "Ajax Amsterdam",
    }
    books = (
        SimBookmaker("FOXTROT", "Foxtrot Gaming (SIM)", 0.04, stake_step=0.5, max_stake_base=None),
        SimBookmaker("GOLF", "Golf Betting (SIM)", 0.06, stake_step=1.0, max_stake_base=None, prematch_interval_s=75, anomaly_rate=0.0015),
        SimBookmaker(
            "HOTEL", "Hotel Exchange (SIM)", 0.008, kind=BookmakerKind.EXCHANGE, commission=0.05,
            max_stake_base=800, live_interval_s=3, prematch_interval_s=20,
            coverage=frozenset({MarketType.MATCH_1X2, MarketType.TOTALS, MarketType.BTTS, MarketType.ASIAN_HANDICAP, MarketType.CORRECT_SCORE}),
        ),
        SimBookmaker("INDIA", "India Sportsbook (SIM)", 0.045, stake_step=0.5, settlement_profile="ABANDON_ALL_STAND", max_stake_base=None, anomaly_rate=0.0015),
        SimBookmaker(
            "JULIET", "Juliet Sharp (SIM)", 0.025, max_stake_base=None, prematch_interval_s=30, live_interval_s=4,
            coverage=frozenset({MarketType.MATCH_1X2, MarketType.TOTALS, MarketType.ASIAN_HANDICAP}),
        ),
    )

    def kickoff_reported(self, match):
        # alcune fonti riportano l'orario sfasato di qualche minuto
        return match.kickoff + timedelta(minutes=5) if seed_of("ko", match.match_id) % 4 == 0 else match.kickoff

    def to_raw(self, spec, sel, home, away):
        mt, per = spec.market_type, _B_PERIOD.get(spec.period)
        if per is None:
            return None
        if mt is MarketType.MATCH_1X2:
            return ("Match Result", {"HOME": home, "DRAW": "Draw", "AWAY": away}[sel], None, None, per)
        if mt is MarketType.DOUBLE_CHANCE:
            return ("Double Chance", {"HOME_DRAW": "Home or Draw", "HOME_AWAY": "Home or Away", "DRAW_AWAY": "Draw or Away"}[sel], None, None, per)
        if mt is MarketType.TOTALS:
            return ("Total Goals", f"{sel.title()} {spec.line:g}", None, None, per)
        if mt is MarketType.TEAM_TOTALS:
            return ("Team Total", sel.title(), spec.line, spec.team, per)
        if mt is MarketType.BTTS:
            return ("BTTS", sel.title(), None, None, per)
        if mt is MarketType.EURO_HANDICAP:
            # linea espressa sulla squadra ospite: home -1 == away +1
            return ("3-Way Handicap", sel.title(), -spec.line, "AWAY", per)
        if mt is MarketType.ASIAN_HANDICAP:
            if spec.line == 0:
                return ("Draw No Bet", sel.title(), None, None, per)
            return ("AH", sel.title(), spec.line, "HOME", per)
        if mt is MarketType.CORRECT_SCORE:
            return ("Correct Score", sel.replace("-", ":"), None, None, per)
        if mt is MarketType.EXACT_GOALS:
            return ("Exact Total Goals", sel, None, None, per)
        return None  # Pari/Dispari non offerto


def _factory(cls) -> Callable[[Settings], object]:
    return lambda settings: cls(settings)


register("sim_fixtures")(_factory(SimFixturesProvider))
register("sim_oddsfeed_eu")(_factory(SimOddsFeedEU))
register("sim_exchange_hub")(_factory(SimExchangeHub))
