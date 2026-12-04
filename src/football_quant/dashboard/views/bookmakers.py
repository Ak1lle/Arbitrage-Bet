import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q


def render() -> None:
    st.title("Bookmakers")
    with common.session() as s:
        common.banner(s)
        st.caption("Margine medio 1X2 = Σ(1/quota) − 1 sulle partite con tutti e 3 gli esiti disponibili. "
                   "Regolamenti diversi non vengono mai combinati nello stesso arbitraggio.")
        common.table(Q.bookmakers(s, Q.reference_time(s)))
