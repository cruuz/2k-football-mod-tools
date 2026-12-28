"""b81: SportsCenter's trade story no longer stops the game in a build without ``nfl2k5_sportscenter_news``: every 64 MB
build, and 128 MB without the 2026 season and modern injured reserve. EXPERIMENTAL, in place, no memory.

SportsCenter news (SCNEWS3) has the same repairs, but its code needs a page of the 128 MB pool. Here they are written
again so that they fit into unused filler between the game's functions:

* The story draws a jersey and a position badge for the best player of each side (0x21B5F0 calls 0x6C0B0 with ecx = kind,
  edx = player). A side that gives only draft picks has no player, and the badge reads through NULL (0x6C367, 0x6C241): the
  console stops. Now a badge without a player is left out; club logos (kind 0) never need one.
* The two functions that walk the week's news (0x2BFED0, 0x2BFF40) go round at entry 600. When the news ends exactly there,
  they passed the end and never came back. Now they compare again after going round.
* The story shows the week's best trade. A trade that was not better than the one before was not cleared, and the next one
  was lost (0x21B3C3). Now it always starts afresh.

One thing stays as it was in the original: after a load SportsCenter tells the old weeks' news (0x2D0EE3). That function
belongs to MyCareer's owner as well, which knows only the news' own jump there.
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_trade_story_guard"
BADGE, BADGE_RETURN = 0x6C0B0, 0x6C53E               # the badge function and its own ret 0xC
BADGE_CHECK, BADGE_ENTRY = 0x6C541, 0x6BFC1          # 15 bytes of filler each
FIRST, FIRST_NONE, FIRST_FILLER = 0x2BFF00, 0x2BFF22, 0x2BFF32       # filler: 14 bytes each
NEXT, NEXT_NONE, NEXT_FILLER = 0x2BFF80, 0x2BFFA2, 0x2BFFB2
WRAP = bytes.fromhex("3d58020000750233c0")            # cmp eax, 600; jne +2; xor eax, eax
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class TradeStoryGuardError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _near(at: int, target: int) -> bytes:
    return b"\xe9" + struct.pack("<i", target - at - 5)


def _short(opcode: int, at: int, target: int) -> bytes:
    return struct.pack("<Bb", opcode, target - at - 2)


def _filled(code: bytes, size: int) -> bytes:
    if len(code) > size:
        raise TradeStoryGuardError("the code outgrew its filler")
    return code + b"\x90" * (size - len(code))


def _wrap(label: str, at: int, none: int, filler: int, compare: str) -> list[tuple[str, int, bytes, bytes]]:
    """The going round itself moves into the filler: xor eax, eax; is that the end?; none, or back to the walk."""
    code = bytes.fromhex("33c0" + compare)
    code += _short(0x74, filler + 4, none) + _short(0xEB, filler + 6, at + 9)
    return [(label, at, WRAP, WRAP[:7] + _short(0xEB, at + 7, filler)),
            (label + "_filler", filler, b"\x90" * 14, _filled(code, 14))]


def sites() -> list[tuple[str, int, bytes, bytes]]:
    """(label, va, retail, applied) of every place."""
    check = (_short(0xE3, BADGE_CHECK, BADGE_CHECK + 6)                # jecxz: a club logo
             + b"\x85\xd2" + _short(0x74, BADGE_CHECK + 4, BADGE_RETURN)        # test edx, edx; je ret 0xC
             + _near(BADGE_CHECK + 6, BADGE_ENTRY))
    begin = bytes.fromhex("558bec83e4f0")                              # push ebp; mov ebp, esp; and esp, -16
    return [("badge", BADGE, begin, _near(BADGE, BADGE_CHECK) + b"\x90"),
            ("badge_check", BADGE_CHECK, b"\x90" * 15, _filled(check, 15)),
            ("badge_entry", BADGE_ENTRY, b"\x90" * 15, _filled(begin + _near(BADGE_ENTRY + 6, BADGE + 6), 15)),
            *_wrap("news_first", FIRST, FIRST_NONE, FIRST_FILLER, "3bc2"),     # its end is in edx
            *_wrap("news_next", NEXT, NEXT_NONE, NEXT_FILLER, "3bc6"),         # its end is in esi
            ("trade_afresh", 0x21B3C3, b"\x75\x52", b"\x75\x33")]


def status(payload: bytes) -> str:
    """retail, applied or foreign"""
    try:
        return rdata.status(payload, sites())
    except _ERRORS:
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install. Idempotent."""
    state = status(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "foreign":
        raise TradeStoryGuardError("foreign or mixed trade story places")
    if state == "applied":
        return payload, dict(common, status="applied", already_applied=True, changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    return patched, {**common, **receipt, "status": "applied", "already_applied": False}


def remove(payload: bytes) -> bytes:
    """The game's own bytes again."""
    if status(payload) != "applied":
        raise TradeStoryGuardError("the trade story repair is not installed")
    return rdata.apply(payload, [(label, va, new, old) for label, va, old, new in sites()], OWNER + " removal")[0]


__all__ = ["OWNER", "TradeStoryGuardError", "apply", "remove", "sites", "status"]
