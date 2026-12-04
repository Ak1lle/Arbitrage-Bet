"""Registro di riferimento (competizioni, squadre, alias): unica autorità per le identità."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def load_reference() -> dict:
    return json.loads(resources.files("football_quant.reference").joinpath("teams.json").read_text("utf-8"))
