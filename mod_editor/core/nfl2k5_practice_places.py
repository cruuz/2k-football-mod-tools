"""Practice in more than one place (beta 81): outdoors or in the indoor hall, and sometimes rain outdoors.

A second, indoor place gives practice some variety, and the outdoor field can have rain.

How practice picks its place in the original game (read in the program): the practice menus point the current stadium row
(0xE5FE64) at the row whose bundles are named s32, and take time and weather from whatever the last screen left. The
match loader (0x64590) then calls 0x62BE0, which builds the bundle's name from the row's prefix (+0x0C), the time of day
and the weather, and takes the row's roof word (+0x18): a roof means no wind, rain or haze and 70 degrees.

What this owner does: it stands in front of that one call. For the practice modes (mode word 0 to 2) on the s32 row:

* the place is drawn by lot, half and half, never the same place more than twice in a row;
* the hall is a copy of the live s32 row in this owner's state with four words changed: the prefix (``p32``), the roof,
  the surface (synthetic turf) and the seats. One bundle, ``p32dd.iff``, serves every time of day, so the time is day;
* the hall has -1 seats (+0x04). The game counts its spectators from that word (0x97F10), nobody below one seat, and with
  nobody there it sets its crowd volume to 0 by itself (0xD0410) and back at the next load. It counts nobody in the
  practice modes anyway, but the 2-Minute Drill is a Situation game (mode 8) and had 10,884 people cheering in the hall.
  The real stadium sounds (nfl2k5_stadium_sound) ask the same word. Outdoors keeps its seats, fans and sounds;
* outdoors keeps the time of day the game chose, at 60 degrees. It is dry three times in four and rains once in four
  (light rain three times in four, else heavy). The practice screens have no weather choice; what an earlier Play Now
  game left in the weather setting (days ago, perhaps) is not used, and the setting itself is not written;
* Basic Training (mode 3) always runs outdoors in the dry.

Games never reach any of it: the row's prefix and the mode word are both checked, and the next practice or game sets the
row again itself. The lot is drawn from the processor's clock, so the game's own random numbers are not used up.

Allocation: two late owners (code, 160 bytes of state) appended by ``extend_scaleout``, so nothing moves.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_practice_places"
STATE_OWNER = "nfl2k5_practice_places_state"
CODE_SIZE, STATE_SIZE = 0x180, 0xA0
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (STATE_OWNER, "data", STATE_SIZE, 16))
CAVES = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False

SITE_VA, SITE_RETAIL, NAMER_VA = 0x645AF, bytes.fromhex("e82ce6ffff"), 0x62BE0
STREQ_VA = 0x30CF0                   # case-insensitive UTF-16 compare (ecx, edx) -> 1; keeps ebx, esi, edi, ebp
ROW_POINTER, MODE = 0xE5FE64, 0xE5FF80
TIME, TEMPERATURE, PRECIPITATION = 0xE60184, 0xE5FFA4, 0xE5FFAC
ROW_SIZE, ROW_SEATS, ROW_PREFIX, ROW_ROOF, ROW_GRASS = 0x80, 0x04, 0x0C, 0x18, 0x1C
PREFIX, HALL_PREFIX = "s32", "p32"
HALL_FILE = "p32dd.iff"
MOST_IN_A_ROW = 2
WARM = 0x42700000                    # 60 degrees: rain, never snow (the game's line is at freezing)
#: state words: the last place (0 outdoors, 1 hall), how often in a row, the game's own row, then the hall's row
LAST, RUN, REAL_ROW, HALL_ROW = 0x00, 0x04, 0x08, 0x10
STRINGS = CODE_SIZE - 16
GUARDS = (("match loader", 0x64590, 0x28, "3c0acf629a86ae00a539311a45f16704ccd0a906e54010bd5f69bff317c6995d"), ("text compare", STREQ_VA, 0x49,
           "e0fa07c12dbb43326a2cd20d8b61250dfd8362640ecd23cd47362b2e5037ce53"))
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class PracticePlacesError(ValueError):
    """The practice places cannot be installed on this executable."""


def _require(ok, message):
    if not ok:
        raise PracticePlacesError(message)


def code_for(code_va: int, state_va: int, *, hall: bool = True) -> bytes:
    """The page for these two allocations. Without ``hall`` practice stays outdoors and only the weather varies."""
    from .nfl2k5_moment_context import _Asm
    _require(type(hall) is bool, "the hall is on or off")
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()      # noqa: E731
    a = _Asm(code_va)
    a.b("53 56 57")                                              # push ebx, esi, edi
    a.b("8b35" + word(ROW_POINTER) + "85f6"); a.j32("0f84", "out")      # esi = the current row
    a.b("bf" + word(state_va))                                   # edi = state
    a.b("8d47" + f"{HALL_ROW:02x}" + "3bf0"); a.j8("75", "own")         # still on the hall's row (a reload without a menu)?
    a.b("8b77" + f"{REAL_ROW:02x}" + "8935" + word(ROW_POINTER))        # then back to the game's own row first
    a.label("own")
    a.b("8b4e" + f"{ROW_PREFIX:02x}" + "ba" + word(code_va + STRINGS)); a.j32("e8", STREQ_VA)
    a.b("85c0"); a.j32("0f84", "out")                            # not the practice row: nothing at all
    a.b("a1" + word(MODE) + "83f803"); a.j32("0f84", "dry"); a.j32("0f87", "out")
    a.b("0f31 69c0 b179379e 8bd8")                               # rdtsc ; imul eax,eax,golden ratio ; ebx = the lot
    if hall:
        a.b("8b0f 8bd1")                                         # ecx = edx = the last place
        a.b("837f" + f"{RUN:02x}{MOST_IN_A_ROW:02x}"); a.j8("72", "lot")
        a.b("83f201"); a.j8("eb", "place")                       # often enough in a row: the other place
        a.label("lot"); a.b("8bd3 c1ea1f")                       # edx = the lot's top bit
        a.label("place")
        a.b("3bd1"); a.j8("75", "new"); a.b("ff47" + f"{RUN:02x}"); a.j8("eb", "kept")
        a.label("new"); a.b("8917 c747" + f"{RUN:02x}" + word(1))
        a.label("kept"); a.b("85d2"); a.j8("74", "outdoors")
        a.b("8977" + f"{REAL_ROW:02x}")                          # the hall: the live row copied, four words changed
        a.b("57 83c7" + f"{HALL_ROW:02x}" + "b9" + word(ROW_SIZE // 4) + "fc f3a5 5f")
        a.b("c747" + f"{HALL_ROW + ROW_PREFIX:02x}" + word(code_va + STRINGS + 8))
        a.b("c747" + f"{HALL_ROW + ROW_ROOF:02x}" + word(1))
        a.b("8367" + f"{HALL_ROW + ROW_GRASS:02x}" + "00")           # synthetic turf, as in every dome with turf
        a.b("834f" + f"{HALL_ROW + ROW_SEATS:02x}" + "ff")           # -1 seats: no crowd to hear
        a.b("8d47" + f"{HALL_ROW:02x}" + "a3" + word(ROW_POINTER))
        a.b("8325" + word(TIME) + "00"); a.j8("eb", "dry")
        a.label("outdoors")
    a.b("c705" + word(TEMPERATURE) + word(WARM))
    a.b("f7c3" + word(0x60000000)); a.j8("75", "dry")                   # three in four: dry
    a.b("8bc3 25" + word(0x005FFFFF) + "0d" + word(0x3E800000))         # rain 0.25 to 0.44, the game's light rain
    a.b("f7c3" + word(0x18000000)); a.j8("75", "falls")
    a.b("05" + word(0x00800000))                                        # one rain in four: twice that, heavy
    a.label("falls")
    a.b("a3" + word(PRECIPITATION)); a.j8("eb", "out")
    a.label("dry"); a.b("8325" + word(PRECIPITATION) + "00")
    a.label("out"); a.b("5f 5e 5b"); a.j32("e9", NAMER_VA)
    code, _labels = a.assemble()
    _require(len(code) <= STRINGS, f"the code is {len(code)} bytes")
    text = (PREFIX + "\0").encode("utf-16le") + (HALL_PREFIX + "\0").encode("utf-16le")
    return code.ljust(STRINGS, b"\xcc") + text


def site_bytes(code_va: int) -> bytes:
    return b"\xe8" + struct.pack("<i", code_va - SITE_VA - 5)


def _allocations(payload):
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)}
    if not rows:
        return None
    _require(set(rows) == {OWNER, STATE_OWNER} and all((rows[o]["kind"], rows[o]["size"]) == (k, s)
                                                       for o, k, s, _a in REQUESTS), "foreign practice allocation")
    return rows[OWNER]["va"], rows[STATE_OWNER]["va"]


def _recognize(payload):
    """(state, allocations, hall) or an error."""
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    for name, va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
        if va <= SITE_VA < va + size:
            blob[SITE_VA - va:SITE_VA - va + 5] = SITE_RETAIL
        _require(hashlib.sha256(blob).hexdigest() == digest, f"the {name} at {va:#x} is not retail")
    found = _allocations(payload) if space.status(payload) == "applied" else None
    now = image.read(SITE_VA, 5)
    if now == SITE_RETAIL:
        _require(found is None or image.read(found[0], CODE_SIZE) == b"\xcc" * CODE_SIZE, "a filled page without its call")
        return "retail", found, None
    _require(found is not None and now == site_bytes(found[0]), "a foreign call in the match loader")
    page = image.read(found[0], CODE_SIZE)
    for hall in (True, False):
        if page == code_for(*found, hall=hall):
            return "applied", found, hall
    raise PracticePlacesError("a foreign practice page")


def status(payload: bytes) -> str:
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def can_install(payload: bytes) -> bool:
    try:
        return space.status(payload) == "applied" and space.is_scaleout(payload) and status(payload) != "foreign"
    except _ERRORS:
        return False


def has_hall(payload: bytes) -> bool:
    """The installed code goes to the hall at all (``apply(hall=True)``)."""
    state, _found, hall = _recognize(payload)
    return state == "applied" and hall is True


def verify(payload: bytes, *, enabled: bool = True, hall: bool = True) -> dict:
    state, found, has_hall = _recognize(payload)
    _require(state == ("applied" if enabled else "retail") and (not enabled or has_hall is hall),
             "the practice places do not match the requested state")
    return dict(owner=OWNER, state=state, hall=has_hall, code_va=hex(found[0]) if enabled else None)


def reservations(payload: bytes) -> list[dict]:
    verify(payload, hall=_recognize(payload)[2])
    rows = [r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)]
    return rows + [dict(owner=OWNER, start=hex(SITE_VA), end=hex(SITE_VA + 5), size=5,
                        basis="pinned 5-byte call in the match loader, sent through the practice page")]


def _write_site(payload, data):
    image = XbeImage(payload)
    buf = bytearray(payload)
    at = image.offset(SITE_VA, 5)
    buf[at:at + 5] = data
    header = image.section(SITE_VA, 5).header
    for section in _sections(bytes(buf)):
        if section.header_offset == header:
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
    return bytes(buf)


def apply(payload: bytes, *, hall: bool = True) -> tuple[bytes, dict]:
    """The page first, then the call. Idempotent; a disc with the other choice has to be rebuilt."""
    state, found, has_hall = _recognize(payload)
    receipt = dict(owner=OWNER, hall=hall, runtime_witnessed=False)
    if state == "applied":
        _require(has_hall is hall, "the practice places are installed with the other choice")
        return payload, dict(receipt, state="applied", already_applied=True, changed_bytes=0, code_va=hex(found[0]))
    _require(can_install(payload), "the practice places need the scale-out allocator")
    before = payload
    if found is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
        found = _allocations(payload)
    payload, _ = space.install_code(payload, OWNER, code_for(*found, hall=hall))
    payload = _write_site(payload, site_bytes(found[0]))
    _require(_recognize(payload) == ("applied", found, hall) and space.status(payload) == "applied",
             "the practice places did not read back")
    return payload, dict(receipt, state="applied", already_applied=False, code_va=hex(found[0]), state_va=hex(found[1]),
                         changed_bytes=space.count_differing_bytes(before, payload))


def revert(payload: bytes) -> tuple[bytes, dict]:
    """The call back first, then the page emptied (the two allocations stay, as for every late owner)."""
    state, found, _hall = _recognize(payload)
    if state == "retail":
        return payload, dict(owner=OWNER, state="retail", changed_bytes=0)
    result = _write_site(payload, SITE_RETAIL)
    result, _ = space.install_code(result, OWNER, b"\xcc" * CODE_SIZE, previous=XbeImage(payload).read(found[0], CODE_SIZE))
    _require(status(result) == "retail", "the practice places did not come off")
    return result, dict(owner=OWNER, state="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["CODE_SIZE", "HALL_FILE", "OWNER", "REQUESTS", "PracticePlacesError", "apply", "can_install", "code_for",
           "reservations", "revert", "status", "verify"]
