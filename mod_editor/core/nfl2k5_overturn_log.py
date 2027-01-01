"""An overturned ruling is booked to the play that was reviewed (hotfix 81.1, the 2004 game's own fault).

Reports (12/30-12/31): a MyCareer game won 16-13 in overtime saved as a 20-9 loss; a MyNFL game saved as a 24-24 tie after
the Falcons led by two scores, with Bijan Robinson's 80-yard fourth-down touchdown missing from his statistics and the team
rushing yards on the other club; 34-13 that became 27-21 after an overturned challenge; an incomplete pass reversed to a
Raiders touchdown that gave the six points to the other club.

How the game keeps the score it saves (USA ``default.xbe``): the result stored after a played game (0x135310: win or loss,
then every quarter into the schedule's quarter table 0xE587F0) and the scoreboard reset after an overturned ruling
(0xB9310) both read the clubs' points statistic (0xCB2D0, statistic 0x5B), never the scoreboard. That statistic is counted
from the drive log 0xE57474: each drive record names its club (bit 21) and its result (bits 26-28: 1 touchdown, 2 field
goal, 6 touchdown by the other club, 7 safety, ...), written by the drive classifier 0xCD830 from the current play's event
record (the ring of five at 0xB6E800, 0x4B0 bytes each: +0x20 the club on offense, +0x330 the club with the ball at the end,
+0x358 the club that scored).

The fault: an overturned ruling (a person's challenge or the booth's review, both 0x1E80B0 -> 0x1E8140) first takes the
reviewed play back out of the logs (0xA0570 -> 0x1B9DA0 -> 0xCD580, for the play 0xA86C0 names: the current one if it is
booked, otherwise the one before), then books the real play again with 0xA0520 -> 0x1BB570. 0x1BB570 books into the CURRENT
play event (0xA7940). Once the next play's call screen is up, that is already the next play's event (opened by 0xA82E0 with
+0x20 = the club that now has the ball), so the classifier judges the real play with the wrong offense whenever the ruling
had changed possession (a fourth-down stop, a turnover, a kick): a touchdown is booked as the other club's (result 6), and a
change of possession that the real play keeps creates no drive, so the next drive's points go to the club that no longer
has the ball. The overturn then copies the wrong statistic onto the scoreboard, and the saved result carries it.
A review decided right at the whistle, before the next play's event exists, books correctly.

The game's own rollback sometimes gets this right: 0x1B9DA0 rewinds the current play to the reviewed play (0xA86F0: the
current play := 0xA86C0, and the reviewed play's events cut behind its event 0x65) when the reviewed play carries event 0x65.
Without that event (seen 12/31 on a Play Now fourth-down stop) the current play stays the next play's, and the real play
is booked there. With it (seen on a MyNFL fourth-down stop) the rewind has already happened, and the cut removed the
reviewed play's booked mark (event 0x23), so 0xA86C0 asked again afterwards would name the play before it.

A third case breaks both: 0xA86C0 assumes the reviewed play is the current play or the one before it. When two events come
between the reviewed play and the review, it names an event that is not a play: the rollback then takes back the wrong play and
does not rewind, and the real play is booked into the next play's event again. Not yet seen in a running game: a timeout and
the two-minute warning add no extra event.

The cure: the overturn (and only the overturn) asks for the reviewed play once, as the latest BOOKED play (event 0x23) among
the current play and the four before it in the ring of five (the 2004 answer when none is), and uses that one play for
everything: its own first question (0x1E8157), the rollback's (0x1B9DA5), the rewind's target (0xA8722, inside 0xA86F0, whose
only caller is the rollback) and the booking of the real play (0x1E8356: the current play 0xB6FF64 points at the reviewed
play for the call of 0xA0520 and is put back afterwards). When the current play or the one before it is the latest booked
play (every review at the whistle and every review at the next call screen without anything in between), every answer is
the 2004 one; the booking then differs only where the game did not rewind.
One late owner (112 code bytes and 16 of state), appended behind every other one (it moves nothing); 64 MB and 128 MB alike.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_overturn_log"
CODE_SIZE, DATA_SIZE = 112, 16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
BUILD_CAPTION = "Overturned rulings count for the right club"
HELP_TEXT = ("When a challenge or a replay review overturns a ruling that had changed possession, the original game "
             "booked the real play to the club that had the ball next, so its points and yards counted for the other "
             "club and the saved result could differ from the scoreboard. The real play now counts for the club that ran it.")

KEEP_SITE = 0x001E8157            # call 0xA86C0 at the start of the overturn 0x1E8140 (its result goes to ESI)
ROLLBACK_SITE = 0x001B9DA5        # call 0xA86C0 in the rollback 0x1B9DA0 (only caller 0xA0570, only caller 0x1E81A3)
REWIND_SITE = 0x000A8722          # call 0xA86C0 in the rewind 0xA86F0 (only caller 0x1B9DBA, the rollback)
SITE = 0x001E8356                 # call 0xA0520 inside the overturn 0x1E8140 (mov ecx, edi just before it)
BOOK_PLAY = 0x000A0520            # books a play record (0x1BB570) and its statistics
REVIEWED_PLAY = 0x000A86C0        # the 2004 answer: the current play if booked (event 0x23), else the one before
LAST_EVENT = 0x000A8650           # the last event of a type in a play (0 when none, or when the play left the ring)
BOOKED = 0x23
CURRENT_PLAY = 0x00B6FF64         # the current play event number (0xA7940 reads it)
RETAIL_SITE = b"\xe8" + struct.pack("<i", BOOK_PLAY - SITE - 5)
RETAIL_KEEP_SITE = b"\xe8" + struct.pack("<i", REVIEWED_PLAY - KEEP_SITE - 5)
KEPT_OFFSET, KEEP_OFFSET = 0x20, 0x30   # the places of the second and third routines in the code
GUARDS = (
    (0x001E8140, 0x230, "7999e3066a2347402959e3219f8d26f6e0c4f0dee59bd34b291b9e6f6e5f5580"),   # the overturn, site normalized
    (0x000A86C0, 0x21, "e3540fd9b5f038d102192ff24a39d278e846b40e1d71f88454cd57b55f8512a6"),
    (0x000A0520, 0x4A, "8dd20f8ce77b26183988ab9fe89e6151baf70b8431720851f0d56e2319df1ccf"),
    (0x000A7940, 0x06, "6d4ef5bece3e4fcee80b246924647f01f097bc54aa22d6910d47fb0d5a97ffd6"),
    (0x001B9DA0, 0x52, "e08e579bf9274855082145c18deb1100dddde4931af3d35a238c666e9a0af5ad"),   # the rollback, site normalized
    (0x000A86F0, 0x7E, "977bc07d62af6e93177f611f554fa12b4e3da41aad438cb002c4eee41cbe23d0"),   # the rewind, site normalized
    (0x000A8650, 0x28, "23dae57925961854b666d2b791ff95c1d6e5a8b4b996e2523e590513e70db4dd"),
    (0x000A7CD0, 0x68, "700192152ae651905397cae8f81f4a1408aae385a10004a025f699b0437d62e2"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class OverturnLogError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise OverturnLogError(message)


def code_for(code_va, data_va):
    """Three routines, the kept play being the word at DATA_VA:
    +0x00 book (0x1E8356; ECX = EDI = the real record): the current play := the kept play, call 0xA0520, the current play back;
    +0x20 kept (0x1B9DA5, 0xA8722): EAX := the kept play;
    +0x30 keep (0x1E8157): the latest booked play among the current one and the four before it, else 0xA86C0's answer; kept,
          and returned in EAX. EBX, ECX's later use, ESI, EDI and EBP: as the 2004 call leaves them (0xA8650 keeps EBX/ESI/EDI)."""
    def rel(at, to):
        return struct.pack("<i", to - at - 5)
    current, kept = struct.pack("<I", CURRENT_PLAY), struct.pack("<I", data_va)
    out = bytearray(b"\xff\x35" + current)                     # push dword [0xB6FF64]   the current play
    out += b"\xa1" + kept                                         # mov eax, [kept]         the reviewed play
    out += b"\xa3" + current                                      # mov [0xB6FF64], eax
    out += b"\xe8" + rel(code_va + len(out), BOOK_PLAY)           # call 0xA0520            book the real play (ECX as given)
    out += b"\x8f\x05" + current                                 # pop dword [0xB6FF64]    the current play again
    out += b"\xc3"                                                # ret
    require(len(out) <= KEPT_OFFSET, "overturn booking routine exceeds its place")
    out = bytearray(bytes(out).ljust(KEPT_OFFSET, b"\xcc"))
    out += b"\xa1" + kept + b"\xc3"                              # kept: mov eax, [kept]; ret
    require(len(out) <= KEEP_OFFSET, "overturn kept routine exceeds its place")
    out = bytearray(bytes(out).ljust(KEEP_OFFSET, b"\xcc"))
    out += b"\x56"                                                # push esi
    out += b"\x8b\x35" + current                                 # mov esi, [0xB6FF64]     from the current play back
    out += b"\x57"                                                # push edi
    out += b"\xbf\x05\x00\x00\x00"                            # mov edi, 5              the ring holds five
    again = len(out)
    out += b"\x8b\xce"                                           # mov ecx, esi
    out += b"\xba" + struct.pack("<I", BOOKED)                     # mov edx, 0x23
    out += b"\xe8" + rel(code_va + len(out), LAST_EVENT)          # call 0xA8650            booked?
    out += b"\x85\xc0"                                           # test eax, eax
    out += b"\x75\x0b"                                           # jnz found
    out += b"\x4e"                                                # dec esi
    out += b"\x4f"                                                # dec edi
    out += b"\x75" + struct.pack("<b", again - (len(out) + 2))     # jnz again
    out += b"\xe8" + rel(code_va + len(out), REVIEWED_PLAY)       # call 0xA86C0            none: the 2004 answer
    out += b"\x8b\xf0"                                           # mov esi, eax
    found = len(out)
    out += b"\x89\x35" + kept                                    # found: mov [kept], esi
    out += b"\x8b\xc6"                                           # mov eax, esi
    out += b"\x5f\x5e\xc3"                                      # pop edi; pop esi; ret
    require(out[again + 14:again + 16] == b"\x75\x0b" and found == again + 16 + 0x0b, "overturn keep routine: branch")
    require(len(out) <= CODE_SIZE, "overturn routines exceed their allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    def call(at, offset):
        return b"\xe8" + struct.pack("<i", code_va + offset - at - 5)
    retail = lambda at: b"\xe8" + struct.pack("<i", REVIEWED_PLAY - at - 5)
    return [("keep_reviewed_play", KEEP_SITE, RETAIL_KEEP_SITE, call(KEEP_SITE, KEEP_OFFSET)),
            ("rollback_reviewed_play", ROLLBACK_SITE, retail(ROLLBACK_SITE), call(ROLLBACK_SITE, KEPT_OFFSET)),
            ("rewind_reviewed_play", REWIND_SITE, retail(REWIND_SITE), call(REWIND_SITE, KEPT_OFFSET)),
            ("book_reviewed_play", SITE, RETAIL_SITE, call(SITE, 0))]


def allocations(payload, layout=None):
    from . import nfl2k5_xbe_space as space
    rows = {r["kind"]: r for r in (layout or space.layout(payload))["allocations"] if r["owner"] == OWNER}
    require({(OWNER, k, r["size"], r["align"]) for k, r in rows.items()} == set(REQUESTS), "Missing or foreign overturn allocation")
    return rows


def _recognize(payload):
    """'retail', 'previous' (a build of ours without the routines, e.g. the released v0.10: scale-out sections, both sites still
    the 2004 calls, no allocation; apply() adds it in place) or 'applied'; anything else raises."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image, layout = XbeImage(payload), space.layout(payload)
    owned = allocations(payload, layout) if any(r["owner"] == OWNER for r in layout["allocations"]) else None
    code_va = owned["code"]["va"] if owned else 0
    rows = sites(code_va)
    raw = [image.read(va, len(old)) for _, va, old, _ in rows]
    if raw == [old for _, _, old, _ in rows]:
        require(not owned or image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "Overturn code without its sites")
        state = "previous" if not owned and space.is_scaleout(payload) else "retail"
    else:
        require(owned and raw == [new for *_, new in rows], "Foreign or mixed overturn sites")
        require(image.read(code_va, CODE_SIZE) == code_for(code_va, owned["data"]["va"]), "Foreign overturn code")
        state = "applied"
    if owned:
        require(not any(image.read(owned["data"]["va"], DATA_SIZE)), "Overturn: the kept word is not empty")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, old, _new in rows:
            if va <= at < va + size:
                content[at - va:at - va + len(old)] = old
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign overturn prerequisite at {va:#x}")
    return state


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install, or replay an identical installation. A released executable (v0.10) gets it in place: the owner is appended
    behind every other one and its one site is retail there."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise OverturnLogError(f"foreign/mixed overturn input: {exc}") from exc
    common = dict(owner=OWNER)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the overturn routine needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    rows = allocations(payload)
    code_va, data_va = rows["code"]["va"], rows["data"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, data_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"overturn site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "overturn postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va), data_va=hex(data_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "DATA_SIZE", "SITE", "KEEP_SITE", "ROLLBACK_SITE", "REWIND_SITE", "RETAIL_SITE",
           "RETAIL_KEEP_SITE", "GUARDS",
           "BUILD_CAPTION", "HELP_TEXT", "code_for", "sites", "allocations", "status", "apply"]
