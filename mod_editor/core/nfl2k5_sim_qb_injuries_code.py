"""Relocatable 128 MiB scheduled-franchise QB rules. The native selector and medical writes come from the user's game.

The weekly scheduler and Gamecast enter through the same fixture guard. The completion caller alone uses the
franchise gain curve. The original escape and zero-yard callers keep the standard simulator's converter.
The template and its relocations are generated from the assembly and C in tools/qb_sim_injuries.

Slice 2 (positions.S at bank offset 0x1400) adds one private check per simulated franchise scrimmage play for the
tackles, guards, center, defensive ends and the ball-carrying halfback, through second linked copies of the game's own
diagnosis and duration code and the game's own health write (pos2/DESIGN.md sections 2 and 4.1). Slice 3 extends the
same check to receivers, tight ends, fullbacks, defensive tackles, linebackers, cornerbacks and safeties, with an
exposure rule and weight per walked slot and acceptance stored by week group (pos3/DESIGN.md sections 1 and 2).

Long-franchise stability (stability.S at bank offset 0x1C00; pos3/DESIGN.md addendum "Long-franchise stability")
multiplies each class's threshold, the quarterback's included, by a factor that is exactly 1.0 in a franchise's first
two seasons and from its third follows the league's Durability ratings (mode "adaptive") or the season index (mode
"year", the interim). The factor lives in bank RAM only; no save byte depends on it.

Kickers and punters (b81 game outcomes, project rules R2/R3; revision 5, QBMEDv5): two more classes, appended LAST to
the position walk (the offense's lineup slots 32 and 14, every scrimmage play of their offense), so every earlier entry's
hit decision is the same as revision 4's for the same private sample. Their targets are the slices' 0.8 convention (NFL
2016-26 onsets per 100 starter-games: K 1.52, P 0.66; targets 1.22 and 0.53). They take no long-franchise stability
factor (positions.S skips it for classes 12 and up; the stability walk keeps its thirteen classes).
"""
from __future__ import annotations

from hashlib import sha256
import struct
from typing import Callable, NamedTuple

CODE_SIZE = 0x4000
MARK_OFFSET = 0x3FC0
MARK_SIZE = struct.calcsize("<8sIII")
MARK_SIGNATURE = b"QBMEDv6\0"      # Settings record <8sIII> (signature, mode, rate, 0). Slices 1-3 wrote v1-v3; the
                                    # combined calibration v4; v5 added kickers/punters; v6 separates all mutable state
                                    # onto pure-data page 2 (0x2000..0x2FFF) to prevent QEMU/xemu TCG SMC hazards.
DEFAULT_RATE = 310                  # Base probability numerator per 100,000 eligible opportunities.
RATE_DENOMINATOR = 100_000
REFERENCE_DURABILITY = 74.72222222222223
GAIN_TABLE = 0x3B00
GAIN_CONSTANTS = 0x3D80
# Combined calibration (pos3/COMBINED_PLAN.md section 1). Both levers are 1.0 / 0.982 today, so the bank is unchanged.
# Lever 2: a quarterback-only multiplier of the ordinary and sack/escape threshold tables (q / 0.310 for a fitted q).
QB_CHANCE_SCALE = 1.06
# Lever 3: the franchise completed-pass gain level. passing.S passing_scale multiplies every completed-pass gain in a
# franchise fixture by GAIN_TABLE[accuracy] (a healthy QB's positive gain: PASSING_LEVEL x the accuracy shape) or by the
# base multiplier at GAIN_CONSTANTS + 4 (every other case), so this one constant moves both together. PHYS_GAIN (.91,
# tools/qb_sim_injuries/build.py) is not this lever: context.S multiplies by it only outside an active franchise fixture.
# 12/24, fitted on the 2026 ratings (their quarterbacks average four points less Pass Accuracy than beta 80's): 1.07
# credits a quarterback up to 92 with the yards the play moved the ball (0.92 of them before). The commit moves the ball
# before this factor, so the level changes the passing and receiving lines and never a drive, a score or a play.
PASSING_LEVEL = 1.07
# The share of it a healthy quarterback's gain gets (BASE_GAIN), the share on top above 92 Pass Accuracy (ELITE_GAIN) and the
# share of the plays the table does not cover, a quarterback who plays hurt and a loss (OTHER_GAIN). Up to beta 81 .935, .130
# and 1.0: at 98 and more 14 % more yards than the play moved the ball. The 2026 roster has four starters above 92 and none
# at 97 or more, ten years later there are about 15 and 10, so the league's passing yards grew year by year, and a play of 88
# yards or more (hurt: 94) could be credited with 100 or more, also as the game's longest pass. Now the stored factor is
# exactly 1.0 everywhere (12/25), as in the original game. Exactly, because 0x10950D cuts the fraction off the passer's new
# total: with 1.00045 a loss of 3 took 4 yards off him.
BASE_GAIN, ELITE_GAIN, OTHER_GAIN = 1 / PASSING_LEVEL, 0.0, 1 / PASSING_LEVEL
# The simulated completion chance ends in `fadd [0x4F0D6C]` (0.45) at 0x108CD1. The operand reads the game's own 0.5 at
# 0x4E4184 instead (both are read-only floats with other readers, so neither value is touched).
COMPLETION_BASE_SITE = 0x108CD3
COMPLETION_BASE = (0x4F0D6C, 0x4E4184)          # retail operand (0.45), this release's (0.5)
# These values as earlier templates of revision 6 wrote them: name -> (passing level, completion operand, (base, elite, other gain)).
PREVIOUS_LEVERS = {"beta 81": (.982, COMPLETION_BASE[0], (.935, .130, 1.0))}
LENGTH_ACCEPT = ((1, 507082694), (2, 601295421), (3, 1503238554), (4, 196716059),
                 (7, 149245968), (8, 195151244), (14, 348438850), (255, 2050967529))

# Both high-level callers, the Gamecast screen reset, and the three ordinary/sack/escape medical calls.
_FIXED_CALLS = (
    ("weekly_entry", 0x10B95A, 0x10B280, "match_entry"),
    ("gamecast_entry", 0xEC007, 0x10B280, "match_entry"),
    ("gamecast_screen", 0xEBF46, 0x6C780, "gamecast_screen_entry"),
    ("rush", 0x1081E3, 0x1028B0, "medical"),
    ("pass", 0x10904A, 0x1028B0, "medical"),
    ("sack_escape", 0x108A02, 0x1028B0, "medical"),
)
CONTEST_SITE = 0x108B12
COMPLETION_SITE = 0x1094E4
# The running-back owner's weekly roll jumps from the tail of the weekly health tick. While slice 2 covers halfbacks
# per carry, the tail is put back to the game's own bytes (pos2/DESIGN.md section 2, "Halfback weekly roll").
WEEKLY_HALFBACK_SITE = 0x133CC9
WEEKLY_HALFBACK_ORIGINAL = bytes.fromhex("5f5e5bc390")
FIXED_SPANS = tuple((at, 5) for _, at, _, _ in _FIXED_CALLS) + (
    (CONTEST_SITE, 6), (COMPLETION_SITE, 5), (WEEKLY_HALFBACK_SITE, 5))


class PositionClass(NamedTuple):
    name: str
    base_chance: int            # chance per exposed play, per POSITION_SCALE, at reference Durability and slider 0.5
    reference_durability: int
    zero_point: int             # Durability at or above this is immune
    accept: tuple               # (last assigned week of the run, probability the diagnosis is kept), weeks 0 to 31


POSITION_SCALE = 100_000_000
POSITION_WEEKS = 32               # assigned weeks 0 to 31; longer runs use week 31's group
# Acceptance is stored by week group (pos3/DESIGN.md section 2): every class's pairs end exactly at these weeks, and
# pos_week_group in positions.S maps weeks 0 to 31 to the six groups.
ACCEPT_WEEK_BOUNDARIES = (1, 2, 3, 7, 15, 31)
POSITION_WEEK_GROUPS = tuple(next(group for group, last in enumerate(ACCEPT_WEEK_BOUNDARIES) if week <= last)
                             for week in range(POSITION_WEEKS))
# Order is the class index in positions.S (pos_slots). Refit after the independent review (rev-pos2 H1): absences are
# counted by the NFL study's rule (a listed injured player who did not play counts, whatever the status code); frozen
# after refit round R3 on roots 2501-2508 (pos2/refit/r3/constants.json). Calibration changed only base_chance and
# accept; zero_point and reference_durability are the design's.
POSITION_CLASSES = (
    PositionClass("tackle", 637_000, 93, 110,
                  ((1, 0.226), (2, 0.269), (3, 0.6139), (7, 0.0545), (15, 0.1845), (31, 1.0))),
    PositionClass("guard", 287_000, 91, 110,
                  ((1, 0.1177), (2, 0.1401), (3, 1.0), (7, 0.0), (15, 0.0), (31, 0.1151))),
    PositionClass("center", 322_000, 91, 110,
                  ((1, 0.1778), (2, 0.2117), (3, 0.4419), (7, 0.0), (15, 0.0271), (31, 1.0))),
    PositionClass("end", 220_000, 81, 100,
                  ((1, 0.0925), (2, 0.1101), (3, 1.0), (7, 0.0), (15, 0.0), (31, 0.8354))),
    PositionClass("halfback", 1_852_000, 83, 100,
                  ((1, 0.098), (2, 0.1166), (3, 0.8052), (7, 0.023), (15, 0.0414), (31, 1.0))),
    # Slice 3: frozen after its new round 2 on the refit slice 2, absences counted by the NFL study's rule
    # (pos3/calib/nr2/constants.json; pos3/DESIGN_CHANGES.md). Calibration changed only base_chance and accept.
    PositionClass("receiver", 253_000, 78, 100,
                  ((1, 0.2932), (2, 0.349), (3, 1.0), (7, 0.0), (15, 0.0), (31, 0.9481))),
    PositionClass("tight_end", 355_000, 80, 100,
                  ((1, 0.1076), (2, 0.1281), (3, 0.5404), (7, 0.0), (15, 0.0), (31, 1.0))),
    PositionClass("fullback", 148_000, 85, 105,
                  ((1, 0.2179), (2, 0.2594), (3, 1.0), (7, 0.0043), (15, 0.0531), (31, 0.1907))),
    PositionClass("defensive_tackle", 227_000, 80, 100,
                  ((1, 0.1443), (2, 0.1718), (3, 0.582), (7, 0.0), (15, 0.0111), (31, 1.0))),
    PositionClass("linebacker", 315_000, 79, 100,
                  ((1, 0.1493), (2, 0.1778), (3, 0.7243), (7, 0.0), (15, 0.0), (31, 1.0))),
    PositionClass("cornerback", 415_000, 78, 100,
                  ((1, 0.2413), (2, 0.2872), (3, 0.7744), (7, 0.0), (15, 0.097), (31, 1.0))),
    PositionClass("safety", 316_000, 78, 100,
                  ((1, 0.2948), (2, 0.351), (3, 0.9101), (7, 0.0), (15, 0.0), (31, 1.0))),
    # b81 game outcomes (revision 5): starting values. Reference Durability = the base roster's K / P starters (85.0 /
    # 87.7, zero point 100); acceptance = the tight end's (the closest real duration mix to the specialists' long absences,
    # K 20/28/14/5/33 and P 24/15/21/0/41 percent: 1 / 2-3 / 4-7 / 8+ / rest); base_chance from the 0.8 targets with the
    # tight end's measured yield (0.110 kept per proposal) over about 48.5 offensive plays a game. Calibrated on 2501-2508.
    PositionClass("kicker", 229_000, 85, 100,
                  ((1, 0.1076), (2, 0.1281), (3, 0.5404), (7, 0.0), (15, 0.0), (31, 1.0))),
    PositionClass("punter", 99_000, 88, 100,
                  ((1, 0.1076), (2, 0.1281), (3, 0.5404), (7, 0.0), (15, 0.0), (31, 1.0))),
)
# The classes the long-franchise stability factor covers (positions.S STAB_CLASSES): slices 2 and 3's twelve.
STABILITY_POSITION_CLASSES = POSITION_CLASSES[:12]
# False is the cut-line fallback of pos2/DESIGN.md section 8: no per-carry halfback chance, weekly roll left as it is.
HALFBACK_SUPPLEMENT = True

# Long-franchise stability (pos3/DESIGN.md addendum A.2, A.4, A.6). Thirteen classes: POSITION_CLASSES in order, then
# the quarterback (its gate in clinical.S reads the thirteenth factor).
STABILITY_MODES = {"off": 0, "year": 1, "adaptive": 2}
STABILITY_MODE = "adaptive"
STABILITY_CLASS_NAMES = tuple(position.name for position in STABILITY_POSITION_CLASSES) + ("quarterback",)
QUARTERBACK_ZERO_POINT = 100        # the quarterback tables scale with max(0, 100 - Durability)
STABILITY_ZERO_POINTS = tuple(position.zero_point for position in STABILITY_POSITION_CLASSES) + (QUARTERBACK_ZERO_POINT,)
# R per class: the league mean of max(0, K - Durability) over depth-chart starters (stored position in the class,
# stored depth rank below the starter count) at the confirmed calibration. Measured by order S0 on the slice 3
# confirmation candidate seasons, roots 64001 to 64004, 2026 and 2027, Durability from each season's signed save
# (pos3/work/stability/reference.py, reference.json, reference.txt).
# R and STABILITY_CALIBRATION below are one pair: re-measure STABILITY_CALIBRATION on the same roster in the same commit
# whenever R is re-measured (test_b81_stability_roster_refs pins the pair). STABILITY_REFERENCE_ROSTER is the roster of
# the seasons R was measured on (reference.json sources: ROST body 70813bd9, executable e714aecf).
STABILITY_REFERENCE = (17.627, 18.847, 18.803, 19.526, 17.703, 22.138, 20.803, 21.261, 20.343, 20.551, 23.144, 21.840,
                       25.807)
STABILITY_REFERENCE_ROSTER = "70813bd95d1265b40009fb611569e2e1ffcce02bf17a5f73476e8f55ffa3d157"
STABILITY_YEAR_SLOPE = 0.055        # mode "year": the supplement's measured 24 to 25 percent over four offseasons
STABILITY_SEASONS = 10              # stab_year entries by season index; later seasons use the last
STABILITY_CLASSES_OFF = ()          # class names left at 1.0 by the tracking gate (adaptive mode only)
# stab_class in stability.S, by stored position QB K P WR CB FS SS HB FB TE OLB ILB C G T DT DE (0xFF: not counted).
STABILITY_POSITION_CLASS = (12, None, None, 5, 10, 11, 11, 4, 7, 6, 9, 9, 2, 1, 0, 8, 3)
# The references follow the roster on the disc (stability review rev-pos3/REVIEW_STABILITY.md, Medium finding). R above
# is the level of one roster, the base disc's (ROST body sha256 70813bd9). A disc built with another roster (a player's
# edits, a total conversion, a roster update) would otherwise get a step at season 3 that is the roster difference, not
# drift. So the Studio measures each class's static statistic on the disc's own roster with stability.S's starter rule
# (clubs 0-31, listed players, stored position in the class, stored depth rank below the count; mean of
# max(0, K - Durability)) and writes R x static(disc) / static(calibration roster) per class. STABILITY_CALIBRATION is
# that static statistic of roster 70813bd9 as (sum, starters) per class; on that roster every reference is exactly R.
STABILITY_CALIBRATION_ROSTER = "70813bd95d1265b40009fb611569e2e1ffcce02bf17a5f73476e8f55ffa3d157"
STABILITY_CALIBRATION = ((1077, 64), (1253, 64), (576, 32), (1210, 64), (1060, 64), (2168, 96), (654, 32), (385, 19),
                         (1288, 64), (2011, 96), (2147, 96), (1369, 64), (821, 32))
STABILITY_CLUBS = 32                # stability.S CLUBS
STABILITY_MAX_LISTED = 0x41         # stability.S MAX_LISTED: a larger count is not a club record
STABILITY_MIN_STARTERS = 8          # stability.S MIN_STARTERS: fewer starters leave the class at 1.0
# A derived reference outside this factor of the frozen R is a sanity failure (the Studio then installs the frozen R and
# says so). It is wide on purpose (stability review rev-pos3/REVIEW_REFS.md finding 2): the factor clamp (0.35 to 1.25)
# already limits what any reference can do, and on the shipped roster an even Durability change from about -49 to +16
# points stays inside.
STABILITY_REFERENCE_BOUND = (0.25, 4.0)


class StabilityOutOfRange(ValueError):
    """The roster was measured, but a derived reference is outside STABILITY_REFERENCE_BOUND x R."""


def stability_starters(clubs) -> tuple[tuple[int, int], ...]:
    """stability.S's walk over a roster at rest: (sum of max(0, K - Durability), starters) for each of the 13 classes.

    ``clubs`` holds the 32 clubs in club-table order, each a sequence of (stored position, stored depth rank, Durability)
    for the players on its list, in list order. Raises ValueError where the walk would leave every factor at 1.0."""
    clubs = list(clubs)
    if len(clubs) != STABILITY_CLUBS:
        raise ValueError(f"The stability walk needs {STABILITY_CLUBS} clubs, not {len(clubs)}")
    at = LABELS["stab_starters"]
    starters = _TEMPLATE[at:at + len(STABILITY_POSITION_CLASS)]
    sums, counts = [0] * len(STABILITY_CLASS_NAMES), [0] * len(STABILITY_CLASS_NAMES)
    for club in clubs:
        club = list(club)
        if len(club) > STABILITY_MAX_LISTED:
            raise ValueError(f"A club lists {len(club)} players; the stability walk stops above {STABILITY_MAX_LISTED}")
        for position, rank, durability in club:
            if not 0 <= position < len(STABILITY_POSITION_CLASS) or STABILITY_POSITION_CLASS[position] is None:
                continue
            if rank >= starters[position]:
                continue
            index = STABILITY_POSITION_CLASS[position]
            sums[index] += max(0, STABILITY_ZERO_POINTS[index] - durability)
            counts[index] += 1
    return tuple(zip(sums, counts))


def stability_reference_for(starters) -> tuple[float, ...]:
    """R x static(roster) / static(calibration roster) per class, from stability_starters() of the disc's roster.

    A class with the calibration roster's exact statistic keeps its frozen R, so that roster builds the executable
    unchanged. So does a class the game leaves at 1.0 (no starters, 1 to 7 starters, or every starter at or above K: a
    zero sum); the other classes are still derived. Raises ValueError for a league with no starters in any class or a
    class mean that is not finite or above K, and StabilityOutOfRange for a derived reference outside
    STABILITY_REFERENCE_BOUND x R."""
    from fractions import Fraction
    import math

    starters = tuple(tuple(row) for row in starters)
    if len(starters) != len(STABILITY_CLASS_NAMES):
        raise ValueError("The stability statistic needs thirteen classes")
    if not any(count > 0 for _, count in starters):
        raise ValueError("The roster has no starters in any class")
    low, high = STABILITY_REFERENCE_BOUND
    out = []
    for name, zero, frozen, (total, count), (total0, count0) in zip(
            STABILITY_CLASS_NAMES, STABILITY_ZERO_POINTS, STABILITY_REFERENCE, starters, STABILITY_CALIBRATION):
        if count < 0:
            raise ValueError(f"The {name} starter count is negative")
        if count == 0:
            out.append(frozen)
            continue
        mean = total / count
        if not (math.isfinite(mean) and 0 <= mean <= zero):
            raise ValueError(f"The {name} mean of K - Durability ({mean!r}) is out of range")
        if (total, count) == (total0, count0) or count < STABILITY_MIN_STARTERS or total == 0:
            out.append(frozen)
            continue
        value = float(Fraction(frozen) * Fraction(total) * count0 / (Fraction(count) * total0))
        if not (math.isfinite(value) and low <= value / frozen <= high):
            raise StabilityOutOfRange(f"The {name} reference {value:.3f} is outside {low} to {high} times {frozen}")
        out.append(value)
    return tuple(out)

# These native checks cover the master Injury option, selector stack contract, switch tables and shared constants.
# Four routines are also pinned independently before they are linked into the reserved space.
_NATIVE_ABI = (
    (0x62550, 44, 'injury mode test and four destinations',
     'c6cfcfe1ffe83f092bd149f3edbfc6568925af14e3ab224b91b83d6ab9a74099'),
    (0x625a0, 37, 'master Injury slider predicate',
     '3b81eb41fd08a60f9d233fc9a0ec59842de64c69e80e3b7cba8f3b3f16fbd267'),
    (0x102580, 760, 'primary patient selector, base health writer and stack return',
     'e0228d5cfdb2607aa84e5118683ec7c69369f3ea635ea8d40d20126e41fac702'),
    (0x102878, 49, 'four position handlers and all 33 slot categories',
     '703c1a5985b517f6d9837aab65db8fd4c0becf6c93461b4ba4a7fc88a6bfba1d'),
    (0x1028b0, 82, 'scheduled injury entry with both stack returns',
     '4e5d79a90866054543c2d0684873e1f3579fd065ef2219615087282bbeaae2fb'),
    (0x4e6d10, 4, 'shared default QB entry probability',
     '0b9d79ff0fc4d0a77ef398763bbe45c445501e826219f2b6a1aa709411ab631d'),
    (0x4f6b48, 4, 'stock outer gate multiplier',
     '2bf14e785577603fda60476e5e5cfd313b95b39166647c4fa6b0b00fcd6d46b3'),
)

# Each relocation names an instruction field in the local fragment, its native addressing mode and exact target.
# pos_descriptor and pos_duration are slice 2's second copies of the first two; their fields resolve to the same
# shared group, weeks and private generator.
_LOCAL_FUNCTIONS = (
    ('descriptor', 0x102580, 139, '72437c36a4e2e8ed98c44491a98ce91ad5f740b745890ec5b0cac7c90c6ef445', (
        (31, True, 'group', 0x0),
        (38, True, 'stock', 0x13e260),
        (79, False, 'private_rng', 0x0),
        (102, True, 'stock', 0x48b90),
    )),
    ('duration', 0x10278b, 93, 'ba50cb26a9df3db43765d2ef631eae897c4da66abe0f07f7d83742244a57060b', (
        (16, True, 'stock', 0x10286e),
        (32, True, 'weeks', 0x0),
        (67, False, 'private_rng', 0x0),
        (74, True, 'stock', 0x48b50),
    )),
    ('group', 0x13e420, 157, '6d3ba41c638463ff7b5f7313ef4c3ac6ba8c7081b47301fc64c26522b00adfc8', (
        (11, False, 'private_rng', 0x0),
        (16, True, 'stock', 0x48b50),
        (38, True, 'stock', 0x13e260),
        (46, False, 'private_rng', 0x0),
        (54, True, 'stock', 0x48b50),
        (107, True, 'stock', 0x13e260),
        (115, False, 'private_rng', 0x0),
        (123, True, 'stock', 0x48b50),
    )),
    ('weeks', 0x13dfe0, 421, '52f80473ec83d1872c8a7c8e7bd346a5ddb5fd8697176ac1f3c66e5900f587f5', (
        (53, False, 'private_rng', 0x0),
        (58, True, 'stock', 0x48b90),
        (223, False, 'private_rng', 0x0),
        (228, True, 'stock', 0x48b90),
        (385, True, 'stock', 0x13dd50),
        (411, True, 'stock', 0x13dd50),
    )),
)
_LOCAL_FUNCTIONS += tuple((copy,) + row[1:] for copy, row in zip(("pos_descriptor", "pos_duration"), _LOCAL_FUNCTIONS))


def _checked(read_game, at, size, label, expected):
    content = read_game(at, size)
    if len(content) != size or sha256(content).hexdigest() != expected:
        raise ValueError(f"Unrecognized native quarterback injury input: {label} at {at:#x}")
    return content


def check_native_sources(read_game: Callable[[int, int], bytes]) -> None:
    """Verify the original selector's indirect tables, slider gate and return ABI on this physical image."""
    for at, size, name, pin in _NATIVE_ABI:
        _checked(read_game, at, size, name, pin)


def _set32(bank, offset, value):
    struct.pack_into("<I", bank, offset, value & 0xFFFFFFFF)


def _rate(rate):
    if type(rate) is not int or not 0 <= rate <= RATE_DENOMINATOR:
        raise ValueError("Quarterback injury chance must be a whole number from 0 to 100,000")
    return rate


def _configure_tables(bank, rate, passing_level=None, gains=None):
    # The health slider scales these 31-bit thresholds again in the native handler. Sacks and escapes carry 4x exposure.
    # QB_CHANCE_SCALE (combined calibration lever 2) multiplies these two quarterback tables only: the Studio's rate
    # stays 310 for Realistic, Custom X still scales every class by X/0.310, and the twelve position classes keep theirs.
    for label, factor in (("ordinary_thresholds", 1), ("special_thresholds", 4)):
        chance = rate / RATE_DENOMINATOR * QB_CHANCE_SCALE
        values = (2 * chance * factor * max(0, 100 - d) / (100 - REFERENCE_DURABILITY) * (1 << 31)
                  for d in range(256))
        struct.pack_into("<256f", bank, LABELS[label], *values)
    level = PASSING_LEVEL if passing_level is None else passing_level
    base, elite, other = (BASE_GAIN, ELITE_GAIN, OTHER_GAIN) if gains is None else gains
    start = 0
    for end, threshold in LENGTH_ACCEPT:
        count = end + 1 - start
        struct.pack_into(f"<{count}I", bank, LABELS["length_thresholds"] + 4 * start, *([threshold] * count))
        start = end + 1
    for accuracy in range(101):
        position = min(1.0, max(0.0, (accuracy - 92) / 6))
        gain = level * (base + elite * position**4)
        struct.pack_into("<f", bank, GAIN_TABLE + 4 * accuracy, gain)
    struct.pack_into("<ff", bank, GAIN_CONSTANTS, .77, level * other)
    _configure_positions(bank, rate)
    _configure_stability(bank, rate)


def position_accept_thresholds(position):
    """The six acceptance thresholds by week group on the 31-bit scale; 0x80000000 keeps every diagnosis."""
    if tuple(last for last, _ in position.accept) != ACCEPT_WEEK_BOUNDARIES:
        raise ValueError(f"The {position.name} acceptance table must end its runs at weeks {ACCEPT_WEEK_BOUNDARIES}")
    if not all(0 <= probability <= 1 for _, probability in position.accept):
        raise ValueError(f"Invalid acceptance probability for {position.name}")
    return [round(probability * (1 << 31)) for _, probability in position.accept]


def position_accept_by_week(position):
    """The threshold the native check uses for assigned weeks 0 to 31 (weeks above 31 use week 31's)."""
    groups = position_accept_thresholds(position)
    return [groups[group] for group in POSITION_WEEK_GROUPS]


def _configure_positions(bank, rate):
    # E[class] = pos_scale x Injury slider in the native check; the chance per exposed play is E x (K - Durability).
    for index, position in enumerate(POSITION_CLASSES):
        scale = 2 * position.base_chance / POSITION_SCALE * (rate / DEFAULT_RATE)
        scale = scale / (position.zero_point - position.reference_durability) * (1 << 31)
        if position.name == "halfback" and not HALFBACK_SUPPLEMENT:
            scale = 0.0
        struct.pack_into("<f", bank, LABELS["pos_scale"] + 4 * index, scale)
        struct.pack_into("<I", bank, LABELS["pos_zero"] + 4 * index, position.zero_point)
        groups = len(ACCEPT_WEEK_BOUNDARIES)
        struct.pack_into(f"<{groups}I", bank, LABELS["pos_accept"] + 4 * groups * index,
                         *position_accept_thresholds(position))
    bank[LABELS["pos_enabled"]] = 1 if rate > 0 else 0


def stability_year_factors(slope=STABILITY_YEAR_SLOPE):
    """Mode "year": 1.0 at season index 0 and 1, 1 / (1 + slope x (index - 0.5)) at 2, 3 and 4, index 4's after."""
    values = [1.0, 1.0] + [1 / (1 + slope * (index - 0.5)) for index in (2, 3, 4)]
    return tuple(values + [values[-1]] * (STABILITY_SEASONS - len(values)))


def _configure_stability(bank, rate, *, mode=None, reference=None, classes_off=None, slope=None):
    mode = STABILITY_MODE if mode is None else mode
    reference = STABILITY_REFERENCE if reference is None else tuple(reference)
    classes_off = STABILITY_CLASSES_OFF if classes_off is None else tuple(classes_off)
    slope = STABILITY_YEAR_SLOPE if slope is None else slope
    if mode not in STABILITY_MODES:
        raise ValueError(f"Unknown stability mode {mode!r}")
    if len(reference) != len(STABILITY_CLASS_NAMES) or not all(
            isinstance(value, (int, float)) and 0 < value < 256 for value in reference):
        raise ValueError("The stability reference needs thirteen positive values")
    if not set(classes_off) <= set(STABILITY_CLASS_NAMES):
        raise ValueError(f"Unknown stability classes {sorted(set(classes_off) - set(STABILITY_CLASS_NAMES))}")
    if not 0 <= slope < 1:
        raise ValueError("The stability year slope must be from 0 to 1")
    struct.pack_into(f"<{len(reference)}f", bank, LABELS["stab_reference"], *reference)
    bank[LABELS["stab_zero"]:LABELS["stab_zero"] + len(STABILITY_ZERO_POINTS)] = bytes(STABILITY_ZERO_POINTS)
    struct.pack_into(f"<{STABILITY_SEASONS}f", bank, LABELS["stab_year"], *stability_year_factors(slope))
    off = {STABILITY_CLASS_NAMES.index(name) for name in classes_off}
    for position, index in enumerate(STABILITY_POSITION_CLASS):
        bank[LABELS["stab_class"] + position] = 0xFF if index is None or index in off else index
    bank[LABELS["stab_mode"]] = 0 if rate == 0 else STABILITY_MODES[mode]


def _link_authored(bank_va: int, sim_code_va: int, sim_data_va: int, depth: int) -> bytearray:
    from . import nfl2k5_sim_realism as sim

    origins = {
        "stock": 0, "literal": 0, "bank": bank_va, "sim_data": sim_data_va,
        "depth": depth,
        "pass_converter": sim_code_va + sim.label_offsets()["pass_scale"],
        "red_zone_line": sim_code_va + sim.QB_BONUS_RZ_OFF,
        "mix_slope": sim_code_va + sim.MIX_QB_SLOPE_OFF, "mix_bias": sim_code_va + sim.MIX_BIAS_OFF,
    }
    bank = bytearray(_TEMPLATE)
    for offset, relative, family, addend in _RELOCATIONS:
        target = origins[family] + addend
        _set32(bank, offset, target - (bank_va + offset) if relative else target)
    return bank


def bank_bytes(read_game: Callable[[int, int], bytes], bank_va: int, sim_code_va: int, sim_data_va: int,
               lineup_va: int | None = None, *, rate: int = DEFAULT_RATE, marker: bytes = b"",
               reference=None, passing_level: float | None = None, gains: tuple[float, float, float] | None = None) -> bytes:
    """Link against the installed simulator, optional lineup owner and four verified local functions."""
    from . import nfl2k5_lineup_roles as roles

    _rate(rate)
    if not isinstance(marker, bytes) or len(marker) not in (0, MARK_SIZE):
        raise ValueError(f"An installed quarterback settings record requires {MARK_SIZE} bytes")
    addresses = (bank_va, sim_code_va, sim_data_va)
    if lineup_va is not None:
        addresses += (lineup_va,)
    for address in addresses:
        if type(address) is not int or not 0 < address <= 0xFFFFFFFF - CODE_SIZE:
            raise ValueError("The quarterback runtime needs valid 32-bit executable addresses")
    check_native_sources(read_game)
    recovery = lineup_va is not None and rate > 0
    depth = lineup_va + 0x455 if recovery else roles.AUTO_DEPTH
    bank = _link_authored(bank_va, sim_code_va, sim_data_va, depth)
    for name, at, size, pin, fields in _LOCAL_FUNCTIONS:
        offset = LABELS[name]
        bank[offset:offset + size] = _checked(read_game, at, size, name, pin)
        for field, relative, symbol, addend in fields:
            target = addend if symbol == "stock" else bank_va + LABELS[symbol] + addend
            where = offset + field
            _set32(bank, where, target - (bank_va + where + 4) if relative else target)
    _configure_tables(bank, rate, passing_level, gains)
    if reference is not None:       # the disc roster's references (stability_reference_for); None keeps the frozen R
        _configure_stability(bank, rate, reference=reference)
    if not recovery:
        start, end = LABELS["depth_hook"], LABELS["match_hook"]
        bank[start:end] = b"\xc3" + b"\xcc" * (end - start - 1)
    if marker:
        bank[MARK_OFFSET:MARK_OFFSET + len(marker)] = marker
    return bytes(bank)


def _call(at, destination, width=5):
    return (b"\xe8" + struct.pack("<I", (destination - at - 5) & 0xFFFFFFFF)).ljust(width, b"\x90")


def edits(bank_va: int, sim_code_va: int, sim_data_va: int, lineup_va: int | None = None,
          *, rate: int = DEFAULT_RATE, rb_va: int | None = None,
          completion_base: int | None = None) -> tuple[tuple[str, int, bytes, bytes], ...]:
    """Return (name, virtual address, expected physical instruction/data, installed bytes) for every external edit.

    rb_va is the running-back owner's installed weekly entry (its cave), when that owner is installed. With a rate
    above zero its jump at the weekly tick is the expected physical bytes and the game's own tail is installed.
    """
    from . import nfl2k5_sim_realism as sim

    _rate(rate)
    if rb_va is not None and (type(rb_va) is not int or not 0 < rb_va <= 0xFFFFFFFF):
        raise ValueError("The running-back weekly entry needs a valid 32-bit executable address")
    result = [(name, at, _call(at, stock), _call(at, bank_va + LABELS[label]))
              for name, at, stock, label in _FIXED_CALLS]
    result.append(("contest", CONTEST_SITE, bytes.fromhex("8b15a071a900"),
                   _call(CONTEST_SITE, bank_va + LABELS["contest"], 6)))
    result.append(("completion_base", COMPLETION_BASE_SITE, struct.pack("<I", COMPLETION_BASE[0]),
                   struct.pack("<I", COMPLETION_BASE[1] if completion_base is None else completion_base)))
    physical = sim.code_for(sim_code_va, sim_data_va)
    for label, offset in (("slope", 0x38), ("bias", 0x3E), ("flat", 0x62)):
        at = sim_code_va + offset
        result.append((label, at, physical[offset:offset + 6], _call(at, bank_va + LABELS[label], 6)))
    result.append(("completed_pass", COMPLETION_SITE, _call(COMPLETION_SITE, sim_code_va + sim.label_offsets()["pass_scale"]),
                   _call(COMPLETION_SITE, bank_va + LABELS["route_completed_pass"])))
    for label, offset, value in (("MIX_BIAS", sim.MIX_BIAS_OFF, 9.0), ("MIX_QB_SLOPE", sim.MIX_QB_SLOPE_OFF, .16)):
        result.append((label, sim_code_va + offset, physical[offset:offset + 4], struct.pack("<f", value)))
    if lineup_va is not None and rate > 0:
        at = lineup_va + 0x44B
        result.append(("recovery", at, _call(at, lineup_va + 0x455), _call(at, bank_va + LABELS["depth_hook"])))
    if rb_va is not None and rate > 0 and HALFBACK_SUPPLEMENT:
        jump = b"\xe9" + struct.pack("<I", (rb_va - WEEKLY_HALFBACK_SITE - 5) & 0xFFFFFFFF)
        result.append(("weekly_halfback", WEEKLY_HALFBACK_SITE, jump, WEEKLY_HALFBACK_ORIGINAL))
    return tuple(result)


class PreviousLevers:
    """This revision's bank and edits with an earlier template's passing levels and completion operand (PREVIOUS_LEVERS),
    so an install that template wrote is recognised, reversed exactly and upgraded."""

    MARK_SIGNATURE = MARK_SIGNATURE

    def __init__(self, name):
        self.__name__ = name
        self.LABELS = LABELS
        self._level, self._operand, self._gains = PREVIOUS_LEVERS[name]

    def bank_bytes(self, *args, **options):
        return bank_bytes(*args, passing_level=self._level, gains=self._gains, **options)

    def edits(self, *args, **options):
        return edits(*args, completion_base=self._operand, **options)


# Generated from tools/qb_sim_injuries by build.py.
_TEMPLATE = b''.join((
    bytes.fromhex('50a19c71a90085c074038b4008870424ff742410ff742410ff742410e8ac281000e9fcffffff9090'),
    bytes.fromhex('90909083e4f00fae0424898c2400020000837934000f85e60100008b359c71a90085f60f84d80100'),
    bytes.fromhex('0083bedc000000000f85cb0100008b6e0885ed0f84c00100008b9424000200003b6a240f85b00100'),
    bytes.fromhex('00807d35000f85a6010000f64523800f859c010000f64527700f8592010000e89c25060085c00f84'),
    bytes.fromhex('850100008b3da071a90085ff0f84770100008b0d1829b70085c90f84690100008b491c8b068b1729'),
    bytes.fromhex('c829ca3d8c3c00000f875301000081fa8c3c00000f874701000039d00f843f0100007201928b0db8'),
    bytes.fromhex('76e5008b1db476e5003b050000000075183b150000000075103b0d0000000075083b1d0000000074'),
    bytes.fromhex('5ce8fcffffffa300000000891500000000890d00000000891d00000000c1c01031d03531494251e8'),
    bytes.fromhex('fe00000031c8c1c31031d8e8f20000003305a8fce500e8e70000003305b0fce500e8dc000000a300'),
    bytes.fromhex('000000c7050000000000000000ff0500000000a10000000069c0b979379e030500000000e8b10000'),
    bytes.fromhex('0089c33545544147e8a500000025ffffff7fa3000000000fb64d3bbacc050000ff05000000008b84'),
    bytes.fromhex('2400020000817828078a10007511ff0d00000000ff0500000000bacc090000d9048ad80d0402e600'),
    bytes.fromhex('d80d30000000db0500000000ded9dfe0f6c4017434ff050000000089d835314e454ce83b000000d1'),
    bytes.fromhex('e85089d8353154414ee82c00000089c2b900000000e8dc8b04006a00e83b000000e8fcffffff0fae'),
    bytes.fromhex('0c248ba42400020000619d8d642404c20c0089c2c1ea1031d069c06bcaeb8589c2c1ea0d31d069c0'),
    bytes.fromhex('35aeb2c289c2c1ea1031d0c3'),
    bytes(139),
    bytes.fromhex('8b7c2410a19c71a90089442414c7442418'),
    bytes(97),
    bytes.fromhex('89d83dff0000000f876a2810008b54243c3b1485cc0d00000f836a281000ff0500000000e9fcffff'),
    bytes.fromhex('ff'),
    bytes(3650),
    b'\xcc' * 52,
    bytes.fromhex('803db0060000000f84850200008b9c2404020000837b1c000f8574020000837b34000f856a020000'),
    bytes.fromhex('e89c25060085c00f845d0200008b9c24040200008b359c71a90085f60f84480200008b3da071a900'),
    bytes.fromhex('85ff0f843a0200008b0d1829b70085c90f842c0200008b491c85c90f84210200008b068b1729c829'),
    bytes.fromhex('ca3d8c3c00000f870e02000081fa8c3c00000f870202000039d00f84fa0100007201928b0db876e5'),
    bytes.fromhex('008b2db476e5003b050000000075183b150000000075103b0d0000000075083b2d00000000745ce8'),
    bytes.fromhex('fcffffffa300000000891500000000890d00000000892d00000000c1c01031d035504f5332e81002'),
    bytes.fromhex('000031c8c1c51031e8e8040200003305a8fce500e8f90100003305b0fce500e8ee010000a3000000'),
    bytes.fromhex('00c7050000000000000000ff0500000000ff0500000000a10000000069c0b979379e030500000000'),
    bytes.fromhex('e8bd010000a3000000003550475432e8ae01000025ffffff7fa30000000031c9d9048d5c040000d8'),
    bytes.fromhex('0d0402e60083f90c7307d80c8d00000000df3d00000000a1000000008b150400000085d2740b7807'),
    bytes.fromhex('b8ffffffffeb0231c089048d000000004183f90e72ba31ed0fb604ad3d06000089f185c0740289f9'),
    bytes.fromhex('83b9dc000000000f85c30000000fb604ad3e0600008b54810885d20f84af000000f742200000c0bf'),
    bytes.fromhex('0f85a2000000f64227700f85980000000fb604ad3f06000083e003743883f8037416817b28e88110'),
    bytes.fromhex('00757d4875273b15a471a9007572eb1d8b818800000085c074668078350175608b414085c0745980'),
    bytes.fromhex('78350275530fb6423b510fb60cad3c0600008b148d9404000029c2764689d0f7248d000000005985'),
    bytes.fromhex('d275073d000000807605b8000000800fb614ad3f060000c1ea047406f7e20facd004390500000000'),
    bytes.fromhex('72142905000000004583fd1d0f8216ffffffc359ebf2890d000000000fb604ad3e060000a3000000'),
    bytes.fromhex('000fb604ad3c060000a300000000ff0485000000008d0440c1e00305cc040000a300000000a10000'),
    bytes.fromhex('000035504c4e32e826000000d1e850a10000000035504e5432e81400000089c2b900000000e8dc8b'),
    bytes.fromhex('04006a00e823000000c389c2c1ea1031d069c06bcaeb8589c2c1ea0d31d069c035aeb2c289c2c1ea'),
    bytes.fromhex('1031d0c3'),
    bytes(139),
    bytes.fromhex('8b7c2410a10000000089442414a10000000089442418'),
    bytes(93),
    bytes.fromhex('89d883f81f7605b81f0000000fb6801c0600008b54243c8b0d000000003b14810f836a281000a100'),
    bytes.fromhex('000000ff048500000000e9e42710008d76'),
    bytes(451),
    bytes.fromhex('01020303030304040404040404040505050505050505050505050505050500000c0000000d000100'),
    bytes.fromhex('0a0001000b000200090003010f000301100004000101040003010500040005000500050006000500'),
    bytes.fromhex('074006000800070002020801110008011200090113000901140009011500090116400a0118000a01'),
    bytes.fromhex('19000a011a000b0117000b011b000b011c400c0020030d000e0300'),
    b'\xcc' * 79,
    bytes.fromhex('60b90c000000c7048d000000000000803f4979f20fb605eb01000085c00f843b0100008b1db876e5'),
    bytes.fromhex('0083fb020f822c01000083f801752583fb097605bb090000008b049d94010000b90c00000089048d'),
    bytes.fromhex('000000004979f6e902010000a11829b70085c00f84f50000008b701c85f60f84ea00000031c0b919'),
    bytes.fromhex('00000089048d000000004979f6bd200000000fb68e1c01000083f9410f87c400000031db39cb7357'),
    bytes.fromhex('8b3c9e4385ff74f40fb6473583f81077eb0fb690bc01000081faff00000074dc510fb74f28c1e90a'),
    bytes.fromhex('83e1073a88cd0100005973c80fb6473b510fb68ade01000029c1730231c9010c9500000000ff0495'),
    bytes.fromhex('0000000059eba581c6f40100004d758a31c9833c8d0000000008724c833c8d00000000007442db04'),
    bytes.fromhex('8d00000000d80c8d60010000da348d00000000d91c8d000000008b048d000000003d3333b33e7305'),
    bytes.fromhex('b83333b33e3d0000a03f7605b80000a03f89048d000000004183f90d72a461c3'),
    bytes(54),
    bytes.fromhex('803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0cff'),
    bytes.fromhex('ff050a0b0b040706090902010008030100000303010102010103030102020202'),
    bytes(14),
    b'\xcc' * 1300,
    bytes.fromhex('ffffffffffffffffffffffffffffffff'),
    bytes(476),
    bytes.fromhex('ffffffffffffffffffffffffffffffff'),
    bytes(214),
    bytes.fromhex('803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0000803f0000'),
    bytes.fromhex('803f0000803f0000803f'),
    bytes(105),
    bytes.fromhex('906690'),
    bytes(3216),
    bytes.fromhex('9c605756e8fcffffff83c408619de8fcffffff9c605756e8fcffffff83c408619dc39c608d442424'),
    bytes.fromhex('505251e8fcffffff83c40c619dc7042400000000e97cb210009c60e8fcffffff619de95bb910008b'),
    bytes.fromhex('502081e20000c0bf750f8b4024a9000000700f94c00fb6c0c331c0c38b0d1829b70085c90f84ef01'),
    bytes.fromhex('00005557565383ec1489c68b511c39d00f82d301000029d03d7f3e00000f87c6010000bbf4010000'),
    bytes.fromhex('31d2f7f389d585d20f85b30100006bd8548bbb10000000893c2485ff0f849f010000398b04000000'),
    bytes.fromhex('0f859301000039b3000000000f85870100008b0db876e500398b080000000f85750100008b0db476'),
    bytes.fromhex('e500398b0c0000000f85630100008d90d75d39008b14950000000085d2740e8b154001e60085d20f'),
    bytes.fromhex('84440100000fb68e1c01000080f9410f87340100008d1c8e895c240c6bd85431c089442404895c24'),
    bytes.fromhex('108b44240c39c60f849d0000008b3e85ff0f848b0000008a473584c00f858000000031c939bccb14'),
    bytes.fromhex('0000007408418b042439c172ef390c240f84e3000000b801000000d3e0854424040f85d200000009'),
    bytes.fromhex('44240489f8e8b5feffff85c00f84bf0000008b4424108d94c8100000000fb6420889442408668b47'),
    bytes.fromhex('2866c1e80a83e007394424080f85970000008a42098a575238d00f8589000000394c24087404a801'),
    bytes.fromhex('757f83c604e957ffffffb8010000008a0c24d3e0488b7c240439f87564a10000000031c90fb6b318'),
    bytes.fromhex('00000089f239ee74388b35000000008b8b14000000890cf5000000008d7e01893d000000008814f5'),
    bytes.fromhex('04000000668b512880e6e389eec1e60a09f26689512840b1014583c308392c2475b284c97405a300'),
    bytes.fromhex('000000ff050000000083c4145b5e5f5dc3c35557565383ec0c8b742424837c24201f0f873d010000'),
    bytes.fromhex('6b4424205431d28990100000008b3d1829b70085ff0f84220100008b571c69442420f401000001d0'),
    bytes.fromhex('39f00f850d0100008b44242005d75d39008b04850000000085c0740da14001e60085c00f84ec0000'),
    bytes.fromhex('000fb6961c01000080fa410f87dc0000008d04968944240489342431db31ed6b4424205489442408'),
    bytes.fromhex('8b442404390424743e8b04248b1085d2742f8a4a3584c97528668b4a2866c1e90a83e107b8010000'),
    bytes.fromhex('00d3e085e80f859200000009c5438b4424088994c81400000083042404ebb98d43fe83f8067776b8'),
    bytes.fromhex('0100000088d9d3e04839e875686b6c2420548b85140000008b402085c07956250000c03f3d000040'),
    bytes.fromhex('00754ab9010000008b84cd14000000e8cbfcffff85c074354139cb75eb6b442420548d9000000000'),
    bytes.fromhex('89b00000000089b804000000a1b876e500894208a1b476e50089420c895a10ff050000000083c40c'),
    bytes.fromhex('5b5e5f5dc355575653837c24141f0f87810000006b542414548d82000000008bb21000000085f674'),
    bytes.fromhex('6c8b7c241839ba0000000075608d3cf031db8b6814668b4d2866c1e90a83e1078848188a55528850'),
    bytes.fromhex('190fb7c9ba01000000d3e209d383c00839f875d66b4424145480b81800000000740e89f1ba010000'),
    bytes.fromhex('00d3e24a39da740f6b4424145431d2899010000000eb06ff05000000005b5e5f5dc3538b5424088b'),
    bytes.fromhex('5c240c8b44241031c9890d0000000081781ce0b910007533817834587b0c00752aa180ffe50083f8'),
    bytes.fromhex('047520a1a476e50083e80883f801771339da740f89d0e8c9fbffff89d85be9c1fbffff5bc3a10000'),
    bytes.fromhex('000085c0742748a3000000008b0cc500000000668b51280fb604c504000000c1e00a80e6e309d066'),
    bytes.fromhex('894128ebd0c3'),
    b'\xcc' * 34,
    bytes.fromhex('9c60817c24245fb910000f8594000000817c2440e0b910000f8586000000817c2458587b0c00757c'),
    bytes.fromhex('833d80ffe500047573a1a476e50083e80783f8027766a1b876e5003b05000000007559a1b476e500'),
    bytes.fromhex('3b0500000000754ca11829b70085c074438b401c29c129c281f98c3c0000773481fa8c3c0000772c'),
    bytes.fromhex('39d17428720287d13b0d00000000751c3b15000000007514c70500000000ffffffffc70500000000'),
    bytes.fromhex('ffffffff619de9fcffffff'),
    b'\xcc' * 21,
    bytes.fromhex('91e30c8d4c24d083c124b901000000919c6089e181ec10020000e9fcffffff'),
    b'\xcc' * 17,
    bytes.fromhex('9c505183ec08833d80ffe500040f8597000000a1a476e50083e80783f8020f8786000000a19c71a9'),
    bytes.fromhex('0085c0747d3b68087578807d35007572f745200000c0bf7569f74524000000707560d914248b0c24'),
    bytes.fromhex('85c978563b0db8000000734ed905b8000000d8e18b0d0072a90081f90000a0417e1581f90000c842'),
    bytes.fromhex('7f0dd80dc4000000a1c8000000eb0bd80dbc000000a1c0000000d95424048b4c240439c1760addd8'),
    bytes.fromhex('89442404d9442404dec18d64240859589d8b15a071a900c385eb513fcdcccc3e0ad7a33d0000403f'),
    bytes.fromhex('295c0f3e'),
    b'\xcc' * 20,
    bytes.fromhex('9c505183ec04833d80ffe500047569a1a476e50083e80783f802775ca19c71a90085c074538b4008'),
    bytes.fromhex('85c0744c807835007546f740200000c0bf753df74024000000707534d91424833c24007e2b0fb648'),
    bytes.fromhex('42b85500000029c87e1e83f8177605b817000000890424db0424d80d8c000000d82d88000000dec9'),
    bytes.fromhex('d80d000000008d64240459589dc3cccc0000803fbc74933c9c60c60500000000008b4424243d0000'),
    bytes.fromhex('000074273d000000000f85f4000000817c2440000000000f85e6000000817c2458000000000f85d8'),
    bytes.fromhex('000000833d00000000020f85cb000000833d00000000040f85be000000a10000000083e80783f802'),
    bytes.fromhex('0f87ad000000a10000000085c00f84a00000008b581c85db0f849500000089ce29de81fe8c3c0000'),
    bytes.fromhex('0f878500000089d729df81ff8c3c0000777939fe7475b9f401000089f031d2f7f185d2756689f831'),
    bytes.fromhex('d2f7f185d2755cc6050000000001a1000000003b05000000007537a1000000003b0500000000752a'),
    bytes.fromhex('39fe720287fe3b3500000000751c3b3d000000007514c70500000000ffffffffc70500000000ffff'),
    bytes.fromhex('ffff817c242400000000740e619de9fcffffff619de9fcffffffc7050000000000000000833d0000'),
    bytes.fromhex('00000872128b442418e8fcffffff8b442414e8fcffffff619dc7042400000000e9fcffffff9c60e8'),
    bytes.fromhex('fcffffff619de9fcffffff9c803d000000000074069de9fcffffff9de9fcffffff9c803d00000000'),
    bytes.fromhex('0074069de9fcffffff9d8b1500000000c39c803d000000000074069de9fcffffff9dd80d08020000'),
    bytes.fromhex('c39c803d000000000074069de9fcffffff9dd80d0c020000c39c803d000000000074089dd80d0000'),
    bytes.fromhex('0000c39dd80d10020000c39c803d000000000074089dd80500000000c39dd80514020000c39c803d'),
    bytes.fromhex('000000000074089dd81d00000000c39dd81d14020000c3cc'),
    bytes(16),
    bytes.fromhex('c6050000000000e9fcffffff'),
    b'\xcc' * 12,
    bytes.fromhex('9c803d000000000074069de9fcffffff9de9fcffffffcccccccccccccccccccc9c83fb04723083fb'),
    bytes.fromhex('07772b83fb04751081fae57b8d0a721e81fae57b8d0aeb0e81fadb940108720e81fadb940108bb03'),
    bytes.fromhex('00000073014b9de9e4271000'),
    b'\xcc' * 20,
    bytes.fromhex('9c506a00833d80ffe500047550a1a476e50083e80783f8027743a19c71a90085c0743a8b400885c0'),
    bytes.fromhex('743380783500752df740200000c0bf7524f7402400000070751bd91424833c24007e120fb6404283'),
    bytes.fromhex('f8647709d80c8500000000eb06d80d000000008d642404589dc3'),
    b'\xcc' * 662,
    bytes.fromhex('d90500000000d81d00000000dfe0f6c441740ed9442404e8fcffffff90d95c24048b0424a3000000'),
    bytes.fromhex('0058e8fcffffffe8fcffffff908b150000000052c3'),
    b'\xcc' * 707,
))

# (field offset, PC-relative, address family, offset including ELF addend)
_RELOCATIONS = (
    (0x001d, True, 'stock', 0x1028ac),
    (0x0022, True, 'bank', 0x35bc),
    (0x0098, True, 'stock', 0x6259c),
    (0x00fb, False, 'bank', 0x2008),
    (0x0103, False, 'bank', 0x200c),
    (0x010b, False, 'bank', 0x2000),
    (0x0113, False, 'bank', 0x2004),
    (0x011a, True, 'bank', 0x18fc),
    (0x011f, False, 'bank', 0x2008),
    (0x0125, False, 'bank', 0x200c),
    (0x012b, False, 'bank', 0x2000),
    (0x0131, False, 'bank', 0x2004),
    (0x0167, False, 'bank', 0x2010),
    (0x016d, False, 'bank', 0x2014),
    (0x0177, False, 'bank', 0x2014),
    (0x017c, False, 'bank', 0x2014),
    (0x0188, False, 'bank', 0x2010),
    (0x01a3, False, 'bank', 0x2018),
    (0x01ac, False, 'bank', 0x5cc),
    (0x01b2, False, 'bank', 0x201c),
    (0x01c8, False, 'bank', 0x201c),
    (0x01ce, False, 'bank', 0x2020),
    (0x01d3, False, 'bank', 0x9cc),
    (0x01e2, False, 'bank', 0x2300),
    (0x01e8, False, 'bank', 0x2018),
    (0x01f7, False, 'bank', 0x2024),
    (0x0219, False, 'bank', 0x202c),
    (0x021e, True, 'stock', 0x48bdc),
    (0x022a, True, 'bank', 0x11fc),
    (0x036a, True, 'stock', 0x10286a),
    (0x0375, False, 'bank', 0xdcc),
    (0x037b, True, 'stock', 0x10286a),
    (0x0381, False, 'bank', 0x2028),
    (0x0386, True, 'bank', 0x39ac),
    (0x1202, False, 'bank', 0x18b0),
    (0x1229, True, 'stock', 0x6259c),
    (0x12a9, False, 'bank', 0x21f4),
    (0x12b1, False, 'bank', 0x21f8),
    (0x12b9, False, 'bank', 0x21ec),
    (0x12c1, False, 'bank', 0x21f0),
    (0x12c8, True, 'bank', 0x18fc),
    (0x12cd, False, 'bank', 0x21f4),
    (0x12d3, False, 'bank', 0x21f8),
    (0x12d9, False, 'bank', 0x21ec),
    (0x12df, False, 'bank', 0x21f0),
    (0x1315, False, 'bank', 0x21fc),
    (0x131b, False, 'bank', 0x2200),
    (0x1325, False, 'bank', 0x2200),
    (0x132b, False, 'bank', 0x2224),
    (0x1330, False, 'bank', 0x2200),
    (0x133c, False, 'bank', 0x21fc),
    (0x1346, False, 'bank', 0x2204),
    (0x135a, False, 'bank', 0x2208),
    (0x1363, False, 'bank', 0x165c),
    (0x1375, False, 'bank', 0x22d0),
    (0x137b, False, 'bank', 0x220c),
    (0x1380, False, 'bank', 0x220c),
    (0x1386, False, 'bank', 0x2210),
    (0x139c, False, 'bank', 0x2298),
    (0x13ac, False, 'bank', 0x183d),
    (0x13c9, False, 'bank', 0x183e),
    (0x13f4, False, 'bank', 0x183f),
    (0x143e, False, 'bank', 0x183c),
    (0x1445, False, 'bank', 0x1694),
    (0x1452, False, 'bank', 0x2298),
    (0x146b, False, 'bank', 0x183f),
    (0x147c, False, 'bank', 0x2208),
    (0x1484, False, 'bank', 0x2208),
    (0x1498, False, 'bank', 0x2218),
    (0x14a0, False, 'bank', 0x183e),
    (0x14a5, False, 'bank', 0x221c),
    (0x14ad, False, 'bank', 0x183c),
    (0x14b2, False, 'bank', 0x2214),
    (0x14b9, False, 'bank', 0x2228),
    (0x14c4, False, 'bank', 0x16cc),
    (0x14c9, False, 'bank', 0x2220),
    (0x14ce, False, 'bank', 0x2204),
    (0x14e0, False, 'bank', 0x2204),
    (0x14f1, False, 'bank', 0x202c),
    (0x14f6, True, 'stock', 0x48bdc),
    (0x15b4, False, 'bank', 0x2218),
    (0x15bd, False, 'bank', 0x221c),
    (0x1631, False, 'bank', 0x181c),
    (0x163b, False, 'bank', 0x2220),
    (0x1644, True, 'stock', 0x10286a),
    (0x1649, False, 'bank', 0x2214),
    (0x1650, False, 'bank', 0x2260),
    (0x1655, True, 'stock', 0x1027e4),
    (0x1909, False, 'bank', 0x22d0),
    (0x1917, False, 'bank', 0x1aeb),
    (0x1944, False, 'bank', 0x1a94),
    (0x1950, False, 'bank', 0x22d0),
    (0x197e, False, 'bank', 0x2304),
    (0x19b4, False, 'bank', 0x1abc),
    (0x19cd, False, 'bank', 0x1acd),
    (0x19dc, False, 'bank', 0x1ade),
    (0x19e9, False, 'bank', 0x2304),
    (0x19f0, False, 'bank', 0x2338),
    (0x1a05, False, 'bank', 0x2338),
    (0x1a0f, False, 'bank', 0x2304),
    (0x1a19, False, 'bank', 0x2338),
    (0x1a20, False, 'bank', 0x1a60),
    (0x1a27, False, 'bank', 0x2304),
    (0x1a2e, False, 'bank', 0x22d0),
    (0x1a35, False, 'bank', 0x22d0),
    (0x1a54, False, 'bank', 0x22d0),
    (0x3005, True, 'bank', 0x3266),
    (0x300f, True, 'depth', -0x4),
    (0x3018, True, 'bank', 0x33c1),
    (0x302c, True, 'bank', 0x3456),
    (0x3038, False, 'bank', 0x3041),
    (0x303d, True, 'stock', 0x10b27c),
    (0x3044, True, 'bank', 0x34a9),
    (0x304b, True, 'stock', 0x10b95b),
    (0x30b3, False, 'bank', 0x2430),
    (0x30c4, False, 'bank', 0x2424),
    (0x30d0, False, 'bank', 0x2420),
    (0x30e2, False, 'bank', 0x2428),
    (0x30f4, False, 'bank', 0x242c),
    (0x3167, False, 'bank', 0x2434),
    (0x31a9, False, 'bank', 0x2430),
    (0x31fe, False, 'bank', 0x2380),
    (0x3207, False, 'bank', 0x2438),
    (0x3213, False, 'bank', 0x2390),
    (0x3219, False, 'bank', 0x2434),
    (0x3220, False, 'bank', 0x23a0),
    (0x3229, False, 'bank', 0x2390),
    (0x3230, False, 'bank', 0x23a4),
    (0x3257, False, 'bank', 0x2380),
    (0x325d, False, 'bank', 0x2384),
    (0x3289, False, 'bank', 0x2430),
    (0x3335, False, 'bank', 0x2434),
    (0x335c, False, 'bank', 0x2434),
    (0x337b, False, 'bank', 0x2434),
    (0x3394, False, 'bank', 0x2420),
    (0x339a, False, 'bank', 0x2420),
    (0x33a0, False, 'bank', 0x2424),
    (0x33b9, False, 'bank', 0x238c),
    (0x33db, False, 'bank', 0x2420),
    (0x33e1, False, 'bank', 0x2430),
    (0x33ef, False, 'bank', 0x2420),
    (0x342b, False, 'bank', 0x2438),
    (0x3449, False, 'bank', 0x2430),
    (0x3451, False, 'bank', 0x2388),
    (0x346b, False, 'bank', 0x2390),
    (0x34ae, False, 'bank', 0x2390),
    (0x34b8, False, 'bank', 0x2390),
    (0x34bf, False, 'bank', 0x23a0),
    (0x34cb, False, 'bank', 0x23a4),
    (0x3545, False, 'bank', 0x2000),
    (0x3552, False, 'bank', 0x2004),
    (0x3582, False, 'bank', 0x2008),
    (0x358a, False, 'bank', 0x200c),
    (0x3592, False, 'bank', 0x2000),
    (0x359c, False, 'bank', 0x21ec),
    (0x35a7, True, 'bank', 0x301e),
    (0x35db, True, 'bank', 0x27),
    (0x3646, False, 'bank', 0x36a8),
    (0x364e, False, 'bank', 0x36a8),
    (0x366c, False, 'bank', 0x36b4),
    (0x3671, False, 'bank', 0x36b8),
    (0x3679, False, 'bank', 0x36ac),
    (0x367e, False, 'bank', 0x36b0),
    (0x373c, False, 'bank', 0x375c),
    (0x3742, False, 'bank', 0x3758),
    (0x374a, False, 'bank', 0x3d80),
    (0x3764, False, 'bank', 0x236c),
    (0x376e, False, 'stock', 0xec00c),
    (0x3775, False, 'stock', 0x10b95f),
    (0x3783, False, 'stock', 0x10b9e0),
    (0x3791, False, 'stock', 0xc7b58),
    (0x379d, False, 'stock', 0xe576a0),
    (0x37aa, False, 'stock', 0xe5ff80),
    (0x37b6, False, 'stock', 0xe576a4),
    (0x37c7, False, 'stock', 0xb72918),
    (0x3819, False, 'bank', 0x236c),
    (0x381f, False, 'stock', 0xe576b8),
    (0x3825, False, 'bank', 0x2000),
    (0x382c, False, 'stock', 0xe576b4),
    (0x3832, False, 'bank', 0x2004),
    (0x3840, False, 'bank', 0x2008),
    (0x3848, False, 'bank', 0x200c),
    (0x3850, False, 'bank', 0x2000),
    (0x385a, False, 'bank', 0x21ec),
    (0x3866, False, 'stock', 0xec00c),
    (0x386f, True, 'bank', 0x301e),
    (0x3876, True, 'stock', 0x10b27c),
    (0x387c, False, 'bank', 0x2390),
    (0x3886, False, 'stock', 0xe576a4),
    (0x3892, True, 'bank', 0x3068),
    (0x389b, True, 'bank', 0x3068),
    (0x38a4, False, 'bank', 0x38ad),
    (0x38a9, True, 'stock', 0x10b27c),
    (0x38b0, True, 'bank', 0x34a9),
    (0x38b7, True, 'stock', 0xec008),
    (0x38be, False, 'bank', 0x236c),
    (0x38c7, True, 'bank', -0x4),
    (0x38cd, True, 'stock', 0x1028ac),
    (0x38d4, False, 'bank', 0x236c),
    (0x38dd, True, 'bank', 0x35ec),
    (0x38e4, False, 'stock', 0xa971a0),
    (0x38ec, False, 'bank', 0x236c),
    (0x38f5, True, 'bank', 0x36cc),
    (0x38fc, False, 'bank', 0x3968),
    (0x3904, False, 'bank', 0x236c),
    (0x390d, True, 'bank', 0x39fc),
    (0x3914, False, 'bank', 0x396c),
    (0x391c, False, 'bank', 0x236c),
    (0x3926, False, 'mix_slope', 0x0),
    (0x392e, False, 'bank', 0x3970),
    (0x3936, False, 'bank', 0x236c),
    (0x3940, False, 'mix_bias', 0x0),
    (0x3948, False, 'bank', 0x3974),
    (0x3950, False, 'bank', 0x236c),
    (0x395a, False, 'mix_bias', 0x0),
    (0x3962, False, 'bank', 0x3974),
    (0x3968, False, 'literal', 0x3f23d70a),
    (0x396c, False, 'literal', 0x3f68f5c3),
    (0x3970, False, 'literal', 0x3ecccccd),
    (0x3974, False, 'literal', 0x41080000),
    (0x397a, False, 'bank', 0x236c),
    (0x3980, True, 'stock', 0x6c77c),
    (0x3993, False, 'bank', 0x236c),
    (0x399c, True, 'bank', 0x3cfc),
    (0x39a2, True, 'pass_converter', -0x4),
    (0x39e8, True, 'stock', 0x1027e4),
    (0x3a57, False, 'bank', 0x3b00),
    (0x3a5f, False, 'bank', 0x3d84),
    (0x3d02, False, 'stock', 0xa97200),
    (0x3d08, False, 'red_zone_line', 0x0),
    (0x3d18, True, 'bank', 0x36cc),
    (0x3d25, False, 'sim_data', 0xc),
    (0x3d2b, True, 'stock', 0x10647c),
    (0x3d30, True, 'bank', 0x39fc),
    (0x3d37, False, 'sim_data', 0xc),
)

LABELS = {
    'accept_ptr': 0x2220,
    'active': 0x236c,
    'adjust': 0x36d0,
    'before_primary': 0xd,
    'bias': 0x3933,
    'completed_catch_scale': 0x3d00,
    'contest': 0x38d1,
    'continue_capture': 0x2b,
    'depth_hook': 0x3000,
    'descriptor': 0x264,
    'duration': 0x304,
    'finished': 0x229,
    'flat': 0x394d,
    'gamecast_screen_entry': 0x3978,
    'group': 0x38a,
    'length_thresholds': 0xdcc,
    'match_entry': 0x3760,
    'match_hook': 0x3022,
    'medical': 0x38bb,
    'ordinary_thresholds': 0x5cc,
    'passing_scale': 0x3a00,
    'pos_accept': 0x16cc,
    'pos_class': 0x2214,
    'pos_club_a': 0x21f4,
    'pos_club_b': 0x21f8,
    'pos_commits': 0x2260,
    'pos_descriptor': 0x1524,
    'pos_duration': 0x15c5,
    'pos_duration_accept': 0x1622,
    'pos_effective': 0x2298,
    'pos_enabled': 0x18b0,
    'pos_hash': 0x2204,
    'pos_hits': 0x2228,
    'pos_key': 0x21fc,
    'pos_plays': 0x2224,
    'pos_sample': 0x2208,
    'pos_sampled': 0x135e,
    'pos_scale': 0x165c,
    'pos_seq': 0x2200,
    'pos_slots': 0x183c,
    'pos_week': 0x21f0,
    'pos_week_group': 0x181c,
    'pos_wide': 0x220c,
    'pos_year': 0x21ec,
    'pos_zero': 0x1694,
    'positions': 0x1200,
    'private_rng': 0x202c,
    'revise': 0x39b0,
    'route_completed_pass': 0x3990,
    'slope': 0x3919,
    'special_thresholds': 0x9cc,
    'stab_class': 0x1abc,
    'stab_count': 0x2338,
    'stab_factor': 0x22d0,
    'stab_mode': 0x1aeb,
    'stab_reference': 0x1a60,
    'stab_starters': 0x1acd,
    'stab_sum': 0x2304,
    'stab_year': 0x1a94,
    'stab_zero': 0x1ade,
    'stability': 0x1900,
    'supplement': 0x0,
    'victim_side': 0x2218,
    'victim_slot': 0x221c,
    'weeks': 0x427,
}
