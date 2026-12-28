"""b82: three players and three picks a side in a trade a person puts together. EXPERIMENTAL, in place, no memory, both editions.

The trade record, the saved franchise, the trade's execution, the news and the transaction list always had three player and
three pick places a side. "Add a player" (0x2BBF40) and "add a pick" (0x2BBE80) asked 0x2BAA50 first, which calls a side full
at three items. Here those two calls answer "not full", so the free places decide. The computer's counter-offer keeps its own
call (0x2BC0C6) and its limit of three, and the trades it makes itself never use more than three.

The computer adds up what every item is worth, so six small items could buy a star: over all clubs and all 88+ stars of the
rosters of 2026-12-23, 47,260 offers of men rated at most 72, 76 or 80 and three picks, the best three items that hold a man at
the star's position bought him in 9.7 percent, all six added up in 43.6. ``trade_judge`` (tools/nfl2k5_trade_slots/runtime.c)
counts three items of the offering side in full: first the men the other club demands because it gives up its last spare man at
their position, then the best. The rest counts in full as far as the other side also gives beyond its best three, and past that
an eighth, at most a twentieth of the three: 11.3 percent. Three items or fewer: as before.

The code replaces small getters nothing calls or points to (0x2BCD40, 544 bytes; the same bytes in both editions).
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata
from .nfl2k5_trade_slots_code import CODE, JUDGE, VA

OWNER = "nfl2k5_trade_slots"
BUILD_KEY = "trade_slots"
BUILD_CAPTION = "Trades: up to 3 players and 3 picks a side"
HELP_TEXT = (
    "In a franchise trade you propose, each side can hold three players and three draft picks at once instead of three items. "
    "The computer judges three of the items you offer in full, among them a player it needs at a position it gives up. What you add "
    "beyond them counts in full only as far as the other team also gives more than three items, and otherwise adds at most 5 "
    "percent, so a pile of small items does not buy a star. "
    "Offers and trades the computer makes itself stay at three items. Saved franchises keep their format. "
    "Needs the new player tables: the old trade page shows only three items a side. "
    "EXPERIMENTAL: not yet seen in the running game.")
LIMIT = 0x2BAA50
ADDS = (("add_pick", 0x2BBEAF), ("add_player", 0x2BBF6F))
SUMS = 0x2BAFC4                                    # mov edi, 3: between the players and the picks of the computer's sums
DEAD_SIZE = 544
RETAIL = bytes.fromhex(
    "518a404c3c647c0ec74424000000803fd944240059c30fbec8894c2400db442400d95c2400d94424"
    "00d80da0414e00d95c2400d944240059c3909090909090906a0ae8f99cf8ffc39090909090909090"
    "8b0481c39090909090909090909090900fb6801c010000c39090909090909090888195010000c390"
    "9090909090909090888196010000c3909090909090909090888199010000c3909090909090909090"
    "a14001e600c3909090909090909090908b00c3909090909090909090909090908b4004c390909090"
    "9090909090909090a11829b7008b00c3909090909090909083f8ff741785c07c138b0d1829b7003b"
    "017d098b51046bc05403c2c333c0c39083f8ff741885c07c148b0d1829b7003b41087d098b510c6b"
    "c05403c2c333c0c3a11829b70083c038c390909090909090a11829b7008b4050c390909090909090"
    "83f8ff741685c07c128b0d1829b7003b41507d078b49548d04c1c333c0c390900fb64008c1e80283"
    "e001c390909090900fb64008c1e80383e001c390909090900fb64008c1e80483e001c39090909090"
    "85c98a4808740780c908884808c380e1f7884808c3909090909090909090909085c98a4808740780"
    "c910884808c380e1ef884808c3909090909090909090909056b9a0fce5008bf0e833bcd8ff2bf746"
    "33d2f7f65e8bc203c7c3909090909090b9"
)
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class TradeSlotsError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _call(at: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - at - 5)


def sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("trade_slots", VA, RETAIL, CODE), ("sums", SUMS, b"\xbf\x03\0\0\0", _call(SUMS, JUDGE))] + [
        (name, at, _call(at, LIMIT), _call(at, VA)) for name, at in ADDS]


def status(payload: bytes) -> str:
    """retail, applied or foreign"""
    try:
        state = rdata.status(payload, sites())
        return state if state in ("retail", "applied") else "foreign"
    except _ERRORS:
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install. Idempotent."""
    state = status(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "foreign":
        raise TradeSlotsError("foreign or mixed trade slots sites")
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    if status(patched) != "applied":
        raise TradeSlotsError("trade slots postcondition failed")
    return patched, {**common, **receipt, "status": "applied",
                     "sites": [dict(label=label, va=hex(va), size=len(old)) for label, va, old, _new in sites()]}
