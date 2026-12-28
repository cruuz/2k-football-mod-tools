"""The run lane of a play, as the CPU's play choice reads it, and the side of a toss from the pistol (b81).

The run lane: PROVED OFFLINE (native replay), UNWITNESSED in game. The toss: seen in the running game, 2026-12-28.

The game stores no category for a run. 0x281300 works the lane out (left outside, left inside, middle, right inside,
right outside) from the meeting point of the back and the quarterback alone. Its two callers:

* 0x281602 in 0x2815F0, the weight of a run play when the CPU picks a play: the lane chooses which of the coach's five
  run lane shares (0xC5D4C0) the play is weighed with;
* 0x281CE4 in 0x281C90, the count of the runs a team has called, five counters by lane from +0x7C.

The SOFTDRINK playbooks give runs around the end a meeting point 0.8 to 2.5 yards from the center, because the handoff
is missed further out. The unchanged function takes them for inside runs, so the CPU calls more runs outside than its
coach does. The function is rewritten in its own 96 bytes with one more rule, the one the call lists are compiled with
(nfl2k5_vip.outside_aim): a meeting point of holes 3 to 6 followed by a path to a point 15 feet or more to a side (path
mode 0) is that side's outside lane. The meeting point itself, the plays and the runner are untouched.

A toss from the pistol. The quarterback and the back play the exchange as one ready-made animation, chosen at the line in
0x1D4FC0. Under center the hole of the run decides which one. Out of the shotgun the original never looks at the hole: the
back's place in the formation decides (0x1D4220 answers 17 or 19 for a back left of the quarterback, 18 or 20 otherwise),
because every shotgun back of 2004 stands beside the quarterback and is tossed to on his own side. A pistol back stands
right behind him, "not left", and got the pitch to the right on every toss, drawn left or not, flipped or not, called by a
person or by the computer; then he cut back to his own path.
Now a toss (exchange kind 1) to a back less than 15.24 cm (0x50A050, the width the game uses elsewhere for "in the
middle") to a side takes the side of the run's hole, which the caller has already worked out for the flipped play too
(0x1D40A0). The last part of 0x1D4220 is rewritten in its own bytes; the four ways out become one. Every other exchange,
every back beside the quarterback and everything under center answer as before.

Both belong to the playbooks: a build without them keeps the original bytes. No space is used.
"""
from __future__ import annotations

from . import nfl2k5_rdata_sites as sites_writer
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_run_lane"
VA = 0x281300
RETAIL = bytes.fromhex(
    "515356578bfa8bf1bb02000000e8ce7af2ff8d4cc6088d44240c506a006a00ba16000000e8d778f2ff83f8ff74218b4c240c578bd3e8665c"
    "030051d91c24e88df3ffff8b048580c951005f5e5b59c35f5e8bc35b59c390909090909090909090")
# push esi, edx, ecx; the carrier's node 0x16 as the original finds it (none: middle). al = hole * 16 + 16: bit 6 is
# set for holes 3..6 only. Then op 0x15 in mode 0 with |dx| >= 15 ft -> hole 1 (right) or 8 (left). The original
# table by hole, and 4 - lane for a flipped play (bit 1 of edx).
NEW = bytes.fromhex(
    "5652518bf1e8d67af2ff8d4cc608546a006a006a165ae8e578f2ff59406a025874328a41070410a840741f807908157519f6410dc075138a"
    "510f80ea7280fa1d7208b02084d27902b090c0e8048b04857cc951005af6c20274042c04f6d85ec3")
# mov ecx, [ebp+7Ch] is the caller's pointer to "this is a toss" ([esp+68h] of 0x1D4FC0, its only caller), [esp] its EDI: 1 for
# holes 5..8, 0 for 1..4. st0 = the back's side in the offense's own frame, edx = 17 (one man in the backfield) or 19 (two).
TOSS_VA = 0x1D440C
TOSS_RETAIL = bytes.fromhex(
    "85c0752dd9442420d81d80414e00dfe0f6c441750eb8110000005f5e5b8be55dc20c00b8120000005f5e5b8be55dc20c0085f67506d94424"
    "30ebcd8b4d0c8d542450e85dfcfaffd9442450d8642440d95c2430e87cf6ffffd95c241cd944241cd84c2430d95c2430d9442430d81d8041"
    "4e00dfe0f6c441750eb8130000005f5e5b8be55dc20c00b8140000005f5e5b8be55dc20c00")
TOSS_NEW = bytes.fromhex(
    "85c0750bd9442420ba11000000eb3885f67506d9442430ebef8b4d0c8d542450e87ffcfaffd9442450d8642440d95c2430e89ef6ffffd84c"
    "2430d95c2430d9442430ba130000008b4d7c8339007418d9c0d9e1d81d50a05000dfe0f6c4057a07ddd8031424eb0ed81d80414e00dfe0f6"
    "c44174014289d05f5e5b89ec5dc20c00909090909090909090909090909090909090909090")
LANE_SITES = (("run lane of a play", VA, RETAIL, NEW),)
TOSS_SITES = (("side of a toss from the pistol", TOSS_VA, TOSS_RETAIL, TOSS_NEW),)
SITES = LANE_SITES + TOSS_SITES


def lane_status(payload: bytes) -> str:
    """The run lane function alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, LANE_SITES)


def toss_status(payload: bytes) -> str:
    """The side of a pistol toss alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, TOSS_SITES)


def status(payload: bytes) -> str:
    """'retail', 'applied' (both), 'older' (a build from before the toss: only the lane) or 'foreign'."""
    found = lane_status(payload), toss_status(payload)
    return {("retail", "retail"): "retail", ("applied", "applied"): "applied", ("applied", "retail"): "older"}.get(found, "foreign")


def apply(payload: bytes) -> tuple[bytes, dict]:
    """Install both. Idempotent; a build that has only the lane gets the toss; refuses foreign bytes."""
    if lane_status(payload) == "foreign":
        raise ValueError(f"The run lane function at {VA:#x} has unrecognized bytes")
    if status(payload) == "foreign":
        raise ValueError(f"The choice of the exchange at {TOSS_VA:#x} has unrecognized bytes")
    missing = tuple(s for s in SITES if sites_writer.status(payload, (s,)) == "retail")
    result, receipt = sites_writer.apply(payload, missing or SITES, OWNER)
    return result, {"owner": OWNER, "already_applied": result == payload, "runtime_witnessed": False, **receipt}


def reservations(payload: bytes) -> list[dict]:
    """The live spans this owner writes (for overlap checks)."""
    return [dict(owner=OWNER, start=hex(va), end=hex(va + len(new)), size=len(new),
                 basis="pinned live function rewritten in place; not a cave") for _name, va, _old, new in SITES]


__all__ = ["OWNER", "VA", "RETAIL", "NEW", "TOSS_VA", "TOSS_RETAIL", "TOSS_NEW", "SITES", "lane_status", "toss_status", "status", "apply",
           "reservations"]
