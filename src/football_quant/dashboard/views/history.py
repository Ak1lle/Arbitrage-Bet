import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def render() -> None:
    st.title("Historical Signals")
    with common.session() as s:
        common.banner(s)
        df = Q.signals(s, open_only=False)
        if df.empty:
            st.info("Nessun segnale registrato.")
            return
        status = st.multiselect("Stato", ["ACTIVE", "UPDATED", "REVOKED", "EXPIRED"])
        phase = st.multiselect("Fase", ["PRE_MATCH", "LIVE"])
        if status:
            df = df[df["Stato"].isin(status)]
        if phase:
            df = df[df["Fase"].isin(phase)]
        st.caption("Tutti i segnali sono conservati, inclusi quelli revocati e scaduti, con la motivazione.")
        common.table(df)
        if not df.empty:
            choice = st.selectbox("Dettaglio", df["ID"] + " · " + df["Partita"] + " · " + df["Stato"])
            common.signal_detail(s, df[df["ID"] == choice.split(" · ")[0]].iloc[0])
