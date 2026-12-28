"""Finer rain and snow: many small drops in depth instead of the 2004 sheets (beta 81).

The stock game draws rain as repeated tiles of lines and snow as large soft dots.  This owner replaces the building, moving
and drawing of those particles only.  Six layers at different distances share one block of soft squares; a small vertex
program places, stretches and fades them.  Whether it rains or snows, how hard, the wind and the light stay the game's own.

* The drops use their own number sequence, never the game's (0xE5FCA0), so plays, replays and online games stay equal.
* Every drop's place is a drift added up from the game's own time step, so pause holds it and rewind runs it backwards.
* Dry and indoor games never reach the new code: the stock check on the strength of the weather comes first.
* If the block of drops cannot be made, the stock rain or snow is built and drawn.
* The program goes in through the game's own table of vertex programs and the stock one is put back after each draw.

Sources: tools/rain_snow (build.py writes nfl2k5_rain_snow_code.py).  Installed after every other allocator owner.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_rain_snow_code as blob, nfl2k5_rdata_sites as sites, nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_rain_snow"
TABLES_OWNER = "nfl2k5_rain_snow_tables"
STATE_OWNER = "nfl2k5_rain_snow_state"
CODE_SIZE, TABLES_SIZE, STATE_SIZE = 3392, 1792, 352
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (TABLES_OWNER, "code", TABLES_SIZE, 16), (STATE_OWNER, "data", STATE_SIZE, 16))
BUILD_CAPTION = "Finer rain and snow"
HELP_TEXT = (
    "Draws rain as many fine streaks near and far, with small splashes on the grass, and snow as many flakes of different "
    "sizes that drift in the wind. How hard it rains or snows, the wind and how the game plays stay the same. Dry and indoor "
    "games do not change. Needs the 128 MB build.")
# (label, address, stock bytes, name of the hook, jump or call)
HOOKS = (("rain_snow_build", 0x5411C, bytes.fromhex("e84fe8ffff"), "hook_build", 0xE8),
         ("rain_snow_drop", 0x5354C, bytes.fromhex("e8fff4ffff"), "hook_drop", 0xE8),
         ("rain_snow_move", 0x54140, bytes.fromhex("558bec83e4f0"), "hook_move", 0xE9),
         ("rain_snow_draw", 0x52A80, bytes.fromhex("558bec83e4f0"), "hook_draw", 0xE9))
# The stock weather code around the hooks (hook bytes put back) and what the new code calls or reads.
CONTEXT = (
    (0x52970, 0x8e0, "fbd468d821dc018ec0548c5945124833f4ef2fd88efbeb4c678fe1a971dd1ff4"),
    (0x53540, 0x90, "2185cfc839d64b233afa4b64778088dbf1a2c3b6d9d67fdd61055e149ccb3d2f"),
    (0x53c90, 0x200, "3aa91b9ada9d301f9e7c1aa24556ee57f56306737ee3c98f11c87bc23e77104d"),
    (0x53ff0, 0x2a0, "c2cb18e8bb54fda03c58e487b76fc1c88b8badc9eb774fc1e6d5fa810188ae65"),
    (0x2adb0, 0x20, "0c11bbe1a8640278ff0bbae505bbb74510a5a5d95fd5aae1e188ef4e4ac1bcb9"),
    (0x31570, 0x40, "7ef63d4a0e57bf2e4beac88f62c6bfb6cc91a1b24bc1c8c8b722b4f0c5b69936"),
    (0x38fb0, 0x10, "d29f0baab173609bd36b908763b785d950edc2004d1a7c0c93e0526788dd147e"),
    (0x3c8a60, 0x20, "d458c821342e15d7af96f76e270a525e18693dd55aa232e81208b04d5fe5a9dc"),
    (0x3c9ba0, 0x20, "5e0796a94ae42d79c413dd870ad694341fe8cc6661072c44a240fb1095d35dc3"),
    (0x48700, 0x20, "a3743ae7f793e09af7d1fc20ac49683eb67823222584e5ea210d9cfd7d33a030"),
)


def contents(code_va: int, tables_va: int, state_va: int) -> tuple[bytes, bytes]:
    """The code and its tables for these three addresses."""
    base = {"code": blob.CODE_BASE, "tables": blob.TABLES_BASE, "state": blob.STATE_BASE, "game": 0}
    now = {"code": code_va, "tables": tables_va, "state": state_va, "game": 0}
    parts = [bytearray(blob.CODE), bytearray(blob.TABLES)]
    for part, at, target, relative in blob.FIXUPS:
        value = struct.unpack_from("<I", parts[part], at)[0] + now[target] - base[target]
        if relative:                           # a call from our code: its own address moved too
            value -= (now["tables"] - base["tables"]) if part else (now["code"] - base["code"])
        struct.pack_into("<I", parts[part], at, value & 0xFFFFFFFF)
    if len(parts[0]) > CODE_SIZE or len(parts[1]) > TABLES_SIZE:
        raise ValueError("The rain and snow code exceeds its reserved space")
    return bytes(parts[0]).ljust(CODE_SIZE, b"\xcc"), bytes(parts[1]).ljust(TABLES_SIZE, b"\0")


def _allocations(payload):
    if space.status(payload) != "applied":
        return None
    mine = {owner: (kind, size, align) for owner, kind, size, align in REQUESTS}
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in mine}
    if not rows:
        return None
    if set(rows) != set(mine) or any((r["kind"], r["size"], r["align"]) != mine[o] for o, r in rows.items()):
        raise ValueError("Incompatible rain and snow allocation")
    return tuple(rows[o]["va"] for o in (OWNER, TABLES_OWNER, STATE_OWNER))


def pages_apart(code_va: int, tables_va: int, state_va: int) -> bool:
    """The state shares no page with code or tables.  The three need not be neighbours, so each is looked at alone."""
    code, tables, state = (set(range(va >> 12, (va + size - 1 >> 12) + 1))
                           for va, size in ((code_va, CODE_SIZE), (tables_va, TABLES_SIZE), (state_va, STATE_SIZE)))
    return not state & (code | tables)


def _sites(code_va):
    return [(label, va, stock, (bytes([op]) + struct.pack("<i", code_va + blob.HOOKS[name] - va - 5)).ljust(len(stock), b"\x90"))
            for label, va, stock, name, op in HOOKS]


def _context_ok(img):
    for start, size, digest in CONTEXT:
        data = bytearray(img.read(start, size))
        for _label, va, stock, _name, _op in HOOKS:
            if start <= va < start + size:
                data[va - start:va - start + len(stock)] = stock
        if hashlib.sha256(data).hexdigest() != digest:
            return False
    return True


def status(payload: bytes) -> str:
    try:
        img = XbeImage(payload)
        if not _context_ok(img):
            return "foreign"
        vas = _allocations(payload)
        state = sites.status(payload, _sites(vas[0] if vas else 0x1000000))
        if vas is None:
            return "retail" if state == "retail" else "foreign"
        have = img.read(vas[0], CODE_SIZE), img.read(vas[1], TABLES_SIZE)
        if state == "retail":
            return "retail" if have == (b"\xcc" * CODE_SIZE, b"\xcc" * TABLES_SIZE) else "foreign"
        return "applied" if state == "applied" and have == contents(*vas) else "foreign"
    except (ValueError, struct.error, KeyError, IndexError):
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "applied":
        return payload, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    if state != "retail":
        raise ValueError("The game's rain and snow code has unrecognized bytes; rebuild from a supported base")
    before = payload
    if _allocations(payload) is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, REQUESTS)
    vas = _allocations(payload)
    if not pages_apart(*vas):
        raise ValueError("The rain and snow state must not share a page with code")
    code, tables = contents(*vas)
    payload, _ = space.install_code(payload, OWNER, code)
    payload, _ = space.install_code(payload, TABLES_OWNER, tables)
    result, receipt = sites.apply(payload, _sites(vas[0]), OWNER)
    if status(result) != "applied":
        raise ValueError("The new rain and snow did not verify")
    return result, {**receipt, "owner": OWNER, "already_applied": False, "code_va": hex(vas[0]), "tables_va": hex(vas[1]),
                    "state_va": hex(vas[2]), "changed_bytes": space.count_differing_bytes(before, result)}
