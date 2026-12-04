import streamlit as st

from football_quant.dashboard import common
from football_quant.dashboard import queries as Q
from football_quant.providers.registry import available


def render() -> None:
    st.title("Settings")
    cfg = common.settings()
    with common.session() as s:
        common.banner(s)
        st.caption("Configurazione in sola lettura: si modifica con variabili d'ambiente FQ_* o file .env. I segreti non vengono mai mostrati.")
        data = cfg.model_dump(exclude={"telegram_bot_token"})
        data["database_url"] = data["database_url"].split("@")[-1]  # nasconde eventuali credenziali
        data["telegram_bot_token"] = "impostato" if cfg.telegram_bot_token else "non impostato"
        data["telegram_ready"] = cfg.telegram_ready
        st.json(data)
        st.subheader("Provider disponibili")
        st.write(", ".join(available()), "— solo provider simulati in questa fase.")
        st.subheader("Telegram")
        st.write("Invio reale attivo." if cfg.telegram_ready else "Modalità dry-run: i messaggi sono registrati ma non inviati.")
        common.table(Q.notifications(s, limit=20))
