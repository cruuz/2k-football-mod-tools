"""The run lane of a play, as the CPU's play choice reads it, the side of a toss from the pistol (b81) and the men the
computer sends in motion, and two places where an offense lost five yards through no fault of its own (hf812).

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

The computer and motion. 0x2D31E0 lists the men a computer quarterback sends in motion before the snap: every man who can
go, one after the other. The books' new motion spots (nfl2k5_play_calling.with_motion) are for a person; the computer's
timing is tuned without them, and sending everybody would run out the play clock. Each formation that got its spots from us
carries a mark the game never uses: the center's spot after a motion he never makes is one centimetre off (MOTION_MARK).
The function is rewritten in its own 128 bytes: the same list as before, and an empty one in a marked formation. Formations
with motion of their own (Hail Mary, the original books of the Moments) stay exactly as they were.

Delay of game that is not the offense's fault. Both faults are in the original too; 0x158F14, run once a frame, now asks a few
lines in a function nothing calls (0x154E40) first:
* A play leaves the huddle state only when both teams report "everybody in place" (0x158C90). A defensive tackle who has to
  walk round the offensive line to a new spot (the line spread with the right stick as the huddle breaks, with a stunt called)
  can hang there for good, and the quarterback, the computer's or a person's, waited with him until the flag. With less than
  7 seconds on the play clock, the limit the game itself uses for a late defense (0x4E6D50), the defense now gets the game's
  own mark for "everybody in place" (call +0x24, bit 1), which the quarterback waits for too (0x1FFEFC). He goes on walking, and
  where he stands at the snap is his problem: offside counts.
* The screens between two plays (both teams' injured players, and others) stay up to 14 seconds, in a game of the computer
  against itself always to their end, and the play clock ran all the time. From 25 seconds that left about 11 to call a play,
  line up and snap. Between two plays the play clock now stops at 20 seconds. The game clock is not touched.

They belong to the playbooks: a build without them keeps the original bytes. No space is used.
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
# The computer's motion list (esi = the quarterback's team, [[esi+0Ch]+8] = the formation). The first part of the original,
# shorter; then "the center's second lateral spot is exactly one centimetre off: an empty list"; then the loop over the eligible men as it was.
MOTION_VA = 0x2D31E0
MOTION_RETAIL = bytes.fromhex(
    "5733c0b90c000000bf64f1c800f3abe85cf3d8ff85c05f755ee8e2e5faff85c074558bcee8b745f3ff85c0754a538bcee8bbd7ebff8bd885"
    "db743beb038d4900e8cbfcffff85c074208b0d90f1c800891c8d68f1c8008b1590f1c8008904957cf1c800ff0590f1c8008bcbe8c0d7ebff"
    "8bd885db75ca5bc39090909090909090")
MOTION_NEW = bytes.fromhex(
    "5731c06a0c59bf64f1c800f3abe85ef3d8ff85c05f7565e8e4e5faff85c0745c89f1e8b945f3ff85c075518b460c8b4008668b4848662b48"
    "466649743f5389f1e8abd7ebff89c385db7430e8c0fcffff85c0741a8b0d90f1c800891c8d68f1c80089048d7cf1c800ff0590f1c80089d9"
    "e8bbd7ebff89c385db75d05bc3909090")
MOTION_MARK_SLOT, MOTION_MARK_CM = 3, 1      # the center; his spot after motion to the right, off by this much
LANE_SITES = (("run lane of a play", VA, RETAIL, NEW),)
TOSS_SITES = (("side of a toss from the pistol", TOSS_VA, TOSS_RETAIL, TOSS_NEW),)
MOTION_SITES = (("the computer's men in motion", MOTION_VA, MOTION_RETAIL, MOTION_NEW),)
# eax = the play's state, ecx = the play clock; only while it runs (+0x18, bits 1 and 2: stopped). State 18 (after the play): not
# below 20.0. State 12 (huddle) below 7.0, not on a kickoff: the defense's call gets bit 1. Then, in state 12 only, the game's own
# 0x158C90. Whole numbers compare like the floats: a clock is never below zero for long, and then it reads as "below".
DELAY_VA = 0x154E40
DELAY_RETAIL = bytes.fromhex(
    "8b510433c085d2746b8b4a4885c974178b4a3485c9740e8b514885d274078b493485c975f28bd185d27449eb038d49008b4a208b89100300"
    "008b0981f920371500741081f9802b1500740881f9102b15007501408b4a3485c97413eb038d49008b514885d274078b493485c975f285c9"
    "8bd175bcc39090909090909090909090")
DELAY_NEW = bytes.fromhex(
    "a1b802e6008b0d9402e60083f8127517f641180675108179100000a0417d07c741100000a041c383f80c75fa833db402e60002741bf64118"
    "0675158179100000e0407d0ca18402e6008b400c80482402e9fb3d0000").ljust(128, b"\x90")
DELAY_HOOK_VA = 0x158F14                     # cmp [state], 12; jne +5; call 0x158C90
DELAY_HOOK_RETAIL = bytes.fromhex("833db802e6000c7505e86efdffff")
DELAY_HOOK_NEW = bytes.fromhex("e827bfffff909090909090909090")
DELAY_SITES = (("play clock between plays and a late defender", DELAY_VA, DELAY_RETAIL, DELAY_NEW),
               ("play clock between plays and a late defender, call", DELAY_HOOK_VA, DELAY_HOOK_RETAIL, DELAY_HOOK_NEW))
SITES = LANE_SITES + TOSS_SITES + MOTION_SITES + DELAY_SITES


def lane_status(payload: bytes) -> str:
    """The run lane function alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, LANE_SITES)


def toss_status(payload: bytes) -> str:
    """The side of a pistol toss alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, TOSS_SITES)


def motion_status(payload: bytes) -> str:
    """The computer's motion list alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, MOTION_SITES)


def delay_status(payload: bytes) -> str:
    """The two delay of game repairs alone: 'retail', 'applied' or 'foreign'."""
    return sites_writer.status(payload, DELAY_SITES)


def status(payload: bytes) -> str:
    """'retail', 'applied' (everything), 'older' (a build from before the toss, the motion list or the delay repairs) or 'foreign'."""
    found = lane_status(payload), toss_status(payload), motion_status(payload), delay_status(payload)
    done = found.count("applied")
    if found != ("applied",) * done + ("retail",) * (len(found) - done):        # each part came after the ones before it
        return "foreign"
    return "retail" if not done else "applied" if done == len(found) else "older"


def apply(payload: bytes) -> tuple[bytes, dict]:
    """Install everything. Idempotent; an older build gets what it lacks; refuses foreign bytes."""
    for what, state in ((f"The run lane function at {VA:#x}", lane_status), (f"The computer's motion list at {MOTION_VA:#x}", motion_status),
                        (f"The place of the delay repairs at {DELAY_VA:#x} or {DELAY_HOOK_VA:#x}", delay_status)):
        if state(payload) == "foreign":
            raise ValueError(f"{what} has unrecognized bytes")
    if status(payload) == "foreign":
        raise ValueError(f"The choice of the exchange at {TOSS_VA:#x} has unrecognized bytes")
    missing = tuple(s for s in SITES if sites_writer.status(payload, (s,)) == "retail")
    result, receipt = sites_writer.apply(payload, missing or SITES, OWNER)
    return result, {"owner": OWNER, "already_applied": result == payload, "runtime_witnessed": False, **receipt}


def reservations(payload: bytes) -> list[dict]:
    """The live spans this owner writes (for overlap checks)."""
    return [dict(owner=OWNER, start=hex(va), end=hex(va + len(new)), size=len(new),
                 basis="pinned live function rewritten in place; not a cave") for _name, va, _old, new in SITES]


__all__ = ["OWNER", "VA", "RETAIL", "NEW", "TOSS_VA", "TOSS_RETAIL", "TOSS_NEW", "MOTION_VA", "MOTION_RETAIL", "MOTION_NEW",
           "MOTION_MARK_SLOT", "MOTION_MARK_CM", "DELAY_VA", "DELAY_RETAIL", "DELAY_NEW", "DELAY_HOOK_VA", "DELAY_HOOK_RETAIL",
           "DELAY_HOOK_NEW", "SITES", "lane_status", "toss_status", "motion_status", "delay_status", "status", "apply", "reservations"]
