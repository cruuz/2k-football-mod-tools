"""A fantasy draft keeps every man of the league (hotfix 81.2; the 2004 list is too short for our 2026 roster).

Reports: "titans entire roster wasnt in fantasy draft" (a stream, 12/30) and a Vikings franchise whose own players were on no club and
not in free agency after the draft (GitHub issue 79, 1/2). Counted in the running game on v0.10.1 Full, a new league with Fantasy Draft
Roster on: 1,098 free agents and 1,689 men on the 32 clubs before, and the clubs last in the alphabet empty and nowhere else when the
draft opened.

How the game fills the pool (USA default.xbe): the draft page 0x36F450 takes every man off every club, one club after the other, and
puts him into the league's free agent list (league + 0x38: count, pointers) with 0x242560. That list holds 2,500 men; the 2,501st is
refused, the answer is not asked for, and he is already off his club: he is in no list any more and the league has lost him. The 2004
roster stayed below it, LITE does too (402 free agents), a Full roster doesn't.

The cure: when the list is full, its weakest free agent waits outside (a bit per man in this owner's own memory) and the club's man gets
the place; when the draft is over and before the league is made from it (0x36F1D0), everybody who waits goes back into the list. The
draft takes at most 48 men a club, so there is room again. Only men who were free agents before the draft wait, and only from positions
with more than 128 men in the pool (four a club), so no position runs short. Nobody waits while there is room: with a roster that fits,
every list is the 2004 one. The draft can't be saved half-way; leaving it throws the league away, and the next page starts with nobody
waiting. A league that lost men before can't be repaired.

One late owner (288 code bytes, 528 of state), appended behind every other one; 64 MB and 128 MB alike.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_fantasy_pool"
CODE_SIZE, DATA_SIZE = 288, 528
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
BUILD_CAPTION = "Fantasy draft keeps every player"
HELP_TEXT = ("The original fantasy draft has room for 2,500 players. With the 2026 roster there are more, and the players of the "
             "last clubs in the alphabet disappeared from the league when the draft began. Now the weakest free agents wait outside "
             "during the draft and are free agents again afterwards, so nobody is lost. For new leagues; a league that was already "
             "drafted can't get its lost players back.")

OPEN_SITE = 0x0036F45E            # call 0xF35A0 at the start of the draft page 0x36F450 (every time, with or without a fantasy draft)
CLUB_SITE = 0x0036F4C7            # call 0x242560: a man of one of the 32 clubs goes into the pool
EXTRA_SITE = 0x0036F530           # call 0x242560: a man of a created club does
CLOSE_SITE = 0x0036F1D0           # jmp [0xCC38A8]: the draft is over, the league is made
TITLE, ADD, TAKE_OUT, RATING = 0x000F35A0, 0x00242560, 0x00242580, 0x000E6670
NEXT_PAGE = 0x00CC38A8
CAPACITY, KEEP_PER_POSITION, MAX_MEN = 2500, 128, 4096
ADD_AT, CLOSE_AT = 0x20, 0xF0     # the places of the second and third routines in the code
_call = lambda at, to: b"\xe8" + struct.pack("<i", to - at - 5)
GUARDS = (                        # the draft's start and end and what the routines call, sites normalized
    (0x0036F450, 0x183, "30061dc48f0d3d90110ee55f343e2583"),
    (0x0036F1D0, 0x06, "539ca1f4c28c361245bb0ddcb17426c2"),
    (0x0036F5E0, 0x3F, "c5df153c6ddb01f98084547c49a4b5e9"),
    (0x000E6670, 0x0A, "44dc579da28b1a8ed8fd48c8cf9c4ef0"),
    (0x00246D80, 0x0B, "b1d398b4daafb19cfa40d3752616c907"),
    (0x00242580, 0x3A, "46450f94b3f086705f33a4a9f0713527"),
    (0x002424F0, 0x1C, "69ab1124a7d685700bd4b4bd8383a439"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class FantasyPoolError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise FantasyPoolError(message)


def code_for(code_va, state):
    """Three routines; every register comes back as it was given. STATE: how many of the list's first men were free agents before the
    draft (dword), then a bit for every man of the league who waits."""
    word = lambda value: struct.pack("<I", value)
    rel = lambda at, to: struct.pack("<i", to - (code_va + at + 5))
    out = bytearray()
    out += b"\x60"                                                # open: pusha      open (0x36F45E; ECX, EDX and one stack argument stay): nobody waits
    out += b"\xa1\x18\x29\xb7\x00"                                # mov eax,[0xB72918]
    out += b"\x8b\x40\x38"                                        # mov eax,[eax+0x38]
    out += b"\xbf" + word(state)                                  # mov edi,state
    out += b"\xab"                                                # stos es:[edi],eax
    out += b"\x31\xc0"                                            # xor eax,eax
    out += b"\xb9\x80\x00\x00\x00"                                # mov ecx,0x80
    out += b"\xf3\xab"                                            # rep stos es:[edi],eax
    out += b"\x61"                                                # popa
    out += b"\xe9" + rel(len(out), TITLE)                         # jmp TITLE
    out = bytearray(bytes(out).ljust(ADD_AT, b"\xcc"))
    out += b"\x81\x39\xc4\x09\x00\x00"                            # add: cmp [ecx],0x9c4      add (0x36F4C7, 0x36F530; ECX = the list, EDX = the man)
    out += b"\x0f\x82\xba\x00\x00\x00"                            # jb put
    out += b"\x60"                                                # pusha
    out += b"\x89\xcd"                                            # mov ebp,ecx
    out += b"\x31\xc0"                                            # xor eax,eax
    out += b"\x6a\x20"                                            # push 0x20
    out += b"\x59"                                                # pop ecx
    out += b"\x83\xc4\x80"                                        # add esp,0xffffff80
    out += b"\x89\xe7"                                            # mov edi,esp
    out += b"\xf3\xab"                                            # rep stos es:[edi],eax
    out += b"\x8b\x75\x04"                                        # mov esi,[ebp+0x4]
    out += b"\x8b\x4d\x00"                                        # mov ecx,[ebp+0x0]
    out += b"\xad"                                                # count: lods eax,[esi]      men per position in the pool
    out += b"\x0f\xb6\x40\x35"                                    # movzx eax,[eax+0x35]
    out += b"\x83\xe0\x1f"                                        # and eax,0x1f
    out += b"\xff\x04\x84"                                        # inc [esp+eax*4]
    out += b"\xe2\xf3"                                            # loop count
    out += b"\xc7\x44\x24\x78\x80\x00\x00\x00"                    # mov [esp+0x78],0x80
    out += b"\x8b\x3d" + word(state)                              # mov edi,[free]
    out += b"\x83\xcb\xff"                                        # pick: or ebx,0xffffffff      who waits: nobody found yet
    out += b"\xc7\x44\x24\x7c\xff\xff\x7f\x7f"                    # mov [esp+0x7c],0x7f7fffff
    out += b"\x4f"                                                # next: dec edi      from the last free agent up
    out += b"\x78\x30"                                            # js picked
    out += b"\x8b\x45\x04"                                        # mov eax,[ebp+0x4]
    out += b"\x8b\x34\xb8"                                        # mov esi,[eax+edi*4]
    out += b"\x0f\xb6\x46\x35"                                    # movzx eax,[esi+0x35]
    out += b"\x83\xe0\x1f"                                        # and eax,0x1f
    out += b"\x8b\x04\x84"                                        # mov eax,[esp+eax*4]
    out += b"\x3b\x44\x24\x78"                                    # cmp eax,[esp+0x78]
    out += b"\x76\xe7"                                            # jbe next
    out += b"\x89\xf1"                                            # mov ecx,esi
    out += b"\xe8" + rel(len(out), RATING)                        # call RATING
    out += b"\x50"                                                # push eax
    out += b"\xd9\x1c\x24"                                        # fstp [esp]
    out += b"\x58"                                                # pop eax
    out += b"\x3b\x44\x24\x7c"                                    # cmp eax,[esp+0x7c]
    out += b"\x7d\xd5"                                            # jge next
    out += b"\x89\x44\x24\x7c"                                    # mov [esp+0x7c],eax
    out += b"\x89\xfb"                                            # mov ebx,edi
    out += b"\xeb\xcd"                                            # jmp next
    out += b"\x85\xdb"                                            # picked: test ebx,ebx
    out += b"\x79\x09"                                            # jns wait
    out += b"\x8b\x7d\x00"                                        # mov edi,[ebp+0x0]
    out += b"\xd1\x6c\x24\x78"                                    # shr [esp+0x78],1
    out += b"\xeb\xb5"                                            # jmp pick
    out += b"\x8b\x45\x04"                                        # wait: mov eax,[ebp+0x4]      he waits
    out += b"\x8b\x04\x98"                                        # mov eax,[eax+ebx*4]
    out += b"\x8b\x0d\x18\x29\xb7\x00"                            # mov ecx,[0xB72918]
    out += b"\x2b\x41\x04"                                        # sub eax,[ecx+0x4]
    out += b"\x31\xd2"                                            # xor edx,edx
    out += b"\x6a\x54"                                            # push 0x54
    out += b"\x59"                                                # pop ecx
    out += b"\xf7\xf1"                                            # div ecx
    out += b"\x3d\x00\x10\x00\x00"                                # cmp eax,0x1000
    out += b"\x73\x1e"                                            # jae full
    out += b"\x0f\xab\x05" + word(state + 4)                      # bts [waiting],eax
    out += b"\x89\xda"                                            # mov edx,ebx
    out += b"\x89\xe9"                                            # mov ecx,ebp
    out += b"\xe8" + rel(len(out), TAKE_OUT)                      # call TAKE_OUT
    out += b"\x3b\x1d" + word(state)                              # cmp ebx,[free]
    out += b"\x73\x06"                                            # jae full
    out += b"\xff\x0d" + word(state)                              # dec [free]
    out += b"\x83\xec\x80"                                        # full: sub esp,0xffffff80
    out += b"\x61"                                                # popa
    out += b"\xe9" + rel(len(out), ADD)                           # put: jmp ADD      the 2004 call
    out = bytearray(bytes(out).ljust(CLOSE_AT, b"\xcc"))
    out += b"\x60"                                                # close: pusha      close (0x36F1D0): everybody who waits is a free agent again
    out += b"\x31\xf6"                                            # xor esi,esi
    out += b"\x0f\xb3\x35" + word(state + 4)                      # back: btr [waiting],esi
    out += b"\x73\x13"                                            # jae none
    out += b"\xa1\x18\x29\xb7\x00"                                # mov eax,[0xB72918]
    out += b"\x6b\xd6\x54"                                        # imul edx,esi,0x54
    out += b"\x03\x50\x04"                                        # add edx,[eax+0x4]
    out += b"\x8d\x48\x38"                                        # lea ecx,[eax+0x38]
    out += b"\xe8" + rel(len(out), ADD)                           # call ADD
    out += b"\x46"                                                # none: inc esi
    out += b"\x81\xfe\x00\x10\x00\x00"                            # cmp esi,0x1000
    out += b"\x72\xdb"                                            # jb back
    out += b"\x61"                                                # popa
    out += b"\xff\x25\xa8\x38\xcc\x00"                            # jmp [0xCC38A8]
    require(len(out) <= CODE_SIZE, "fantasy pool routines exceed their allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    return [("the draft page opens", OPEN_SITE, _call(OPEN_SITE, TITLE), _call(OPEN_SITE, code_va)),
            ("a club's man goes into the pool", CLUB_SITE, _call(CLUB_SITE, ADD), _call(CLUB_SITE, code_va + ADD_AT)),
            ("a created club's man does", EXTRA_SITE, _call(EXTRA_SITE, ADD), _call(EXTRA_SITE, code_va + ADD_AT)),
            ("the draft is over", CLOSE_SITE, b"\xff\x25" + struct.pack("<I", NEXT_PAGE),
             b"\xe9" + struct.pack("<i", code_va + CLOSE_AT - CLOSE_SITE - 5) + b"\x90")]


def allocations(payload, layout=None):
    from . import nfl2k5_xbe_space as space
    rows = {r["kind"]: r for r in (layout or space.layout(payload))["allocations"] if r["owner"] == OWNER}
    require({(OWNER, k, r["size"], r["align"]) for k, r in rows.items()} == set(REQUESTS), "missing or foreign fantasy pool allocation")
    return rows


def _recognize(payload):
    """'retail', 'previous' (a build of ours without the routines, e.g. the released v0.10.1: apply() adds it in place) or 'applied';
    anything else raises."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image, layout = XbeImage(payload), space.layout(payload)
    owned = allocations(payload, layout) if any(r["owner"] == OWNER for r in layout["allocations"]) else None
    code_va = owned["code"]["va"] if owned else 0
    rows = sites(code_va)
    raw = [image.read(va, len(old)) for _, va, old, _ in rows]
    if raw == [old for _, _, old, _ in rows]:
        require(not owned or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "fantasy pool code without its sites")
        state = "previous" if not owned and space.is_scaleout(payload) else "retail"
    else:
        require(owned and raw == [new for *_, new in rows], "foreign or mixed fantasy pool sites")
        require(image.read(code_va, CODE_SIZE) == code_for(code_va, owned["data"]["va"]), "foreign fantasy pool code")
        state = "applied"
    if owned:
        require(not any(image.read(owned["data"]["va"], DATA_SIZE)), "fantasy pool: somebody waits in the file")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, old, _new in rows:
            if va <= at < va + size:
                content[at - va:at - va + len(old)] = old
        require(hashlib.sha256(content).hexdigest().startswith(digest), f"foreign fantasy draft at {va:#x}")
    return state


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install behind every other owner, or find it installed."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise FantasyPoolError(f"foreign/mixed fantasy pool input: {exc}") from exc
    common = dict(owner=OWNER)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the fantasy pool needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    rows = allocations(payload)
    code_va, data_va = rows["code"]["va"], rows["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, data_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"fantasy pool site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "fantasy pool postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va), data_va=hex(data_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "DATA_SIZE", "GUARDS", "OPEN_SITE", "CLUB_SITE", "EXTRA_SITE", "CLOSE_SITE", "CAPACITY",
           "KEEP_PER_POSITION", "MAX_MEN", "BUILD_CAPTION", "HELP_TEXT", "code_for", "sites", "allocations", "status", "apply"]
