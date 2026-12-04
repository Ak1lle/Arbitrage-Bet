"""Serializzazione canonica (ADR-025) e hash.

- chiavi ordinate, nessuno spazio;
- Decimal come stringa canonica (R1);
- float in forma esadecimale esatta (R2), così la serializzazione è bit-identica;
- datetime nel formato fisso UTC; enum come valore.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from football_quant.core.decimal import canonical_decimal
from football_quant.core.time import to_fixed


def _prepare(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return {"$dec": canonical_decimal(value)}
    if isinstance(value, float):
        return {"$f64": value.hex()}
    if isinstance(value, datetime):
        return {"$ts": to_fixed(value)}
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise TypeError(f"chiave non testuale nella serializzazione canonica: {k!r}")
            out[k] = _prepare(v)
        return out
    if isinstance(value, (list, tuple)):
        return [_prepare(v) for v in value]
    raise TypeError(f"tipo non serializzabile in forma canonica: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    return json.dumps(_prepare(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_hash(value: Any) -> str:
    return sha256_text(canonical_json(value))


def from_canonical(text: str) -> Any:
    """Inverso di canonical_json (usato per il confronto con tolleranza nella riproduzione R2)."""

    def hook(obj: dict) -> Any:
        if set(obj) == {"$dec"}:
            return Decimal(obj["$dec"])
        if set(obj) == {"$f64"}:
            return float.fromhex(obj["$f64"])
        if set(obj) == {"$ts"}:
            from football_quant.core.time import from_fixed

            return from_fixed(obj["$ts"])
        return obj

    return json.loads(text, object_hook=hook)
