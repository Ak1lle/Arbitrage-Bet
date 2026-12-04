"""Impronta dell'ambiente numerico (ADR-025, livello R2).

Due esecuzioni in virgola mobile sono dichiarate bit-identiche solo se l'impronta coincide.
"""

from __future__ import annotations

import os
import platform
import sys
from importlib import metadata

from football_quant import __version__
from football_quant.core.canonical import canonical_hash

_TRACKED_PACKAGES = ("numpy", "scipy", "pandas", "sqlalchemy", "pydantic")
_THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")


def _pkg_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "absent"


def environment_description() -> dict:
    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "system": platform.system(),
        "machine": platform.machine(),
        "packages": {name: _pkg_version(name) for name in _TRACKED_PACKAGES},
        "threads": {var: os.environ.get(var, "unset") for var in _THREAD_VARS},
        "code_version": __version__,
    }


def env_fingerprint() -> str:
    return canonical_hash(environment_description())
