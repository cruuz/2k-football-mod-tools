"""MyCareer: a healthy MyPlayer who is first on the depth chart starts, whatever the Substitutions screen saved before (hotfix 81.2).

Report (a career quarterback, hurt for some weeks, then healthy and first on the chart): the backup still started. The Substitutions
screen saves its changes with the league by the place on the depth chart, not by the man ("the second quarterback for the first"), and
the playbook loader 0xE0D90 puts them back before every game; a change taken back in a game stays saved (nfl2k5_substitution_limit has
the list). So "put me in" of the time he was second, or hurt, takes him out as soon as he is the first himself.

The cure: when a playbook is loaded (0xE0E8D, behind its personnel groups and before the saved changes are copied), in a career, with
MyPlayer healthy and first at his position, the saved changes that take him out of his own place leave the list: "another man for
his place", and the exchange of his place with another one. Everything else in the list stays in its order. While he is a backup or hurt
nothing is removed: what he saved to get into the game works as before. A career that already holds such a change is cured by its next
game. "First" is the first place on the chart; at positions with a left and a right man (the game's own question 0xE8150 numbers them
in turn) the first of either side. Our builds give the halfbacks a second row as well, the third-down back: he is not the first.

One late owner (160 code bytes), appended behind every other one, only together with MyCareer (128 MB); it has no option of its own.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_career_starter"
CODE_SIZE = 160
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
LABEL = "MyCareer: a healthy first MyPlayer starts"

SITE = 0x000E0E8D                 # mov eax, [esi+0x34]; xor ebp, ebp in the playbook loader 0xE0D90
RETAIL_SITE = bytes.fromhex("8b463433ed")
PLACE = 0x000E8150                # (0, a league record) -> his place: position | place << 5, as the Substitutions screen asks for it
LEAGUE = 0x00B72918               # -> the league's root: +0x60 count, +0x64 the saved changes (the playbook's hash, the change)
PAIRED = 0x0001EC18               # the 2004 positions with a left and a right man (the table at 0x4F5930): both have a first place
ACTIVE, PHASE, PLAYER = 2580, 24, 2560      # the career's state: 2 = a career is open; 3 = he has a club; his league record
EXCHANGE = 1 << 30                # a saved change that swaps both places (bits 2..9 "for this place", 10..17 "this man")
GUARDS = ((0x000E8150, 0x76, "0ba9284b833d9329"), (0x00221EE0, 0x08, "b08e1cb4543e73d2"))
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class CareerStarterError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise CareerStarterError(message)


def code_for(code_va, state_va):
    """Every register stays as it was; then the two instructions of the site."""
    word = lambda value: struct.pack("<I", value)
    out = bytearray(b"\x60")                                           # pushad
    jumps = []

    def leave(opcode):                                                  # a short jump to the end: nothing to do
        out.extend((opcode, 0))
        jumps.append(len(out) - 1)
    out += b"\xbb" + word(state_va)                                    # mov ebx, the career's state
    out += b"\x83\xbb" + word(ACTIVE) + b"\x02"                         # cmp dword [ebx+2580], 2
    leave(0x75)                                                         # jne out
    out += b"\x83\x7b" + bytes((PHASE, 3))                              # cmp dword [ebx+24], 3
    leave(0x75)                                                         # jne out
    out += b"\x8b\xb3" + word(PLAYER)                                  # mov esi, [ebx+2560]
    out += b"\x85\xf6"                                                 # test esi, esi
    leave(0x74)                                                         # jz out
    out += b"\xf6\x46\x23\x80"                                        # test byte [esi+0x23], 0x80   hurt
    leave(0x75)                                                         # jnz out
    out += b"\xf6\x46\x27\x70"                                        # test byte [esi+0x27], 0x70   not active
    leave(0x75)                                                         # jnz out
    out += b"\x56\x6a\x00"                                            # push esi; push 0
    out += b"\xe8" + struct.pack("<i", PLACE - (code_va + len(out) + 5))  # call 0xE8150                al = his place
    out += b"\x8b\xc8\xc1\xe9\x05"                                    # mov ecx, eax; shr ecx, 5
    out += b"\x74\x11"                                                 # jz first
    out += b"\x49"                                                      # dec ecx
    leave(0x75)                                                         # jnz out
    out += b"\x0f\xb6\x4e\x35"                                        # movzx ecx, byte [esi+0x35]   his position
    out += b"\xba" + word(PAIRED)                                      # mov edx, 0x1EC18
    out += b"\x0f\xa3\xca"                                            # bt edx, ecx
    leave(0x73)                                                         # jnc out
    out += b"\x8b\x3d" + word(LEAGUE)                                 # first: mov edi, [0xB72918]
    out += b"\x8b\x4f\x60\x8b\x77\x64\x8b\xde"                       # mov ecx, [edi+0x60]; mov esi, [edi+0x64]; mov ebx, esi
    again = len(out)
    out += b"\x49\x78\x27"                                            # next: dec ecx; js done
    out += b"\x8b\x56\x04\x8b\xea\xc1\xea\x02"                       # mov edx, [esi+4]; mov ebp, edx; shr edx, 2
    out += b"\x3a\xd0\x74\x16"                                        # cmp dl, al; je drop           another man for his place
    out += b"\xf7\xc5" + word(EXCHANGE) + b"\x74\x04"                   # test ebp, 1 << 30; jz keep
    out += b"\x3a\xf0\x74\x0a"                                        # cmp dh, al; je drop           his place exchanged
    out += b"\x8b\x16\x89\x13\x89\x6b\x04\x83\xc3\x08"              # keep: mov edx, [esi]; mov [ebx], edx; mov [ebx+4], ebp; add ebx, 8
    out += b"\x83\xc6\x08"                                            # drop: add esi, 8
    out += b"\xeb" + struct.pack("<b", again - (len(out) + 2))          # jmp next
    out += b"\x2b\x5f\x64\xc1\xeb\x03\x89\x5f\x60"                  # done: sub ebx, [edi+0x64]; shr ebx, 3; mov [edi+0x60], ebx
    for at in jumps:
        out[at] = len(out) - (at + 1)
    out += b"\x61" + RETAIL_SITE + b"\xc3"                             # out: popad; mov eax, [esi+0x34]; xor ebp, ebp; ret
    require(len(out) <= CODE_SIZE, "career starter routine exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    return [("playbook loader: the saved changes", SITE, RETAIL_SITE, b"\xe8" + struct.pack("<i", code_va - SITE - 5))]


def _rows(payload):
    """(layout, this owner's code allocation or None, the career's state or None)."""
    from . import nfl2k5_my_career as career, nfl2k5_xbe_space as space
    layout = space.layout(payload)
    owned = [r for r in layout["allocations"] if r["owner"] == OWNER]
    require(not owned or [(OWNER, r["kind"], r["size"], r["align"]) for r in owned] == list(REQUESTS), "foreign career starter allocation")
    state = None
    if any(r["owner"] == career.OWNER for r in layout["allocations"]):
        state = career.allocations(payload)[1]["va"]
    return layout, owned[0]["va"] if owned else None, state


def _recognize(payload):
    """'retail' (no MyCareer), 'previous' (a build of ours with MyCareer, without this rule) or 'applied'; else an error."""
    from . import nfl2k5_substitution_limit as limit, nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    _layout, code_va, state = _rows(payload)
    require(limit.status(payload) != "foreign", "foreign playbook loader")
    for va, size, digest in GUARDS:
        require(hashlib.sha256(image.read(va, size)).hexdigest().startswith(digest), f"foreign depth chart place at {va:#x}")
    raw = image.read(SITE, len(RETAIL_SITE))
    if raw == RETAIL_SITE:
        require(code_va is None or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "career starter code without its site")
        return "previous" if state is not None and space.is_scaleout(payload) else "retail"
    require(code_va is not None and state is not None and raw == sites(code_va)[0][3], "foreign career starter site")
    require(image.read(code_va, CODE_SIZE) == code_for(code_va, state), "foreign career starter code")
    return "applied"


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install behind MyCareer and every other owner, or find it installed."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        found = _recognize(payload)
    except _ERRORS as exc:
        raise CareerStarterError(f"foreign/mixed career starter input: {exc}") from exc
    common = dict(owner=OWNER)
    if found == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    require(found == "previous", "the career starter needs MyCareer")
    before, allocation = payload, {}
    if _rows(payload)[1] is None:
        payload, allocation = space.extend_scaleout(payload, REQUESTS)
    _layout, code_va, state = _rows(payload)
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, state))
    edits = sites(code_va)
    image, buf = XbeImage(payload), bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"career starter site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "career starter postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "SITE", "RETAIL_SITE", "LABEL", "code_for", "sites", "status", "apply"]
