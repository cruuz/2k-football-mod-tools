"""Fresh profiles start on Custom sliders tuned from Legend, not on Pro (b81).

The default profile starts on custom sliders built on the hardest difficulty and tuned for realism.
 This module changes only what a **fresh profile** starts with; it never edits a saved value.

How retail works (USA ``default.xbe``, read from the binary and run in Unicorn by the test):

* Difficulty is ``[0xE5FF84]``: 0 Rookie, 1 Pro, 2 All Pro, 3 Legend, 4 Custom.  ``FUN_000E3740`` writes the 18 live
  sliders for it (Human ``0xE600D4 + 4*i``, CPU ``0xE600F8 + 4*i``).  For Custom it copies them from an 18-float array at
  ``0xE60218`` (nine CPU values, then nine Human).  Block, live sliders and array are all in the options block that a
  profile and a franchise save carry.  Moving any slider in a menu refills the array and selects Custom.
* The defaults routine ``FUN_000E3B90`` stores difficulty 1, calls ``FUN_000E3740`` and then fills the array with 0.5
  through 18 calls that take 197 bytes (0xE3BA3..0xE3C67).  This module writes in exactly those bytes: copy TABLE to the
  array, select difficulty 4, call ``FUN_000E3740``, restore EBX = 0.5 and ESI = 1 for the retail code that follows,
  then the table and the online stub.  No cave and no other byte of the routine changes.
* Online sessions (``FUN_00127A70``: a session starts at 0x12D4E8, or ends at 0x64CC1) reset the options through the same
  defaults routine.  The session record carries only the difficulty NUMBER (``FUN_002A0BB0``), never the slider values,
  and the Create Match menu stops at Legend, so Custom there could give two consoles different sliders.  The one call at
  0x127AC9 therefore goes through the stub, which selects Pro after the reset, as retail does.

Saved profiles and franchises keep what they stored: every loader copies the whole block over the live one.  An older
profile therefore still holds the retail Custom set, 0.5 in all 18 places.  When somebody picks Custom
(``FUN_000E3740``, branch 0xE397E) and all 18 stored values are exactly 0.5, that branch first copies TABLE to the array;
one moved slider is enough to keep the player's own set.  The chosen difficulty itself is never changed.  The slider rows
(``FUN_000E3DC0``) fill the array from the live sliders and then ran ``FUN_000E3740`` only to copy the same values back;
that last jump is now a plain return, so sliders put back to 50 one by one do not jump to our values under the player.

Fumble (``[0xE60208]``) is one value for both teams and belongs to no difficulty.  The end of the defaults routine stores
EBX = 0.5 in Injury, Fumble and Interception; the Fumble store becomes one with its own value, FUMBLE, and the ten
instructions after it move back by four bytes into the padding (0xE3D7A..0xE3DBF; nothing jumps into that range).  Saved
profiles keep their stored 0.5, also when Custom is picked.  The online stub puts Fumble back to 0.5, because a session
does not carry it.  Injury and Interception stay at the retail 0.5.
"""
from __future__ import annotations

import hashlib
import struct

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_slider_default"
BUILD_CAPTION = "Start on realistic Custom sliders instead of Pro"
REQUESTS = ()                     # in place: no executable cave, data or file growth

# THE TABLE.  One line per slider, 0.0 to 1.0 (the menu shows 0 to 100): name, Human, CPU.
# Legend's own values (Human 0.25, CPU 0.75) except Catching.
# Catching: Human + CPU must add up to 1.0, because nfl2k5_catch_slider uses the SUM for both teams' drop rate.
SLIDERS = (
    ("Blocking", 0.25, 0.75),
    ("Passing", 0.25, 0.75),
    ("Running", 0.25, 0.75),
    ("Coverage", 0.25, 0.75),
    ("Pursuit", 0.25, 0.75),
    ("Tackling", 0.25, 0.75),
    ("Kicking", 0.25, 0.75),
    ("Fatigue", 0.25, 0.75),
    ("Catching", 0.50, 0.50),
)

# Fumble for both teams, 0.0 to 1.0 (retail 0.5).
FUMBLE = 0.55


def values_text(sliders=SLIDERS) -> str:
    """The table as players enter it on the slider screen (0 to 100), for the help text and the release notes."""
    return ", ".join(f"{name} {human * 100:g} / {cpu * 100:g}" for name, human, cpu in sliders)


HELP_TEXT = ("A fresh profile, and a new franchise started from it, begins on Custom difficulty with our slider values, "
             "which start from Legend and are tuned for realism. Every difficulty can still be picked in the options. "
             "Saved profiles and saved franchises keep their difficulty and sliders; to switch one of them to ours, go to "
             "Options, Difficulty and pick Custom (this works as long as its Custom sliders were never changed). "
             "If you had set all 18 sliders to 50 on purpose, picking Custom also brings in ours; just move yours back to 50. "
             "Moving a slider while on another difficulty replaces the Custom set, as in the original game. To get ours "
             "back, choose Custom and set these values (Human / CPU, out of 100): " + values_text() + ". The menu "
             "shows bars without numbers, and the Catching bars run to 200, so Catching 50 sits a quarter of the way along. "
             f"Fumble starts at {FUMBLE * 100:g} instead of 50, for both teams and on every difficulty; saved profiles keep "
             "their own Fumble value, also after picking Custom, so set it yourself if you want the same. "
             "If running the ball is too easy or too hard for you, move your own Blocking and Running sliders: lower is harder. "
             "A higher Running slider also makes your own pass coverage a little better. The build option \"Easier running for "
             "you\" is separate and these sliders do not turn it off; leave it out when you build if you don't want it. "
             "Online games still start on Pro with Fumble at 50.")
SLIDER_NAMES = ("Blocking", "Passing", "Running", "Coverage", "Pursuit", "Tackling", "Kicking", "Fatigue", "Catching")

DIFFICULTY = 0x00E5FF84
PRO, CUSTOM = 1, 4
CUSTOM_ARRAY = 0x00E60218         # nine CPU floats, nine Human floats
LOAD_DIFFICULTY = 0x000E3740
OPTIONS_DEFAULTS = 0x00077C50

SITE = 0x000E3BA3                 # mov ebx, 0.5 ; 18 x (push ebx ; mov ecx, i ; call FUN_000E3120)
SITE_END = 0x000E3C68
SITE_SIZE = SITE_END - SITE
RETAIL_SITE_SHA256 = "1296852a468fb8088e942ec4f587b30b9850f748e1281a3b24f6c9e31137572a"
HEAD = 0x000E3B90                 # push ebx ; push esi ; mov esi,1 ; push edi ; mov [difficulty],esi ; call
RETAIL_HEAD = bytes.fromhex("5356be01000000578935" "84ffe500" "e89dfbffff")
ONLINE_SITE = 0x00127AC9          # FUN_00127A70: call FUN_00077C50
PICK_SITE = 0x000E397E            # FUN_000E3740, Custom branch: xor ecx,ecx ; call FUN_000E3110 (first array value)
PICK_BACK = 0x000E3985
READ_CUSTOM = 0x000E3110
RETAIL_PICK = b"\x33\xc9\xe8" + struct.pack("<i", READ_CUSTOM - PICK_BACK)
ROW_SITE = 0x000E3F00             # FUN_000E3DC0 (a slider row moved): jmp FUN_000E3740
RETAIL_ROW = b"\xe9" + struct.pack("<i", LOAD_DIFFICULTY - ROW_SITE - 5)
ROW_RETURN = b"\xc3".ljust(5, b"\xcc")
UNTOUCHED = 0.5
RETAIL_ONLINE = b"\xe8" + struct.pack("<i", OPTIONS_DEFAULTS - ONLINE_SITE - 5)
FLOATS = 2 * len(SLIDER_NAMES)
FUMBLE_VA = 0x00E60208
RETAIL_FUMBLE = 0.5
TAIL_SITE = 0x000E3D7A            # FUN_000E3B90, its last 62 bytes and 8 bytes of padding
TAIL_SIZE = 70
RETAIL_TAIL = bytes.fromhex("891d0402e600" "891d0802e600" "891d0c02e600" "a39401e600" "890d9801e600" "a3a401e600"
                            "890da801e600" "c7050002e60002000000" "c70588ffe50002000000" "5bc3") + b"\x90" * 8


class SliderDefaultError(ValueError):
    """A site is foreign, a value is out of range, or the patched executable does not read back."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SliderDefaultError(message)


def _check(sliders) -> tuple:
    rows = tuple(tuple(row) for row in sliders)
    _require(tuple(row[0] for row in rows) == SLIDER_NAMES, "the slider table needs the nine sliders in game order")
    for name, *pair in rows:
        _require(len(pair) == 2 and all(type(v) is float and 0.0 <= v <= 1.0 for v in pair),
                 f"{name}: Human and CPU must be decimal numbers from 0.0 to 1.0")
    _require(abs(sum(rows[-1][1:]) - 1.0) < 1e-6, "Human Catching and CPU Catching must add up to 1.0")
    return rows


def table(sliders=SLIDERS) -> bytes:
    rows = _check(sliders)
    return struct.pack(f"<{FLOATS}f", *(row[2] for row in rows), *(row[1] for row in rows))


def _layout(values: bytes) -> tuple[bytes, int, int]:
    """The whole site, the address of the online stub and the address of the Custom check."""
    def call(op: bytes, target: int, at: int) -> bytes:
        return op + struct.pack("<i", target - at - 5)
    select = b"\xc7\x05" + struct.pack("<I", DIFFICULTY)
    table_va = (SITE + 48 + 3) & ~3
    out = b"\xbe" + struct.pack("<I", table_va)                      # mov esi, table
    out += b"\xbf" + struct.pack("<I", CUSTOM_ARRAY)                 # mov edi, custom array
    out += b"\x6a" + bytes([FLOATS]) + b"\x59\xf3\xa5"               # push 18 ; pop ecx ; rep movsd
    out += select + struct.pack("<I", CUSTOM)                        # mov [difficulty], 4
    out += call(b"\xe8", LOAD_DIFFICULTY, SITE + len(out))           # live sliders = the custom array
    out += b"\xbb" + struct.pack("<f", 0.5)                          # mov ebx, 0.5  (the retail tail uses both)
    out += b"\x6a\x01\x5e"                                           # push 1 ; pop esi
    out += call(b"\xe9", SITE_END, SITE + len(out))                  # jmp to the retail tail
    out = out.ljust(table_va - SITE, b"\xcc")
    _require(len(out) == table_va - SITE, "the default-slider code outgrew its slot")
    out += values
    stub = SITE + len(out)
    out += call(b"\xe8", OPTIONS_DEFAULTS, stub)                     # the reset an online session asked for
    out += b"\x6a" + bytes([PRO]) + b"\x8f\x05" + struct.pack("<I", DIFFICULTY)   # push 1 ; pop [difficulty]
    out += b"\xc7\x05" + struct.pack("<If", FUMBLE_VA, RETAIL_FUMBLE)               # mov [fumble], 0.5
    out += call(b"\xe9", LOAD_DIFFICULTY, SITE + len(out))           # Pro's sliders, then back to FUN_00127A70
    pick = SITE + len(out)                                           # Custom was picked: EDI and ESI are in use there
    out += b"\x57\xbf" + struct.pack("<I", CUSTOM_ARRAY)             # push edi ; mov edi, custom array
    out += b"\x6a" + bytes([FLOATS]) + b"\x59"                       # push 18 ; pop ecx
    out += b"\xb8" + struct.pack("<f", UNTOUCHED) + b"\xf3\xaf"      # mov eax, 0.5 ; repe scasd
    out += b"\x75\x11"                                              # jne keep  (one value differs: the player's own set)
    out += b"\x56\xbe" + struct.pack("<I", table_va)                # push esi ; mov esi, table
    out += b"\xbf" + struct.pack("<I", CUSTOM_ARRAY)                 # mov edi, custom array
    out += b"\x6a" + bytes([FLOATS]) + b"\x59\xf3\xa5\x5e"          # push 18 ; pop ecx ; rep movsd ; pop esi
    out += b"\x5f\x33\xc9"                                          # keep: pop edi ; xor ecx, ecx
    out += call(b"\xe8", READ_CUSTOM, SITE + len(out))              # the retail read of the first value
    out += call(b"\xe9", PICK_BACK, SITE + len(out))
    _require(len(out) <= SITE_SIZE, "the default-slider code outgrew the retail routine")
    return out.ljust(SITE_SIZE, b"\xcc"), stub, pick


def site(sliders=SLIDERS) -> bytes:
    return _layout(table(sliders))[0]


def online_site() -> bytes:
    return b"\xe8" + struct.pack("<i", _layout(table())[1] - ONLINE_SITE - 5)


def pick_site() -> bytes:
    return (b"\xe9" + struct.pack("<i", _layout(table())[2] - PICK_SITE - 5)).ljust(len(RETAIL_PICK), b"\x90")


def tail_site(fumble=None) -> bytes:
    """The end of the defaults routine with Fumble's own value; every other instruction is retail's, in retail's order."""
    fumble = FUMBLE if fumble is None else fumble
    _require(type(fumble) is float and 0.0 <= fumble <= 1.0, "Fumble must be a decimal number from 0.0 to 1.0")
    out = RETAIL_TAIL[:6] + b"\xc7\x05" + struct.pack("<If", FUMBLE_VA, fumble) + RETAIL_TAIL[12:62]
    _require(len(out) <= TAIL_SIZE, "the Fumble default outgrew the padding")
    return out.ljust(TAIL_SIZE, b"\x90")


def _decode_tail(raw: bytes):
    """The Fumble default of a tail this module wrote, else None."""
    value = struct.unpack_from("<f", raw, 12)[0]
    return round(value, 6) if 0.0 <= value <= 1.0 and tail_site(value) == raw else None


def _hooks() -> tuple:
    """label, address, retail bytes, our bytes: the places outside the defaults routine."""
    return (("online_reset_keeps_pro", ONLINE_SITE, RETAIL_ONLINE, online_site()),
            ("untouched_custom_gets_ours", PICK_SITE, RETAIL_PICK, pick_site()),
            ("slider_row_returns", ROW_SITE, RETAIL_ROW, ROW_RETURN))


def retail_site() -> bytes:
    """The 197 retail bytes, assembled (their hash is pinned)."""
    out = b"\xbb" + struct.pack("<f", 0.5)
    for i in range(FLOATS):
        out += b"\x53" + (b"\x33\xc9" if i == 0 else b"\x8b\xce" if i == 1 else b"\xb9" + struct.pack("<I", i))
        out += b"\xe8" + struct.pack("<i", 0x000E3120 - (SITE + len(out)) - 5)
    assert len(out) == SITE_SIZE and hashlib.sha256(out).hexdigest() == RETAIL_SITE_SHA256
    return out


def _decode(raw: bytes):
    """The slider rows of a site this module wrote (any legal values), else None."""
    at = _layout(table())[0].index(table())
    values = raw[at:at + 4 * FLOATS]
    if _layout(values)[0] != raw:
        return None
    floats = struct.unpack(f"<{FLOATS}f", values)
    if not all(0.0 <= v <= 1.0 for v in floats):
        return None
    n = len(SLIDER_NAMES)
    return tuple((name, round(floats[n + i], 6), round(floats[i], 6)) for i, name in enumerate(SLIDER_NAMES))


def settings(payload: bytes) -> dict:
    """{"state": retail | applied | foreign, "sliders": rows and "fumble": value when applied}."""
    try:
        image = XbeImage(payload)
        head, raw = image.read(HEAD, len(RETAIL_HEAD)), image.read(SITE, SITE_SIZE)
        tail = image.read(TAIL_SITE, TAIL_SIZE)
        hooks = [(image.read(va, len(old)), old, new) for _label, va, old, new in _hooks()]
    except (ValueError, struct.error, IndexError, OSError):
        return {"state": "foreign"}
    if head != RETAIL_HEAD:
        return {"state": "foreign"}
    if raw == retail_site() and tail == RETAIL_TAIL and all(found == old for found, old, _new in hooks):
        return {"state": "retail"}
    rows, fumble = _decode(raw), _decode_tail(tail)
    if rows is None or fumble is None or any(found != new for found, _old, new in hooks):
        return {"state": "foreign"}
    return {"state": "applied", "sliders": rows, "fumble": fumble}


def status(payload: bytes) -> str:
    return settings(payload)["state"]


def retail_view(va: int, raw: bytes) -> bytes:
    """``raw`` (read at ``va``) with this owner's exact site put back to retail, for owners that pin the routine around it."""
    at = SITE - va
    if at < 0 or at + SITE_SIZE > len(raw) or _decode(raw[at:at + SITE_SIZE]) is None:
        return raw
    return raw[:at] + retail_site() + raw[at + SITE_SIZE:]


def _rows(sliders) -> tuple:
    n = len(SLIDER_NAMES)
    floats = struct.unpack(f"<{FLOATS}f", table(sliders))
    return tuple((name, round(floats[n + i], 6), round(floats[i], 6)) for i, name in enumerate(SLIDER_NAMES))


def apply(payload: bytes, *, sliders=SLIDERS, fumble=FUMBLE) -> tuple[bytes, dict]:
    """Write the default in place (retail, or an earlier application with any values; anything else refuses)."""
    wanted, tail = _rows(sliders), tail_site(fumble)
    fumble = _decode_tail(tail)
    current = settings(payload)
    _require(current["state"] != "foreign",
             "foreign default-difficulty routine at 0xE3B90 / 0x127AC9 / 0xE397E / 0xE3F00 / 0xE3D7A; rebuild from a supported USA retail source")
    facts = {"difficulty": "Custom", "sliders": {name: {"human": h, "cpu": c} for name, h, c in wanted}, "fumble": fumble}
    if (current.get("sliders"), current.get("fumble")) == (wanted, fumble):
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": [], **facts}
    image = XbeImage(payload)
    out = bytearray(payload)
    edits = []
    for label, va, new in (("custom_slider_default", SITE, site(sliders)), ("fumble_default", TAIL_SITE, tail), *((label, va, new) for label, va, _old, new in _hooks())):
        off = image.offset(va, len(new))
        out[off:off + len(new)] = new
        section = _section_for_offset(_sections(bytes(out)), off)
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
        edits.append({"label": label, "va": hex(va), "bytes": len(new)})
    result = bytes(out)
    _require(settings(result) == {"state": "applied", "sliders": wanted, "fumble": fumble}, "default sliders read-back failed")
    return result, {**facts, "edits": edits, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


__all__ = ["BUILD_CAPTION", "FUMBLE", "HELP_TEXT", "OWNER", "REQUESTS", "SLIDERS", "SLIDER_NAMES", "SliderDefaultError", "apply",
           "online_site", "pick_site", "retail_site", "retail_view", "settings", "site", "status", "table", "tail_site",
           "values_text"]
