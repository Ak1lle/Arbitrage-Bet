"""Normalizzazione dei nomi (squadre, competizioni) per l'identificazione degli eventi."""

from __future__ import annotations

import re
import unicodedata

# Token societari che non identificano la squadra.
_NOISE_TOKENS = {
    "fc", "afc", "cf", "ac", "as", "ssc", "sc", "sv", "fk", "sk", "cd", "ud", "rc", "ca",
    "club", "calcio", "football", "futbol", "the", "de", "1", "bk", "if", "ssd", "spa",
    "vfb", "vfl", "tsg", "us", "acf", "sl", "osc", "ogc", "fcsb",
}


def strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_name(value: str) -> str:
    """'FC Bayern München' -> 'bayern munchen'; 'A.C. Milan' -> 'milan'."""
    text = strip_accents(value).lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text.replace(".", ""))
    tokens = [t for t in text.split() if t not in _NOISE_TOKENS]
    if not tokens:  # nome composto solo da token "rumore": si tiene la versione completa
        tokens = text.split()
    return " ".join(tokens)
