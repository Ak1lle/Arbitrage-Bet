"""Dashboard FOOTBALL QUANT. Avvio: `fq dashboard` oppure `streamlit run src/football_quant/dashboard/app.py`."""

import streamlit as st

from football_quant.dashboard.views import bookmakers, history, matches, opportunities, overview, performance, settings_view

st.set_page_config(page_title="FOOTBALL QUANT", page_icon="⚽", layout="wide")

pages = [
    st.Page(overview.render, title="Overview", url_path="overview", default=True),
    st.Page(opportunities.render_live, title="Live Opportunities", url_path="live"),
    st.Page(opportunities.render_prematch, title="Pre-Match Opportunities", url_path="prematch"),
    st.Page(matches.render, title="Matches", url_path="matches"),
    st.Page(bookmakers.render, title="Bookmakers", url_path="bookmakers"),
    st.Page(history.render, title="Historical Signals", url_path="history"),
    st.Page(performance.render, title="Performance", url_path="performance"),
    st.Page(settings_view.render, title="Settings", url_path="settings"),
]
st.sidebar.caption("Solo informativo · nessuna scommessa automatica")
st.navigation(pages).run()
