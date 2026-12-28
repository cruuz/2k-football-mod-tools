"""b81: what a man is worth in a trade. EXPERIMENTAL, in place, no memory, both editions.

The franchise economy's value (0x2BD440) is the market price of a man's rank at his position plus what his contract is worth
over its remaining years. The trade code (0x2BAE90) adds up the two sides with it, so a tackle rated 80 could outweigh a
linebacker rated 93, and a star with a big contract could count almost nothing: with the ratings of 2026-12-22 the computer
gave Trent Williams (100) for a receiver rated 75, and Derwin James (93) for a tackle rated 80. The original game accepted
0 of 848 offers of one solid starter for a star.

``trade_value`` (tools/nfl2k5_trade_value/runtime.c) keeps that value but sets a frame around it from rating and age: past
0.86 or 1.25 of the median price at his rating only an eighth of the rest counts, so price and contract decide between
similar men, never take more than a quarter of a man's worth, and equal men still differ. The three calls that add up a trade
go there; signings, cuts, renewals and the salary cap keep the economy's own value. Kickers, punters and fullbacks keep it too:
by rating alone a fullback rated 91 at 36 years counted 3,688 instead of 759 and bought a starting edge rusher.

The trading block (b82): what a computer club offers for a man the person put up is looked for on the same scale, a little below
his worth, so it does not refuse its own offer when the person accepts it (it did in most cases; the original's search uses
the bare market price). Blocks of computer clubs are as before.

The code replaces a routine nothing calls or points to (0x2B7BB0, 480 bytes; the same bytes in both editions).
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_trade_value_code import ASKED_MAN, ASKED_PICK, CODE, OFFERED_MAN, VA

OWNER = "nfl2k5_trade_value"
BUILD_KEY = "trade_value"
VALUE = 0x2BD440
VALUE_HEADS = {bytes.fromhex("83ec0856578bfa33"): "original", bytes.fromhex("5531c089e5575653"): "economy"}
# offered men; asked men (0x2BACC0 and its three callers); the total the trade news and the club's needs read
CALLS = (("asked", 0x2BACCE), ("offered", 0x2BAF23), ("total", 0x2BB22B))
# a computer club's offer for something on the person's trading block: its worth, and each man the club could give (0x2BB7F0)
BLOCK = (("block_man", 0x2BBB83, 0x2BACC0, ASKED_MAN), ("block_pick", 0x2BBBC6, 0x2BAB20, ASKED_PICK),
         ("block_offer", 0x2BB856, VALUE, OFFERED_MAN))
DEAD_SIZE = 480
RETAIL = bytes.fromhex(
    "83ec0883f801751a66f74628e0037412ba100000008bcee8e466e8ffd95c2400eb08c74424000000"
    "803f0fbe46468944240451db442408d95c2408d9442408d84c2404d91c24e805f7ffff83c408c390"
    "83ec0883f801751a66f74628e0037412ba110000008bcee89466e8ffd95c2400eb08c74424000000"
    "803f0fbe46408944240451db442408d95c2408d9442408d84c2404d91c24e8b5f6ffff83c408c390"
    "83ec0883f801751a66f74628e0037412ba120000008bcee84466e8ffd95c2400eb08c74424000000"
    "803f0fbe46488944240451db442408d95c2408d9442408d84c2404d91c24e865f6ffff83c408c390"
    "83ec0883f801751a66f74628e0037412ba130000008bcee8f465e8ffd95c2400eb08c74424000000"
    "803f0fbe46498944240451db442408d95c2408d9442408d84c2404d91c24e815f6ffff83c408c390"
    "83ec0883f801751a66f74628e0037412ba140000008bcee8a465e8ffd95c2400eb08c74424000000"
    "803f0fbe463e8944240451db442408d95c2408d9442408d84c2404d91c24e8c5f5ffff83c408"
)
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class TradeValueError(ValueError):
    """Unsupported executable, or a foreign or mixed installation."""


def _call(at: int, target: int) -> bytes:
    return b"\xe8" + struct.pack("<i", target - at - 5)


def sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("trade_value", VA, RETAIL, CODE)] + [(name, at, _call(at, VALUE), _call(at, VA)) for name, at in CALLS] + [
        (name, at, _call(at, old), _call(at, new)) for name, at, old, new in BLOCK]


def _recognize(payload: bytes) -> str:
    state = rdata.status(payload, sites())
    kind = VALUE_HEADS.get(XbeImage(payload).read(VALUE, 8))
    if state not in ("retail", "applied") or kind is None or (kind == "original" and state == "applied"):
        raise TradeValueError("foreign or mixed trade value sites")
    return "not_needed" if kind == "original" else state


def has_economy(payload: bytes) -> bool:
    """The franchise economy is in this executable. Without it the original values are in place and nothing is to be done."""
    try:
        return VALUE_HEADS.get(XbeImage(payload).read(VALUE, 8)) == "economy"
    except _ERRORS:
        return False


def status(payload: bytes) -> str:
    """retail, applied, not_needed (no franchise economy: the original values are in place) or foreign"""
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install over the franchise economy. Idempotent."""
    state = _recognize(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state != "retail":
        return payload, dict(common, status="already_applied" if state == "applied" else state, changed_bytes=0)
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    if status(patched) != "applied":
        raise TradeValueError("trade value postcondition failed")
    return patched, {**common, **receipt, "status": "applied",
                     "sites": [dict(label=label, va=hex(va), size=len(old)) for label, va, old, _new in sites()]}
