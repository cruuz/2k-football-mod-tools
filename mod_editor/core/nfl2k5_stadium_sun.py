"""Which roofed stadiums let the sun in by day, and field shadows that really darken the turf (default.xbe).

Player shadows. The game draws one clear shadow outdoors by day (strength 0.565, afternoon 0.451) and four faint
floodlight shadows (0.09 each) at night and in every stadium whose row says "indoor", even at 1 PM. Retail exempts two
roofed stadiums by comparing the stadium's NAME (0x9A1E0 for the shadow, its twin 0x63FB0 for the light on the players):
Texas Stadium and Reliant Stadium. Our renamed rows no longer match those names. ``SUN`` replaces both comparisons with one
byte per stadium number (the digits of the row's asset code, "s15" -> 15): 0 keeps the game's own rule, any other value
is the day shadow's strength in units of 0.005 (low seven bits; 113 = 0.565, the outdoor value; afternoon is 0.8 of it). The table lies
in the 60 bytes of the two retired names; no new space is used. Night games, bad outdoor weather, codes that do not read
"sNN" (the Super Bowl rows "h42", the moment fields "a26") and numbers above 59 keep the game's own rule. The light the
two names chose by day (0x4E75F0) shines straight down, so its shadow hides under the player; an entry with DAY_LIGHT
uses the outdoor day light (0x4E73B0) instead.

Majestic 13 (nfl2k5_majestic13_xbe and nfl2k5_majestic13_rig, stadium number 49). Its name rule rewrites the same two
routines and its light tables hook the selector's day load. With both modules on, this module's code is the one in the
two routines and the venue gets its rule from the table (``SUN[49]``: the outdoor strength, the rule's own light); the
rig's day hook sits at ``DAY_HOOK_VA`` in this module's branch instead of at 0x64256. ``apply_sun`` and ``restore_sun``
hand the sites over in either order. The two constants behind the twin's code make 113 come out as the game's own 0.565
by day and 0.451 in the afternoon, bit for bit.

Field shadow. The stadium's "shadow" texture is blended so that it removes only the sheen of the grass detail layer, about
8 to 10 percent by day. ``TURF`` rewires three register combiner words of that layer's shader (static data, no extra
pass) so the layer's output alpha is detail alpha x (1 - shadow): the turf under it, numbers, logos and end zones
included, is multiplied by it. Every "shadow" texture on the disc must then hold alpha = (1 - keep) x 255.

UNWITNESSED in game until a report says otherwise.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_stadium_sun"
LABEL = "UNWITNESSED"
TABLE_VA, TABLE_SIZE = 0xE66314, 60
OUTDOOR = 113                                    # x 0.005 = 0.565, the outdoor day strength
SOFT = 66                                        # 0.33: sun through a clear roof, weaker than outdoors
DAY_LIGHT = 0x80                                 # also light the players with the outdoor day light (its sun is slanted)

#: stadium number -> day shadow strength (units of 0.005, up to 127), plus DAY_LIGHT, judged from day game photos.
#: Unlisted: as retail draws any indoor or outdoor stadium. s15 is U.S. Bank Stadium (clear roof).
#: 2026 broadcasts of day games (12/22, three frames each): players throw no shadow at SoFi, Las Vegas, Dallas, Houston,
#: Atlanta and Indianapolis, so none of them has an entry; Houston (37) loses the outdoor shadow retail gave it by name.
SUN = {15: SOFT | DAY_LIGHT, 49: OUTDOOR}         # s49: Majestic 13 (no other row carries that code), the open-roof rule

RETAIL_NAMES = bytes.fromhex(
    "5400650078006100730020005300740061006400690075006d000000520065006c00690061006e0074002000530074006100"
    "6400690075006d000000")
RETAIL_SHADOW = bytes.fromhex(
    "e87bd2fdff8b00ba1463e6008bc8e8fd6af9ff85c07406b801000000c3e85ed2fdff8b00ba3063e6008bc8e8e06af9fff7d8"
    "1bc0f7d8c390909090909090909083ec08e8b8ffffff85c07454e8cf78fcff85c00f85b5000000e8f278fcff85c00f85a800"
    "0000e8e58e040085c00f859b000000e8e88e040085c0c7055465b60001000000740dc744240079e9e63ee98d000000c74424"
    "00d7a3103fe980000000")
SUN_SHADOW = bytes.fromhex(
    "e87bd2fdff8b400c66833873752d668378060075260fb748020fb7500483e93083ea3083f905771383fa09770e8d0c898d04"
    "4a0fb6801463e600c331c0c3909083ec08e8b8ffffff85c0745483e07f89442404e8c878fcff85c07510e8ef78fcff85c075"
    "07e8e68e040085c00f859c000000e8e98e0400db442404d80ddc3f0600c7055465b6000100000085c07406d80de03f0600d9"
    "1c24e983000000909090")
RETAIL_TWIN = bytes.fromhex(
    "e8ab3401008b00ba6419e6008bc8e82dcdfcff85c07406b801000000c3e88e3401008b00ba8019e6008bc8e810cdfcfff7d8"
    "1bc0f7d8c3")
SUN_TWIN = bytes.fromhex(
    "e92b620300909090e823620300b9b0734e0084c07805b9f0754e00e98b020000909090909090909090909090" "0ad7a33bcf584c3f"
    "909090")
#: the day table's load in the twin: "mov ecx, 0x4E75F0" at 0x63FC6. Majestic 13's rig puts its 5-byte call there, after the
#: flags have been used; the call keeps nothing but ecx, as the code after it needs.
DAY_LOAD = bytes.fromhex("b9f0754e00")
DAY_HOOK_VA, SELECTOR_DAY_VA = 0x63FC6, 0x64256
MAJESTIC_NUMBER = 49


class StadiumSunError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise StadiumSunError("stadium sun: " + message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def table_bytes(table=None):
    """One byte per stadium number 0..59."""
    table = SUN if table is None else table
    out = bytearray(TABLE_SIZE)
    for number, value in table.items():
        require(isinstance(number, int) and 0 <= number < TABLE_SIZE, f"{number} is not a stadium number (0 to 59)")
        require(isinstance(value, int) and 0 <= value <= 255 and value != DAY_LIGHT, f"s{number:02d}: {value} is not an entry")
        out[number] = value
    return bytes(out)


#: (label, VA, retail bytes, new bytes); the table's own bytes are checked apart (its values may change)
SUN_SITES = (
    ("day shadow by stadium number", 0x9A1E0, RETAIL_SHADOW, SUN_SHADOW),
    ("player light by stadium number", 0x63FB0, RETAIL_TWIN, SUN_TWIN),
    ("the day light of a stadium in the table", 0x64256, bytes.fromhex("b9f0754e00"), bytes.fromhex("e95dfdffff")),
)
TURF_SITES = (
    ("field shadow in the layer's alpha", 0xA87718, bytes.fromhex("1010c2c8"), bytes.fromhex("3a18c2c8")),
    ("field shadow alpha output", 0xA87780, bytes.fromhex("c0000000"), bytes.fromhex("cd000000")),
    ("field shadow final alpha", 0xA8773C, bytes.fromhex("80183a1c"), bytes.fromhex("801d3a1c")),
)


def _sections(payload):
    from .nfl2k5_bump_strength import _sections as sections
    return sections(payload)


def _offset(payload, va, size):
    for s in _sections(payload):
        if s.virtual_address <= va and va + size <= s.virtual_address + s.raw_size:
            return s.raw_offset + va - s.virtual_address
    raise StadiumSunError(f"0x{va:x} is outside the executable's sections")


def _at(payload, va, size):
    o = _offset(payload, va, size)
    return bytes(payload[o:o + size])


def _state(payload, sites):
    got = set()
    for _label, va, before, after in sites:
        site = _at(payload, va, len(before))
        got.add("retail" if site == before else "applied" if site == after else "foreign")
    return got.pop() if len(got) == 1 else "foreign"


def _majestic_sites():
    """This module's first two spans as Majestic 13's name rule leaves them."""
    from . import nfl2k5_majestic13_xbe as majestic
    return (majestic.RULE_SHADOW_APPLIED + RETAIL_SHADOW[len(majestic.RULE_SHADOW_APPLIED):],
            majestic.RULE_TEST_APPLIED[:len(RETAIL_TWIN)])


def _installed(payload):
    """(state, five bytes at the day load), by the bytes alone: retail, majestic (its name rule), applied or foreign.
    The day load is DAY_LOAD or a call; whether that call is the rig's own is for ``sun_status`` to say."""
    shadow, twin, day = (_at(payload, va, len(before)) for _l, va, before, _a in SUN_SITES)
    table = _at(payload, TABLE_VA, TABLE_SIZE)
    k = DAY_HOOK_VA - SUN_SITES[1][1]
    if shadow == SUN_SHADOW and day == SUN_SITES[2][3]:
        load, plain = twin[k:k + 5], twin[:k] + DAY_LOAD + twin[k + 5:]
        ok = plain == SUN_TWIN and (load == DAY_LOAD or load[:1] == b"\xe8") and DAY_LIGHT not in table
        return ("applied" if ok else "foreign"), load
    if table != RETAIL_NAMES or not (day == DAY_LOAD or day[:1] == b"\xe8"):
        return "foreign", day
    if (shadow, twin) == (RETAIL_SHADOW, RETAIL_TWIN):
        return ("retail" if day == DAY_LOAD else "foreign"), day
    return ("majestic" if (shadow, twin) == _majestic_sites() else "foreign"), day


def installed(payload):
    """True when this module's code is in the two routines and the selector (bytes only, no other module asked)."""
    try:
        return _installed(payload)[0] == "applied"
    except (StadiumSunError, ValueError, struct.error, IndexError):
        return False


def serves_majestic(payload):
    """True when the installed table gives Majestic 13's number the open-roof rule: outdoor strength, the rule's light."""
    return installed(payload) and _at(payload, TABLE_VA + MAJESTIC_NUMBER, 1)[0] == OUTDOOR


def sun_status(payload):
    """retail (not installed, also beside a complete Majestic 13 rule), applied or foreign."""
    from . import nfl2k5_majestic13_rig as rig, nfl2k5_majestic13_xbe as majestic
    try:
        state, load = _installed(payload)
        if state == "foreign" or (load != DAY_LOAD and rig.status(payload) != "applied"):
            return "foreign"
        if state == "majestic":
            return "retail" if majestic.status(payload) == "applied" else "foreign"
        return state
    except (StadiumSunError, ValueError, struct.error, IndexError):
        return "foreign"


def retail_selector(va, code):
    """The bytes of a code span with this module's jump in the light selector read as retail (for owners that pin it)."""
    _label, at, before, after = SUN_SITES[2]
    k = at - va
    if 0 <= k and k + len(after) <= len(code) and bytes(code[k:k + len(after)]) == after:
        return bytes(code[:k]) + before + bytes(code[k + len(after):])
    return bytes(code)


def turf_status(payload):
    try:
        return _state(payload, TURF_SITES)
    except (StadiumSunError, ValueError, struct.error):
        return "foreign"


def _write(payload, rows):
    from .nfl2k5_bump_strength import section_digest
    out, touched = bytearray(payload), set()
    for va, data in rows:
        o = _offset(payload, va, len(data))
        out[o:o + len(data)] = data
        touched |= {s.index for s in _sections(payload) if s.raw_offset <= o < s.raw_offset + s.raw_size}
    for s in _sections(bytes(out)):
        if s.index in touched:
            out[s.header_offset + 36:s.header_offset + 56] = section_digest(bytes(out), s)
    return bytes(out), sorted(touched)


def _moved(load, at, to):
    """The five bytes of the day load for another address: a call keeps its target."""
    if load[:1] != b"\xe8":
        return load
    return b"\xe8" + struct.pack("<i", struct.unpack("<i", load[1:])[0] + at - to)


def apply_sun(payload, table=None):
    """(executable, receipt). A second pass with another table rewrites the table only."""
    state = sun_status(payload)
    require(state in ("retail", "applied"), "the shadow and light code is not the retail or this module's bytes")
    was, load = _installed(payload)
    if was == "majestic":
        require(table_bytes(table)[MAJESTIC_NUMBER] == OUTDOOR, "Majestic 13 is in this build and needs its table entry")
    # a call is Majestic 13's rig (sun_status has checked it): it moves with the day load, its target stays
    load = _moved(load, DAY_HOOK_VA if was == "applied" else SELECTOR_DAY_VA, DAY_HOOK_VA)
    result, touched = _write(payload, [(va, after) for _l, va, _b, after in SUN_SITES] + [(DAY_HOOK_VA, load)]
                             + [(TABLE_VA, table_bytes(table))])
    require(sun_status(result) == "applied", "read-back failed")
    return result, dict(label=LABEL, status="applied" if result != payload else "already_applied",
                        changed_bytes=sum(a != b for a, b in zip(payload, result)), sections_resealed=touched,
                        table={f"s{k:02d}": v for k, v in enumerate(table_bytes(table)) if v},
                        before_sha256=sha(payload), after_sha256=sha(result))


def restore_sun(payload):
    require(sun_status(payload) in ("retail", "applied"), "the shadow and light code is not the retail or this module's bytes")
    from . import nfl2k5_majestic13_xbe as majestic
    was, load = _installed(payload)
    if was != "applied":
        return bytes(payload)
    # beside Majestic 13 the two routines go back to its name rule, and its rig's call to the selector
    first = _majestic_sites() if majestic.status(payload) == "applied" else (RETAIL_SHADOW, RETAIL_TWIN)
    result, _ = _write(payload, [(SUN_SITES[0][1], first[0]), (SUN_SITES[1][1], first[1]),
                                 (SELECTOR_DAY_VA, _moved(load, DAY_HOOK_VA, SELECTOR_DAY_VA)), (TABLE_VA, RETAIL_NAMES)])
    require(sun_status(result) == "retail", "restore read-back failed")
    return result


def apply_turf(payload):
    state = turf_status(payload)
    require(state in ("retail", "applied"), "the field layer's shader is not the retail or this module's bytes")
    result, touched = _write(payload, [(va, after) for _l, va, _b, after in TURF_SITES])
    require(turf_status(result) == "applied", "read-back failed")
    return result, dict(label=LABEL, status="applied" if state == "retail" else "already_applied", sections_resealed=touched,
                        before_sha256=sha(payload), after_sha256=sha(result))


def restore_turf(payload):
    require(turf_status(payload) in ("retail", "applied"), "the field layer's shader is not the retail or this module's bytes")
    return _write(payload, [(va, before) for _l, va, before, _a in TURF_SITES])[0]


def apply(payload):
    """Both edits, as the stadium light step writes them: (executable, receipt)."""
    result, sun = apply_sun(payload)
    result, turf = apply_turf(result)
    return result, dict(label=LABEL, status="applied" if result != payload else "already_applied", sun=sun, turf=turf,
                        before_sha256=sha(payload), after_sha256=sha(result))


def status(payload):
    """retail, applied, or foreign (also when only one of the two edits is in)."""
    both = {sun_status(payload), turf_status(payload)}
    return both.pop() if len(both) == 1 else "foreign"


def xbe_reservations(payload):
    """The cave manifest's rows for what is installed in ``payload``."""
    rows = []
    if sun_status(payload) == "applied":
        rows += [(label, va, len(after)) for label, va, _b, after in SUN_SITES] + [("stadium table", TABLE_VA, TABLE_SIZE)]
        if _installed(payload)[1] != DAY_LOAD:                  # Majestic 13's rig owns its five bytes in the twin
            label, va, size = rows.pop(1)
            rows += [(label, va, DAY_HOOK_VA - va), (label, DAY_HOOK_VA + 5, va + size - DAY_HOOK_VA - 5)]
    if turf_status(payload) == "applied":
        rows += [(label, va, len(after)) for label, va, _b, after in TURF_SITES]
    return [dict(owner=OWNER, start=hex(va), end=hex(va + size), size=size, basis=f"in-place {label}")
            for label, va, size in rows]
