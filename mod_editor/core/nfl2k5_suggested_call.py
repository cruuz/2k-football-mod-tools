"""The coach's suggested defense opens on its own page, and an empty page stays empty (hotfix 81.2, the "booth loops" crash).

Reports (12/30 to 1/1, xbased, xemu and Steam Deck): the game stops with the booth repeating its last line, or drops to the home
screen. Two players' xbased logs name the same place: access violation at 0x0156CB6B reading 0x12321170 (beta 81 and 81.1, 128 MB).

How the call screen's defense pages work (USA ``default.xbe``): the menu at 0xB71840 keeps the personnel (+0x4C), the formation
(+0x50), the front (+0x58) and the page number (+0x30). The Coach's Pick button and the coach's pick play calling (both 0xAA660)
ask for a whole call, count the page of its coverage in ITS formation's list, and open the coverage page. That page's fill (0xACED0)
does not use the formation: it looks for the FIRST formation with the chosen personnel (0xACF04: 0xE10D0). In the 2004 books that is
the same list. Since beta 81 the books hold Bear 46 and Nickel Mug, which share the personnel of a 4-3 or a Nickel front:
* the page shown belongs to the other front (every club with one of them);
* when that front has fewer coverages the page is past its end (Nickel Mug of DEN, KC, MIN, TB and WAS, Bear 46 of WAS).
  The fill then adds nothing, and 0xABB70 fills up the page with copies of its first place, which still holds what the page
  before had there: a personnel record. The pane draws it as a play: the play card at 0x0156CB6B on 128 MB, the 2004 art at
  0x001A8E3A on 64 MB. Its positions 3 to 6 are taken for a chain of 13 nodes, positions 7 to 10 (10 11 32 12) for its address.

The cure, three routines and no state:
* the coverage page keeps the formation already chosen when it has the chosen personnel, else the 2004 answer (0xACF04);
* a page without entries gets empty places, never what the list held before (0xABB95); a page with entries fills up as before;
* the one way from the call screen to a pane (0xABE62) lets only the loaded book's own records through: a personnel record of its
  26, a formation of its 50, a play of its 270. Anything else counts as "none chosen", which the pane knows from the coach's pick.
A call chosen by hand is unchanged: its formation IS the first one with the personnel (0xAD551). One late owner, 64 and 128 MB alike.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_suggested_call"
CODE_SIZE = 128
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Coach's Pick on defense opens the right page"
HELP_TEXT = ("When the coach suggested a call from a front that shares its personnel with another one (Bear 46, Nickel Mug), the call "
             "screen opened a page of the other front, and for some clubs an empty page that stopped the game. The suggested "
             "call now stands on its own page, with its own formation.")

FORM_SITE = 0x000ACF04            # call 0xE10D0 in the coverage page's fill 0xACED0 (ECX = EBP = book, EDX = personnel, EDI = menu)
PAD_SITE = 0x000ABB95             # call 0xF36E0 in 0xABB70 (ECX = the list's first place, its count 8 bytes before)
PANE_SITE = 0x000ABE62            # call 0x145230 in 0xABDB0 (EDX = book; personnel, formation, -, play on the stack)
FIRST_FORM, ENTRY, PANE = 0x000E10D0, 0x000F36E0, 0x00145230
HAS_PERSONNEL = 0x000E0BF0        # (ECX book, EDX formation, personnel): 0 without a formation
PAD_OFFSET, PANE_OFFSET = 0x20, 0x30
BOOK_TABLES = ((0x04, 0x64, 26 * 16), (0x08, 0x44, 50 * 180), (0x10, 0x60, 270 * 96))   # argument, book field, table bytes
GUARDS = (
    (0x000ACED0, 0x7A, "9bdef49deb2ca1dc554ab71f9fc051ecaa46673ed4b9781e5fb92d46bc6864c0"),   # the coverage page's fill, site normalized
    (0x000ABB70, 0x48, "0e2220c93e470ab9da57c96f2ae0ced5b2a19e56e0fe463537a48a8a1662a81d"),   # the page's minimum, site normalized
    (0x000ABDB0, 0xBD, "322025e83fac665f94351a54fb38ac4afe6e7ff73eb7151d86dd4f8635d2bf41"),   # the way to a pane, site normalized
    (0x000E0BF0, 0x50, "63d3f5678200684f28aed0f623df3cdbe59326ffe6f72df3ee77ec29d0e3f7e1"),   # has the formation this personnel
    (0x000E10D0, 0x46, "5c7429de171bc31e82b70ea108f8ee92a94d67b01a24d846f023bae57a6e4f63"),   # the first formation with it
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class SuggestedCallError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise SuggestedCallError(message)


def code_for(code_va):
    """+0x00 the page's formation (0xACF04), +0x20 an empty page's first place (0xABB95), +0x30 a pane's records (0xABE62)."""
    def rel(at, to):
        return struct.pack("<i", to - at - 5)
    out = bytearray(b"\x52\x52")                                 # push edx; push edx      kept; the personnel
    out += b"\x8b\x57\x50"                                       # mov edx, [edi+0x50]     the formation already chosen
    out += b"\xe8" + rel(code_va + len(out), HAS_PERSONNEL)       # call 0xE0BF0            has it this personnel? (ECX = book)
    out += b"\x5a"                                                # pop edx
    out += b"\x85\xc0"                                           # test eax, eax
    out += b"\x8b\x47\x50"                                       # mov eax, [edi+0x50]
    out += b"\x75\x07"                                           # jnz +7                  yes: it stays
    out += b"\x8b\xcd"                                           # mov ecx, ebp
    out += b"\xe9" + rel(code_va + len(out), FIRST_FORM)          # jmp 0xE10D0             the 2004 answer
    out += b"\xc3"                                                # ret
    require(len(out) <= PAD_OFFSET, "suggested call: formation routine exceeds its place")
    out = bytearray(bytes(out).ljust(PAD_OFFSET, b"\xcc"))
    out += b"\x33\xc0"                                           # xor eax, eax
    out += b"\x39\x41\xf8"                                       # cmp [ecx-8], eax        entries on this page?
    out += b"\x74\x02"                                           # jz +2
    out += b"\x8b\x01"                                           # mov eax, [ecx]          as before: a copy of the first
    out += b"\xc3"                                                # ret
    require(len(out) <= PANE_OFFSET, "suggested call: empty page routine exceeds its place")
    out = bytearray(bytes(out).ljust(PANE_OFFSET, b"\xcc"))
    for argument, field, size in BOOK_TABLES:
        out += b"\x8b\x44\x24" + bytes((argument,))               # mov eax, [esp+argument]
        out += b"\x2b\x42" + bytes((field,))                      # sub eax, [edx+field]    its place in the book's table
        out += b"\x3d" + struct.pack("<I", size)                  # cmp eax, size
        out += b"\x72\x05"                                       # jb +5
        out += b"\x83\x64\x24" + bytes((argument, 0))             # and dword [esp+argument], 0
    out += b"\xe9" + rel(code_va + len(out), PANE)                # jmp 0x145230            with the caller's return address
    require(len(out) <= CODE_SIZE, "suggested call routines exceed their allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    def call(at, to):
        return b"\xe8" + struct.pack("<i", to - at - 5)
    return [(name, at, call(at, native), call(at, code_va + offset)) for name, at, native, offset in (
        ("page_formation", FORM_SITE, FIRST_FORM, 0), ("empty_page", PAD_SITE, ENTRY, PAD_OFFSET),
        ("pane_records", PANE_SITE, PANE, PANE_OFFSET))]


def allocation(payload, layout=None):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in (layout or space.layout(payload))["allocations"] if r["owner"] == OWNER]
    require([(OWNER, r["kind"], r["size"], r["align"]) for r in rows] == list(REQUESTS), "Missing or foreign suggested call allocation")
    return rows[0]


def _recognize(payload):
    """'retail', 'previous' (a build of ours without the routines, v0.9 to v0.10.1: scale-out sections, the 2004 calls, no
    allocation; apply() adds it in place) or 'applied'; anything else raises."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image, layout = XbeImage(payload), space.layout(payload)
    owned = allocation(payload, layout) if any(r["owner"] == OWNER for r in layout["allocations"]) else None
    code_va = owned["va"] if owned else 0
    rows = sites(code_va)
    raw = [image.read(va, len(old)) for _, va, old, _ in rows]
    if raw == [old for _, _, old, _ in rows]:
        require(not owned or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "Suggested call code without its sites")
        state = "previous" if not owned and space.is_scaleout(payload) else "retail"
    else:
        require(owned and raw == [new for *_, new in rows], "Foreign or mixed suggested call sites")
        require(image.read(code_va, CODE_SIZE) == code_for(code_va), "Foreign suggested call code")
        state = "applied"
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, old, _new in rows:
            if va <= at < va + size:
                content[at - va:at - va + len(old)] = old
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign suggested call prerequisite at {va:#x}")
    return state


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install, or replay an identical installation. A released executable (v0.10, v0.10.1) gets it in place: the owner is
    appended behind every other one and its sites are retail there."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise SuggestedCallError(f"foreign/mixed suggested call input: {exc}") from exc
    common = dict(owner=OWNER)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the suggested call routines need the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"suggested call site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "suggested call postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "FORM_SITE", "PAD_SITE", "PANE_SITE", "GUARDS", "BUILD_CAPTION", "HELP_TEXT",
           "code_for", "sites", "allocation", "status", "apply"]
