"""Last names on jerseys without stripes: the texture level of the six name materials (b81).

A name is drawn into a 256 x 32 picture with three sizes, and its materials ask the console to blend between them.  The
player model set-up (the loop at 0x90C60) then adds a level offset to nine named materials from the
table at 0x4EEFB0, pairs of name pointer and float, on top of the game-wide offset of -1.0 (0x73EED).  The three skin rows
hold -2.5, the six name rows (PLAYERNAME, PLAYERNAME_long and the four NECKROLL copies) -1.0.  So a name is drawn two
sizes too sharp, nearly always from the full picture, and seen at a slant or from afar its letters break up into stripes
and dots.  The numbers beside it have only the game-wide -1.0.  The original game and beta 80 hold the same table.

With that alone the smaller sizes come into use, and those are damaged: the routine that puts a name together from the kit's
letter strip (0x1C2140) copies all three sizes with the same start and width, halved and rounded down.  A letter 11 columns
wide is 2.75 wide in the smallest size and loses its right edge (D reads as "[").  The strip itself is fine.

So this module changes two things, both in place:
* the six floats of the table;
* the name routine: letters start on even columns (one or two free columns between two letters, always one before) and the
  copied width is rounded up to a multiple of four.  The width sum used for centring counts the same way.  The strip's cells
  lie 32 columns apart and the copy clips at both edges, so nothing foreign is read and nothing is written outside.

The name also moves to the middle of the back.  The six name surfaces meet the seam of the back at column 129.9 of the 256
columns, not at 128, and the last column of a letter is empty: the original sets a name 1.0 % of the back's width left of the
seam (0.5 to 1.7), whole letters alone would make that 1.4 (up to 2.6).  Names now start four columns further right: 0.1 %
on average, 0.8 at most (157 kits, 40 names).  The numbers have always been centred.

No memory, no texture; numbers, skin and every other material stay.
"""
from __future__ import annotations

import hashlib
import struct

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_smooth_names"
BUILD_CAPTION = "Last names on jerseys without stripes"
HELP_TEXT = ("Keeps the last names on the back readable when a player is turned or far away. The original game draws them "
             "too sharp and cuts the right edge off the letters in the small sizes, so they break up into stripes and "
             "dots. It also sets the name in the middle above the number. Numbers and fonts stay as they are; the gap between two letters can be one dot wider.")
REQUESTS = ()                     # in place: no executable cave, data or file growth

TABLE = 0x004EEFB0                # nine rows: name pointer, level offset
ROWS = 9
FIRST_NAME_ROW = 3
RETAIL_TABLE_SHA256 = "f568cb0c563532201d9aa4c69aedffde8748b30dfa0388e94e86c46ec65957dd"
CODE = 0x00090C60                 # the loop that reads the table and writes the materials
CODE_SIZE = 0xD2
CODE_SHA256 = "e6bad8182fb347c3c56703cd967fd92fa23a47cffdbde7f85256bc9dcddd8a6d"
GLOBAL = 0x00073EED               # push -1.0 ; call FUN_0002FC10: the game-wide offset
GLOBAL_BYTES = bytes.fromhex("68000080bfe819bdfbff")
GAME_WIDE = -1.0
RETAIL_BIAS = -1.0
BIAS = 0.5                        # with the game-wide -1.0: -0.5 in all.  Chosen in the game (same moment, five values):
                                  # -1.0 keeps dots at a slant, 0.0 loses the letters' crossbars, up close all look alike

WIDTH, WIDTH_SIZE = 0x001C20F0, 0x50        # columns a name takes (used for centring), called by the name routine only
WIDTH_SHA256 = "24f62b61ec3d5662eb95d7d9645a2f28eb7fee4ac7381d117f9e8204cd16b07c"
LETTERS, LETTERS_SIZE = 0x001C2140, 0x17A   # the name routine
LETTERS_SHA256 = "cbb4735a1b7d6a0a03a9b6d9ce0b722a41e1feb01a7a19476135a29a96818f3e"
# address, original bytes, new bytes (padded with nop)
CODE_EDITS = (
    # width: `or eax,1` after the letter's width; the rest of the routine moves down by three into its padding
    (0x1C2102, "742f", "7432"), (0x1C211D, "7409", "740c"),
    (0x1C2124, "03c303f8668b445602426685c075d18bc75f2bc35dc2040090909090",
     "83c80103c303f8668b445602426685c075ce8bc75f2bc35dc2040090"),
    # start: add edi,7 ; sar edi,2 ; lea ebx,[edi+edi] (an even column, four further right than without the 7) ; the load between
    (0x1C21E5, "8bc7992bc28bd88b442458d1fb", "83c707c1ff028d1c3f8b442458"),
    (0x1C221E, "7e69", "7e64"),                                   # way out for an empty text, follows the shorter loop
    # copy: lea ecx,[edi+3] ; and ecx,-4 for the width; the three zero fields keep the zeros of the clearing at the top
    (0x1C2241, "8b4c24500fb77c81020fb70c81894c241c8d4c241889542420897c242489542428895c243089542434",
     "8b4c24500fb77c81020fb70c81894c241c8d4f0383e1fc894c24248d4c2418895c2430"),
    # advance: or edi,1 ; add ebx,edi ; inc ebx (the gap is always 1).  After the last letter: sub ebx,4 before the end is
    # reported, so the game picks the narrow surface for long names at the same width as before ; ecx holds the pointer
    (0x1C2277, "8d042f03d88b442414463bf07c9b895c24548b44245c3bc2741a", "83cf0103df43463b7424147c9c83eb04895c24548b4c245ce31a"),
    (0x1C22A9, "d918", "d919"),
)


class SmoothNamesError(ValueError):
    """The table or its reader is foreign, or the patched executable does not read back."""


def value_offsets() -> tuple[int, ...]:
    return tuple(TABLE + 8 * row + 4 for row in range(FIRST_NAME_ROW, ROWS))


def _with(table: bytes, bias: float) -> bytes:
    out = bytearray(table)
    for va in value_offsets():
        struct.pack_into("<f", out, va - TABLE, bias)
    return bytes(out)


def _routines(old: bytes, new: bool) -> bytes:
    """The two routines (one after the other in the file, 0x1C20F0 to 0x1C22BA) with the edits in or out."""
    out = bytearray(old)
    for va, before, after in CODE_EDITS:
        before, after = bytes.fromhex(before), bytes.fromhex(after)
        after += b"\x90" * (len(before) - len(after))
        at = va - WIDTH
        if bytes(out[at:at + len(before)]) not in (before, after):
            raise ValueError("foreign name routine")
        out[at:at + len(before)] = after if new else before
    return bytes(out)


def _code_state(image: XbeImage) -> str:
    now = image.read(WIDTH, LETTERS - WIDTH + LETTERS_SIZE)
    old = _routines(now, False)
    if hashlib.sha256(old[:WIDTH_SIZE]).hexdigest() != WIDTH_SHA256 or \
            hashlib.sha256(old[LETTERS - WIDTH:]).hexdigest() != LETTERS_SHA256:
        return "foreign"
    return {old: "retail", _routines(now, True): "applied"}.get(now, "foreign")


def status(payload: bytes) -> str:
    try:
        image = XbeImage(payload)
        letters = _code_state(image)
        table, code, glob = image.read(TABLE, 8 * ROWS), image.read(CODE, CODE_SIZE), image.read(GLOBAL, len(GLOBAL_BYTES))
    except (ValueError, struct.error, IndexError, OSError):
        return "foreign"
    if hashlib.sha256(code).hexdigest() != CODE_SHA256 or glob != GLOBAL_BYTES or \
            hashlib.sha256(_with(table, RETAIL_BIAS)).hexdigest() != RETAIL_TABLE_SHA256:
        return "foreign"
    state = {_with(table, RETAIL_BIAS): "retail", _with(table, BIAS): "applied"}.get(table, "foreign")
    return state if state == letters else "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "foreign":
        raise SmoothNamesError("foreign name level table (0x4EEFB0) or name routine (0x1C20F0); rebuild from a supported USA retail source")
    if state == "applied":
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    image = XbeImage(payload)
    out = bytearray(payload)
    off = image.offset(TABLE, 8 * ROWS)
    out[off:off + 8 * ROWS] = _with(image.read(TABLE, 8 * ROWS), BIAS)
    size = LETTERS - WIDTH + LETTERS_SIZE
    code = image.offset(WIDTH, size)
    out[code:code + size] = _routines(image.read(WIDTH, size), True)
    for at in (off, code):
        section = _section_for_offset(_sections(bytes(out)), at)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != "applied":
        raise SmoothNamesError("name level table read-back failed")
    return result, {"edits": [{"label": "name_level_offset", "va": hex(va), "bytes": 4} for va in value_offsets()] +
                             [{"label": "name_letters", "va": hex(va), "bytes": len(old) // 2} for va, old, _new in CODE_EDITS],
                    "bias": BIAS, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


__all__ = ["BIAS", "BUILD_CAPTION", "HELP_TEXT", "OWNER", "REQUESTS", "SmoothNamesError", "apply", "status", "value_offsets"]
