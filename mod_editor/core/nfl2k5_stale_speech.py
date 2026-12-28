"""Stale per-team and per-stadium booth lines: the game says its own fallback line or nothing (beta 81, sb-booth).
EXPERIMENTAL.

Stale-line audit, parts 2 and 4, corrected after an independent review: stadium lines with a generic line are
retargeted; head-coach intros and the stale stadiums in Berman's city intros are skipped; his team-history blurbs only where
they are no longer true; the old Washington name is removed and every correct "Washington" call stays.

How the game picks one of these lines (static RE of the retail executable)
------------------------------------------------------------------------
A context key of the ``lines`` speech index (SPCI, outer 3, third table) has one recording per context value, per
speaker variant: the stream is the key's first stream, plus the counts of the earlier variants' lists, plus the value's
position in its list. Saying the key takes two steps.

1. The key's context handler (the table at 0x4FC850, rows {first key, last key, handler}, looked up at 0x139970)
   computes a context. The kinds this module meets (``HANDLERS``):

   * ``team`` (0x1398E0, reached from 0x139A00 home team, 0x139A20 visiting team, 0x139A40, 0x139A70, 0x139AA0,
     0x139AD0, 0x139B20, 0x139B90, 0x139BE0): the club's speech id (team record +0x154) if the key has a recording
     for it on either variant (0x67390); otherwise 997 for the home club or 998 for the visiting club, if that one is
     recorded; otherwise 999. The side is the in-game home struct (0x61C50). While the subsystem at [0xA99884] is set
     it compares with 0x2B34A0 instead (the scheduled game's home club); 0x139A70/0x139AA0 then take their club from
     0x2B34A0/0x2B34D0 as well, so their side stays consistent.
   * ``id_or_999`` (0x137EC0 the stadium number, 0x138FC0 and 0x10CCE0 a club): the value if recorded, else 999.
   * ``id_or_99`` (0x138200, key 50020): the home club's speech id if recorded, else 99.
   * ``raw`` (0x138BE0, key 512): the speech id of the club whose side of the field the ball is on, as it is.
   * ``player`` (0xD2600, keys 38267 and 38816): the featured player's id (u16 at [[0xB72E6C]+4]) as it is, or, when
     id + 10000*k (k = 1..5) is recorded, one of those taken at random (0x48B50); the first unrecorded k ends the walk.
   * ``highlight`` (0x2B3C10 -> 0x2B3B90, keys 38502/38506/38550): context 1 while [0xA99884] is clear; while it is
     set, the scheduled game's home club's id if recorded, else 997 if 998 is recorded, else 999.
   * ``caller``: key 9444 has no row in the table; its context comes from its caller, which is not traced.

2. The booth resolver 0x67560 looks for (its variant, context), then (its variant, 999), then the other variant with
   the context and with 999; when none is recorded the sequencer drops the phrase (0xC3424 -> 0xC33D9) and the
   broadcast goes on. No handler returns 0xFFFF (stadium contexts are bytes, "none" is -1, the compare is a
   zero-extended u16 against a dword), so a list value of 0xFFFF never matches; counts never change, so stream
   numbering never moves.

So removing a club from a list whose key also has 997/998 does not skip the line: the club gets the game's home or
visiting line ("The home team has it.", "Touchdown visiting team."). ``now_plays`` models both steps over the real
index and every receipt carries its result; the tests pin it per key against transcripts of the retail recordings.

What this owner does
--------------------
For each (key, context) in ``RULES`` whose condition holds on the built disc, the context's value becomes 0xFFFF in
every context list of that key (all speaker variants); ``TAKES_PLACE`` then gives a club another recording of the same list. Every list edited here belongs to its key alone or is shared
only by keys with identical rules (38506/38550, and Washington's "Redskins" lines on their shared lists); a list that
any other key uses refuses. A (list, context) whose recording the user replaced through the commentary replacement
(``keep_streams``) is left alone, so the user's recording stays reachable. Conditions read the built disc:

* ``row``: the stadium row with that stadium number (the u32 at record offset +0x7C, which the context handler 0x137EC0
  returns; for the club rows 0-32 it equals the digits of the asset code, but not for the later rows, and b82's
  "Majestic 13" has code s49 and number 51) shows another display name than retail (renamed by the venue options;
  spaces and case are ignored);
* ``place`` / ``nickname``: the club with that speech id no longer carries its retail city (Raiders, Rams, Chargers)
  or nickname (Washington);
* ``coach``: the club's head coach is no longer its 2004 coach (a 2004 storyline is no longer current);
* ``season``: the build uses the 2026 season (a line dated by the year: "your 2004 <club>", "the beautiful new
  stadium", "Raljon, Maryland");
* ``washington``: Washington no longer carries its retail nickname (b81 SB1: the home and visiting lines of the recaps
  and the franchise news leave with Washington's own line);
* ``always``: the recording names a building that was already gone in 2004 (Veterans Stadium, CMGI Field, Ericsson
  Stadium ...).

What Washington hears instead (2026 disc; side = Washington at home / away; transcripts of the retail streams):

  1201  "The home team has it." / "The visiting team has it!"          (team; 997/998)
  9405  "Ball at the home team." / "Ball at the visiting team."        (team)
  9413  "...kicking off for the home team." / "...for the visiting team." (team)
  9424  "Touchdown home team!" / "Touchdown visiting team." or, on the second speaker, "Touchdown!" (team)
  9425  "First down, home team." / "first down visiting team."         (team)
  9426  "Safety home team." / "Safety Visiting Team."                  (team)
  9427  "Interception, home team." / "Interception visiting team."     (team)
  9467  "Your home team." (home only)       9468  "The visiting team." (away only)
  38247/38853 "Away, team!" (away only)   38248/38854 "Home team." (home only)   (crowd chants)
  9414  "It's time for football!" (999)    9456  "And now, your very own team." (999)
  50020 the context-99 line "Let's get some penetration ..." (id_or_99)
  dropped: 512 (raw id; its list has no 999), 9474-9476, 38851/38852, 38859/38860 (no 997/998/999 in their lists)
  9444  untraced context source: dropped if its caller passes the raw id, the home/visiting line if it goes through
        0x1398E0.
Stadium and storyline lines: 9453 -> "visiting us for the game.", 38506 -> "over in the stadium we had", 38550 -> "the
stadium", 38502 -> "in the big city we had" (999); 38800, 38803, 13850 and 9455 are dropped. b82: Berman's city intro
for stadium number 51 ("... We're off to Roswell, New Mexico, alien arena ...", stream 20565) is dropped once that row
is no longer "Alien Arena" (it becomes "Majestic 13", "Outer Space"). Created teams (speech id
999) lose 9455's "And now, your very own created team."

The halftime/postgame recaps and the franchise news (lists 5602 and 11166):
removing 29 alone would call Washington "the home players" or "the visitors" outside a game or on the
wrong side, so with Washington renamed 29, 997 and 998 all leave both lists and every club without a recording of its
own (Washington, created teams, the other unrecorded clubs) gets the neutral 999 line ("the players", "with the
players.", "leaves the players.", "a field goal.", "Touchdown"); the recorded clubs keep their own lines. Their context
handlers (0x139C10, 0x139C70, 0x139CD0, 0x139D10, 0x139D40 for the recaps, 0x21BE90, 0x21BEB0, 0x21C8F0 for the
news) pass a club to 0x1398E0 or return a constant (999 with no news club, -1 with no recap club), so the ``team``
model holds for them.

SportsCenter takes (b81 SN1/SN4, sportscenter LATER items 1 and 4)
-----------------------------------------------------------------
A key of the index's second table has a stored first stream and a count of takes per speaker variant (rows of 16
bytes: keys, take-count bytes, u16 key count, u16 variant mask, u8 variants). The speech sequencer's picker is
0x66FD0 (pushed into the sequencer setup 0xC2F60 at 0x59288, called through [esi+0x1044] at 0xC339E when a phrase asks
for take -1): it first tries the context-handler table (0x139970; neither key below has a row there), then, like its
range-limited copy 0x66E80 (called from 0x1386C3, 0x1386E1, 0x13D473, 0x270313), asks 0x13CE60 (through 0xDB3B0) for
the key's count and picks a take among 1..count; 0x13CBA0 resolves take t to the first stream plus the earlier
variants' counts plus t - 1 and refuses a take past the count. So lowering a single-variant key's count from 2
to 1 leaves its first take only, and no other stream number moves (first streams are stored, not summed). ``TAKES``
lists the two takes that are false on the 2026 calendar: the final playoff picture's outro (51655) "Time to see which
of these 12 teams will emerge as Super Bowl champs" (11431; seven seeds a conference now) and the sign-off after the
Super Bowl (38671) "Don't forget the Pro Bowl next week" (8156; the 2026 calendar has no Pro Bowl game). With the
2026 season each keeps its first take (11430 "So the playoff match ups are set in stone ...", 8155 "What a season
we've had. We'll see you next season ..."). A key whose dropped take the user replaced (``keep_streams``) keeps its
count. A take count that is neither the retail one nor this module's (another tool's index) is left alone for that
key only, with a report line and a build note; the other key and every list edit still apply.

A disc whose roster this module cannot read, or on which no condition holds, is left alone. Data only: two bytes per
(list, context) and one byte per take count in the one ``lines`` SPCI, stored uncompressed. Unwitnessed in game for these keys; the mechanism
(no match -> next line) was witnessed for 14039 (nfl2k5_stadium_welcome).
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, Callable, Iterable

from .nfl2k5_stadium_welcome import SPCI_OUTER_INDEX, SPCI_STORED, find_spci, same_name, stadium_names_by_number

OWNER = "nfl2k5_stale_speech"
SCHEMA = "nfl2k5_stale_speech/v2"
LABEL = "EXPERIMENTAL"
SKIP = 0xFFFF
HOME_LINE, VISITOR_LINE, GENERIC_LINE, NO_CLUB_LINE = 997, 998, 999, 99
TEAMS_2004 = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,
              28, 29, 30, 37)

R, A, P, N, C, S, W = "row", "always", "place", "nickname", "coach", "season", "washington"
WASHINGTON = 29                                  # Washington's speech id (the ``W`` condition reads its nickname)
_MOVED = {20: P, 23: P, 24: P}                   # the clubs that left Oakland, St. Louis and San Diego
_STADIUM_LINE = {1: R, 3: R, 6: R, 7: R, 8: R, 11: R, 12: R, 14: R, 15: R, 18: R, 19: R, 22: R, 23: R, 24: R, 30: R}
#: key -> {context: condition}; the comment is what the retail recording says (transcribed) and what plays instead
RULES: dict[int, dict[int, str]] = {
    # "visiting us at <stadium>" -> 999 "visiting us for the game."
    9453: {**_STADIUM_LINE, 17: R, 2: A, 4: A, 16: A, 21: A, 22: A, 25: A},
    # "over at <stadium> we had" / "<stadium>." (one shared list; 4 "Erikson Stadium", 29 "Raljon, Maryland")
    # -> 999 "over in the stadium we had" / "the stadium"
    38506: {**_STADIUM_LINE, 0: R, 20: P, 25: A, 4: A, 29: S},
    38550: {**_STADIUM_LINE, 0: R, 20: P, 25: A, 4: A, 29: S},
    # "On the east side of the bay in Oakland" / "on the Mississippi River in St. Louis" / "in San Diego right by
    # Coronado Bay" -> 999 "in the big city we had"
    38502: {20: P, 23: P, 24: P},
    # Berman's pregame city intro (no generic: dropped); 26 "the beautiful new stadium", 29 "suburban Washington, D.C.
    # Raljon, Maryland"; 37 Houston ("home of the great Super Bowl 38") is still true and stays
    # (b82: 51 is the stadium NUMBER of row "Alien Arena" / "Majestic 13", "Roswell, New Mexico, alien arena")
    38800: {**_STADIUM_LINE, 0: R, 17: R, 25: R, 27: R, 28: R, 51: R, 20: P, 23: P, 24: P, 9: C, 21: C, 26: S, 29: S},
    # Berman's team-history blurb, only where it is no longer true (no generic: dropped); 3 "the Bills have had
    # problems even joining the wedding party in recent years", 9 "finally starting to turn the corner"
    38803: {0: C, 3: C, 4: C, 6: C, 8: C, 9: C, 11: C, 13: C, 16: C, 17: C, 22: C, 26: C, 27: C, 28: C, 37: C,
            23: P, 24: P, 29: N},
    # the head-coach intro names the club's 2004 coach (no generic: dropped)
    13850: {team: C for team in TEAMS_2004},
    # Washington's "Redskins" lines on lists of their own (see the module docstring for what plays instead)
    512: {29: N}, 1201: {29: N}, 9414: {29: N}, 9427: {29: N}, 9444: {29: N}, 9456: {29: N}, 50020: {29: N},
    # "your / the St. Louis Rams" (and "Washington Redskins") -> 997 "Your home team." / 998 "The visiting team."
    9467: {29: N, **_MOVED}, 9468: {29: N, **_MOVED},
    # the referee and the PA name the club's city: "St. Louis will not be charged a timeout", "Touchdown, San Diego"
    # (the stream of 12/12, 2:31:56) -> 997 / 998 "The home team ..." / "The visiting team ..."
    **{key: _MOVED for key in (9003, 9012, 9015, 9017, 9018, 9051, 9213, 9252, 9333, 9335, 9336, 9400)},
    # "the St. Louis Rams." for the visitors; its only generic is 999 "a brand new created team.", so 999 goes too
    9454: {**_MOVED, 999: S},
    # Berman's title, "St. Louis, New York, straight ahead" (2:25:12): the city names of the two clubs. See TAKES_PLACE.
    38855: _MOVED, 38856: _MOVED,
    # the bench: "Let's go, St. Louis ..." / "Let's go, Diego ...", "St. Louis! You got six!" / "San Diego, bring it in, TD!"
    40140: {23: P, 24: P}, 50038: {23: P, 24: P},
    # the PA's "And now, your 2004 <club>!" (ruling 3, option a; condition: the 2026 season): no code or director site
    # queues 9455 by value, so it cannot be pointed at 9456. Its real clubs, the 2004 alumni and all-star teams are
    # dropped; its list has no 997, so they would fall back to 999 "And now, your very own created team.", and 999
    # goes too (created teams lose that line); the dated classic teams (100-168) keep theirs.
    9455: {other: S for other in (*TEAMS_2004, 31, 34, 35, 40, 41, 42, 43, 44, 45, 46, 999)},
    # Washington's "Redskins" lines on lists shared only with other "Redskins" lines: the PA (9405, 9413, 9424-9426,
    # 9474-9476), crowd chants (38851/38852, 38247/38248, 38853/38854) and Berman's team names (38859/38860)
    9405: {29: N},
    9413: {29: N},
    9424: {29: N},
    9425: {29: N},
    9426: {29: N},
    9474: {29: N},
    9475: {29: N},
    9476: {29: N},
    38851: {29: N},
    38852: {29: N},
    38859: {29: N, **_MOVED},
    38860: {29: N, **_MOVED},
    38247: {29: N},
    38248: {29: N},
    38853: {29: N},
    38854: {29: N},
    # b81 SB1: the halftime/postgame recaps (list 5602) and the franchise news (list 11166). Without its own line and
    # without the home/visiting lines every club without a recording says the neutral 999 line ("the players")
    **{key: {29: N, 997: W, 998: W} for key in (38996, 38997, 38998, 38999, 39360, 39361, 39362, 39363, 53051, 53052,
                                                51010, 51112, 51155, 51161)},
}
#: list -> {club: the context whose recording it takes over}. Berman recorded "Los Angeles!" and "Las Vegas!" for the
#: created teams of those cities (contexts 50 and 58); one recording can answer to one club only, so the Rams take the
#: first, the Raiders the second, and the Chargers' city is not said. A created team in either city goes unnamed here.
TAKES_PLACE = {5504: {20: 58, 23: 50}}
#: b81 SN1/SN4: take-count key -> (its first stream, retail takes, takes kept, condition); single-variant keys only
TAKES: dict[int, tuple[int, int, int, str]] = {
    51655: (11430, 2, 1, S),     # final picture outro; 11431 "... which of these 12 teams ..." (seven seeds a conference)
    38671: (8155, 2, 1, S),      # sign-off after the Super Bowl; 8156 "Don't forget the Pro Bowl next week"
}
TEAM, TEAM_HOME, TEAM_VISITOR = "team", "team:home", "team:visitor"
ID_OR_999, ID_OR_99, RAW, HIGHLIGHT, CALLER = "id_or_999", "id_or_99", "raw", "highlight", "caller"
PLAYER = "player"
#: key -> its context handler kind (the table at 0x4FC850; see the module docstring)
HANDLERS = {
    9453: ID_OR_999, 38800: ID_OR_999, 13850: ID_OR_999, 9456: ID_OR_999,           # 0x137EC0, 0x10CCE0, 0x138FC0
    38502: HIGHLIGHT, 38506: HIGHLIGHT, 38550: HIGHLIGHT,                            # 0x2B3C10
    38803: TEAM, 1201: TEAM, 9405: TEAM, 9413: TEAM, 9424: TEAM, 9425: TEAM, 9426: TEAM, 9427: TEAM,
    9414: TEAM_HOME, 9455: TEAM_HOME, 9467: TEAM_HOME, 9475: TEAM_HOME,             # 0x139A00
    9468: TEAM_VISITOR, 9474: TEAM_VISITOR, 9476: TEAM_VISITOR,                      # 0x139A20
    38852: TEAM_HOME, 38860: TEAM_HOME, 38248: TEAM_HOME, 38854: TEAM_HOME,          # 0x139A70
    38851: TEAM_VISITOR, 38859: TEAM_VISITOR, 38247: TEAM_VISITOR, 38853: TEAM_VISITOR,  # 0x139AA0
    50020: ID_OR_99, 512: RAW, 9444: CALLER,
    # the relocated clubs' city calls (12/22); 9018 and 9051 have no row, their caller supplies the club
    9003: TEAM_VISITOR, 9012: TEAM, 9015: TEAM, 9017: TEAM, 9018: CALLER, 9051: CALLER, 9213: TEAM, 9252: TEAM,
    9333: TEAM, 9335: TEAM, 9336: TEAM, 9400: TEAM, 9454: TEAM_VISITOR, 38855: TEAM_VISITOR, 38856: TEAM_HOME,
    40140: TEAM_HOME, 50038: ID_OR_99,
    # b81 I36: Berman's loading-screen spots, each with one private list whose every context skips on a 2026 disc.
    # Their rows in the table at 0x4FC850: 38816 -> 0xD2600 (the featured player), 38802-38803 -> 0x139A40 (a club,
    # home or visiting at random, then 0x139A00 / 0x139A20).
    38816: PLAYER, 38802: TEAM,
    14039: ID_OR_999,                                       # the pregame welcome (nfl2k5_stadium_welcome), 0x137EC0
    # b81 SB1: recaps 0x139C10 / 0x139C70 / 0x139CD0 / 0x139D10 / 0x139D40 and news 0x21BE90 / 0x21BEB0 / 0x21C8F0,
    # each a club pointer into 0x1398E0 (or a constant when there is no club)
    **{key: TEAM for key in (38996, 38997, 38998, 38999, 39360, 39361, 39362, 39363, 53051, 53052,
                             51010, 51112, 51155, 51161)},
}
#: handler kind -> the handlers of the table at 0x4FC850 that are that kind (checked against the retail executable)
HANDLER_ADDRESSES = {
    TEAM: (0x1399A0, 0x1399D0, 0x139A40, 0x139AD0, 0x139B20, 0x139B50, 0x139BC0, 0x139B90, 0x139BE0,
           0x139C10, 0x139C70, 0x139CD0, 0x139D10, 0x139D40, 0x21BE90, 0x21BEB0, 0x21C8F0),   # b81 SB1
    TEAM_HOME: (0x139A00, 0x139A70),
    TEAM_VISITOR: (0x139A20, 0x139AA0), ID_OR_999: (0x137EC0, 0x138FC0, 0x10CCE0), ID_OR_99: (0x138230, 0x1382E0),
    RAW: (0x138BE0,), HIGHLIGHT: (0x2B3C10,), CALLER: (), PLAYER: (0xD2600,),
}
#: context list index -> its retail values (u16 little-endian, hex); the pin every edit is checked against
RETAIL_LISTS = {
    773: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e001f0021002200230024002500280029002a002b002c002d002e0064007d009000a200e503e603"),
    824: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e001f0021002200230024002500280029002a002b002c002d002e009000a200e503e603"),
    975: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e0064009000e503e603"),
    2335: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e007b0090009e00a200e703cf07b70b"),
    5504: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e00200021002400250027003000320033003400350036003700380039003a003b005e005f006200"),
    6818: ("00000100020003000400050006000700080009000b000c000d000e000f0011001300140015001700180019001a001b001c00"
        "1f0021002200230024002500260010271127122713271427152716271727182719271a271b271c271d271e271f2720272127"
        "222723272427252726272727282729272a272b272c272d272e27"),
    10039: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
        "19001a001b001c001d001e006300c7002b018f01"),
    2302: ("010002000300040006000700080009000a000b000c000d000e000f001000110012001300150016001700180019001a001e00"
         "1f0020002100250026002700e703"),
    4664: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f0020002500e703"),
    4522: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e00250064007b007d0090009e00a200e703"),
    5121: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00200025003000320033003400350036003700380039003a003b003c003d003e003f004000"
         "410042004300440045004600470049004a004b004c004d004e004f00500051005200530054005500"),
    5224: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f002100220023002500280029002a002b002c002d002e00"),
    2784: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e002500"),
    231: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f002200230024002500280029002a002b002c002d005900e503e603"),
    538: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d0064007d00a200e503e603"),
    1187: ("1f0022002300280029002a002b002c002d002e00a200"),
    1199: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e0025006400e703"),
    1824: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e006400a200e603"),
    1870: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e006400a200e503"),
    2256: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e00a200e503e603"),
    2498: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e00a200e703"),
    2649: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e007b0090009e00a200e503"),
    2697: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e007b0090009e00a200e603"),
    9905: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e0063006400650066006700680069006a006b006c006d006e006f00700071007200730074007500"
         "76007700780079007a007b007c007d007e007f00800081008200c7002b018f01"),
    1056: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e006400a200e503e603"),
    1234: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e006400a200e603e803e903ea03eb03ec03"
         "ed03ee03ef03f003f103f203f303f403f503f603f703f803f903fa03fb03fc03fd03fe03ff03000401040204030404040504"
         "060407040a040b040d0410041104120413041404150416044c048a04ce07"),
    1325: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e0064007d00a200e503e703e803e903ea03"
         "eb03ec03ed03ee03ef03f003f103f203f303f403f503f603f703f803f903fa03fb03fc03fd03fe03ff030004010402040304"
         "04040504060407040a040b040d0410041104120413041404150416044c0465048a04cd07cf07102711271227132714271527"
         "16271727182719271a271b271d271e271f2720272127222723272427252726272727282729272a272b272c272d272e272f27"
         "32273327382739273b273c273d277427f52af82af92afa2afb2afc2afd2afe2aff2a002b012b022b032b052b062b072b082b"
         "092b0a2b0b2b0c2b0d2b0e2b0f2b102b112b122b132b142b152b162b172b1a2b1b2b202b212b232b242b252b5c2bdd2e224e"
         "234e244e254e264e274e284e294e2a4e2b4e2d4e2e4e2f4e304e314e324e334e344e354e364e374e384e394e3a4e3b4e3c4e"
         "3d4e3f4e424e434e484e494e4b4e4c4e4d4e05520a520b520c520d520e520f52105211521252135215521652175218521952"
         "1a521b521c521d521e521f5220522152225223522452255227522a522b5230523152335234523552ed553275337534753575"
         "36753775387539753a753b753e753f754075437544754575467547754a754c754d751a791b791c791d791e791f7920792179"
         "227923792679277928792b792c792d792e792f79327934793579429c439c459c479c4a9c4b9c509c579c2aa02ba02da02fa0"
         "32a033a038a03fa0"),
    1630: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e0064007d00a200e503e803e903ea03eb03"
         "ec03ed03ee03ef03f003f103f203f303f403f503f603f703f803f903fa03fb03fc03fd03fe03ff0300040104020403040404"
         "0504060407040a040b040d0410041104120413041404150416044c0465048a04cd0717271d271e27ff2a052b062b2d4e1552"
         "4975"),
    1732: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e0064007d00a200e503e803e903ea03ec03"
         "ed03ee03ef03f003f103f203f303f403f503f603f703f803f903fa03fb03fc03fd03fe03ff03000401040204030404040504"
         "060407040a040b040d0410041104120413041404150416044c0465048a04cd07"),
    2745: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e0025006400a200"),
    5423: ("000001000500060008000a000b000c000d000e000f00100011001200130014001500180019001b001d00"),
    5555: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e00210025003a005c005d005e005f00600061006200"),
    4460: ("00000100020003000400050006000700080009000a000b000c000d000e000f0010001100120013001400150016001700180019"
           "001a001b001c001d001e001f002100220023002500280029002a002b002c002d002e0064007b007d009000a200e503e603e703"),
    5445: ("00000100020003000400050006000700080009000a000b000c000d000e000f0010001100120013001400150016001700180019"
           "001a001b001c001d001e001f002100220023002500280029002a002b002c002d002e005c005d005e005f006000610062006400"
           "7b007d009000a200e503e603e703"),
    # b81 SB1: the recaps (5602) and the franchise news (11166)
    5602: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
           "19001a001b001c001d001e001f002100220023002500280029002a002b002c002d002e00a200e503e603e703"),
    11166: ("00000100020003000400050006000700080009000a000b000c000d000e000f0010001100120013001400150016001700180019"
            "001a001b001c001d001e001f002100220023002500280029002a002b002c002d002e00e503e603e703"),
    2385: ("00000100020003000400050006000700080009000a000b000c000d000e000f00100011001200130014001500160017001800"
         "19001a001b001c001d001e001f00220023002500280029002a002b002c002d002e006400650066006700680069006a006b00"
         "6c006d006e006f0070007100720073007400750076007700780079007a007b007c007d007e007f0080008100820083008400"
         "850086008700880089008a008b008c008d008e008f0090009100920093009400950096009700980099009a009b009c009d00"
         "9e009f00a000a100a200a300a400a500a600a700a800e703"),
    # b81 I36: Berman's 2004 star-player loading spots (5268) and team/coach outlooks (5192); each list has one key
    5268: ("02000c0024002900730092009e00d700e500250166019701d20113021602c302c602d50206030a0319031a0350035703b703"
           "c603f00300042a042e0452046f047c04ab04b704dd041e0520055605660591059405a605cb050b0618061906440666067c06"
           "b006b306bf06f006f506050765079407a207a307a407a507a607a907aa07ab07ee07fd0705084208720a740a940a980a990a"
           "9b0aa00aa10aa20aad0ae20ae30ae70ae80aeb0aec0a290bc30bdc0bde0bf90b030c150c180c2a0c2d0c460c480c580c750c"
           "810c910c920c970cc70c650dcf0de70df50df90d030e090e390e530e5c0e760e830e960e9e0ea20ea50ed60e2211ad13ae13"
           "c813ec13f1130b14241426143714501467147d14881489141915d318fd1803190b192f194019421968198719a419a819da19"
           "051a121a151a1c1a"),
    5192: ("f023f123f223f323f423f523f623f723f823f923fa23fb23fc23fd23fe23ff23002401240224032404240524062407240824"
           "09240a240b240c240e241524"),
}
#: retail display names of the stadium rows a ``row`` condition reads (data/nfl2k5_modern_venues_2026/names.json)
RETAIL_ROWS = {0: "Arizona Stadium", 1: "The Georgia Dome", 3: "Ralph Wilson Stadium", 6: "Paul Brown Stadium",
               7: "Texas Stadium", 8: "INVESCO Field at Mile High Stadium", 11: "The RCA Dome", 12: "ALLTEL Stadium",
               14: "Pro Player Stadium", 15: "H. H. H. Metrodome", 17: "The Louisiana Super Dome",
               18: "Giants Stadium", 19: "Giants Stadium", 22: "Heinz Field", 23: "Edward Jones Dome ",
               24: "QUALCOMM Stadium", 25: "San Francisco Park", 27: "Tampa Bay Stadium", 28: "Titans Coliseum",
               30: "The Cleveland Browns Stadium", 51: "Alien Arena"}
#: the stadium numbers up to this one are the club rows, whose asset code digits equal their number ("row s18")
CLUB_ROW_NUMBERS = 32
RETAIL_PLACES = {20: "Oakland", 23: "St. Louis", 24: "San Diego"}
RETAIL_NICKNAMES = {29: "Redskins"}
#: the 2004 head coach of each club (retail roster), by speech id
RETAIL_COACHES = {0: "Green", 1: "Mora Jr.", 2: "Billick", 3: "Mularkey", 4: "Fox", 5: "Smith", 6: "Lewis",
                  7: "Coach", 8: "Shanahan", 9: "Mariucci", 10: "Sherman", 11: "Dungy", 12: "Del Rio", 13: "Vermeil",
                  14: "Wannstedt", 15: "Tice", 16: "Belichick", 17: "Haslett", 18: "Coughlin", 19: "Edwards",
                  20: "Turner", 21: "Reid", 22: "Cowher", 23: "Martz", 24: "Schottenheimer", 25: "Erickson",
                  26: "Holmgren", 27: "Gruden", 28: "Fisher", 29: "Gibbs", 30: "Davis", 37: "Capers"}


class StaleSpeechError(ValueError):
    pass


def require(ok: bool, message: str) -> None:
    if not ok:
        raise StaleSpeechError(message)


def _rel(body: bytes, field: int) -> int:
    return field + struct.unpack_from("<I", body, field)[0] - 1


def _rows(body: bytes) -> Iterable[tuple[int, int, int, int]]:
    """(key, its position-in-row variant count, list-index array offset, first stream) for every third-table key."""
    table = _rel(body, 0x38)
    for row in range(body[0x42]):
        at = table + 16 * row
        _mask, count, variants = struct.unpack_from("<HHB", body, at + 8)
        keys_at = _rel(body, at)
        keys = struct.unpack_from(f"<{count}H", body, keys_at)
        index_at = _rel(body, at + 4)
        for p, key in enumerate(keys):
            first = struct.unpack_from("<H", body, keys_at + 2 * (count + p))[0]
            yield key, variants, index_at + 2 * variants * p, first


def context_lists(body: bytes) -> tuple[dict[int, list[int]], dict[int, set[int]], int]:
    """(key -> its context list indexes, list index -> the keys that use it, body offset of the lists table) for the
    third table of a lines SPCI body (rows: keys, list-index array, u16 mask, u16 count, u8 variants)."""
    by_key: dict[int, list[int]] = {}
    users: dict[int, set[int]] = {}
    for key, variants, index_at, _first in _rows(body):
        for v in range(variants):
            index = struct.unpack_from("<H", body, index_at + 2 * v)[0]
            by_key.setdefault(key, []).append(index)
            users.setdefault(index, set()).add(key)
    return by_key, users, _rel(body, 0x3C)


def first_streams(body: bytes) -> dict[int, int]:
    """key -> its first lines.bin stream (third table)."""
    return {key: first for key, _variants, _index_at, first in _rows(body)}


def _list_at(lists: int, index: int) -> int:
    return lists + 2 * index


def list_values(body: bytes, lists: int, index: int) -> tuple[int, ...]:
    at = _list_at(lists, index)
    count = struct.unpack_from("<H", body, at)[0]
    return struct.unpack_from(f"<{count}H", body, at + 2)


def retail_values(index: int) -> tuple[int, ...]:
    raw = bytes.fromhex(RETAIL_LISTS[index])
    return struct.unpack(f"<{len(raw) // 2}H", raw)


# b81 I36: Berman's 2004 star-player loading spots (key 38816, list 5268) and team/coach outlooks (key 38802, list
# 5192) are 2004-taped, not stale by team: every context on the key's private list is skipped on a 2026 disc.
RULES[38816] = {ctx: S for ctx in retail_values(5268)}
RULES[38802] = {ctx: S for ctx in retail_values(5192)}


def list_state(index: int, values: tuple[int, ...]) -> str:
    """retail / applied (only rule contexts of its keys set to 0xFFFF) / foreign."""
    retail = retail_values(index)
    if values == retail:
        return "retail"
    if len(values) != len(retail):
        return "foreign"
    allowed = {c for key, rule in RULES.items() if index in _LIST_KEYS.get(key, ()) for c in rule}
    changed = [(r, v) for r, v in zip(retail, values) if r != v]
    taken = {donor: club for club, donor in TAKES_PLACE.get(index, {}).items() if club in allowed}
    return "applied" if all((v == SKIP and r in allowed) or taken.get(r) == v for r, v in changed) else "foreign"


#: key -> the retail context lists it uses (one per speaker variant), checked against the disc in plan_lists
_LIST_KEYS = {
    9453: (2302,), 38506: (4664,), 38550: (4664,), 38502: (4522,), 38800: (5121,), 38803: (5224,),
    **{key: (773,) for key in (9003, 9012, 9015, 9017, 9213, 9252, 9333, 9335, 9336)}, 9018: (824,), 9051: (824,),
    9400: (975,), 9454: (2335,), 38855: (5504,), 38856: (5504,), 40140: (6818,), 50038: (10039,),   # 12/22
    38816: (5268,), 38802: (5192,),                          # b81 I36, one list and one key each
    13850: (2784,), 9455: (2385,), 512: (231,), 1201: (538,), 9414: (1187, 1199), 9427: (1824, 1870),
    9444: (2256,), 9456: (2498,), 9467: (2649,), 9468: (2697,), 50020: (9905,), 9405: (1056,),
    9413: (1056,), 9424: (1234, 1325), 9425: (1234, 1630), 9426: (1234, 1732), 9474: (2745,),
    9475: (2745,), 9476: (2745,), 38851: (5423,), 38852: (5423,), 38859: (5555,), 38860: (5555,),
    38247: (4460,), 38248: (4460,), 38853: (5445,), 38854: (5445,),
    **{key: (5602,) for key in (38996, 38997, 38998, 38999, 39360, 39361, 39362, 39363, 53051, 53052)},   # b81 SB1
    **{key: (11166,) for key in (51010, 51112, 51155, 51161)},
}


def plan_lists(body: bytes) -> dict[int, tuple[int, ...]]:
    """list index -> current values, after checking the table shape: every rule key uses exactly its pinned lists,
    no other key uses them, keys sharing a list share its rules, and every list is retail or edited by this owner."""
    by_key, users, lists = context_lists(body)
    out = {}
    for key, rule in RULES.items():
        require(tuple(by_key.get(key, ())) == _LIST_KEYS[key], f"key {key} does not use its pinned context lists")
        for index in by_key[key]:
            others = users[index] - set(RULES)
            require(not others, f"context list {index} is shared with keys {sorted(others)}")
            for other in users[index]:
                require(RULES[other] == rule, f"keys {key} and {other} share list {index} with different rules")
            values = list_values(body, lists, index)
            require(list_state(index, values) != "foreign", f"context list {index} is not the retail one; refusing")
            out[index] = values
    return out


def stream_of(first: int, key: int, variant: int, context: int) -> int:
    """The lines.bin stream of (key, speaker variant, context) for a key of ``_LIST_KEYS`` (retail positions; this
    owner never changes a count, so the numbering holds on an edited index too)."""
    lists = _LIST_KEYS[key]
    return first + sum(len(retail_values(i)) for i in lists[:variant]) + retail_values(lists[variant]).index(context)


def spoken(body: bytes, key: int, context: int, side: str) -> tuple[int, list[int | None]] | None:
    """What the game plays for ``key`` when its handler is given the club or stadium ``context`` and that club is on
    ``side`` ("home" / "visitor"): (the context the handler returns, the stream per speaker variant or None when the
    phrase is dropped). None for a key whose context source is not traced (``caller``)."""
    by_key, _users, lists = context_lists(body)
    first = first_streams(body)[key]
    variants, at = [], first
    for index in by_key[key]:
        values = list_values(body, lists, index)
        variants.append((values, at))
        at += len(values)

    def recorded(c: int) -> bool:
        return any(c in values for values, _ in variants)

    kind = HANDLERS[key]
    if kind == CALLER:
        return None
    if kind in (TEAM, TEAM_HOME, TEAM_VISITOR):
        side_line = HOME_LINE if side == "home" else VISITOR_LINE
        ctx = context if context != GENERIC_LINE and recorded(context) else (
            side_line if recorded(side_line) else GENERIC_LINE)
    elif kind == ID_OR_999:
        ctx = context if recorded(context) else GENERIC_LINE
    elif kind == ID_OR_99:
        ctx = context if recorded(context) else NO_CLUB_LINE
    elif kind in (RAW, PLAYER):
        # PLAYER: the id itself; when id + 10000*k is recorded the game may pick one of those at random instead, which
        # only matters for a list that still has them (every context of the I36 lists is skipped)
        ctx = context
    else:                                       # HIGHLIGHT, with [0xA99884] set (otherwise the context is always 1)
        ctx = context if context != GENERIC_LINE and recorded(context) else (
            HOME_LINE if recorded(VISITOR_LINE) and side == "home" else (
                VISITOR_LINE if recorded(GENERIC_LINE) and side == "visitor" else GENERIC_LINE))
    out: list[int | None] = []
    for v in range(len(variants)):
        order = [(v, ctx), (v, GENERIC_LINE)] + [(u, c) for u in range(len(variants)) if u != v
                                                 for c in (ctx, GENERIC_LINE)]
        hit = next((variants[u][1] + variants[u][0].index(c) for u, c in order if c in variants[u][0]), None)
        out.append(hit)
    return ctx, out


def sides(key: int) -> tuple[str, ...]:
    kind = HANDLERS[key]
    return ("home",) if kind == TEAM_HOME else ("visitor",) if kind == TEAM_VISITOR else ("home", "visitor")


def now_plays(body: bytes, key: int, context: int) -> dict[str, Any]:
    """{side: [stream or None per speaker variant]} for one context of ``key`` on this body ("untraced" for 9444)."""
    out: dict[str, Any] = {}
    for side in sides(key):
        result = spoken(body, key, context, side)
        if result is None:
            return {"untraced": "the caller supplies the context (no handler row); dropped or the home/visiting line"}
        out[side] = result[1]
    return out


# merge round 3: the stadium-line keys (rules built on the per-stadium row contexts, most of them still rows); a kept Washington keeps
# its own line on these (stream-redskins W4), while its season rule on team lines (e.g. 9455) still applies (stream-ui-text I29)
_STADIUM_KEYS = frozenset(key for key, rule in RULES.items()
                           if 2 * sum(rule.get(c) == R for c in _STADIUM_LINE) >= len(_STADIUM_LINE))


def decide(facts: dict[str, Any], *, keep_washington: bool = False,
           keep_washington_redskins: bool = False) -> dict[int, dict[int, str]]:
    """key -> {context: reason} for every rule whose condition holds on this disc.

    Keeping the old Washington name (``keep_washington``, stream-redskins W4; ``keep_washington_redskins``, the same
    choice under stream-ui-text's I29 name; merge round 3 merged both): Washington's own nickname rules (``N``),
    its stadium lines (the season rule on a stadium-line key) and the neutral-fallback rules that exist because
    Washington was renamed (``W``) are skipped. Every other rule, Washington's season rules on its team lines and the
    coach line included, still applies."""
    keep = bool(keep_washington or keep_washington_redskins)
    rows, teams, season = facts["rows"], facts["teams"], bool(facts.get("season_2026"))
    out: dict[int, dict[int, str]] = {}
    for key, rule in RULES.items():
        for ctx, cond in rule.items():
            if keep and (cond == W or (ctx == WASHINGTON and (cond == N or (cond == S and key in _STADIUM_KEYS)))):
                continue
            team = teams.get(ctx, {})
            if cond == R:
                label = f"row s{ctx:02d}" if ctx <= CLUB_ROW_NUMBERS else f"stadium number {ctx}"
                why = (f"{label} shows {rows[ctx]!r}" if ctx in rows and ctx in RETAIL_ROWS
                       and not same_name(rows[ctx], RETAIL_ROWS[ctx]) else None)
            elif cond == A:
                why = "named a building already gone in 2004"
            elif cond == P:
                why = (f"the club's city is {team.get('city')!r}" if team.get("city") not in (None, RETAIL_PLACES[ctx])
                       else None)
            elif cond == N:
                why = (f"the club's nickname is {team.get('nickname')!r}"
                       if team.get("nickname") not in (None, RETAIL_NICKNAMES[ctx]) else None)
            elif cond == S:
                why = "the build uses the 2026 season" if season else None
            elif cond == W:
                washington = teams.get(WASHINGTON, {})
                why = (f"Washington's nickname is {washington.get('nickname')!r}: every club without a recording takes "
                       "the neutral line" if washington.get("nickname") not in (None, RETAIL_NICKNAMES[WASHINGTON])
                       else None)
            else:
                why = (f"the club's head coach is {team.get('coach')!r}"
                       if team.get("coach") not in (None, RETAIL_COACHES[ctx]) else None)
            if why:
                out.setdefault(key, {})[ctx] = why
    return out


def _take_rows(body: bytes) -> Iterable[tuple[int, int, int, int, int]]:
    """(key, first stream, variants, variant mask, offset of its take counts) for every second-table key."""
    table = _rel(body, 0x34)
    for row in range(body[0x41]):
        at = table + 16 * row
        count, mask, variants = struct.unpack_from("<HHB", body, at + 8)
        keys_at, takes_at = _rel(body, at), _rel(body, at + 4)
        keys = struct.unpack_from(f"<{count}H", body, keys_at)
        for p, key in enumerate(keys):
            first = struct.unpack_from("<H", body, keys_at + 2 * (count + p))[0]
            yield key, first, variants, mask, takes_at + variants * p


def take_firsts(body: bytes) -> dict[int, int]:
    """key -> its first lines.bin stream (second table)."""
    return {key: first for key, first, _variants, _mask, _at in _take_rows(body)}


def take_sites(body: bytes) -> dict[int, dict[str, int]]:
    """The ``TAKES`` keys: {key: first stream, takes, variants (mult), mask, body offset of the take count}."""
    found: dict[int, dict[str, int]] = {}
    for key, first, variants, mask, at in _take_rows(body):
        if key in TAKES:
            require(key not in found, f"take key {key} is listed twice in the speech index")
            found[key] = {"first": first, "takes": body[at], "mult": variants, "mask": mask, "offset": at}
    return found


def take_state(body: bytes) -> str:
    """retail / applied (some or all ``TAKES`` counts lowered) / foreign, after checking each key's shape."""
    sites = take_sites(body)
    states = set()
    for key, (first, retail, kept, _cond) in TAKES.items():
        site = sites.get(key)
        if site is None or site["mult"] != 1 or site["first"] != first or site["takes"] not in (retail, kept):
            return "foreign"
        states.add("retail" if site["takes"] == retail else "applied")
    return "applied" if "applied" in states else "retail"


def decide_takes(facts: dict[str, Any]) -> dict[int, str]:
    """take key -> reason for every ``TAKES`` entry whose condition holds (only ``season`` is used)."""
    season = bool(facts.get("season_2026"))
    return {key: "the build uses the 2026 season" for key, (_f, _r, _k, cond) in TAKES.items()
            if cond == S and season}


def _foreign_take(site: dict[str, int] | None, key: int) -> str | None:
    """Why this key's take row is not one this module may change (None when it is retail or already lowered)."""
    first, retail, lowered, _cond = TAKES[key]
    if site is None:
        return "the key is not in the speech index's take table"
    if site["mult"] != 1 or site["first"] != first:
        return (f"its take row is not the retail one (first stream {site['first']}, {site['mult']} speaker variants; "
                f"retail: {first}, 1)")
    if site["takes"] not in (retail, lowered):
        return f"its take count is {site['takes']}, not the retail {retail}"
    return None


def patch_takes(body: bytes, decisions: dict[int, str],
                keep_streams: Iterable[int] = ()) -> tuple[bytes, dict[str, Any]]:
    """The body with each decided key's take count lowered (retail or already lowered only), except a key whose
    dropped take the user's own commentary replaced (``keep_streams``). A key whose take row is not the retail one
    (another tool's speech index) is left alone and listed in ``skipped``; the other keys still apply (b81 SN1/SN4
    review F4: one unexpected count used to stop the whole step, list edits included)."""
    keep = frozenset(keep_streams)
    if not decisions:
        return body, {"edits": [], "changed_bytes": 0, "kept_for_user_recordings": [], "skipped": []}
    sites = take_sites(body)
    out = bytearray(body)
    edits, kept, skipped = [], [], []
    for key in sorted(decisions):
        first, retail, lowered, _cond = TAKES[key]
        why = _foreign_take(sites.get(key), key)
        if why is not None:
            skipped.append({"key": key, "dropped_streams": list(range(first + lowered, first + retail)),
                            "reason": why})
            continue
        dropped = set(range(first + lowered, first + retail))
        if keep & dropped:
            kept.append({"key": key, "streams": sorted(keep & dropped)})
            continue
        out[sites[key]["offset"]] = lowered
        edits.append({"key": key, "takes": lowered, "kept_stream": first, "dropped_streams": sorted(dropped),
                      "body_offset": f"0x{sites[key]['offset']:X}"})
    result = bytes(out)
    require(take_firsts(result) == take_firsts(body), "a take-count edit moved a stream number")
    changed = sum(1 for a, b in zip(body, result) if a != b)
    return result, {"edits": edits, "changed_bytes": changed, "kept_for_user_recordings": kept, "skipped": skipped}


def skipped_notes(skipped: Iterable[dict[str, Any]]) -> list[str]:
    """One plain line per SportsCenter take left alone (for the build's notes)."""
    return [f"SportsCenter line {item['key']} was left as it is: {item['reason']} (another tool changed this disc's "
            f"commentary index), so its recording{'s' if len(item['dropped_streams']) != 1 else ''} "
            f"{', '.join(map(str, item['dropped_streams']))} can still play. The other commentary fixes were applied."
            for item in skipped]


def _patch_all(body: bytes, decisions: dict[int, dict[int, str]], takes: dict[int, str],
               keep_streams: Iterable[int]) -> tuple[bytes, dict[str, Any]]:
    keep = frozenset(keep_streams)
    lists, receipt = patch_body(body, decisions, keep)
    result, take_receipt = patch_takes(lists, takes, keep)
    return result, {**receipt, "changed_bytes": sum(1 for a, b in zip(body, result) if a != b),
                    "take_edits": take_receipt["edits"],
                    "takes_kept_for_user_recordings": take_receipt["kept_for_user_recordings"],
                    "takes_skipped": take_receipt["skipped"]}


def disc_facts(path: Path | str) -> dict[str, Any]:
    """Stadium display names by stadium number (record +0x7C), and each club's city, nickname and head coach by speech id, read from the built disc."""
    from . import nfl2k5_coach_staff as staff
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(path) as archive:
        body = archive.read_entry(rr.ROST_OUTER_INDEX)[rr.RESOURCE_HEADER_SIZE:]
    rows = stadium_names_by_number(body)
    document = rr.RosterDocument(body, base=0)
    teams: dict[int, dict[str, Any]] = {}
    for coach in staff.read_roster(body):
        team = document.teams[coach.club.index]
        teams[coach.club.asset] = {"city": team.city, "nickname": team.nickname, "coach": coach.last}
    return {"rows": rows, "teams": teams}


def patch_body(body: bytes, decisions: dict[int, dict[int, str]],
               keep_streams: Iterable[int] = ()) -> tuple[bytes, dict[str, Any]]:
    """The body with every decided (key, context) set to 0xFFFF in the key's lists, except a (list, context) whose
    recording, for any key using that list, is in ``keep_streams`` (the user's own commentary)."""
    keep = frozenset(keep_streams)
    plan_lists(body)
    by_key, users, lists = context_lists(body)
    first = first_streams(body)
    out = bytearray(body)
    edits, kept = [], []
    for key, contexts in sorted(decisions.items()):
        for index in by_key[key]:
            retail = retail_values(index)
            for ctx in sorted(contexts):
                if ctx not in retail:
                    continue                                    # this variant's list has no such context
                mine = sorted(stream_of(first[u], u, v, ctx) for u in users[index]
                              for v, i in enumerate(_LIST_KEYS[u]) if i == index)
                if keep & set(mine):
                    kept.append({"key": key, "list": index, "context": ctx, "streams": sorted(keep & set(mine))})
                    continue
                at = _list_at(lists, index) + 2 + 2 * retail.index(ctx)
                struct.pack_into("<H", out, at, SKIP)
                edits.append({"key": key, "list": index, "context": ctx, "body_offset": f"0x{at:X}"})
                donor = TAKES_PLACE.get(index, {}).get(ctx)
                if donor is None or keep & {stream_of(first[u], u, v, donor) for u in users[index]
                                            for v, i in enumerate(_LIST_KEYS[u]) if i == index}:
                    continue
                at = _list_at(lists, index) + 2 + 2 * retail.index(donor)
                struct.pack_into("<H", out, at, ctx)
                edits.append({"key": key, "list": index, "context": ctx, "takes_over": donor,
                              "body_offset": f"0x{at:X}"})
    result = bytes(out)
    changed = sum(1 for a, b in zip(body, result) if a != b)
    plays = {}
    for key, contexts in sorted(decisions.items()):
        removed = [c for c in sorted(contexts) if not any(k["key"] == key and k["context"] == c for k in kept)]
        if removed:
            plays[str(key)] = {"kind": HANDLERS[key], "context": removed[0], **now_plays(result, key, removed[0])}
    return result, {"edits": edits, "changed_bytes": changed, "kept_for_user_recordings": kept, "now_plays": plays}


def _read_body(archive: Any) -> tuple[Any, int, bytes]:
    entry = archive.entries[SPCI_OUTER_INDEX]
    raw = archive.read(entry.virtual_offset, entry.size)
    at = find_spci(raw)
    return entry, at, raw[at + 0x20:at + 0x20 + SPCI_STORED]


def apply_to_image(path: Path | str, *, season_2026: bool = False, keep_streams: Iterable[int] = (),
                   keep_washington_redskins: bool = False,
                   progress: Callable[[str], None] | None = None,
                   keep_washington: bool = False) -> dict[str, Any]:
    """Apply the rules that hold on this built COPY (in place, read back). Idempotent; a context already skipped
    stays skipped; a disc whose roster cannot be read is left alone. ``keep_streams``: lines streams the user's own
    commentary replaced (left reachable). ``keep_washington_redskins``: leave Washington's old-name booth lines alone
    (the build kept the name; see ``decide``)."""
    from . import nfl2k5_roster_records as rr
    say = progress or (lambda _m: None)
    head = {"owner": OWNER, "schema": SCHEMA, "label": LABEL, "runtime_witnessed": False}
    try:
        facts = disc_facts(path)
    except (OSError, ValueError, KeyError, IndexError, AttributeError, struct.error) as exc:
        return {**head, "state": "skipped", "reason": f"no readable roster: {exc}", "changed_bytes": 0}
    decisions = decide({**facts, "season_2026": season_2026}, keep_washington=keep_washington,
                       keep_washington_redskins=keep_washington_redskins)
    takes = decide_takes({**facts, "season_2026": season_2026})
    if not decisions and not takes:
        return {**head, "state": "not_needed", "reason": "no rule holds on this disc", "changed_bytes": 0}
    with rr._outer_image()(path, writable=True) as archive:
        entry, at, body = _read_body(archive)
        result, receipt = _patch_all(body, decisions, takes, keep_streams)
        if receipt["changed_bytes"]:
            say(f"Stale booth lines: {len(receipt['edits'])} team and stadium contexts now take the game's own line or "
                f"none; {len(receipt['take_edits'])} SportsCenter "
                + ("line keeps its" if len(receipt["take_edits"]) == 1 else "lines keep their") + " first take only")
            start = entry.virtual_offset + at + 0x20
            for i in range(0, SPCI_STORED, 2):
                if body[i:i + 2] != result[i:i + 2]:
                    require(archive.write(start + i, result[i:i + 2]) == 2, "short write in the speech index")
            back = archive.read(start, SPCI_STORED)
            require(back == result, "the speech index did not read back")
        for note in skipped_notes(receipt["takes_skipped"]):
            say(note)
    return {**head, "state": "applied", "decisions": {str(k): v for k, v in decisions.items()},
            "take_decisions": {str(k): v for k, v in takes.items()}, **receipt,
            "user_notes": skipped_notes(receipt["takes_skipped"])}


def pending_bytes(path: Path | str, *, season_2026: bool = False, keep_streams: Iterable[int] = (),
                  keep_washington_redskins: bool = False, keep_washington: bool = False) -> int:
    """Bytes a fresh apply would still change on this disc (0 = every rule that holds is in place): the late-step
    survival check after the final archive pass."""
    from . import nfl2k5_roster_records as rr
    facts = {**disc_facts(path), "season_2026": season_2026}
    decisions = decide(facts, keep_washington=keep_washington, keep_washington_redskins=keep_washington_redskins)
    takes = decide_takes(facts)
    if not decisions and not takes:
        return 0
    with rr._outer_image()(path) as archive:
        _entry, _at, body = _read_body(archive)
    return _patch_all(body, decisions, takes, keep_streams)[1]["changed_bytes"]
