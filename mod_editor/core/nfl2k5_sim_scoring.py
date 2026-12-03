"""Simulated-game scoring: field goals, fourth downs, red-zone completions, goal-line play calls, long breakaways and
long runs (revision 3; in place, plus eight proven-unreferenced retail functions used as code windows).

Revision 3 adds one byte: the postgame walker's defensive-touchdown credit (``0x1EC019``, ``jne`` -> ``ja``) counts a
scoring return on a drive the game left unclassed (class 0) as it counts a class 1 drive, which is what the simulated
scoring return's drive reads.  Revision 2 credits nothing there, so the strict totals read one touchdown short (47002
2027 week 11 club 29, 47004 2032 week 14 club 30).  An image carrying the revision 2 list still reads as an applied
older install (``installed`` answers ``revision`` 2).

Part of the 128 MiB franchise simulator option ``sim_qb_injuries`` (Realistic and Custom install it, Retail restores
the original bytes; see ``nfl2k5_sim_qb_injuries._edits``).  Every site is inside the native scheduled simulator (or a
retail function nothing references), so it acts on every game the console simulates instead of playing it (franchise
weeks, Gamecast, other season simulations).  Played-game physics, saves, rosters and allocations are untouched.

Revision 1 (beta 81 scoring slice, unchanged here):

**Field-goal chance (``0x109B5A..0x109BED``, 148 bytes, same length).**  The scheduled kick handler (dispatch entry 6,
``0x109A00``) keeps kick yards ``y = line-to-goal + 17`` at ``[esp+0x10]`` and the rating-adjusted distance
``adj = y + 50 x (defence composite - kicker rating)`` at ``[esp+0x28]``.  Stock: base 0.95 under 30 yards, 0.90 under
40, 0.85 under 50, 0.75 from 50; ``p = base + 0.375 - 0.015 x adj``, capped at 0.98.  The rewrite keeps the
credited-distance write into the kick record, the stock base under 40, base 0.85 from 40 (no ten-point drop at 50),
the stock arithmetic and constants in the stock order (so an extra point's chance is bit-identical), and for a field
goal adds ``GAIN_PER_YARD x y``, less ``TAIL_PER_YARD`` per yard past ``TAIL_START``.  This is the beta 81 E16 trial
curve (native mean chance 97.9, 92.8, 79.6, 72.0, 64.2, 48.0 and 30.4% under 30, 30s, 40s, 50-54, 55-59, 60-64 and 65+;
NFL 98.0, 93.4, 79.8, 73.4, 62.7, 47.2, 33.3).

**Long attempts (``0x106EC8..0x106F1F``, 88 bytes, 37 used).**  On fourth down in quarters 1 to 3, or leading in the 4th,
the play selector ``0x106A30`` kicks when a draw uniform between ``RAMP_LOW`` and ``RAMP_HIGH`` is beyond the line to
goal: always inside 36 yards to goal, never beyond 41.5, linearly in between.

Revision 2 (beta 81 scoring2: fourth downs, red zone, score spread, last-play stat credit):

**Fourth-down decisions (``0x106D73``, 8 bytes, plus code windows).**  The retail selector never goes for it on fourth
down in quarters 1 to 3 or when leading, and in the fourth quarter only in its hurry-up mode or inside the last 2:15
(0.14 attempts a club-game against the NFL's 1.62 in 2025).  Every regulation fourth down now first draws a go-for-it
decision: ``p = 1 - (1 - min(1, m x base)) x (1 - d)``, with ``base`` the NFL 2025 quarter 1-3 go rate by distance (1, 2,
3, 4-5, 6-9, 10+) and field zone (1-9, 10-29, 30-39, 40-49, 50-59, 60-79, 80-99 yards to goal) and ``(m, d)`` by game
state (quarters 1-3 leading by 9+, within 8, trailing by 9+; fourth quarter before the last five minutes leading, tied
or trailing by up to 8, trailing by 9+; the last five minutes leading, tied, trailing), fitted so simulated attempts a
club-game match the NFL's by game state.  Overtime uses the last-five-minutes states, except that a club trailing in
overtime always goes for it (SC5c): both clubs have had the ball by then, so its punt ends the game, and the retail
overtime branch punted there, ending the game on a punt the native merge never credited (#47e root 76003 2027 week 10).  A go is a run with the NFL's fourth-down run share for its distance
(0.76 at 4th and 1) and otherwise a pass, through the selector's own play-call tail ``0x106FC9`` (which counts the
fourth-down attempt).  Without a go the retail decision runs unchanged (its late-game and overtime branches included).

**Red-zone completions and long breakaways (``0x109446..0x10949E``, 89 bytes, same layout as revision 1).**  The block
first calls a gate: a completion snapped inside the 20 goes to the simulated outcomes page's red-zone model
(``nfl2k5_sim_outcomes`` revision 4, ``OUTCOMES_RZ``), which scores it with the NFL 2025 touchdown rate per completion
for its distance band (1-5, 6-10, 11-20) and otherwise sets a non-scoring gain; the gate answers 0 (the block goes on)
outside the 20 or when the page is not at revision 4.  This replaced, by the coordinator's ruling of Mon 11/30, both the
pilot-c1 ``RED_ZONE_CHANCE`` (0.18 for short 11-20 catches) and season realism's flat 0.64 on every red-zone completion
(retired there, ``RZ_PASS_SCALE`` 1.0): the flat scale had simulated clubs snapping 20-40% more plays inside the 20 than
NFL clubs, and the extra goal-line snaps made about 0.1 rushing touchdowns a club-game too many.  A red-zone touchdown
is committed as line to goal + 20 (the commit credits the distance to goal).  Breakaways from beyond
``BREAKAWAY_STOP_BEYOND`` yards (default 48, was 68) end at ``REVISION_2_STOP_AT`` (the 15, a constant in the code
windows; revision 1: the 10) instead of scoring: 45% of simulated passing touchdowns came from 41+ yards out (NFL 9%).  The long field-goal ramp moves to 38.5-43.5 yards to goal
(``RAMP2_LOW``, ``RAMP2_HIGH``: the NFL 2025 field-goal share of fourth-down kicks, one yard on for the simulator's
fourth downs that reach it only in quarters 1-3 or leading).

**Goal-line play calls (``0x106F81`` and ``0x106F8D``, two 4-byte operands).**  The selector added 30 to its run draw
inside the 2 (and beyond the own 10) and 10 inside the 5; simulated play calls inside the 2 were 7.6% passes (NFL 25%)
and from the 2 to the 5 30% (NFL 47%).  The two adds now read ``GOAL_LINE_ONE`` and ``GOAL_LINE_FIVE``.

**Last-play stat credit (``0x10617B``, 5 bytes).**  The update of a play record from the side's entry (0x102F00) now runs
only when the record is of the entry's type: when a game ended on a field goal or punt the entry still described the
previous run, and its yards correction overwrote the kick's distance (a field goal credited to another distance band) or
its fields.

**Postgame stat walkers never stop early (SC5c; five 4-byte jump targets in the merge).**  The postgame merge's stat
walkers (punts ``0x1EB7E0``, punt returns ``0x1EC1E0``, kickoff returns ``0x1EC390``, receiving ``0x1ED470``, rushing
``0x1ED7B0``) step over the other club's drives by jumping to that drive's end (``0xBBDD0``: the next drive's first record)
and stopped for good when that end was not past the record being read.  A drive whose end does not pass its own record
(a kick record tagged with a drive the next drive starts on: the retail onside-kick recovery, revision 2 of the
simulated outcomes retags it at the source) therefore dropped every later play of the club being merged from its
players' stats, though the scoreboard had them: the uncredited game-ending punts in the strict totals (#47e: root 76003
2027 week 10, an onside kick at record 158 and the club's last punt at 181; the replay on its own executable credits it
with this change and nothing else).  Each walker now goes on with the next record instead (the walker's own loop step);
on a consistent drive table the jump is never taken, so every other stat is unchanged.  Passing (``0x1ED0C0``) re-reads
such a record and was not affected.

**Club strength (KN2: score spread).**  A run (snapped beyond the 5) or completion that ends short of the goal line gains
``1 + MATCHUP_SCALE x (offense overall - defense overall)`` times its yards, the overall being the simulator's own per-game
composite of the side (``+0xAC``: pass protection, run blocking and the three defensive units, 0..1).  The simulator
spread club strength too little: implied true-strength SD 3.3 points (NFL 2021-25 about 5.2), 2 clubs a season with 4 or
fewer wins (NFL 4.6), 11% of games decided by 21 or more (NFL 17%).

**Long runs (``0x107CBF..0x107CFD``, 63 bytes).**  A scrimmage run snapped beyond the 5 with a positive gain short of the
goal line breaks free with chance ``RUN_BREAK_CHANCE`` and gains an extra ``-RUN_BREAK_MEAN x ln(1 - u)`` yards (it scores
if that reaches the goal line).  The simulator had almost no long runs: 3.83 yards a carry (NFL 4.53) and 88% of
rushing touchdowns from inside the 5 (NFL 59%).  The clock runoff that follows is the retail one, written compactly.
"""
from __future__ import annotations

import struct
from typing import Mapping

from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_sim_scoring"
REVISION = 3
REVISION_1_STOP_DEFAULT = 68.0     # what a revision 1 install wrote unless the recipe chose another stop

ACCURACY_VA = 0x00109B5A
ACCURACY_SIZE = 0x94
RETAIL_ACCURACY = bytes.fromhex(
    "d94424108b7e0cd81d3c694e00c1e00e33c72500c03f008bcf33c8dfe0894e0cf6c4057a0ac74424143333733feb34d9442410"
    "d81d847f4e00dfe0f6c4057a0ac74424146666663feb19d9442410d81da4724e00dfe0f6c4057a08c74424149a99593fd94424"
    "28d80ddc6b4f00d825b06b4f00d86c2414d95c2414d905ac0f4f00d85c2414dfe0f6c4057a08c744241448e17a3f")
RAMP_VA = 0x00106EC8
RAMP_SIZE = 0x58
RETAIL_RAMP = bytes.fromhex(
    "d9050072a90051dcc0d825a4724e00d91c24e821a0ffff8bc883f9017d05b901000000d9050072a900d81d84264f00dfe0f6c4"
    "417b22d9050072a900d81d007f4e00dfe0f6c4057a9c8bd10fafd152e8d4b0ffff85c0748d")

# Native addresses the rewrites use (all checked as retail by the tests).
FN_UNIFORM_BETWEEN = 0x00101960    # stdcall(float lo, float hi) -> st0 = lo + u * (hi - lo), u from 0xE5FCA0
LINE_TO_GOAL = 0x00A97200
PAT_FLAG = 0x00A971C0
PUNT_VA = 0x00106EAD               # returns 9
FIELD_GOAL_VA = 0x00106F20         # returns 6
STOCK_SLOPE = 0x004F6BDC           # 0.015
STOCK_OFFSET = 0x004F6BB0          # 0.375

# Starting parameters (scoring/DESIGN.md section 5).
BASES = (0.95, 0.90, 0.85)         # under 30, 30-39, from 40
GAIN_PER_YARD = 0.00475
TAIL_START = 55.0
TAIL_PER_YARD = 0.0225
CAP = 0.98
RAMP_LOW = 36.0
RAMP_HIGH = 41.5
# (d) Breakaway receiver roll (``0x109446..0x10949E``, 89 bytes).  Today every successful roll turns a completion into a
# touchdown from wherever it was caught (about 1.4 a club-game, 78% of simulated passing TDs, two thirds from 40+ yards
# out; NFL: 12% of passing TDs from 40+).  A promoted breakaway that starts beyond ``BREAKAWAY_STOP_BEYOND`` yards to
# goal now ends at the ``BREAKAWAY_STOP_AT`` (the drive goes on from there); nearer ones still score.  Calibrated so the
# extra field-goal points of the kicking change are offset and the touchdown mix moves toward the NFL.
BREAKAWAY_VA = 0x00109446
BREAKAWAY_SIZE = 0x59
RETAIL_BREAKAWAY = bytes.fromhex(
    "d9442418d81d80414e00dfe0f6c4417548d9442410d8250072a900d81d406d4e00dfe0f6c4057a316a0aba010000008bcee804d6"
    "1300d80d5c6d4e0051d91c24e8a58bffff85c07410d9050072a900d8059c414e00d95c2410")
BREAKAWAY_STOP_BEYOND = 48.0      # revision 2 (scoring2, SC1): 68 -> 48; 68 since the combined calibration 2026-11-21, 72 before
FN_RATING = 0x00246A80             # thiscall(ecx=player, edx=1, [esp]=category) -> st0
FN_CHANCE = 0x00102030             # stdcall(float p) -> eax = draw below p
BREAKAWAY_SCALE = 0x004E6D5C       # 0.10
ONE = 0x004E419C                   # 1.0
# Where a stopped breakaway ends (yards to goal): retail read-only floats, checked by the tests.
STOP_AT = {1.0: 0x004E419C, 2.0: 0x004E6084, 5.0: 0x004E63A8, 10.0: 0x004E41A8, 20.0: 0x004E6970}
BREAKAWAY_STOP_AT = 10.0


# ------------------------------------------------------------------------------------------------- revision 2 (scoring2)
# Simulator state (scheduled simulator globals; the selector and the play routines read them).
TO_GO = 0x00A971FC
CLOCK = 0x00A971F8                 # fraction of the quarter left (1.0 at the start)
OFFENSE = 0x00A9719C
MATCH_RNG = 0x00E5FCA0
FN_UNIFORM = 0x00048B90            # thiscall(ecx = generator) -> st0 = u in [0, 1)
TWENTY = 0x004E6970                # 20.0 (retail read-only float)

# Fourth down: the selector's fourth-down branch starts `cmp ebp, ebx ; jl 0x106EC8` (quarters 1 to 3 go to the ramp).
FOURTH_VA = 0x00106D73
RETAIL_FOURTH = bytes.fromhex("3beb0f8c4d010000")
FOURTH_RESUME = 0x00106D7B         # retail `mov edi, [esp+0x18]` (score difference), the rest of the decision
GO_PLAY = 0x00106FC9               # the selector's play-call tail: fourth-down attempt counter, then run (draw > T) or pass

# Goal-line play calls: the run-draw adds of the selector's regular call (`fadd dword [imm32]` operands).
GOAL_LINE_FIVE_VA = 0x00106F81     # 2 <= line to goal < 5: +10.0 (0x4E41A8)
GOAL_LINE_ONE_VA = 0x00106F8D      # line to goal < 2 or > 90: +30.0 (0x4E693C)
RETAIL_GOAL_LINE_FIVE = struct.pack("<I", 0x004E41A8)
RETAIL_GOAL_LINE_ONE = struct.pack("<I", 0x004E693C)

# Long runs: the run routine's clock runoff block before the season realism owner's run site (0x107CFE).
RUN_VA = 0x00107CBF
RUN_SIZE = 0x3F
RETAIL_RUN = bytes.fromhex(
    "392dc071a900c705b871a90002000000742dd9442410d81d80414e00dfe0f6c441751cd9050472a900d84c2410d80da0414e00d82df871a900"
    "d91df871a900")
RUN_DONE = 0x00107CFE

# Stat credit of the game's last play (SC5b, SC5c): after a play the simulator's per-side entry (side summary + 0x100: type,
# player, yards, record index) is folded back into its play record by 0x102F00, called only from 0x10617B. When a game
# ends on a field goal or a punt, the entry still holds the previous play's type (a run) but the new record's index, so a
# run-yards correction is written into the kick's distance bits: a 22-yard walk-off was credited as 33 (the club's earlier
# field goal) in the native distance bands. The call now runs only when the record is of the entry's type.
GUARD_VA = 0x0010617B
RETAIL_GUARD = bytes.fromhex("e880cdffff")
FN_RECORD_UPDATE = 0x00102F00

# SC5c (coordinator ruling Mon 11/30 10:50: fix it in the merge): each postgame stat walker's `jle` (0f 8e rel32) after
# `call 0xBBDD0 ; cmp eax, <the record>`: (its address, its retail target (the walker's exit), the walker's loop step).
# Revision 2 retargets the rel32 (at address + 2) to the loop step: the next record instead of the end of the walk.
WALKER_STOPS = (("punts", 0x001EB87B, 0x001EB96D, 0x001EB960),
                ("punt returns", 0x001EC281, 0x001EC36D, 0x001EC360),
                ("kickoff returns", 0x001EC42B, 0x001EC50E, 0x001EC501),
                ("receiving", 0x001ED51B, 0x001ED785, 0x001ED774),
                ("rushing", 0x001ED84B, 0x001ED978, 0x001ED967))


def _walker_operand(jle_va: int, target: int) -> bytes:
    return struct.pack("<i", target - (jle_va + 6))


# b81 scoring2 (defects A and B): the postgame walker that counts a defensive touchdown (0x1EBFE6..0x1EC024, the shared
# per-record stat accumulator) credits a record's scoring bit (0x1EBFFB) only when its drive's class reads 1 or 6
# (0x1EC00A: `cmp eax,6 / je credit`; 0x1EC011..0x1EC019: `call 0xBCCD0 / cmp eax,1 / jne skip`).  A drive the game never
# classed (class 0) therefore credits nothing at all: the simulated scoring return runs on such a drive (its drive word at
# 0xE57474 + 4*drive keeps class 0, where a retail scoring drive reads 1), so the returning player's defensive touchdown
# was never credited and the strict totals read one touchdown short (47002 2027 week 11 club 29, 47004 2032 week 14
# club 30).  ``jne`` -> ``ja``: a class 0 drive credits like a class 1 drive, classes 2 to 5 and 7 still skip, 6 still
# credits.  Retail cannot reach the new case: no retail drive is class 0 AND holds a record with bit 28 set (checked over
# the kept week-11 image and the 10-season panel's play logs), so every other credit is unchanged.
UNCLASSED_TD_VA = 0x001EC019      # the `jne` of `cmp eax,1` (0x1EC016: 83 f8 01), operand 09 -> 0x1EC024
RETAIL_UNCLASSED_TD = b"\x75"      # jne 0x1EC024: a class 0 drive skips the credit
ENABLED_UNCLASSED_TD = b"\x77"     # ja  0x1EC024: only classes above 1 skip it
PLAY_LOG_HEAD = 0x00A97210

# Code windows: proven-unreferenced retail functions (tools/sim_scoring/dead_code.py), claimed in coord/PAGES_AND_SEEDS.
WINDOWS = {  # start: (size, sha256 of the retail bytes)
    0x3D9E00: (91, "4758db48d789acb9005667dc6767b85cc2a3904679344aa54fbfc80e62438786"),
    0x28A9B0: (88, "43a8193a0772b021f1e16c1b186164dbb1ccfacf268c292091a67d654eef4c9a"),
    0x30D100: (88, "4e99ef036518c539fd632a2024000b1cb77977fee8690e8fe5faa32aac824c62"),
    0x3D4620: (88, "a4f36aa9bf3d047b9fc11a1c781ab967839fdbd537e036a5aaa13f104ea9b860"),
    0x132E50: (86, "94be30a9f00a55d349ec9e03b52386360ad838223a59a7c3317604c777235b4b"),
    0x28CBD0: (86, "b15fe821a43987b2962adda58d8755a1b08f63f8f39ba857997b627b51ea373b"),
    0x2DFA80: (86, "9131556ab5cef144df2f70946b7fa5e6d1bb54e94f3bb148c7b5515c40d5f589"),
    0x309E20: (85, "fbf1db5def734dbd899d616ff730ae8267a15bfcd196d915a232687fcef0b54e"),
}

WINDOW_RETAIL = {  # the windows' retail bytes (pinned by WINDOWS' digests), so Retail restores them byte for byte
    0x3D9E00: bytes.fromhex(
        "8b4c240883f9107c3e8b44240433d28a308a50016681fa0080752c33d28a70028a500383c20481f9008000007c1956578d7402fab9030000"
        "00bf902fa60033c066f3a75f5e740333c0c38b44240c85c07403668910b801000000c3"),
    0x28A9B0: bytes.fromhex(
        "e93bfbffff909090909090909090909083ec10d940048b08d95c2404d94008894c2400d95c2408d9400cd95c240cd9442400d84c2400d944"
        "2404d84c2404dec1d9442408d84c2408dec1d944240cd84c240cdec183c410c3"),
    0x30D100: bytes.fromhex(
        "e93bfeffff909090909090909090909083ec10d940048b08d95c2404d94008894c2400d95c2408d9400cd95c240cd9442400d84c2400d944"
        "2404d84c2404dec1d9442408d84c2408dec1d944240cd84c240cdec183c410c3"),
    0x3D4620: bytes.fromhex(
        "568b74240885f67512687828a600e8bd8d000083c40483c8ff5ec38a46013c017c323c037f2e8b460450e8011d000083c40483e800741048"
        "751a8b4e0c5e894c2404e989e9ffff8b56045e89542404e9bc1c000033c05ec3"),
    0x132E50: bytes.fromhex(
        "d9442404d81d80414e00d9442404dfe0f6c4057a17d82584414e00d95c24048b44240489442404e944f7ffffd80584414e00d95c24048b44"
        "240489442404e92df7ffff909090909090909090909090908b48308b01c3"),
    0x28CBD0: bytes.fromhex(
        "83ec10d940048b08d95c2404d94008894c2400d95c2408d9400cd95c240cd9442400d84c2400d9442404d84c2404dec1d9442408d84c2408"
        "dec1d944240cd84c240cdec1d95c240c8b54240c52e8fef2ffff83c410c3"),
    0x2DFA80: bytes.fromhex(
        "83ec10d940048b08d95c2404d94008894c2400d95c2408d9400cd95c240cd9442400d84c2400d9442404d84c2404dec1d9442408d84c2408"
        "dec1d944240cd84c240cdec1d95c240c8b54240c52e8feefffff83c410c3"),
    0x309E20: bytes.fromhex(
        "83ec088b4018d9403051d829d95c2408d94108d86038d95c2404d9442404d84c2404d9442408d84c2408dec1d91c24e81cf8ffff8b5424"
        "008b4424048b4c240c52d91950e84772d1ff8b4c2410890183c408c20800"),
}

# Calibration levers (scoring2 DESIGN; NFL 2025 regular season from nflverse play by play).
# Fourth-down go-for-it rate in quarters 1-3 by distance bucket (1, 2, 3, 4-5, 6-9, 10+) and field zone (yards to goal
# 1-9, 10-29, 30-39, 40-49, 50-59, 60-79, 80-99): 3,793 NFL fourth downs, cell rates shrunk toward the distance row by two
# pseudo-plays.
GO_BASE = (
    (0.974, 0.897, 0.828, 0.944, 0.839, 0.484, 0.220),
    (0.624, 0.368, 0.655, 0.780, 0.280, 0.031, 0.056),
    (0.378, 0.428, 0.467, 0.633, 0.204, 0.026, 0.037),
    (0.178, 0.039, 0.378, 0.366, 0.069, 0.024, 0.015),
    (0.001, 0.028, 0.140, 0.056, 0.035, 0.010, 0.001),
    (0.011, 0.007, 0.000, 0.052, 0.024, 0.003, 0.000),
)
GO_TO_GO = (0, 0, 1, 2, 3, 3, 4, 4, 4, 4, 5)         # whole yards to go 0..10+ -> distance bucket
GO_ZONE = (0, 1, 1, 2, 3, 4, 5, 5, 6, 6, 6)          # line to goal // 10 -> field zone (index 10: 100+ yards, a guard)
# Game states: (lead threshold, trail threshold) per group; a state is lead (diff >= first), trail (diff <= second) or
# between.  Groups: quarters 1-3; the fourth quarter before the last five minutes; the last five minutes and overtime.
GO_GROUPS = ((9, -9), (1, -9), (1, -1))
# (m, d) per state, in the order group x (lead, between, trail): fitted on 94,034 stored fourth downs of the simulator (panel
# T, 30 seasons, the retail residual counted) so attempts a club-game match the NFL's by state; the late trailing state
# keeps the NFL's conditional go rate (71%) because the simulator reaches fewer such fourth downs (0.27 a club-game against
# 0.49), so its NFL attempts a club-game (0.35) cannot be reached.
GO_STATE = (
    (0.66, 0.00), (0.77, 0.00), (1.90, 0.00),
    (0.69, 0.00), (0.98, 0.00), (1.40, 0.56),
    (1.69, 0.00), (1.00, 0.00), (0.85, 0.30),
)
GO_RUN = (0.76, 0.15, 0.08, 0.06, 0.07, 0.09)        # NFL 2025 fourth-down attempts that were runs, by distance bucket
LATE = 1.0 / 3.0                                     # the last five minutes of a 15-minute quarter (clock fraction)
REVISION_2_STOP_AT = 30.0                            # a stopped breakaway ends at the 30 (revision 1: the 10; pilots c2: the
                                                     # 20, c3-c5: the 15, which put 0.8 drives a club-game inside the 20)
# The long field-goal ramp of revision 2: NFL 2025 field-goal share of fourth-down kicks (quarters 1-3, or leading in the
# 4th, outside the last two minutes of a half) by yards to goal: 0.80 at 38, 0.60 at 39, 0.47 at 40, 0.25 at 41, none
# from 42 (revision 1's 36.0 to 41.5 was fitted to 2021-25 and kicked 50-yard tries about half as often as the NFL once
# clubs also go for it). Pilot c3 at 37.5-42.5 kicked 29% / 16% of those fourth downs at the 40 / 41 (the ramp applies only
# in quarters 1-3 or leading in the 4th) and 0.29 50+ attempts a club-game (NFL 0.43): one yard farther, 38.5-43.5.
RAMP2_LOW = 37.5                                     # pilot c6 at 38.5-43.5: 2.21 FG attempts a club-game (band to 2.20)
RAMP2_HIGH = 42.5
GOAL_LINE_ONE = 0.0                                  # was 30.0 (kept-state selector probe over the stored goal-line calls;
                                                     # pilot c2r at 2.0: 28.4% passes inside the 2, rushing TDs 1.04)
GOAL_LINE_FIVE = -9.0                                # was 10.0 (pilot c2r at -7.0: 49.1% passes from the 2 to the 5)
RUN_BREAK_CHANCE = 0.03                               # kept-state run probe: 20+ yard runs 2.4% (NFL 2.4%)
RUN_BREAK_MEAN = 23.0
# Matchup scale (KN2, club strength): a run or completion short of the goal line (beyond the 5 for runs) gains
# (1 + MATCHUP_SCALE x (offense overall - defense overall)), the overall being the simulator's own per-game team composite
# (side summary +0xAC: the mean of its pass-protection, run-blocking and three defensive unit ratings, 0..1).
# The breakaway chance per eligible catch outside the 20: receiver trait x this (retail 0.10). Pilot c6 at 0.10: 0.46
# breakaway touchdowns a club-game from 21-48 yards (pass TDs from 21-40 0.43 vs NFL 0.30; pass TDs 1.71, band to 1.62)
# and 3.75 red-zone trips (NFL 3.19); 0.06 (the coordinator's (3) with the catch extension putting the yards back).
BREAKAWAY_CHANCE_SCALE = 0.05
MATCHUP_SCALE = 5.0                                  # pilots: 4.0 -> implied strength SD 4.6, 6.0 -> 7.3 (NFL 5.2)
DEFENSE = 0x00A971A0
# b81 scoring2: the red-zone completion model lives on the simulated outcomes page (nfl2k5_sim_outcomes revision 4, fixed
# page 0x1534000): its commit hook (retail-always-mapped), its mark and its rz_model entry (tests pin all three).
OUTCOMES_COMMIT_SITE = 0x00106480   # nfl2k5_sim_outcomes.COMMIT_SITE: retail 0x8B, 0xE9 jmp when page 0x1534000 is mapped
OUTCOMES_MARK = 0x01534EC0
OUTCOMES_RZ = 0x01534E00
OUTCOMES_EXTEND = 0x01534E71        # the page's catch_extend (the coordinator's (3): completion-length shaping)
LEVERS = dict(matchup_scale=MATCHUP_SCALE, go_base=GO_BASE, go_state=GO_STATE, go_run=GO_RUN,
              goal_line_one=GOAL_LINE_ONE, goal_line_five=GOAL_LINE_FIVE, run_break_chance=RUN_BREAK_CHANCE,
              run_break_mean=RUN_BREAK_MEAN)

class SimScoringError(ValueError):
    """The simulated kicking sites hold bytes that are neither retail nor this version's."""


def _require(condition, message):
    if not condition:
        raise SimScoringError(message)


def _f32(value: float) -> bytes:
    return struct.pack("<f", value)


def _rel32(source_next: int, target: int) -> bytes:
    return struct.pack("<i", target - source_next)


def accuracy_bytes(*, gain=GAIN_PER_YARD, tail_start=TAIL_START, tail_per_yard=TAIL_PER_YARD,
                   bases=BASES) -> bytes:
    """The 148 bytes at ``ACCURACY_VA`` (source: ``tools/scoring/sim_fg_chance.S``)."""
    under30, thirties, from40 = bases
    tail_k, tail_b = gain - tail_per_yard, tail_per_yard * tail_start
    va = ACCURACY_VA
    code = bytearray()
    code += bytes.fromhex("8b7e0c" "c1e00e" "31f8" "2500c03f00" "31460c")   # credited yards into [esi+0xC]
    code += bytes.fromhex("8b442410")                                       # mov eax, [esp+0x10] (y bits)
    code += b"\xb9" + _f32(under30)                                          # mov ecx, base under 30
    code += b"\x3d" + _f32(30.0) + b"\x72\x11"                             # cmp eax, 30.0 ; jb .base
    code += b"\xb9" + _f32(thirties)
    code += b"\x3d" + _f32(40.0) + b"\x72\x05"                             # cmp eax, 40.0 ; jb .base
    code += b"\xb9" + _f32(from40)
    code += bytes.fromhex("894c2414")                                       # .base: mov [esp+0x14], ecx
    code += bytes.fromhex("d9442428")                                       # fld adj
    code += b"\xd8\x0d" + struct.pack("<I", STOCK_SLOPE)                    # fmul 0.015
    code += b"\xd8\x25" + struct.pack("<I", STOCK_OFFSET)                   # fsub 0.375
    code += bytes.fromhex("d86c2414")                                       # fsubr base
    code += b"\x83\x3d" + struct.pack("<I", PAT_FLAG) + b"\x00\x75\x2d"     # cmp [PAT], 0 ; jne .cap
    code += bytes.fromhex("d9442410")                                       # fld y
    code += b"\x3d" + _f32(tail_start) + b"\x76\x1a"                       # cmp eax, tail ; jbe .gain
    consts = va + len(code) + 6 + 6 + 2
    code += b"\xd8\x0d" + struct.pack("<I", consts)                         # fmul tail_k
    code += b"\xd8\x05" + struct.pack("<I", consts + 4)                     # fadd tail_b
    code += b"\xeb\x12"                                                     # jmp .add
    code += _f32(tail_k) + _f32(tail_b) + _f32(gain)
    code += b"\xd8\x0d" + struct.pack("<I", consts + 8)                     # .gain: fmul gain
    code += bytes.fromhex("dec1")                                           # .add: faddp st(1), st
    code += bytes.fromhex("d95c2414")                                       # .cap: fstp [esp+0x14]
    code += b"\xb9" + _f32(CAP)                                             # mov ecx, 0.98
    code += bytes.fromhex("394c2414" "7e04" "894c2414")                     # cmp ; jle .done ; mov
    code += b"\x90" * (ACCURACY_SIZE - len(code))                           # .done (falls into 0x109BEE)
    _require(len(code) == ACCURACY_SIZE, "simulated field-goal chance does not fit its site")
    return bytes(code)


def ramp_bytes(*, low=RAMP_LOW, high=RAMP_HIGH) -> bytes:
    """The 88 bytes at ``RAMP_VA`` (source: ``tools/scoring/sim_long_attempts.S``)."""
    _require(0.0 <= low < high <= 99.0, "the long field-goal ramp needs 0 <= low < high <= 99 yards to goal")
    va = RAMP_VA
    code = bytearray()
    code += b"\x68" + _f32(high) + b"\x68" + _f32(low)                      # push hi ; push lo
    code += b"\xe8" + _rel32(va + len(code) + 5, FN_UNIFORM_BETWEEN)        # call uniform_between
    code += b"\xd8\x1d" + struct.pack("<I", LINE_TO_GOAL)                   # fcomp line to goal
    code += bytes.fromhex("dfe0" "f6c441")                                  # fnstsw ax ; test ah, 0x41
    code += b"\x0f\x85" + _rel32(va + len(code) + 6, PUNT_VA)               # draw <= line to goal: punt
    code += b"\xe9" + _rel32(va + len(code) + 5, FIELD_GOAL_VA)             # field goal
    code += b"\xcc" * (RAMP_SIZE - len(code))
    _require(len(code) == RAMP_SIZE, "long field-goal ramp does not fit its site")
    return bytes(code)


def breakaway_bytes(stop_beyond: float, stop_at: float = BREAKAWAY_STOP_AT) -> bytes:
    """The 89 bytes at ``BREAKAWAY_VA``: the same eligibility (a positive generated value and a gain short of the goal),
    the same receiver-trait chance and draw, then a breakaway from beyond ``stop_beyond`` yards to goal ends
    ``stop_at`` yards from goal (the shipped rule: beyond 72, that is inside the offense's own 28, it ends at the 10)."""
    _require(1.0 < stop_beyond < 100.0, "the breakaway stop distance must be between 1 and 100 yards to goal")
    _require(stop_at in STOP_AT and stop_at < stop_beyond, "a stopped breakaway ends at the 1, 2, 5, 10 or 20")
    here = BREAKAWAY_VA
    code = bytearray()
    code += bytes.fromhex("837c241800") + b"\x7e\x00"                            # cmp [esp+0x18], 0 ; jle .skip
    skip_fixups = [len(code) - 1]
    code += bytes.fromhex("8b442410") + b"\x3b\x05" + struct.pack("<I", LINE_TO_GOAL)  # gain bits vs line to goal
    code += b"\x7d\x00"                                                            # jge .skip (signed)
    skip_fixups.append(len(code) - 1)
    code += bytes.fromhex("6a0a" "ba01000000" "8bce")                             # push 10 ; mov edx, 1 ; mov ecx, esi
    code += b"\xe8" + _rel32(here + len(code) + 5, FN_RATING)
    code += b"\xd8\x0d" + struct.pack("<I", BREAKAWAY_SCALE)                      # fmul 0.10
    code += bytes.fromhex("51" "d91c24")                                         # push ecx ; fstp [esp]
    code += b"\xe8" + _rel32(here + len(code) + 5, FN_CHANCE)
    code += bytes.fromhex("85c0") + b"\x74\x00"                                    # test eax, eax ; je .skip
    skip_fixups.append(len(code) - 1)
    code += b"\xd9\x05" + struct.pack("<I", LINE_TO_GOAL)                         # fld line to goal
    code += b"\x81\x3d" + struct.pack("<I", LINE_TO_GOAL) + _f32(stop_beyond)      # cmp [ltg], stop_beyond
    code += b"\x76\x08"                                                            # jbe .score
    code += b"\xd8\x25" + struct.pack("<I", STOP_AT[stop_at]) + b"\xeb\x06"       # fsub stop_at ; jmp .store
    code += b"\xd8\x05" + struct.pack("<I", ONE)                                   # .score: fadd 1.0
    code += bytes.fromhex("d95c2410")                                            # .store: fstp [esp+0x10]
    skip = len(code)
    code += b"\x90" * (BREAKAWAY_SIZE - len(code))
    for at in skip_fixups:
        code[at] = skip - (at + 1)
    _require(len(code) == BREAKAWAY_SIZE, "the breakaway rule does not fit its site")
    return bytes(code)


class _Program:
    """A small two-pass assembler for code spread over fixed windows: labels resolve across windows, `at(va)` starts the
    next window, and every window is padded to its size with int3."""

    def __init__(self):
        self.items = []

    def at(self, va):
        self.items.append(("at", va))

    def b(self, hexs):
        self.items.append(bytes.fromhex(hexs))

    def raw(self, data):
        self.items.append(bytes(data))

    def label(self, name):
        self.items.append(("label", name))

    def j8(self, opcode, target):
        self.items.append(("j8", bytes.fromhex(opcode), target))

    def j32(self, opcode, target):              # opcode bytes then rel32 to a label or an absolute address
        self.items.append(("j32", bytes.fromhex(opcode), target))

    def addr(self, prefix, target, suffix=""):  # an instruction holding a label's absolute address (disp32 / imm32)
        self.items.append(("addr", bytes.fromhex(prefix), target, bytes.fromhex(suffix)))

    @staticmethod
    def _size(item):
        if isinstance(item, bytes):
            return len(item)
        return {"at": 0, "label": 0, "j8": 2}.get(item[0]) or (
            len(item[1]) + 4 + (len(item[3]) if item[0] == "addr" else 0))

    def assemble(self):
        labels, va = {}, None
        for item in self.items:
            if isinstance(item, tuple) and item[0] == "at":
                va = item[1]
            elif isinstance(item, tuple) and item[0] == "label":
                labels[item[1]] = va
            if not (isinstance(item, tuple) and item[0] in ("at", "label")):
                va += self._size(item)
        resolve = lambda t: labels[t] if isinstance(t, str) else labels[t[0]] + t[1] if isinstance(t, tuple) else t
        out, va, cur = {}, None, None
        for item in self.items:
            if isinstance(item, tuple) and item[0] == "at":
                va = item[1]
                cur = out.setdefault(va, bytearray())
                continue
            if isinstance(item, tuple) and item[0] == "label":
                continue
            here = va + len(cur)
            if isinstance(item, bytes):
                cur += item
            elif item[0] == "j8":
                rel = resolve(item[2]) - (here + 2)
                _require(-128 <= rel <= 127, f"short jump out of range to {item[2]}")
                cur += item[1] + struct.pack("<b", rel)
            elif item[0] == "j32":
                cur += item[1] + _rel32(here + len(item[1]) + 4, resolve(item[2]))
            else:
                cur += item[1] + struct.pack("<I", resolve(item[2])) + item[3]
        for start, code in out.items():
            size = WINDOWS[start][0] if start in WINDOWS else len(code)
            _require(len(code) <= size, f"window {start:#x} overflows ({len(code)} > {size})")
            code += b"\xcc" * (size - len(code))
        return {start: bytes(code) for start, code in out.items()}, labels


def _i16(value):
    return struct.pack("<h", value)


def _program(levers, *, outcomes_guard: bool = True):
    """The code windows (fourth-down decision, red-zone/breakaway helpers, long runs) and their data.

    ``outcomes_guard=False`` reproduces the pre-guard revision 3/2 layout (before the 0x106480 guard against an
    unmapped outcomes page was added) so existing discs such as the 9ae8a19c9 preview still read as applied and
    upgrade cleanly in place.
    """
    lv = {**LEVERS, **levers}
    base, state, run = lv["go_base"], lv["go_state"], lv["go_run"]
    _require(len(base) == 6 and all(len(r) == 7 and all(0.0 <= v <= 1.0 for v in r) for r in base),
             "the fourth-down base table is 6 x 7 probabilities")
    _require(len(state) == 9 and all(0.0 <= m < 127.0 and 0.0 <= d <= 1.0 for m, d in state),
             "the fourth-down game-state table is 9 (m, d) pairs")
    _require(len(run) == 6 and all(0.0 <= r <= 1.0 for r in run), "the fourth-down run shares are 6 probabilities")
    _require(0.0 <= lv["run_break_chance"] <= 1.0
             and 0.0 < lv["run_break_mean"] < 100.0 and 0.0 <= lv["matchup_scale"] <= 20.0,
             "a red-zone, long-run or matchup lever is out of range")
    w = list(WINDOWS)
    a = _Program()
    # ---- fourth down (entered by `jmp go` at 0x106D73) ----------------------------------------------------------------
    # In: ebx = down (3), ebp = quarter, ecx = the play-call mode, esi = offense, [esp+0x18] = score difference.
    a.at(w[0])
    a.label("go")
    a.b("51")                                       # push ecx (mode)
    a.addr("f30f2c05", TO_GO)                       # cvttss2si eax, [to go]
    a.b("83f80a")                                   # cmp eax, 10
    a.j8("76", "go_tg")
    a.b("6a0a58")                                   # push 10 ; pop eax  (eax = 10; SC5c: 2 bytes shorter than mov)
    a.label("go_tg")
    a.addr("0fb690", "t_to_go")                     # movzx edx, byte [eax + to-go table]  (bucket 0..5)
    a.addr("f30f2c05", LINE_TO_GOAL)                # cvttss2si eax, [line to goal]
    a.b("69c0cd000000")                             # imul eax, eax, 205
    a.b("c1e80b")                                   # shr eax, 11  (line // 10 for 0..1023; the table guards 100+)
    a.addr("0fb680", "t_zone")                      # movzx eax, byte [eax + zone table]
    a.b("8d04d0")                                   # lea eax, [eax + edx*8]
    a.b("29d0")                                     # sub eax, edx  (bucket * 7 + zone)
    a.addr("0fb680", "t_base")                      # movzx eax, byte [eax + base table]
    a.b("50")                                       # push eax
    a.b("db0424")                                   # fild dword [esp]       st0 = base (0..255)
    a.b("8b7c2420")                                 # mov edi, [esp+0x20]   score difference (two pushes)
    a.j32("e9", "go_group")
    # SC5c (b81 scoring2): in overtime a club that trails ends the game if it punts (both clubs have had the ball), and
    # retail punted there, which ended the game on a punt the native merge never credits (#47e root 76003 2027 week 10;
    # replay dump: retail and the stat-credit guard both credit 3 of the club's 4 punts). So a trailing club in overtime
    # always goes for it: st0 = 1 (the go chance), any state row (the d it reads cannot lower p = 1).
    a.label("go_ot")
    a.b("85ff")                                     # test edi, edi          the score difference
    a.j32("0f89", "go_class")                       # jns: leading or tied: the late states (group 2, cl = 6)
    a.b("ddd8d9e8")                                 # fstp st0 ; fld1        trailing: the go chance's base term is 1
    a.j32("e9", "go_prob")
    a.at(w[1])
    a.label("go_group")
    a.b("31c9")                                     # xor ecx, ecx           group 0: quarters 1-3
    a.b("83fd03")                                   # cmp ebp, 3
    a.j8("72", "go_class")
    a.b("b106")                                     # mov cl, 6              group 2: overtime ...
    a.j32("0f87", "go_ot")                          # (SC5c: overtime first goes through go_ot)
    a.b("b103")                                     # mov cl, 3              group 1: fourth quarter
    a.b("813d" + struct.pack("<I", CLOCK).hex()) ; a.raw(_f32(LATE))       # cmp dword [clock], 1/3
    a.j8("77", "go_class")
    a.b("b106")                                     # mov cl, 6              ... and the last five minutes
    a.label("go_class")
    a.addr("0fbe81", "t_groups")                    # movsx eax, byte [ecx + groups]  lead threshold
    a.b("39c7")                                     # cmp edi, eax
    a.j8("7d", "go_state")                          # lead
    a.b("41")                                       # inc ecx
    a.addr("0fbe81", "t_groups")                    # movsx eax, byte [ecx + groups]  trail threshold
    a.b("39c7")                                     # cmp edi, eax
    a.j8("7f", "go_state")                          # between
    a.b("41")                                       # inc ecx                trail
    a.label("go_state")
    a.addr("de0c8d", "t_state")                     # fimul word [ecx*4 + state]    m x 256
    a.addr("d80d", "k_base")                        # fmul dword [1 / (255 x 256)]
    a.b("d9e8dbf1dbc1ddd9")                         # fld1 ; fcomi st, st1 ; fcmovnb st, st1 ; fstp st1  -> min(1, m base)
    a.j32("e9", "go_prob")
    a.at(w[2])
    a.label("go_prob")
    a.b("d9e8d8e1")                                 # fld1 ; fsub st, st1                                  -> 1 - p, p
    a.addr("de0c8d", ("t_state", 2))                # fimul word [ecx*4 + state + 2]  d x 32767
    a.addr("d80d", "k_unit")                        # fmul dword [1 / 32767]
    a.b("dec1")                                     # faddp st1, st                    st0 = p + d (1 - p)
    a.b("52")                                       # push edx (bucket)
    a.b("b9" + struct.pack("<I", MATCH_RNG).hex())  # mov ecx, generator
    a.j32("e8", FN_UNIFORM)                         # call uniform               st0 = u, st1 = p
    a.b("5a")                                       # pop edx
    a.b("dbf1")                                     # fcomi st, st1              u < p: go
    a.j32("0f83", "go_no")
    a.b("d9c9")                                     # fxch                       st0 = p, st1 = u
    a.addr("de0c55", "t_run")                       # fimul word [edx*2 + run shares]
    a.addr("d80d", "k_unit")                        # fmul dword [1 / 32767]     st0 = p x run share
    a.b("dff1")                                     # fcomip st, st1             run when u < p x run share
    a.b("ddd8")                                     # fstp st0
    a.b("b8" + _f32(1e9).hex())                     # mov eax, +1e9  (a run: the draw beats any threshold)
    a.j8("77", "go_play")
    a.b("b8" + _f32(-1e9).hex())                    # mov eax, -1e9  (a pass)
    a.label("go_play")
    a.b("83c408")                                   # add esp, 8  (base, mode)
    a.b("89442410")                                 # mov [esp+0x10], eax  (the run draw)
    a.b("8b35" + struct.pack("<I", OFFENSE).hex())  # mov esi, [offense]
    a.j32("e9", GO_PLAY)
    a.at(w[3])
    a.label("go_no")
    a.b("ddd8ddd8")                                 # fstp st0 ; fstp st0
    a.b("5859")                                     # pop eax ; pop ecx (mode)
    a.b("8b35" + struct.pack("<I", OFFENSE).hex())  # mov esi, [offense]
    a.label("fallback")
    a.b("3beb")                                     # cmp ebp, ebx (retail)
    a.j32("0f8c", RAMP_VA)                          # jl 0x106EC8 (retail)
    a.j32("e9", FOURTH_RESUME)
    a.label("t_groups")
    for lead, trail in lv.get("go_groups", GO_GROUPS):
        a.raw(struct.pack("<bbb", lead, trail, 0))
    a.label("t_to_go")
    a.raw(bytes(GO_TO_GO))
    a.label("t_zone")
    a.raw(bytes(GO_ZONE))
    a.label("t_run")
    a.raw(b"".join(_i16(round(r * 32767)) for r in run))
    a.label("k_base")
    a.raw(_f32(1.0 / (255 * 256)))
    a.label("k_unit")
    a.raw(_f32(1.0 / 32767))
    if outcomes_guard:
        a.label("k_goal_line_one")
        a.raw(_f32(lv["goal_line_one"]))
        a.label("k_goal_line_five")
        a.raw(_f32(lv["goal_line_five"]))
    a.at(w[6])
    a.label("t_base")
    a.raw(bytes(round(v * 255) for row in base for v in row))
    a.label("t_state")
    for m, d in state:
        a.raw(_i16(round(m * 256)) + _i16(round(d * 32767)))
    # ---- red-zone completion chance and score (called from the completion block 0x109446) ------------------------
    a.at(w[4])
    a.label("rz_chance")                            # esi = the receiver; st0 = the breakaway chance (outside the 20:
    a.label("rz_trait")                             # inside it the completion went to the outcomes page's model)
    a.b("6a0aba010000008bce")                       # push 10 ; mov edx, 1 ; mov ecx, esi
    a.j32("e8", FN_RATING)                          # receiver trait
    a.addr("d80d", "k_breakaway")                   # fmul [breakaway scale] (retail 0.10; b81 scoring2: BREAKAWAY_CHANCE_SCALE)
    a.b("c3")
    # the red-zone gate (called first by the completion block): the simulated outcomes page's revision 4 red-zone model
    # when that page is installed at revision 4 (checked via retail-always-mapped 0x106480 == 0xE9 before reading its
    # mark "SIMOUT4" at 0x1534EC4, so an image without sim_outcomes never faults on unmapped 0x1534000), else eax = 0
    a.label("rz_gate")
    if outcomes_guard:
        a.j32("e8", "outcomes_r4")                  # ZF = 1 iff outcomes hook is installed and mark == "UT4\0"
    else:
        a.b("813d" + struct.pack("<I", OUTCOMES_MARK + 4).hex()); a.raw(b"UT4\0")   # pre-guard cmp dword [mark + 4]
    a.j32("0f84", OUTCOMES_RZ)                      # je: the page's rz_model (it returns to the block)
    a.b("31c0c3")                                   # xor eax, eax ; ret
    # the catch gate (called by the completion block in place of the matchup call, before the roll): the page's catch
    # extension when the page is at revision 4, then the matchup scale (which returns to the block)
    a.label("catch_gate")
    if outcomes_guard:
        a.j32("e8", "outcomes_r4")
    else:
        a.b("813d" + struct.pack("<I", OUTCOMES_MARK + 4).hex()); a.raw(b"UT4\0")   # pre-guard cmp dword [mark + 4]
    a.j8("75", "catch_gate_out")
    a.j32("e8", OUTCOMES_EXTEND)                    # call the page's catch_extend ([esp+0x1C] there = the gain)
    a.label("catch_gate_out")
    a.j32("e9", "matchup")
    if outcomes_guard:
        a.label("outcomes_r4")
        a.b("803d" + struct.pack("<I", OUTCOMES_COMMIT_SITE).hex() + "e9")          # cmp byte [0x106480], 0xe9
        a.j8("75", "outcomes_r4_ret")                                               # jne: ZF=0, page not mapped
        a.b("813d" + struct.pack("<I", OUTCOMES_MARK + 4).hex()); a.raw(b"UT4\0")   # cmp dword [mark + 4], "UT4"
        a.label("outcomes_r4_ret")
        a.b("c3")
    else:
        a.label("k_goal_line_one")
        a.raw(_f32(lv["goal_line_one"]))
        a.label("k_goal_line_five")
        a.raw(_f32(lv["goal_line_five"]))
    a.label("k_breakaway")
    a.raw(_f32(lv.get("breakaway_scale", BREAKAWAY_CHANCE_SCALE)))
    a.label("k_stop_at")                            # revision 2: where a stopped breakaway ends (yards to goal)
    a.raw(_f32(lv.get("stop_at", REVISION_2_STOP_AT)))
    # ---- long runs (called from 0x107CBF; [esp+0x14] = the run's gain) ------------------------------------------------
    a.at(w[5])
    a.label("run_break")
    a.addr("a1", LINE_TO_GOAL)                      # mov eax, [line to goal]
    a.b("3d" + _f32(5.0).hex())                     # cmp eax, 5.0
    a.j8("76", "run_out")                           # inside the 5: the goal-line rule's domain
    a.b("8b542414")                                 # mov edx, [esp+0x14]  gain
    a.b("85d2")                                     # test edx, edx
    a.j8("7e", "run_out")                           # no positive gain
    a.b("39c2")                                     # cmp edx, eax
    a.j8("7d", "run_out")                           # already reaches the goal line
    a.j32("e8", "matchup")                          # the matchup scale on the gain ([esp+0x18] inside)
    a.b("68" + _f32(lv["run_break_chance"]).hex())  # push chance
    a.j32("e8", FN_CHANCE)
    a.b("85c0")                                     # test eax, eax
    a.j8("74", "run_out")
    a.b("b9" + struct.pack("<I", MATCH_RNG).hex())  # mov ecx, generator
    a.j32("e8", FN_UNIFORM)                         # st0 = u
    a.b("d9e8dee1")                                 # fld1 ; fsubrp st1, st     st0 = 1 - u in (0, 1]
    a.b("d9edd9c9d9f1")                             # fldln2 ; fxch ; fyl2x     st0 = ln(1 - u) <= 0
    a.addr("d80d", "k_run_mean")                    # fmul dword [-mean]          extra yards >= 0
    a.b("d8442414d95c2414")                         # fadd [esp+0x14] ; fstp [esp+0x14]
    a.label("run_out")
    a.b("c3")
    a.label("k_run_mean")
    a.raw(_f32(-lv["run_break_mean"]))
    # ---- matchup scale (called with the gain at [esp+0x18]: from the completion block after its chance push, and from
    # the long-run helper) ---------------------------------------------------------------------------------------------
    a.at(w[7])
    a.label("matchup")
    a.addr("a1", OFFENSE)                           # mov eax, [offense side]
    a.b("d980ac000000")                             # fld dword [eax+0xAC]   its overall
    a.addr("a1", DEFENSE)                           # mov eax, [defense side]
    a.b("d8a0ac000000")                             # fsub dword [eax+0xAC]
    a.addr("d80d", "k_matchup")                     # fmul dword [scale]
    a.b("d9e8dec1")                                 # fld1 ; faddp st1, st
    a.b("d84c2418d95c2418")                         # fmul [esp+0x18] ; fstp [esp+0x18]
    a.b("c3")
    a.label("k_matchup")
    a.raw(_f32(lv["matchup_scale"]))
    # ---- the record-update guard (called from 0x10617B with ebx = the side's entry and one argument) -----------------
    a.label("record_guard")
    a.b("8b4318")                                   # mov eax, [ebx+0x18]   the record index
    a.b("8d0480")                                   # lea eax, [eax+eax*4]
    a.addr("8b0d", PLAY_LOG_HEAD)                   # mov ecx, [play log]
    a.b("8b448174")                                 # mov eax, [ecx+eax*4+0x74]   the record's first word
    a.b("83e00f")                                   # and eax, 15            its type
    a.b("3b03")                                     # cmp eax, [ebx]          the entry's type
    a.j32("0f84", FN_RECORD_UPDATE)                 # the same kind of play: the retail update (it returns to 0x106180)
    a.b("c20400")                                   # otherwise leave the record alone (ret 4, as 0x102F00)
    return a.assemble()


def completion_bytes(stop_beyond: float, stop_at: float = REVISION_2_STOP_AT, labels=None) -> bytes:
    """The 89 bytes at ``BREAKAWAY_VA`` (revision 2): the revision 1 eligibility, then the chance from the window helper
    (the red-zone chance 11 to 20 yards from goal, else the receiver trait x 0.10), the single draw at 0x109471 (so the
    roll returns to 0x109476 as in revision 1), and on success a stop at ``stop_at`` beyond ``stop_beyond`` yards, else
    a score (line to goal + 20 inside the 20, + 1 beyond it)."""
    _require(20.0 <= stop_beyond < 100.0, "the breakaway stop distance must be between 20 and 100 yards to goal")
    _require(1.0 <= stop_at <= 40.0 and stop_at < stop_beyond, "a stopped breakaway ends between the 1 and the 40")
    labels = labels or _program({"stop_at": stop_at})[1]
    here = BREAKAWAY_VA
    code = bytearray()
    # b81 scoring2 (coordinator ruling Mon 11/30): a completion snapped inside the 20 goes to the simulated outcomes
    # page's red-zone model (nfl2k5_sim_outcomes revision 4) through the gate; eax = 1: its gain is set, nothing more here
    code += b"\xe8" + _rel32(here + len(code) + 5, labels["rz_gate"])               # call gate
    code += bytes.fromhex("85c0") + b"\x75\x00"                                    # test eax, eax ; jnz .done
    fix_gate = len(code) - 1
    code += b"\xa1" + struct.pack("<I", LINE_TO_GOAL)                              # mov eax, [line to goal]
    code += bytes.fromhex("8b542410" "39c2") + b"\x7d\x00"                          # mov edx, gain ; cmp ; jge .done
    fix = [len(code) - 1]
    code += bytes.fromhex("837c241800") + b"\x7e\x00"                              # cmp [esp+0x18], 0 ; jle .done
    fix.append(len(code) - 1)
    code += b"\xe8" + _rel32(here + len(code) + 5, labels["rz_chance"])             # call chance
    code += bytes.fromhex("51" "d91c24")                                          # push ecx ; fstp [esp]
    code += b"\xe8" + _rel32(here + len(code) + 5, labels["catch_gate"])           # catch extension, then the matchup
    code += b"\x90" * (0x109471 - here - len(code))
    code += b"\xe8" + _rel32(here + len(code) + 5, FN_CHANCE)                     # the roll (returns to 0x109476)
    code += bytes.fromhex("85c0") + b"\x74\x00"                                   # test eax, eax ; je .done
    fix.append(len(code) - 1)
    code += b"\xd9\x05" + struct.pack("<I", LINE_TO_GOAL)                         # fld line to goal
    code += b"\x81\x3d" + struct.pack("<I", LINE_TO_GOAL) + _f32(stop_beyond)      # cmp [ltg], stop_beyond
    code += b"\x76\x08"                                                            # jbe .score
    code += b"\xd8\x25" + struct.pack("<I", labels["k_stop_at"]) + b"\xeb\x06"    # fsub [stop at] ; jmp .store
    code += b"\xd8\x05" + struct.pack("<I", ONE)                                   # .score: fadd 1.0 (beyond the 20)
    code += bytes.fromhex("d95c2410")                                            # .store: fstp [esp+0x10]
    done = len(code)
    code += b"\x90" * (BREAKAWAY_SIZE - len(code))
    for at in fix + [fix_gate]:
        code[at] = done - (at + 1)
    _require(len(code) == BREAKAWAY_SIZE, "the completion rule does not fit its site")
    return bytes(code)


def run_bytes(labels=None) -> bytes:
    """The 63 bytes at ``RUN_VA``: the long-run helper, then the retail clock runoff (same tests, same arithmetic)."""
    labels = labels or _program({})[1]
    code = bytearray(b"\xe8" + _rel32(RUN_VA + 5, labels["run_break"]))
    code += bytes.fromhex("392dc071a900" "c705b871a90002000000") + b"\x74\x00"    # retail: cmp [kind], ebp ; mov ; je
    fix = [len(code) - 1]
    code += bytes.fromhex("837c241000") + b"\x7e\x00"                              # cmp dword [esp+0x10], 0 ; jle
    fix.append(len(code) - 1)
    code += bytes.fromhex("d9050472a900d84c2410d80da0414e00d82df871a900d91df871a900")   # retail runoff arithmetic
    done = RUN_DONE - RUN_VA
    for at in fix:
        code[at] = done - (at + 1)
    code += b"\x90" * (RUN_SIZE - len(code))
    _require(len(code) == RUN_SIZE, "the long-run block does not fit its site")
    return bytes(code)


def _revision_2(stop_beyond, stop_at, levers, *, unclassed_td=True, outcomes_guard=True):
    windows, labels = _program({**levers, "stop_at": stop_at}, outcomes_guard=outcomes_guard)
    jump = b"\xe9" + _rel32(FOURTH_VA + 5, labels["go"]) + b"\xcc" * 3
    out = (("simulated field-goal chance", ACCURACY_VA, RETAIL_ACCURACY, accuracy_bytes()),
           ("simulated long field-goal attempts", RAMP_VA, RETAIL_RAMP, ramp_bytes(low=RAMP2_LOW, high=RAMP2_HIGH)),
           ("simulated breakaway stop", BREAKAWAY_VA, RETAIL_BREAKAWAY, completion_bytes(stop_beyond, stop_at, labels)),
           ("simulated fourth-down decision", FOURTH_VA, RETAIL_FOURTH, jump),
           ("simulated goal-line play calls (2 to 5)", GOAL_LINE_FIVE_VA, RETAIL_GOAL_LINE_FIVE,
            struct.pack("<I", labels["k_goal_line_five"])),
           ("simulated goal-line play calls (inside the 2)", GOAL_LINE_ONE_VA, RETAIL_GOAL_LINE_ONE,
            struct.pack("<I", labels["k_goal_line_one"])),
           ("simulated long runs", RUN_VA, RETAIL_RUN, run_bytes(labels)),
           ("simulated last-play stat credit", GUARD_VA, RETAIL_GUARD, b"\xe8" + _rel32(GUARD_VA + 5, labels["record_guard"])))
    out += tuple((f"postgame {kind} walker goes on past an empty drive", va + 2, _walker_operand(va, stop),
                  _walker_operand(va, step)) for kind, va, stop, step in WALKER_STOPS)
    if unclassed_td:
        out += (("postgame defensive touchdown on an unclassed drive", UNCLASSED_TD_VA, RETAIL_UNCLASSED_TD,
                 ENABLED_UNCLASSED_TD),)
    return out + tuple((f"simulated scoring window {va:#x}", va, WINDOW_RETAIL[va], code)
                       for va, code in sorted(windows.items()))


def windows_are_retail(payload: bytes) -> bool:
    """Every code window holds its pinned retail bytes (the proof's digests)."""
    import hashlib
    image = XbeImage(payload)
    return all(hashlib.sha256(image.read(va, size)).hexdigest() == digest for va, (size, digest) in WINDOWS.items())


def edits(**parameters) -> tuple[tuple[str, int, bytes, bytes], ...]:
    """(name, address, original bytes, enabled bytes) for the simulator option's edit list.  ``revision`` 1 gives the
    revision 1 sites and 2 the revision 2 sites without the postgame unclassed-drive credit (to recognise and restore an
    older install); levers other than the breakaway stop are for calibration overlays only."""
    revision = parameters.pop("revision", REVISION)
    outcomes_guard = parameters.pop("outcomes_guard", True)
    stop_default = REVISION_1_STOP_DEFAULT if revision == 1 else BREAKAWAY_STOP_BEYOND
    stop = parameters.pop("breakaway_stop_beyond", stop_default)
    stop_at = parameters.pop("breakaway_stop_at", BREAKAWAY_STOP_AT if revision == 1 else REVISION_2_STOP_AT)
    accuracy = {k: parameters.pop(k) for k in ("gain", "tail_start", "tail_per_yard", "bases") if k in parameters}
    ramp = {k: parameters.pop(k) for k in ("low", "high") if k in parameters}
    _require(revision in (1, 2, 3), "unknown simulated scoring revision")
    _require(isinstance(outcomes_guard, bool), "outcomes_guard must be a bool")
    _require(revision >= 2 or (not parameters and outcomes_guard), "revision 1 has no other levers")
    _require(set(parameters) <= set(LEVERS) | {"go_groups"}, "unknown simulated scoring parameter")
    if revision >= 2:
        _require(not accuracy and not ramp, "revision 2 keeps the revision 1 kicking curve and ramp")
        return _revision_2(stop, stop_at, parameters, unclassed_td=revision >= 3, outcomes_guard=outcomes_guard)
    result = (("simulated field-goal chance", ACCURACY_VA, RETAIL_ACCURACY, accuracy_bytes(**accuracy)),
              ("simulated long field-goal attempts", RAMP_VA, RETAIL_RAMP, ramp_bytes(**ramp)))
    if stop is not None:
        result += (("simulated breakaway stop", BREAKAWAY_VA, RETAIL_BREAKAWAY, breakaway_bytes(stop, stop_at)),)
    return result


BREAKAWAY_STOP_RANGE = (20, 99)     # the one adjustable value (recipe ``sim_breakaway_stop``): whole yards to goal


def parameters(*, breakaway_stop_beyond=None) -> dict[str, float]:
    """The adjustable simulator scoring parameters, validated; None means the shipped default."""
    value = BREAKAWAY_STOP_BEYOND if breakaway_stop_beyond is None else breakaway_stop_beyond
    low, high = BREAKAWAY_STOP_RANGE
    _require(type(value) in (int, float) and float(value).is_integer() and low <= value <= high,
             f"the breakaway stop must be a whole number of yards to goal from {low} to {high}")
    return {"breakaway_stop_beyond": float(value)}


def _installed_threshold(block: bytes):
    marker = b"\x81\x3d" + struct.pack("<I", LINE_TO_GOAL)
    at = block.find(marker)
    if at < 0 or block.find(marker, at + 1) >= 0:
        return None
    return struct.unpack_from("<f", block, at + len(marker))[0]


def installed(payload: bytes) -> tuple[str, dict[str, float] | None]:
    """(``retail``, None), (``applied``, the installed parameters) or (``foreign``, None).  A revision 1 install reads as
    applied with ``revision`` 1 in its parameters (the option restores it with those edits and writes revision 2)."""
    try:
        image = XbeImage(payload)
        current = edits()
        values = {va: image.read(va, len(retail)) for _, va, retail, _ in current}
    except Exception:  # noqa: BLE001 - an unreadable image is foreign
        return "foreign", None
    if all(values[va] == retail for _, va, retail, _ in current):
        return "retail", None
    threshold = _installed_threshold(values[BREAKAWAY_VA])
    try:
        kick = parameters(breakaway_stop_beyond=threshold)
    except SimScoringError:
        return "foreign", None
    if all(values[va] == enabled for _, va, _, enabled in edits(**kick)):
        return "applied", kick
    for older_params in (
        {"outcomes_guard": False},                  # pre-guard revision 3 (9ae8a19c9 preview and earlier scoring2 rev3)
        {"revision": 2},                            # guarded revision 2 (missing only the postgame unclassed-drive byte)
        {"revision": 2, "outcomes_guard": False},   # pre-guard revision 2
        {"revision": 1},                            # beta 81 scoring slice (rehearsal bbf2235f7, cb688cea9 preview)
    ):
        older = edits(**kick, **older_params)
        rest = [(va, retail) for _, va, retail, _ in current if va not in {e[1] for e in older}]
        if all(image.read(va, len(enabled)) == enabled for _, va, _, enabled in older) and \
                all(values[va] == retail for va, retail in rest):
            return "applied", {**kick, **older_params}
    return "foreign", None


def status(payload: bytes) -> str:
    """``retail`` (every site retail), ``applied`` (revision 1 or 2 at any allowed breakaway stop), else ``foreign``."""
    return installed(payload)[0]


def read_settings(payload: bytes) -> Mapping[str, object]:
    state, kick = installed(payload)
    if state != "applied":
        return {"status": state}
    revision = kick.get("revision", REVISION)
    out = {"status": state, "revision": revision, "gain_per_yard": GAIN_PER_YARD, "tail_start": TAIL_START,
           "tail_per_yard": TAIL_PER_YARD, "bases": list(BASES), "ramp_low": RAMP_LOW, "ramp_high": RAMP_HIGH,
           "breakaway_stop_beyond": kick["breakaway_stop_beyond"], "breakaway_stop_at": BREAKAWAY_STOP_AT}
    if revision >= 2:
        out.update(ramp_low=RAMP2_LOW, ramp_high=RAMP2_HIGH, breakaway_stop_at=REVISION_2_STOP_AT)
        out.update(goal_line_one=GOAL_LINE_ONE, goal_line_five=GOAL_LINE_FIVE,
                   run_break_chance=RUN_BREAK_CHANCE, run_break_mean=RUN_BREAK_MEAN)
    return out


def lab_overlay(**parameters) -> list[dict[str, str]]:
    """The same edits as a guest-memory overlay for offline calibration."""
    return [{"name": name, "va": f"0x{va:X}", "before": retail.hex(), "after": enabled.hex()}
            for name, va, retail, enabled in edits(**parameters)]


__all__ = ["ACCURACY_SIZE", "ACCURACY_VA", "OWNER", "RAMP_SIZE", "RAMP_VA", "RETAIL_ACCURACY", "RETAIL_RAMP", "REVISION",
           "SimScoringError", "WINDOWS", "WINDOW_RETAIL", "accuracy_bytes", "breakaway_bytes", "completion_bytes",
           "edits", "installed", "lab_overlay", "parameters", "ramp_bytes", "read_settings", "run_bytes", "status", "windows_are_retail"]
