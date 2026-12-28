"""Identity-preserving, dated league refresh after the pack's original imports.

This is an opt-in roster-edits directive, never a replacement for arbitrary
rosters or existing franchise saves. New players require unused create slots.
The primary index remains the identity of every existing player.

b778-eq1: a created player's gear comes from the same position's class-generator
templates (nfl2k5_equipment_fit), so a dated receiver does not stay in the zero
Face Mask 1 that retail kickers and punters wear.  Existing players' gear is
never read or written.

b778-ap1: a created player's skin, generic face, body and checked dreads bit
come from the measured headshot table (nfl2k5_created_appearance), so the 2026
players are not all the Lightest default.  A row that carries its own nonzero
skin/face/dreads is authored and wins; hair style and photo id are never touched.
"""
from __future__ import annotations

import hashlib
import datetime
from pathlib import Path

SCHEMA = "nfl2k5.roster_refresh.v1"
EXISTING_FIELDS = frozenset(("jersey", "position", "depth_rank", "depth_side"))
CONTRACT_FIELDS = frozenset(("contract_value", "contract_length", "contract_remaining",
                             "contract_type", "contract_bonus"))

# b780 b4-economy (row D6; v0.8 known issue "69 real players are on no club and not on the free agent list ... so a
# franchise may never use them", e.g. Michael Pittman, Kelvin Banks, Montez Sweat, Jaycee Horn). The dated plan lists
# every player on a 2026 injured reserve list (nflverse status RES) with his record and club, and the disc cannot seed
# the franchise's own injured reserve list (that list is made in game), so the old writer checked their identity and
# then put them on no club and on no free-agent list. In the v0.8 plan that is 81 players with records (the other 12
# records on no club are the retail legends and celebrities of the alias squads, not franchise players). Now an
# injured player rejoins his club's active roster with the contract he already has, unlocked at the overflow depth
# row, so the game's own weekly depth sort seats him by rating. A club that would go past 53 releases, to the free
# agents, the lowest-rated player at a position above the modern 53-man minimum, as the economy's smart cut-down does
# at the regular-season gate (10/28),
# taking players on small deals first so a first-round pick or a paid veteran is not cut for the 53rd spot
# (never a specialist, never a player who just rejoined); that player's contract is cleared like any unsigned free
# agent's. An injured player without a contract or a club joins the free agents.
INJURED_STATUSES = frozenset(("RES",))
# tools/franchise_economy/runtime.c cut_min (b779 rc1: 2024 53-man rosters, atlantafalcons.com 2024-08-28), by position
# code QB K P WR CB FS SS HB FB TE OLB ILB C G T DT DE; with no OLB in the league (the one-pool scheme) OLB 0 and LB 5.
CUT_MINIMUMS = (2, 1, 1, 5, 5, 2, 2, 3, 0, 3, 3, 2, 2, 3, 3, 3, 4)
# A "small deal": at most 60 a year in the record's contract units ($10,000 game; $600,000 game, $2.4M real at the
# economy's 1:4 display). Late-round rookie deals and minimum contracts are below it; first-round deals are above it.
SMALL_DEAL_PER_YEAR = 60
OVERFLOW_DEPTH_ROW = 7
# b82: the mark of the man who starts when he is healthy (row ``starts_healthy``, only on injured reserve): record byte
# +0x0F bit 4, 0 in every other record; bits 5 to 7 are the helmet type and stay. Read by "Existing Injuries" Off, which
# then keeps him on the 53. Two offline leagues, with and without it, stayed equal apart from the bit itself.
STARTER_MARK = 16
LOCK_ROLES = ("rank", "side", "kr1", "kr2", "pr")
# b780 rst2 (Q43; 11/03): the injured-reserve pass never releases a
# player the dated chart lists as a starter (rank 1 at his own slot) while another player can go, and among the rest it
# releases the deepest chart rank first (a player the chart does not list at all is the deepest).
STARTER_CHART_RANK = 1
UNLISTED_CHART_RANK = 99


def charted_ranks(rows):
    """{index: his chart rank at his own slot} from the refresh rows' dated depth chart (``depth_source``)."""
    ranks = {}
    for row in rows:
        source = row.get("depth_source") or {}
        if str(source.get("pos_rank", "")).isdigit():
            ranks[row["index"]] = int(source["pos_rank"])
        # b81 (12/22): a hurt starter drops off the day's chart, and a club's only fullback is a tight end there; the
        # row's own depth says he is the starter, so the room rule keeps him
        if (row.get("fields") or {}).get("depth_rank") == 0:
            ranks[row["index"]] = STARTER_CHART_RANK
    return ranks


# b780 rst2 (11/03: IR1 builds a full modern injured reserve): how a club that
# is over the 53-man limit because its injured players rejoined makes room. "release" is this release's policy: the
# lowest-ranked non-starters go to the free agents (_make_room). "ir" is reserved for IR1's format: the injured players
# would go on the club's injured reserve list and nobody would be released, so only _rejoin_injured's placement block and
# the caller's release bookkeeping change; _make_room is the one function the release policy lives in.
ROOM_POLICY = "release"
# b780 rst2 + IR1 (the owner: modern injured reserve in beta-80). plan["room_policy"] = "ir" keeps every injured player on his club's
# pointer list instead of releasing a healthy player for room, and marks him with the fields the game's own injuries use
# (player +0x20 bit 31 injured, bits 22..29 weeks out, +0x24 bits 28..30 status 4 = Out): a modern-IR franchise start puts
# a player who is injured four or more weeks on his club's injured reserve (off the 53, his salary still counted). A club's
# list (healthy players, injured players and practice-squad reserves) holds at most 65. Weeks: the row's ``ir_weeks``
# (17 for a player on injured reserve since week 4, else 8). Builds without modern IR keep the "release" policy.
IR_LIST_LIMIT = 65
IR_LONG_WEEKS, IR_DEFAULT_WEEKS = 4, 8
INJURED_BIT, DIAGNOSED_BIT, STATUS_OUT, STATUS_MASK, WEEKS_SHIFT = 0x80000000, 0x40000000, 0x40000000, 0x70000000, 22


def long_injury_words(word20, word24, weeks):
    """Player +0x20 / +0x24 for a player a franchise start puts on injured reserve (IR1's nfl2k5_injured_reserve_save
    long_injury_words, bit for bit).

    b81 stream-franchise I06: bit 30 (+0x20) is the diagnosed/evaluated bit retail 0xE6680 and 0x1027F0 set. Without
    it the Injuries screen 0xE66F0 answers "Being looked at by the training staff" (or "Taken to the locker room")
    no matter how many weeks are left, which is what showed for every opening-day IR player."""
    from . import nfl2k5_roster_records as rr
    rr._require(IR_LONG_WEEKS <= weeks <= 255, "a player who starts on injured reserve is out 4..255 weeks")
    return injury_words(word20, word24, weeks)


def injury_words(word20, word24, weeks):
    """The same words for any stay of 1..255 weeks: a player hurt for under four weeks stays on the 53."""
    return ((word20 & ~(0xFF << WEEKS_SHIFT) & 0xFFFFFFFF) | INJURED_BIT | DIAGNOSED_BIT | (weeks << WEEKS_SHIFT),
            (word24 & ~STATUS_MASK & 0xFFFFFFFF) | STATUS_OUT)


# b780 rst2 (coordinator 11/04, "injury type"): the game's own injury type for each marked injury. The halfword at player
# +0x28 holds the type in its low ten bits: bits 0..4 the body part group, bits 5..9 the injury within that group (bits
# 10..15 are the depth rank and side). The retail default.xbe keeps the 65 types in the table at 0x4F2D00 (16 bytes each:
# the group/index/flag word, the name, two ability multipliers); the Injury Report names an injury through it (0x21DC30,
# "injury" when the pair is not in the table) and the weekly advance (0x133BD0) only decrements the weeks, then sets the
# status from the type (0x13E190: Out when the weeks outlast the type's normal duration, or always for the broken and torn
# kinds, never for a player with no type). So the type never changes the weeks; it changes the label and keeps the
# status honest. Each row below: (group, index, name, normal duration in weeks, the first week count from which every
# position's status is Out (None: some position is never Out), the weeks above which the type ends a career (None:
# never)). The last two columns were measured natively on the v0.9 executable and roster (tests/.../InjuryTypeNativeTests).
INJURY_TYPES = (
    (8, 12, 'pulled lower back muscle', 5, 1, None),
    (8, 22, 'broken vertebrae', 8, 1, 26),
    (8, 23, 'spinal injury', 16, 1, 26),
    (9, 9, 'bruised shoulder', 8, None, None),
    (9, 7, 'pinched shoulder nerve', 4, None, None),
    (9, 14, 'hyperextended shoulder', 60, None, None),
    (9, 15, 'shoulder tendinitis', 30, None, None),
    (9, 17, 'dislocated shoulder', 30, None, None),
    (9, 23, 'broken shoulder', 3, 4, None),
    (10, 9, 'bruised bicep', 10, None, None),
    (10, 12, 'pulled bicep', 1, 2, None),
    (10, 13, 'torn bicep', 2, 3, None),
    (10, 23, 'broken arm', 6, 1, None),
    (11, 22, 'hairline arm fracture', 4, 5, None),
    (11, 23, 'broken forearm', 6, 7, None),
    (11, 24, 'fractured arm', 12, 13, None),
    (12, 21, 'sprained wrist', 10, None, None),
    (12, 23, 'broken wrist', 4, 5, None),
    (13, 9, 'bruised elbow', 3, None, None),
    (13, 7, 'pinched elbow nerve', 10, None, None),
    (13, 21, 'sprained elbow', 15, None, None),
    (13, 14, 'strained elbow ligaments', 10, None, None),
    (13, 15, 'elbow tendinitis', 30, None, None),
    (13, 16, 'hyperextended elbow', 1, 2, None),
    (13, 17, 'dislocated elbow', 6, 7, None),
    (13, 23, 'broken elbow', 4, 5, None),
    (14, 9, 'bruised hand', 3, None, None),
    (14, 22, 'broken hand', 15, None, None),
    (14, 23, 'broken hand', 4, 5, None),
    (15, 17, 'dislocated finger', 5, None, None),
    (15, 22, 'hair-line finger fracture', 15, None, None),
    (15, 23, 'broken finger', 2, None, None),
    (16, 9, 'bruised hip', 10, None, None),
    (16, 8, 'hip pointer', 3, None, None),
    (16, 23, 'broken hip', 6, 1, 8),
    (17, 9, 'deep thigh bruise', 3, None, None),
    (17, 11, 'cramps', 8, None, None),
    (17, 12, 'pulled hamstring', 4, 5, None),
    (17, 13, 'torn hamstring', 6, 1, None),
    (17, 23, 'broken thigh', 6, 1, None),
    (18, 9, 'bruised knee', 15, None, None),
    (18, 14, 'hyperextended knee', 1, 2, None),
    (18, 18, 'twisted knee', 2, 3, None),
    (18, 15, 'knee tendinitis', 2, 1, None),
    (18, 19, 'torn ACL', 16, 1, 26),
    (18, 20, 'torn MCL', 16, 1, None),
    (18, 23, 'broken kneecap', 10, 1, None),
    (19, 9, 'bruised calf', 15, None, None),
    (19, 11, 'leg cramping', 5, None, None),
    (19, 12, 'pulled calf muscle', 4, 5, None),
    (19, 13, 'torn calf muscle', 6, 7, None),
    (19, 22, 'lower leg stress fracture', 6, 7, None),
    (19, 23, 'broken leg', 6, 1, None),
    (19, 24, 'fractured leg', 16, 1, 26),
    (20, 18, 'twisted ankle', 15, None, None),
    (20, 23, 'broken ankle', 8, 1, None),
    (20, 19, 'torn achilles', 8, 1, 16),
    (20, 20, 'ruptured achilles', 16, 1, 26),
    (20, 9, 'sore ankle', 5, None, None),
    (20, 21, 'high ankle sprain', 30, None, None),
    (21, 22, 'foot stress fracture', 6, 7, 10),
    (21, 23, 'broken foot', 4, 1, None),
    (22, 23, 'broken toe', 1, 2, None),
    (22, 14, 'turf toe', 2, 3, None),
    (22, 19, 'turf toe', 8, 9, 24),
)


# b81 stream-franchise I06: nflverse's injured-reserve rows carry a body part (ir_injury), not a 2K5 diagnosis
# (ir_diagnosis is None on most rows), so the old exact-name match left 161 of 162 opening-day IR players with type
# (0,0). The Injuries screen then had no diagnosis to look up: 0x13E4C0 returned "Healthy", 0x13E550 a blank duration
# and 0xE66F0 "Being looked at by the training staff". Each body part maps to one documented game type that is always
# Out at the injury's weeks and is not career-ending before it (out_from / career_above in INJURY_TYPES).
BODY_PART_TYPES = {
    "ankle": (20, 23), "achilles": (20, 20), "calf": (19, 13), "hamstring": (17, 13),
    "knee": (18, 20), "groin": (17, 13), "quadricep": (17, 13), "quad": (17, 13),
    "shoulder": (9, 23), "back": (8, 22), "neck": (8, 23), "concussion": (8, 23),
    "thumb": (14, 23), "hand": (14, 23), "finger": (15, 23), "wrist": (12, 23),
    "elbow": (13, 23), "foot": (21, 23), "heel": (21, 23), "toe": (22, 23),
    "ribs": (8, 12), "chest": (8, 12), "abdomen": (8, 12), "pectoral": (10, 13),
    "triceps": (10, 13), "biceps": (10, 13), "bicep": (10, 13), "stinger": (9, 23),
    "illness": (17, 13),
}
GENERIC_INJURY = (17, 13)          # torn hamstring: always Out, no career cap

# merge round 3 (the witness flag: most opening-day IR rows read "torn hamstring, 8 weeks"): with a player key,
# a body part picks among a small family of believable Out types (the first is the type above, so a call without a key
# is unchanged), a row with no body part picks from the common season-ending injuries instead of the one generic type,
# and the default 8-week stay is spread over 4..12 weeks (at least IR_LONG_WEEKS, never under the type's Out threshold).
# The pick is a stable hash of the player's key, so every build writes the same diagnosis for the same player.
BODY_PART_FAMILIES = {
    "knee": ((18, 20), (18, 19), (18, 23), (18, 18)),
    "hamstring": ((17, 13), (17, 12)), "groin": ((17, 13), (17, 12)), "quadricep": ((17, 13), (17, 12)),
    "quad": ((17, 13), (17, 12)), "calf": ((19, 13), (19, 12)), "back": ((8, 12), (8, 22)),
    "ankle": ((20, 23), (19, 22)), "foot": ((21, 23), (21, 22)), "elbow": ((13, 23), (13, 17)),
    # b81 rc review (12/10): (14, 22) "broken hand" is never always Out (out_from None), so it could not be picked
    "hand": ((14, 23),), "thumb": ((14, 23),), "finger": ((14, 23),),
}
UNKNOWN_IR_TYPES = ((18, 20), (18, 19), (20, 23), (17, 13), (17, 12), (19, 13), (21, 23), (10, 23), (14, 23),
                    (9, 23), (11, 24), (8, 12), (20, 19), (19, 22))
DEFAULT_WEEKS_SPREAD = (4, 5, 6, 6, 7, 8, 8, 9, 10, 12)


def _pick(key, salt, options):
    digest = hashlib.sha256(f"{salt}:{key}".encode()).digest()
    return options[int.from_bytes(digest[:4], "little") % len(options)]


# merge round 3, item 4:
# data/nfl2k5_ir_injuries_2026.json (tools/b81/b81_ir_injuries_2026.py: ESPN's structured injury and expected return,
# nflverse weekly rosters and injury reports) holds, per gsis id, the real injury as a ``finding`` and the real absence
# in ``weeks``. Each finding lists tiers of game types that describe it (nearer meaning first); in the first tier with
# a type that is Out and not career-ending at the weeks, the writer takes the type whose normal duration (INJURY_TYPES
# column 4) is nearest the real absence, a stable hash of the player's key breaking a tie. A finding with no game body
# part (illness, undisclosed) keeps the real weeks and takes the spread's type.
IR_INJURIES_PATH = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_ir_injuries_2026.json"
REAL_INJURY_TYPES = {
    "knee_acl": (((18, 19),), ((18, 20),)), "knee_mcl": (((18, 20),), ((18, 18),)),
    "knee_patellar": (((18, 23),), ((18, 19),)),
    "knee_sprain": (((18, 20), (18, 18), (18, 14)),), "knee_meniscus": (((18, 18), (18, 20), (18, 15)),),
    "knee_surgery": (((18, 19), (18, 20), (18, 23)),),
    "knee": (((18, 19), (18, 20), (18, 18), (18, 15), (18, 14)),),
    "achilles": (((20, 20), (20, 19)),),
    "ankle_fracture": (((20, 23),),), "ankle_dislocation": (((20, 23),), ((19, 23),)),
    "ankle_surgery": (((20, 23),), ((19, 23),)), "ankle_sprain": (((20, 23), (19, 22)),), "ankle": (((20, 23), (19, 22)),),
    "leg_fracture": (((19, 23), (19, 24)),), "leg": (((19, 23), (19, 13), (19, 22)),),
    "calf": (((19, 13), (19, 12)),),
    "hamstring_tear": (((17, 13),),), "hamstring": (((17, 13), (17, 12)),),
    # no groin or quadriceps type in the game: a strain is the thigh's pulled muscle, a tear its torn one
    "groin": (((17, 12),), ((17, 13),)), "quad": (((17, 12),), ((17, 13),)), "quad_tear": (((17, 13),),),
    "hip": (((16, 23),), ((17, 13),)),
    "foot_fracture": (((21, 23), (21, 22)),), "foot": (((21, 23), (21, 22)),),
    "toe": (((22, 19), (22, 14), (22, 23)),),
    "neck_fracture": (((8, 22),),), "neck": (((8, 23), (8, 22)),), "back_disc": (((8, 23), (8, 12)),),
    "back": (((8, 12), (8, 22)),), "concussion": (((8, 23),),), "stinger": (((8, 23),),),
    "shoulder": (((9, 23),),),
    # the arm's types stand in for the upper body's muscles: a tear is the torn bicep, a strain the pulled one
    "biceps_tear": (((10, 13),),), "triceps_tear": (((10, 13),),), "pectoral_tear": (((10, 13),),),
    "biceps": (((10, 12),), ((10, 13),)), "triceps": (((10, 12),), ((10, 13),)), "pectoral": (((10, 12),), ((10, 13),)),
    "chest": (((8, 12),), ((10, 13),)), "ribs": (((8, 12),),), "abdomen": (((8, 12),),),
    "elbow": (((13, 17), (13, 23), (13, 16)),), "wrist": (((12, 23), (11, 22)),), "hand": (((14, 23),),),
}
_REAL_INJURIES = None


def real_ir_injuries():
    """{gsis id: record} of data/nfl2k5_ir_injuries_2026.json (read once). The file ships with the repo; a build that
    lost it must fail rather than quietly fall back to the spread for every player."""
    global _REAL_INJURIES
    if _REAL_INJURIES is None:
        import json
        _REAL_INJURIES = json.loads(IR_INJURIES_PATH.read_text(encoding="utf-8"))["players"]
    return _REAL_INJURIES


def real_injury_type(finding, weeks, key=None):
    """(group, index, name) of the game type closest to a real injury ``finding`` that is Out and not career-ending
    at ``weeks``, or None (no game body part for the finding, or none of its types fits those weeks)."""
    for tier in REAL_INJURY_TYPES.get(finding, ()):
        fits = [t for pair in tier for t in INJURY_TYPES
                if t[:2] == pair and t[4] is not None and weeks >= t[4] and (t[5] is None or weeks <= t[5])]
        if fits:
            break
    else:
        return None
    best = min(abs(t[3] - weeks) for t in fits)
    ties = [t for t in fits if abs(t[3] - weeks) == best]
    group, index, name = (_pick(key, "real", ties) if key is not None and len(ties) > 1 else ties[0])[:3]
    return group, index, name


def real_injury_label(record):
    """The real injury as its source says it (for the receipt): ESPN's type and detail, else nflverse's body part."""
    espn = record.get("espn") or {}
    if espn.get("type"):
        return ", ".join(x for x in (espn["type"], espn.get("detail")) if x)
    return record.get("nflverse_part") or record.get("finding")


# b81 starters (12/22: today's injuries): a row's ``injury_now`` {weeks, finding, basis} is the real state on the
# refresh day and replaces the opening-day data. The type is the finding's, never a career-ending one even after the four
# weeks a franchise start with a preseason adds; a finding the table cannot name takes the plainest type (a pulled
# back), never a random serious one.
NEUTRAL_IR_TYPES = ((8, 12),)
# the types the game lists as doubtful, questionable or out with a single week left (0x13E190; pinned natively in
# test_b81_current_injuries), so a short absence really keeps him out of the lineup
HOLDS_OUT_TYPES = frozenset((
    (8, 12), (8, 22), (8, 23), (10, 9), (10, 12), (10, 13), (10, 23), (12, 23), (13, 7), (13, 21), (13, 14), (13, 15),
    (13, 16), (13, 17), (13, 23), (16, 9), (16, 8), (16, 23), (17, 9), (17, 11), (17, 12), (17, 13), (17, 23), (18, 9),
    (18, 14), (18, 18), (18, 15), (18, 19), (18, 20), (18, 23), (19, 9), (19, 11), (19, 12), (19, 13), (19, 22),
    (19, 23), (19, 24), (20, 18), (20, 23), (20, 19), (20, 20), (20, 9), (20, 21), (21, 22), (21, 23), (22, 23),
    (22, 14), (22, 19)))


# 12/22 (today's injuries first): the absence counts more than the name. Where no type of the injury keeps a man
# out for so short a time, the nearest one of the same part of the body does.
NEAREST_IR_TYPES = {"shoulder": ((10, 12),), "hand": ((12, 23),), "elbow": ((13, 17),), "wrist": ((12, 23),)}


def current_injury_type(finding, weeks, key=None):
    """(group, index, name) for a current injury of ``weeks`` weeks: the finding's own type where one keeps him out that
    long, else the nearest (NEAREST_IR_TYPES), else None. Only a finding the table cannot name takes the neutral type."""
    tiers = REAL_INJURY_TYPES.get(finding) or (NEUTRAL_IR_TYPES,)
    for tier in (*tiers, *((NEAREST_IR_TYPES[finding],) if finding in NEAREST_IR_TYPES else ())):
        fits = [t for pair in tier for t in INJURY_TYPES
                if t[:2] == pair and (t[5] is None or weeks + IR_LONG_WEEKS < t[5])
                and (t[:2] in HOLDS_OUT_TYPES or t[4] is not None and weeks >= t[4])]
        if fits:
            break
    else:
        return None
    best = min(abs(t[3] - weeks) for t in fits)
    ties = [t for t in fits if abs(t[3] - weeks) == best]
    return (_pick(key, "now", ties) if key is not None and len(ties) > 1 else ties[0])[:3]


def opening_ir_injury(row, key):
    """(weeks, (group, index, name) or None, real record or None) for an opening-day IR player of the plan.

    Real data (real_ir_injuries, by gsis id) gives the weeks and the type; a row's own full 2K5 diagnosis still wins
    when it fits those weeks. A player with no real data keeps the f7ac2dd90 spread (ir_stay + injury_type)."""
    now = row.get("injury_now")
    if now:
        weeks = int(now["weeks"])
        choice = current_injury_type(now.get("finding"), weeks, key)
        if choice is None:
            from . import nfl2k5_roster_records as rr
            rr._require(False, f"no injury type holds {now.get('finding')} at {weeks} weeks")
        return weeks, choice, now
    real = real_ir_injuries().get(row.get("gsis_id") or "")
    part, diagnosis = row.get("ir_injury"), row.get("ir_diagnosis")
    if real is None:
        weeks = max(IR_LONG_WEEKS, min(255, ir_stay(key, int(row.get("ir_weeks") or IR_DEFAULT_WEEKS))))
        # b81 rc review (12/10): as the real path below, a stay shorter than every type of the row's body part
        # is Out for (the spread's 4 weeks for a calf, elbow, hand, thumb, wrist or finger: their types are Out from 5)
        # is lengthened to the first week one of them is, rather than given another body part's type
        weeks = part_out_weeks(part, weeks)
        return weeks, injury_type(part, weeks, diagnosis, key=key), None
    weeks = max(IR_LONG_WEEKS, min(255, int(real["weeks"])))
    finding = real.get("finding")
    if finding in REAL_INJURY_TYPES:
        # a real absence shorter than every type of the injury is Out for (a 4-week calf strain: the pulled calf is
        # Out from 5) is lengthened to the first week one of them is, rather than given another body part's type
        weeks = next((w for w in range(weeks, 256) if real_injury_type(finding, w) is not None), weeks)
    choice = None
    if diagnosis:
        choice = next(((g, i, n) for g, i, n, _w, out_from, career in INJURY_TYPES
                       if n.casefold() == str(diagnosis).strip().casefold() and out_from is not None
                       and weeks >= out_from and (career is None or weeks <= career)), None)
    # no game body part for the finding (illness, undisclosed): the spread's common IR types, with the real weeks
    choice = choice or real_injury_type(finding, weeks, key) or injury_type(None, weeks, None, key=key)
    return weeks, choice, real


def ir_stay(key, weeks):
    """The weeks an opening-day IR player stays out: the row's weeks, except the default stay, which is spread over
    DEFAULT_WEEKS_SPREAD by the player's key (the long-term 17 and any other given value are kept)."""
    if key is None or weeks != IR_DEFAULT_WEEKS:
        return weeks
    return _pick(key, "weeks", DEFAULT_WEEKS_SPREAD)


def _part_types(text, part):
    """The game types of a known body part (its family and its own type), or None for a part the game has no type for."""
    pairs = list(BODY_PART_FAMILIES.get(part) or BODY_PART_FAMILIES.get(text) or ())
    own = BODY_PART_TYPES.get(part) or BODY_PART_TYPES.get(text)
    if own is None and not pairs:
        return None
    return pairs + ([own] if own and own not in pairs else [])


def _out_at(pair, weeks):
    return any(t[:2] == pair and t[4] is not None and weeks >= t[4] and (t[5] is None or weeks <= t[5])
               for t in INJURY_TYPES)


def part_out_weeks(body_part, weeks):
    """The first week count from ``weeks`` (up to 255) at which one of the body part's own types is always Out and not
    career-ending; ``weeks`` itself for a part the game has no type for (the common IR types are Out from 1)."""
    part = str(body_part or "").strip().casefold()
    pairs = _part_types(part, part)
    if not pairs:
        return weeks
    return next((w for w in range(weeks, 256) if any(_out_at(pair, w) for pair in pairs)), weeks)


def injury_type(body_part, weeks, diagnosis=None, key=None):
    """Use only a documented game diagnosis which stays Out at the requested duration.

    A row with a full diagnosis keeps the exact match. A row whose ``ir_injury`` is only a body part (nflverse) gets
    the body-part type above; an unknown body part gets a generic Out type rather than (0,0), so no IR player is left
    with a missing diagnosis. A full diagnosis the game cannot use at that duration (torn Achilles past its career cap)
    falls back to the row's body part, not to the generic type (b81 stream-franchise round 3)."""
    text = str(diagnosis or body_part or "").strip().casefold()
    aliases = {"acl tear": "torn acl", "mcl tear": "torn mcl", "achilles tear": "torn achilles",
               "achilles rupture": "ruptured achilles", "hamstring tear": "torn hamstring"}
    text = aliases.get(text, text)
    for group, index, name, _normal_weeks, out_from, career_above in INJURY_TYPES:
        if (name.casefold() == text and out_from is not None and weeks >= out_from
                and (career_above is None or weeks <= career_above)):
            return group, index, name
    part = str(body_part or "").strip().casefold()
    pair = BODY_PART_TYPES.get(part) or BODY_PART_TYPES.get(text) or GENERIC_INJURY
    if key is not None:
        # merge round 3: a believable family per body part, or the common IR injuries when the part is unknown;
        # only types that are always Out at these weeks and not career-ending
        family = BODY_PART_FAMILIES.get(part) or BODY_PART_FAMILIES.get(text)
        if family is None and not (BODY_PART_TYPES.get(part) or BODY_PART_TYPES.get(text)):
            family = UNKNOWN_IR_TYPES
        if family:
            fits = [t for pair_ in family for t in INJURY_TYPES if t[:2] == pair_ and t[4] is not None and weeks >= t[4]
                    and (t[5] is None or weeks <= t[5])]
            if fits:
                group, index, name = _pick(key, "type", fits)[:3]
                return group, index, name
    for group, index, name, _normal_weeks, out_from, career_above in INJURY_TYPES:
        if (group, index) == pair:
            if out_from is None or weeks < out_from or (career_above is not None and weeks > career_above):
                break
            return group, index, name
    own = _part_types(text, part) if key is not None else [pair] if pair != GENERIC_INJURY else None
    if own and any(_out_at(pair_, w) for pair_ in own for w in range(weeks + 1, 256)):
        # b81 rc review (12/10): a stay too SHORT for every type of a known body part gets no diagnosis rather
        # than another part's (a 4-week calf read "pulled lower back muscle"); the writer lengthens the stay with
        # part_out_weeks first, so it never asks for one. (A stay past every type's career cap still takes the
        # generic Out type below, as before.)
        return None
    for group, index, name, _normal_weeks, out_from, career_above in INJURY_TYPES:
        if out_from is not None and weeks >= out_from and (career_above is None or weeks <= career_above):
            return group, index, name
    return None


def injury_summary(document):
    """Count the final, rostered players the native franchise-start pass actually moves."""
    diagnoses = {(group, index): name for group, index, name, *_ in INJURY_TYPES}
    clubs, named = {}, 0
    for team in document.teams[:32]:
        placed = document.projected_ir_players(team.index)
        clubs[team.abbreviation] = len(placed)
        for offset in placed:
            rec = document.by_offset[offset].record.values
            kind = rec["injured_reserve"] | rec["unknown_29_low"] << 8
            named += (kind & 31, kind >> 5) in diagnoses
    total = sum(clubs.values())
    return {"total": total, "named_diagnoses": named, "unspecified": total - named, "by_club": clubs}


def with_injury_type(halfword, group, index):
    """The +0x28 halfword with the injury type set (the depth rank and side bits stay)."""
    return (halfword & 0xFC00) | (group & 0x1F) | ((index & 0x1F) << 5)


def _make_room(club, active, keep, position, minimums, ranks, big_deal, overall, limit, injured=frozenset(),
               reserves=None):
    """Remove players until the club fits ``limit``; returns who left, in order. ``active`` (and ``reserves``, the
    practice squad) are lists, changed in place.

    ``limit`` counts ``active`` alone, or ``active`` plus ``reserves`` when the practice squad shares the club's pointer
    list (the "ir" policy: the 65 slots hold the 53, the opening-day injured and the practice squad).

    b81 rc review 3 (M15/M16):
    * the practice squad makes the room first, its lowest-rated player first: a practice-squad player is on nobody's
      53 and never plays in Quick Game (only the active list does), while a released 53-man leaves the opening 53 short
      (the Panthers opened with 48 healthy while keeping 8 practice-squad players);
    * then the 53: the position floors count HEALTHY players only (``injured``: the opening-day IR players, whom the
      franchise start takes off the 53), so a club is not left under its own minimum (the Rams opened with 2 healthy
      tight ends, the Titans with 4 healthy receivers);
    * among the healthy players at positions above their floor, the 11/03 order is unchanged (Q43; the project's
      12/10 ruling keeps it over "rating beats rank"): a charted starter (rank 1 at his own slot) goes last; among the
      rest the deepest chart rank goes first (a player the chart does not list is the deepest), then a player on a
      small deal, then the lowest rated.
    A player in ``keep`` (the injured who rejoined and the specialists) stays."""
    from . import nfl2k5_roster_records as rr

    left = []
    squad = reserves if reserves is not None else []
    while len(active) + (len(squad) if reserves is not None else 0) > limit:
        if squad:
            victim = min(squad, key=lambda i: (overall(i), i))
            squad.remove(victim)
            left.append(victim)
            continue
        counts = {}
        for index in active:
            if index not in injured:
                counts[position[index]] = counts.get(position[index], 0) + 1
        victim = None
        for protect, floor in ((True, False), (True, True), (False, False), (False, True)):
            pool = [i for i in active if i not in keep and i not in injured and position[i] < 17 and
                    counts[position[i]] > (1 if floor else minimums[position[i]]) and
                    not (protect and ranks.get(i, UNLISTED_CHART_RANK) == STARTER_CHART_RANK)]
            if pool:
                victim = min(pool, key=lambda i: (-ranks.get(i, UNLISTED_CHART_RANK), big_deal(i), overall(i), i))
                break
        rr._require(victim is not None, f"{club}: no player can make room for an injured player")
        active.remove(victim)
        left.append(victim)
    return left


def _rejoin_injured(by, rows, teams, assigned, policy=ROOM_POLICY):
    """The membership after the injured players rejoin: (active list by club index, rejoined, released, to FA).
    Called after the rows and the contract initializers are written, so it reads the final records."""
    from . import nfl2k5_practice_squad as ps
    from . import nfl2k5_roster_records as rr
    from .nfl2k5_my_career_prospects import native_overall

    rr._require(policy in ("release", "ir"), f"unknown room policy {policy!r}")
    # The records already hold every row's position (apply_body
    # writes the rows first) and _fill_empty_rows may have recoded one since, so the record is the position; the row's
    # older code made a recoded strong safety count as a free safety and the room rule could release him.
    position = {i: p.record.values["position"] for i, p in by.items()}

    def overall(index):
        record = by[index].record.copy()
        record.set("position", position[index])
        return native_overall(record)

    def big_deal(index):
        record = by[index].record
        if record.get("contract_length") < 1 or record.get("contract_value") < 1:
            return -1               # no contract on a club's list: an earlier application of this plan released him
        return record.get("contract_value") > SMALL_DEAL_PER_YEAR * max(1, record.get("contract_length"))

    ranks = charted_ranks(rows)
    placed, to_free = {}, []
    by_team = {t["team"]: t for t in teams}
    taken = set(assigned)
    for row in rows:
        if row.get("status") not in INJURED_STATUSES or row["index"] in taken:
            continue
        record = by[row["index"]].record
        team = by_team.get(row.get("team"))
        if team is None or record.get("contract_length") < 1 or record.get("contract_value") < 1:
            to_free.append(row["index"])
        else:
            placed.setdefault(team["index"], []).append(row["index"])
        taken.add(row["index"])
    has_olb = any(position[i] == 10 for t in teams for i in t["active"])
    minimums = list(CUT_MINIMUMS)
    if not has_olb:
        minimums[10], minimums[11] = 0, 5
    actives, squads, released = {}, {}, []
    for team in teams:
        active = list(team["active"]) + placed.get(team["index"], [])
        squad = list(team["reserves"])
        keep = set(placed.get(team["index"], ())) | {v for v in team["specialists"].values() if v is not None}
        if policy == "ir":
            # the injured stay on the list (the franchise start puts them on injured reserve, off the 53); a list past
            # 65 with the practice squad makes room, the practice squad first (see _make_room)
            gone = _make_room(team["team"], active, keep, position, minimums, ranks, big_deal, overall, IR_LIST_LIMIT,
                              injured=frozenset(placed.get(team["index"], ())), reserves=squad)
        else:
            # "release": the 53 plus nobody; the injured rejoin healthy, so every player counts toward the floors
            gone = _make_room(team["team"], active, keep, position, minimums, ranks, big_deal, overall, ps.ACTIVE_LIMIT)
        # sorted: the order players are released in may differ between the first application of a plan and its replay (a
        # released player's contract is zero by then); the free-agent list takes them in index order either way
        released.extend(sorted(gone))
        actives[team["index"]] = active
        squads[team["index"]] = squad
    rejoined = {i for ids in placed.values() for i in ids}
    return actives, rejoined, released, to_free, squads


# The dated refresh's native depth pairs (every club position on the v0.8 disc): the n-th player of a position's
# chart (0-based) holds rank row n and side row NATIVE_SIDE_ROWS[n] (n past the table: side row n). Rank row 0 is the
# left starter (LG, LT, LDT, LCB, MIKE ...), side row 0 the right one (RG, RT, RDT, RCB, WILL ...), side row 1 the
# third (SAM, the 3-4 right tackle); the depth-chart getter 0x242AE0 finds no one for a row nobody holds.
NATIVE_SIDE_ROWS = (2, 0, 1)


def native_depth_pair(order):
    """(rank row, side row) of the ``order``-th player (0-based) of a position's chart, as the refresh writes it."""
    if order >= OVERFLOW_DEPTH_ROW:
        return OVERFLOW_DEPTH_ROW, OVERFLOW_DEPTH_ROW
    return order, NATIVE_SIDE_ROWS[order] if order < len(NATIVE_SIDE_ROWS) else order


def depth_slots(rows):
    """{index: (slot, rank)} from the refresh rows' dated depth chart (``depth_source`` pos_abb and pos_rank)."""
    slots = {}
    for row in rows:
        source = row.get("depth_source") or {}
        if source.get("pos_abb") and str(source.get("pos_rank", "")).isdigit():
            slots[row["index"]] = (source["pos_abb"], int(source["pos_rank"]))
    return slots


def _reseat_chains(by, planned, active, rejoined, slots):
    """b780 roster1: close the depth charts a release for room left open. Returns the indices whose rows moved.

    The injured-reserve pass (b4-economy D6) releases the lowest-rated player at a position above its minimum, and
    that player can hold a locked row (v0.9 RC: 38 position charts on 24 clubs, among them the left guards of CAR and
    MIN, HOU's MIKE, GB's right guard and right defensive tackle, LAC's right defensive tackle and LV's right corner;
    the v0.8 disc had none). The disc then holds a row no player holds (the getter 0x242AE0 finds no one there): a
    lineup read from it falls back to the native list order, and the depth locks compactor closes it only at the first
    depth-chart visit or weekly pass, by moving everyone below up one (CAR's right guard Hunt to left guard).

    Each chart keeps the dated order (the rank rows the refresh wrote). The released player's place goes to the next
    player the dated chart lists at his own slot (Bullock, CAR LG1, makes room for Simpkins, LG2; Hunt stays the
    right guard); with none listed, the players below him move up one. Everyone then takes the native pairs for the
    new order, locked as before, so no row is empty and no player holds two starting rows. A chart that lost no one
    does not move, and the injured players who rejoined stay unlocked at the overflow row."""
    present = set(active)
    gone = {i for i in planned if i not in present and by[i].record.get("depth_rank") < OVERFLOW_DEPTH_ROW}
    moved = []
    for position in sorted({by[i].record.get("position") for i in gone}):
        chart = sorted((i for i in set(active) - rejoined | gone
                        if by[i].record.get("position") == position
                        and by[i].record.get("depth_rank") < OVERFLOW_DEPTH_ROW),
                       key=lambda i: (by[i].record.get("depth_rank"), by[i].record.get("depth_side"), i))
        at = 0
        while at < len(chart):
            index = chart[at]
            if index not in gone:
                at += 1
                continue
            chart.pop(at)
            slot = slots.get(index)
            same = [i for i in chart[at:] if slot and slots.get(i, ("", 0))[0] == slot[0] and slots[i][1] > slot[1]]
            if same:
                pick = min(same, key=lambda i: (slots[i][1], chart.index(i)))
                chart.remove(pick)
                chart.insert(at, pick)
        for order, index in enumerate(chart):
            record = by[index].record
            want = native_depth_pair(order)
            if (record.get("depth_rank"), record.get("depth_side")) != want:
                record.set("depth_rank", want[0])
                record.set("depth_side", want[1])
                moved.append(index)
    return moved


# b81 RC reviews 2 and 3 (12/10): the Titans opened with four free safeties and no strong safety (v0.9: 1 SS, 3 FS). The
# 11/25 chart lists Tony Adams and Terrell Burgess at SS (ranks 1 and 2), but the refresh keeps an existing record's own
# position and both records are coded FS, so the SS depth row was empty. The dated chart's slot -> the game's position
# code (only unambiguous slots; 3-4 ends and outside linebackers are coded either way and are left alone).
CHART_POSITION = {"QB": 0, "PK": 1, "P": 2, "WR": 3, "LCB": 4, "RCB": 4, "NB": 4, "FS": 5, "SS": 6, "RB": 7, "FB": 8,
                  "TE": 9, "LILB": 11, "RILB": 11, "MLB": 11, "C": 12, "LG": 13, "RG": 13, "LT": 14, "RT": 14,
                  "NT": 15, "LDT": 15, "RDT": 15}
# a club may carry no fullback (economy revision 15); OLB is not a row of the one-pool scheme
ROW_EXEMPT = (8, 10)


def _fill_empty_rows(by, rows, teams):
    """Every position row of a club holds at least one of its healthy players (the 53 the plan lists; the opening-day
    IR players rejoin after this and leave the 53 at the franchise start), except ROW_EXEMPT.

    A row nobody on the 53 is coded for takes the players the dated chart lists at that slot, in chart order, recoded
    to it, up to the position's cut minimum, while the position each one leaves keeps its own minimum (TEN: Adams and
    Burgess FS -> SS; SS 2, FS 2). The two chains then take the native pairs for their order, so no row is left empty
    and none is held twice. Changes only the records; a replay finds the rows filled and changes nothing. Returns
    [(club, index, old code, new code)]."""
    chart = {r["index"]: r.get("depth_source") or {} for r in rows}
    has_olb = any(by[i].record.get("position") == 10 for t in teams for i in t["active"])
    minimums = list(CUT_MINIMUMS)
    if not has_olb:
        minimums[10], minimums[11] = 0, 5

    def rank(index):
        value = str(chart.get(index, {}).get("pos_rank", ""))
        return int(value) if value.isdigit() else UNLISTED_CHART_RANK

    recoded = []
    for team in teams:
        active = list(team["active"])
        code_of = lambda i: by[i].record.get("position")      # noqa: E731
        count = {}
        for index in active:
            count[code_of(index)] = count.get(code_of(index), 0) + 1
        touched, filled = set(), set()
        for code in range(17):
            if code in ROW_EXEMPT or count.get(code):
                continue
            listed = sorted((i for i in active if CHART_POSITION.get(chart.get(i, {}).get("pos_abb")) == code
                             and code_of(i) != code), key=lambda i: (rank(i), i))
            for index in listed:
                if count.get(code, 0) >= max(1, minimums[code]):
                    break
                source = code_of(index)
                if count.get(source, 0) - 1 < max(1, minimums[source]):
                    continue
                by[index].record.set("position", code)
                count[source] -= 1
                count[code] = count.get(code, 0) + 1
                touched |= {source, code}
                filled.add(code)
                recoded.append((team["team"], index, source, code))
        for code in sorted(touched):
            if code in filled:
                # Review, defect 3: a filled row holds only recoded players, whose rows are their old position's;
                # the dated chart orders them, and one from the overflow row is seated too
                chain = sorted((i for i in active if code_of(i) == code),
                               key=lambda i: (rank(i), by[i].record.get("depth_rank"), by[i].record.get("depth_side"), i))
            else:
                chain = sorted((i for i in active if code_of(i) == code and by[i].record.get("depth_rank") < OVERFLOW_DEPTH_ROW),
                               key=lambda i: (by[i].record.get("depth_rank"), by[i].record.get("depth_side"), rank(i), i))
            for order, index in enumerate(chain):
                pair = native_depth_pair(order)
                by[index].record.set("depth_rank", pair[0])
                by[index].record.set("depth_side", pair[1])
    return recoded


def _seat_lone_rejoined(by, active, rejoined):
    """b780 roster1: an injured player who rejoins as his club's only player at his position (NE's fullback Reggie
    Gilliam, LAC's Alec Ingold) takes that position's first rows, unlocked, instead of the overflow row, so the
    position's row 0 is not empty until the first weekly sort. Returns the indices seated."""
    positions = {}
    for index in active:
        record = by[index].record
        positions.setdefault(record.get("position"), []).append(index)
    seated = []
    for members in positions.values():
        if any(i not in rejoined for i in members):
            continue                                   # the club has a player of its own there: the sort decides
        lone = sorted(members)
        for order, index in enumerate(lone):
            rank, side = native_depth_pair(order)
            by[index].record.set("depth_rank", rank)
            by[index].record.set("depth_side", side)
            seated.append(index)
    return seated


def _repair_create_buffers(doc):
    """Keep each unused CAP name pair exclusive and adjacent for native creation.

    Imported packs can contain disjoint placeholder strings. The native creator
    takes the first vacant record and writes two 34-byte names, so merely having
    unused records is insufficient. Allocate only inside the known name pool.
    """
    from . import nfl2k5_roster_records as rr
    repaired = 0
    for player in doc.by_pool("primary"):
        flags = player.record.encode()[8]
        if not flags & 1 or flags & 4:
            continue
        rr._require(player.group == "pool" and player.first == player.last == "****************",
                    "Unexpected vacant create-player record")
        keys = ("first_name_pointer", "last_name_pointer")
        offsets = [doc._pointer_target(player.offset, k) for k in keys]
        if offsets[1] == offsets[0] + 34 and all(doc.name_refs[o] == 1 for o in offsets):
            continue
        rr._require(any(size >= 68 for size in doc.names.free.values()),
                    "No exclusive create-player name buffer available")
        start, capacity = doc.names._take_free(68)
        rr._require(capacity == 68, "Unexpected create-player buffer size")
        for i, (key, old) in enumerate(zip(keys, offsets)):
            target = start + i * 34
            doc.names._write(target, 34, "****************")
            field = player.offset + rr.FIELD_BY_NAME[key].offset
            doc.set_rel(field, target)
            player.record.values[key] = int.from_bytes(doc.body[field:field + 4], "little")
            doc.name_refs[target] = 1
            doc.name_refs[old] -= 1
            if not doc.name_refs[old]:
                del doc.name_refs[old]
                doc.names.release_if_unused(old)
        repaired += 1
    return repaired


def _without_suffix(last):
    """The surname without a separate generational suffix (Jr., Sr., II, III, IV, V); every other character exact.

    b778 sx1 keeps the suffix on real players' names ("Cedrick Wilson Jr.") and treats it as a display spelling of
    the same person (nfl2k5_free_agents compares surnames this way); a refresh dated before that change still names
    the same player without it."""
    import re
    return re.sub(r"\s+(?:jr|sr|ii|iii|iv|v)\.?$", "", last.strip(), flags=re.IGNORECASE)


def _same_person(player, first, last, birth, alternates=()):
    """``alternates``: other birth dates the plan accepts for this record (a sourced birth-date correction, below)."""
    return ((player.first, _without_suffix(player.last)) == (first, _without_suffix(last))
            and str(player.record.birth_date) in (birth, *alternates))


def apply_body(body, plan):
    from . import nfl2k5_roster_records as rr
    from . import nfl2k5_college_check as college_check
    from . import nfl2k5_created_appearance as created_appearance
    from . import nfl2k5_equipment_fit as equipment_fit
    from . import nfl2k5_practice_squad as ps

    appearance_data = created_appearance.load_data()
    appearance_created = []
    appearance_written = {}

    rr._require(plan.get("schema") == SCHEMA, "Unknown roster refresh schema")
    datetime.date.fromisoformat(plan["as_of"])
    doc = rr.RosterDocument(bytes(body), scheme="one_pool", reference_year=2026)
    rr._require(doc.version in (17, 18), "Roster refresh is for the disc, not a franchise save")
    from . import nfl2k5_spare_capacity as spare
    primary_count = len(doc.by_pool("primary"))
    # 2619: the pack's spare capacity; more on a replay after the import floor (b775) added blank records,
    # or after the b778 fa4 capacity growth (version 18), which validates its own moved tables.
    if doc.version == 18:
        spare.extended_layout(body)
        rr._require(primary_count >= spare.PRIMARY_AFTER, "Refresh needs the pack's 2619-player capacity")
    else:
        rr._require(spare.PRIMARY_AFTER <= primary_count <= spare.PRIMARY_AFTER + spare.MAX_FLOOR_RECORDS,
                    "Refresh needs the pack's 2619-player capacity")
    by = {p.index: p for p in doc.by_pool("primary")}
    # b780 rst2 (Q48, Logan Jones CHI C: the plan's guard had 2001-10-29, nflverse roster_2026 and players.csv of 10/28 and
    # 11/03 list 2001-10-19): a record may carry either date of a sourced correction; the correction writes the new one.
    corrections = {c["index"]: c for c in plan.get("birth_corrections", ())}
    rr._require(len(corrections) == len(plan.get("birth_corrections", ())), "Duplicate birth correction")
    for c in corrections.values():
        rr._require({"first", "last", "was", "birth_date"} <= set(c) and str(c.get("source", "")).startswith("https://"),
                    "A birth correction needs the name, both dates and its source")
        datetime.date.fromisoformat(c["was"])
        datetime.date.fromisoformat(c["birth_date"])

    def alternates(index):
        c = corrections.get(index)
        return (c["was"], c["birth_date"]) if c else ()

    guards = plan["identity_guards"]
    rr._require(len({g[0] for g in guards}) == len(guards), "Duplicate identity guard")
    for index, first, last, birth in guards:
        p = by.get(index)
        rr._require(p is not None and _same_person(p, first, last, birth, alternates(index)),
                    f"Pack identity guard failed at {index}")
    rows = plan["players"]

    def retired(p, row):
        """b81 (64 MB): a new row may take the record of the unsigned player it names in ``takes``."""
        return (bool(row.get("new")) and tuple(row.get("takes") or ()) == (p.first, p.last)
                and not p.record.values["history_pointer"])

    rr._require(len({r["index"] for r in rows}) == len(rows), "Duplicate refresh identity")
    rr._require(len({r["gsis_id"] for r in rows}) == len(rows), "Duplicate source identity")
    for row in rows:
        p = by.get(row["index"])
        rr._require(p is not None and p.group != "draft_class", "Refresh touches absent/draft record")
        same = _same_person(p, row["first"], row["last"], row["birth_date"], alternates(row["index"]))
        vacant = (p.index >= 2464 and p.group == "pool" and
                  p.first == p.last == "****************" and p.record.get("player_type") == 1)
        rr._require(same or (row.get("new") is True and (vacant or retired(p, row))),
                    f"Refresh identity mismatch at {p.index}: {p.display}")
        rr._require(row.get("source") and row.get("gsis_id"), "Refresh needs source evidence")
        fields = row["fields"]
        rr._require(all(k not in rr.POINTER_FIELDS for k in fields), "Refresh cannot import pointers")
        if not row.get("new"):
            rr._require(set(fields) <= EXISTING_FIELDS, "Refresh would replace an existing player's data")
        else:
            rr._require(set(rr.RATING_BYTE_ORDER) <= set(fields), "New player needs model ratings")
    teams = plan["teams"]
    rr._require([t["index"] for t in teams] == list(range(32)), "Refresh needs all 32 clubs")
    assigned = []
    for team, row in zip(doc.teams, teams):
        rr._require(team.abbreviation == row["team"], "Refresh team identity mismatch")
        active, reserves = row["active"], row["reserves"]
        rr._require(42 <= len(active) <= 53 and len(reserves) <= ps.RESERVE_LIMIT,
                    "Refresh exceeds supported active/reserve capacity")
        assigned.extend(active + reserves)
        rr._require(set(row["specialists"]) == set(rr.SPECIAL_TEAM_OFFSETS), "Missing specialist slots")
        rr._require(all(v is None or v in active for v in row["specialists"].values()),
                    "Specialist is not on this active roster")
    owned = set(assigned)
    assigned.extend(plan["free_agents"])
    rr._require(len(assigned) == len(set(assigned)) and all(i in by for i in assigned),
                "Refresh has duplicate or absent membership")
    rr._require(all(by[i].group != "draft_class" for i in assigned), "Draft player in refresh membership")
    rr._require(set(assigned) <= ({g[0] for g in guards} | {r["index"] for r in rows}),
                "Membership contains an unguarded player")
    rr._require(len(plan["free_agents"]) <= doc.free_agent_capacity, "Free-agent list is full")
    by_team_names = {t["team"] for t in teams}
    assigned_set = set(assigned)
    injured_club = {r["index"] for r in rows
                    if r.get("status") in INJURED_STATUSES and r.get("team") in by_team_names
                    and r["index"] not in assigned_set}
    contracts = plan.get("contract_initializations", [])
    rr._require(len({r["index"] for r in contracts}) == len(contracts), "Duplicate contract initializer")
    for row in contracts:
        fields = row["fields"]
        rr._require(row["index"] in (owned | injured_club) and set(fields) == CONTRACT_FIELDS,
                    "Contract initializer must describe an owned player and all five fields")
        rr._require(row.get("source", "").startswith("https://") and row.get("rule"),
                    "Modeled contract needs its source and rule")
        rr._require(all(type(v) is int for v in fields.values()) and
                    1 <= fields["contract_length"] <= 15 and
                    1 <= fields["contract_remaining"] <= fields["contract_length"] and
                    1 <= fields["contract_value"] <= 65535 and
                    0 <= fields["contract_type"] <= 7 and 0 <= fields["contract_bonus"] <= 7,
                    "Invalid native contract initializer")
    # All identity/capacity gates precede mutation of this private document (the injured-reserve placement below
    # reads the records as this refresh writes them, so its own gates run after the rows; a refusal there still
    # leaves the caller's body untouched).
    for index, c in corrections.items():
        year, month, day = (int(x) for x in c["birth_date"].split("-"))
        for key, value in (("birth_year", year), ("birth_month", month), ("birth_day", day)):
            by[index].record.set(key, value)
    added = 0
    for row in rows:
        p = by[row["index"]]
        if row.get("new") and (p.first == "****************" or retired(p, row)):
            names = {k: p.record.values[k] for k in ("first_name_pointer", "last_name_pointer")}
            p.record = rr.PlayerRecord.decode(bytes(rr.PLAYER_SIZE), scheme="one_pool", reference_year=2026)
            p.record.values.update(names)
            for k, v in row["fields"].items():
                p.record.set(k, v)
            # RO2: if the row carries a numeric commentary call-out (9000..9099), sync it to the
            # written jersey (fields iterate in key order, so jersey was set while pbp_id was still 0).
            if rr.PBP_NUMBER_BASE <= p.record.values["pbp_id"] < rr.PBP_NUMBER_BASE + 100:
                p.record.set("pbp_id", rr.number_commentary_id(p.record.values["jersey"]))
            p.record.set("player_type", rr.FLAG_NFL_PLAYER)
            # b778-ap1: the row's identity/ratings arrive without an appearance; use the measured headshot
            # table (skin/face/BMI body/checked dreads).  A row with its own nonzero skin/face/dreads wins.
            written = created_appearance.apply(p, row["fields"], row["gsis_id"], appearance_data)
            if written:
                appearance_written[row["gsis_id"]] = written
            appearance_created.append(row["gsis_id"])
            # b778-eq1: a created record keeps the nflverse row's identity/ratings only; its gear comes
            # from the position's own class-generator templates (a WR is not left in Face Mask 1).
            equipment_fit.fill_created_player(doc, p, supplied=row["fields"])
            doc.set_name(p, "first", row["first"])
            doc.set_name(p, "last", row["last"])
            # b778 fr1: never leave the record without a college (the Contracts and Free Agents panel
            # reads it without a null check); unknown or blank names take the table's "None".
            doc.set_college(p, college_check.resolve_index(doc.colleges, row.get("college")))
            added += 1
        else:
            # A replay must preserve later ratings, appearance and history edits.
            for k, v in row["fields"].items():
                if k in EXISTING_FIELDS:
                    p.record.set(k, v)
    # b780 rst2 (ECON3, Q45): a player the refresh moves to another club while he is under contract (Quenton Nelson, IND to
    # SEA) keeps the full-year charge the record holds, which the new club could not owe. A sourced correction replaces the
    # five contract fields, only on a record that holds exactly the ``was`` fields (or already the new ones: a replay).
    for c in plan.get("contract_corrections", ()):
        rr._require(c["index"] in owned and set(c["fields"]) == CONTRACT_FIELDS == set(c["was"]) and c.get("rule")
                    and str(c.get("source", "")).startswith("https://"),
                    "A contract correction needs a club-owned player, the five fields before and after, its rule and its source")
        rec = by[c["index"]].record
        now = {k: rec.get(k) for k in CONTRACT_FIELDS}
        # b81 rc review 3: or an empty block, on a replay, for a practice-squad player an earlier application of this
        # plan released for room (his contract was cleared like any free agent's; the replay releases him again)
        rr._require(now in (c["was"], c["fields"], dict.fromkeys(CONTRACT_FIELDS, 0)),
                    f"contract correction: record {c['index']} holds neither contract")
        for key, value in c["fields"].items():
            rec.set(key, value)
    initialized_contracts = 0
    for row in contracts:
        rec = by[row["index"]].record
        if rec.get("contract_length") == 0:
            rr._require(rec.get("contract_value") == rec.get("contract_remaining") == 0,
                        "Malformed nonempty contract cannot be initialized")
            for key, value in row["fields"].items():
                rec.set(key, value)
            initialized_contracts += 1
    rows_filled = _fill_empty_rows(by, rows, teams)
    # b780 b4-economy (D6): the injured players rejoin their clubs (see INJURED_STATUSES), chosen on the records as
    # this refresh leaves them (new players created, positions and modeled contracts written), so a replay on the
    # output makes the same choices.
    room_policy = plan.get("room_policy", ROOM_POLICY)
    actives, rejoined, released, injured_free, squads = _rejoin_injured(by, rows, teams, assigned, room_policy)
    released_squad = [i for i in released if not any(i in t["active"] for t in teams)]
    free_agents = list(plan["free_agents"]) + released + injured_free
    rr._require(len(free_agents) == len(set(free_agents)), "Refresh has duplicate or absent membership")
    rr._require(len(free_agents) <= doc.free_agent_capacity, "Free-agent list is full")
    owned = (owned - set(released)) | rejoined
    rr._require(all(by[i].record.get("contract_length") >= 1 for i in owned),
                "Owned unsigned player needs a native contract initializer")
    reseated, seated, slots = [], [], depth_slots(rows)
    for team, row in zip(doc.teams, teams):
        active = actives[row["index"]]
        team.slots = [by[i].offset for i in active]
        team.repaired = True
        doc.reserves[team.index] = tuple(squads[row["index"]])
        for index in active:
            # These five low bits are depth preferences, separate from stars
            # and abilities. Pin current chains and replace stale return locks.
            rec = by[index].record
            if index in rejoined:
                # b780 b4-economy (D6): an injured player who rejoins is unlocked at the overflow row, so the
                # weekly depth sort (and on a user's club the user) seats him by rating.
                rec.set("depth_rank", OVERFLOW_DEPTH_ROW)
                rec.set("depth_side", OVERFLOW_DEPTH_ROW)
                for role in LOCK_ROLES:
                    rec.set_depth_lock(role, False)
                continue
            for role in ("rank", "side"):
                rec.set_depth_lock(role, True)
            for role in ("kr1", "kr2", "pr"):
                rec.set_depth_lock(role, row["specialists"][role] == index)
        # b780 roster1: a player released for room above held a locked row; close his chart (see _reseat_chains)
        reseated.extend(_reseat_chains(by, row["active"], active, rejoined, slots))
        seated.extend(_seat_lone_rejoined(by, active, rejoined))
        # I07 (b81 stream-franchise round 3): the dated chart is written as dated. A build-time promotion by rating
        # (round 1) left a hole at the better man's old row and made a valid refresh raise "conflicting club depth
        # locks"; it also changed a person's own club, which must keep his chart while Auto Update Depth Chart is
        # off. The Front Office owner's weekly locked-starter pass (docs/mod_editor/nfl2k5_front_office_depth.S) seats
        # the clearly better man on every computer club, and on his club while Auto Update is on.
        for key, identity in row["specialists"].items():
            doc.body[team.offset + rr.SPECIAL_TEAM_OFFSETS[key]] = (
                255 if identity is None else active.index(identity))
    for index in released:
        # b780 b4-economy (D6): released to make room, so an unsigned free agent like the others on the list.
        rec = by[index].record
        for key in CONTRACT_FIELDS:
            rec.set(key, 0)
        for role in LOCK_ROLES:
            rec.set_depth_lock(role, False)
    # b780 rst2 (Q44, the held b778 fd1 fix): the pack's policy is "unsigned contracts zero" (retail free agents carry a
    # zero contract block). The 10/14 plan's one-year placeholders landed on 11 players who were free agents again by
    # 11/03 (Andy Dalton, Harrison Mevis, Chris Moore, Blake Grupe ...), and a player the dated plan moves to the free
    # agents kept his old contract block. Every free agent on the final list has all five contract fields zero.
    cleared = []
    for index in free_agents:
        rec = by[index].record
        if any(rec.get(key) for key in CONTRACT_FIELDS):
            cleared.append(index)
            for key in CONTRACT_FIELDS:
                rec.set(key, 0)
    doc.free_agents = [by[i].offset for i in free_agents]
    doc._reindex_membership()
    # Celebrity/alumni squads alias the same records and cannot have independent
    # rank locks. Validate the 32 edited clubs, leaving alias pointers intact.
    rr._require(not any(doc.depth_lock_conflicts(t.index) for t in doc.teams[:32]),
                "Refresh creates conflicting club depth locks")
    create_buffers_repaired = _repair_create_buffers(doc)
    for row in rows:
        # A photo-checked skin tone (the heads are drawn in it). Last, so that neither the free-agent pack's appearance
        # nor the measured headshot table stands in its way; only the tone's three bits change.
        if "photo_tone" in row:
            rec = by[row["index"]].record
            rr._require(0 <= row["photo_tone"] <= 7, "a photo tone is 0..7")
            rec.set("skin", rec.skin & ~7 | row["photo_tone"])
    # The same for a man the dated plan has no row for: found by name and birthday; absent from an edition, skipped.
    for item in plan.get("photo_tones", ()):
        found = [p for p in doc.by_pool("primary") if (p.first, p.last) == (item["first"], item["last"])
                 and [p.record.values["birth_month"], p.record.values["birth_day"]] == item["born"]]
        rr._require(len(found) <= 1 and 0 <= item["skin"] <= 7, f"photo tone: {item['first']} {item['last']} is not one man")
        for p in found:
            p.record.set("skin", p.record.skin & ~7 | item["skin"])
    # Each man's face mask by photo, last and this field only. A slot holding another man (a created player, a draft
    # pick, an edition without him) keeps what it has.
    apply_face_masks(doc.players, plan)
    result = doc.to_body()
    ir_marked, hurt_on_53 = [], []
    if room_policy == "ir":
        import struct
        buffer = bytearray(result)
        weeks_of = {r["index"]: r for r in rows}
        on_ir = rejoined & {i for ids in actives.values() for i in ids}
        stray = {i for i, r in weeks_of.items() if r.get("starts_healthy")} - on_ir
        rr._require(not stray, f"The starter's mark is only for injured reserve: {sorted(by[i].display for i in stray)}")
        for index, row in weeks_of.items():
            at = by[index].offset + 0x0F
            buffer[at] = buffer[at] & ~STARTER_MARK | (STARTER_MARK if row.get("starts_healthy") else 0)
        for index in sorted(on_ir):
            key = weeks_of[index].get("gsis_id") or by[index].display   # merge round 3: a stable per-player pick
            # merge round 3, item 4: the real injury and absence where data/nfl2k5_ir_injuries_2026.json has them
            weeks, choice, real = opening_ir_injury(weeks_of[index], key)
            offset = by[index].offset + 0x20
            word20, word24 = struct.unpack_from("<II", buffer, offset)
            struct.pack_into("<II", buffer, offset, *long_injury_words(word20, word24, weeks))
            mark = {"player": by[index].display, "club": weeks_of[index].get("team"), "weeks": weeks,
                    "source": "real" if real else "spread"}
            part = real_injury_label(real) if real else weeks_of[index].get("ir_injury")
            if real:
                mark["basis"] = real.get("basis")
            if part:
                mark["injury"] = part
            at = by[index].offset + 0x28
            halfword = struct.unpack_from("<H", buffer, at)[0]
            group, kind = choice[:2] if choice else (0, 0)
            struct.pack_into("<H", buffer, at, with_injury_type(halfword, group, kind))
            if choice:
                mark["type"] = choice[2]
            ir_marked.append(mark)
        on_the_53 = {i for ids in actives.values() for i in ids} - rejoined
        for index in sorted(on_the_53 & {i for i, r in weeks_of.items() if r.get("injury_now")}):
            row = weeks_of[index]
            weeks = int(row["injury_now"]["weeks"])
            rr._require(0 < weeks < IR_LONG_WEEKS, "a hurt player who stays on the 53 is out 1..3 weeks")
            offset = by[index].offset + 0x20
            word20, word24 = struct.unpack_from("<II", buffer, offset)
            struct.pack_into("<II", buffer, offset, *injury_words(word20, word24, weeks))
            _weeks, (group, kind, name), _now = opening_ir_injury(row, row.get("gsis_id") or by[index].display)
            at = by[index].offset + 0x28
            struct.pack_into("<H", buffer, at, with_injury_type(struct.unpack_from("<H", buffer, at)[0], group, kind))
            hurt_on_53.append({"player": by[index].display, "club": row.get("team"), "weeks": weeks, "type": name})
        result = bytes(buffer)
    # b780 sub1 (option (c), coordinator 11/03): the last step of the final roster, after every record the plan creates
    # exists. Each club's best receiving running back is its default SPECIAL third-down back (RB side row 1) and its
    # fastest receiver its default gadget (WR side row 3). Opt-in per plan.
    special_rows = {"third_down_backs": [], "gadgets": []}
    if plan.get("special_row_defaults") is True:
        from .nfl2k5_third_down_back import default_special_rows
        result, special_rows = default_special_rows(result)
    checked = rr.RosterDocument(result, scheme="one_pool", reference_year=2026, modern_ir=room_policy == "ir")
    errors = [r for r in rr.validate_membership(checked) if r["level"] == "error"]
    rr._require(not errors, f"Refreshed membership failed validation: {errors}")
    ps.validate_roster(result, strict_owners=True)
    return result, {"as_of": plan["as_of"], "added": added, "teams": 32,
                    "create_buffers_repaired": create_buffers_repaired,
                    "initialized_contracts": initialized_contracts,
                    "appearance": created_appearance.receipt(appearance_created, appearance_written,
                                                             appearance_data),
                    "active": sum(len(a) for a in actives.values()),
                    "reserves": sum(len(squad) for squad in squads.values()),
                    "changed_bytes": sum(a != b for a, b in zip(body, result)),
                    "unrepresented": len(plan.get("unrepresented", [])),
                    # b780 rst2 (Q44): free agents whose stale contract block was zeroed
                    "third_down_backs": special_rows["third_down_backs"], "gadgets": special_rows["gadgets"],
                    "contracts_corrected": sorted(by[c["index"]].display for c in plan.get("contract_corrections", ())),
                    "birth_dates_corrected": sorted(f"{by[i].display} {c['was']} -> {c['birth_date']}"
                                                     for i, c in corrections.items()),
                    "free_agent_contracts_cleared": len(cleared),
                    # b81 RC reviews 2/3: a position row the 53 left empty, filled from the dated chart (_fill_empty_rows)
                    "positions_recoded": [f"{club} {by[i].display} {rr.position_name(a, 'one_pool')} -> "
                                          f"{rr.position_name(b, 'one_pool')}" for club, i, a, b in rows_filled],
                    "free_agent_contracts_cleared_players": sorted(by[i].display for i in cleared),
                    # b780 b4-economy (D6)
                    "injured_reserve": {"policy": room_policy, "marked_to_start_on_ir": ir_marked, "hurt_on_the_53": hurt_on_53,
                                        "final_roster": injury_summary(checked),
                                        "rejoined": len(rejoined), "released_for_room": len(released),
                                        "to_free_agents": len(injured_free),
                                        "rejoined_players": sorted(by[i].display for i in rejoined),
                                        "released_players": [by[i].display for i in released],
                                        # b81 rc review 3: the practice-squad players released for room (first)
                                        "released_from_practice_squad": [by[i].display for i in released_squad],
                                        "free_agent_players": [by[i].display for i in injured_free],
                                        # b780 roster1: rows moved up to close the chains the releases opened,
                                        # and injured players seated as their club's only player at a position
                                        "reseated_rows": len(reseated),
                                        "lone_rejoined_seated": sorted(by[i].display for i in seated)}}


def apply_face_masks(players, plan: dict) -> int:
    """Write the plan's face masks, this field only. Returns how many listed men were found."""
    men = {(p.pool, p.index): p for p in players}
    found = 0
    for pool, index, first, last, value in (plan.get("face_masks") or {}).get("rows", ()):
        p = men.get((pool, index))
        if p is not None and (p.first, p.last) == (first, last):
            p.record.set("face_mask", value)
            found += 1
    return found


FACE_MASK_HELP = "Needs Modern helmets. Without it players keep their previous face masks."
FACE_MASK_OFF_NOTE = ("Face masks: this roster's 2026 face masks need Modern helmets, which is off. Players keep their "
                      "previous face masks. Every other roster change is in the build.")


def face_masks_for_build(plan: dict, modern_helmets: bool) -> tuple[dict, str | None]:
    """(the dated plan this build writes, the line for the Build summary or None). Without Modern helmets the mask
    values are left out, so nobody changes to a number whose new shape is not there."""
    if modern_helmets or not (plan.get("face_masks") or {}).get("rows"):
        return plan, None
    return {key: value for key, value in plan.items() if key != "face_masks"}, FACE_MASK_OFF_NOTE


def face_mask_misses(players, plan: dict) -> list[tuple]:
    """The listed men whose record does not carry the listed mask: [(pool, index, first, last, wanted, found)].
    ``found`` is None when the slot holds another man or nobody."""
    men = {(p.pool, p.index): p for p in players}
    out = []
    for pool, index, first, last, value in (plan.get("face_masks") or {}).get("rows", ()):
        p = men.get((pool, index))
        found = p.record.values["face_mask"] if p is not None and (p.first, p.last) == (first, last) else None
        if found != value:
            out.append((pool, index, first, last, value, found))
    return out


def face_mask_shape_problem(plan: dict, modern_helmets: bool, helmets) -> str | None:
    """Why this roster's face masks cannot go into this build, or None. Some mask values mean a new shape that only
    Modern helmets brings; without it the game would show a different mask."""
    if not modern_helmets:
        return None   # the values are left out of this build (face_masks_for_build)
    masks = plan.get("face_masks") or {}
    used = {row[4] for row in masks.get("rows", ())} & set(masks.get("new_shapes", ()))
    if not used:
        return None
    have = set(helmets.load_reused()["slots"]) if hasattr(helmets, "load_reused") else set()
    if used <= have:
        return None
    return ("This roster's face masks use new mask shapes (values " + ", ".join(str(v) for v in sorted(used - have))
            + ") that this copy of the Studio does not have. Update the Studio, or turn Modern helmets off to build "
            "with the previous face masks.")
