"""Franchise compensatory draft picks (WISH W1, owner s47comp_picks). EXPERIMENTAL.

Adds NFL-style compensatory draft picks at the end of Rounds 3-7 without changing
the retail 224-byte draft-pick bank schema or franchise save file size.

Design (save-safe, W^X clean, install-order independent):
* Two fixed pages in the scale-out pool (``nfl2k5_xbe_space.POST_SPAN_PAGES``):
  - ``0x1546000`` (``s47comp_picks``, 4 KiB RX code + read-only format strings; zero writes)
  - ``0x1547000`` (``s47comp_picks_state``, 4 KiB RW zero-initialised runtime state; zero code)
* Persistent side table keyed strictly by ``(year, round, owner)`` — never by overall pick
  number — stored in the unused upper 3 bytes (bytes 1..3) of the 448 dwords in
  ``FRONT_OFFICE_BLOCK + F_ORDERS (0x0000..0x06FF)``, gated on magic ``CPK1``, version 1,
  header flag bit 0 (``COMP_FLAG_ENABLED``), and Adler-32 checksum. Byte 0 of every dword
  remains the untouched retail owner byte (0..31). Saves without W1 have zero upper bytes
  and draft identically to retail; W1 saves load cleanly on non-W1 discs.
* Free-agency tracking: at Stage 2 Re-signings end (``0x323720``), captures expiring UFAs
  (``(p[0x24] & 0xF) == 0``; cut players never qualify). At Stage 4 -> Stage 5 draft start
  (``0x2484E9``), compares departing UFAs who signed with a new club above the qualifying
  cap-% APY threshold, applies real-NFL pairwise gain-cancels-loss rules per club (max 4
  per club, max 32 league-wide, Rounds 3-7 only), and resolves per-round draft slots.
* Non-tradable: retail trade UI/executors enumerate only the 224 regular slots.
* Draft UI: bottom ticker, Draft Summary, and pick announcements include comp picks and
  label them with a ``Comp`` marker.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_comp_picks_code as runtime
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.COMP_PICKS_OWNER
STATE_OWNER = space.COMP_PICKS_STATE_OWNER
CODE_VA = space.COMP_PICKS_VA
STATE_VA = space.COMP_PICKS_STATE_VA
CODE_SIZE = space.COMP_PICKS_SIZE
STATE_SIZE = space.COMP_PICKS_STATE_SIZE
REQUESTS = (space.COMP_PICKS_REQUEST, space.COMP_PICKS_STATE_REQUEST)

BUILD_CAPTION = "Franchise: compensatory draft picks (Rounds 3-7)"
HELP_TEXT = (
    "EXPERIMENTAL. Awards NFL-style compensatory draft picks at the end of Rounds 3-7 based on "
    "net unrestricted free-agent losses versus signings (contract APY above a cap-scaled "
    "threshold, gains cancel losses, at most 4 per club and 32 league-wide, non-tradable). "
    "Stored in unused draft-order header bytes with no save-size change; existing saves load "
    "and draft normally.")

CONFIG_AT = runtime.LABELS["comp_config"]
CONFIG_MAGIC, CONFIG_VERSION = 0x434B5043, 1  # "CPKC"

# (label, VA, retail hex, entry label, opcode, length)
HOOKS = (
    ("new_franchise", 0x0013EF93, "b9a0fce500", "comp_new_franchise_stub", 0xE8, 5),
    ("resign_end", 0x00323720, "83ec0c5633f6", "comp_resign_end_stub", 0xE9, 6),
    ("draft_start", 0x002484E9, "e842d50d00", "comp_draft_start_stub", 0xE8, 5),
    ("draft_rollover", 0x00248538, "e8f35e0d00", "comp_draft_rollover_stub", 0xE8, 5),
    ("on_clock", 0x003254D0, "a1a8c0e300", "comp_on_clock_stub", 0xE9, 5),
    ("next_pick_bound", 0x00325A56, "e885f1d9ff", "comp_picks_in_cur_round_stub", 0xE8, 5),
    ("ticker_bound_1", 0x00324CF5, "e8e6fed9ff", "comp_picks_in_ticker_round_stub", 0xE8, 5),
    ("ticker_bound_2", 0x00324DB9, "e822fed9ff", "comp_picks_in_ticker_round_stub", 0xE8, 5),
    ("ticker_owner", 0x00324D82, "0fb68c38b4c0e300", "comp_ticker_owner_stub", 0xE8, 8),
    ("ticker_item_fmt", 0x00324D9F, "baf03bea00", "comp_ticker_item_fmt_stub", 0xE8, 5),
    ("ticker_round_fmt", 0x00324E39, "681c3cea00", "comp_ticker_round_fmt_stub", 0xE8, 5),
    ("summary_all_rounds", 0x00325558, "83ff078bda", "comp_summary_all_rounds_stub", 0xE9, 5),
    ("summary_pick_fmt", 0x00325990, "685c3aea00", "comp_summary_pick_fmt_stub", 0xE8, 5),
    ("announce_pick_fmt", 0x00325CA7, "68543bea00", "comp_announce_pick_fmt_stub", 0xE8, 5),
    ("fo_save", 0x002D08FC, "bb7cc2e300", "comp_fo_save_stub", 0xE8, 5),
    ("fo_load", 0x002D0E9E, "be7cc2e300", "comp_fo_load_stub", 0xE8, 5),
)

GUARDS = (
    ("new_franchise_tail", 0x0013EF93, 0x10, "f36da5f464eba46e69997c3738b2b7b5f20aa3ae5d9e60e44455d0d49bd849f0"),
    ("resign_end_head", 0x00323720, 0x1A, "fd94a496e8eba50800b8797887814c7779bc2584b8b1ed94237610b4ddd78808"),
    ("draft_start_call", 0x002484E4, 0x10, "a29f51606efa6819a1e203c3a6f3da48b7d2519b640944230c67a961ad81061a"),
    ("draft_rollover_call", 0x00248530, 0x0E, "63faf0c9ddb15395c856e4eb1fe14bf6910685cb67b0cedea6dcc66f0db15197"),
    ("on_clock", 0x003254D0, 0x1B, "524ca478d36f9749995faf6b1321090a2bf6a8d9ed54e5051ac7b7902e2b3feb"),
    ("next_pick_wrap", 0x00325A50, 0x28, "fe3155c4c520d93f3568ee2623b2d9e30a93349956e75e10ce448c1b99ad4ae6"),
    ("ticker_loop", 0x00324CF0, 0x14, "81bec0647e1097431df850182a1af3b0645813ef356166c3ef77c2ea9b6c4226"),
    ("ticker_owner_fmt", 0x00324D7D, 0x48, "1dc4ff18d68443420886654f76f494e86715d506a1101049d68247fd5cec6a30"),
    ("ticker_round_fmt", 0x00324E30, 0x1D, "479e79aec9aba89c15ca9d7a467b858267c1b7864d691e1cc2b153492f56f7f6"),
    ("summary_all_rounds", 0x00325550, 0x2E, "d9170552073004c4f106aef4bad728b867ec4116b437ad909c8a3a1d9fdbb08d"),
    ("summary_pick_fmt", 0x00325985, 0x23, "552bbe6beb9be0c0383cfe6e47d9934cf47e3e84bd5ed35d1d32409aed666f61"),
    ("announce_pick_fmt", 0x00325C9A, 0x20, "3bb774291e3d450f088a13c1844fd1c60f1127b1179f1f728b840bf03bb0f955"),
    ("fo_save_tail", 0x002D08EF, 0x1E, "7738e10a3b80de1ae97e7a0cc4595fd0bdb109e6f3794f8266f074ad61562bf2"),
    ("fo_load_tail", 0x002D0E91, 0x1E, "e32a06b1153ef16825efb3c71370280c19c0c755edec9c6fce6b398d44648d5c"),
)

_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class CompPicksError(ValueError):
    """Unsupported executable, foreign or mixed installation, or no room for the owner."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise CompPicksError(message)


def _rel32(source_end: int, target: int) -> bytes:
    return struct.pack("<i", target - source_end)


def labels(code_va: int = CODE_VA) -> dict[str, int]:
    return {name: code_va + offset for name, offset in runtime.LABELS.items()}


def code_for(code_va: int = CODE_VA, state_va: int = STATE_VA, *, flags: int = 0) -> bytes:
    """Relocated RX page bytes for ``code_va`` pointing mutable state at ``state_va``."""
    out = bytearray(runtime.CODE)
    for offset, kind, symbol, value in runtime.RELOCATIONS:
        _require(symbol == "code", "unexpected compensatory picks relocation")
        target = code_va + value + struct.unpack_from("<i", out, offset)[0]
        if kind == 2:
            target -= code_va + offset
        struct.pack_into("<I", out, offset, target & 0xFFFFFFFF)
    struct.pack_into("<4I", out, CONFIG_AT, CONFIG_MAGIC, CONFIG_VERSION, state_va, flags)
    _require(len(out) <= CODE_SIZE, "compensatory picks code exceeds 4 KiB page")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va: int = CODE_VA) -> list[tuple[str, int, bytes, bytes]]:
    """Every executable hook as ``(label, va, retail_bytes, patched_bytes)``."""
    out = []
    for label, va, before_hex, entry, opcode, length in HOOKS:
        before = bytes.fromhex(before_hex)
        _require(len(before) == length, f"bad hook length for {label}")
        patched = bytes([opcode]) + _rel32(va + 5, code_va + runtime.LABELS[entry]) + b"\x90" * (length - 5)
        out.append((label, va, before, patched))
    return out


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)]
    if not rows:
        return {}
    code = [r for r in rows if r["owner"] == OWNER and r["kind"] == "code"]
    data = [r for r in rows if r["owner"] == STATE_OWNER and r["kind"] == "data"]
    _require(len(rows) == 2 and len(code) == 1 and len(data) == 1
             and code[0]["va"] == CODE_VA and code[0]["size"] == CODE_SIZE
             and data[0]["va"] == STATE_VA and data[0]["size"] == STATE_SIZE,
             "foreign compensatory picks allocation")
    return {"code": code[0], "data": data[0]}


def _guard_digest(image: XbeImage, va: int, size: int) -> str:
    content = bytearray(image.read(va, size))
    for _label, address, before_hex, *_rest in HOOKS:
        before = bytes.fromhex(before_hex)
        if va <= address and address + len(before) <= va + size:
            content[address - va:address - va + len(before)] = before
    return hashlib.sha256(content).hexdigest()


def _check_guards(image: XbeImage) -> None:
    for name, va, size, digest in GUARDS:
        _require(_guard_digest(image, va, size) == digest,
                 f"foreign compensatory picks dependency: {name} ({va:#x})")


def _recognize(payload: bytes) -> tuple[str, dict[str, dict] | None]:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    found = allocations(payload)
    _check_guards(image)
    edits = sites(found["code"]["va"] if found else CODE_VA)
    if not found:
        for label, va, before, _after in edits:
            _require(image.read(va, len(before)) == before, f"compensatory picks site {label} is not retail")
        return "retail", None
    code_va, state_va = found["code"]["va"], found["data"]["va"]
    blob = image.read(code_va, CODE_SIZE)
    state_blob = image.read(state_va, STATE_SIZE)
    _require(state_blob == bytes(STATE_SIZE), "compensatory picks state page must be zero-initialised")
    if blob == b"\xcc" * CODE_SIZE:
        for label, va, before, _after in edits:
            _require(image.read(va, len(before)) == before, f"compensatory picks site {label} is not retail")
        return "retail", found
    _require(blob == code_for(code_va, state_va), "foreign compensatory picks code page")
    for label, va, _before, after in edits:
        _require(image.read(va, len(after)) == after, f"compensatory picks site {label} is foreign")
    return "applied", found


def status(payload: bytes) -> str:
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def underlying_view(payload: bytes) -> bytes:
    """Return ``payload`` with this owner's hook sites restored to retail bytes when exactly installed,
    for companion owners whose SHA-256 guards cover shared retail routines (draft_picks, draft_clock,
    my_career_mode). Unchanged unless this owner validates cleanly as ``applied``."""
    try:
        state, found = _recognize(payload)
    except _ERRORS:
        return payload
    if state != "applied" or not found:
        return payload
    image = XbeImage(payload)
    view = bytearray(payload)
    touched = set()
    for _label, va, before, _after in sites(found["code"]["va"]):
        off = image.offset(va, len(before))
        view[off:off + len(before)] = before
        touched.add(va)
    for section in _sections(view):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in touched):
            view[section.header_offset + 36:section.header_offset + 56] = section_digest(view, section)
    return bytes(view)


def reservations(payload: bytes | None = None) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)] if payload is not None else []
    edits = sites(CODE_VA)
    return rows + [
        dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
             basis="pinned live " + label + "; not a cave")
        for label, va, before, _after in edits
    ]


def _reserve(payload: bytes) -> tuple[bytes, dict]:
    if space.status(payload) == "retail":
        return space.apply(payload, REQUESTS, scaleout=True)
    _require(space.is_scaleout(payload), "compensatory picks needs the scale-out allocator")
    existing = {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]}
    missing = [r for r in REQUESTS if r[:2] not in existing]
    return space.extend_scaleout(payload, missing) if missing else (payload, {})


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install compensatory draft picks, or replay an identical installation."""
    try:
        state, _found = _recognize(payload)
    except _ERRORS as exc:
        raise CompPicksError(f"foreign/mixed compensatory picks input: {exc}") from exc
    common = dict(
        owner=OWNER,
        state_owner=STATE_OWNER,
        experimental=True,
        code_va=hex(CODE_VA),
        state_va=hex(STATE_VA),
        code_bytes=len(runtime.CODE),
        non_tradable=True,
    )
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    payload, alloc_receipt = _reserve(payload)
    found = allocations(payload)
    code_va, state_va = found["code"]["va"], found["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, state_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    touched = set()
    for label, va, old, new in edits:
        off = image.offset(va, len(old))
        _require(bytes(buf[off:off + len(old)]) == old, f"compensatory picks site {label} ({va:#x}) is not retail")
        buf[off:off + len(old)] = new
        touched.add(va)
    for section in _sections(buf):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in touched):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    _require(status(result) == "applied" and space.status(result) == "applied",
             "compensatory picks postcondition failed")
    return result, dict(
        common,
        status="applied",
        before_sha256=hashlib.sha256(before).hexdigest(),
        after_sha256=hashlib.sha256(result).hexdigest(),
        changed_bytes=space.count_differing_bytes(before, result),
        file_growth=len(result) - len(before),
        allocation=alloc_receipt,
        edits=[dict(label=lbl, va=hex(va), before=old.hex(), after=new.hex()) for lbl, va, old, new in edits],
        reservations=reservations(result),
    )


__all__ = [
    "OWNER", "STATE_OWNER", "CODE_VA", "STATE_VA", "CODE_SIZE", "STATE_SIZE", "REQUESTS",
    "BUILD_CAPTION", "HELP_TEXT", "HOOKS", "GUARDS", "CompPicksError",
    "labels", "code_for", "sites", "allocations", "status", "underlying_view", "reservations", "apply",
]
