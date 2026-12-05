"""Testi prodotti dal motore (ARCHITECTURE §3.3.7, M13, AC-F1-09).

Ogni valutazione espone "teorico", il contesto di simulazione e i rischi residui. Parole vietate
nei testi: "garantito", "sicuro", "certo" (e varianti), "verificato" riferito a un'opportunità
simulata, "reale". L'unica eccezione è la dicitura obbligatoria di M13, riportata testualmente.
"""

from __future__ import annotations

import re

#: Dicitura obbligatoria (F1_PLAN M13), riportata in ogni output.
SIMULATION_NOTICE = "simulazione — non verificato su bookmaker reali, non eseguibile"
THEORETICAL_LABEL = "teorico"
UNITS_LABEL = "unità teoriche (nessuna valuta)"

RESIDUAL_RISKS: tuple[str, ...] = (
    "variazione di quota tra una giocata e l'altra",
    "rifiuto o limitazione della puntata",
    "annullamento per errore palese",
    "differenze di regolamento non rilevate",
    "sospensione del mercato",
    "accessibilità del bookmaker non accertata",
    "la licenza non implica accesso né accettazione delle puntate",
)

FORBIDDEN = re.compile(
    r"\b(garantit[oaie]|garanzia|garanzie|sicur[oaie]|certo|certa|certi|certe|certezza|"
    r"verificat[oaie]|real[ei])\b", re.IGNORECASE)


def forbidden_terms(text: str) -> list[str]:
    """Termini vietati in un testo, esclusa la dicitura obbligatoria."""
    return FORBIDDEN.findall(text.replace(SIMULATION_NOTICE, ""))
