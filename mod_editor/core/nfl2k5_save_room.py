"""b82: a league saved over an older, smaller one needs its room first, in a build without franchise history.
EXPERIMENTAL, in place, no memory.

Before the game writes over a save it asks FUN_0016AB70 whether the old one has another size (0x16BEBD) and compares the
free blocks only then. The larger roster (nfl2k5_roster_arena_growth), MyCareer and the Player Progress screen widen that
answer, so that every league they can load counts as "the same size": the old league was deleted before the new, larger
one had room, and both were lost. The franchise footer has the cure in its own code (``xt_overwrite_hook``); this is the
same check for the builds without it, in three pieces of unused filler between the game's functions:

    a league over a league (type 9) that has fewer bytes is "another size"; every other question keeps its answer.

With it the game's own check says how many blocks are missing and the old save stays. ``wanted`` is False for a program
whose answer nobody widened (64 MB, and the game's own) and for one with the footer.
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_save_room"
CALL, ANSWER = 0x16BEBD, 0x16AB70                    # the one caller that saves, and the function it asks
RETAIL_CALL = bytes.fromhex("e8aeecffff")
WIDENED = ((0x16ABB5, bytes.fromhex("e856feffffeb13")),   # MyCareer, Player Progress
           (0x16ABCF, bytes.fromhex("3986ccc1bd00")))     # the larger roster
FIRST, SECOND, THIRD = 0x16A961, 0x16A9C1, 0x16A9E1  # 15 bytes of filler each, right behind a function's own ret
SLOTS_SIZE = 0xBDC1CC                                # 24 bytes a slot: file size here, the type 8 bytes on
LEAGUE = 9
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class SaveRoomError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _short(opcode: int, at: int, target: int) -> bytes:
    return struct.pack("<Bb", opcode, target - at - 2)


def _call(at: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - at - 5)


def _filled(code: bytes) -> bytes:
    if len(code) > 15:
        raise SaveRoomError("the code outgrew its filler")
    return code + b"\x90" * (15 - len(code))


def sites() -> list[tuple[str, int, bytes, bytes]]:
    """(label, va, retail, applied) of every place. At the call: eax and ebx the slot, edi the new size, ebp its type."""
    first = _call(FIRST, ANSWER) + b"\x85\xc0"                          # test eax, eax
    first += _short(0x75, FIRST + 7, FIRST - 1)                         # another size already: the ret before this filler
    first += b"\x83\xfd" + bytes((LEAGUE,)) + _short(0xEB, FIRST + 12, SECOND)       # cmp ebp, 9
    second = _short(0x75, SECOND, SECOND - 1) + b"\x8d\x0c\x5b"         # lea ecx, [ebx + ebx*2]
    second += b"\x8d\x0c\xcd" + struct.pack("<I", SLOTS_SIZE) + _short(0xEB, SECOND + 12, THIRD)
    third = b"\x83\x79\x08" + bytes((LEAGUE,)) + _short(0x75, THIRD + 4, THIRD - 1)  # cmp dword [ecx + 8], 9
    third += b"\x39\x39\x83\xd0\x00\xc3"                                # cmp [ecx], edi; adc eax, 0; ret
    return [("call", CALL, RETAIL_CALL, _call(CALL, FIRST)),
            *((label, at, b"\x90" * 15, _filled(code))
              for label, at, code in (("answer", FIRST, first), ("slot", SECOND, second), ("size", THIRD, third)))]


def status(payload: bytes) -> str:
    """retail, applied or foreign (the footer's own cure at the same call reads foreign here)."""
    try:
        return rdata.status(payload, sites())
    except _ERRORS:
        return "foreign"


def wanted(payload: bytes) -> bool:
    """Whether this program can lose a league: its save list answers "the same size" for other sizes, and nobody asks
    for the room before the old one goes."""
    def read(va: int, size: int) -> bytes:
        at = rdata.offset_of(payload, va)
        return payload[at:at + size]
    try:
        return read(CALL, 5) == RETAIL_CALL and any(read(va, len(before)) != before for va, before in WIDENED)
    except _ERRORS:                                      # not a program we know: nothing to ask for
        return False


def installed_sites(payload: bytes) -> list[tuple[str, int, bytes, bytes]]:
    """The places of a complete installation, for the owners that check the functions around them; else none."""
    return sites() if status(payload) == "applied" else []


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install. Idempotent."""
    state = status(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "foreign":
        raise SaveRoomError("foreign or mixed save room places")
    if state == "applied":
        return payload, dict(common, status="applied", already_applied=True, changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    return patched, {**common, **receipt, "status": "applied", "already_applied": False}


def remove(payload: bytes) -> bytes:
    """The game's own bytes again."""
    if status(payload) != "applied":
        raise SaveRoomError("the save room check is not installed")
    return rdata.apply(payload, [(label, va, new, old) for label, va, old, new in sites()], OWNER + " removal")[0]


__all__ = ["OWNER", "SaveRoomError", "apply", "installed_sites", "remove", "sites", "status", "wanted"]
