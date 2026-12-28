"""A ball that reaches an open receiver gets the catch roll (USA retail XBE). EXPERIMENTAL / UNWITNESSED.

b81 (2026-12-28), from recorded games: passes that hit an open receiver in the shoulder or the upper arm, lobs that go by a centimeter
above his hands and bullets across the middle a few inches beside them all fell to the ground.

The original game rolls for a catch only when the ball meets the receiver's hands (on some motions one arm too) within 0.15
seconds of the planned catch. A ball that meets the other arm, the shoulder or the chest first, or that passes just beside the
hands, falls without any roll, however open he is.

``tools/nfl2k5_open_catch.S`` gives such a ball the normal roll: for a receiver of the team that threw it, on a called pass, while
nobody has touched the ball and with no defender within two yards of him at that moment. Once his catch motion is under way arm,
shoulder, chest and hip count like the hands (a bullet into the flat can be there before the planned moment), and a ball that
has just gone by counts within RADIUS_CM of his hands and arms. The odds of the roll (his Catching, the slider, the pressure) are the original's, so he still drops a ball now and then.
His run, his catch motion and his reach are not touched, so nobody slides to the ball.
Covered receivers, touched balls, defenders, kicks and handoffs keep the original program.

Two hooks, code only, no state. A late allocator owner, the very last, so it moves nobody, at 64 MB as at 128 MB.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_open_catch"
CODE_SIZE = 352
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
CM_PER_YARD = 91.44
OPEN_YARDS = 2.0          # no defender closer than this when the ball arrives
OVER_SECONDS = -0.30      # after the planned catch by more than this nothing counts any more
RADIUS_CM = 20.0          # the ball's own radius in the original test is 8.49
RADIUS_SECONDS = (-0.15, 0.02)     # when a ball beside him is tested with that radius

# (label, address, retail bytes, opcode, routine, bytes behind the displacement)
HOOKS = (
    ("contact", 0x001C6100, bytes.fromhex("53568b7004"), b"\xe9", "touch", b""),
    ("moment", 0x001E6360, bytes.fromhex("518b411056"), b"\xe9", "timing", b""),
)
SYMBOLS = dict(contact_rest=0x001C6105, timing_rest=0x001E6365, allowed=0x001C6610, until=0x001E6310)
GUARDS = (      # hooked routines and the two it calls, whole
    (0x001C6100, 0x4F, "bc0f08d259fe134130dfdd5a84690561e0d91662b896b3d208b78fb7370655a2"),     # which parts of a player the ball meets
    (0x001C6610, 0x29, "c8e507403eed669ee49d42d7f69711347f751bba8fdade986e9a104a998c3de9"),     # which parts may catch
    (0x001C7DA0, 0x11, "7d0650e1406f9c50871d091e53cb005f4042c39c6523ef77412bc6fb20c67176"),                 # the only caller of the first
    (0x001E6310, 0x49, "e19fe9a7a417e5b7d52f65ed872c11a43cac62da7f64af7e72410d548580b17c"),     # seconds until the planned catch
    (0x001E6360, 0x9A, "c6508d15c12b0ff19e71b7aaa2a511ed48fadaa71f226cd5937348464ed41e63"),     # is this the moment and the hand
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class OpenCatchError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise OpenCatchError(message)


def code_for(code_va):
    from . import nfl2k5_open_catch_code as assembly
    symbols = dict(SYMBOLS, code=code_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    for label, value in (("k_clear", (OPEN_YARDS * CM_PER_YARD) ** 2), ("k_over", OVER_SECONDS),
                         ("k_after", RADIUS_SECONDS[0]), ("k_now", RADIUS_SECONDS[1]), ("k_radius", RADIUS_CM)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    require(len(out) <= CODE_SIZE, "Open catch code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    from . import nfl2k5_open_catch_code as assembly
    return [(name, va, old, op + struct.pack("<i", code_va + assembly.LABELS[routine] - va - 5) + rest)
            for name, va, old, op, routine, rest in HOOKS]


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign open catch allocation")
    return rows[0]


def original_sites(payload_read, va, size):
    """``size`` bytes at ``va`` with this owner's sites as in the original, whatever stands there (for the guards of the
    neighbours that hash a routine around one of them)."""
    content = bytearray(payload_read(va, size))
    for _, at, old, *_rest in HOOKS:
        for i, byte in enumerate(old):
            if va <= at + i < va + size:
                content[at + i - va] = byte
    return bytes(content)


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    owned = allocation(payload) if any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]) else None
    rows = sites(owned["va"] if owned else 0)
    raw = [image.read(va, len(old)) for _, va, old, _ in rows]
    if raw == [old for _, _, old, _ in rows]:
        require(not owned or image.read(owned["va"], CODE_SIZE) == b"\xcc" * CODE_SIZE, "Open catch code without its sites")
        state = "retail"
    else:
        require(owned and raw == [new for *_, new in rows], "Foreign or mixed open catch sites")
        require(image.read(owned["va"], CODE_SIZE) == code_for(owned["va"]), "Foreign open catch code")
        state = "applied"
    for va, size, digest in GUARDS:
        require(hashlib.sha256(original_sites(image.read, va, size)).hexdigest() == digest, f"Foreign open catch prerequisite at {va:#x}")
    return state


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise OpenCatchError(f"foreign/mixed open catch input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the open catch needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"open catch site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "open catch postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOKS", "GUARDS", "OPEN_YARDS", "RADIUS_CM", "code_for", "sites", "allocation",
           "original_sites", "status", "apply"]
