"""The computer's ball carrier cannot sprint without a pause (USA retail XBE). EXPERIMENTAL / UNWITNESSED.

b81 (2026-12-22): in full CPU against CPU games on the real play code about a quarter of all interceptions came back for a
touchdown (original game 46 of 202, league 2025 and 2026 44 of 714), and two of three catches of 40 or more yards ended in
the end zone (original game 24 of 34, league one of three). The computer's ball carrier taps the speed burst (command 0x16)
whenever his nearest opponent is behind him, which refreshes it without end: he runs up to ten percent faster than his Speed
for the whole play, so a man who is not in front of him never catches him.

``tools/nfl2k5_carrier_burst.S`` lets him tap only during the first part of every PERIOD_SECONDS on the play's own clock
(RETURN_SHARE, CATCH_SHARE and RUN_SHARE of it). His pursuers keep their bursts. Three separate choices:

* ``returns``: after a change of possession on a scrimmage down, an interception or a lost fumble (the team in possession
  [0xE60280] is not the one that snapped the ball [0xE60288]),
* ``catches``: on a called pass, for any ball carrier but the quarterback,
* ``runs``: on a called run, for any ball carrier but the quarterback.

Measured on 97 interceptions replayed twice with and without the limit (December playbooks, Giants and Bengals, 21 games):
touchdowns 26.8 to 13.4 percent, returns over 20 yards 35 to 25 percent (league 6 and 25), a tackle tried on 80 to 92 percent.

The quarterback, kicks, punts and every player a person controls keep the original rule.
One hook, 0x1AB944 (``call 0x2E1A70``) in 0x1AB850. A late allocator owner appended behind every other one, code only.
"""
from __future__ import annotations

import hashlib
from itertools import product
import struct

OWNER = "nfl2k5_carrier_burst"
CODE_SIZE = 144
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION_RETURNS = "Interception and fumble returns can be caught (experimental)"
HELP_RETURNS = ("EXPERIMENTAL / UNWITNESSED. After an interception or a lost fumble, the computer's ball carrier runs at "
                "his normal speed instead of sprinting all the way, so the players chasing him have a chance. A ball carrier "
                "you control keeps his sprint.")
BUILD_CAPTION_CATCHES = "Long catches can be caught from behind (experimental)"
HELP_CATCHES = ("EXPERIMENTAL / UNWITNESSED. After a catch, the computer's ball carrier can no longer sprint without a pause, so "
                "fewer long catches end in the end zone.")
BUILD_CAPTION_RUNS = "Long runs can be caught from behind (experimental)"
HELP_RUNS = ("EXPERIMENTAL / UNWITNESSED. On a running play, the computer's ball carrier can no longer sprint without a pause, so "
             "fewer long runs end in the end zone.")
PERIOD_SECONDS = 3.5
RETURN_SHARE = 0.0        # the part of every period in which he may tap
CATCH_SHARE = 1 / 3.5     # one second
RUN_SHARE = 1 / 3.5
UNLIMITED = 2.0      # a share above 1 is the original rule

HOOK_VA = 0x001AB944
NEAREST = 0x002E1A70
RETAIL_HOOK = b"\xe8" + struct.pack("<i", NEAREST - HOOK_VA - 5)
GUARDS = ((0x001AB850, 573, "edc37540741ac0376713dcc16e1138420b1b59776568cb365049504241e2d58b"),)   # who taps the burst
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class CarrierBurstError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise CarrierBurstError(message)


def code_for(code_va, *, returns=True, catches=True, runs=True):
    from . import nfl2k5_carrier_burst_code as assembly
    out = bytearray(assembly.CODE)
    for off, kind, symbol, value in assembly.RELOCATIONS:
        require(symbol == "code" and kind == 1, "Foreign carrier burst relocation")
        struct.pack_into("<I", out, off, (code_va + value + struct.unpack_from("<I", out, off)[0]) & 0xFFFFFFFF)
    for label, value in (("k_period", PERIOD_SECONDS), ("k_return", RETURN_SHARE if returns else UNLIMITED),
                         ("k_catch", CATCH_SHARE if catches else UNLIMITED), ("k_run", RUN_SHARE if runs else UNLIMITED)):
        struct.pack_into("<f", out, assembly.LABELS[label], value)
    require(len(out) <= CODE_SIZE, "Carrier burst code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0):
    return [("burst_limit", HOOK_VA, RETAIL_HOOK, b"\xe8" + struct.pack("<i", code_va - HOOK_VA - 5))]


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"], rows[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign carrier burst allocation")
    return rows[0]


def _recognize(payload):
    """("retail", None) or ("applied", (returns, catches, runs))."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    owned = allocation(payload) if any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]) else None
    raw, choice = image.read(HOOK_VA, len(RETAIL_HOOK)), None
    if raw != RETAIL_HOOK:
        require(owned and raw == sites(owned["va"])[0][3], "Foreign carrier burst site")
        code = image.read(owned["va"], CODE_SIZE)
        choice = next((c for c in product((True, False), repeat=3)
                       if any(c) and code == code_for(owned["va"], returns=c[0], catches=c[1], runs=c[2])), None)
        require(choice, "Foreign carrier burst code")
    elif owned:
        require(image.read(owned["va"], CODE_SIZE) == b"\xcc" * CODE_SIZE, "Carrier burst code without its site")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        content[HOOK_VA - va:HOOK_VA - va + len(RETAIL_HOOK)] = RETAIL_HOOK
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign carrier burst prerequisite at {va:#x}")
    return ("applied" if choice else "retail"), choice


def status(payload):
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def choices(payload):
    """(returns, catches, runs) of an image, all False when it is retail."""
    return _recognize(payload)[1] or (False, False, False)


def apply(payload, *, returns=True, catches=False, runs=False):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    wanted = (returns, catches, runs)
    require(all(type(on) is bool for on in wanted) and any(wanted), "choose returns, catches or runs")
    try:
        state, choice = _recognize(payload)
    except _ERRORS as exc:
        raise CarrierBurstError(f"foreign/mixed carrier burst input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False, returns=returns, catches=catches, runs=runs)
    if state == "applied":
        require(choice == wanted, "this image carries other carrier burst choices; build from a clean base")
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "the carrier burst limit needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, returns=returns, catches=catches, runs=runs))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"carrier burst site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == ("applied", wanted) and space.status(result) == "applied",
            "carrier burst postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va), period_seconds=PERIOD_SECONDS, shares=(RETURN_SHARE, CATCH_SHARE, RUN_SHARE),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOK_VA", "RETAIL_HOOK", "GUARDS", "BUILD_CAPTION_RETURNS", "HELP_RETURNS",
           "BUILD_CAPTION_CATCHES", "HELP_CATCHES", "BUILD_CAPTION_RUNS", "HELP_RUNS", "PERIOD_SECONDS", "RETURN_SHARE", "CATCH_SHARE", "RUN_SHARE", "code_for", "sites", "allocation",
           "status", "choices", "apply"]
