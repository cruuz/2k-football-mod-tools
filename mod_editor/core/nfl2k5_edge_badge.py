"""EDGE inside the position badge: condense four-letter labels on the flip chip (beta 81, stream item I24).

Noah, 12/5: the position badge boxes must be redrawn to fit "EDGE" (he answered "redraw" to "ship retail DE in the
2-letter badge boxes (EDGE elsewhere), or redraw the badges for EDGE?").

The badge
---------
The small square under (or beside) the jersey number on League Leaders, Rookie Watch, the ESPN.com Awards page's
Primetime Players, SportsCenter's player cards and every other screen with the logo / number / position strip is one
3D "flip chip" model, drawn by ``0x6C0B0``.  Mode 2 of that function draws the position: it reads the group-16
abbreviation (accessor ``0xE5FA0``, table ``0x4F2688``), copies it into a 32-character stack buffer and draws it as 3D
text centred on the chip, with the caller's chip matrix.  The chip's face holds two letters of that font (QB, LB, 51);
EDGE is twice as wide and spilled over the chip's white border onto the portrait and the name panel.

The redraw
----------
Widening the chip is not an option that looks native: the logo, number and position chips are one column of equal
squares between the portrait and the name panel, so a wider position chip either breaks the column or covers its
neighbours, on every screen that uses the strip.  Instead the label is condensed: for a label of four or more
characters the text matrix's x axis is scaled by ``CONDENSE`` (0.55), so EDGE keeps the chip's font, colour, height,
centre and border and fills the face the way QB or a two-digit number does.  Labels of one to three characters draw
exactly as retail.  Checked on screen (headless xemu) on League Leaders, Rookie Watch and Primetime Players before
this module was written; the stills are in the lane's sheets.

The code is a same-size rewrite of ``0x6C245..0x6C321`` inside ``0x6C0B0`` (no cave, no allocation): the label's
pointer is kept at ``[esp+0x20]`` instead of copying the text, the 64-byte label buffer at ``[esp+0x30]`` holds a copy of
the chip matrix instead, and three one-store setters plus the colour packing are written inline to make room for the
copy.  Source: ``tools/edge_badge/chip_condense.S`` (``tools/edge_badge/build.py --check`` reassembles it).

The tables
----------
With the chip condensed, the two badge tables go back to EDGE (the stream-ui-text lane had kept them on the retail
"DE" while the chip could not hold four letters): ``0x4F2710`` (the enum table, entry 16) and ``0x4F26C8`` (the
group-16 table, entry 16) point at the hosted EDGE of ``nfl2k5_edge_rename`` (``EDGE_VA``).  This module owns those two
pointers; it applies only on an executable whose EDGE rename is applied (that is where the string lives), and the
Studio applies it right after the rename (``nfl2k5_throw_tuning``) and in place on a built disc (``mod_build``).

Named spans (cave inventory owner ``s47edge_badge``): ``s47edge_chip_condense`` 0x6C245+221,
``s47edge_badge_enum_table`` 0x4F2710+4, ``s47edge_badge_group16_table`` 0x4F26C8+4.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from . import nfl2k5_edge_rename as edge

OWNER = "s47edge_badge"
SCHEMA = "nfl2k5_edge_badge_receipt/v1"
BUILD_CAPTION = "EDGE inside the position badge"

CHIP_RENDERER_VA = 0x0006C0B0     # flip chip: mode 0 logo, 1 jersey number, 2 position
CHIP_VA = 0x0006C245              # mode 2: from the abbreviation call to the draw's string argument
CHIP_END_VA = 0x0006C322          # retail: lea ecx,[esp+0x70]; call 0xF1C70 (the draw) stays
CHIP_SIZE = CHIP_END_VA - CHIP_VA
CHIP_RETAIL_SHA256 = "7c06bdc7d6890590cccda0791b99a4db41227429acb39b15d3e8416aa77abdad"
CONDENSE = 0.55
CONDENSE_VA = CHIP_END_VA - 4      # the scale factor is the block's last dword
CHIP_BLOCK = bytes.fromhex(
    "e8569d070089442420578b750c8d7c24346a1059f3a55f6683780200742066837806007419f30f100d1ec306000fc6c9"
    "000f104424300f59c10f114424308b43088b4c241883c8018943088979188b4c2414e8c455fbff89f9e86ddaffffd945"
    "10d80d94414e0089c651d91c24e809bdffff8d4c247088c3e85ea6fdff8d542430899424d000000089f2c1e20888dac1"
    "ca08899424900000008b0d103fa800e86735080089c28d4c2470e8bca6fdffc78424d40000000300000068000000c068"
    "000060c16a008d4c247ce85ca7fdff8b542420eb08cccccccccdcc0c3f"
)
assert len(CHIP_BLOCK) == CHIP_SIZE
assert CHIP_BLOCK[-4:] == struct.pack("<f", CONDENSE)

RETAIL_DE_VA = 0x00E69C4C          # the retail two-letter "DE" both tables point at
TABLE_SITES: tuple[tuple[str, int], ...] = (
    ("s47edge_badge_enum_table", 0x004F2710),
    ("s47edge_badge_group16_table", 0x004F26C8),
)
NAMED_SPANS: tuple[tuple[str, int, int], ...] = (
    ("s47edge_chip_condense", CHIP_VA, CHIP_SIZE),
    *((label, va, 4) for label, va in TABLE_SITES),
)


class EdgeBadgeError(ValueError):
    """The EDGE badge cannot be applied to this executable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EdgeBadgeError(message)


def _offset(payload: bytes, va: int) -> int:
    try:
        return edge._offset(payload, va)
    except edge.EdgeRenameError as exc:
        raise EdgeBadgeError(str(exc)) from exc


def _chip_state(payload: bytes) -> str:
    try:
        off = _offset(payload, CHIP_VA)
    except (EdgeBadgeError, ValueError, IndexError, struct.error):
        return "absent"          # no section maps the chip renderer (a reduced synthetic image)
    got = payload[off:off + CHIP_SIZE]
    if len(got) == CHIP_SIZE and not any(got):
        return "absent"          # a reduced synthetic image that carries only some other patch's sites
    if got == CHIP_BLOCK:
        return "applied"
    return "retail" if hashlib.sha256(got).hexdigest() == CHIP_RETAIL_SHA256 else "foreign"


def _table_state(payload: bytes, va: int) -> str:
    target = struct.unpack_from("<I", payload, _offset(payload, va))[0]
    return "applied" if target == edge.EDGE_VA else "retail" if target == RETAIL_DE_VA else "foreign"


def site_states(payload: bytes) -> dict[str, str]:
    states = {"s47edge_chip_condense": _chip_state(payload)}
    for label, va in TABLE_SITES:
        states[label] = _table_state(payload, va)
    return states


def status(payload: bytes) -> str:
    """'retail', 'applied', 'foreign' or 'absent' (the chip span is all zero: a reduced synthetic image without the
    game's code, which the Studio's writers leave alone).

    'retail' means the chip code is retail; each badge table may point at the retail DE (the stream-ui-text fallback)
    or already at EDGE (every disc built before it: the v0.9 release and the beta 81 previews).  'applied' needs the
    condensed chip and both tables on EDGE.
    """

    try:
        if _chip_state(payload) == "absent":
            return "absent"
        states = site_states(payload)
    except (EdgeBadgeError, ValueError, struct.error):
        return "foreign"
    chip = states.pop("s47edge_chip_condense")
    tables = set(states.values())
    if "foreign" in tables or chip == "foreign":
        return "foreign"
    if chip == "applied":
        return "applied" if tables == {"applied"} else "foreign"
    return "retail"


def wanted(payload: bytes) -> bool:
    """The badge belongs to an executable whose EDGE rename is applied (its EDGE string is the tables' target)."""

    return edge.status(payload) == "applied"


def reservations() -> list[dict[str, object]]:
    return [{"owner": OWNER, "name": name, "start": hex(va), "end": hex(va + size), "size": size}
            for name, va, size in NAMED_SPANS]


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Condense the chip's long labels and point both badge tables at EDGE.  Refuses a foreign chip or table, and an
    executable without the EDGE rename (the tables would point at nothing)."""

    state = status(payload)
    _require(state in ("retail", "applied"), f"EDGE badge sites are {state}; refusing to patch")
    _require(wanted(payload), "the EDGE badge needs the EDGE rename (its hosted EDGE string)")
    if state == "applied":
        return payload, {"schema": SCHEMA, "owner": OWNER, "already_applied": True, "changed_bytes": 0,
                         "edits": [], "sections_repinned": [], "condense": CONDENSE}
    buf = bytearray(payload)
    sections = _sections(payload)
    touched: set[int] = set()
    edits = []
    off = _offset(payload, CHIP_VA)
    buf[off:off + CHIP_SIZE] = CHIP_BLOCK
    touched.add(_section_for_offset(sections, off).index)
    edits.append({"label": "s47edge_chip_condense", "va": hex(CHIP_VA), "file_offset": hex(off), "size": CHIP_SIZE})
    for label, va in TABLE_SITES:
        off = _offset(payload, va)
        before = struct.unpack_from("<I", payload, off)[0]
        struct.pack_into("<I", buf, off, edge.EDGE_VA)
        if before != edge.EDGE_VA:
            touched.add(_section_for_offset(sections, off).index)
        edits.append({"label": label, "va": hex(va), "file_offset": hex(off), "before": hex(before),
                      "after": hex(edge.EDGE_VA)})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d:d + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    _require(status(patched) == "applied", "post-apply verification failed")
    changed = sum(1 for a, b in zip(payload, patched) if a != b)
    return patched, {"schema": SCHEMA, "owner": OWNER, "already_applied": False, "changed_bytes": changed,
                     "edits": edits, "sections_repinned": sorted(touched), "condense": CONDENSE,
                     "reservations": reservations()}


__all__ = [
    "BUILD_CAPTION", "CHIP_BLOCK", "CHIP_END_VA", "CHIP_RETAIL_SHA256", "CHIP_SIZE", "CHIP_VA", "CONDENSE",
    "EdgeBadgeError", "NAMED_SPANS", "OWNER", "TABLE_SITES", "apply", "reservations", "site_states", "status", "wanted",
]
