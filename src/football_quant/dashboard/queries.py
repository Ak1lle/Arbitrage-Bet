"""Query in sola lettura per la dashboard (restituiscono DataFrame pandas).

Il tempo di riferimento per età e scadenze è l'istante dell'ultimo ciclo registrato: con dati
simulati l'orologio della simulazione può differire dall'ora reale.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, aliased

from football_quant.core.enums import SignalStatus
from football_quant.db.models import (
    ArbitrageOpportunity,
    Bookmaker,
    Competition,
    Cycle,
    Event,
    EventSourceRef,
    IngestionRun,
    Market,
    Notification,
    OddsCurrent,
    Quarantine,
    Signal,
    SignalHistory,
    Team,
)

OPEN = [str(SignalStatus.ACTIVE), str(SignalStatus.UPDATED)]


def last_cycle(s: Session) -> Cycle | None:
    return s.scalar(select(Cycle).order_by(Cycle.id.desc()).limit(1))


def reference_time(s: Session) -> datetime | None:
    c = last_cycle(s)
    return c.started_at if c else None


def _event_names():
    home, away = aliased(Team), aliased(Team)
    return home, away


def provider_runs(s: Session) -> pd.DataFrame:
    sub = select(IngestionRun.source, IngestionRun.kind, func.max(IngestionRun.id).label("mid")).group_by(IngestionRun.source, IngestionRun.kind).subquery()
    rows = s.execute(select(IngestionRun).join(sub, IngestionRun.id == sub.c.mid)).scalars().all()
    ok_rate = dict(
        s.execute(
            select(IngestionRun.source, func.avg(case((IngestionRun.status == "OK", 1.0), else_=0.0)))
            .group_by(IngestionRun.source)
        ).all()
    )
    return pd.DataFrame([
        {"Provider": r.source, "Tipo": r.kind, "Stato": r.status, "Ultimo tentativo": r.started_at,
         "Ricevuti": r.items_in, "Salvati": r.items_stored, "Scartati": r.items_rejected,
         "Disponibilità storica": ok_rate.get(r.source), "Errore": r.error or "", "Natura dati": r.data_nature}
        for r in rows
    ])


def signals(s: Session, phase: str | None = None, open_only: bool = True, limit: int | None = None) -> pd.DataFrame:
    home, away = _event_names()
    q = (
        select(Signal, Competition.name, home.name, away.name, Event.kickoff_utc, Event.minute, Event.home_score, Event.away_score)
        .join(Event, Signal.event_id == Event.id)
        .join(Competition, Event.competition_id == Competition.id)
        .join(home, Event.home_team_id == home.id)
        .join(away, Event.away_team_id == away.id)
    )
    if open_only:
        q = q.where(Signal.status.in_(OPEN))
    if phase:
        q = q.where(Signal.phase == phase)
    q = q.order_by(Signal.updated_at.desc())
    if limit:
        q = q.limit(limit)
    out = []
    for sig, comp, hn, an, ko, minute, hs, as_ in s.execute(q):
        live = f"{minute}' {hs}-{as_}" if minute is not None and hs is not None else ""
        out.append({
            "ID": sig.id, "Partita": f"{hn} – {an}", "Competizione": comp, "Calcio d'inizio": ko, "Live": live,
            "Mercato": sig.market_label, "Bookmaker": " / ".join(leg["bookmaker_code"] for leg in sig.legs),
            "Quote": " / ".join(f"{leg['price']:.2f}" for leg in sig.legs), "Σ 1/quota": sig.implied_sum,
            "Margine": sig.margin, "ROI netto min": sig.roi, "Profitto min": sig.profit, "Capitale": sig.total_stake,
            "Qualità": sig.quality_score, "Stato": sig.status, "Versione": sig.version, "Fase": sig.phase,
            "Creato": sig.created_at, "Aggiornato": sig.updated_at, "Scadenza": sig.valid_until, "Chiuso": sig.closed_at,
            "Motivazione": sig.reason, "Natura": sig.data_nature, "_legs": sig.legs, "_opp": sig.opportunity_id,
        })
    df = pd.DataFrame(out)
    if not df.empty and open_only:
        df = df.sort_values(["ROI netto min", "Qualità", "Aggiornato"], ascending=[False, False, False]).reset_index(drop=True)
    return df


def opportunity(s: Session, opp_id: int) -> ArbitrageOpportunity | None:
    return s.get(ArbitrageOpportunity, opp_id)


def cycle_opportunities(s: Session, phase: str | None = None, cycle_id: int | None = None) -> pd.DataFrame:
    if cycle_id is None:
        c = last_cycle(s)
        if c is None:
            return pd.DataFrame()
        cycle_id = c.id
    home, away = _event_names()
    q = (
        select(ArbitrageOpportunity, home.name, away.name, Competition.name)
        .join(Event, ArbitrageOpportunity.event_id == Event.id)
        .join(Competition, Event.competition_id == Competition.id)
        .join(home, Event.home_team_id == home.id)
        .join(away, Event.away_team_id == away.id)
        .where(ArbitrageOpportunity.cycle_id == cycle_id)
    )
    if phase:
        q = q.where(ArbitrageOpportunity.phase == phase)
    rows = []
    for o, hn, an, comp in s.execute(q):
        fails = [c for c in o.checks if c["status"] == "FAIL"]
        rows.append({
            "Opp": o.id, "Partita": f"{hn} – {an}", "Competizione": comp, "Mercato": o.market_label, "Stato": o.status,
            "Σ 1/quota": o.implied_sum, "ROI lordo": o.roi_gross, "ROI netto min": o.min_roi, "Qualità": o.quality_score,
            "Controlli falliti": "; ".join(f"{c['name']}: {c['detail']}" for c in fails), "Rilevata": o.detected_at,
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["Stato", "ROI netto min", "Qualità"], ascending=[False, False, False]).reset_index(drop=True)
    return df


def matches(s: Session) -> pd.DataFrame:
    home, away = _event_names()
    n_quotes = dict(s.execute(select(OddsCurrent.event_id, func.count()).where(OddsCurrent.status == "AVAILABLE").group_by(OddsCurrent.event_id)).all())
    n_open = dict(s.execute(select(Signal.event_id, func.count()).where(Signal.status.in_(OPEN)).group_by(Signal.event_id)).all())
    refs: dict[str, list[str]] = {}
    for r in s.scalars(select(EventSourceRef)):
        refs.setdefault(r.event_id, []).append(f"{r.source}: {r.raw_home} – {r.raw_away} ({r.confidence:.2f})")
    rows = []
    for ev, comp, country, hn, an in s.execute(
        select(Event, Competition.name, Competition.country, home.name, away.name)
        .join(Competition, Event.competition_id == Competition.id)
        .join(home, Event.home_team_id == home.id)
        .join(away, Event.away_team_id == away.id)
        .order_by(Event.kickoff_utc)
    ):
        rows.append({
            "Evento": ev.id, "Competizione": comp, "Paese": country, "Partita": f"{hn} – {an}", "Calcio d'inizio": ev.kickoff_utc,
            "Fase": ev.phase, "Minuto": ev.minute, "Punteggio": f"{ev.home_score}-{ev.away_score}" if ev.home_score is not None else "",
            "Quote disponibili": n_quotes.get(ev.id, 0), "Segnali aperti": n_open.get(ev.id, 0),
            "Fonti": len(refs.get(ev.id, [])), "Nomi per fonte": " | ".join(refs.get(ev.id, [])), "Natura": ev.data_nature,
        })
    return pd.DataFrame(rows)


def event_board(s: Session, event_id: str) -> pd.DataFrame:
    rows = s.execute(
        select(Market.label, OddsCurrent.selection, Bookmaker.code, OddsCurrent.price, OddsCurrent.status,
               OddsCurrent.max_stake, OddsCurrent.source_updated_at, OddsCurrent.source)
        .join(Market, OddsCurrent.market_id == Market.id).join(Bookmaker, OddsCurrent.bookmaker_id == Bookmaker.id)
        .where(OddsCurrent.event_id == event_id)
    ).all()
    return pd.DataFrame(rows, columns=["Mercato", "Esito", "Bookmaker", "Quota", "Stato", "Max puntata", "Aggiornata", "Fonte"])


def bookmakers(s: Session, ref: datetime | None) -> pd.DataFrame:
    stats = {
        r.bookmaker_id: r
        for r in s.execute(
            select(OddsCurrent.bookmaker_id, func.count().label("n"),
                   func.sum(case((OddsCurrent.status == "AVAILABLE", 1), else_=0)).label("avail"),
                   func.max(OddsCurrent.source_updated_at).label("last"),
                   func.sum(case((OddsCurrent.max_stake.is_(None), 0), else_=1)).label("with_limits"))
            .group_by(OddsCurrent.bookmaker_id)
        )
    }
    legs_count: dict[str, int] = {}
    for (legs,) in s.execute(select(Signal.legs)):
        for leg in legs:
            legs_count[leg["bookmaker_code"]] = legs_count.get(leg["bookmaker_code"], 0) + 1
    overround = _overround_1x2(s)
    rows = []
    for b in s.scalars(select(Bookmaker).order_by(Bookmaker.code)):
        st = stats.get(b.id)
        last = st.last if st else None
        rows.append({
            "Codice": b.code, "Nome": b.name, "Tipo": b.kind, "Fonte": b.source, "Commissione": b.commission_rate,
            "Taglio puntata": b.stake_step, "Regolamento": b.settlement_profile, "Quote": st.n if st else 0,
            "Disponibili": st.avail if st else 0, "Con limiti": st.with_limits if st else 0,
            "Ultimo aggiornamento": last, "Età (s)": (ref - last).total_seconds() if (ref and last) else None,
            "Margine medio 1X2": overround.get(b.id), "Presenze nei segnali": legs_count.get(b.code, 0), "Natura": b.data_nature,
        })
    return pd.DataFrame(rows)


def _overround_1x2(s: Session) -> dict[int, float]:
    rows = s.execute(
        select(OddsCurrent.bookmaker_id, OddsCurrent.event_id, func.sum(1.0 / OddsCurrent.price), func.count())
        .join(Market, OddsCurrent.market_id == Market.id)
        .where(Market.key == "MATCH_1X2|FT|-|-|REGULAR_TIME", OddsCurrent.status == "AVAILABLE")
        .group_by(OddsCurrent.bookmaker_id, OddsCurrent.event_id)
    ).all()
    acc: dict[int, list[float]] = {}
    for bm, _, total, n in rows:
        if n == 3:
            acc.setdefault(bm, []).append(total - 1.0)
    return {bm: sum(v) / len(v) for bm, v in acc.items()}


def history(s: Session, signal_id: str) -> pd.DataFrame:
    rows = s.execute(select(SignalHistory).where(SignalHistory.signal_id == signal_id).order_by(SignalHistory.id)).scalars()
    return pd.DataFrame([{"Quando": h.at, "Evento": h.event_type, "Stato": h.status_after, "Versione": h.version,
                          "ROI": h.snapshot.get("roi"), "Motivo": h.reason} for h in rows])


def performance(s: Session) -> dict[str, pd.DataFrame]:
    df = signals(s, open_only=False)
    out: dict[str, pd.DataFrame] = {"signals": df}
    if df.empty:
        return out
    end = df["Chiuso"].fillna(df["Aggiornato"])
    df["Durata (s)"] = (pd.to_datetime(end, utc=True) - pd.to_datetime(df["Creato"], utc=True)).dt.total_seconds()
    out["by_status"] = df.groupby("Stato").size().rename("Segnali").reset_index()
    out["by_phase"] = df.groupby("Fase").agg(Segnali=("ID", "count"), ROI_medio=("ROI netto min", "mean"),
                                            Durata_media_s=("Durata (s)", "mean")).reset_index()
    df["Tipo mercato"] = df["Mercato"].str.replace(r" [-+]?\d.*$", "", regex=True).str.replace(r" \[.*$", "", regex=True)
    out["by_market"] = df.groupby("Tipo mercato").agg(Segnali=("ID", "count"), ROI_medio=("ROI netto min", "mean")).reset_index().sort_values("Segnali", ascending=False)
    reasons = df[df["Stato"] == "REVOKED"]["Motivazione"].str.extract(r"^(?:Condizioni non più valide: )?([A-Z_]+|Arbitraggio non più presente)")[0]
    out["revocations"] = reasons.value_counts().rename_axis("Motivo").reset_index(name="Revoche")
    rows = s.execute(select(ArbitrageOpportunity.status, func.count(), func.avg(ArbitrageOpportunity.min_roi)).group_by(ArbitrageOpportunity.status)).all()
    out["opportunities"] = pd.DataFrame(rows, columns=["Stato", "Opportunità", "ROI netto min medio"])
    return out


def quarantine(s: Session, limit: int = 200) -> pd.DataFrame:
    rows = s.scalars(select(Quarantine).order_by(Quarantine.last_seen_at.desc()).limit(limit))
    return pd.DataFrame([{"Fonte": q.source, "Tipo": q.kind, "Motivo": q.reason, "Dettaglio": q.detail,
                          "Occorrenze": q.occurrences, "Ultima volta": q.last_seen_at} for q in rows])


def notifications(s: Session, limit: int = 50) -> pd.DataFrame:
    rows = s.scalars(select(Notification).order_by(Notification.id.desc()).limit(limit))
    return pd.DataFrame([{"ID": n.id, "Segnale": n.signal_id, "Stato": n.status, "Tentativi": n.attempts,
                          "Creato": n.created_at, "Inviato": n.sent_at, "Errore": n.error or "", "Testo": n.text} for n in rows])


def data_nature_summary(s: Session) -> dict[str, int]:
    out: dict[str, int] = {}
    for nature, n in s.execute(select(OddsCurrent.data_nature, func.count()).group_by(OddsCurrent.data_nature)):
        out[nature] = n
    return out
