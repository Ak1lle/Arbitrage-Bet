"""Classificatore di struttura (ADR-030, M9): solo S-A e S-B; ogni altra combinazione è rifiutata.

- S-A: tre BACK su HOME, DRAW, AWAY distinti.
- S-B: una BACK e una LAY sulla stessa selezione, LAY su exchange.
Una struttura non supportata solleva `UnsupportedStructureError` (nessun output, nessuna riga).
Una S-A con un esito mancante è INCOMPLETE (copertura incompleta ⇒ nessuna opportunità).
"""

from __future__ import annotations

from dataclasses import dataclass

from football_quant.core.enums import BookmakerKind, Side, Structure


class UnsupportedStructureError(ValueError):
    code = "UNSUPPORTED_STRUCTURE"


class IncompleteStructureError(UnsupportedStructureError):
    code = "INCOMPLETE"


@dataclass(frozen=True)
class LegShape:
    selection: str
    side: str
    bookmaker_kind: str


def classify_structure(legs: list[LegShape]) -> Structure:
    backs = [x for x in legs if x.side == Side.BACK]
    lays = [x for x in legs if x.side == Side.LAY]
    if len(legs) == 3 and len(backs) == 3:
        sels = [x.selection for x in backs]
        if len(set(sels)) != 3:
            raise UnsupportedStructureError("due BACK sulla stessa selezione")
        if set(sels) != {"HOME", "DRAW", "AWAY"}:
            raise UnsupportedStructureError("selezioni non 1X2")
        return Structure.S_A
    if len(legs) == 2 and len(backs) == 2:
        sels = {x.selection for x in backs}
        if len(sels) == 1:
            raise UnsupportedStructureError("due BACK sulla stessa selezione")
        raise IncompleteStructureError("S-A con un esito mancante: copertura incompleta")
    if len(legs) == 2 and len(backs) == 1 and len(lays) == 1:
        if backs[0].selection != lays[0].selection:
            raise UnsupportedStructureError("BACK e LAY su selezioni diverse")
        if lays[0].bookmaker_kind != BookmakerKind.EXCHANGE:
            raise UnsupportedStructureError("LAY su bookmaker non exchange")
        return Structure.S_B
    if len(legs) == 1 and len(lays) == 1:
        raise UnsupportedStructureError("LAY isolata")
    if len(legs) == 3 and len(lays) == 1:
        raise UnsupportedStructureError("2 BACK + 1 LAY")
    if len(legs) >= 4:
        raise UnsupportedStructureError(f"{len(legs)} gambe")
    raise UnsupportedStructureError("struttura non supportata")
