"""Offseason Front Office delegation restores the user's Auto Sign / Auto Sign and Cut flags (b81 I18). EXPERIMENTAL.

Retail's offseason Front Office delegation handler (``FUN_0024CE60``) asks the user whether the Front Office should
handle Re-signing (stage 2, ``0x24CEC4``/``0x24CED6``) or Free Agency (stage 3, ``0x24CF50``/``0x24CF62``). It sets
``[0xE60138]`` (Auto Sign) or ``[0xE6013C]`` (Auto Sign and Cut / Free Agency) to 1, or 0, and calls the stage advance
``0x2480B0`` -- but never saves or restores the previous value. Rookie Signings (stage 6, ``0x24D0B6``) does save and
restore ``[0xE60134]``. So one delegation in 2027 permanently left Auto Sign and Cut ON for the rest of 2027 and into
2028 (stream 12/2, 2:27:15; also the root cause of the CPU cutting and signing the user's players in I42).

This owner wraps the two accepted-delegation branches in small caves that push the old flag, run the retail stage
advance, and pop the old flag back before the common tail ``0x24D0F7``. The Free Agency "no" branch sets 0 and then
loops over the league before its call; that 0 is the user's choice, so its cave keeps the retail value. No save layout
changes.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_front_office_delegation"
CODE_SIZE = 128
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Offseason Front Office delegation restores Auto Sign flags (experimental)"
HELP_TEXT = ("Retail permanently turns Auto Sign / Auto Sign and Cut on (or off) when you let the Front Office handle "
             "Re-signing or Free Agency. This restores your previous setting after the stage advance.")
STAGE_ADVANCE = 0x002480B0
COMMON_TAIL = 0x0024D0F7
FA_LOOP = 0x0024CF71
FLAG_SIGN, FLAG_FA = 0x00E60138, 0x00E6013C
TEAM_BASE = 0x00E3C600

# label, site, the retail bytes displaced. A label names the cave entry the site jumps to.
HOOKS = (
    ("resigning_yes", 0x0024CEC4, "8bcd89353801e600e8dfb1ffff", "sign"),
    ("resigning_no", 0x0024CED6, "8bcdc7053801e60000000000e8c9b1ffff", "sign"),
    ("free_agency_yes", 0x0024CF50, "89353c01e6008bcde853b1ffff", "fa"),
    ("free_agency_no_set", 0x0024CF62, "c7053c01e60000000000", "fa_set0"),
    ("free_agency_no_restore", 0x0024CF91, "8bcde818b1ffff", "fa_restore"),
)
GUARDS = ((0x0024CEB0, 0x00F0, "3a2750cf7813846d53cdefdea4d9fcf04cb1c8dcb9e5c41185b5cb27cdfc5740"),)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class FrontOfficeDelegationError(ValueError):
    """Unsupported executable, foreign or mixed installation, or no room for the owner."""


def _require(condition, message):
    if not condition:
        raise FrontOfficeDelegationError(message)


def _push_pop(flag):
    return b"\xff\x35" + struct.pack("<I", flag), b"\x8f\x05" + struct.pack("<I", flag)


def _build(code_va=0):
    """The caves; returns (bytes, label offsets). Every path is balanced on the stack."""
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    push_sign, pop_sign = _push_pop(FLAG_SIGN)
    push_fa, pop_fa = _push_pop(FLAG_FA)

    a.label("sign")
    a.b(push_sign.hex())                                   # push dword [0xE60138]
    a.b("8935" + struct.pack("<I", FLAG_SIGN).hex())       # mov [0xE60138], esi
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.b(pop_sign.hex())                                    # pop dword [0xE60138]
    a.jmp_abs(COMMON_TAIL)

    a.label("fa")
    a.b(push_fa.hex())                                     # push dword [0xE6013C]
    a.b("8935" + struct.pack("<I", FLAG_FA).hex())         # mov [0xE6013C], esi
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.b(pop_fa.hex())                                      # pop dword [0xE6013C]
    a.jmp_abs(COMMON_TAIL)

    a.label("fa_set0")
    a.b("c705" + struct.pack("<I", FLAG_FA).hex() + "00000000")  # mov dword [0xE6013C], 0
    a.b("be" + struct.pack("<I", TEAM_BASE).hex())         # mov esi, 0xE3C600 (displaced by the site)
    a.jmp_abs(FA_LOOP)

    a.label("fa_restore")
    # The user declined delegation, so the retail 0 is the intended setting; no old value to restore.
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.jmp_abs(COMMON_TAIL)
    return a.assemble(), a.labels


def code_for(code_va=0):
    body, _labels = _build(code_va)
    _require(len(body) <= CODE_SIZE, "Front Office delegation cave exceeds its allocation")
    return body.ljust(CODE_SIZE, b"\xcc")


def _cave_jump(va, target, size, label):
    _require(size >= 5, f"{label}: site too small")
    return (b"\xe9" + struct.pack("<i", target - va - 5)).ljust(size, b"\x90")


def sites(code_va=0):
    _body, labels = _build(0)
    out = []
    for name, va, before, label in HOOKS:
        old = bytes.fromhex(before)
        out.append((name, va, old, _cave_jump(va, code_va + labels[label], len(old), name)))
    return out


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    _require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
             "Missing or foreign Front Office delegation allocation")
    return rows[0]


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocation(payload) if present else None
    edits = sites(owned["va"] if owned else 0)
    states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(owned["va"]) else "foreign")
    _require(states in ({"retail"}, {"applied"}), "Foreign or mixed Front Office delegation site/code")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _name, at, before, _after in edits:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        _require(hashlib.sha256(content).hexdigest() == digest,
                 f"Foreign Front Office delegation prerequisite at {va:#x}")
    return next(iter(states))


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install the owner (idempotent). Returns (payload, receipt)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    before = payload
    state = status(payload)
    if state == "applied":
        return payload, dict(status="already_applied", before_sha256=hashlib.sha256(before).hexdigest(),
                             after_sha256=hashlib.sha256(payload).hexdigest(), changed_bytes=0, edits=[])
    _require(state == "retail", "Front Office delegation source is foreign")
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "Front Office delegation needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for name, va, old, new in edits:
        off = image.offset(va, len(old))
        _require(bytes(buf[off:off + len(old)]) == old, f"Front Office delegation site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    _require(_recognize(result) == "applied" and space.status(result) == "applied",
             "Front Office delegation postcondition failed")
    return result, dict(status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result),
                        file_growth=len(result) - len(before), allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex())
                               for name, va, old, new in edits])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOKS", "GUARDS", "FLAG_SIGN", "FLAG_FA", "code_for", "sites",
           "allocation", "status", "apply", "FrontOfficeDelegationError"]
