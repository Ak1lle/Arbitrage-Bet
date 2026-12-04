"""Testo delle notifiche (HTML per Telegram). Nessuna logica di business qui."""

from __future__ import annotations

from datetime import datetime
from html import escape as _escape


def escape(text: str) -> str:
    return _escape(text, quote=False)

from football_quant.core.enums import SignalEventType

_HEAD = {
    SignalEventType.CREATED: "🟢 NUOVO SEGNALE DI ARBITRAGGIO",
    SignalEventType.UPDATED: "🔄 SEGNALE AGGIORNATO",
    SignalEventType.REVOKED: "❌ SEGNALE REVOCATO",
    SignalEventType.EXPIRED: "⏳ SEGNALE SCADUTO",
}
_NATURE = {"SIMULATED": "DATI SIMULATI", "ESTIMATED": "DATI STIMATI"}
_PHASE = {"PRE_MATCH": "PRE-MATCH", "LIVE": "LIVE"}


def _t(dt: datetime | str) -> str:
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.strftime("%d/%m %H:%M:%S UTC")


def format_signal_message(
    event_type: SignalEventType,
    snapshot: dict,
    signal_id: str,
    match_label: str,
    competition: str,
    kickoff: datetime,
    reason: str,
    at: datetime,
) -> str:
    nature = snapshot.get("data_nature", "?")
    tag = "" if nature == "REAL" else f" [{_NATURE.get(nature, escape(nature))}]"
    lines = [
        f"<b>{_HEAD[event_type]}</b>{tag}",
        f"⚽ <b>{escape(match_label)}</b> — {escape(competition)}",
        f"🕒 Calcio d'inizio {_t(kickoff)} · {_PHASE.get(snapshot.get('phase', ''), snapshot.get('phase', ''))}",
        f"📊 {escape(snapshot['market'])}",
    ]
    if event_type in (SignalEventType.CREATED, SignalEventType.UPDATED):
        lines.append("")
        for leg in snapshot["legs"]:
            comm = f" (comm. {leg['commission']:.0%})" if leg.get("commission") else ""
            lines.append(
                f"• {escape(leg['selection_label'])} @ <b>{leg['price']:.2f}</b> — {escape(leg['bookmaker'])}{comm}"
                f" — puntata {leg['stake_rounded']:.2f}"
            )
        lines += [
            "",
            f"💰 ROI teorico minimo: <b>{snapshot['roi']:.2%}</b> · profitto minimo {snapshot['profit']:.2f} su {snapshot['total_stake']:.2f} unità",
            f"Σ 1/quota = {snapshot['implied_sum']:.4f} · margine {snapshot['margin']:.2%} · qualità dati {snapshot['quality_score']:.0f}/100",
            f"⏳ Valido fino a: <b>{_t(snapshot['valid_until'])}</b>",
        ]
    lines += [
        f"Stato: <b>{escape(snapshot['status'])}</b> (v{snapshot['version']}) · ID {escape(signal_id)}",
        f"ℹ️ {escape(reason)}",
        f"<i>{_t(at)} · Solo informativo: nessuna scommessa viene piazzata. Verificare quote, limiti e regolamenti sul sito del bookmaker prima di qualsiasi decisione.</i>",
    ]
    return "\n".join(lines)
