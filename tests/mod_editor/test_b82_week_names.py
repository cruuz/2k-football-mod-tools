"""One name for every week of the league (tools/menu_look/week.h): Hall of Fame week, preseason, season, playoffs; no page has its own."""
from __future__ import annotations

import importlib.util
import re
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

from tests.mod_editor.test_b82_position_words import AREAS, literals

ROOT = Path(__file__).resolve().parents[2]
NAMES = ROOT / "tools/menu_look/week.h"
HAVE_UC = importlib.util.find_spec("unicorn")
STAGE, LENGTH, GRID = 0xE576A4, 0x5151C4, 0xE57C40
ROWS, RUNNING, TURNED = 0xE576B0, 0xE576B4, 0xE576C0       # rows of this part of the year; the league's week; the week the schedule is turned to
CODE = r'''
typedef unsigned U; typedef unsigned short W; typedef const W *Text;
W *put(W *at, Text s) { while (*s) *at++ = *s++; *at = 0; return at; }
W *put_number(W *at, int n) { W d[12]; int i = 0; do d[i++] = '0' + n % 10; while (n /= 10); while (i) *at++ = d[--i]; *at = 0; return at; }
float text_width(Text s, float h) { return (float)*s * h; }
#include "week.h"
#define V(a) (*(volatile U *)(a))
LEAGUE_WEEK
void _start(W *at, U w, U how) { if (how == 1) week_short(at, w); else if (how == 2) week_sentence(at, w); else if (how == 3) put(at, week_between(w)); else if (how == 9) { *at = 0; week_record(at); } else if (how == 4) week_put(at, league_week()); else if (how == 5) put(at, week_off(w)); else week_put(at, w); }
'''


@needs_elf32
@unittest.skipUnless(HAVE_UC, "needs unicorn")
class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            at = Path(folder)
            running = re.search(r"^static inline U league_week.*$", (NAMES.parent / "menu.h").read_text(), re.M)[0]
            (at / "t.c").write_text(CODE.replace("LEAGUE_WEEK", running))
            subprocess.run(["gcc", "-m32", "-O2", "-ffreestanding", "-fno-pic", "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-nostdlib",
                            f"-I{NAMES.parent}", "-c", "t.c", "-o", "t.o"], cwd=at, check=True, capture_output=True)
            subprocess.run(["ld", "-m", "elf_i386", "-Ttext=0x10000", "-e", "_start", "--oformat=binary", "t.o", "-o", "t.bin"], cwd=at, check=True, capture_output=True)
            subprocess.run(["ld", "-m", "elf_i386", "-Ttext=0x10000", "-e", "_start", "t.o", "-o", "t.elf"], cwd=at, check=True, capture_output=True)
            cls.code, cls.entry = (at / "t.bin").read_bytes(), struct.unpack_from("<I", (at / "t.elf").read_bytes(), 24)[0]

    def name(self, stage, row, length=18, first=1, narrow=0, league=(0, 0, 0)):
        import unicorn as u
        from unicorn.x86_const import UC_X86_REG_ESP
        m = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        m.mem_map(0x10000, 0x10000)
        m.mem_map(0x500000, 0x20000)
        m.mem_map(0xE50000, 0x10000)
        m.mem_map(0x20000, 0x3000)
        m.mem_write(0x10000, self.code)
        m.mem_write(STAGE, struct.pack("<I", stage))
        m.mem_write(LENGTH, bytes([length]))
        for at, value in zip((ROWS, RUNNING, TURNED), league):
            m.mem_write(at, struct.pack("<I", value))
        for g in range(17):
            m.mem_write(GRID + 8 * g, bytes([1 if g < first else 7, 2, 3]))
        m.mem_write(0x21000, struct.pack("<4I", 0x1FF00, 0x22000, row, narrow))
        m.reg_write(UC_X86_REG_ESP, 0x21000)
        m.emu_start(self.entry, 0x1FF00, count=5000)
        return bytes(m.mem_read(0x22000, 80)).decode("utf-16le").split("\0")[0]

    def test_the_preseason(self):
        self.assertEqual(["HALL OF FAME WEEK", "PRESEASON WEEK 1", "PRESEASON WEEK 2", "PRESEASON WEEK 3"], [self.name(7, w) for w in range(4)])
        self.assertEqual(["HOF", "1", "2", "3"], [self.name(7, w, narrow=1) for w in range(4)])
        # a first row with a whole week of games, or none at all, is no Hall of Fame week
        for first in (0, 2, 16):
            self.assertEqual(["PRESEASON WEEK 1", "PRESEASON WEEK 4"], [self.name(7, w, first=first) for w in (0, 3)])
        self.assertEqual("1", self.name(7, 0, first=16, narrow=1))

    def test_a_record_in_a_title_names_the_preseason(self):
        """MyNFL's desk, its schedule, the MyCareer Hub and its schedule: PRESEASON 1-1 until week 1, then the season's record alone."""
        self.assertEqual(["PRESEASON ", "", ""], [self.name(stage, 1, narrow=9) for stage in (7, 8, 9)])
        tools = NAMES.parents[1]
        for name, titles in (("menu_look/schedule.c", 2), ("rest_pages/career.c", 2), ("mynfl_pages/league.h", 1)):
            self.assertEqual(titles, (tools / name).read_text(encoding="utf-8").count("record(week_record("), name)

    def test_the_season_and_the_playoffs(self):
        late = ["WILD CARD", "DIVISIONAL", "CHAMPIONSHIP", "SUPER BOWL", "PRO BOWL"]
        for length in (17, 18):
            for first in (1, 16):                                 # the season's own first row may hold any number of games
                self.assertEqual([f"WEEK {w + 1}" for w in range(length)], [self.name(8, w, length, first) for w in range(length)])
            self.assertEqual(late, [self.name(9, length + k, length) for k in range(5)])
        self.assertEqual("WILD CARD", self.name(9, 17, 0))        # no length written yet: 17
        self.assertEqual("9", self.name(8, 8, narrow=1))


    def test_a_club_without_a_game(self):
        self.assertEqual(["NO GAME", "BYE WEEK"], [self.name(7, w, narrow=5) for w in (0, 1)])
        self.assertEqual("BYE WEEK", self.name(8, 0, narrow=5))

    def test_the_schedule_turned_to_a_later_week(self):
        """What ticker, GameCast and the card before a game show is the league's own week, wherever the schedule is turned to."""
        for stage, rows, week, turned, shown in ((7, 4, 0, 3, "HALL OF FAME WEEK"), (7, 4, 2, 0, "PRESEASON WEEK 2"), (8, 18, 0, 9, "WEEK 1"), (8, 18, 17, 3, "WEEK 18"),
                                                 (9, 22, 18, 21, "WILD CARD"), (9, 22, 21, 18, "SUPER BOWL"), (8, 18, 18, 0, "WEEK 18")):      # the last: the season is over
            self.assertEqual(shown, self.name(stage, 0, first=1 if stage == 7 else 16, narrow=4, league=(rows, week, turned)))

    def test_the_words_in_a_sentence(self):
        self.assertEqual(["Hall of Fame Week", "Preseason Week 1", "Preseason Week 3"], [self.name(7, w, narrow=2) for w in (0, 1, 3)])
        self.assertEqual("Preseason Week 1", self.name(7, 0, first=16, narrow=2))
        self.assertEqual(["Week 1", "Week 18", "Wild Card", "Super Bowl"], [self.name(8, w, first=16, narrow=2) for w in (0, 17)] + [self.name(9, w, narrow=2) for w in (18, 21)])

    def test_nobody_is_at_home_in_the_super_bowl(self):
        for length in (17, 18):
            self.assertEqual(["AT", "AT", "AT", "AT", "VS", "VS"], [self.name(9, length + k, length, narrow=3) for k in range(-1, 5)])
        self.assertEqual(["VS", "AT", "AT", "AT"], [self.name(7, w, narrow=3) for w in range(4)])       # Canton


@unittest.skipUnless(importlib.util.find_spec("unicorn"), "needs unicorn")
class GameTexts(unittest.TestCase):
    """The game's own two sentences with a week, through the menu look's program."""

    def say(self, name, stage, values, first=1, form=0x40, length=18):
        import unicorn as u
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        from mod_editor.core import nfl2k5_menu_look as look
        m = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        for at, size in ((0x500000, 0x20000), (0xE50000, 0x10000), (0x20000, 0x4000), (0x2000000, 0x40000), (0x2100000, 0x10000)):
            m.mem_map(at, size)
        m.mem_write(0x2000000, look.program(0x2000000, 0x2100000, look.GAME_RATINGS))
        m.mem_write(STAGE, struct.pack("<I", stage))
        m.mem_write(LENGTH, bytes([length]))
        for g in range(17):
            m.mem_write(GRID + 8 * g, bytes([1 if g < first else 7, 2, 3]))
        m.mem_write(0x23000, "Panthers\0".encode("utf-16le"))
        m.mem_write(0x23100, "Cardinals\0".encode("utf-16le"))
        m.mem_write(0x23200, struct.pack(f"<{len(values)}I", *values))
        letter = name == "week_letter"                                                                   # one argument instead of two
        m.mem_write(0x21000, struct.pack("<3I", 0x20F00, 0x23200 if letter else 0, 0x23200))
        m.reg_write(UC_X86_REG_ESP, 0x21000)
        m.reg_write(UC_X86_REG_ECX, 0x22000)
        m.reg_write(UC_X86_REG_EDX, form)
        m.emu_start(0x2000000 + look.LABELS[name], 0x20F00, count=20000)
        self.assertEqual((0x20F00, 0x21008 if letter else 0x2100C), (m.reg_read(UC_X86_REG_EIP), m.reg_read(UC_X86_REG_ESP)))   # the arguments taken off, as the game's own does
        return bytes(m.mem_read(0x22000, 160)).decode("utf-16le").split("\0")[0]

    def test_the_simulation(self):
        clubs = 0x23000, 0x23100
        self.assertEqual("Simulating Hall of Fame Week, Panthers vs Cardinals", self.say("sim_line", 7, (1, *clubs)))
        self.assertEqual("Simulating Preseason Week 1, Panthers at Cardinals", self.say("sim_line", 7, (2, *clubs)))
        self.assertEqual("Simulating Week 18, Panthers at Cardinals", self.say("sim_line", 8, (18, *clubs), 16))
        self.assertEqual("Simulating Super Bowl, Panthers vs Cardinals", self.say("sim_line", 9, (22, *clubs), 16))

    def test_start_on_the_schedule(self):
        asked = [self.say("week_question", s, (w, 0, 0)) for s, w in ((7, 1), (7, 4), (8, 1), (9, 21))]
        self.assertEqual([f"{w} - What do you want to do?" for w in ("Hall of Fame Week", "Preseason Week 3", "Week 1", "Championship")], asked)
        self.assertLess(max(map(len, asked)), 0x40)               # the game's room for the sentence


    def test_the_letter_after_a_week(self):
        won = ord("W"), 20, 17
        self.assertEqual(["Hall of Fame Week Results. W 20-17", "Preseason Week 2 Results. W 20-17"], [self.say("week_letter", 7, (w, *won)) for w in (1, 3)])
        self.assertEqual("Week 18 Results. L 0-3", self.say("week_letter", 8, (18, ord("L"), 0, 3), 16))
        # the game's own form for the Super Bowl, which has no number
        self.assertEqual(["Super Bowl Results. W 20-17"] * 2, [self.say("week_letter", 9, won, 16, 0xEB6BA4, n) for n in (17, 18)])
        self.assertEqual("Super Bowl Results. W 20-17", self.say("week_letter", 9, (22, *won), 16))
        self.assertEqual("Championship Results. W 20-17", self.say("week_letter", 9, (21, *won), 16))


class Sources(unittest.TestCase):
    """Nobody writes a week past the header."""

    def test_no_page_has_its_own(self):
        own = re.compile(r"^(.*, )?(PRESEASON,? )?WEEK $|^WILD CARD$|^HALL OF FAME WEEK$")
        found = [(str(path.relative_to(ROOT)), text) for area in (*AREAS, "fantasy_leaders") for path in sorted((ROOT / "tools" / area).glob("*.[chsS]"))
                 if path != NAMES for text in literals(path) if own.match(text)]
        self.assertEqual([], found)

    def test_only_the_schedule_reads_the_week_it_is_turned_to(self):
        """0xE576C0 (the game's 0xC5240) is no week of the league: SportsCenter, ticker, GameCast and all other pages must not read it."""
        readers = [f"{area}/{path.name}" for area in (*AREAS, "fantasy_leaders", "sportscenter_look") for path in sorted((ROOT / "tools" / area).glob("*.[chsS]"))
                   if re.search(r"0x0*(e576c0|c5240)\b", re.sub(r"//.*|/\*.*?\*/", "", path.read_text()), re.I)]
        self.assertEqual(["menu_look/schedule.c"], readers)


@needs_elf32
@unittest.skipUnless(HAVE_UC and Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe").exists(), "needs unicorn and the game's own program")
class RoundToCome(unittest.TestCase):
    """The schedule before the teams of a round are known: a date of the calendar, and under it the mark of that season's Super Bowl or the league's shield.
    The rows are the ones the game's own start of the playoffs (0x2A7E50) wrote on the memory of a real league: date first, teams unknown."""
    ROUNDS = {19: [(1, 23), (1, 23), (1, 24), (1, 24)], 20: [(1, 31), (1, 31)], 21: [(2, 14)]}

    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(ROOT / "tools/menu_look"))
        try:
            import preview
            cls.page, cls.fresh = preview.Page(), preview.Page          # fresh: with the real logo files
        except (FileNotFoundError, ImportError) as error:
            raise unittest.SkipTest(f"the drawing's own files are absent: {error}")
        finally:
            sys.path.pop(0)
        cls.page.season("CAR", 8)
        cls.page.trap(0x449E0, cls.picture, 4)

    @classmethod
    def picture(cls):
        m = cls.page
        cls.asked.append(m.text_at(m.get(m.reg("ESP") + 4)))
        return 0x7000000

    def shown(self, week, season=0, rows=None, known=b"\0\0"):
        m, rows = self.page, rows or self.ROUNDS[week]
        for slot in range(17):
            m.uc.mem_write(GRID + (week * 17 + slot) * 8, bytes([0, 0, 0, *rows[slot], 27, 6, 30]) if slot < len(rows) else b"\7" + bytes(7))
            m.uc.mem_write(0xE57954 + (week * 17 + slot) * 2, known)
        for at, value in ((STAGE, 9), (ROWS, 22), (RUNNING, 18), (TURNED, week), (0xE576B8, season), (0xC177EC, 0), (0xC177F0 + 0xA4, len(rows)), (0xC177F0 + 0xBC, 0)):
            m.put(at, value)
        type(self).asked = []
        m.draw("schedule")
        return self.asked, [x[1] for x in m.log if x[0] == "word"]

    def test_every_season_its_own_super_bowl(self):
        for season, number in enumerate(("LXI", "LXII", "LXIII", "LXIV", "LXV", "LXVI", "LXVII", "LXVIII", "LXIX", "LXX", "SB", "SB")):
            self.assertIn(f"logo_{number}_0", self.shown(21, season)[0])

    def test_no_logo_under_a_long_name(self):
        """PRESEASON WEEK 1 ran over the Bears' mark in the game box (seen in the running game): a logo stands clear of the holder's words."""
        m = type(self).fresh()
        m.season("CAR", 8)
        codes = [t.abbreviation for t in m.doc.teams[:32]]
        pair, seen = bytes([1, codes.index("CHI"), codes.index("CLE")]), 0
        for stage, row, name in ((7, 0, "HALL OF FAME WEEK"), (7, 1, "PRESEASON WEEK 1"), (8, 9, "WEEK 10")):
            for slot in range(17):
                m.uc.mem_write(GRID + (row * 17 + slot) * 8, pair + bytes([8, 13, 27, 6, 30]) if not slot else b"\7" + bytes(7))
            for at, value in ((STAGE, stage), (ROWS, 4 if stage == 7 else 18), (RUNNING, row), (TURNED, row), (0xC177EC, 0), (0xC177F0 + 0xA4, 1), (0xC177F0 + 0xBC, 0)):
                m.put(at, value)
            for _ in range(3):
                m.draw("schedule")
            box = lambda v: (min(q[0] for q in v), min(q[1] for q in v), max(q[0] for q in v), max(q[1] for q in v))
            tall = lambda b: (b[3] - b[1]) * 960 / 448
            logos = [b for b in (box(v) for kind, what, v in (x for x in m.log if x[0] == "shape") if what) if tall(b) > 90]
            words = [box(v) for kind, what, v in (x for x in m.log if x[0] == "glyphs") if v and 115 < box(v)[1] * 960 / 448 < 150 and box(v)[0] * 1706 / 640 > 1050]
            self.assertEqual(2, len(logos), name)
            self.assertTrue(words, name)
            for logo in logos:
                for word in words:
                    self.assertFalse(logo[0] < word[2] and word[0] < logo[2] and logo[1] < word[3] and word[1] < logo[3], (name, logo, word))
                    seen += 1
        self.assertGreaterEqual(seen, 6)

    def test_the_other_rounds_and_a_game_with_its_teams(self):
        for week in (19, 20):
            asked, _ = self.shown(week)
            self.assertFalse([a for a in asked if "LX" in a or "SB" in a])
            self.assertTrue([a for a in asked if a in ("logo_31_0", "logo_s31_0")])
        self.assertFalse([a for a in self.shown(21, known=b"\1\1")[0] if "LX" in a])

    def test_only_a_day_of_the_calendar(self):
        for week, rows in self.ROUNDS.items():
            _, words = self.shown(week)
            self.assertIn(f"{('Jan', 'Feb')[rows[0][0] - 1]} {rows[0][1]}".upper(), [w.upper() for w in words])
        for wrong in ((8, 153), (0, 0), (13, 4), (2, 0)):
            _, words = self.shown(21, rows=[wrong])
            self.assertFalse([w for w in words if any(c.isdigit() for c in w)], words)


AFC, NFC = "CIN NE LAC HOU BAL DEN BUF".split(), "SF DAL DET CAR SEA LAR GB".split()


class PlayoffRows(RoundToCome):
    """The schedule of a club through the playoffs. The game keeps a club nobody knows yet as number 0, and number 0 is the 49ers: before this they were
    their own opponent. The rows are laid out here as the game's start of the playoffs (0x2A7E50) and its step to the next round (0x247690) lay them."""
    test_every_season_its_own_super_bowl = test_the_other_rounds_and_a_game_with_its_teams = None
    DATES = {18: (1, 16), 19: (1, 23), 20: (1, 31), 21: (2, 14)}

    def bracket(self, teams=14, rounds=()):
        """`rounds`: per round played, the games [(visitor, home, visitor's points, home's points)]; the next round is given the same way without points."""
        m = self.page
        self.abbr = abbr = [t.abbreviation for t in m.doc.teams[:32]]
        for i, code in enumerate(abbr):
            m.put(0xE576D4 + 4 * i, 4 if code in AFC else 0)
        rows = {18: [(c[7 - h], c[h - 1]) for c in (AFC, NFC) for h in ((2, 3, 4) if teams == 14 else ())] or
                    [(c[8 - h], c[h - 1]) for c in (AFC, NFC) for h in (4, 3)],
                19: [(None, c[0] if not k or teams == 14 and k == 0 else c[1] if teams == 12 else None) for c in (AFC, NFC) for k in range(2)],
                20: [(None, None)] * 2, 21: [(None, None)]}
        if teams == 14:
            rows[18] = [(c[8 - h], c[h - 1]) for c in (AFC, NFC) for h in (2, 3, 4)]
        rows.update({18 + i: games for i, games in enumerate(rounds)})
        for week, games in rows.items():
            for slot in range(17):
                at, game = week * 17 + slot, games[slot] if slot < len(games) else None
                away, home = game[:2] if game else (None, None)
                m.uc.mem_write(GRID + at * 8, bytes([3 if len(game) > 2 else 0, abbr.index(home) if home else 0, abbr.index(away) if away else 0,
                                                     *self.DATES[week], 27, 6, 30]) if game else b"\7" + bytes(7))
                m.uc.mem_write(0xE57954 + at * 2, bytes([bool(home), bool(away)]))
                if game and len(game) > 2:
                    m.uc.mem_write(0xE587F0 + at * 10, bytes([game[3], 0, 0, 0, 0, game[2], 0, 0, 0, 0]))

    def rows(self, club, row, week=18, view=1):
        m = self.page
        for at, value in ((STAGE, 9), (ROWS, 22), (RUNNING, week), (TURNED, week), (0xE576CC, m.team(self.abbr.index(club))), (0xC177EC, view),
                          (0xC177F0 + 0xA4, 22 if view else 4), (0xC177F0 + 0xBC, row)):
            m.put(at, value)
        m.uc.mem_write(0x5151C4, b"\x12")
        type(self).asked = []
        m.draw("schedule")
        said = [x[1].upper() for x in m.log if x[0] == "word"]
        return said

    def after(self, said, word, n=1):
        i = said.index(word)
        return said[i + 1:i + 1 + n]

    def test_first_seed_before_his_opponent_is_known(self):
        self.bracket()
        for club, side in (("SF", ["COWBOYS", "PACKERS", "LIONS", "RAMS", "PANTHERS", "SEAHAWKS"]), ("CIN", ["PATRIOTS", "BILLS", "CHARGERS", "BRONCOS", "TEXANS", "RAVENS"])):
            said = self.rows(club, 18)
            self.assertEqual(self.after(said, "WC"), ["FIRST-ROUND BYE"])
            self.assertIn("LOWEST SEED LEFT", self.after(said, "DIV", 2))
            self.assertEqual([self.after(said, r)[0] for r in ("CONF", "SB")], ["TO BE DECIDED"] * 2)
            self.assertIn("WILD CARD", said)                              # top right: the week that is played now
            self.assertNotIn("DIVISIONAL", said)
            for other in side:
                self.assertIn(other, said)
            self.assertIn(("NFC" if club == "SF" else "AFC") + " WILD CARD GAMES", said)
        self.assertEqual(self.rows("SF", 19).count("49ERS"), 1)           # his own place in the box, never as his opponent

    def test_wild_card_clubs_and_one_that_missed(self):
        self.bracket()
        for club, between, other in (("NE", "VS", "BILLS"), ("BUF", "AT", "PATRIOTS")):
            said = self.rows(club, 18)
            self.assertIn(other, self.after(said, "WC", 4))
            self.assertIn(between, self.after(said, "WC", 4))
            self.assertEqual([self.after(said, r)[0] for r in ("DIV", "CONF", "SB")], ["TO BE DECIDED"] * 3)
        said = self.rows("PHI", 18)
        self.assertEqual([self.after(said, r)[0] for r in ("WC", "DIV", "CONF", "SB")], ["MISSED THE PLAYOFFS"] + ["NO GAME"] * 3)

    def test_round_by_round(self):
        first = [("BUF", "NE", 34, 26), ("DEN", "LAC", 23, 17), ("BAL", "HOU", 16, 34), ("GB", "DAL", 27, 20), ("LAR", "DET", 24, 21), ("SEA", "CAR", 13, 17)]
        second = [("BUF", "CIN", 34, 28), ("DEN", "HOU", 17, 37), ("GB", "SF", 23, 30), ("LAR", "CAR", 14, 24)]
        third = [("BUF", "HOU", 21, 17), ("CAR", "SF", 24, 20)]
        self.bracket(rounds=(first, [g[:2] for g in second]))
        said = self.rows("NE", 19, 19)
        self.assertEqual([self.after(said, r)[0] for r in ("DIV", "CONF", "SB")], ["ELIMINATED", "NO GAME", "NO GAME"])
        self.assertIn("PACKERS", self.after(self.rows("SF", 19, 19), "DIV", 4))
        self.bracket(rounds=(first, second, [g[:2] for g in third]))
        said = self.rows("BUF", 20, 20)
        self.assertIn("TEXANS", self.after(said, "CONF", 4))
        self.assertIn("CHAMPIONSHIP", said)
        self.assertEqual(self.after(said, "SB"), ["TO BE DECIDED"])
        self.bracket(rounds=(first, second, third, [("BUF", "CAR")]))
        self.assertEqual(self.after(self.rows("SF", 21, 21), "SB"), ["ELIMINATED"])
        self.assertIn("PANTHERS", self.after(self.rows("BUF", 21, 21), "SB", 4))

    def test_the_last_game_of_a_part_of_the_year(self):
        """After the last preseason game the page said SEASON OVER while its own button line offers START SEASON (campfri, 12/26)."""
        m = self.page
        self.bracket()
        home = self.abbr.index("SF")
        for stage, weeks, word, other in ((7, 4, "PRESEASON OVER", "SEASON OVER"), (8, 18, "SEASON OVER", "PRESEASON OVER")):
            for played in (weeks, weeks - 1):                     # all played; one game to come
                for week in range(weeks):
                    for slot in range(17):
                        at, away = week * 17 + slot, (home + 1 + week) % 32
                        m.uc.mem_write(GRID + at * 8, bytes([3 if week < played else 0, home, away, 9, 1 + week, 27, 6, 30]) if not slot else b"\7" + bytes(7))
                        m.uc.mem_write(0xE57954 + at * 2, b"\1\1")
                for at, value in ((STAGE, stage), (ROWS, weeks), (RUNNING, played), (TURNED, weeks - 1), (0xE576CC, m.team(home)), (0xC177EC, 1),
                                  (0xC177F0 + 0xA4, weeks), (0xC177F0 + 0xBC, weeks - 1)):
                    m.put(at, value)
                m.uc.mem_write(LENGTH, b"\x12")
                m.draw("schedule")
                said = [x[1].upper() for x in m.log if x[0] == "word"]
                self.assertEqual((word in said, other in said), (played == weeks, False), (stage, played, said))
                title = next(x for x in said if x.startswith("49ERS  "))      # the preseason's record says so, as on MyNFL's desk
                self.assertEqual(title.startswith("49ERS  PRESEASON "), stage == 7, title)

    def test_the_week_view(self):
        self.bracket()
        said = self.rows("SF", 0, 19, 0)
        self.assertEqual((said.count("LOWEST SEED LEFT"), said.count("TO BE DECIDED")), (2, 4))

    def test_twelve_teams_as_the_original_has_them(self):
        self.bracket(12)
        for club in ("SF", "DAL", "CIN", "NE"):
            self.assertEqual(self.after(self.rows(club, 18), "WC"), ["FIRST-ROUND BYE"])
        self.assertIn("NUMBER 2 SEED", " ".join(self.rows("DAL", 18)))
        self.assertIn("TO BE DECIDED", self.after(self.rows("DAL", 18), "DIV", 2))
        self.assertIn("CHARGERS", self.after(self.rows("DEN", 18), "WC", 4))

    def test_the_chosen_row_is_dark(self):
        self.bracket()
        for club, row, words in (("SF", 18, ("WC", "FIRST-ROUND BYE")), ("SF", 19, ("DIV", "LOWEST SEED LEFT")), ("NE", 20, ("CONF", "TO BE DECIDED"))):
            self.rows(club, row)
            log = self.page.log
            for word in words:
                ink = [log[i + 1][2][0][2] & 0xFF for i, x in enumerate(log) if x[0] == "word" and x[1] == word]
                self.assertLess(min(ink), 0x40, (word, ink))

if __name__ == "__main__":
    unittest.main()
