"""ESPN 25th Anniversary mode is called NFL Moments (beta 81).

Every place where the game shows the mode's name says "NFL Moments": the Game Modes entry, the page titles, the
three lines a profile earns for playing the scenarios, and the manual. Each text stays in its own place: the new one is
shorter, the rest of its room is zero (in the manual spaces, because the page's tag table counts characters). Nothing
moves and no pointer changes. The game draws the word before the first space bold and drops the space, as in its other
titles, so the pages read NFLMOMENTS the way they read GAMEMODES.

Two halves:

* ``default.xbe``: six texts in ``.string_`` at fixed addresses. The internal page names ``espn_25_anniversary`` and
  ``espn_25_anniversary_select`` are looked up by the game and stay.
* pack ``0``: the page title kept in ``situation.iff`` (its ``MRKS`` chunk, wherever the grown moments list has moved
  it) and three texts in the manual. Both files are found through the archive table of the disc.

A text somebody has edited is left as it is and the receipt names it. ``retail_title`` gives the moments file back with
the retail title, for the checks that compare the file with the retail one.
"""

from __future__ import annotations

import struct
from typing import Mapping

from . import platform_compat
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

SCHEMA = "nfl2k5_moments_name/v1"
OWNER = "moments_name"
PACK0 = "vc_53450030/0"
NAME = "NFL Moments"

# (label, virtual address, room in bytes, retail text, new text)
XBE_SITES: tuple[tuple[str, int, int, str, str], ...] = (
    ("profile_entered", 0x00E70070, 84, "Entered an ESPN 25th Anniversary Scenario", "Played an NFL Moment"),
    ("profile_completed", 0x00E70318, 100, "Completed all the ESPN 25th Anniversary Scenarios", "Completed all the NFL Moments"),
    ("profile_completed_line", 0x00E702D8, 64, "A Quarter Century of greatness!", "A lifetime of greatness!"),
    ("game_modes_entry", 0x00E7D5F8, 44, "ESPN25th Anniversary", NAME),
    ("page_title", 0x00E9C678, 44, "ESPN25th Anniversary", NAME),
    ("mode_name", 0x00EBCC78, 44, "ESPN 25th Anniversary", NAME),
)

# Our own earlier words: a disc that has them gets the new ones. The game counts this milestone when the moment is loaded onto the
# field (0x110FC0), not when the mode's page opens, so it is "Played".
EARLIER = {"profile_entered": ("Entered an NFL Moment",)}

SITUATION_ID = 0x3F407CF4            # situation.iff
MANUAL_ID = 0x87408605               # the manual's pages
TITLE = ("ESPN 25THANNIVERSARY", "NFL MOMENTS")
# same number of characters: the page's tag table holds character positions
MANUAL: tuple[tuple[str, str, str], ...] = (
    ("manual_title", "<title>ESPN 25th ANNIVERSARY", "<title>NFL MOMENTS          "),
    ("manual_heading", "|U|ESPN 25th ANNIVERSARY|/U|", "|U|NFL MOMENTS|/U|          "),
    ("manual_welcome", "the exclusive ESPN 25th Anniversary Mode", "the classic finishes of NFL Moments mode"),
)
_HEADER = 12 + 36 * 4


class MomentsNameError(ValueError):
    pass


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise MomentsNameError(message)


def _u16(text: str) -> bytes:
    return text.encode("utf-16le")


def _fixed(text: str, room: int) -> bytes:
    raw = _u16(text)
    _require(len(raw) + 2 <= room, f"{text!r} does not fit its place")
    return raw + bytes(room - len(raw))


def _offset(payload: bytes, va: int) -> int | None:
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address)
    return None


def _xbe_rows(payload: bytes):
    """(label, file offset, room, new text, state) of each text; the ones a reduced image lacks are left out."""
    rows = []
    for label, va, room, old, new in XBE_SITES:
        at = _offset(payload, va)
        got = b"" if at is None else bytes(payload[at:at + room])
        if len(got) != room or not any(got):
            continue
        before = (old, *EARLIER.get(label, ()))
        state = "retail" if got in [_fixed(text, room) for text in before] else "applied" if got == _fixed(new, room) else "edited"
        rows.append((label, at, room, new, state))
    return rows


def _overall(states) -> str:
    states = set(states)
    if not states:
        return "absent"
    if "retail" in states:
        return "retail" if states == {"retail"} else "partial"
    return "applied" if "applied" in states else "edited"


def status(payload: bytes) -> str:
    """'retail', 'applied' (also with texts somebody edited beside ours), 'partial', 'edited' or 'absent'."""
    return _overall(row[4] for row in _xbe_rows(payload))


def apply(payload: bytes) -> tuple[bytes, dict[str, object]]:
    """Write the six texts of default.xbe; a text that is neither retail's nor ours stays."""
    _require(payload[:4] == b"XBEH", "Expected a default.xbe payload")
    rows = _xbe_rows(payload)
    out, touched, sites = bytearray(payload), set(), []
    for label, at, room, new, state in rows:
        if state == "retail":
            out[at:at + room] = _fixed(new, room)
            touched.add(_section_for_offset(_sections(payload), at).index)
            sites.append(label)
    for section in _sections(payload):
        if section.index in touched:
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    return result, {"schema": SCHEMA, "status": status(result), "sites": sites,
                    "left_alone": [row[0] for row in rows if row[4] == "edited"],
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


def _title_at(collection: bytes, title: str) -> int | None:
    """Offset of the page title in situation.iff: once, in a chunk after the moments list."""
    first = 32 + struct.unpack_from("<I", collection, 4)[0]
    raw = _u16(title) + b"\0\0"
    at = collection.find(raw, first)
    return None if at < 0 or collection.find(raw, at + 2) >= 0 else at


def retail_title(collection: bytes) -> bytes:
    """situation.iff with the retail page title (unchanged when it does not carry ours)."""
    if collection[:4] != b"SITU" or len(collection) < 32:
        return collection
    at = _title_at(collection, TITLE[1])
    room = 2 * len(TITLE[0]) + 2
    if at is None or collection[at:at + room] != _fixed(TITLE[1], room):
        return collection
    return collection[:at] + _fixed(TITLE[0], room) + collection[at + room:]


def _files(read, pack_size: int) -> dict[int, tuple[int, int]]:
    """{name id: (offset in pack 0, size)} of the moments file and the manual, from the disc's own archive table."""
    header = read(0, _HEADER)
    if len(header) != _HEADER:
        return {}
    count = struct.unpack_from("<I", header)[0]
    if not 1 <= count <= 1_000_000 or _HEADER + 12 * count > pack_size:
        return {}
    table = read(_HEADER, 12 * count)
    found = {}
    for i in range(len(table) // 12):
        identity, size, blocks = struct.unpack_from("<III", table, 12 * i)
        if identity in (SITUATION_ID, MANUAL_ID) and blocks * 0x800 + size <= pack_size:
            found[identity] = (blocks * 0x800, size)
    return found


def _disc_rows(read, pack_size: int):
    """(label, offset in pack 0, new bytes, state)."""
    rows, files = [], _files(read, pack_size)
    if SITUATION_ID in files:
        base, size = files[SITUATION_ID]
        raw = read(base, size)
        if raw[:4] == b"SITU" and len(raw) == size:
            room = 2 * len(TITLE[0]) + 2
            at, state = _title_at(raw, TITLE[0]), "retail"
            if at is None:
                at, state = _title_at(raw, TITLE[1]), "applied"
            rows.append(("list_title", base + (at or 0), _fixed(TITLE[1], room), "edited" if at is None else state))
    if MANUAL_ID in files:
        base, size = files[MANUAL_ID]
        raw = read(base, size)
        for label, old, new in MANUAL:
            _require(len(old) == len(new), f"{label}: the manual's text must keep its length")
            state = "retail" if raw.count(_u16(old)) == 1 else "applied" if raw.count(_u16(new)) == 1 else "edited"
            at = raw.find(_u16(old if state == "retail" else new))
            rows.append((label, base + max(at, 0), _u16(new), state))
    return rows


def _reader(descriptor: int, entry):
    size, start = int(entry.size), int(entry.byte_offset)

    def read(offset: int, length: int) -> bytes:
        return platform_compat.pread(descriptor, length, start + offset) if 0 <= offset <= size - length else b""

    return read, size


def disc_status(descriptor: int, entries: Mapping[str, object]) -> str:
    entry = entries.get(PACK0)
    return "absent" if entry is None else _overall(row[3] for row in _disc_rows(*_reader(descriptor, entry)))


def apply_disc(descriptor: int, entries: Mapping[str, object], pwrite) -> dict[str, object]:
    """Write the page title and the manual's three texts in the open copy."""
    entry = entries.get(PACK0)
    rows = [] if entry is None else _disc_rows(*_reader(descriptor, entry))
    before, written = _overall(row[3] for row in rows), []
    for label, at, new, state in rows:
        if state == "retail":
            _require(pwrite(descriptor, new, int(entry.byte_offset) + at) == len(new), f"short write at {label}")
            written.append({"label": label, "offset": f"0x{at:x}", "bytes": len(new)})
    after = "absent" if entry is None else disc_status(descriptor, entries)
    _require(not written or after == "applied", "the mode's name on the disc did not read back")
    return {"schema": SCHEMA, "before": before, "after": after, "written": written,
            "left_alone": [row[0] for row in rows if row[3] == "edited"]}


__all__ = ["MANUAL", "NAME", "OWNER", "SCHEMA", "TITLE", "XBE_SITES", "MomentsNameError", "apply", "apply_disc",
           "disc_status", "retail_title", "status"]
