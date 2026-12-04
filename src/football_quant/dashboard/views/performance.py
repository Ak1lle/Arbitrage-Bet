import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def render() -> None:
    st.title("Performance")
    with common.session() as s:
        common.banner(s)
        st.caption("Metriche teoriche dei segnali: nessuna scommessa è stata piazzata, quindi non esiste un risultato economico reale. "
                   "Il ROI indicato è il minimo garantito alle quote rilevate, se tutte le puntate fossero state accettate.")
        perf = Q.performance(s)
        if perf["signals"].empty:
            st.info("Nessun segnale registrato.")
            return
        a, b = st.columns(2)
        with a:
            st.subheader("Segnali per stato")
            common.table(perf["by_status"])
            st.subheader("Per fase")
            common.table(perf["by_phase"])
        with b:
            st.subheader("Opportunità rilevate (verificate e non)")
            common.table(perf["opportunities"])
            st.subheader("Motivi di revoca")
            common.table(perf["revocations"])
        st.subheader("Per tipo di mercato")
        common.table(perf["by_market"])
        st.subheader("Distribuzione del ROI netto minimo")
        st.bar_chart(perf["signals"]["ROI netto min"].mul(100).round(1).value_counts().sort_index())
