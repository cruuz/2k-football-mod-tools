"""The small c of Mc names on the jersey back: McCAFFREY instead of MCCAFFREY (b81).

Every nameplate strip holds 29 letters in the order ``' - A..Z c``.  The last one is the small c, drawn and measured in
every kit, but the game never asks for it: ``FUN_001C20B0`` turns a character of the surname into a letter number and
folds every small letter into its capital (USA ``default.xbe``, read from the binary and run in Unicorn by the test).

Its only two callers are the width of the whole name (0x1C2115 in ``FUN_001C20F0``) and the drawing of each letter
(0x1C2237 in ``FUN_001C2140``), so one change moves both and the name stays centred.

This module rewrites the 64 bytes in place (no cave, no growth).  A ``c`` between ``M`` and a capital A to Z answers 28.
Every other character answers as before.  Only EAX and ECX change, as in retail; both callers keep a value in EDX.
The two callers may carry the edits of ``nfl2k5_smooth_names``, which leave both calls and the value in EDX alone.
Rosters spell these names "McCaffrey"; a name stored as "Mccaffrey" or "MCCAFFREY" prints as before.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_smooth_names as smooth_names
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_name_small_c"
BUILD_CAPTION = "Small c in Mc names on jerseys"
HELP_TEXT = ("Prints McCAFFREY and McMILLAN with a small c on the back of the jersey, as the clubs do today. The original "
             "game has a small c in the letters of every uniform but always prints a capital.")
REQUESTS = ()                     # in place: no executable cave, data or file growth

SITE = 0x001C20B0
SITE_SIZE = 64                    # to the start of FUN_001C20F0, two padding bytes included
RETAIL_SHA256 = "2921b6742159e9842525a8af144f1a55a278ef669f28114bc91315e3c1fd83af"
CALLER = 0x001C20F0               # the width of the whole name; the drawing (0x1C2140) follows it
CALLER_SIZE = 0x50
DRAW_CALL = 0x001C2235            # mov ecx, esi ; call FUN_001C20B0
SMALL_C = 28                      # the 29th letter of every strip and width table


class NameSmallCError(ValueError):
    """The routine is foreign or the patched executable does not read back."""


def site() -> bytes:
    """The replacement.  EAX = UTF-16 name, ECX = position; EAX = letter number or -1.  Uses EAX and ECX only."""
    code = bytes.fromhex(
        "8d0448"            # lea  eax, [eax+ecx*2]
        "e319"              # jecxz plain                  ; the first letter has none before it
        "8178fe4d006300"    # cmp  dword [eax-2], 'Mc'
        "7510"              # jne  plain
        "0fb74802"          # movzx ecx, word [eax+2]
        "83e941"            # sub  ecx, 'A'
        "83f919"            # cmp  ecx, 25
        "7704"              # ja   plain
        "6a1c 58 c3"        # push 28 ; pop eax ; ret
        "0fb708"            # plain: movzx ecx, word [eax]
        "33c0"              # xor  eax, eax
        "83f927"            # cmp  ecx, "'"
        "7417"              # je   done                    ; 0
        "40"                # inc  eax
        "83f92d"            # cmp  ecx, '-'
        "7411"              # je   done                    ; 1
        "83c920"            # or   ecx, 0x20
        "83e961"            # sub  ecx, 'a'
        "83f919"            # cmp  ecx, 25
        "7704"              # ja   none
        "40 03c1"           # inc  eax ; add eax, ecx      ; 2 to 27
        "c3"                # ret
        "f7d8"              # none: neg eax                ; -1
        "c3")               # done: ret
    assert len(code) == SITE_SIZE, len(code)
    return code


def status(payload: bytes) -> str:
    try:
        image = XbeImage(payload)
        raw, callers, draw = image.read(SITE, SITE_SIZE), smooth_names._code_state(image), image.read(DRAW_CALL, 7)
    except (ValueError, struct.error, IndexError, OSError):
        return "foreign"
    if callers == "foreign" or \
            draw != b"\x8b\xce\xe8" + struct.pack("<i", SITE - DRAW_CALL - 7):
        return "foreign"
    if raw == site():
        return "applied"
    return "retail" if hashlib.sha256(raw).hexdigest() == RETAIL_SHA256 else "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "foreign":
        raise NameSmallCError("foreign nameplate letter routine at 0x1C20B0; rebuild from a supported USA retail source")
    if state == "applied":
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    off = XbeImage(payload).offset(SITE, SITE_SIZE)
    out = bytearray(payload)
    out[off:off + SITE_SIZE] = site()
    section = _section_for_offset(_sections(bytes(out)), off)
    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != "applied":
        raise NameSmallCError("nameplate letter routine read-back failed")
    return result, {"edits": [{"label": "nameplate_letter_number", "va": hex(SITE), "bytes": SITE_SIZE}],
                    "letter": SMALL_C, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


__all__ = ["BUILD_CAPTION", "HELP_TEXT", "NameSmallCError", "OWNER", "REQUESTS", "SMALL_C", "apply", "site", "status"]
