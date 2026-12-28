"""b81: two franchise moves the practice squad's room checks refused without a word. EXPERIMENTAL, in place, no memory.

``nfl2k5_practice_squad`` checks the room of a club in front of several of the game's routines. Two of those checks stood in
front of the game's own messages, so the user saw nothing:

* ``offer``, every edition: a free agent accepts the user's offer while his roster is full. The check in front of 0x323B30
  returned, so the offer stayed "Considering" day after day. For the user's club that routine signs nobody, it only marks
  the offer "Accepts your offer" (the check stays when the computer signs for him, [0xE6013C]). The game signs the man on
  the next day (0x323D80, which counts the roster itself) and says "Your roster is at maximum size. Cannot sign player
  without making a cut." when there is no room.
* ``trade``, the 64 MB edition: START in Player Trade did nothing when a roster would end above its limit. The standard
  edition's trade code (``nfl2k5_injured_reserve_screen``) needs memory this edition does not have, so here the refusal is
  only explained, before anything is asked. The words replace a message of the online leagues' own trade check.

The code lies in alignment padding behind other routines' returns (each run listed below, retail 0x90 bytes, unused by every
other owner), so nothing else moves.
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_roster_refusals"
BUILD_KEY = "roster_refusals"

HUMAN, TELL = 0x13EC30, 0x14E520
ACCEPT, ACCEPT_BODY = 0x323B30, 0x323B36        # the accepted offer (EAX = the offer) and its code behind the check's jump
ACCEPT_HEAD = bytes.fromhex("51578bf86a01")     # push ecx / push edi / mov edi, eax / push 1
ACCEPT_CALL = 0x324164
COMPUTER_SIGNS = 0xE6013C
TRADE, TRADE_CALL = 0x2BC670, 0x348171
TRADE_CHECK = 0x3E16C4                          # nfl2k5_practice_squad's trade_guard: pushad / call ps_trade_room
TEXT_VA = 0xEB21D8
TEXT_OLD = ("Unable to perform trade because you will have %d players on your roster after all trades are completed.  You must "
            "have at least %d players and no more than %d players on your roster at all times.")
TEXT = ("This trade would leave a team with too many players, or too few. Release a player first, or change the trade.")
# (VA, size) of the padding
OFFER_PADS = ((0x324871, 15), (0x324A81, 15), (0x323863, 13), (0x3242B3, 13), (0x324563, 13))
TRADE_PADS = ((0x347C91, 15), (0x348183, 13), (0x348D81, 15), (0x347F32, 14))
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class RosterRefusalsError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _require(ok, message):
    if not ok:
        raise RosterRefusalsError(message)


def _rel(opcode: bytes, at: int, target: int) -> bytes:
    return opcode + struct.pack("<i", target - at - len(opcode) - 4)


def _chain(pads, parts) -> list[tuple[int, int, bytes]]:
    """Place each part (bytes, or (opcode, target) for a relative call or jump) in its run, the runs joined by jumps."""
    out = []
    for i, ((va, size), part) in enumerate(zip(pads, parts, strict=True)):
        code = b""
        for item in part:
            code += item if isinstance(item, bytes) else _rel(item[0], va + len(code), item[1])
        if i + 1 < len(pads):
            code += _rel(b"\xe9", va + len(code), pads[i + 1][0])
        _require(len(code) <= size, "the code does not fit its padding")
        out.append((va, size, code.ljust(size, b"\x90")))
    return out


def _offer_code():
    return _chain(OFFER_PADS, (
        (b"\x50\x8b\x48\x04", (b"\xe8", HUMAN)),                       # push eax / mov ecx, [eax+4] / call the human flag
        (b"\x85\xc0\x58", (b"\x0f\x84", ACCEPT)),                      # test eax, eax / pop eax / a computer club: checked
        (b"\x83\x3d" + struct.pack("<I", COMPUTER_SIGNS) + b"\0",),    # cmp [0xE6013C], 0
        ((b"\x0f\x85", ACCEPT),),                                      # the computer signs for the user: checked
        (ACCEPT_HEAD, (b"\xe9", ACCEPT_BODY))))


def _trade_code(room: int):
    return _chain(TRADE_PADS, (
        (b"\x51\x52", (b"\xe8", room), b"\x5a\x59"),                   # ECX = the trade, EDX = ask; is there room?
        (b"\x85\xc0", (b"\x0f\x85", TRADE)),                           # yes: the trade as before
        (b"\x8b\x4c\x24\x04\xba" + struct.pack("<I", TEXT_VA),),       # the menu manager and the words
        ((b"\xe8", TELL), b"\x33\xc0\xc2\x04\x00")))                   # told, nothing done


def _text(text: str) -> bytes:
    return (text.encode("utf-16-le") + b"\0\0").ljust(2 * len(TEXT_OLD) + 2, b"\0")


def offer_sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("accepted_offer", ACCEPT_CALL, _rel(b"\xe8", ACCEPT_CALL, ACCEPT), _rel(b"\xe8", ACCEPT_CALL, OFFER_PADS[0][0]))] + [
        (f"offer_padding_{i}", va, b"\x90" * size, code) for i, (va, size, code) in enumerate(_offer_code(), 1)]


def trade_sites(room: int = 0) -> list[tuple[str, int, bytes, bytes]]:
    return [("player_trade", TRADE_CALL, _rel(b"\xe8", TRADE_CALL, TRADE), _rel(b"\xe8", TRADE_CALL, TRADE_PADS[0][0])),
            ("trade_words", TEXT_VA, _text(TEXT_OLD), _text(TEXT))] + [
        (f"trade_padding_{i}", va, b"\x90" * size, code) for i, (va, size, code) in enumerate(_trade_code(room), 1)]


def _checked(image: XbeImage) -> int:
    """The VA of the practice squad's trade room routine; 0 without the practice squad."""
    if not has_squad(image):
        return 0
    head = image.read(TRADE_CHECK, 6)
    _require(head[:2] == b"\x60\xe8", "the practice squad's trade check is not the known one")
    return TRADE_CHECK + 6 + struct.unpack_from("<i", head, 2)[0]


def _recognize(payload: bytes) -> tuple[str, list]:
    image = XbeImage(payload)
    room, small = _checked(image), not space.is_scaleout(payload)
    offer = rdata.status(payload, offer_sites())
    if not room:
        _require(offer == "retail", "changed without the practice squad")
        return "not_needed", []
    sites = offer_sites() + (trade_sites(room) if small else [])
    state = rdata.status(payload, sites)
    _require(state in ("retail", "applied"), "foreign or mixed roster refusal sites")
    return state, sites


def has_squad(payload) -> bool:
    """The practice squad is in this executable. Without it the game's own messages are in front and nothing is to be done."""
    try:
        image = payload if isinstance(payload, XbeImage) else XbeImage(payload)
        return image.read(ACCEPT, 1) == b"\xe9" and image.read(TRADE, 5) == _rel(b"\xe9", TRADE, TRADE_CHECK)
    except _ERRORS:
        return False


def status(payload: bytes) -> str:
    """retail, applied, not_needed (no practice squad: the game's own messages are in front) or foreign"""
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install over the practice squad. Idempotent."""
    state, sites = _recognize(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state != "retail":
        return payload, dict(common, status="already_applied" if state == "applied" else state, changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites, OWNER)
    _require(status(patched) == "applied", "roster refusals postcondition failed")
    return patched, {**common, **receipt, "status": "applied",
                     "sites": [dict(label=label, va=hex(va), size=len(old)) for label, va, old, _new in sites]}
