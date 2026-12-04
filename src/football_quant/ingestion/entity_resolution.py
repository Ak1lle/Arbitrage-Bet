"""Identificazione di squadre e competizioni (riuso adattato dal prototipo v0.1).

Ordine: alias esatto normalizzato → somiglianza testuale con soglia e distacco minimo dal secondo
candidato → altrimenti non risolto (quarantena). La ricerca è limitata alle squadre del paese della
competizione (tutte per le coppe europee). Le corrispondenze per somiglianza diventano alias della
fonte con metodo FUZZY e la loro confidenza. Nessuna squadra viene creata.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.enums import AliasMethod
from football_quant.core.text import normalize_name
from football_quant.db.models import Competition, Team, TeamAlias


@dataclass(frozen=True)
class Resolution:
    entity_id: int | None
    confidence: float
    method: str
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.entity_id is not None


class TeamResolver:
    def __init__(self, session: Session, min_ratio: float = 0.88, min_gap: float = 0.05) -> None:
        self.session = session
        self.min_ratio, self.min_gap = min_ratio, min_gap
        self.teams = {t.id: t for t in session.scalars(select(Team))}
        self.aliases: list[TeamAlias] = list(session.scalars(select(TeamAlias)))

    def _scope(self, country: str | None) -> set[int]:
        return {tid for tid, t in self.teams.items() if country in (None, "EU") or t.country == country}

    def resolve(self, raw: str, source: str, country: str | None, now: datetime) -> Resolution:
        norm = normalize_name(raw)
        scope = self._scope(country)
        usable = [a for a in self.aliases if a.team_id in scope and a.source_code in ("*", source)]
        exact = {a.team_id for a in usable if a.alias_normalized == norm}
        if len(exact) == 1:
            tid = next(iter(exact))
            conf = max(float(a.confidence) for a in usable if a.team_id == tid and a.alias_normalized == norm)
            return Resolution(tid, conf, "ALIAS")
        if len(exact) > 1:
            return Resolution(None, 0.0, "AMBIGUOUS", f"alias {raw!r} associato a più squadre")
        best: dict[int, float] = {}
        for a in usable:
            r = SequenceMatcher(None, norm, a.alias_normalized).ratio()
            best[a.team_id] = max(best.get(a.team_id, 0.0), r)
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        if ranked:
            top_id, top = ranked[0]
            second = ranked[1][1] if len(ranked) > 1 else 0.0
            if top >= self.min_ratio and top - second >= self.min_gap:
                alias = TeamAlias(team_id=top_id, alias=raw, alias_normalized=norm, source_code=source,
                                  method=AliasMethod.FUZZY, confidence=Decimal(str(round(top, 3))), created_at=now)
                self.session.add(alias)
                self.aliases.append(alias)
                return Resolution(top_id, round(top, 3), "FUZZY")
            return Resolution(None, top, "UNRESOLVED",
                              f"{raw!r}: miglior candidato {self.teams[top_id].canonical_name!r} ({top:.2f}) "
                              "sotto soglia o ambiguo")
        return Resolution(None, 0.0, "UNRESOLVED", f"{raw!r}: nessun candidato")


class CompetitionResolver:
    def __init__(self, session: Session) -> None:
        self.index: dict[str, int] = {}
        self.by_id: dict[int, Competition] = {}
        for c in session.scalars(select(Competition)):
            self.by_id[c.id] = c
            for name in [c.name, c.code, *(c.aliases or [])]:
                self.index.setdefault(normalize_name(name), c.id)

    def resolve(self, raw: str) -> Resolution:
        cid = self.index.get(normalize_name(raw))
        if cid is None:
            return Resolution(None, 0.0, "UNRESOLVED", f"competizione {raw!r} non nel registro")
        return Resolution(cid, 1.0, "ALIAS")
