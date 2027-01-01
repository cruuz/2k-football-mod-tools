"""Scores of the league under the scorebar in MyNFL games (tools/league_ticker/game_ticker.c). Off unless switched on.

A strip slides in along the bottom edge as the teams walk to the line, while the scorebar glides up by the height it needs:
ESPN mark, SCORES, then four of the week's other games with club mark, record, score and best player, as far as they are
known by now, the ones that matter to the person's club first; after them one short thing of the league (the own division,
the week's injuries, the next opponent, from week 10 on the playoff places), then both go back and it rests for eight plays.
The next round goes on where the last one stopped. Nothing moves between the snap and the whistle, and the strip stays away
in the last two minutes of a half and in overtime. It stands in for the game's own ticker, which took the scorebar away for
one game at a time. Three calls of the running game lead here, and the file with the small club marks keeps 16 of them in
memory instead of 6 (5,408 bytes each): the scorebar's own program and art stay as they are, only the camera it is drawn
with is moved for the picture and put back at once.

A fourth call: MyNFL plays a week in the order of its list and stops at the person's game; games behind it that kick off no
later than his had no result while he plays, so there was nothing to tell about them. They are played before his game now,
with the program's own routine. The list, and with it the saved schedule, stays as it is.

Widescreen builds with 128 MB only; without it the game's own ticker stays.

hf811 (beta 81.1): the week hook leaves the week alone while GameCast's page is open (the jump-in bug). The code that beta 81 /
v0.10 shipped (nfl2k5_game_ticker_code_b81, same size of place, same entry points and call sites) reads "previous" and apply()
upgrades it in place, so a v0.10 disc ends with exactly the bytes a fresh build gives.
"""
from __future__ import annotations

import struct

from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage
from . import nfl2k5_game_ticker_code_b81 as b81
from .nfl2k5_game_ticker_code import BODY, CODE_WORDS, LABELS, STATE_SIZE, STATE_WORDS

OWNER = "nfl2k5_game_ticker"
REQUEST = (OWNER, "code", 0x4800, 16)      # a place with room: a correction does not move the areas behind it
STATE_REQUEST = (OWNER, "data", STATE_SIZE, 16)
REQUESTS = (REQUEST, STATE_REQUEST)
# place of the call -> what it called, what it calls now
CALLS = {0x64DD4: (0x100EA0, "game_update"),       # the game's own ticker, once a frame
         0x646BA: (0x100840, "game_draw"),         # its drawing: an empty routine in the shipped game
         0x646E2: (0x0ABE90, "game_after"),        # the first call after the scorebar; ours passes it on
         0xC84A6: (0x0C8350, "game_week")}         # MyNFL plays the week up to the person's game
MARKS_KEPT = 0x63005, b"\x6a\x06", b"\x6a\x10"      # opening mini.iff for a game: how many of its pictures stay in memory
SITES = {**{site: 5 for site in CALLS}, MARKS_KEPT[0]: 2}


class GameTickerError(ValueError):
    pass


def _call(site, target):
    return b"\xe8" + struct.pack("<i", target - site - 5)


def code_for(base: int, state: int, source=None) -> bytes:
    body, code_words, state_words = (BODY, CODE_WORDS, STATE_WORDS) if source is None else (source.BODY, source.CODE_WORDS, source.STATE_WORDS)
    out = bytearray(body)
    for i, sign in code_words:
        struct.pack_into("<I", out, i, (struct.unpack_from("<I", out, i)[0] + sign * base) & 0xFFFFFFFF)
    for i in state_words:
        struct.pack_into("<I", out, i, (struct.unpack_from("<I", out, i)[0] + state) & 0xFFFFFFFF)
    return bytes(out).ljust(REQUEST[2], b"\xcc")


def previous_code_for(base: int, state: int) -> bytes:
    """The beta 81 / v0.10 form of the code at the same place (its entry points are this revision's)."""
    assert b81.LABELS == LABELS and b81.STATE_SIZE == STATE_SIZE
    return code_for(base, state, b81)


def _places(payload):
    rows = {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER} if space.status(payload) == "applied" else {}
    return rows.get("code"), rows.get("data")


def program(base: int):
    """(place, bytes before, bytes after)"""
    return [(site, _call(site, old), _call(site, base + LABELS[new])) for site, (old, new) in CALLS.items()] + [MARKS_KEPT]


def status(payload: bytes) -> str:
    code, state = _places(payload)
    image = XbeImage(payload)
    now = [image.read(site, size) for site, size in SITES.items()]
    if now == [old for _site, old, _new in program(0)]:
        return "retail"
    if code and state and now == [new for _site, _old, new in program(code["va"])]:
        body = image.read(code["va"], code["size"])
        if body == code_for(code["va"], state["va"]):
            return "applied"
        if body == previous_code_for(code["va"], state["va"]):
            return "previous"
    return "foreign"


def apply(payload: bytes, *, enabled: bool = False, widescreen: bool = True, memory_mb: int = 128) -> bytes:
    if not enabled:
        return payload
    if not widescreen or memory_mb < 128:
        raise GameTickerError("the scores under the scorebar need the widescreen picture and 128 MB")
    state = status(payload)
    if state == "applied":
        return payload
    if state == "previous":                      # beta 81 / v0.10: only the code, in its own place; the call sites stay
        code, words = _places(payload)
        out = space.install_code(payload, OWNER, code_for(code["va"], words["va"]),
                                 previous=previous_code_for(code["va"], words["va"]))[0]
        if status(out) != "applied":
            raise GameTickerError("the update did not read back as written")
        return out
    if state != "retail":
        raise GameTickerError("this disc has other changes in the same place")
    if not space.is_scaleout(payload):
        raise GameTickerError("it needs the extended executable space of the 128 MB build")
    have = {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]}
    missing = tuple(r for r in REQUESTS if r[:2] not in have)
    if missing:
        payload = space.extend_scaleout(payload, missing)[0]
    code, words = _places(payload)
    payload = space.install_code(payload, OWNER, code_for(code["va"], words["va"]))[0]
    image, out = XbeImage(payload), bytearray(payload)
    for site, old, new in program(code["va"]):
        at = image.offset(site, len(old))
        if out[at:at + len(old)] != old:
            raise GameTickerError(f"unexpected bytes at {site:#x}")
        out[at:at + len(old)] = new
    out = _sealed(out, list(SITES))
    if status(out) != "applied":
        raise GameTickerError("it did not read back as written")
    return out


def _sealed(out: bytearray, sites) -> bytes:
    from .nfl2k5_bump_strength import _sections, section_digest
    for section in _sections(bytes(out)):
        if any(section.virtual_address <= site < section.virtual_address + section.raw_size for site in sites):
            at = section.header_offset + 36
            out[at:at + 20] = section_digest(out, section)
    return bytes(out)


def reservations(payload: bytes) -> list[dict]:
    if status(payload) != "applied":
        return []
    return [dict(owner=OWNER, start=hex(site), end=hex(site + size), size=size, basis="full owner site")
            for site, size in SITES.items()]
