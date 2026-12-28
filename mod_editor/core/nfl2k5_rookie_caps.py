"""Rookie caps (beta 81): every generated draft prospect's ratings inside a table of ranges, USA retail.

The table (CAPS) gives a highest and a lowest value per rating for 13 positions, and a range for the
overall itself. Fullbacks, kickers and punters have none yet and stay as rolled.

The generator 0x2BE6F0 rolls each prospect between his position's four templates (the roster's 68 pool records), names
and ages him. This owner adds one step at the end, before his birth month is drawn (0x2BE84A):

1. his overall, computed by the game's own routine 0x246D80, is placed between the lowest and the highest of the four
   templates. The same share of the overall range is what he gets, so a better prospect stays the better one;
2. each capped rating goes from the templates' span into its range by proportion. Nothing is cut off, so nobody piles
   up on a limit;
3. the ratings that drive the overall are then moved together toward their highest or lowest value until the game's own
   overall reaches the wanted one, the last bit rating by rating. No rating can leave its range on the way.

Stamina follows the list: speed, speed less 25 (DT) or less 15 (EDGE), 15 for quarterbacks, the top value for linemen.
A 100 in the list is stored as 99, the highest value a rating can hold in a roster file.

Positions. The list's EDGE is the game's DE, its LB is ILB and OLB: with the one-pool roster the class position code
(nfl2k5_draft_class) hands every OLB slot out as LB, and a retail roster's outside linebackers take the same ranges.

The first class needs no roster change: the disc's 380 prospect records are empty and the game generates that class
with this code when a franchise starts. Classes already in a save stay as they are; the next one follows the ranges.
Build-time only. EXPERIMENTAL, not seen in the running game.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_rookie_caps"
CODE_SIZE = 1088
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Rookie rating caps (experimental)"
HELP_TEXT = ("Draft prospects get ratings inside ranges the1wam set for 13 positions, for example a quarterback between 58 "
             "and 82 overall. The best prospect of a class stays the best. Fullbacks, kickers and punters are unchanged. "
             "A class that is already in a franchise save keeps its ratings; the next one follows the ranges. Off by default: "
             "in simulated franchises the league filled with 90+ players within five seasons and free agency took much longer in later years.")
TOP = 99                     # the list's 100
SPEED, STAMINA = 0x36, 0x39
FIELDS = {"SPD": 0x36, "AGL": 0x37, "PST": 0x38, "STM": 0x39, "STR": 0x3C, "JMP": 0x3D, "CVR": 0x3E, "RRT": 0x3F,
          "TAK": 0x40, "BTK": 0x41, "PAC": 0x42, "PRC": 0x43, "CAT": 0x44, "RBK": 0x45, "PBK": 0x46, "SEC": 0x47,
          "PRSH": 0x48, "RCOV": 0x49, "COM": 0x4E, "SCR": 0x4F, "CON": 0x50, "AGG": 0x51}
SPEED_LESS = "speed less"
# position: (highest, lowest); STM is a number or (SPEED_LESS, n)
CAPS = {
    "QB": dict(OVR=(82, 58), SPD=(92, 44), AGL=(94, 40), STR=(57, 20), PST=(97, 75), PAC=(84, 63), PRC=(74, 42),
               SCR=(97, 40), BTK=(84, 5), COM=(74, 42), CON=(49, 1), AGG=(97, 40), STM=15),
    "HB": dict(OVR=(82, 58), SPD=(99, 78), AGL=(100, 75), STR=(72, 48), SEC=(89, 68), BTK=(94, 65), CAT=(80, 50),
               RRT=(72, 30), COM=(72, 40), CON=(19, 0), AGG=(94, 50), PBK=(39, 5), RBK=(20, 0), STM=(SPEED_LESS, 0)),
    "WR": dict(OVR=(83, 58), SPD=(100, 80), AGL=(100, 83), JMP=(98, 70), STR=(62, 28), CAT=(89, 70), RRT=(92, 63),
               BTK=(72, 42), SEC=(89, 70), COM=(72, 40), AGG=(87, 30), CON=(49, 1), RBK=(44, 10), STM=(SPEED_LESS, 0)),
    "TE": dict(OVR=(82, 58), SPD=(92, 68), AGL=(87, 63), CAT=(85, 65), RRT=(77, 50), SEC=(85, 65), COM=(72, 40),
               AGG=(87, 60), CON=(49, 1), RBK=(64, 35), PBK=(54, 25), STM=(SPEED_LESS, 0)),
    "T": dict(OVR=(82, 58), SPD=(65, 28), AGL=(62, 32), STR=(97, 77), PBK=(88, 65), RBK=(86, 63), CON=(49, 1),
              COM=(72, 40), AGG=(84, 54), STM=100),
    "G": dict(OVR=(82, 58), SPD=(65, 28), AGL=(62, 32), STR=(97, 77), PBK=(84, 59), RBK=(90, 67), COM=(69, 38),
              CON=(29, 0), AGG=(90, 67), STM=100),
    "C": dict(OVR=(79, 55), SPD=(65, 28), AGL=(62, 32), STR=(95, 77), PBK=(77, 56), RBK=(90, 67), COM=(65, 35),
              CON=(39, 0), AGG=(90, 67), STM=100),
    "DT": dict(OVR=(83, 58), SPD=(72, 35), AGL=(69, 35), STR=(98, 75), RCOV=(90, 68), PRSH=(79, 54), TAK=(94, 80),
               COM=(69, 38), CON=(19, 0), AGG=(92, 67), STM=(SPEED_LESS, 25)),
    "EDGE": dict(OVR=(83, 58), SPD=(92, 65), AGL=(84, 65), STR=(82, 62), RCOV=(86, 63), PRSH=(89, 65), TAK=(86, 74),
                 CVR=(66, 30), COM=(69, 35), CON=(29, 0), AGG=(82, 60), STM=(SPEED_LESS, 15)),
    "LB": dict(OVR=(83, 58), SPD=(92, 70), AGL=(87, 70), STR=(72, 54), RCOV=(89, 67), PRSH=(74, 47), TAK=(89, 72),
               CVR=(72, 40), COM=(72, 40), CON=(49, 0), AGG=(72, 50), STM=(SPEED_LESS, 0)),
    "SS": dict(OVR=(83, 58), SPD=(95, 80), AGL=(93, 80), STR=(74, 48), CVR=(85, 63), RCOV=(72, 40), PRSH=(54, 10),
               TAK=(80, 58), COM=(72, 40), CON=(49, 0), AGG=(54, 35), STM=(SPEED_LESS, 0)),
    "FS": dict(OVR=(83, 58), SPD=(95, 80), AGL=(93, 80), STR=(74, 42), CVR=(85, 63), RCOV=(67, 30), PRSH=(54, 10),
               TAK=(76, 54), COM=(72, 40), CON=(39, 0), AGG=(54, 35), STM=(SPEED_LESS, 0)),
    "CB": dict(OVR=(83, 58), CVR=(88, 67), SPD=(100, 85), AGL=(99, 85), STR=(56, 25), RCOV=(49, 15), PRSH=(40, 0),
               TAK=(68, 35), COM=(72, 40), CON=(49, 0), AGG=(30, 5), STM=(SPEED_LESS, 0)),
}
# Our own addition, not in the source table: a tight end's strength is a sixth of his overall and the list gives no range for
# it, so a weak one could not reach 58 with every listed rating at its highest value. These are the middle nine tenths of
# the 2026 roster's tight ends rated 58 to 82.
ADDED = {"TE": dict(STR=(76, 52))}
for _position, _more in ADDED.items():
    CAPS[_position].update(_more)
# The game's position codes 0..16; None: no caps
BY_CODE = ("QB", None, None, "WR", "CB", "FS", "SS", "HB", None, "TE", "LB", "LB", "C", "G", "T", "DT", "EDGE")
# The ratings each position's overall is made of (nfl2k5_my_career_prospects, the constructor's own tables). Only these move
# in step 3.
DRIVERS = {
    "QB": ("SPD", "AGL", "STR", "PST", "PAC", "PRC", "BTK", "COM"),
    "WR": ("SPD", "AGL", "JMP", "STR", "CAT", "RRT", "BTK", "SEC", "RBK"),
    "CB": ("CVR", "SPD", "AGL", "STR", "RCOV", "TAK"),
    "FS": ("SPD", "AGL", "STR", "CVR", "RCOV", "PRSH", "TAK"),
    "SS": ("SPD", "AGL", "STR", "CVR", "RCOV", "PRSH", "TAK"),
    "HB": ("SPD", "AGL", "STR", "SEC", "BTK", "CAT", "RRT", "PBK", "RBK"),
    "TE": ("SPD", "AGL", "CAT", "RRT", "SEC", "RBK", "PBK", "STR"),
    "LB": ("SPD", "AGL", "STR", "RCOV", "PRSH", "TAK", "CVR"),
    "C": ("SPD", "AGL", "STR", "PBK", "RBK"),
    "G": ("SPD", "AGL", "STR", "PBK", "RBK"),
    "T": ("SPD", "AGL", "STR", "PBK", "RBK"),
    "DT": ("SPD", "AGL", "STR", "RCOV", "PRSH", "TAK"),
    "EDGE": ("SPD", "AGL", "STR", "RCOV", "PRSH", "TAK"),
}
SYMBOLS = dict(overall=0x00246D80, roster=0x00B72918, rng=0x00048B50)
HOOK_VA = 0x002BE84A
HOOK_BEFORE = bytes.fromhex("e801a3d8ff")            # call 0x48B50: his birth month
# The generator around the hook, other owners' five sites and the hook itself masked: 0x2BE7F0..0x2BE8DB.
GUARDS = ((0x002BE7F0, 0x18), (0x002BE809, 0x0E), (0x002BE818, 0xC0), (0x00246D60, 0x0E), (0x00246D73, 0x16))
GUARD_SHA256 = "af83b781d09970528b196bb53412eefd38899da280accca57991a2cd1ab6e558"
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class RookieCapsError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise RookieCapsError(message)


def limits(position):
    """{rating field: (lowest, highest)} the stored bytes keep to, stamina included."""
    row = CAPS[position]
    out = {FIELDS[k]: (min(v[1], TOP), min(v[0], TOP)) for k, v in row.items() if k not in ("OVR", "STM")}
    rule = row["STM"]
    low, high = out[SPEED]
    out[STAMINA] = (low - rule[1], high - rule[1]) if isinstance(rule, tuple) else (min(rule, TOP),) * 2
    return out


def stamina(position, speed):
    rule = CAPS[position]["STM"]
    return speed - rule[1] if isinstance(rule, tuple) else min(rule, TOP)


def table():
    """17 offsets from the table's start, then a row per position: overall low and high, stamina rule, count, and per rating
    (field, high bit: drives the overall; low; high)."""
    index, rows, at = [], bytearray(), {}
    for name, row in CAPS.items():
        at[name] = 34 + len(rows)
        rule = row["STM"]
        fields = [k for k in row if k not in ("OVR", "STM")]
        rows += bytes((row["OVR"][1], row["OVR"][0], 0x80 | rule[1] if isinstance(rule, tuple) else min(rule, TOP), len(fields)))
        for key in fields:
            high, low = row[key]
            rows += bytes((FIELDS[key] | (0x80 if key in DRIVERS[name] else 0), min(low, TOP), min(high, TOP)))
    index = [at[name] if name else 0 for name in BY_CODE]
    return struct.pack("<17H", *index) + bytes(rows)


def _rows(payload):
    from . import nfl2k5_xbe_space as space
    return [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]


def allocation(payload):
    rows = _rows(payload)
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign rookie caps allocation")
    return rows[0]


def code_for(code_va):
    from . import nfl2k5_rookie_caps_code as assembly
    symbols = dict(SYMBOLS, code=code_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    require(assembly.LABELS["caps_index"] == len(out), "The caps table does not follow the code")
    out += table()
    require(len(out) <= CODE_SIZE, "Rookie caps code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def hook_bytes(code_va):
    from . import nfl2k5_rookie_caps_code as assembly
    return b"\xe8" + struct.pack("<i", code_va + assembly.LABELS["rookie_caps"] - HOOK_VA - 5)


def installed_sites(payload):
    """[(name, va, retail bytes, applied bytes)] held in ``payload``, for neighbours whose checks cover them."""
    if not _rows(payload) or _recognize(payload) != "applied":
        return []
    return [("rookie_caps", HOOK_VA, HOOK_BEFORE, hook_bytes(allocation(payload)["va"]))]


def _guard(image, hook):
    digest = hashlib.sha256()
    for va, size in GUARDS:
        content = bytearray(image.read(va, size))
        if va <= HOOK_VA < va + size:
            at = HOOK_VA - va
            require(bytes(content[at:at + 5]) == hook, "Foreign rookie caps hook")
            content[at:at + 5] = HOOK_BEFORE
        digest.update(content)
    return digest.hexdigest()


def _recognize(payload):
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    owned = allocation(payload)["va"] if _rows(payload) else None
    current = image.read(HOOK_VA, 5)
    if owned is None:
        state = "retail"
    else:
        code = image.read(owned, CODE_SIZE)
        require(code in (code_for(owned), b"\xcc" * CODE_SIZE), "Foreign rookie caps code")
        state = "applied" if current == hook_bytes(owned) else "retail"
        require(state == "retail" or code == code_for(owned), "Rookie caps hook without its code")
    require(_guard(image, hook_bytes(owned) if state == "applied" else HOOK_BEFORE) == GUARD_SHA256,
            "Foreign draft class generator")
    return state


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload, *, enabled=True):
    """Install the caps, or give the generator its retail call back (the allocation stays)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    require(type(enabled) is bool, "Rookie caps must be on or off")
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise RookieCapsError(f"foreign/mixed rookie caps input: {exc}") from exc
    common = dict(owner=OWNER, runtime_witnessed=False, positions=list(CAPS))
    if (state == "applied") == enabled:
        return payload, dict(common, status="already_applied" if enabled else "retail", changed_bytes=0, edits=[])
    before, allocation_receipt = payload, {}
    if not _rows(payload):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "Rookie caps need the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    if XbeImage(payload).read(code_va, CODE_SIZE) != code_for(code_va):
        payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    buf = bytearray(payload)
    off = XbeImage(payload).offset(HOOK_VA, 5)
    old, new = bytes(buf[off:off + 5]), hook_bytes(code_va) if enabled else HOOK_BEFORE
    buf[off:off + 5] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require((_recognize(result) == "applied") == enabled and space.status(result) == "applied",
            "Rookie caps postcondition failed")
    return result, dict(common, status="applied" if enabled else "retail",
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt, code_va=hex(code_va),
                        edits=[dict(label="rookie_caps", va=hex(HOOK_VA), before=old.hex(), after=new.hex())],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CAPS", "BY_CODE", "DRIVERS", "BUILD_CAPTION", "HELP_TEXT", "apply", "status", "allocation",
           "code_for", "table", "limits", "stamina", "installed_sites"]
