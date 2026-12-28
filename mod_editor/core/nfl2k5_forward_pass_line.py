"""Illegal forward pass: flag only a passer and ball that are fully past the line of scrimmage at release (b81).

12/22 stream, 1:52:04, a flag with the quarterback more than a yard behind the line: "That's not past the line!"

How retail decides (USA ``default.xbe``, read from the binary and run in Unicorn by the test).  ``FUN_000B2950`` runs
once, when the ball leaves the hand (0xB7450 -> 0xB6700 -> 0xB44C0), and asks ``FUN_00236570`` for one of four answers:

    0  flag            1  past the line, not called (a coach can challenge it)
    3  no flag         2  LEGAL, flagged anyway (a coach can challenge it)

* The honest test looks only at the centre of the ball, so a passer behind the line with his arm out is flagged.
* With Challenges on, the referee errs on purpose: the line moves up to about 1.2 yards for the call.  Moved toward the
  passer it gives answer 2, the flag in the video.

This module rewrites ``FUN_00236570`` in place (247 retail bytes, one caller, no cave).  A pass is past the line only when
the ball, both feet and the hips are each more than MARGIN_CM beyond it.  Everything else answers 3.  Answer 2 no longer
exists.  Answer 1 (the referee misses a real one, which can be challenged) stays as it was, and so does the flag for
a team that is not the one that snapped the ball.
"""
from __future__ import annotations

import hashlib
import struct

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_forward_pass_line"
BUILD_CAPTION = "Illegal forward pass only when fully past the line"
HELP_TEXT = ("The flag for an illegal forward pass now needs the ball, both feet and the hips of the passer past the line "
             "of scrimmage when the ball leaves his hand. The original game looked only at the ball, and with Challenges "
             "on it sometimes flagged a legal pass on purpose. A referee can still miss a real one, which you can "
             "challenge.")
REQUESTS = ()                     # in place: no executable cave, data or file growth

SITE = 0x00236570
SITE_SIZE = 247                   # to the end of the last `ret 8` at 0x236664
RETAIL_SHA256 = "a03f4c61d958902750e46ce3a7fc38b698e9c7ef486ae87cf39a46aded2e51d9"
CALLER = 0x000B2950               # the only caller; ESI is the passer there
CALLER_SIZE = 0x140               # with its four-entry answer table at 0xB2A80
CALLER_SHA256 = "12b196b7e0ce54a98b0118fd16929e1b7e92b12ddbb0736bde9781bae9d67a74"
SNAP_TEAM = 0x00E60288            # the team that snapped the ball
ERROR_ROLL = 0x00BE5048           # signed: which way the referee errs on this play
MAY_ERR, ERROR_SIZE = 0x00235EA0, 0x00235E30
FOOT_BONES = (4, 8)               # the two bones the game's own two-feet catch rule reads (0x158A20 -> 0x1578D0)
MARGIN_CM = 15.0                  # half a football (14 cm), and heel or hip depth behind the bone


class ForwardPassLineError(ValueError):
    """The routine is foreign or the patched executable does not read back."""


def site() -> bytes:
    """The replacement.  ECX team, EDX ball position, ESI passer, [ebp+8] line z, [ebp+12] offence direction; ret 8."""
    out, labels, short, near = bytearray(), {}, [], []

    def b(text):
        out.extend(bytes.fromhex(text))

    def jump(op, label):
        out.extend(bytes([op, 0]))
        short.append((len(out) - 1, label))

    def call(target):
        out.extend(b"\xe8" + bytes(4))
        near.append((len(out) - 4, target))

    b("55 8bec 53 57 8bf9 8bda")                       # push ebp ; mov ebp,esp ; push ebx ; push edi ; edi=team ; ebx=ball
    b("3b3d" + struct.pack("<I", SNAP_TEAM).hex())     # cmp edi, [team that snapped it]
    jump(0x75, "flag")
    b("8bc3")
    call("behind")
    jump(0x75, "legal")
    for bone in FOOT_BONES:
        b("8b4604 05" + struct.pack("<I", bone * 0x40 + 0x30).hex())   # mov eax,[esi+4] ; add eax, bone's position
        call("behind")
        jump(0x75, "legal")
    b("8b4618 83c030")                                 # the player's own position (hips)
    call("behind")
    jump(0x75, "legal")
    b("ba06000000 8bcf")
    call(MAY_ERR)
    b("85c0")
    jump(0x74, "flag")
    b("f605" + struct.pack("<I", ERROR_ROLL + 3).hex() + "80")          # an error toward the passer changes nothing here
    jump(0x75, "flag")
    b("68bc74db42 ba06000000 8bcf")
    call(ERROR_SIZE)                                   # st0 = how far the referee is off
    b("d94308 d86508 da4d0c ded9 dfe0 80e401 0fb6c4")  # 1 when the ball is past the line by less than that
    jump(0xEB, "done")
    labels["legal"] = len(out)
    b("6a03 58")
    jump(0xEB, "done")
    labels["flag"] = len(out)
    b("33c0")
    labels["done"] = len(out)
    b("5f 5b 5d c20800")
    labels["behind"] = len(out)                        # NZ when the point at EAX is not MARGIN_CM past the line
    b("d94008 d86508 da4d0c d81d")
    constant = len(out)
    b("00000000 dfe0 f6c401 c3")
    labels["margin"] = len(out)
    out.extend(struct.pack("<f", MARGIN_CM))
    struct.pack_into("<I", out, constant, SITE + labels["margin"])
    for at, label in short:
        delta = labels[label] - at - 1
        assert -128 <= delta <= 127
        out[at] = delta & 0xFF
    for at, target in near:
        target = SITE + labels[target] if isinstance(target, str) else target
        struct.pack_into("<i", out, at, target - (SITE + at + 4))
    assert len(out) <= SITE_SIZE
    return bytes(out).ljust(SITE_SIZE, b"\xcc")


def status(payload: bytes) -> str:
    try:
        image = XbeImage(payload)
        raw, caller = image.read(SITE, SITE_SIZE), image.read(CALLER, CALLER_SIZE)
    except (ValueError, struct.error, IndexError, OSError):
        return "foreign"
    if hashlib.sha256(caller).hexdigest() != CALLER_SHA256:
        return "foreign"
    if raw == site():
        return "applied"
    return "retail" if hashlib.sha256(raw).hexdigest() == RETAIL_SHA256 else "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "foreign":
        raise ForwardPassLineError("foreign forward-pass ruling at 0x236570 / 0xB2950; rebuild from a supported USA retail source")
    if state == "applied":
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    off = XbeImage(payload).offset(SITE, SITE_SIZE)
    out = bytearray(payload)
    out[off:off + SITE_SIZE] = site()
    section = _section_for_offset(_sections(bytes(out)), off)
    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != "applied":
        raise ForwardPassLineError("forward-pass ruling read-back failed")
    return result, {"edits": [{"label": "illegal_forward_pass_ruling", "va": hex(SITE), "bytes": SITE_SIZE}],
                    "margin_cm": MARGIN_CM, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


__all__ = ["BUILD_CAPTION", "ForwardPassLineError", "HELP_TEXT", "MARGIN_CM", "OWNER", "REQUESTS", "apply", "site", "status"]
