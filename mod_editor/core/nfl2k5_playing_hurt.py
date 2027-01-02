"""hf812: a man who may play hurt loses a little, not a seventh of himself. EXPERIMENTAL, in place, no memory.

The game multiplies every rating of an injured man by a factor (0x13E2B0: one table row for the kind of injury, one severity
for the part of the body). For the injuries it lists as probable or questionable that took 3 to 11 and 8 to 20 points off
his overall, so a starter with a sore ankle played like a man from the street. From 2024 to 2026 seven of ten questionable
starters played, and those had nine tenths of their usual snaps.

Here a man listed as probable or questionable loses three tenths of that: about 1 to 3 and 3 to 6 points, by the kind of
injury. A doubtful man and one who is out keep the full loss, and a man whose status is not written yet counts as before.

The game also derives the status itself from that factor (0x13E190: his overall as hurt against his overall when healthy), so
that routine now asks with the status cleared and gets the same answer as before. Ratings in the record are never written.

Both places are rewritten inside their own bytes; the factor also takes the unused alignment behind its return. It rides with
the injured reserve repair (``nfl2k5_injured_reserve``, in every preset), so a build without it keeps the game's own factor.
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_playing_hurt"
BUILD_KEY = "playing_hurt"

STATUS, FACTOR = 0x13E20C, 0x13E2B0
OVERALL, INJURY, GROUP = 0x246D80, 0xE66B0, 0x13E260     # overall(ECX, EDX=1 as hurt) / the injury's entry, 0 none / its row
SHARE_VA, SHARE = FACTOR + 0x40, 0.3
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)

STATUS_OLD = bytes.fromhex("7514ba010000008bcfe8668b1000d8742404d95c240433c9eb0a8da424000000008d4900")
FACTOR_OLD = bytes.fromhex(
    "83ec08568bf2e8f583faff8bd085d274388b0a83e11fe895ffffffd944b010d95c2404d9420c5ed95c2404d9059c414e00d8642404"
    "d9059c414e00d8642400dec9d844240083c408c3d9059c414e005e83c408c3") + b"\x90" * 12


class PlayingHurtError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _require(ok, message):
    if not ok:
        raise PlayingHurtError(message)


def _call(at: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - at - 5)


def _status_code() -> bytes:
    """Inside 0x13E190, behind "has he a table entry": EDI = the man, [ESP+4] = his healthy overall -> [ESP+4] = the quotient."""
    code = (b"\x75\x1c"                                 # jne done (as before)
            b"\xff\x77\x24\x80\x67\x27\x8f"             # push [edi+0x24] / and byte [edi+0x27], 0x8f: no status
            b"\x89\xf9\x6a\x01\x5a")                    # mov ecx, edi / push 1 / pop edx
    code += _call(STATUS + len(code), OVERALL)
    code += (b"\x8f\x47\x24"                            # pop [edi+0x24]
             b"\xd8\x74\x24\x04\xd9\x5c\x24\x04"        # fdiv [esp+4] / fstp [esp+4]
             b"\x31\xc9")                               # done: xor ecx, ecx
    return code.ljust(len(STATUS_OLD), b"\x90")


def _factor_code() -> bytes:
    """ECX = the man, EDX = the rating -> ST0 = the part he keeps: 1 - (1 - row) * severity, times SHARE for status 1 and 2."""
    code = b"\x56\x57\x89\xd6\x8b\x79\x24"              # push esi / push edi / mov esi, edx / mov edi, [ecx+0x24]
    code += _call(FACTOR + len(code), INJURY)
    code += (b"\xd9\xe8\x85\xc0\x74\x29"                # fld1 / test eax, eax / jz healthy
             b"\x89\xc2\x8b\x08\x83\xe1\x1f")           # mov edx, eax / mov ecx, [eax] / and ecx, 31
    code += _call(FACTOR + len(code), GROUP)            # (keeps EDX)
    code += (b"\xd8\x64\xb0\x10\xd8\x4a\x0c"            # fsub [eax+esi*4+0x10] / fmul [edx+0xc]
             b"\xc1\xef\x1c\x83\xe7\x07\x4f"            # shr edi, 28 / and edi, 7 / dec edi
             b"\x83\xff\x01\x77\x06"                    # cmp edi, 1 / ja full
             + b"\xd8\x0d" + struct.pack("<I", SHARE_VA)  # fmul [SHARE]
             + b"\xd9\xe8\xde\xe1"                      # full: fld1 / fsubrp
               b"\x5f\x5e\xc3")                         # healthy: pop edi / pop esi / ret
    code = code.ljust(SHARE_VA - FACTOR, b"\x90") + struct.pack("<f", SHARE)
    return code.ljust(len(FACTOR_OLD), b"\x90")


def sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("status_overall", STATUS, STATUS_OLD, _status_code()), ("injury_factor", FACTOR, FACTOR_OLD, _factor_code())]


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
    _require(state in ("retail", "applied"), "foreign or mixed injury factor")
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    _require(status(patched) == "applied", "injury factor postcondition failed")
    return patched, {**common, **receipt, "status": "applied",
                     "sites": [dict(label=label, va=hex(va), size=len(old)) for label, va, old, _new in sites()]}
