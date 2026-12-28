"""Coach's Pick for the human (b81-playbooks, owner nfl2k5_coach_pick), USA retail. EXPERIMENTAL.

The L button (0xAA660) asks the game's own call selector, which keeps one personnel roll for a whole down and knows
nothing of what it offered before: over the 32 final books eight presses showed three different offensive plays, the same
play again in 50 of 100, and a play that cannot work in the situation in 6.5 of 100 (nothing deep with 12 seconds left,
every route short of the sticks on third and long). The two calls in that routine now go to this page:
* offense: the game still decides run or pass and the personnel; the team's own book is then searched for the play of
  those sets that fits down, distance, field position, score and clock best, never one already offered on this down, not
  the one that just failed, and another kind of play on every press;
* defense: the game's own suggestion, for a set that is heavier or lighter by what the opponent did on such downs so far,
  and the best of four coverages behind it: no repeat, not the coverage that was just beaten, deep help on third and long.
Now: 7.8 different plays in eight presses, the same again in 1 of 100, one that cannot work in 0.1 of 100. The first press
suggests a run as often as before; a run marked as weak (nfl2k5_play_calling) only comes to run out the clock.
It never reads the opponent's current call. The CPU's calls do not come here: they call the selector directly.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.COACH_PICK_OWNER
STATE_OWNER = space.COACH_PICK_STATE_OWNER
CODE_SIZE = space.COACH_PICK_SIZE
STATE_SIZE = space.COACH_PICK_STATE_SIZE            # both addresses come from the build's own layout
REQUESTS = (space.COACH_PICK_REQUEST, space.COACH_PICK_STATE_REQUEST)
BUILD_CAPTION = "Coach's Pick suggestions that fit the situation and do not repeat"

SYMBOLS = dict(native_offense=0x20B670, native_defense=0x20B820, category_of=0xE1A80, random_native=0x48B50, native_personnel=0x20B400, native_coverage=0x20AA40,
               random_float=0x48B90)
# (label, va, retail bytes, entry in the page); each stays a call
HOOKS = (
    ("defense", 0xAA67E, bytes.fromhex("e89d111600"), "pick_defense"),
    ("offense", 0xAA7CA, bytes.fromhex("e8a10e1600"), "pick_offense"),
)
GUARDS: tuple = (
    ("coach_pick", 0xAA660, 0x1E, "498d4f9ae1c2d04dffa55aa21453332bc30457bd1b55ce9bfd47112f2006a9e5"),
    ("after_defense", 0xAA683, 0x40, "d1c48e7a7de80b7e12672d565be3d8a8eb2523960c7f8ed46542b570de049535"),
    ("after_offense", 0xAA7CF, 0x40, "77524b9e671042efaab9b4c4095a37fcec7af30648b09b3e4e1369a3844bc7fe"),
    ("category_of", 0xE1A80, 0x40, "db5aec60739ab81b00e3acf394bf1e8e9d6d8e7644e490360123897abce932cf"),
    ("random", 0x48B50, 0x60, "78a0b83ad1d1be44f95de9cf9a19e80923aefbbe9cb67b8f684418ee247be1e2"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class CoachPickError(ValueError):
    """Unsupported executable, foreign or mixed installation."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise CoachPickError(message)


def code_for(state_va: int, code_va: int) -> bytes:
    from . import nfl2k5_coach_pick_code as assembly
    symbols = dict(SYMBOLS, code=code_va, data=state_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    _require(len(out) <= CODE_SIZE, f"Coach's Pick code exceeds its request ({len(out)} > {CODE_SIZE})")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def labels() -> dict:
    from . import nfl2k5_coach_pick_code as assembly
    return dict(assembly.LABELS)


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    at = labels()
    return [(name, va, old, b"\xe8" + struct.pack("<i", code_va + at[entry] - va - 5))
            for name, va, old, entry in HOOKS]


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)}
    if not rows:
        return {}
    _require(set(rows) == {OWNER, STATE_OWNER}
             and (rows[OWNER]["kind"], rows[OWNER]["size"]) == ("code", CODE_SIZE)
             and (rows[STATE_OWNER]["kind"], rows[STATE_OWNER]["size"])
             == ("data", STATE_SIZE), "foreign Coach's Pick allocation")
    return {"code": rows[OWNER], "data": rows[STATE_OWNER]}


def _recognize(payload: bytes) -> str:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    for name, va, size, digest in GUARDS:
        _require(hashlib.sha256(image.read(va, size)).hexdigest() == digest, f"foreign {name} code ({va:#x})")
    found = allocations(payload)
    if not found:
        states = {"retail" if image.read(va, len(old)) == old else "foreign" for _name, va, old, _entry in HOOKS}
    else:
        code_va, state_va = found["code"]["va"], found["data"]["va"]
        states = {"retail" if image.read(va, len(old)) == old else "applied" if image.read(va, len(old)) == new
                  else "foreign" for _name, va, old, new in sites(code_va)}
        body = image.read(code_va, CODE_SIZE)
        states.add("retail" if body == b"\xcc" * CODE_SIZE else "applied" if body == code_for(state_va, code_va)
                   else "foreign")
        _require(image.read(state_va, STATE_SIZE) == bytes(STATE_SIZE), "foreign initial Coach's Pick state")
    _require(states in ({"retail"}, {"applied"}), "foreign or mixed Coach's Pick site or page")
    return next(iter(states))


def status(payload: bytes) -> str:
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def reservations(payload: bytes | None = None) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)] if payload is not None else []
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(old)), size=len(old),
                        basis=f"pinned live {name}; not a cave") for name, va, old, _entry in HOOKS]


def _write_sites(payload: bytes, edits) -> bytes:
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _label, va, _old, new in edits:
        off = image.offset(va, len(new))
        buf[off:off + len(new)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install, or replay an identical installation."""
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise CoachPickError(f"foreign/mixed Coach's Pick input: {exc}") from exc
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0, edits=[])
    before, receipt = payload, {}
    if not allocations(payload):
        if space.status(payload) == "retail":
            payload, receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "Coach's Pick needs the scale-out allocator")
            payload, receipt = space.extend_scaleout(payload, REQUESTS)
    found = allocations(payload)
    code_va, state_va = found["code"]["va"], found["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(state_va, code_va))
    edits = sites(code_va)
    result = _write_sites(payload, edits)
    _require(status(result) == "applied" and space.status(result) == "applied", "Coach's Pick postcondition failed")
    return result, dict(
        owner=OWNER, status="applied", code_va=hex(code_va), state_va=hex(state_va),
        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
        allocation=receipt,
        edits=[dict(label=lbl, va=hex(va), before=old.hex(), after=new.hex()) for lbl, va, old, new in edits],
        reservations=reservations(result))


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore the two sites and fill the code with 0xCC (the reservations stay)."""
    if _recognize(payload) == "retail":
        return payload, dict(owner=OWNER, status="retail", changed_bytes=0)
    code_va = allocations(payload)["code"]["va"]
    out, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE, previous=XbeImage(payload).read(code_va, CODE_SIZE))
    result = _write_sites(out, [(n, va, new, old) for n, va, old, new in sites(code_va)])
    _require(status(result) == "retail", "Coach's Pick removal postcondition failed")
    return result, dict(owner=OWNER, status="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["OWNER", "STATE_OWNER", "CODE_SIZE", "STATE_SIZE", "REQUESTS", "BUILD_CAPTION", "HOOKS",
           "GUARDS", "SYMBOLS", "CoachPickError", "code_for", "labels", "sites",
           "allocations", "status", "reservations", "apply", "remove"]
