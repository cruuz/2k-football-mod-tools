"""b81 text fitting: shrink fixed text so retail boxes stop clipping it (I24/I26).

Every site here is an existing fixed allocation.  Retail text that a 640x448
box cuts off at 18 or so characters is replaced by the same meaning in fewer
characters and the rest of the allocation is zero-filled.  Nothing moves, no
pointer changes, no allocation grows, and no new string is hosted.

Sites:

* default.xbe ``.string_`` injury reasons.  SportsCenter's injury box cuts its
  reason text at 18 characters, so every reason longer than that is shortened
  (``hyperextended elbow`` -> ``extended elbow``).  The five body/part words
  above and below these entries are untouched.
* default.xbe ``.string_`` SportsCenter receiver stat line: ``"%d rec, %d
  yds%s"`` -> ``"%d/%d%s"`` so "3 rec, 117 yds" fits the box-score cell instead
  of being cut to "(3 rec" (I24).
* pack ``0`` STRG bank (outer 23, chunk 65): the owner's welcome e-mail says
  "2004-2005 season"; it becomes "the upcoming season" so the mail is valid in
  any year.  Two scouting lines behind Minkah Fitzpatrick's bio overflow the
  bio box (it cut at "intercepti"); both become short lines of the same
  meaning.

* default.xbe ``.rdata`` Injuries list (I24, stream 2:02:21): the sort bar under the player card shows the sorted
  column's long title, and the Team column's is "Team Name", which read as an unfilled placeholder.  The pointer at
  VA 0x540AD0 now names the screen ("Injury Report", the existing string at 0xE7E990).  The League Leaders Team
  column (0x543A60) and the short title "TEAM" are untouched.
* pack ``0`` FRANCHISE_SHOW scene (I24, stream 1:46:55 and 2:37:53): the SportsCenter box score's two team-name
  headers (widgets 0x265971CE left, 0xD2BED25F right) are 190 wide and ellipsize "Commanders" to "COMMANDE...".
  Their width float (+0x68 of the 0x90-byte widget record) becomes 222.0, one byte each.  The record box starts
  about 36 units right of the retail limit, so nothing overlaps; the cap only matters to names wider than 190, and
  keep_washington_redskins needs no gate (the eight-letter Redskins already fits).

* default.xbe ``.text`` penalty banner distance (I16, stream 0:29:42): the "Now ATL 2nd & 11" line of the penalty
  banner (0x117C50) rounded the line-to-gain minus ball distance to the nearest yard (0x117AD0), while the scorebug
  (0xFB980), the play-call bar (0x8B960) and the other down/distance converters (0xCB7B0, 0x131C60) all turn each
  endpoint into a yard line (ceil of field units * 0.010936 + 49.9) and subtract, so a 2nd & 7 plus a five-yard
  penalty read "2nd & 12" on the scorebug and "2nd & 11" on the banner.  The banner now calls 0xFB980 with its own
  (already direction-signed) ball and line and a direction of 1.0, saving ecx/edx around the call (the formatter
  keeps the down index in edx and the team in ecx), and its second rounding call reuses that result.  30 bytes at
  two sites, nothing else moves; the scorebug and every other converter keep their retail bytes.

The XBE half is patched by unique UTF-16 search inside the ``.string_``
section, so an executable whose sections moved is still patched; the retail
file offset is pinned only as a sanity check.  The pack half is written at the
exact pack offsets and checked against each site's preimage SHA-256 before a
byte is written.  Both halves are idempotent and refuse foreign bytes.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import platform_compat
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

SCHEMA = "nfl2k5_b81_text_fit_receipt/v1"
OWNER = "b81_text_fit"
PACK0 = "vc_53450030/0"
XBE_SECTION_NAME = ".string_"

# (label, retail text, replacement, retail file offset)
XBE_SITES: tuple[tuple[str, str, str, int], ...] = (
    ("injury_pinched_neck", "pinched nerve in neck", "pinched neck nerve", 0xB08B08),
    ("injury_cracked_neck", "cracked vertebrae neck", "cracked vertebra", 0xB08B88),
    ("injury_wind", "the wind knocked out of him", "wind knocked out", 0xB08C10),
    ("injury_stomach", "pulled stomach muscles", "pulled stomach", 0xB08C48),
    ("injury_lower_back", "pulled lower back muscle", "pulled back muscle", 0xB08CFC),
    ("injury_pinched_shoulder", "pinched shoulder nerve", "pinched shoulder", 0xB08D94),
    ("injury_hyperextended_shoulder", "hyperextended shoulder", "extended shoulder", 0xB08DC4),
    ("injury_shoulder_tendinitis", "shoulder tendinitis", "shoulder tendon", 0xB08DF4),
    ("injury_dislocated_shoulder", "dislocated shoulder", "separated shoulder", 0xB08E1C),
    ("injury_arm_fracture", "hairline arm fracture", "hairline arm break", 0xB08ECC),
    ("injury_pinched_elbow", "pinched elbow nerve", "pinched elbow", 0xB08F8C),
    ("injury_strained_elbow", "strained elbow ligaments", "strained elbow", 0xB08FD4),
    ("injury_hyperextended_elbow", "hyperextended elbow", "extended elbow", 0xB0902C),
    ("injury_finger_fracture", "hair-line finger fracture", "finger fracture", 0xB090EC),
    ("injury_leg_fracture", "lower leg stress fracture", "leg stress break", 0xB09364),
    ("injury_foot_fracture", "foot stress fracture", "foot stress break", 0xB09480),
    # SportsCenter's box score printed "3 rec, 117 yds" into a ~17-character
    # cell and cut it to "(3 rec".  The standard rec/yards column is shorter.
    ("pickens_stat_line", "%d rec, %d yds%s", "%d/%d%s", 0xB0F864),
    # Halftime ticker stat columns are right-aligned and lost their leading
    # digit ("03 yds").  One glyph less moves the left edge back into the box.
    ("ticker_rush_line", "%d rush yds ", "%d rush yd ", 0xB08424),
    ("ticker_pass_line", "%d pass yds ", "%d pass yd ", 0xB08440),
    ("ticker_rec_line", "%d rec yds ", "%d rec yd ", 0xB0845C),
)

# (label, pack offset, allocation bytes, preimage sha256, retail text, replacement)
PACK0_SITES: tuple[tuple[str, int, int, str, str, str], ...] = (
    ("owner_welcome_season", 15794514, 806,
     "ff0017cd066ee8c207cbd12d376fd29a8c46c5e66ffa7fb32235b2725c9a2f7f",
     "    Welcome to the [FOCUSTEAMNAME] Organization! I'm really excited about the 2004-2005 season, "
     "and I'm pumped to see how you handle things. As per our agreement, you'll be handling everything, "
     "from gameday decisions to contract negotiations. It'll be up to you to steer this ship. I'm sure "
     "you're as ready to get going as I am, so keep an eye on your incoming e-mails and get these guys ready to play.",
     "    Welcome to the [FOCUSTEAMNAME] Organization! I'm really excited about the upcoming season, "
     "and I'm pumped to see how you handle things. As per our agreement, you'll be handling everything, "
     "from gameday decisions to contract negotiations. It'll be up to you to steer this ship. I'm sure "
     "you're as ready to get going as I am, so keep an eye on your incoming e-mails and get these guys ready to play."),
    ("scouting_rarely_intercepts", 15883830, 84,
     "6800ab6f761dc032d444ce1a2e9cfa4e4402a40ff5302dd40941a1264153a5fc",
     "Will rarely come up with an interception.", "Rarely picks off passes."),
    ("scouting_knack_intercepts", 15884882, 72,
     "1d4b815ab2ce44abedee41cea7188208b5bac2b0c57c9c3812cc97e9620afd37",
     "Shows a knack for the interception.", "Shows a knack for picks."),
)


# Injuries list: the Team column descriptor 0x540A48 (+0x88 = long title) used by the injuries/IR tab lists
# 0x52C7D0 and 0x52C944.  (label, pointer VA, retail target, new target)
INJURIES_TITLE_POINTER = 0x00540AD0
XBE_POINTER_SITES: tuple[tuple[str, int, int, int], ...] = (
    ("injuries_bar_title", INJURIES_TITLE_POINTER, 0x00EA5AAC, 0x00E7E990),   # "Team Name" -> "Injury Report"
)

# Penalty banner distance (I16): (label, code VA, retail bytes, new bytes).  At 0x117E79 the banner had
#   fld [esp+8]; fmul [0x4E72A8]; fstp [esp+0xC]; mov esi,[esp+0xC]; push esi; call 0x117AD0   (round(dist yards))
# and it becomes
#   push edx; push ecx; push 1.0f; push [esp+0x34] (line*dir); push [esp+0x28] (ball*dir); call 0xFB980;
#   pop ecx; pop edx; mov esi,eax
# (0xFB980 is stdcall, ret 0xC).  At 0x117EB9 "push esi; call 0x117AD0" becomes "mov eax,esi" + four nops.
PENALTY_SCOREBUG_DISTANCE = 0x000FB980
PENALTY_CALL_AT = 0x00117E79 + 15
XBE_CODE_SITES: tuple[tuple[str, int, bytes, bytes], ...] = (
    ("penalty_distance_as_scorebug", 0x00117E79,
     bytes.fromhex("d9442408d80da8724e00d95c240c8b74240c56e83ffcffff"),
     bytes.fromhex("5251680000803fff742434ff742428e8")
     + ((PENALTY_SCOREBUG_DISTANCE - (PENALTY_CALL_AT + 5)) & 0xFFFFFFFF).to_bytes(4, "little")
     + bytes.fromhex("595a8bf0")),
    ("penalty_distance_reuse", 0x00117EB9, bytes.fromhex("56e811fcffff"), bytes.fromhex("8bc690909090")),
)
#: the banner's down-and-distance case 0x117DDB..0x117EFE with both sites zeroed.  Fail closed: any window that is not
#: this retail code is foreign (refused).  Only a reduced image has no banner part: one with no section there, or one
#: whose whole window is zero fill (no code was ever placed there, as in the synthetic test executables)
PENALTY_FORMATTER = (0x00117DDB, 0x00117EFE, "53d5d64ab0644089701c0fe310206b4dd6bbdcdf4bf142b3436e55088bad8beb")


# FRANCHISE_SHOW.IFF is pack 0 outer entry 18 at pack-0 0xA57000 (sha256 2b21f097...06c7).  The box score's team
# headers: (label, widget record pack offset, width float pack offset).  Retail 190.0 -> 222.0.
SCENE_PACK_BASE = 0xA57000
SCENE_WIDTH_SITES: tuple[tuple[str, int, int], ...] = (
    ("header_width_265971ce", SCENE_PACK_BASE + 0x2DE10, SCENE_PACK_BASE + 0x2DE10 + 0x68),
    ("header_width_d2bed25f", SCENE_PACK_BASE + 0x2DD80, SCENE_PACK_BASE + 0x2DD80 + 0x68),
)
SCENE_WIDTH_RETAIL = 190.0
SCENE_WIDTH_NEW = 222.0


class TextFitError(ValueError):
    pass


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise TextFitError(message)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _utf16(text: str) -> bytes:
    return text.encode("utf-16le")


def _fixed(text: str, allocation: int, label: str) -> bytes:
    encoded = _utf16(text)
    _require(encoded and len(encoded) + 2 <= allocation, f"{label}: replacement does not fit")
    return encoded + b"\0\0" + b"\0" * (allocation - len(encoded) - 2)


def _string_section(payload: bytes, offset: int):
    section = _section_for_offset(_sections(payload), offset)
    _require(section.raw_size >= 0x10000, "text site is not in the string section")
    return section


def _xbe_offset(payload: bytes, va: int) -> int:
    """File offset of a virtual address (header or section)."""

    import struct
    header_size = struct.unpack_from("<I", payload, 0x108)[0]
    if 0x10000 <= va < 0x10000 + header_size:
        return va - 0x10000
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address)
    raise TextFitError(f"VA 0x{va:x} is in no section")


def _pointer_site_offset(payload: bytes, va: int) -> int | None:
    """File offset of a pointer site, or None when the image has no section there (a reduced synthetic image)."""

    try:
        return _xbe_offset(payload, va)
    except TextFitError:
        return None


def _pointer_state(payload: bytes) -> str | None:
    """'retail', 'applied', 'foreign', or None when no pointer site exists in the image."""

    import struct
    states = set()
    for _label, va, old, new in XBE_POINTER_SITES:
        offset = _pointer_site_offset(payload, va)
        if offset is None:
            continue
        got = struct.unpack_from("<I", payload, offset)[0]
        states.add("retail" if got == old else "applied" if got == new else "foreign")
    if not states:
        return None
    return states.pop() if len(states) == 1 else "foreign"


def _code_state(payload: bytes) -> str | None:
    """'retail', 'applied' or 'foreign'; None only for a reduced image (no section at the formatter, or a window that is
    all zero fill).  A formatter window with any other bytes than the retail code reads foreign (fail closed)."""

    lo, hi, digest = PENALTY_FORMATTER
    start = _pointer_site_offset(payload, lo)
    if start is None or _pointer_site_offset(payload, hi - 1) is None:
        return None
    window = bytes(payload[start:start + (hi - lo)])
    if not any(window):
        return None
    context = bytearray(window)
    for _label, va, old, _new in XBE_CODE_SITES:
        context[va - lo:va - lo + len(old)] = bytes(len(old))
    if _sha(bytes(context)) != digest:
        return "foreign"
    states = set()
    for _label, va, old, new in XBE_CODE_SITES:
        offset = _pointer_site_offset(payload, va)
        got = bytes(payload[offset:offset + len(old)])
        states.add("retail" if got == old else "applied" if got == new else "foreign")
    if not states:
        return None
    return states.pop() if len(states) == 1 else "foreign"


def _site_offset(payload: bytes, label: str, old: str, new: str) -> int:
    old_bytes, new_bytes = _utf16(old), _utf16(new)
    if old_bytes in payload:
        _require(payload.count(old_bytes) == 1, f"{label}: retail text is not unique")
        return payload.find(old_bytes)
    _require(payload.count(new_bytes) == 1, f"{label}: neither retail nor fitted text found")
    return payload.find(new_bytes)


def _part_states(payload: bytes) -> dict[str, str]:
    """State of each XBE part: strings, the Injuries title pointer and the penalty banner code.

    A fitted string can be a substring of the retail one ("pinched elbow" of
    "pinched elbow nerve"), so presence of the retail text decides first.
    Strings that are absent altogether give {"strings": "absent"} (a reduced synthetic image).
    """

    states = set()
    present = 0
    for label, old, new, _offset in XBE_SITES:
        old_bytes, new_bytes = _utf16(old), _utf16(new)
        if old_bytes in payload:
            states.add("retail")
            present += 1
        elif new_bytes in payload:
            states.add("applied")
            present += 1
        else:
            states.add("foreign")
    if not present:
        return {"strings": "absent"}
    parts = {"strings": states.pop() if len(states) == 1 else "foreign"}
    pointer = _pointer_state(payload)
    if pointer is not None:
        parts["pointer"] = pointer
    code = _code_state(payload)
    if code is not None:
        parts["code"] = code
    return parts


def status(payload: bytes) -> str:
    """'retail', 'applied', 'partial', 'foreign' or 'absent' (none of the strings exist) for the default.xbe half.

    'partial' means every part is either retail or applied but not all alike: an executable fitted before the
    penalty banner part existed (strings and pointer applied, banner code retail).  apply() completes it.
    """

    try:
        parts = _part_states(payload)
        if parts == {"strings": "absent"}:
            return "absent"
        states = set(parts.values())
        if "foreign" in states:
            return "foreign"
        return states.pop() if len(states) == 1 else "partial"
    except (ValueError, IndexError, TextFitError):
        return "foreign"


def _string_site_offset(payload: bytes) -> int:
    for label, old, new, _pinned in XBE_SITES:
        offset = _site_offset(payload, label, old, new)
        if offset:
            return offset
    raise TextFitError("no text-fit site found")


def apply(payload: bytes) -> tuple[bytes, dict[str, object]]:
    """Patch the .string_ sites, the Injuries title pointer and the penalty banner code in a default.xbe payload."""

    _require(payload[:4] == b"XBEH", "Expected a default.xbe payload")
    state = status(payload)
    _require(state != "foreign", "The fitted text or penalty banner bytes match neither retail nor this patch")
    if state == "absent":
        return payload, {"schema": SCHEMA, "status": "absent", "already_applied": False,
                         "changed_bytes": 0, "sites": []}
    if state == "applied":
        return payload, {"schema": SCHEMA, "status": "applied", "already_applied": True,
                         "changed_bytes": 0, "sites": []}
    parts = _part_states(payload)
    buf = bytearray(payload)
    writes = []
    touched = set()
    import struct
    if parts["strings"] == "retail":
        for label, old, new, _pinned in XBE_SITES:
            offset = _site_offset(payload, label, old, new)
            allocation = 2 * len(old) + 2
            replacement = _fixed(new, allocation, label)
            buf[offset:offset + allocation] = replacement
            writes.append({"label": label, "file_offset": f"0x{offset:x}", "allocation": allocation,
                           "before": old, "after": new})
        touched.add(_string_section(payload, _string_site_offset(payload)).index)
    if parts.get("pointer") == "retail":
        for label, va, old, new in XBE_POINTER_SITES:
            offset = _pointer_site_offset(payload, va)
            if offset is None:
                continue
            _require(struct.unpack_from("<I", payload, offset)[0] == old, f"{label}: pointer is not the retail target")
            struct.pack_into("<I", buf, offset, new)
            touched.add(_section_for_offset(_sections(payload), offset).index)
            writes.append({"label": label, "file_offset": f"0x{offset:x}", "before": hex(old), "after": hex(new)})
    if parts.get("code") == "retail":
        for label, va, old, new in XBE_CODE_SITES:
            offset = _pointer_site_offset(payload, va)
            if offset is None:
                continue
            _require(bytes(payload[offset:offset + len(old)]) == old, f"{label}: code is not the retail bytes")
            buf[offset:offset + len(new)] = new
            touched.add(_section_for_offset(_sections(payload), offset).index)
            writes.append({"label": label, "va": f"0x{va:x}", "file_offset": f"0x{offset:x}",
                           "before": old.hex(), "after": new.hex()})
    for section in _sections(payload):
        if section.index in touched:
            digest_at = section.header_offset + 36
            buf[digest_at:digest_at + 20] = section_digest(bytes(buf), section)
    result = bytes(buf)
    _require(status(result) == "applied", "post-apply text state is not applied")
    changed = sum(1 for a, b in zip(payload, result) if a != b)
    return result, {"schema": SCHEMA, "status": "applied", "already_applied": False,
                    "upgraded_from": state, "changed_bytes": changed, "sites": writes}


def _scene_site_state(read, site) -> str:
    """State of one header width; ``read(offset, size)`` returns pack-0 bytes (short or empty = foreign)."""

    import struct
    label, record_at, width_at = site
    key, width = read(record_at, 4), read(width_at, 4)
    if len(key) != 4 or len(width) != 4 or struct.unpack("<I", key)[0] != int(label.rsplit("_", 1)[1], 16):
        return "foreign"
    value = struct.unpack("<f", width)[0]
    return "retail" if value == SCENE_WIDTH_RETAIL else "applied" if value == SCENE_WIDTH_NEW else "foreign"


def scene_state(pack: bytes) -> str:
    """'retail', 'applied' or 'foreign' for the two SportsCenter header widths in a pack-0 image."""

    states = {_scene_site_state(lambda offset, size: bytes(pack[offset:offset + size]), site)
              for site in SCENE_WIDTH_SITES}
    return states.pop() if len(states) == 1 else "foreign"


def apply_scene(pack: bytes) -> tuple[bytes, dict[str, object]]:
    """Widen the box-score team headers; one byte each, idempotent, refuses foreign bytes."""

    import struct
    state = scene_state(pack)
    _require(state in ("retail", "applied"), f"the SportsCenter header widgets are {state}")
    out = bytearray(pack)
    changed = 0
    if state == "retail":
        for _label, _record, width_at in SCENE_WIDTH_SITES:
            struct.pack_into("<f", out, width_at, SCENE_WIDTH_NEW)
            changed += sum(1 for a, b in zip(pack[width_at:width_at + 4], out[width_at:width_at + 4]) if a != b)
        _require(scene_state(bytes(out)) == "applied", "scene widths did not read back")
    return bytes(out), {"schema": SCHEMA, "status": "applied", "changed_bytes": changed,
                        "sites": [label for label, _r, _w in SCENE_WIDTH_SITES]}


#: Pack 0's size on the retail disc (nfl2k5_disc_identity).
RETAIL_PACK0_SIZE = 193_710_080

# Integration round 3 (coordinator: a modded disc must get the five fixes too). The sites are not found by retail's offsets
# but through pack 0's own archive table (the game's outer archive: 12-byte header, 36 pack block counts, then one
# (name id, size, offset in 0x800 blocks) row per entry, the table the Studio's other disc readers use). Two entries hold
# them: the text entry (the welcome mail and scouting lines) and FRANCHISE_SHOW.IFF (the box score's team headers).
# A modded disc moves them (v0.8, v0.9, the previews put them 0x6000..0x6800 later) but never resizes them.
OUTER_FIXED = 12 + 36 * 4
OUTER_ROW = 12
OUTER_MAX_ENTRIES = 1_000_000
TEXT_ENTRY = (0xC59D46A8, 0x262630, 0xCD1000)            # (name id, size, offset in retail's pack 0)
SCENE_ENTRY = (0xBC4C70A6, 0x6C660, SCENE_PACK_BASE)


def _entry_bases(read, pack_size: int) -> dict[str, int | None]:
    """Offset in pack 0 of each fitted entry on this disc; None when the archive has no such entry (a reduced archive that is
    not a game disc). Refuses when the archive table cannot be read, or an entry is not the game's (size, extent)."""

    header = read(PACK0, 0, OUTER_FIXED)
    valid = len(header) == OUTER_FIXED
    if valid:
        count, reserved, populated = struct.unpack_from("<III", header)
        valid = (1 <= count <= OUTER_MAX_ENTRIES and reserved == 0 and 1 <= populated <= 36
                 and OUTER_FIXED + count * OUTER_ROW <= pack_size)
    if not valid:
        # a lone stand-in of retail's pack 0 (no archive table, retail's size): retail's own offsets; anything else is refused
        _require(pack_size == RETAIL_PACK0_SIZE, f"{PACK0} does not start with the game's archive table")
        return {"text": TEXT_ENTRY[2], "scene": SCENE_ENTRY[2]}
    table = read(PACK0, OUTER_FIXED, count * OUTER_ROW)
    _require(len(table) == count * OUTER_ROW, f"{PACK0}: the archive table is cut short")
    rows = [struct.unpack_from("<III", table, i * OUTER_ROW) for i in range(count)]
    bases: dict[str, int | None] = {}
    for kind, (name_id, size, _retail_at) in (("text", TEXT_ENTRY), ("scene", SCENE_ENTRY)):
        found = [(entry_size, blocks) for entry_id, entry_size, blocks in rows if entry_id == name_id]
        if not found:
            bases[kind] = None
            continue
        _require(len(found) == 1, f"{PACK0}: archive entry {name_id:#010x} appears {len(found)} times")
        entry_size, blocks = found[0]
        base = blocks * 0x800
        _require(entry_size == size and base + size <= pack_size,
                 f"{PACK0}: archive entry {name_id:#010x} is {entry_size} bytes at 0x{base:x}, not the game's {size} "
                 "bytes inside pack 0")
        bases[kind] = base
    _require((bases["text"] is None) == (bases["scene"] is None),
             f"{PACK0}: the archive has only one of the two entries the text fit works in")
    return bases


def _placed(read, pack_size: int):
    """(string sites, scene sites) at their places on this disc; both empty for an archive without the entries."""

    bases = _entry_bases(read, pack_size)
    if bases["text"] is None:
        return [], []
    sites = [(label, bases["text"] + offset - TEXT_ENTRY[2], allocation, preimage, old, new)
             for label, offset, allocation, preimage, old, new in PACK0_SITES]
    scenes = [(label, bases["scene"] + record_at - SCENE_ENTRY[2], bases["scene"] + width_at - SCENE_ENTRY[2])
              for label, record_at, width_at in SCENE_WIDTH_SITES]
    return sites, scenes


def _site_states(read, sites, scenes) -> dict[str, list[tuple[str, int, str]]]:
    rows: dict[str, list[tuple[str, int, str]]] = {}
    for label, offset, allocation, preimage, old, new in sites:
        before = read(PACK0, offset, allocation)
        expected_old = old.encode("utf-16le") + b"\0\0" + b"\0" * (allocation - 2 * len(old) - 2)
        expected_new = _fixed(new, allocation, label)
        if before == expected_old:
            state = "retail"
        elif before == expected_new:
            state = "applied"
        elif _sha(before) == preimage:
            state = "retail"
        else:
            state = "foreign"
        rows.setdefault(state, []).append((label, offset, _sha(before)))
    for label, record_at, width_at in scenes:
        record = read(PACK0, record_at, 0x70)
        state = _scene_site_state(lambda offset, size, r=record_at, rec=record: rec[offset - r:offset - r + size],
                                  (label, record_at, width_at))
        rows.setdefault(state, []).append((label, width_at, _sha(record)))
    return rows


def disc_states(read, pack_size: int = RETAIL_PACK0_SIZE) -> dict[str, list[tuple[str, int, str]]]:
    """Per-state rows of the five sites; empty for an archive without them. ``read(pack, offset, size)`` reads pack 0."""

    return _site_states(read, *_placed(read, pack_size))


def summarize_disc(states: Mapping[str, list[tuple[str, int, str]]]) -> str:
    """One state for all pack sites; a mix (or any foreign site) reads foreign; no sites at all reads absent."""

    if not states:
        return "absent"
    return next(iter(states)) if len(states) == 1 else "foreign"


def _pack_reader(descriptor: int, entry):
    size = int(entry.size)

    def read(pack: str, offset: int, length: int) -> bytes:
        if offset < 0 or offset + length > size:
            return b""
        return platform_compat.pread(descriptor, length, int(entry.byte_offset) + offset)

    return read, size


def disc_status(descriptor: int, entries: Mapping[str, object]) -> str:
    entry = entries.get(PACK0)
    _require(entry is not None, f"disc image has no {PACK0}")
    read, size = _pack_reader(descriptor, entry)
    return summarize_disc(disc_states(read, size))


def apply_disc(descriptor: int, entries: Mapping[str, object], pwrite) -> dict[str, object]:
    """Fit the five pack-0 sites in the open copy, wherever this disc's archive puts them. Refuses a site whose text is
    neither retail's nor already fitted, or whose entry is not the game's; an archive that has neither entry (not a game
    disc) is left alone and the receipt says so."""

    entry = entries.get(PACK0)
    _require(entry is not None, f"disc image has no {PACK0}")
    read, size = _pack_reader(descriptor, entry)
    sites, scenes = _placed(read, size)
    if not sites:
        return {"schema": SCHEMA, "before": "absent", "after": "absent", "written": [], "changed_bytes": 0,
                "skipped": (f"pack 0's archive has neither the text entry nor FRANCHISE_SHOW.IFF, so the welcome and "
                            "scouting lines and the SportsCenter header widths were not fitted")}
    before = summarize_disc(_site_states(read, sites, scenes))
    _require(before in ("retail", "applied"),
             "pack text matches neither retail nor the fitted patch; refusing")
    written = []
    for label, offset, allocation, preimage, old, new in sites:
        current = read(PACK0, offset, allocation)
        if current == _fixed(new, allocation, label):
            continue
        _require(_sha(current) == preimage or current == (old.encode("utf-16le") + b"\0\0" + b"\0" * (allocation - 2 * len(old) - 2)),
                 f"{label}: pack text matches neither retail nor the fitted patch")
        data = _fixed(new, allocation, label)
        absolute = int(entry.byte_offset) + offset
        count = pwrite(descriptor, data, absolute)
        _require(count == len(data), f"short write at {label}")
        written.append({"label": label, "offset": f"0x{offset:x}", "allocation": allocation})
    for label, record_at, width_at in scenes:
        current = read(PACK0, width_at, 4)
        _require(len(current) == 4, f"{label}: the scene width lies outside pack 0")
        if struct.unpack("<f", current)[0] == SCENE_WIDTH_NEW:
            continue
        _require(struct.unpack("<f", current)[0] == SCENE_WIDTH_RETAIL,
                 f"{label}: scene width matches neither retail nor the fitted patch")
        data = struct.pack("<f", SCENE_WIDTH_NEW)
        count = pwrite(descriptor, data, int(entry.byte_offset) + width_at)
        _require(count == len(data), f"short write at {label}")
        written.append({"label": label, "offset": f"0x{width_at:x}", "allocation": 1})
    after = summarize_disc(_site_states(read, sites, scenes))
    _require(after == "applied", "pack text did not read back as applied")
    return {"schema": SCHEMA, "before": before, "after": after,
            "written": written, "changed_bytes": sum(row["allocation"] for row in written)}


__all__ = [
    "OWNER", "PACK0", "PACK0_SITES", "SCHEMA", "TextFitError", "XBE_SITES", "apply", "apply_disc",
    "disc_states", "disc_status", "status", "summarize_disc", "RETAIL_PACK0_SIZE", "SCENE_WIDTH_SITES", "XBE_POINTER_SITES",
    "INJURIES_TITLE_POINTER", "apply_scene", "scene_state",
]
