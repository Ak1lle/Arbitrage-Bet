import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def render() -> None:
    st.title("Overview")
    with common.session() as s:
        common.banner(s)
        cyc = Q.last_cycle(s)
        sig = Q.signals(s)
        c = st.columns(5)
        c[0].metric("Segnali aperti", len(sig))
        c[1].metric("Live", int((sig["Fase"] == "LIVE").sum()) if not sig.empty else 0)
        c[2].metric("Pre-match", int((sig["Fase"] == "PRE_MATCH").sum()) if not sig.empty else 0)
        stats = cyc.stats if cyc else {}
        c[3].metric("Opportunità ultimo ciclo", f"{stats.get('verified', 0)} / {stats.get('opportunities', 0)}", help="verificate / rilevate (S < 1)")
        c[4].metric("Eventi monitorati", stats.get("events", 0))
        st.subheader("Migliori segnali aperti")
        common.table(sig.head(10)[["ID", "Partita", "Fase", "Mercato", "Bookmaker", "Quote", "ROI netto min", "Qualità", "Aggiornato", "Scadenza"]] if not sig.empty else sig)
        st.subheader("Stato dei provider")
        common.table(Q.provider_runs(s))
        st.subheader("Quarantena (dati non identificati o non normalizzabili)")
        common.table(Q.quarantine(s, limit=20))
