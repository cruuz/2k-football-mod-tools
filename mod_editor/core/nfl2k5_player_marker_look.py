"""The marks at the players in the broadcast look, one switch: the name with the ring under a controlled man and the arrows
at the picture's edge (nfl2k5_player_label_look), the energy bars and the kick meter (nfl2k5_field_bars_look).

In place: no allocation, no new memory. Rewrites three scenes of gamedata.iff (outer 346) in their own spans.
"""
from __future__ import annotations

from . import nfl2k5_field_bars_look as bars
from . import nfl2k5_player_label_look as label
from .nfl2k5_cave_oracle import OracleError

PARTS = (bars, label)
REQUESTS = ()


def places() -> list[tuple[int, int]]:
    """Every place of the executable it writes: ``(address, size)``."""
    return [(va, len(code)) for part in PARTS for va, code in part.program().items()] + [(bars.MARGIN, 6)]


def status(payload: bytes, hud: bytes | None = None) -> str:
    try:
        states = {part.status(payload, hud) for part in PARTS}
    except OracleError:     # no whole executable
        return "foreign"
    return "foreign" if "foreign" in states else states.pop() if len(states) == 1 else "mixed"


def apply(payload: bytes, hud: bytes) -> tuple[bytes, bytes]:
    for part in PARTS:
        payload, hud = part.apply(payload, hud)
    return payload, hud
