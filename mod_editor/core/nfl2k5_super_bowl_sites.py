"""Franchise Super Bowls LXVI to LXX in their own stadiums (b81). EXPERIMENTAL / UNWITNESSED in a running franchise.

The game knows six Super Bowl codes: season index 5 and every later season ask for ``s45``, one stadium row, and the
roster has no spare row. The bundles of the next five hosts are on the disc under their own names (h45, h46, h47, h49,
h40; nfl2k5_super_bowl_hosts copies and dresses them). This owner makes the one row stand for the right one of them: at
the game's own lookup (0x1332E8, "mov ebp, s45") it writes the season's strings, capacity, roof, surface and climate
into that row and asks for its code. From season index 10 on the original row is written back: the neutral stadium
with the official Super Bowl mark that has no numerals, so no year ever shows another year's logo.

The table is made from the finished disc's own stadium rows, so a host shows the name and climate it has everywhere
else in the build. A host whose bundles are not on the disc keeps the original row for its season.

Allocation: one late owner (``nfl2k5_xbe_space.LATE_OWNERS``, directly in front of nfl2k5_majestic13_rig), read-only
code and table, 128 MB builds only. Nothing outside the lookup and the one row is written; 0x133354 (the season 0
entry) stays nfl2k5_season_length's.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_super_bowl_sites"
CODE_SIZE = 1824
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
HOOK_VA = 0x001332E8
RETAIL_HOOK = b"\xbd" + struct.pack("<I", 0x00E79550)
#: the whole lookup but for the season 0 table entry (nfl2k5_season_length's)
GUARD = (0x001332B0, 164,
         "af41c1d2f3c723f3a6c68d1159e64aac2a03c78dc6105523ed491bccce43c231")
CODE_STRING = (0x00E79550, "s45".encode("utf-16le") + b"\0\0")
FIRST_INDEX, ENTRY, BLOCK = 5, 256, 132
CODES = ("h45", "h46", "h47", "h49", "h40", "s45")
STRINGS = ("name", "location", "asset_code", "display_name", "secondary_label")      # row fields 0x00 0x08 0x0C 0x10 0x14
WORDS = (0x04, 0x18, 0x1C)
CLIMATE = (0x28, 0x7C)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class SuperBowlSitesError(ValueError):
    pass


#: every season keeps the original row's code and an empty block: for the cave manifest's probe only, never a build
EMPTY_TABLE = CODE_STRING[1].ljust(ENTRY, b"\0") * len(CODES)


def require(ok, message):
    if not ok:
        raise SuperBowlSitesError(message)


def _entry(code, texts, words, climate, order):
    block, at = bytearray(), {}
    for key in order:
        at[key] = len(block)
        block += texts[key].encode("utf-16le") + b"\0\0"
    require(len(block) <= BLOCK, f"{code}: the stadium strings do not fit the row's block")
    out = code.encode("utf-16le") + b"\0\0" + bytes(block).ljust(BLOCK, b"\0")
    out += struct.pack("<5I", *(at[k] for k in STRINGS)) + struct.pack("<3I", *words) + bytes(climate)
    require(len(out) == ENTRY, "foreign stadium row data")
    return out


def table_for(body, hosts):
    """The six entries from the roster body's own stadium rows. ``hosts``: {code: (event name, source row code)} for
    the hosts whose bundles are on the disc; a season without one gets the original row."""
    from . import nfl2k5_modern_metlife as mm
    rows = {f["asset_code"][1]: (o, f) for o, f in mm._stadium_records(bytes(body))}
    require("s45" in rows, "the roster has no s45 stadium row")
    require(set(hosts) <= set(CODES[:-1]), "foreign Super Bowl host code")

    def data(code):
        offset, fields = rows[code]
        return ({k: v[1] for k, v in fields.items()}, [struct.unpack_from("<I", body, offset + w)[0] for w in WORDS],
                body[offset + CLIMATE[0]:offset + CLIMATE[1]])
    offset, fields = rows["s45"]
    order = sorted(STRINGS, key=lambda k: fields[k][0])
    start = fields["name"][0]
    require(order[0] == "name" and order[-1] == "secondary_label" and fields["secondary_label"] == (start + BLOCK - 2, ""),
            "the s45 stadium row's strings are not the original block")
    original = _entry("s45", *data("s45"), order)
    require(original[8:8 + BLOCK] == bytes(body[start:start + BLOCK]), "the s45 stadium row's block is foreign")
    out = b""
    for code in CODES[:-1]:
        if code not in hosts:
            out += original
            continue
        event, source = hosts[code]
        require(source in rows, f"the roster has no {source} stadium row")
        texts, words, climate = data(source)
        texts = dict(texts, name=event, asset_code=code, secondary_label="")
        out += _entry(code, texts, words, climate, ("name", "display_name", "location", "asset_code", "secondary_label"))
    return out + original


def code_for(code_va, table):
    from . import nfl2k5_super_bowl_sites_code as assembly
    require(len(table) == ENTRY * len(CODES), "foreign Super Bowl site table")
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        require(symbol == "code" and kind == 1, "foreign Super Bowl site relocation")
        struct.pack_into("<I", out, off, (code_va + value + struct.unpack_from("<I", out, off)[0]) & 0xFFFFFFFF)
    require(len(out) == assembly.LABELS["table"] and out[assembly.LABELS["codes"]:][:48] ==
            b"".join(c.encode("utf-16le") + b"\0\0" for c in CODES), "foreign Super Bowl site code")
    out += table
    require(len(out) <= CODE_SIZE, "the Super Bowl site code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    return [("super_bowl_site", HOOK_VA, RETAIL_HOOK, b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5))]


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "foreign Super Bowl site allocation")
    return rows[0]


def _recognize(payload):
    """("retail", None) or ("applied", the table)."""
    from . import nfl2k5_super_bowl_sites_code as assembly
    from .nfl2k5_cave_oracle import XbeImage
    image, owned, table = XbeImage(payload), allocation(payload), None
    raw = image.read(HOOK_VA, len(RETAIL_HOOK))
    if raw != RETAIL_HOOK:
        require(owned and raw == sites(owned["va"])[0][3], "foreign Super Bowl site hook")
        code = image.read(owned["va"], CODE_SIZE)
        table = code[assembly.LABELS["table"]:][:ENTRY * len(CODES)]
        require(code == code_for(owned["va"], table), "foreign Super Bowl site code")
        for i in range(len(CODES)):
            require(table[i * ENTRY:i * ENTRY + 8] in (CODES[i].encode("utf-16le") + b"\0\0", CODE_STRING[1]),
                    "foreign Super Bowl site table")
    elif owned:
        require(image.read(owned["va"], CODE_SIZE) == b"\xcc" * CODE_SIZE, "Super Bowl site code without its hook")
    va, size, digest = GUARD
    content = bytearray(image.read(va, size))
    content[HOOK_VA - va:HOOK_VA - va + len(RETAIL_HOOK)] = RETAIL_HOOK
    require(hashlib.sha256(content).hexdigest() == digest, f"foreign Super Bowl lookup at {va:#x}")
    require(image.read(CODE_STRING[0], 8) == CODE_STRING[1], "foreign Super Bowl code s45")
    return ("applied" if table is not None else "retail"), table


def status(payload):
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def can_install(payload):
    """True when the executable carries the scale-out allocator this late owner is appended to."""
    from . import nfl2k5_xbe_space as space
    try:
        return space.status(payload) == "applied" and space.is_scaleout(payload)
    except _ERRORS:
        return False


def apply(payload, table):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state, found = _recognize(payload)
    except _ERRORS as exc:
        raise SuperBowlSitesError(f"foreign or mixed Super Bowl site input: {exc}") from exc
    seasons = [i + FIRST_INDEX for i in range(len(CODES) - 1) if table[i * ENTRY:i * ENTRY + 8] != CODE_STRING[1]]
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False, season_indexes=seasons)
    if state == "applied":
        require(found == table, "this image carries other Super Bowl sites; build from a clean base")
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before, allocation_receipt = payload, {}
    if allocation(payload) is None:
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the Super Bowl sites need the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, table))
    edits = sites(code_va)
    image, buf = XbeImage(payload), bytearray(payload)
    for _name, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"Super Bowl site {va:#x} is not the original")
        buf[off:off + len(old)] = new
    header = image.section(HOOK_VA, 5).header
    for section in _sections(bytes(buf)):
        if section.header_offset == header:
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
    result = bytes(buf)
    require(_recognize(result) == ("applied", table) and space.status(result) == "applied",
            "Super Bowl site postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOK_VA", "RETAIL_HOOK", "GUARD", "CODES", "FIRST_INDEX", "EMPTY_TABLE", "table_for", "code_for", "sites",
           "allocation", "status", "can_install", "apply"]
