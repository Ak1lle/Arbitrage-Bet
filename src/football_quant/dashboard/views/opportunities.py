import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def _render(phase: str, title: str) -> None:
    st.title(title)
    with common.session() as s:
        common.banner(s)
        sig = Q.signals(s, phase=phase)
        st.caption("Ordinamento: ROI netto minimo garantito, poi qualità dei dati, poi aggiornamento più recente.")
        common.table(sig, hide=("Motivazione", "Chiuso", "Fase", "Natura"))
        if not sig.empty:
            choice = st.selectbox("Dettaglio segnale", sig["ID"] + " · " + sig["Partita"] + " · " + sig["Mercato"])
            row = sig[sig["ID"] == choice.split(" · ")[0]].iloc[0]
            common.signal_detail(s, row)
        with st.expander("Tutte le opportunità rilevate nell'ultimo ciclo (incluse quelle non verificate)"):
            common.table(Q.cycle_opportunities(s, phase=phase))


def render_live() -> None:
    _render("LIVE", "Live Opportunities")


def render_prematch() -> None:
    _render("PRE_MATCH", "Pre-Match Opportunities")
