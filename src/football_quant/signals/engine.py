"""Signal Engine: ciclo di vita dei segnali di arbitraggio.

    (nessuno) ──opportunità VERIFIED──▶ ACTIVE ──quote/ROI cambiano──▶ UPDATED (versione+1)
                                          │                            │
                                          ├── condizioni non più valide ─▶ REVOKED   (con motivo)
                                          └── scadenza superata ────────▶ EXPIRED

Chiave del segnale: evento + fase (pre-match/live) + insieme di esiti. I bookmaker possono
cambiare tra una versione e l'altra (UPDATED). Ogni transizione è scritta in `signal_history`
(append-only) e genera una notifica nell'outbox. Nessun segnale viene cancellato.

Scadenza (valid_until) = il minimo tra:
- ora + TTL del segnale (pre-match / live);
- per ogni quota: timestamp di aggiornamento + età massima ammessa (oltre, la quota è obsoleta);
- per il pre-match: calcio d'inizio − margine di sicurezza.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.arbitrage.detector import leg_input, max_age_for
from football_quant.arbitrage.models import EventContext, Opportunity
from football_quant.core.enums import CheckStatus, EventPhase, OpportunityStatus, SignalEventType, SignalStatus
from football_quant.core.settings import Settings
from football_quant.db.models import Signal, SignalHistory
from football_quant.markets.labels import selection_label


@dataclass
class PersistedOpportunity:
    opp: Opportunity
    row_id: int


def signal_key(opp: Opportunity) -> str:
    return f"{opp.event.event_id}|{opp.phase}|{opp.cover.key}"


def valid_until(opp: Opportunity, now: datetime, settings: Settings) -> datetime:
    live = opp.phase is EventPhase.LIVE
    ttl = settings.signal_ttl_live_s if live else settings.signal_ttl_prematch_s
    max_age = max_age_for(opp.phase, settings)
    limits = [now + timedelta(seconds=ttl)]
    limits += [q.source_updated_at + timedelta(seconds=max_age) for q in opp.legs if q.source_updated_at]
    if not live:
        limits.append(opp.event.kickoff_utc - timedelta(seconds=settings.prematch_cutoff_s))
    return min(limits)


def legs_snapshot(opp: Opportunity) -> list[dict]:
    calc = opp.calc
    out = []
    for q, stake, rounded in zip(opp.legs, calc.stakes, calc.stakes_rounded):
        out.append({
            "bookmaker_code": q.bookmaker_code,
            "bookmaker": q.bookmaker_name,
            "market": q.spec.label,
            "market_key": q.spec.key,
            "selection": q.selection,
            "selection_label": selection_label(q.spec, q.selection, opp.event.home_name, opp.event.away_name),
            "price": q.price,
            "effective_price": round(leg_input(q).effective, 4),
            "commission": q.commission,
            "stake": round(stake, 4),
            "stake_rounded": rounded,
            "max_stake": q.max_stake,
            "min_stake": q.min_stake,
            "updated_at": q.source_updated_at.isoformat() if q.source_updated_at else None,
            "source": q.source,
        })
    return out


def _signature(legs: list[dict]) -> tuple:
    return tuple((leg["bookmaker_code"], leg["market_key"], leg["selection"], leg["price"]) for leg in legs)


def _describe_change(old: list[dict], new: list[dict], old_roi: float, new_roi: float) -> str:
    parts = []
    for o, n in zip(old, new):
        if o["bookmaker_code"] != n["bookmaker_code"]:
            parts.append(f"{n['selection_label']}: {o['bookmaker_code']} {o['price']:.2f} → {n['bookmaker_code']} {n['price']:.2f}")
        elif o["price"] != n["price"]:
            parts.append(f"{n['selection_label']} ({n['bookmaker_code']}): {o['price']:.2f} → {n['price']:.2f}")
    parts.append(f"ROI minimo {old_roi:.2%} → {new_roi:.2%}")
    return "Aggiornamento: " + "; ".join(parts)


def _snapshot(sig: Signal) -> dict:
    return {
        "status": sig.status, "version": sig.version, "market": sig.market_label, "legs": sig.legs,
        "implied_sum": sig.implied_sum, "margin": sig.margin, "roi": sig.roi, "profit": sig.profit,
        "total_stake": sig.total_stake, "valid_until": sig.valid_until.isoformat(), "quality_score": sig.quality_score,
        "data_nature": sig.data_nature, "phase": sig.phase,
    }


class SignalEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _history(self, session: Session, sig: Signal, event_type: SignalEventType, now: datetime, reason: str) -> SignalHistory:
        h = SignalHistory(signal_id=sig.id, event_type=str(event_type), status_after=sig.status, version=sig.version,
                          at=now, reason=reason, snapshot=_snapshot(sig))
        session.add(h)
        session.flush()
        return h

    def process(
        self,
        session: Session,
        persisted: list[PersistedOpportunity],
        events: dict[str, EventContext],
        now: datetime,
    ) -> list[SignalHistory]:
        settings = self.settings
        out: list[SignalHistory] = []
        open_signals = {
            s.signal_key: s
            for s in session.scalars(select(Signal).where(Signal.status.in_([str(SignalStatus.ACTIVE), str(SignalStatus.UPDATED)])))
        }

        verified: dict[str, PersistedOpportunity] = {}
        unverified: dict[str, PersistedOpportunity] = {}
        for p in persisted:
            key = signal_key(p.opp)
            target = verified if p.opp.status is OpportunityStatus.VERIFIED else unverified
            if key not in target or p.opp.calc.min_roi > target[key].opp.calc.min_roi:
                target[key] = p

        for key, p in verified.items():
            opp = p.opp
            until = valid_until(opp, now, settings)
            sig = open_signals.pop(key, None)
            if until <= now:
                if sig is not None:  # condizioni temporali esaurite: scade
                    out.append(self._close(session, sig, SignalStatus.EXPIRED, now, "Scadenza raggiunta (finestra di validità esaurita)"))
                continue
            legs = legs_snapshot(opp)
            roi = opp.calc.min_roi
            warns = [c for c in opp.checks if c.status is CheckStatus.WARN]
            if sig is None:
                sid = "SIG-" + hashlib.sha1(f"{key}|{now.isoformat()}".encode()).hexdigest()[:12].upper()
                sig = Signal(
                    id=sid, signal_key=key, event_id=opp.event.event_id, opportunity_id=p.row_id, phase=str(opp.phase),
                    status=str(SignalStatus.ACTIVE), version=1, market_label=opp.cover.label, legs=legs,
                    implied_sum=opp.calc.implied_sum_gross, margin=opp.calc.margin_gross, roi=roi,
                    profit=opp.calc.min_profit, total_stake=opp.calc.total_stake_rounded,
                    quality_score=opp.quality_score, data_nature=str(opp.data_nature),
                    reason=(f"Arbitraggio verificato: S={opp.calc.implied_sum_gross:.4f}, ROI minimo netto {roi:.2%} "
                            f"dopo commissioni e arrotondamenti; {len(opp.checks)} controlli, {len(warns)} avvisi"
                            + (": " + "; ".join(c.detail for c in warns) if warns else "")),
                    created_at=now, updated_at=now, valid_until=until,
                )
                session.add(sig)
                session.flush()
                out.append(self._history(session, sig, SignalEventType.CREATED, now, sig.reason))
                continue
            changed = _signature(sig.legs) != _signature(legs) or abs(roi - sig.roi) >= settings.update_roi_threshold
            sig.valid_until = until
            sig.opportunity_id = p.row_id
            sig.quality_score = opp.quality_score
            if changed:
                reason = _describe_change(sig.legs, legs, sig.roi, roi)
                sig.legs, sig.roi, sig.profit = legs, roi, opp.calc.min_profit
                sig.implied_sum, sig.margin = opp.calc.implied_sum_gross, opp.calc.margin_gross
                sig.total_stake, sig.market_label = opp.calc.total_stake_rounded, opp.cover.label
                sig.status, sig.version, sig.updated_at, sig.reason = str(SignalStatus.UPDATED), sig.version + 1, now, reason
                out.append(self._history(session, sig, SignalEventType.UPDATED, now, reason))

        # segnali aperti senza opportunità verificata in questo ciclo
        for key, sig in open_signals.items():
            ev = events.get(sig.event_id)
            expired_reason = None
            if now >= sig.valid_until:
                expired_reason = "Scadenza raggiunta: quote non più confermate entro la finestra di validità"
            elif ev is None or ev.phase not in (EventPhase.PRE_MATCH, EventPhase.LIVE):
                expired_reason = f"Evento non più quotabile ({ev.phase if ev else 'non disponibile'})"
            elif sig.phase == str(EventPhase.PRE_MATCH) and ev.phase is EventPhase.LIVE:
                expired_reason = "Partita iniziata: il segnale pre-match è scaduto"
            if expired_reason:
                out.append(self._close(session, sig, SignalStatus.EXPIRED, now, expired_reason))
                continue
            p = unverified.get(key)
            if p is not None:
                reason = "Condizioni non più valide: " + "; ".join(f"{c.name}: {c.detail}" for c in p.opp.failed_checks)
            else:
                reason = "Arbitraggio non più presente: la somma delle probabilità implicite è tornata ≥ 1 o una quota non è più disponibile"
            out.append(self._close(session, sig, SignalStatus.REVOKED, now, reason))
        return out

    def _close(self, session: Session, sig: Signal, status: SignalStatus, now: datetime, reason: str) -> SignalHistory:
        sig.status, sig.reason, sig.updated_at, sig.closed_at = str(status), reason, now, now
        event_type = SignalEventType.EXPIRED if status is SignalStatus.EXPIRED else SignalEventType.REVOKED
        return self._history(session, sig, event_type, now, reason)
