"""A person's quarterback who runs past the line can break one tackle (USA retail XBE). EXPERIMENTAL / UNWITNESSED.

b81 (2026-12-28), from recorded games: even Anthony Richardson never got away from the first man past the line. He should have a small
chance to break free.

In the original the first man who reaches the quarterback past the line on a pass play always brings him down. Every other
runner gets a roll there, he has none, whatever his ratings (0x1D9E99 to 0x1D9EB8 in the tackle test 0x1D9C50).

``tools/nfl2k5_qb_break.S`` gives him a chance against a slower man who comes from behind, once in a play:

    (his Speed - the tackler's) x (his Agility + Break Tackle - 70) / 4000, 35 % at most

Anthony Richardson (84, 84, 52) against an end with Speed 67: 28 %. A quarterback with Speed 63, Agility 65 and Break Tackle 25
against a man of Speed 46: 8.5 %. Nothing changes for the computer's quarterback, a man who is as fast or faster, a hit from the front
or the side, a second defender within one and a half yards, a slide or any other motion than running, tackles behind the line, called
runs and everybody who isn't the quarterback. When he breaks free the game goes on as after any other broken tackle.

One site, code and eight bytes of state. A late allocator owner, the very last, so it moves nobody, at 64 MB as at 128 MB.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_qb_break"
CODE_SIZE, DATA_SIZE = 224, 16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))

# (label, address, retail bytes, opcode, routine): the last jump of the rule, taken only when he would surely go down
HOOKS = (("tackle", 0x001D9EB8, bytes.fromhex("0f8476ffffff"), b"\x0f\x84", "escape"),)
SYMBOLS = dict(random=0x00048B90, tackled=0x001D9E34, broken=0x001DA45C)
GUARDS = (
    (0x001D9E34, 0x00B, "7cc8575453e10c623987f17f1610e9a4b21ce94265b8e6beafa8df14e4a33947"),     # tackled: the way out
    (0x001D9E8D, 0x031, "3210b151e526e245d42d42b47e6d80d34abd9b7843fa7146e14669dd9cee5f09"),     # the rule: pass play, the quarterback's place, past the line
    (0x001DA45C, 0x00A, "7064769c49e36b1e59a224cac5233e77dfec393cfe9d68e75236d4ad438c7b81"),     # broken: the way out
    (0x00048B90, 0x029, "093cf53c774b31825b84db51c0e070a603606c6f6b4cce2ee7a9381e9e9f004e"),     # the game's random number, 0 to 1
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class QbBreakError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise QbBreakError(message)


def code_for(code_va, data_va):
    from . import nfl2k5_qb_break_code as assembly
    symbols = dict(SYMBOLS, code=code_va, state=data_va)
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    require(len(out) <= CODE_SIZE, "Quarterback's broken tackle: the code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    from . import nfl2k5_qb_break_code as assembly
    return [(name, va, old, op + struct.pack("<i", code_va + assembly.LABELS[routine] - va - len(old)))
            for name, va, old, op, routine in HOOKS]


def allocations(payload, layout=None):
    from . import nfl2k5_xbe_space as space
    rows = {r["kind"]: r for r in (layout or space.layout(payload))["allocations"] if r["owner"] == OWNER}
    require({(OWNER, k, r["size"], r["align"]) for k, r in rows.items()} == set(REQUESTS), "Missing or foreign quarterback's broken tackle allocation")
    return rows


def masked_sites(payload, layout=None):
    """This owner's site where it is written, else nothing (for the neighbour that hashes the whole tackle test)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    layout, image = layout or space.layout(payload), XbeImage(payload)
    rows = sites(allocations(payload, layout)["code"]["va"]) if any(r["owner"] == OWNER for r in layout["allocations"]) else []
    return [row for row in rows if image.read(row[1], len(row[3])) == row[3]]


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image, layout = XbeImage(payload), space.layout(payload)
    owned = allocations(payload, layout) if any(r["owner"] == OWNER for r in layout["allocations"]) else None
    code_va = owned["code"]["va"] if owned else 0
    rows = sites(code_va)
    raw = [image.read(va, len(old)) for _, va, old, _ in rows]
    if raw == [old for _, _, old, _ in rows]:
        require(not owned or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "Quarterback's broken tackle: code without its site")
        state = "retail"
    else:
        require(owned and raw == [new for *_, new in rows], "Foreign or mixed site of the quarterback's broken tackle")
        require(image.read(code_va, CODE_SIZE) == code_for(code_va, owned["data"]["va"]), "Foreign code of the quarterback's broken tackle")
        state = "applied"
    if owned:
        require(not any(image.read(owned["data"]["va"], DATA_SIZE)), "Quarterback's broken tackle: the state is not empty")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, old, _new in rows:
            if va <= at < va + size:
                content[at - va:at - va + len(old)] = old
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign prerequisite of the quarterback's broken tackle at {va:#x}")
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
        raise QbBreakError(f"foreign/mixed input of the quarterback's broken tackle: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the quarterback's broken tackle needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    rows = allocations(payload)
    code_va, data_va = rows["code"]["va"], rows["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, data_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"site of the quarterback's broken tackle {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "quarterback's broken tackle: postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va), data_va=hex(data_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "DATA_SIZE", "HOOKS", "GUARDS", "code_for", "sites", "allocations", "masked_sites", "status", "apply"]
