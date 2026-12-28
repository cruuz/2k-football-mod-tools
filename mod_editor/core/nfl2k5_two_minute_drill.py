"""The 2-Minute Drill: one offense, 2:00 on the clock, from its own 25, over and over (beta 81).

Real downs and the real clock, in the practice places. A score, a turnover or a failed fourth down starts it over, and it
loops until you quit.

The game has nearly all of it: its Situation mode (mode word 8) starts a real match at any down, spot, clock and score.
Practice has the places. The drill is a practice until the field is loaded and a situation from there on:

* Game Modes gets one more row that opens practice's own Team Select (teams, sides and uniforms, no stadium line). Entering
  it does what Scrimmage Settings does (two teams, the practice field) and arms the drill: 2 in a word of its own,
  which every practice screen takes back;
* Practice Type gets a fifth choice behind Kickoff, in Scrimmage Settings of the main menu and of the Coach's Desk. The
  type word 0xE601D4 stays inside the game's own 0 to 3 (Full Scrimmage); the armed word is what makes it the drill;
* the match loader picks the place and the weather for a practice as always (nfl2k5_practice_places), and right after that
  the armed drill becomes a situation: 4th quarter, 2:00, 0 to 0, three timeouts each, 1st and 10 at the own 25 (START_YARD);
* mode word and situation words lie in the block every save begins with (0xE5FF80 to 0xE60260). They are only borrowed:
  put aside before the drill writes them, and given back when the match is torn down (0x64CB3), so the screen behind it, a
  save made there and the user's own Situation find what was there before the drill;
* the coaches and the players on the sideline stay at home, as in practice;
* the situation word 0xE6014C, 0 or 1 in the game, is 2 while the drill is on the field: the Guardian Caps
  (nfl2k5_guardian_cap_nxt) know the drill by it. Four checks "is it 1?" become "is it not 0?"
  (start of the match, both scores, the sum of a team's points); two stay: no Situation row in the pause menu, no reward;
* a situation heals every player when it starts (0x10BFD2), the drill does not: who may play was settled with the place, by
  the practice rules, so a franchise's injured players stay out (nfl2k5_practice_injuries);
* after each play the game applies one record (0xB90A0): down, spot, who has the ball. If the play brought points, another
  kind of down, the other team's ball or 0:00, it was the last one of the series: the record before it goes in again, as
  for a down that is played over, so time, down and distance stand through the scenes, with the 6 or 3 points on the board
  (the game counts the score from its records), and a new series is due: 3 in the armed word. A play that is still running
  at 0:00 is played out and counts;
* when the next huddle is announced (0xAF260, state 0xB) and a series is due, the drill's first record goes in through the
  game's own 0xB90A0: 1st and 10, 2:00, 0 to 0 and three timeouts, all at once. No play belongs to that record, so it is
  not booked as one (0x1BB570: LAST PLAY read "PrePlay Penalty Declined" with an empty picture). A computer on defense
  has no timeouts, a person there has three;
* 0:00 between two plays would end the quarter (0x157EAE); in the drill a new series is due and the referee stops the match
  the way he does for the two-minute warning (0xA0190, without its words and its film): open boards go away, the called
  plays are taken back, both teams walk to the huddle, and the next one starts the series. Straight to the huddle state is
  not enough: at the line the players would stand where they stood, and the new line of scrimmage puts the defense offside.

The home side has the ball and the away side defends, so the side chosen on Team Select is the choice between them.
"""
from __future__ import annotations

import struct

from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_late_page import LatePage, branch

OWNER, STATE_OWNER = "nfl2k5_two_minute_drill", "nfl2k5_two_minute_drill_state"
CODE_SIZE = 0x690
DATA = 0x400                          # behind the code, only read: row table, event list, event record, descriptor, name
START_YARD, SECONDS, TIMEOUTS, TO_GO = 25, 120, 3, 10
YARD = 91.44                          # field units
FORGET_PAGE = 0xABEB0                                          # the game's own, after a change of possession: no page remembered
MODE, ARMED, DUE = 0xE5FF80, 2, 3                             # own word: 0, armed, or armed and the next huddle starts a series
IN_DRILL = 2
OWN_SITUATION, BORROWED = 0xE6014C, 12                        # 1 = the user's own situation, 2 = the drill's; its words up to 0xE60178
TYPE, KICKOFF, FULL_SCRIMMAGE = 0xE601D4, 3, 1
SITUATION = 8
HOME, AWAY = 0xE5FC20, 0xE5FC60
OFFENSE_BEFORE, CLOCK, POSSESSION = 0xE60288, 0xE6028C, 0xE60158
DEFENSE, PERSONS = 0xE60284, 0x30                             # the team without the ball; its list of controllers, 0 = none
LAST_RECORD = 0xE602D8
STATE = 0xE602B8                                              # 0xb = the play screen
CLOCK_RULES, WARNING_GIVEN = 0xE602FC, 0x20                   # rule bits of the period; the two-minute warning was given
ROWS, ROW, ROW_COUNT, ROW_AFTER = 0x501460, 0x34, 7, 5     # Situation is the fifth; the drill stands right below it
EVENTS, EVENT_COUNT, ENTER_RECORD, SCREEN = 0x527588, 10, 0x5274F8, 0x5275F8
NAME = "2-Minute Drill"
BUILD_CAPTION = "2-Minute Drill in Game Modes (experimental)"
HELP_TEXT = ("Adds a 2-Minute Drill to Game Modes and to the practice types of Scrimmage and MyNFL practice. On the practice "
             "field you get 2:00 on the clock, 1st and 10 at your own 25, three timeouts and no huddle if you like, with the "
             "game's real downs, clock and penalties. A score, a turnover, a punt, a failed fourth down or 0:00 starts it over, "
             "until you quit from the pause menu. The home side has the ball, the away side defends. Scrimmage Line and Yards To "
             "Go do not apply to it. Needs the 128 MB memory option.")
GUARDS = (("play menu forgets its page", FORGET_PAGE, 0x17, "6dd15a0e27ecea90aebc9f217a9cb4f015e3e653f5ed9cdb672c23e8e3305923"),
          ("record of a play", 0xB90A0, 0xEB, "c8d75d5af0be4aa60714817245ebca2c000e73f97e51c572ecd6948fcd718167"), ("game clock", 0x157D40, 0x178, "dd8f7f6861393754885444325ecf43c10c5d2f44540d4296bb15c4d1ec9e6e85"),
          ("situation start", 0x10C040, 0x233, "3e8ddb022d250888d0cd934b032a4473ba6380a99830c81ac3e49deaf079f9fc"), ("practice defaults", 0x148AD0, 0x6B, "0819a4ae3e470f7a23dabb746e807b28ba16a11ace877c2c6dfced598ce48bdf"),
          ("state writer", 0x10BD80, 0x54, "8ee9ac66290dc9868b65125a5165b5a54361eec905f23ccb7c9dcf921e6b1a92"),
          ("state writer, second part", 0x10BDD9, 0x229, "e39932738d2bd2d8001760581ed50c6da5ca051737a0d7335c5ef6f3606557f7"), ("record writer", 0x22E4D0, 0xB8, "fddf544e3aa27d6de6f43f45677d38f28839a27874420b6de8d5617594c3bf76"),
          ("record writer, second part", 0x22E58D, 0x116, "166361d4ad25fbd78fd9ac57a010d8402637b32e14bda59352ae4ef300a4cfac"),
          ("practice type row", 0x148860, 0x5F, "001de00a4c2ebf43710af719ab677c489f6b2124b23c293ea62f74fb0f9f680e"), ("practice type name", 0x148A70, 0xD, "aad3c9d87b743e91ddbcbda6a9f34372aba11ec0d2b78736afe4fa97271e9709"),
          ("Team Select events", EVENTS, 0x58, "0ff2c596d5c35456d5e12afec871338812453fc204edc416748ec861d3873a13"), ("Team Select screen", SCREEN, 0x30, "d947236d2b1297885762bbef926a3d17f092674d63aa4a6df6f1a31651a3de78"))


#: rows, event list and terminator, event record, descriptor; then the name
NAME_OFFSET = ROW * (ROW_COUNT + 1) + 8 * (EVENT_COUNT + 1) + 0x48 + 0x30
TABLES_END = NAME_OFFSET + 0x20
#: the drill's own words, in a data row away from all code: armed word, the mode before the drill, the borrowed situation words
STATE_SIZE = 8 + 4 * BORROWED + 8


def _f(value):
    return struct.unpack("<I", struct.pack("<f", value))[0]


def code_for(va, state_va, table=b"\0" * ROW * ROW_COUNT):
    from .nfl2k5_moment_context import _Asm
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()     # noqa: E731
    put = lambda at, v: a.b("c705" + word(at) + word(v))         # noqa: E731
    a, FLAG = _Asm(va), state_va                                 # noqa: N806
    a.label("enter")                                             # event 1 of the drill's Team Select, ecx = manager
    a.b("51"); a.j32("e8", 0x148B80); a.j32("e8", 0x148AD0); put(FLAG, ARMED); a.b("59"); a.j32("e9", 0x2C21C0)
    a.label("practice")                                          # every practice screen: no drill
    put(FLAG, 0); a.j32("e9", 0xE33F0)
    # Practice Type: ... Offense Only, Kickoff, 2-Minute Drill, Special Move ...  (row handlers: eax = 1, changed)
    a.label("next")
    a.b("833d" + word(FLAG) + f"{ARMED:02x}"); a.j8("73", "to_first")
    a.b("833d" + word(TYPE) + f"{KICKOFF:02x}"); a.j8("73", "to_drill"); a.b("ff05" + word(TYPE)); a.j8("eb", "typed")
    a.label("previous")
    a.b("833d" + word(FLAG) + f"{ARMED:02x}"); a.j8("73", "to_kickoff")
    a.b("833d" + word(TYPE) + "00"); a.j8("74", "to_drill"); a.b("ff0d" + word(TYPE)); a.j8("eb", "typed")
    a.label("to_drill"); put(FLAG, ARMED); put(TYPE, FULL_SCRIMMAGE); a.j8("eb", "typed")
    a.label("to_first"); a.b("8325" + word(TYPE) + "00"); a.j8("eb", "disarm")
    a.label("to_kickoff"); put(TYPE, KICKOFF)
    a.label("disarm"); put(FLAG, 0)
    a.label("typed"); a.j32("e8", 0xE33F0); a.b("33c0 40 c3")
    a.label("type_name")
    a.b("833d" + word(FLAG) + f"{ARMED:02x}"); a.j8("73", "drill_name")
    a.b("a1" + word(TYPE)); a.j32("e9", 0x148A75)
    a.label("drill_name"); a.b("b8" + word(va + DATA + NAME_OFFSET) + "c3")
    a.label("drill")                                             # eax = 1 and "not equal" in a drill; other registers kept
    a.b("33c0 833d" + word(MODE) + f"{SITUATION:02x}"); a.j8("75", "said")
    a.b("833d" + word(FLAG) + f"{ARMED:02x}"); a.j8("72", "said"); a.b("40"); a.label("said"); a.b("85c0 c3")
    a.label("load")                                              # the place is picked; ecx belongs to 0x64560
    a.b("833d" + word(MODE) + "03"); a.j32("0f83", "other")
    a.b("833d" + word(FLAG) + f"{ARMED:02x}"); a.j32("0f82", "loaded")
    a.b("565751 be" + word(OWN_SITUATION) + "bf" + word(FLAG + 8) + f"6a{BORROWED:02x} 59 f3a5 595f5e")
    a.b("a1" + word(MODE) + "a3" + word(FLAG + 4))
    put(MODE, SITUATION); put(FLAG, ARMED)
    for at, value in ((OWN_SITUATION, IN_DRILL), (0xE60150, 0), (0xE60154, 0), (POSSESSION, 0), (0xE6015C, TIMEOUTS), (0xE60160, TIMEOUTS),
                      (0xE60164, 3), (0xE60168, _f(SECONDS)), (0xE6016C, 1), (0xE60170, START_YARD - 50),
                      (0xE60174, TO_GO), (0xE60178, 0)):
        put(at, value)
    a.label("loaded"); a.j32("e9", 0x64560)
    a.label("other"); put(FLAG, 0); a.j8("eb", "loaded")         # any other match
    a.label("leave")                                             # the match is torn down: everything borrowed goes back
    a.j32("e8", 0x645D0); a.j32("e8", "drill"); a.j8("74", "left")
    a.b("5657 be" + word(FLAG + 8) + "bf" + word(OWN_SITUATION) + f"6a{BORROWED:02x} 59 f3a5 5f5e")
    a.b("a1" + word(FLAG + 4) + "a3" + word(MODE)); put(FLAG, ARMED)     # DUE may be left; its Team Select stays armed
    a.label("left"); a.b("c3")
    for name, target in (("coaches", 0x95D40), ("heal", 0xE6680)):
        a.label(name); a.j32("e8", "drill"); a.j8("75", "stay"); a.j32("e9", target)
    a.label("stay"); a.b("c3")
    a.label("sideline")                                          # the loader's call is inside other modules' guards, so
    a.j32("e8", "drill"); a.j8("75", "stay"); a.b("b9e429e700"); a.j32("e9", 0x11A4B5)     # the function itself is hooked
    a.label("warning")                                           # 2:00 is where the drill starts: no two-minute warning
    a.j32("e8", "drill"); a.j32("0f84", 0xA0190)
    a.b("830d" + word(CLOCK_RULES) + f"{WARNING_GIVEN:02x}" + "c3")
    a.label("time_up")                                           # 0:00 with no play running; ecx = quarter
    a.j32("e8", "drill"); a.j8("75", "over"); a.j32("e9", 0xA2970)
    a.label("over")
    put(FLAG, DUE)
    a.j32("e8", 0x834F0); a.j32("e8", 0x8A430)                   # the open boards go away
    a.b("8b0d" + word(CLOCK) + "c7411001000000")                 # still reads 0:00, but the quarter goes on
    a.j32("e8", 0x1588C3)                                        # the clocks stand, the plays are taken back, state 0x13
    a.j32("e8", 0x188F40); a.j32("e9", 0x9FC30)                  # both teams to the huddle
    a.label("record")                                            # esi = the record about to be applied
    a.j32("e8", "drill"); a.j32("0f84", "apply")
    a.b("b9" + word(HOME) + "833d" + word(POSSESSION) + "00"); a.j8("74", "ours"); a.b("b9" + word(AWAY))
    a.label("ours")
    a.b("833d" + word(FLAG) + f"{DUE:02x}"); a.j32("0f83", "start")
    a.b("837e7400"); a.j8("75", "last")                          # points
    a.b("833e04"); a.j8("75", "last")                            # not a down from scrimmage next
    a.b("394e14"); a.j8("75", "last")                            # the other team's ball
    a.b("a1" + word(CLOCK) + "83781000"); a.j32("0f8f", "apply")    # time left (a positive float is a positive integer)
    a.label("last")                                              # the series is over: the situation before this play stays
    put(FLAG, DUE)
    a.b("a1" + word(CLOCK) + "83781000"); a.j8("7f", "timed")
    a.b("c7401001000000")                                        # still reads 0:00, but does not end the match in the scenes
    a.label("timed")
    a.b("51 57 56 ff7674 ff7614")                                # what kind of points, and whose
    a.b("8bfe 8b35" + word(LAST_RECORD) + "6a2c 59 f3a5")
    a.b("5a 58 48 83f801"); a.j8("77", "none")                   # 1 a touchdown, 2 a field goal: 6 or 3 on the board
    a.b("8b5208 8d0440 f7d8 83c006 8902")
    a.label("none"); a.b("5e 5f 59"); a.j32("e9", "waits")
    a.label("start")
    put(FLAG, ARMED); a.j32("e8", FORGET_PAGE)                   # the play menu opens on its first page, not on the last kick's
    a.b("57 51 8bfe 33c0 6a2c 59 f3ab 59")                       # the record, 0xB0 bytes, empty
    a.b("8bd1 81ea" + word(HOME) + "c1ea05 f7da 42")             # edx = 1 home, -1 away: the way the offense goes
    a.b("89560c 894e10 894e14 40 894604 894608 b004 8906")       # direction, offense before and now, 1st down, phase 4
    a.b("b8" + word(_f(1.0)) + "89463c 89464c 89465c")
    a.b("b8" + word(_f((START_YARD - 50) * YARD)) + "bf" + word(_f((START_YARD - 50 + TO_GO) * YARD)))
    a.b("85d2"); a.j8("7f", "up"); a.b("0d00000080 0fbaf01f 0fbaf71f")   # going the other way the signs turn
    a.label("up")
    a.b("894638 894648 897e58 5f")
    a.b("a1" + word(CLOCK) + "c74010" + word(_f(SECONDS)))
    for team in (HOME, AWAY):
        a.b("a1" + word(team + 8) + "832000 c74004" + word(TIMEOUTS))
    a.b("8b01 a3" + word(OFFENSE_BEFORE)); a.j32("e8", "unbooked"); a.j32("e9", 0xB90A7)
    a.label("unbooked"); a.b("56"); a.j32("e9", 0xA0546)         # 0xA0520 without the log and the statistics of a play
    a.label("waits")
    a.b("8b01 a3" + word(OFFENSE_BEFORE))                        # as after a change of possession: the clock waits for the snap
    a.label("apply")
    a.b("8bce"); a.j32("e8", 0xA0520); a.j32("e9", 0xB90A7)
    a.label("state")                                             # ecx = the match's next state; 0xb: the scenes are over
    a.b("83f90b"); a.j8("75", "called"); a.j32("e8", "drill"); a.j8("74", "called")
    a.b("833d" + word(FLAG) + f"{DUE:02x}"); a.j8("72", "dealt")
    a.b("51 56 8b35" + word(LAST_RECORD)); a.j32("e8", 0xB90A0); a.b("5e 59")
    a.label("dealt")                                             # the computer's defense never stops the clock
    a.b("a1" + word(DEFENSE) + f"8378{PERSONS:02x}00"); a.j8("75", "called"); a.b("8b4008 83600400")
    a.label("called"); a.b("568bf1 8b0d" + word(STATE)); a.j32("e9", 0xAF269)
    code, labels = a.assemble()
    if len(code) > DATA:
        raise ValueError(f"the drill's code has {len(code)} bytes, room for {DATA}")
    # -- data: the longer Game Modes table, a Team Select with its own first event, the name
    rows_at = va + DATA
    events_at = rows_at + ROW * (ROW_COUNT + 1)
    record_at = events_at + 8 * (EVENT_COUNT + 1)
    screen_at, name_at = record_at + 0x48, rows_at + NAME_OFFSET
    row = struct.pack("<3I", 0, name_at, screen_at).ljust(ROW, b"\0")
    rows = table[:ROW * ROW_AFTER] + row + table[ROW * ROW_AFTER:]
    events = b"".join(struct.pack("<2I", n, record_at if n == 1 else at) for n, at in EVENT_ROWS) + b"\0" * 8
    record = struct.pack("<2I", 1, labels["enter"]).ljust(0x48, b"\0")
    screen = bytearray(SCREEN_BYTES); struct.pack_into("<I", screen, 4, events_at)
    data = (rows + events + record + bytes(screen) + (NAME + "\0").encode("utf-16le")).ljust(TABLES_END, b"\0")
    return code.ljust(DATA, b"\xcc") + data, dict(labels, rows=rows_at, armed=FLAG)


EVENT_ROWS = ((3, 0x5272B8), (4, 0x527300), (5, 0x527348), (6, 0x527390), (9, 0x5273D8), (8, 0x527420), (0xB, 0x527468),
              (0xC, 0x5274B0), (1, ENTER_RECORD), (2, 0x527540))
SCREEN_BYTES = bytes.fromhex("f4b2e90088755200a03d0f00e075520000000000000000000cb3e900000000004400400252008d016500000000000000")


def _sites(labels):
    call = lambda name, at, target, label: (name, at, branch(at, target), branch(at, labels[label]))   # noqa: E731
    return [call("practice_defaults", 0x148AE0, 0xE33F0, "practice"), call("place_loaded", 0x645B8, 0x64560, "load"),
            call("load_coaches", 0x64840, 0x95D40, "coaches"),
            ("sideline_players", 0x11A4B0, bytes.fromhex("b9e429e700"), branch(0x11A4B0, labels["sideline"], "e9")),
            call("heal_copies", 0x10BFD2, 0xE6680, "heal"),
            call("two_minute_warning", 0x157DE1, 0xA0190, "warning"),
            ("quarter_end", 0x157EAE, branch(0x157EAE, 0xA2970, "e9"), branch(0x157EAE, labels["time_up"], "e9")),
            ("play_record", 0xB90A0, bytes.fromhex("8bcee87974feff"), branch(0xB90A0, labels["record"], "e9") + b"\x66\x90"),
            ("next_state", 0xAF260, bytes.fromhex("568bf18b0db802e600"),
             branch(0xAF260, labels["state"], "e9") + bytes.fromhex("0f1f4000")),
            call("match_left", 0x64CB3, 0x645D0, "leave"),
            ("situation_state", 0x10C071, bytes.fromhex("0f85"), bytes.fromhex("0f82")),
            ("situation_score_home", 0xD6306, b"\x75", b"\x72"), ("situation_score_away", 0xD6339, b"\x75", b"\x72"),
            ("situation_points", 0x250E0A, b"\x75", b"\x72"),
            ("practice_type_next", 0x148860, bytes.fromhex("833dd401e60002"), branch(0x148860, labels["next"], "e9") + b"\x66\x90"),
            ("practice_type_previous", 0x148890, bytes.fromhex("833dd401e60001"),
             branch(0x148890, labels["previous"], "e9") + b"\x66\x90"),
            ("practice_type_name", 0x148A70, bytes.fromhex("a1d401e600"), branch(0x148A70, labels["type_name"], "e9")),
            ("game_modes_rows", 0x5015DC, struct.pack("<I", ROWS), struct.pack("<I", labels["rows"]))]


class _DrillPage(LatePage):
    """The page carries a copy of the build's own Game Modes rows (MyCareer renames one), so it is made from the image."""
    table = b"\0" * ROW * ROW_COUNT

    def page(self, va):
        code, labels = self.code_for(va, self.state_va, self.table)
        if len(code) > self.size:
            raise ValueError(f"the drill's page is {len(code)} bytes, allocated {self.size}")
        return code.ljust(self.size, b"\xcc"), labels

    def recognize(self, payload):
        from . import nfl2k5_menu_areas as menu_areas                 # b82: NFL Moments takes a call of the situation start over
        payload = menu_areas.underlying_view(payload)
        self.table = XbeImage(payload).read(ROWS, ROW * ROW_COUNT)
        return super().recognize(payload)


PAGE = _DrillPage(OWNER, CODE_SIZE, code_for, _sites, GUARDS, "the 2-Minute Drill", state=(STATE_OWNER, STATE_SIZE))
REQUESTS = PAGE.requests
status, can_install, verify, apply, revert = PAGE.status, PAGE.can_install, PAGE.verify, PAGE.apply, PAGE.revert

__all__ = ["BUILD_CAPTION", "CODE_SIZE", "HELP_TEXT", "NAME", "OWNER", "PAGE", "REQUESTS", "START_YARD", "STATE_OWNER", "STATE_SIZE", "apply", "can_install", "code_for", "revert",
           "status", "verify"]
