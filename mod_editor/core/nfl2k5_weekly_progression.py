"""Franchise in-season weekly progression, USA retail (b778 pg1). EXPERIMENTAL.

Players develop as in the NFL, in how long they last and how they rise or decline, every offseason and every week
(10/22); job pg2 shows the week-by-week changes on a Player Progression screen.

Where a week's games end (static disassembly of the USA executable, b778 pg1; team_column documents the same path):
every user-played and every simulated game ends in ``0x135310`` (from ``0x1356C0``/``0x1356D0``; the simulator calls
``0x1356D0`` at 0x10B9E0). For the preseason, regular season and playoffs (stage 7..9) it first ends the game's weekly
preparation for both clubs (``0x2AC520`` -> ``0x2AB840`` at 0x13538F/0x135398), so ratings are back to their base
values, and only then merges each club's game stats (``0x134DD0`` at 0x1353E3/0x1353FC), which calls the per-player
merge ``0x1334B0`` at 0x134E05 for every player in the club's array (injured-reserve players are parked outside).

This owner replaces that one call with ``wk_merge``: it reads the player's current-season totals of up to four stat
fields and games played (``0x14EE40``), runs the retail merge, reads them again, and so knows exactly this game's line.
Only in a franchise (league type 2) regular-season game (stage 8) and only for a healthy player it then moves a few
ratings by one point:

* a young player (years pro <= 3; b81 #47c/#47d: QB <= 3, linemen and linebackers <= 2) with a good game: +YOUNG_STEP
  (b81: 2) on his position's key ratings, never past his class's step ceiling (b81 #47k2: offensive line and
  quarterbacks 91, defensive line, linebackers and safeties 90, tight ends 92, receivers 93, every other class 95);
  a defensive lineman's good week steps seven weeks in eight (CADENCE_SKIP), every other class on every good game;
* an older player (years pro >= the position's decline year) who sat out or had a poor game: -1 speed and -1 agility
  or stamina (a QB: speed only), one such week in four;
* nothing else (poor or idle young players, average games, kickers and punters, injured players, other modes).

Quarterbacks are judged on the game's adjusted yards per attempt ((yards + 20 TD - 45 INT) / attempts, 15+ attempts).
b82: corners, safeties, linebackers and linemen are judged in eighths of a point, because a simulated game now counts both
men of a tackle; a game a person played still counts one, so its line gets a share on top (RULES, PLAYED_SHARE). The body
tells them apart by the game mode word 0xE5FF80, which nfl2k5_sim_stats keeps on 4 during every simulated game.
The cadence is deterministic (the player's record address and the week), as the rest of franchise development is.
Ratings stay within 0..100. Weekly preparation never sees a change: it was cleaned up before the merge, and the
next game's preparation starts from the new base. Nothing new is saved: the changes live in the player records the
franchise save already carries (pg2 records the weekly snapshots). The season's weekly total is a fraction of the
offseason step (b778 pg1 report: young starters about a fifth, veterans under a tenth).
"""
from __future__ import annotations

import hashlib
import struct

from .nfl2k5_progression import _Asm, POSITIONS, CLASSES, CLASS_OF

OWNER = "nfl2k5_weekly_progression"
CODE_SIZE = 608
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
BUILD_CAPTION = "Franchise: weekly player progression"
HELP_TEXT = ("EXPERIMENTAL. After each franchise regular-season game, a young player with a good game gains two points "
             "on his key ratings (defensive linemen in seven good weeks of eight), never past 95 (offensive linemen "
             "and quarterbacks 91, defensive linemen, linebackers and safeties 90, tight ends 92, receivers 93), and "
             "an older player who sat out or played poorly loses a point of speed every few weeks. Injured players, "
             "playoffs and other modes are unchanged. Small next to the offseason changes.")
HOOK = ("weekly_merge", 0x00134E05, bytes.fromhex("e8a6e6ffff"))            # call 0x1334B0 (per-player stat merge)
FN_MERGE, FN_STAT_NOW = 0x001334B0, 0x0014EE40
FN_LEAGUE, FN_STAGE, FN_WEEK = 0x000C4B80, 0x000C4BB0, 0x000C4E70
GUARDS = (  # retail code this owner calls or hooks (the hook's own bytes masked back to retail)
    (0x00134DD0, 0x35, "d76cb3b9b599b7053c7f1d26471790dbf282a752ea81e8f9140d3cce8013c900"),   # merge loop up to the call
    (0x001334B0, 0x10, "23260f861feca35fc9af9b81ffede65d28cd43a08a8d4d876b3a2bd46158b7a7"),   # per-player merge head
    (0x0014EE40, 0x1F, "fc126037b6c785bd0575f57a96d322c442e7e6786cab43d75368c4d3a4a4ccd3"),   # current-season stat
    (0x000C4B80, 0x06, "ea571d62a509b72a0a8afeb1ce87e10afb9b23fe864a4f34521e3a467052a60a"),   # league type
    (0x000C4BB0, 0x06, "712452f8e0b8c23621623a511c8e9688c1a61e199a1a75329dd87f51b658661d"),   # stage
    (0x000C4E70, 0x06, "6b33a3cdfc251883b056280f93e667454d3a140817693bca265ae92b96924b09"),   # week
)
LEAGUE_FRANCHISE, STAGE_REGULAR = 2, 8
GOOD_MASK, OLD_MASK = 0, 3            # a step on every good game of a young player, -1 one week in four (h & 3 == 0)
# b81 league-aging: the offseason growth years were cut on the shared curves for
# every young player (nfl2k5_progression SHAPE), so the cut is made talent-aware here: a young player who plays and
# produces (a good game by his position's rule) now gains YOUNG_STEP points on each key rating instead of 1. Bench
# players and poor games get nothing, so the cut lands on ordinary young players and the producers still climb fast.
YOUNG_STEP = 2
PREVIOUS_YOUNG_STEP = 1               # b778 pg1 .. b81 integration: read as legacy and upgraded in place
# b81 #47c (the #47b ten-season check, 8 roots): this step was the league's inflation engine. A young lineman's every
# game played was a good game (+2 on both blocking ratings 17 times a season, to 100 by his second year: centres and
# guards were 23 of the 52 men at 100 a league), a young quarterback's AY/A of 8.5 was good in 26 % of starts (+2
# accuracy, reads and composure each time: CPU starting QBs' accuracy 88 -> 95 in ten seasons, the 4,000-yard passers
# 7.5 -> 13 a year while defences no longer inflate), and young linebackers climbed +3.6 a year. Now the step stops at
# STEP_CEILING (95; the offseason can still take a man to 100), a quarterback's good game is AY/A 10.5 (11 % of starts)
# and only through years pro 3, and linemen and linebackers step through years pro 2 (#47d: the rookie season alone left
# linebackers -3.3 and their coverage flat, so passing rose, and sacks at 2.73). Every other class keeps its rule
# (Matthew Golden's receivers included).
STEP_CEILING = 95
PREVIOUS_STEP_CEILING = 100
# b81 #47h (league-aging LA10: club men rated 90+ 215-224 a league against 150-215). Ten-season checks #47d/#47e: install
# 177 primary men at 90+ -> 204 after season one -> 221 in 2027; in season one alone about 27 young men a root cross 90
# (offensive line 8.5 a root from none, linebackers 6.2 from none), all years pro 1-3, through this step (+14 to +22 key
# points in one season: a young lineman's every game played was a good week, 77 % of his starts, against 5-33 % for
# every other class). Two per-class bytes in each rule row, replacing the high bytes of the good and poor thresholds
# (every threshold fits a signed byte): CADENCE_SKIP, a young lineman's good week steps only when the low byte of
# h x 159 (h = record address / 4 + week, the existing deterministic hash; 159 = -97 as imm8, a Weyl step near the
# golden ratio, so the kept weeks spread evenly over a season) is at least the skip value: 64 keeps 192 of 256, three
# weeks in four, on the offensive and the defensive line alike (protection and pass rush move together); and a per-class
# step ceiling (CLASS_CEILING) where the crossings happen: offensive line 88, linebackers and safeties 90. Below those
# ratings the step is unchanged, so ordinary young players grow as before. Offline replay of season one on the stored
# #47e arm (league-aging r47/h47_model.py): men 90+ after season one 203.8 -> 193.5, young offensive linemen's season
# gain +5.0 -> +3.6, linebackers +3.2 -> +2.9, defensive linemen +0.9 -> +0.7, every other class unchanged.
CADENCE_MUL = 0x9F                    # imul eax, ebx, 0x9F (sign-extended: -97 = 159 mod 256)
# b81 #47i/#47j: #47h's OL skip 64 + OL ceiling 88 (with OL young_max 2 vs DL young_max 3 and DL ceiling 95) cut OL pass
# blocking -5.8 vs DL -3.1 and pushed sacks to 2.575. #47i lifted OL to skip 0 / ceiling 91 and capped DL at 90 (fixing
# K1 to 2.415) while capping QB at 90 and moving WR good 80 -> 92. Pilot47i showed 2029 K1 dipping to 2.235 (floor 2.23)
# and passing slightly over-cut (2029 comp% 62.77%, G1 6.83). #47j halves DL skip 64 -> 32 (7 good weeks in 8), raises
# QB weekly ceiling 90 -> 93, and sets WR good to 86.
CADENCE_SKIP = {"DL": 32}             # skip when (h x 159) & 0xFF < 32: seven good weeks in eight step
CLASS_CEILING = {"OL": 91, "DL": 90, "LB": 90, "S": 90, "TE": 92, "WR": 93, "QB": 91}   # weekly step ceiling (others 95)
QB_MIN_ATTEMPTS = 15
SPEED, AGILITY, STAMINA = 0x36, 0x37, 0x39
KIND_QB, KIND_SUM, KIND_PLAYED, KIND_NONE, KIND_TACKLES = 0, 1, 2, 3, 4
# class -> (fields, kind, good, poor, young max years pro, old from years pro, key rating offsets)
# Stream field ids: 0 games, 2 rushing yards, 6 attempts, 8 passing yards, 9 TD, 10 INT thrown, 13 receiving yards,
# 18 tackles, 19 sacks (half-sack units), 20 interceptions. QB thresholds are AY/A x10.
RULES_47 = {
    "QB": ((6, 8, 9, 10), KIND_QB, 85, 45, 4, 16, (0x42, 0x43, 0x4E)),
    "KP": ((), KIND_NONE, 0, 0, 0, 31, ()),
    "WR": ((13,), KIND_SUM, 80, 15, 3, 10, (0x44, 0x3F, 0x47)),
    "CB": ((18, 20), KIND_SUM, 6, 1, 3, 9, (0x3E, 0x43, 0x40)),
    "S": ((18, 20), KIND_SUM, 8, 1, 3, 10, (0x3E, 0x49, 0x40)),
    "RB": ((2, 13), KIND_SUM, 100, 30, 3, 7, (0x41, 0x47, 0x37)),
    "FB": ((2, 13), KIND_SUM, 40, 0, 3, 8, (0x45, 0x41)),
    "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45)),
    "LB": ((18, 19), KIND_SUM, 8, 2, 3, 10, (0x40, 0x49, 0x3E)),
    "OL": ((), KIND_PLAYED, 1, -1, 3, 12, (0x45, 0x46)),
    "DL": ((19, 18), KIND_SUM, 6, 1, 3, 11, (0x48, 0x40)),
}
# b81 #47h + defensive credit: the award page now credits simulated tackles, interceptions and
# sacks to real position shares under this roster's positions, and within a role by a rating power (revision 5), before
# the merge this owner reads. The thresholds below restore the shares the growth and decline above were tuned on, by a
# direct count of the game lines this owner judges (season one, three roots, without and with the credit): young
# starters' good games (no credit, at the #47d thresholds: CB 11.1 %, S 22.0 %, LB 33.0 %, DL 38.0 % of their lines) and
# old players' poor weeks (CB 46.9 %, S 56.6 %, LB 20.9 %, DL 50.8 %), closest integer with the credit. Final: good CB 8,
# S 7, LB 6, DL 6; poor CB 2, S 3, LB 1, DL 1.
RULES_47K2 = {**RULES_47,                  # b81 #47c/#47h/#47i/#47j/#47k/#47k2: (fields, kind, good, poor, young, old, keys)
         "QB": ((6, 8, 9, 10), KIND_QB, 105, 45, 3, 16, (0x42, 0x43, 0x4E)),
         "WR": ((13,), KIND_SUM, 89, 15, 3, 10, (0x44, 0x3F, 0x47)),
         "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45)),
         "CB": ((18, 20), KIND_SUM, 8, 2, 3, 9, (0x3E, 0x43, 0x40)),
         "S": ((18, 20), KIND_SUM, 7, 3, 3, 10, (0x3E, 0x49, 0x40)),
         "LB": ((18, 19), KIND_SUM, 6, 1, 2, 10, (0x40, 0x49, 0x3E)),
         "OL": ((), KIND_PLAYED, 1, -1, 2, 12, (0x45, 0x46)),
         "DL": ((19, 18), KIND_SUM, 6, 1, 3, 11, (0x48, 0x40))}
# b82: a simulated game counts both men of a tackle (nfl2k5_sim_cb_tackles), so the four defensive classes are judged in
# eighths of a point: 8 x the line + the week's 0 to 7 (the top three bits of h x 159, the hash CADENCE_SKIP uses). A whole point
# is 5 to 15 % of the weeks, too coarse to keep the shares of good and poor weeks where beta 81 had them. A PLAYED game
# counts one man a tackle, as the game always has, so its line gets PLAYED_SHARE (for good, for poor) eighths on top.
# Fitted on what each program really credits after its games: two seasons of beta 81's count, four of the count of both men
# (2026 ratings, 272 games each, 27,923 and 56,005 lines). Good weeks of all young players, before and now: CB 3.6 and
# 3.6 %, S 10.8 and 10.8, LB 23.1 and 22.2, DL 10.1 and 10.2; poor weeks of all regulars CB 33.5 and 32.9, S 44.3 and 44.7,
# LB 20.3 and 20.8, DL 23.1 and 23.1. A played game keeps beta 81's verdict exactly: share for good = good - 8 x beta 81's
# good, share for poor = poor - 8 x beta 81's poor - 7.
RULES = {**RULES_47K2,
         "CB": ((18, 20), KIND_TACKLES, 65, 21, 3, 9, (0x3E, 0x43, 0x40)),
         "S": ((18, 20), KIND_TACKLES, 54, 36, 3, 10, (0x3E, 0x49, 0x40)),
         "LB": ((18, 19), KIND_TACKLES, 45, 17, 2, 10, (0x40, 0x49, 0x3E)),
         "DL": ((19, 18), KIND_TACKLES, 53, 21, 3, 11, (0x48, 0x40))}
PLAYED_SHARE = {"CB": (1, -2), "S": (-2, 5), "LB": (-3, 2), "DL": (5, 6)}
GAME_MODE, SIMULATED = 0x00E5FF80, 4
RULES_47H = {**RULES_47K2, "WR": ((13,), KIND_SUM, 80, 15, 3, 10, (0x44, 0x3F, 0x47)),
             "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45))}   # #47h body (2b0759ebe)
RULES_47I = {**RULES_47K2, "WR": ((13,), KIND_SUM, 92, 15, 3, 10, (0x44, 0x3F, 0x47)),
             "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45))}   # #47i body (e11e739ea)
RULES_47J = {**RULES_47K2, "WR": ((13,), KIND_SUM, 86, 15, 3, 10, (0x44, 0x3F, 0x47)),
             "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45))}   # #47j body (76732e422)
RULES_47K = {**RULES_47K2, "WR": ((13,), KIND_SUM, 86, 15, 3, 10, (0x44, 0x3F, 0x47)),
             "TE": ((13,), KIND_SUM, 68, 10, 3, 11, (0x44, 0x3F, 0x45))}   # #47k body (a7b6cf51c)
ROW = 14
# #47d's rules (the body of the #47d, #47e and #47f candidate discs and of cb688cea9), written out: the #47h layout reads
# that body as legacy and upgrades it in place
RULES_47D = {
    "QB": ((6, 8, 9, 10), KIND_QB, 105, 45, 3, 16, (0x42, 0x43, 0x4E)),
    "KP": ((), KIND_NONE, 0, 0, 0, 31, ()),
    "WR": ((13,), KIND_SUM, 80, 15, 3, 10, (0x44, 0x3F, 0x47)),
    "CB": ((18, 20), KIND_SUM, 6, 1, 3, 9, (0x3E, 0x43, 0x40)),
    "S": ((18, 20), KIND_SUM, 8, 1, 3, 10, (0x3E, 0x49, 0x40)),
    "RB": ((2, 13), KIND_SUM, 100, 30, 3, 7, (0x41, 0x47, 0x37)),
    "FB": ((2, 13), KIND_SUM, 40, 0, 3, 8, (0x45, 0x41)),
    "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45)),
    "LB": ((18, 19), KIND_SUM, 8, 2, 2, 10, (0x40, 0x49, 0x3E)),
    "OL": ((), KIND_PLAYED, 1, -1, 2, 12, (0x45, 0x46)),
    "DL": ((19, 18), KIND_SUM, 6, 1, 3, 11, (0x48, 0x40)),
}
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError, OSError)


class WeeklyProgressionError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise WeeklyProgressionError(message)


def rows(rules=None, h47=None, cadence_skip=None, class_ceiling=None) -> bytes:
    """The rule table, ROW bytes a class. Earlier bodies (``rules`` given): fields, kind, good and poor as int16, young,
    old, keys. #47h/#47i (the default): good as int8, the cadence skip byte, poor as int8, the step stop byte (the
    class's ceiling + 1 - YOUNG_STEP: a key rating steps while below it), young, old, keys."""
    newest = rules is None and h47 is None                # b82: the two unused field bytes hold minus PLAYED_SHARE
    h47 = newest if h47 is None else h47
    skips = CADENCE_SKIP if cadence_skip is None else cadence_skip
    ceilings = CLASS_CEILING if class_ceiling is None else class_ceiling
    out = bytearray()
    for cls in CLASSES:
        fields, kind, good, poor, young, old, keys = (RULES if rules is None else rules)[cls]
        f = list(fields) + [0xFF] * (4 - len(fields))
        k = list(keys) + [0] * (3 - len(keys))
        if newest and kind == KIND_TACKLES:
            # read() takes a share above 0 for "no field" and one from 0 to -20 for a plain stat field; nobody uses either
            require(all(-20 <= x <= 128 for x in PLAYED_SHARE[cls]), "a share must read as no field or as a stat field")
            f[2:] = [-x & 0xFF for x in PLAYED_SHARE[cls]]
        if h47:
            require(-128 <= good <= 127 and -128 <= poor <= 127, f"{cls} thresholds must fit a signed byte")
            stop = ceilings.get(cls, STEP_CEILING) + 1 - YOUNG_STEP
            out += struct.pack("<4BBbBbBBB3B", *f, kind, good, skips.get(cls, 0), poor, stop, young, old, *k)
        else:
            out += struct.pack("<4BBhhBB3B", *f, kind, good, poor, young, old, *k)
    require(len(out) == ROW * len(CLASSES), "rule rows")
    return bytes(out)


def code_for(code_va, young_step=None, rules=None, ceiling=None, *, cadence_skip=None, class_ceiling=None):
    """The cave (CODE_SIZE bytes): wk_merge, called from 0x134E05 with eax = roster player, [esp+4] = match copy,
    [esp+8] = club; ret 8, like the retail merge. With any argument: the body of an earlier release (``_beta81_body``)."""
    if not (young_step is None and rules is None and ceiling is None and cadence_skip is None and class_ceiling is None):
        return _beta81_body(code_va, young_step, rules, ceiling, cadence_skip=cadence_skip, class_ceiling=class_ceiling)
    a = _Asm(code_va)
    # frame after the prologue: [esp+0..15] four stat fields, [esp+16] games, saved ebp edi esi ebx, return, copy, club
    a("53" "56" "57" "55" "8bf0" "33ff" "57" "57" "57" "57" "57")          # edi = 0: a plain merge
    a.call(FN_LEAGUE); a("83f8%02x" % LEAGUE_FRANCHISE); a.j8("75", "merge")
    a.call(FN_STAGE); a("83f8%02x" % STAGE_REGULAR); a.j8("75", "merge")
    a("0fb64635" "83f810"); a.j8("77", "merge")           # position <= 16
    a("0fb698"); a.abs32("cls")                           # movzx ebx, byte [eax + cls]
    a("6bdb%02x" % ROW + "81c3"); a.abs32("rows")         # ebx = rows + ROW * class
    a("807b04%02x" % KIND_NONE); a.j8("74", "merge")      # kickers and punters: plain merge
    a("8bfb"); a.call("read")                             # frame = this season's totals before the game
    a.label("merge")
    a("ff74242c" "ff74242c" "8bc6"); a.call(FN_MERGE)     # push club; push copy; eax = player; merge (ret 8)
    a("85ff"); a.j8("74", "out")
    a.call("read")                                        # frame = this game's line (after - before)
    a("f6462380"); a.j8("74", "judge")                   # injured (+0x20 bit 31): untouched
    a.label("out")
    a("83c414" "5d" "5f" "5e" "5b" "c20800")
    # ---- read: frame = now - frame for the row's four fields and games ([esp+4..] = the caller's frame)
    a.label("read")
    a("33db")
    a.label("rl")
    a("0fb6141f" "84d2"); a.j8("78", "rz")                # bit 7: no field
    a("8bce"); a.call(FN_STAT_NOW); a.j8("eb", "rs")
    a.label("rz")
    a("33c0")
    a.label("rs")
    a("2b449c04" "89449c04" "43" "83fb04"); a.j8("72", "rl")
    a("33d2" "8bce"); a.call(FN_STAT_NOW); a("2b442414" "89442414" "c3")
    # ---- judge this game: ecx = +1 good, -1 poor or sat out, 0 otherwise; ebx = (player >> 2) + week
    a.label("judge")
    a.call(FN_WEEK); a("8bde" "c1eb02" "03d8")
    a("33c9" "837c241000"); a.j8("7f", "played")          # games this week > 0 ?
    a("49"); a.j8("eb", "judged")                         # sat out: counts as a poor week
    a.label("played")
    a("0fb64704" "83f8%02x" % KIND_PLAYED); a.j8("75", "notol")
    a("41"); a.j8("eb", "judged")                         # linemen: a game played is a good week
    a.label("notol")
    a("85c0"); a.j8("75", "sum")
    a("8b2c24" "83fd%02x" % QB_MIN_ATTEMPTS); a.j8("7c", "judged")   # QB: 15+ attempts
    a("8b442408" "6bc014" "03442404" "8b54240c" "6bd22d" "2bc2" "6bc00a" "99" "f7fd")
    a.j8("eb", "whole")
    a.label("sum")
    a("8b2c24" "036c2404" "95")                           # eax = the first two fields, ebp = the kind
    a("83fd%02x" % KIND_TACKLES); a.j8("75", "whole")
    a("6bd3%02x" % CADENCE_MUL + "0fb6d2" "c1ea05" "8d04c2")   # eax = 8 x line + the week's 0..7
    a("803d" + struct.pack("<I", GAME_MODE).hex() + "%02x" % SIMULATED); a.j8("74", "whole")
    a("0fbe5702" "2bc2" "0fbe6f03" "2bd5")                # a played game counts one man a tackle: + the share for good,
    a("8bea"); a.j8("eb", "cmp")                          # ebp = what turns it into the share for poor
    a.label("whole")
    a("33ed")
    a.label("cmp")
    a("0fbe5705" "3bc2"); a.j8("7c", "ng"); a("41"); a.j8("eb", "judged")   # movsx good
    a.label("ng")
    a("0fbe5707" "03c5" "3bc2"); a.j8("7f", "judged"); a("49")              # + ebp; movsx poor
    a.label("judged")
    a("8b4624" "c1e808" "83e01f")                         # eax = years pro
    a("83f901"); a.j8("75", "old")
    a("3a4709"); a.j8("77", "out2")                       # young?
    a("6bc3%02x" % CADENCE_MUL)                           # imul eax, ebx, -97: al = low byte of h x 159
    a("3a4706"); a.j8("72", "out2")                       # below the class's skip: no step
    a("8a4f08" "8d6f0b" "6a03" "58")                      # cl = the class's step stop, ebp = the keys, eax = 3
    a.label("key")
    a("0fb65500" "85d2"); a.j8("74", "out2")              # none left: done
    a("380c16"); a.j8("73", "next"); a("800416%02x" % YOUNG_STEP)     # below the stop: + YOUNG_STEP
    a.label("next")
    a("45" "48"); a.j8("75", "key"); a.j8("eb", "out2")
    a.label("old")
    a("83f9ff"); a.j8("75", "out2")
    a("3a470a"); a.j8("72", "out2")                       # from the position's decline year
    a("f6c3%02x" % OLD_MASK); a.j8("75", "out2")
    a("807e%02x00" % SPEED); a.j8("74", "o1"); a("fe4e%02x" % SPEED)
    a.label("o1")
    a("807e3500"); a.j8("74", "out2")                     # a quarterback: speed only
    a("b2%02x" % AGILITY + "f6c304"); a.j8("74", "o2"); a("b2%02x" % STAMINA)
    a.label("o2")
    a("0fb6d2" "803c1600"); a.j8("74", "out2"); a("fe0c16")
    a.label("out2")
    a.j32("e9", "out")
    a.label("cls")
    a.raw(bytes(CLASSES.index(CLASS_OF[name]) for name in POSITIONS))
    a.label("rows")
    a.raw(rows())
    body = a.assemble()
    require(len(body) <= CODE_SIZE, f"weekly progression is {len(body)} bytes, CODE_SIZE {CODE_SIZE}")
    return body.ljust(CODE_SIZE, b"\xcc")


def _beta81_body(code_va, young_step=None, rules=None, ceiling=None, *, cadence_skip=None, class_ceiling=None):
    """The cave (CODE_SIZE bytes): wk_merge, called from 0x134E05 with eax = roster player, [esp+4] = match copy,
    [esp+8] = club; it returns like 0x1334B0 (ret 8) with ebx, esi, edi and ebp preserved. young_step / rules /
    ceiling: an earlier release's body (PREVIOUS_BODIES); with none of them (or cadence_skip/class_ceiling given),
    the #47h/#47i body: per-class cadence and step ceiling from the rule rows."""
    h47 = (cadence_skip is not None or class_ceiling is not None) or (
        young_step is None and rules is None and ceiling is None)
    step = YOUNG_STEP if young_step is None else young_step
    top = STEP_CEILING if ceiling is None else ceiling
    a = _Asm(code_va)
    # frame after the prologue: [esp+0..15] four stat fields, [esp+16] games, saved ebp edi esi ebx, return, copy, club
    a.label("wk")
    a("53" "56" "57" "55" "8bf0" "6a00" "6a00" "6a00" "6a00" "6a00")
    a.call(FN_LEAGUE); a("83f8%02x" % LEAGUE_FRANCHISE); a.j8("75", "plain")
    a.call(FN_STAGE); a("83f8%02x" % STAGE_REGULAR); a.j8("75", "plain")
    a("0fb64635" "83f810"); a.j8("77", "plain")           # position <= 16
    a("0fb6b8"); a.abs32("cls")                           # movzx edi, byte [eax + cls]
    a("6bff%02x" % ROW + "81c7"); a.abs32("rows")         # edi = rows + ROW * class
    a("807f04%02x" % KIND_NONE); a.j8("74", "plain")      # kickers and punters: plain merge
    a.call("read")                                        # frame = this season's totals before the game
    a("ff74242c" "ff74242c" "8bc6"); a.call(FN_MERGE)     # push club; push copy; eax = player; merge (ret 8)
    a.call("read")                                        # frame = this game's line (after - before)
    a.j32("e9", "judge")
    a.label("plain")
    a("ff74242c" "ff74242c" "8bc6"); a.call(FN_MERGE)
    a.label("out")
    a("83c414" "5d" "5f" "5e" "5b" "c20800")
    # ---- read: frame = now - frame for the row's four fields and games ([esp+4..] = the caller's frame)
    a.label("read")
    a("33db")
    a.label("rl")
    a("0fb6141f" "80faff"); a.j8("74", "rz")
    a("8bce"); a.call(FN_STAT_NOW); a.j8("eb", "rs")
    a.label("rz")
    a("33c0")
    a.label("rs")
    a("2b449c04" "89449c04" "43" "83fb04"); a.j8("72", "rl")
    a("33d2" "8bce"); a.call(FN_STAT_NOW); a("2b442414" "89442414" "c3")
    # ---- judge this game: ecx = +1 good, -1 poor or sat out, 0 otherwise
    a.label("judge")
    a("f6462380"); a.j8("75", "out")                     # injured (+0x20 bit 31): untouched
    a("33c9" "837c241000"); a.j8("7f", "played")          # games this week > 0 ?
    a("49"); a.j8("eb", "judged")                         # sat out: counts as a poor week
    a.label("played")
    a("0fb64704" "83f8%02x" % KIND_PLAYED); a.j8("75", "notol")
    a("41"); a.j8("eb", "judged")                         # linemen: a game played is a good week
    a.label("notol")
    a("85c0"); a.j8("75", "sum")
    a("8b1c24" "83fb%02x" % QB_MIN_ATTEMPTS); a.j8("7c", "judged")   # QB: 15+ attempts
    a("8b442408" "6bc014" "03442404" "8b54240c" "6bd22d" "2bc2" "6bc00a" "99" "f7fb")
    a.j8("eb", "cmp")
    a.label("sum")
    a("8b0424" "03442404")                                # the first two fields
    a.label("cmp")
    a(("0fbe5705" if h47 else "0fbf5705") + "3bc2"); a.j8("7c", "ng"); a("41"); a.j8("eb", "judged")   # movsx good
    a.label("ng")
    a(("0fbe5707" if h47 else "0fbf5707") + "3bc2"); a.j8("7f", "judged"); a("49")                     # movsx poor
    a.label("judged")
    a("8b4624" "c1e808" "83e01f" "50")                     # push years pro
    a.call(FN_WEEK); a("8bd6" "c1ea02" "03c2" "8bd8" "58")  # ebx = (player >> 2) + week; eax = years pro
    a("83f901"); a.j8("75", "old")
    a("3a4709"); a.j8("77", "fin")                       # young?
    if h47:
        a("6bc3%02x" % CADENCE_MUL)                       # imul eax, ebx, -97: al = low byte of h x 159
        a("3a4706"); a.j8("72", "fin")                    # cmp al, [edi+6]; jb: below the class's skip, no step
        a("8a4f08")                                       # mov cl, [edi+8]: the class's step stop
        for k in range(3):
            a("0fb6570%x" % (0xB + k) + "85d2"); a.j8("74", "fin")    # movzx edx, byte [edi+11+k]; none left: done
            a("380c16"); a.j8("73", f"k{k}")              # cmp byte [esi+edx], cl; jae skip
            a("800416%02x" % step)                        # add byte [esi+edx], step
            a.label(f"k{k}")
    else:
        a("f6c3%02x" % GOOD_MASK); a.j8("75", "fin")
    for k in range(3 if not h47 else 0):
        a("0fb6570%x" % (0xB + k) + "85d2"); a.j8("74", "fin")    # movzx edx, byte [edi+11+k]; none left: done
        if step == 1:
            a("803c16%02x" % top); a.j8("73", f"k{k}")   # cmp byte [esi+edx], ceiling; jae skip
            a("fe0416")                                   # inc byte [esi+edx]
        else:
            a("803c16%02x" % (top + 1 - step)); a.j8("73", f"k{k}")   # cmp byte [esi+edx], ceiling + 1 - step; jae
            a("800416%02x" % step)                        # add byte [esi+edx], step
        a.label(f"k{k}")
    a.j8("eb", "fin")
    a.label("old")
    a("83f9ff"); a.j8("75", "fin")
    a("3a470a"); a.j8("72", "fin")                       # from the position's decline year
    a("f6c3%02x" % OLD_MASK); a.j8("75", "fin")
    a("807e%02x00" % SPEED); a.j8("74", "o1"); a("fe4e%02x" % SPEED)
    a.label("o1")
    a("807e3500"); a.j8("74", "fin")                     # a quarterback: speed only
    a("b2%02x" % AGILITY + "f6c304"); a.j8("74", "o2"); a("b2%02x" % STAMINA)
    a.label("o2")
    a("0fb6d2" "803c1600"); a.j8("74", "fin"); a("fe0c16")
    a.label("fin")
    a("83c414" "5d" "5f" "5e" "5b" "c20800")
    a.label("cls")
    a.raw(bytes(CLASSES.index(CLASS_OF[name]) for name in POSITIONS))
    a.label("rows")
    a.raw(rows(rules, h47, cadence_skip=cadence_skip, class_ceiling=class_ceiling))
    body = a.assemble()
    require(len(body) <= CODE_SIZE, f"weekly progression is {len(body)} bytes, CODE_SIZE {CODE_SIZE}")
    return body.ljust(CODE_SIZE, b"\xcc")


# earlier releases' bodies (young step, rules, ceiling), read as legacy and upgraded in place in the same allocation
# #47c's rules (the 841dddeb0 candidate discs), written out: an earlier body must not follow later edits of RULES
RULES_47C = {
    "QB": ((6, 8, 9, 10), KIND_QB, 105, 45, 3, 16, (0x42, 0x43, 0x4E)),
    "KP": ((), KIND_NONE, 0, 0, 0, 31, ()),
    "WR": ((13,), KIND_SUM, 80, 15, 3, 10, (0x44, 0x3F, 0x47)),
    "CB": ((18, 20), KIND_SUM, 6, 1, 3, 9, (0x3E, 0x43, 0x40)),
    "S": ((18, 20), KIND_SUM, 8, 1, 3, 10, (0x3E, 0x49, 0x40)),
    "RB": ((2, 13), KIND_SUM, 100, 30, 3, 7, (0x41, 0x47, 0x37)),
    "FB": ((2, 13), KIND_SUM, 40, 0, 3, 8, (0x45, 0x41)),
    "TE": ((13,), KIND_SUM, 60, 10, 3, 11, (0x44, 0x3F, 0x45)),
    "LB": ((18, 19), KIND_SUM, 8, 2, 1, 10, (0x40, 0x49, 0x3E)),
    "OL": ((), KIND_PLAYED, 1, -1, 1, 12, (0x45, 0x46)),
    "DL": ((19, 18), KIND_SUM, 6, 1, 3, 11, (0x48, 0x40)),
}
# (young step, rules, ceiling) of each earlier release's body, all literal (review 47e): sha256 pinned by
# test_nfl2k5_weekly_progression.StaticTests.test_earlier_bodies_are_pinned
PREVIOUS_BODIES = ((1, RULES_47, 100),                # b778 pg1 .. b81 integration (v0.9)
                   (2, RULES_47, 100),                # b81 league-aging .. #47 (07be9fc13, RC1)
                   (2, RULES_47C, 95),                # #47c (841dddeb0 candidate discs; review 47d #8)
                   (2, RULES_47D, 95))                # #47d .. #47g (ebafb957c .. 902d4739c; cb688cea9)
PREVIOUS_H47_BODIES = (
    (RULES_47H, {"OL": 64, "DL": 64}, {"OL": 88, "LB": 90, "S": 90}),                    # #47h (2b0759ebe)
    (RULES_47I, {"DL": 64}, {"OL": 91, "DL": 90, "LB": 90, "S": 90, "QB": 90}),          # #47i (e11e739ea)
    (RULES_47J, {"DL": 32}, {"OL": 91, "DL": 90, "LB": 90, "S": 90, "QB": 93}),          # #47j (76732e422)
    (RULES_47K, {"DL": 32}, {"OL": 91, "DL": 90, "LB": 90, "S": 90, "TE": 90, "QB": 93}),  # #47k (a7b6cf51c)
    (RULES_47K2, {"DL": 32}, {"OL": 91, "DL": 90, "LB": 90, "S": 90, "TE": 92, "WR": 93, "QB": 91}),   # #47k2 (beta 81)
)


def _previous_body(payload, code_va):
    from .nfl2k5_cave_oracle import XbeImage
    raw = XbeImage(payload).read(code_va, CODE_SIZE)
    for step, rules, top in PREVIOUS_BODIES:
        body = code_for(code_va, step, rules, top)
        if raw == body:
            return body
    for rules, skips, ceilings in PREVIOUS_H47_BODIES:
        body = code_for(code_va, rules=rules, cadence_skip=skips, class_ceiling=ceilings)
        if raw == body:
            return body
    return None


def sites(code_va=0):
    name, va, before = HOOK
    return [(name, va, before, b"\xe8" + struct.pack("<i", code_va - (va + 5)))]


def allocation(payload):
    from . import nfl2k5_xbe_space as space
    found = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(found) == 1 and (found[0]["kind"], found[0]["size"], found[0]["align"]) == ("code", CODE_SIZE, 16),
            "Missing or foreign weekly progression allocation")
    return found[0]


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocation(payload) if present else None
    edits = sites(owned["va"] if owned else 0)
    states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else "applied" if raw == code_for(owned["va"]) else
                   "legacy" if _previous_body(payload, owned["va"]) is not None else "foreign")
    if states == {"applied", "legacy"}:
        states = {"legacy"}                              # the hook is the same; the body is the earlier release's
    require(states in ({"retail"}, {"applied"}, {"legacy"}), "Foreign or mixed weekly progression site/code")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, _ in edits:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign weekly progression prerequisite at {va:#x}")
    return next(iter(states))


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install, or replay an identical installation."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise WeeklyProgressionError(f"foreign/mixed weekly progression input: {exc}") from exc
    common = dict(owner=OWNER, league="franchise", stage="regular season", roster_fields_only=True, save_growth=0,
                  young_step=YOUNG_STEP, step_ceiling=STEP_CEILING)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    if state == "legacy":                                # b81 league-aging: the same allocation, the new body in place
        code_va = allocation(payload)["va"]
        result, install = space.install_code(payload, OWNER, code_for(code_va),
                                             previous=_previous_body(payload, code_va))
        require(_recognize(result) == "applied" and space.status(result) == "applied",
                "weekly progression upgrade postcondition failed")
        return result, dict(common, status="applied", upgraded_from_legacy=True, code_va=hex(code_va),
                            changed_bytes=space.count_differing_bytes(payload, result), file_growth=0, edits=[])
    before = payload
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "Weekly progression needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"weekly progression site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied" and space.status(result) == "applied", "weekly progression postcondition failed")
    return result, dict(common, status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
                        allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex()) for name, va, old, new in edits],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "HOOK", "GUARDS", "RULES", "BUILD_CAPTION", "HELP_TEXT", "YOUNG_STEP", "code_for",
           "sites", "allocation", "status", "apply", "rows"]
