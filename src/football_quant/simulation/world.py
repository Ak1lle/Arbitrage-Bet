"""Mondo simulato deterministico (seed + tempo).

Contiene la "verità" che i provider simulati espongono in modo imperfetto: forze delle squadre,
calendario, gol minuto per minuto e probabilità corrette di ogni mercato in ogni istante.
Tutto ciò che esce da qui è marcato SIMULATED a valle.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

import numpy as np

from football_quant.core.enums import EventPhase, Period
from football_quant.markets.settlement import settle
from football_quant.markets.spec import MarketSpec
from football_quant.reference.registry import load_reference

GRID = 12  # gol massimi per squadra nella matrice dei punteggi
HALF_TIME_START, HALF_TIME_END, FULL_DURATION = 45, 60, 105  # minuti reali dal calcio d'inizio
FIRST_HALF_SHARE = 0.45


def seed_of(*parts: object) -> int:
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:8], "big")


def rng(*parts: object) -> np.random.Generator:
    return np.random.default_rng(seed_of(*parts))


@dataclass(frozen=True)
class SimTeam:
    code: str
    name: str
    country: str
    attack: float
    defense: float


@dataclass(frozen=True)
class SimMatch:
    match_id: str
    competition_code: str
    home: SimTeam
    away: SimTeam
    kickoff: datetime
    lam_home: float
    lam_away: float
    goals: tuple[tuple[int, str], ...]  # (minuto di gioco 1..90, "H"/"A")
    postponed: bool = False


@dataclass(frozen=True)
class MatchState:
    phase: EventPhase
    minute: int | None  # minuto di gioco (0..90)
    home_score: int
    away_score: int
    last_goal_real_minute: float | None  # minuti reali dal calcio d'inizio dell'ultimo gol


def game_minute(real_minutes: float) -> int:
    if real_minutes < HALF_TIME_START:
        return int(real_minutes)
    if real_minutes < HALF_TIME_END:
        return 45
    return min(90, int(45 + real_minutes - HALF_TIME_END))


def real_minute(game_min: int) -> float:
    return float(game_min) if game_min <= 45 else float(game_min - 45 + HALF_TIME_END)


class SimWorld:
    def __init__(self, seed: int, base_time: datetime, matches_per_competition: int = 4) -> None:
        self.seed = seed
        self.base_time = base_time.replace(minute=0, second=0, microsecond=0)
        ref = load_reference()
        self.competitions = {c["code"]: c for c in ref["competitions"]}
        self.teams: dict[str, SimTeam] = {}
        for t in ref["teams"]:
            r = rng(seed, "team", t["code"])
            self.teams[t["code"]] = SimTeam(
                t["code"], t["name"], t["country"], attack=float(r.normal(0, 0.2)), defense=float(r.normal(0, 0.15))
            )
        self.matches = self._schedule(matches_per_competition)
        self.by_id = {m.match_id: m for m in self.matches}

    # ------------------------------------------------------------------ calendario
    def _schedule(self, per_comp: int) -> list[SimMatch]:
        matches: list[SimMatch] = []
        n = 0
        for code, comp in self.competitions.items():
            r = rng(self.seed, "schedule", code)
            if comp["country"] == "EU":
                pool = [t for t in self.teams.values() if t.country in ("IT", "EN", "ES", "DE", "FR")]
            else:
                pool = [t for t in self.teams.values() if t.country == comp["country"]]
            order = r.permutation(len(pool))
            pairs = [(pool[order[i]], pool[order[i + 1]]) for i in range(0, len(order) - 1, 2)][:per_comp]
            for i, (home, away) in enumerate(pairs):
                n += 1
                # il primo incontro di ogni competizione è già iniziato: dati live dal primo ciclo
                if i == 0:
                    offset_min = -int(r.integers(10, 70))
                else:
                    offset_min = int(r.integers(1, 72)) * 30 - 15
                kickoff = self.base_time + timedelta(minutes=offset_min)
                kickoff = kickoff.replace(second=0, microsecond=0)
                mu = math.log(1.2)
                lam_h = math.exp(mu + 0.2 + home.attack - away.defense)
                lam_a = math.exp(mu + away.attack - home.defense)
                gr = rng(self.seed, "goals", n)
                goals = [(int(gr.integers(1, 91)), "H") for _ in range(int(gr.poisson(lam_h)))]
                goals += [(int(gr.integers(1, 91)), "A") for _ in range(int(gr.poisson(lam_a)))]
                postponed = code == "POR-PL" and i == per_comp - 1
                matches.append(
                    SimMatch(f"{self.base_time:%Y%m%d%H}-M{n:04d}", code, home, away, kickoff, lam_h, lam_a, tuple(sorted(goals)), postponed)
                )
        return matches

    # ------------------------------------------------------------------ stato
    def state(self, m: SimMatch, t: datetime) -> MatchState:
        if m.postponed:
            return MatchState(EventPhase.POSTPONED, None, 0, 0, None)
        elapsed = (t - m.kickoff).total_seconds() / 60.0
        if elapsed < 0:
            return MatchState(EventPhase.PRE_MATCH, None, 0, 0, None)
        if elapsed >= FULL_DURATION:
            h = sum(1 for _, s in m.goals if s == "H")
            return MatchState(EventPhase.FINISHED, 90, h, len(m.goals) - h, None)
        gm = game_minute(elapsed)
        scored = [(mi, s) for mi, s in m.goals if mi <= gm]
        h = sum(1 for _, s in scored if s == "H")
        last = real_minute(scored[-1][0]) if scored else None
        return MatchState(EventPhase.LIVE, gm, h, len(scored) - h, last)

    def first_half_score(self, m: SimMatch, upto_minute: int) -> tuple[int, int]:
        g = [(mi, s) for mi, s in m.goals if mi <= min(45, upto_minute)]
        h = sum(1 for _, s in g if s == "H")
        return h, len(g) - h

    # ------------------------------------------------------------------ probabilità
    def score_matrix(self, m: SimMatch, t: datetime, period: Period) -> np.ndarray | None:
        """Distribuzione del risultato finale del periodo, condizionata allo stato al tempo t."""
        st = self.state(m, t)
        if st.phase is EventPhase.PRE_MATCH:
            minute, h0, a0 = 0, 0, 0
        elif st.phase is EventPhase.LIVE:
            minute = st.minute or 0
            h0, a0 = st.home_score, st.away_score
        else:
            return None
        if period is Period.FULL_TIME:
            frac = max(0.0, (90 - minute) / 90)
            lh, la = m.lam_home * frac, m.lam_away * frac
        elif period is Period.FIRST_HALF:
            if minute >= 45:
                return None
            h0, a0 = self.first_half_score(m, minute)
            frac = (45 - minute) / 45
            lh, la = m.lam_home * FIRST_HALF_SHARE * frac, m.lam_away * FIRST_HALF_SHARE * frac
        else:
            return None
        return _matrix(round(lh, 4), round(la, 4), h0, a0)

    def fair_odds(self, matrix: np.ndarray, spec: MarketSpec, selection: str) -> float | None:
        """Quota equa: ritorno atteso = 1 includendo rimborsi e mezze vincite."""
        win, refund = settle_vectors(spec, selection)
        flat = matrix.ravel()
        a = float(flat @ win)
        b = float(flat @ refund)
        if a < 1e-3 or b >= 1 - 1e-9:
            return None
        return (1.0 - b) / a


@lru_cache(maxsize=4096)
def _matrix(lh: float, la: float, h0: int, a0: int) -> np.ndarray:
    ks = np.arange(GRID + 1)
    ph = np.array([math.exp(-lh) * lh**k / math.factorial(k) for k in ks])
    pa = np.array([math.exp(-la) * la**k / math.factorial(k) for k in ks])
    remaining = np.outer(ph, pa)
    remaining /= remaining.sum()
    out = np.zeros((GRID + 1, GRID + 1))
    out[h0:, a0:] = remaining[: GRID + 1 - h0, : GRID + 1 - a0]
    total = out.sum()
    return out / total if total > 0 else out


@lru_cache(maxsize=4096)
def settle_vectors(spec: MarketSpec, selection: str) -> tuple[np.ndarray, np.ndarray]:
    win = np.zeros((GRID + 1) * (GRID + 1))
    refund = np.zeros_like(win)
    i = 0
    for h in range(GRID + 1):
        for a in range(GRID + 1):
            o = settle(spec, selection, h, a)
            win[i], refund[i] = o.win, o.refund
            i += 1
    return win, refund
