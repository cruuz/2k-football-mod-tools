"""Majestic 13's own light rig: the venue looks the same with Modern colour and lighting on or off (beta 81, 7c).

Why. Majestic 13 takes the game's open-roof light rule (nfl2k5_majestic13_xbe, section B), so the light selector
(FUN_000641c0) gives it the rule's tables: day 0x4E75F0 ("alt_day"), afternoon 0x4E7710 ("alt_dynamic", copied to
0xB34650 with its key turned to the sun) and, at night or in rain or snow, the shared indoor table 0x4E74D0
("night_indoor"). nfl2k5_modern_color rewrites those three tables in place, so the venue's players, ball and shadows
were lit one way on the release recipe (Modern colour on) and another way on every preset (Modern colour off). Every
Majestic 13 image seen in game (the combo disc, the 12/10 trial) was a recipe build.

What. This owner carries those three tables FROZEN at the release recipe's values (nfl2k5_modern_color's default
Broadcast settings, the recipe's own) in one late allocator owner, and three 5-byte hooks in the selector hand them to
a row named Majestic 13 only:

  0x64202  push 0x4E7710        -> call afternoon    (the rule's afternoon source, copied by 0x63E60)
  0x64256  mov ecx,0x4E75F0     -> call day          (the rule's day table)
  0x642BD  mov ecx,0x4E74D0     -> call night        (the rule's night/rain/snow table, also the generic night path)

  is_majestic: call 0x77460 ; mov ecx,[eax] ; mov edx,NAME ; call 0x30CF0 ; ret       (1 when the row is Majestic 13)
  afternoon:   call is_majestic ; test eax,eax ; mov eax,0x4E7710 ; jz +5 ; mov eax,MAJESTIC_AFTERNOON
               xchg eax,[esp] ; jmp eax                       (the table where "push" left it; back to 0x64207)
  day / night: call is_majestic ; test eax,eax ; mov ecx,RETAIL ; jz +5 ; mov ecx,MAJESTIC_TABLE ; ret

The test is stateless (the row name, read the same way the rule reads it), so no runtime byte and no write into the
page. eax, ecx and edx are dead at all three sites (the next instructions load them; the installer 0xF2360 takes the
table in ecx and loads eax and edx itself); ebx, esi, edi and ebp are kept (0x30CF0 keeps them). Every other row,
Texas Stadium and Reliant Stadium included, gets exactly the table retail's selector would give it, so Modern colour
still grades them. The game copies the afternoon table with movaps (0x63E60): the three tables sit 16-byte aligned.

Tables. No retail bytes are stored in the repo: each table is composed at build time from the executable's own table
(its light count, directions and every byte the rig does not set, checked by a SHA-256 over that frame) with the
frozen rig values written over the same fields nfl2k5_modern_color writes (ambient colour and intensity, the shadow
term at +0x100, each light's colour and intensity). The frame is the same whether Modern colour ran first or not, so
the page is the same on every option mix. ``tests/mod_editor/test_b82_majestic13_rig.py`` proves the frozen values
equal nfl2k5_modern_color's default output byte for byte.

Allocation. One late owner (``nfl2k5_xbe_space.LATE_OWNERS``), CODE_SIZE bytes of code and read-only data, appended
after every other owner by ``extend_scaleout`` (which proves nothing moves). Only on an executable that already
carries the scale-out allocator (``can_install``): every preset builds one (Basic too, at 128 and at 64 MB; measured
12/12). A plan without it is refused with mod_build.MAJESTIC13_NEEDS_SCALEOUT,
and the build's venue step asks the executable before it writes anything; this owner never turns the
allocator on by itself (that would add the 212,992-byte scale-out to such a build). A
build with Majestic 13 off never requests it, so its layout is unchanged. Companion: nfl2k5_modern_color guards the
selector (0x641C0, 0x1D5 bytes) and accepts exactly these three hooks when this owner reads applied
(``selector_companion``).

nfl2k5_stadium_sun. That module sends the selector's day load (0x64256) through a branch of its own; the day hook then
sits on the same five bytes in that branch (``sites_for``). The other two hooks stay.

UNWITNESSED in game (the trial disc predates it); proved offline by running the selector in Unicorn.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_majestic13_rig"
SCHEMA = "nfl2k5_majestic13_rig_receipt/v1"
CODE_SIZE = 0x460
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
CAVES = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False
BUILD_CAPTION = "Majestic 13 venue: its own light rig"
HELP_TEXT = (
    "Majestic 13 keeps the release's broadcast lighting whether Modern colour and lighting is on or off: its day, "
    "afternoon and night light tables are carried with the venue, and only a stadium named Majestic 13 uses them. "
    "Every other venue is lit exactly as before."
)
NAME = "Majestic 13"
NAME_BYTES = NAME.encode("utf-16le") + b"\0\0"

ROW_GETTER_VA = 0x77460      # returns [0xE5FE64], the current stadium row (its first word points at its name)
NAME_COMPARE_VA = 0x30CF0    # case-insensitive exact UTF-16 compare, 1 on equal; keeps ebx, esi, edi, ebp
TABLE_SIZE = 0x120

# (name, retail VA, page offset, SHA-256 of the retail table with the rig fields zeroed, frozen rig field bytes)
# Frozen 12/11 from nfl2k5_modern_color.modern_table(retail, default settings), the release recipe's settings.
# Night renewed 12/23 with that module's OVERHEAD_CALM (shoulder colours under roofs and at night).
TABLES = (
    ("day", 0x4E75F0, 0x100, "483268db9aa67f26816f68822ec42b084d73c7cfc8532ed1b846beb749dd9fdb",
     "4e62603f4260753f0000803f3d0ad73ecdcc8c3e0000803fa4707d3ff6285c3f6666863f560e6d3f0f2d723f0000803fe17ac43e"
     "560e6d3f0f2d723f0000803fe17ac43e"),
    ("afternoon", 0x4E7710, 0x220, "e412f50875358cf89984f4d4cc8bf7ef2dd689c11c30320a9a378745e99aa230",
     "6bbc743ff6287c3fa01a6f3f91edbc3ecdcc8c3e0000803ff6287c3ffca9613f6666863f560e6d3f0f2d723f0000803fe17ac43e"
     "560e6d3f0f2d723f0000803fe17ac43e"),
    ("night", 0x4E74D0, 0x340, "954deba654358180b86fbd148d965684a83646af38987e07816c140457097af6",
     "be9f6a3fa8c67b3f0000803f0456163fc3f5283e23db793f23db793f0000803f76e09c3e23db793f23db793f0000803f76e09c3e"
     "23db793f23db793f0000803f76e09c3e"),
)
MODERN_COLOR_NAMES = {"day": "alt_day", "afternoon": "alt_dynamic", "night": "night_indoor"}
LIGHT_COUNT = 3

# page layout (offsets from the allocation's VA, which the allocator aligns to 16)
IS_MAJESTIC_OFF, AFTERNOON_OFF, DAY_OFF, NIGHT_OFF, NAME_OFF = 0x000, 0x020, 0x040, 0x060, 0x080
assert NAME_OFF + len(NAME_BYTES) <= TABLES[0][2] and all(off % 16 == 0 for _n, _v, off, _f, _r in TABLES)
assert TABLES[-1][2] + TABLE_SIZE == CODE_SIZE

# (label, VA, retail bytes, stub offset), in WRITE order
SITES = (
    ("majestic13_rig_afternoon", 0x64202, bytes.fromhex("6810774e00"), AFTERNOON_OFF),
    ("majestic13_rig_day", 0x64256, bytes.fromhex("b9f0754e00"), DAY_OFF),
    ("majestic13_rig_night", 0x642BD, bytes.fromhex("b9d0744e00"), NIGHT_OFF),
)


def sites_for(payload: bytes) -> tuple:
    """SITES for this executable. With nfl2k5_stadium_sun installed the selector's day load is a jump into that module's
    branch, and the same five bytes (``mov ecx, 0x4E75F0``) stand at its DAY_HOOK_VA: the day hook goes there."""
    from . import nfl2k5_stadium_sun as sun
    if not sun.installed(payload):
        return SITES
    return tuple((label, sun.DAY_HOOK_VA if va == sun.SELECTOR_DAY_VA else va, retail, off) for label, va, retail, off in SITES)


SELECTOR_VA, SELECTOR_SIZE = 0x641C0, 0x1D5
SELECTOR_RETAIL_SHA256 = "6ebd76243822a62010a280cf54d9b72974a6236501f68d45aad19421d3377e28"   # = modern_color GUARDS[0]
assert all(SELECTOR_VA <= va and va + 5 <= SELECTOR_VA + SELECTOR_SIZE for _l, va, _r, _o in SITES)

# SHA-256 over retail bytes this owner relies on (never on its sites; the selector is checked with the sites masked)
GUARDS = (
    ("row_getter", ROW_GETTER_VA, 6, "7c9e7af1a2a6b9ffe466ebe498282729f78a2b390c2b4c55957b09fb8570a3c5"),
    ("name_compare", NAME_COMPARE_VA, 0x49, "e0fa07c12dbb43326a2cd20d8b61250dfd8362640ecd23cd47362b2e5037ce53"),
    ("table_copy_movaps", 0x63E60, 0x22, "748fa8d482a1dcdd0bd865602ede3889e5ff884ee27b3c53c39cd41eecb98037"),
    ("installer", 0xF2360, 0x168, "c9f0e5c7bd79926056f91cd21d8ae05b929eb5d635e22da5ea89d941bfdc7f9b"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class Majestic13RigError(ValueError):
    """Majestic 13's light rig cannot be installed on this executable."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise Majestic13RigError(message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rig_fields(count: int = LIGHT_COUNT) -> tuple[tuple[int, int], ...]:
    """The (offset, size) fields of a light table that nfl2k5_modern_color writes, in its order."""
    out = [(0x00, 12), (0x10, 4), (0x100, 4)]
    for i in range(count):
        out += [(0x20 + i * 0x40, 12), (0x40 + i * 0x40, 4)]
    return tuple(out)


def frame_digest(table: bytes) -> str:
    """SHA-256 of a light table with the rig fields zeroed: the bytes neither this owner nor Modern colour writes."""
    _require(len(table) == TABLE_SIZE and struct.unpack_from("<I", table, 0x14)[0] == LIGHT_COUNT,
             "not a three-light table")
    frame = bytearray(table)
    for off, size in rig_fields():
        frame[off:off + size] = bytes(size)
    return _sha(bytes(frame))


def compose_table(table: bytes, rig_hex: str) -> bytes:
    """``table`` (retail's or Modern colour's, same frame) with the frozen rig values written over its rig fields."""
    values = bytes.fromhex(rig_hex)
    out, at = bytearray(table), 0
    for off, size in rig_fields():
        out[off:off + size] = values[at:at + size]
        at += size
    _require(at == len(values), "frozen rig size")
    return bytes(out)


def _rel32(next_va: int, target: int) -> bytes:
    return struct.pack("<i", target - next_va)


def code_for(code_va: int, tables: Mapping[str, bytes]) -> bytes:
    """The whole page for an allocation at ``code_va``; ``tables`` maps day/afternoon/night to the composed tables."""
    _require(code_va % 16 == 0, "the rig page must be 16-byte aligned (the afternoon table is copied with movaps)")
    page = bytearray(b"\xcc" * CODE_SIZE)

    def put(off: int, data: bytes) -> None:
        page[off:off + len(data)] = data

    is_majestic = code_va + IS_MAJESTIC_OFF
    put(IS_MAJESTIC_OFF, b"\xe8" + _rel32(is_majestic + 5, ROW_GETTER_VA)                      # call 0x77460
        + b"\x8b\x08"                                                                           # mov ecx,[eax]
        + b"\xba" + struct.pack("<I", code_va + NAME_OFF)                                       # mov edx,NAME
        + b"\xe8" + _rel32(is_majestic + 17, NAME_COMPARE_VA)                                   # call 0x30CF0
        + b"\xc3")                                                                              # ret
    address = {name: code_va + off for name, _va, off, _f, _r in TABLES}
    retail = {name: va for name, va, _off, _f, _r in TABLES}
    stub = code_va + AFTERNOON_OFF
    put(AFTERNOON_OFF, b"\xe8" + _rel32(stub + 5, is_majestic) + b"\x85\xc0"                    # call ; test eax,eax
        + b"\xb8" + struct.pack("<I", retail["afternoon"]) + b"\x74\x05"                         # mov eax,retail ; jz
        + b"\xb8" + struct.pack("<I", address["afternoon"])                                     # mov eax,majestic
        + b"\x87\x04\x24" + b"\xff\xe0")                                                        # xchg eax,[esp] ; jmp eax
    for off, name in ((DAY_OFF, "day"), (NIGHT_OFF, "night")):
        stub = code_va + off
        put(off, b"\xe8" + _rel32(stub + 5, is_majestic) + b"\x85\xc0"                          # call ; test eax,eax
            + b"\xb9" + struct.pack("<I", retail[name]) + b"\x74\x05"                            # mov ecx,retail ; jz
            + b"\xb9" + struct.pack("<I", address[name]) + b"\xc3")                             # mov ecx,majestic ; ret
    put(NAME_OFF, NAME_BYTES)
    for name, _va, off, _frame, _rig in TABLES:
        _require(len(tables[name]) == TABLE_SIZE, f"{name} table size")
        put(off, tables[name])
    return bytes(page)


def site_bytes(code_va: int, sites=SITES) -> dict[int, bytes]:
    """The applied 5-byte call at each hook site for an allocation at ``code_va``."""
    return {va: b"\xe8" + _rel32(va + 5, code_va + off) for _label, va, _retail, off in sites}


def _check_guards(image: XbeImage) -> None:
    for name, va, size, digest in GUARDS:
        _require(_sha(image.read(va, size)) == digest, f"Majestic 13 rig: {name} at {va:#x} is not retail")


def _masked_selector(image: XbeImage, sites=SITES) -> bytes:
    """The selector with the hook sites put back to retail, and nfl2k5_stadium_sun's jump where that module is in."""
    from . import nfl2k5_stadium_sun as sun
    region = bytearray(image.read(SELECTOR_VA, SELECTOR_SIZE))
    for _label, va, retail, _off in sites:
        if SELECTOR_VA <= va < SELECTOR_VA + SELECTOR_SIZE:
            region[va - SELECTOR_VA:va - SELECTOR_VA + 5] = retail
    return bytes(region) if sites is SITES else sun.retail_selector(SELECTOR_VA, bytes(region))


def composed_tables(payload: bytes) -> dict[str, bytes]:
    """day/afternoon/night composed from this executable's own tables; raises unless each table's frame is retail's."""
    image = XbeImage(payload)
    out = {}
    for name, va, _off, frame, rig in TABLES:
        table = image.read(va, TABLE_SIZE)
        _require(frame_digest(table) == frame, f"Majestic 13 rig: the {name} light table at {va:#x} is foreign")
        out[name] = compose_table(table, rig)
    return out


def allocation(payload: bytes) -> dict | None:
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    _require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE and rows[0]["va"] % 16 == 0,
             "foreign Majestic 13 rig allocation")
    return rows[0]


def _recognize(payload: bytes) -> tuple[str, dict | None]:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    _check_guards(image)
    sites = sites_for(payload)
    _require(_sha(_masked_selector(image, sites)) == SELECTOR_RETAIL_SHA256, "Majestic 13 rig: the light selector is foreign")
    found = allocation(payload)
    hooks = [image.read(va, 5) for _label, va, _retail, _off in sites]
    if all(now == retail for now, (_l, _v, retail, _o) in zip(hooks, sites)):
        if found is None or image.read(found["va"], CODE_SIZE) == b"\xcc" * CODE_SIZE:
            return "retail", found
        _require(False, "Majestic 13 rig: the page is filled but the hooks are retail")
    _require(found is not None, "Majestic 13 rig: hooks without the page")
    wanted = site_bytes(found["va"], sites)
    _require(all(now == wanted[va] for now, (_l, va, _r, _o) in zip(hooks, sites)), "Majestic 13 rig: foreign hooks")
    _require(image.read(found["va"], CODE_SIZE) == code_for(found["va"], composed_tables(payload)),
             "Majestic 13 rig: foreign page")
    return "applied", found


def status(payload: bytes) -> str:
    """'retail' (hooks retail, no page or an empty one), 'applied' (hooks and page are this owner's), else 'foreign'."""
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def selector_companion(payload: bytes) -> bool:
    """nfl2k5_modern_color's companion clause: True only when the selector differs from retail by exactly this owner's
    three hooks and this owner reads applied (so Modern colour accepts the selector and still grades every table)."""
    try:
        image = XbeImage(payload)
        if _sha(image.read(SELECTOR_VA, SELECTOR_SIZE)) == SELECTOR_RETAIL_SHA256:
            return False
        return _recognize(payload)[0] == "applied"
    except _ERRORS:
        return False


def verify(payload: bytes, *, enabled: bool = True) -> dict[str, object]:
    _require(type(enabled) is bool and status(payload) == ("applied" if enabled else "retail"),
             "Majestic 13's light rig does not match the requested state")
    found = allocation(payload) if enabled else None
    return dict(owner=OWNER, state="applied" if enabled else "retail", enabled=enabled, name=NAME,
                code_va=hex(found["va"]) if found else None, runtime_witnessed=False,
                tables=[dict(name=n, retail_va=hex(va), offset=hex(off)) for n, va, off, _f, _r in TABLES],
                sites=[dict(label=label, va=hex(va), size=5) for label, va, _r, _o in sites_for(payload)])


def reservations(payload: bytes) -> list[dict]:
    """The allocation (from the allocator's own reservations) and the three hook sites, on an applied image."""
    verify(payload)
    rows = [r for r in space.reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + 5), size=5,
                        basis="pinned 5-byte table load in the light selector, rewritten as a call into the rig page")
                   for _label, va, _retail, _off in sites_for(payload)]


def can_install(payload: bytes) -> bool:
    """True when the executable carries the scale-out allocator this late owner is appended to."""
    try:
        return space.status(payload) == "applied" and space.is_scaleout(payload)
    except _ERRORS:
        return False


def _reserve(payload: bytes) -> tuple[bytes, dict]:
    _require(can_install(payload), "Majestic 13's light rig needs the scale-out allocator")
    existing = {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]}
    missing = [r for r in REQUESTS if r[:2] not in existing]
    return space.extend_scaleout(payload, missing) if missing else (payload, {})


def _write_sites(payload: bytes, edits) -> bytes:
    image = XbeImage(payload)
    buf = bytearray(payload)
    headers = set()
    for va, data in edits:
        at = image.offset(va, len(data))
        buf[at:at + len(data)] = data
        headers.add(image.section(va, len(data)).header)
    for section in _sections(bytes(buf)):
        if section.header_offset in headers:
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
    return bytes(buf)


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the page and the three hooks (the page first). Idempotent on an applied image; refuses a foreign one
    and an executable whose open-roof rule is not Majestic 13's (nfl2k5_majestic13_xbe must read applied)."""
    from . import nfl2k5_majestic13_xbe as sites_owner
    try:
        state, found = _recognize(payload)
    except _ERRORS as exc:
        raise Majestic13RigError(f"Majestic 13 rig: foreign or mixed input ({exc})") from exc
    _require(sites_owner.status(payload) == "applied", "Majestic 13's light rig needs the venue's executable sites")
    common = dict(owner=OWNER, schema=SCHEMA, name=NAME, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, state="applied", already_applied=True, changed_bytes=0, code_va=hex(found["va"]),
                             edits=[])
    before = payload
    tables = composed_tables(payload)
    alloc_receipt = {}
    if found is None:
        payload, alloc_receipt = _reserve(payload)
        found = allocation(payload)
    code_va = found["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, tables))
    sites = sites_for(payload)
    calls = site_bytes(code_va, sites)
    result = _write_sites(payload, [(va, calls[va]) for _label, va, _retail, _off in sites])
    _require(status(result) == "applied" and space.status(result) == "applied", "Majestic 13 rig postcondition failed")
    edits = [dict(label=OWNER, va=hex(code_va), size=CODE_SIZE)]
    edits += [dict(label=label, va=hex(va), size=5) for label, va, _retail, _off in sites]
    return result, dict(common, state="applied", already_applied=False, code_va=hex(code_va),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=alloc_receipt, edits=edits, reservations=reservations(result))


def revert(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Hooks back to retail first, then the page filled with 0xCC (the allocation stays, as for every late owner)."""
    state, found = _recognize(payload)
    if state == "retail":
        return payload, dict(owner=OWNER, state="retail", changed_bytes=0)
    result = _write_sites(payload, [(va, retail) for _label, va, retail, _off in sites_for(payload)])
    result, _ = space.install_code(result, OWNER, b"\xcc" * CODE_SIZE,
                                   previous=XbeImage(payload).read(found["va"], CODE_SIZE))
    _require(status(result) == "retail", "Majestic 13 rig revert postcondition failed")
    return result, dict(owner=OWNER, state="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["BUILD_CAPTION", "CODE_SIZE", "GUARDS", "HELP_TEXT", "Majestic13RigError", "NAME", "OWNER", "REQUESTS",
           "SITES", "TABLES", "allocation", "apply", "can_install", "code_for", "compose_table", "composed_tables", "frame_digest",
           "reservations", "revert", "rig_fields", "selector_companion", "site_bytes", "status", "verify"]
