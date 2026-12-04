import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def render() -> None:
    st.title("Matches")
    with common.session() as s:
        common.banner(s)
        df = Q.matches(s)
        if df.empty:
            st.info("Nessun evento.")
            return
        comps = st.multiselect("Competizioni", sorted(df["Competizione"].unique()))
        phases = st.multiselect("Fase", sorted(df["Fase"].unique()))
        if comps:
            df = df[df["Competizione"].isin(comps)]
        if phases:
            df = df[df["Fase"].isin(phases)]
        common.table(df)
        if not df.empty:
            ev = st.selectbox("Quote correnti dell'evento", df["Evento"] + " · " + df["Partita"])
            board = Q.event_board(s, ev.split(" · ")[0])
            if not board.empty:
                market = st.selectbox("Mercato", sorted(board["Mercato"].unique()))
                st.dataframe(board[board["Mercato"] == market], hide_index=True, width="stretch")
