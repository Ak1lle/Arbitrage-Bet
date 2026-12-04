"""Elementi condivisi della dashboard: connessione, banner, formattazione, dettaglio segnale."""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from football_quant.core.settings import Settings
from football_quant.dashboard import queries as Q
from football_quant.db.session import init_db, make_engine, session_factory


@st.cache_resource
def _factory(url: str):
    engine = make_engine(url)
    init_db(engine)
    return session_factory(engine)


def settings() -> Settings:
    return Settings()


def session() -> Session:
    url = os.environ.get("FQ_DATABASE_URL") or settings().database_url
    return _factory(url)()


def banner(s: Session) -> None:
    natures = Q.data_nature_summary(s)
    ref = Q.reference_time(s)
    if not natures:
        st.warning("Nessun dato presente. Eseguire `fq simulate` (dati simulati) per popolare il database.")
    elif set(natures) != {"REAL"}:
        st.error(
            "**DATI SIMULATI** — quote, eventi e bookmaker sono generati dal simulatore. Nessun provider reale è collegato. "
            "Il sistema è solo informativo: nessuna scommessa viene piazzata."
        )
    if ref:
        st.caption(f"Tempo di riferimento (ultimo ciclo): {ref:%Y-%m-%d %H:%M:%S} UTC — età e scadenze sono calcolate rispetto a questo istante.")


PCT_COLS = ("Margine", "ROI netto min", "ROI lordo", "Commissione", "Margine medio 1X2", "Disponibilità storica", "ROI_medio", "ROI netto min medio")


def table(df: pd.DataFrame, hide: tuple[str, ...] = ()) -> None:
    if df.empty:
        st.info("Nessun dato.")
        return
    view = df.drop(columns=[c for c in df.columns if c.startswith("_") or c in hide])
    cfg = {c: st.column_config.NumberColumn(format="%.2f%%") for c in view.columns if c in PCT_COLS}
    for c in cfg:
        view[c] = view[c] * 100
    st.dataframe(view, hide_index=True, width="stretch", column_config=cfg)


def signal_detail(s: Session, row: pd.Series) -> None:
    st.markdown(f"**{row['Partita']}** — {row['Competizione']} · {row['Mercato']} · stato **{row['Stato']}** v{row['Versione']}")
    c = st.columns(5)
    c[0].metric("ROI netto minimo", f"{row['ROI netto min']:.2%}")
    c[1].metric("Profitto minimo", f"{row['Profitto min']:.2f}")
    c[2].metric("Σ 1/quota", f"{row['Σ 1/quota']:.4f}")
    c[3].metric("Qualità dati", f"{row['Qualità']:.0f}/100")
    c[4].metric("Scadenza", f"{pd.Timestamp(row['Scadenza']):%H:%M:%S}")
    legs = pd.DataFrame(row["_legs"])[["selection_label", "bookmaker", "price", "effective_price", "stake_rounded", "max_stake", "updated_at", "source"]]
    legs.columns = ["Esito", "Bookmaker", "Quota", "Quota netta", "Puntata indicativa", "Max puntata", "Aggiornata", "Fonte"]
    legs["Max puntata"] = legs["Max puntata"].map(lambda v: "non fornito" if v is None or pd.isna(v) else f"{v:.0f}")
    st.dataframe(legs, hide_index=True, width="stretch")
    opp = Q.opportunity(s, int(row["_opp"]))
    if opp is not None:
        a, b = st.columns(2)
        with a:
            st.markdown("**Profitto per esito** (puntate arrotondate, al netto di commissioni e costi)")
            out = pd.DataFrame(opp.outcomes).rename(columns={"legs": "Esiti delle gambe", "sample_score": "Es. risultato",
                                                             "gross_return": "Ritorno", "commission": "Commissioni",
                                                             "fixed_costs": "Costi fissi", "profit": "Profitto", "roi": "ROI"})
            st.dataframe(out, hide_index=True, width="stretch")
        with b:
            st.markdown("**Controlli di validazione**")
            st.dataframe(pd.DataFrame(opp.checks).rename(columns={"name": "Controllo", "status": "Esito", "detail": "Dettaglio"}),
                         hide_index=True, width="stretch")
    st.markdown("**Storico del segnale**")
    st.dataframe(Q.history(s, row["ID"]), hide_index=True, width="stretch")
    st.caption(f"Motivazione: {row['Motivazione']}")
