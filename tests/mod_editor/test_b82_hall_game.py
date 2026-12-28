"""The Hall of Fame Game of every season after the first goes to two clubs of the class just elected (the Panthers and Cardinals of 2026 were
in it again in 2027). The history code as installed runs behind the preseason's own table of games."""
import json
import random
import struct
import unittest

from mod_editor.core import nfl2k5_franchise_extension as ext
from mod_editor.core import nfl2k5_history as history
from tests.mod_editor import test_nfl2k5_history as capture

GRID, GENERATOR, RANDOM = 0xE57C40, 0x2BEC20, 0x48B50
GAMES = json.loads((capture.ROOT / "data/nfl_2026_schedule.json").read_text(encoding="utf-8"))["preseason"]["games"]
CARDINALS, PANTHERS, PATRIOTS, SAINTS, FALCONS, VIKINGS = 7, 20, 21, 26, 14, 31
Base = capture.CaptureTests
Base.__test__ = False


class HallGame(Base):
    __test__ = True

    def setUp(self):
        super().setUp()
        for page in (GENERATOR & ~0xFFF, RANDOM & ~0xFFF):
            self.m.mem_map(page, 0x1000)
        self.m.mem_write(GENERATOR, b"\xc3")
        self.m.mem_write(RANDOM, b"\xc3")
        self.draws, self.random = 0, random.Random(12)
        self.m.hook_add(capture.uc.UC_HOOK_CODE, self.table, begin=GENERATOR, end=GENERATOR)
        self.m.hook_add(capture.uc.UC_HOOK_CODE, self.draw, begin=RANDOM, end=RANDOM)
        self.put(0xE576A4, 6)
        self.m.mem_write(GRID, bytes([7, 3, 4, 0, 0, 0, 0, 0]) * (22 * 17))      # last season's clubs still stand in empty places

    def table(self, *_):
        """What the game's generator leaves: the real 2026 preseason."""
        self.m.mem_write(GRID, bytes([7, 3, 4, 0, 0, 0, 0, 0]) * (22 * 17))
        slot = [0] * 4
        for g in self.games:
            self.m.mem_write(GRID + 8 * (17 * g["week"] + slot[g["week"]]), bytes([0, g["home"], g["away"], 8, 6, 27, 8, 0]))
            slot[g["week"]] += 1

    games = GAMES

    def draw(self, *_):
        self.assertEqual(self.m.reg_read(capture.x86.UC_X86_REG_ECX), 0xE5FCA0)
        self.draws += 1
        self.ret(self.random.getrandbits(32))

    def cells(self):
        return [tuple(self.m.mem_read(GRID + 8 * k, 8)) for k in range(22 * 17)]

    def preseason(self, year, clubs=None):
        """The new preseason of `year`; `clubs`: the main clubs of its class (None: the save as it is). -> (home, away)"""
        self.put(0xE576B8, year - 2026)
        if clubs is not None:
            self.members = getattr(self, "members", []) + [(year, c) for c in clubs]
            person = capture.native_person("Drew", "Brees", 0)
            hall = self.pointer() + ext.BLOCK_BY_NAME["hall"].offset
            self.m.mem_write(hall, bytes([len(self.members)]))
            for k, (klass, club) in enumerate(self.members):
                self.m.mem_write(hall + 16 + 16 * k, ext.inductee_entry(person, club, klass, klass - 6))
        self.table()
        before = self.cells()
        self.call("history_preseason")
        after = self.cells()
        self.assertEqual(before[1:], after[1:])                                    # only that one game, and of it only the clubs
        self.assertEqual((before[0][0], before[0][3:]), (after[0][0], after[0][3:]))
        home, away = after[0][1:3]
        self.assertTrue(home != away and home < 32 and away < 32)
        return home, away

    def pointer(self):
        if not self.get(capture.FDATA + 4):
            sp = capture.STACK + 0x8000
            self.put(sp, capture.SENTINEL)
            self.m.reg_write(capture.x86.UC_X86_REG_ESP, sp)
            self.m.reg_write(capture.x86.UC_X86_REG_ECX, 1)
            self.m.emu_start(self.hconfig["body_fn"], capture.SENTINEL, count=50_000_000)
        return self.get(capture.FDATA + 4)

    def test_the_first_season_keeps_the_real_game(self):
        self.assertEqual(self.preseason(2026), (CARDINALS, PANTHERS))
        self.assertEqual((self.draws, self.get(capture.FDATA + 4)), (0, 0))         # nothing drawn, not even a history begun

    def test_two_clubs_of_the_class(self):
        seen = set()
        for year in range(2027, 2060):
            pair = set(self.preseason(year, (PATRIOTS, SAINTS, FALCONS, PATRIOTS, VIKINGS)))
            self.assertLessEqual(pair, {PATRIOTS, SAINTS, FALCONS, VIKINGS})
            seen.add(frozenset(pair))
        self.assertGreater(len(seen), 3)

    def test_a_club_counts_once_and_older_classes_do_not_count(self):
        self.preseason(2027, (PATRIOTS, VIKINGS))
        others = set()
        for year in range(2028, 2050):
            pair = set(self.preseason(year, (SAINTS, SAINTS, None)))               # a man without a club counts for none
            self.assertIn(SAINTS, pair)
            others |= pair - {SAINTS}
        self.assertGreater(len(others), 8)

    def test_no_class_gives_any_two_clubs(self):
        seen = [frozenset(self.preseason(year)) for year in range(2027, 2060)]
        self.assertGreater(len(set().union(*seen)), 24)
        self.assertNotIn(frozenset((CARDINALS, PANTHERS)), seen[:1])               # 2026's real pair is last year's

    def test_not_last_years_pair_while_there_is_a_choice(self):
        self.assertEqual(set(self.preseason(2027, (PATRIOTS, SAINTS))), {PATRIOTS, SAINTS})
        self.assertEqual(set(self.preseason(2028, (PATRIOTS, SAINTS))), {PATRIOTS, SAINTS})       # no choice
        last = {PATRIOTS, SAINTS}
        for year in range(2029, 2050):
            pair = set(self.preseason(year, (PATRIOTS, SAINTS, FALCONS)))
            self.assertNotEqual(pair, last)
            last = pair

    def test_nobody_meets_again_in_the_weeks_after(self):
        meets = {frozenset((g["home"], g["away"])) for g in GAMES if g["week"]}
        self.assertEqual(len(meets), 48)
        for year in range(2027, 2055):
            self.assertNotIn(frozenset(self.preseason(year)), meets)
        first, second = sorted(next(iter(meets)))
        self.assertEqual(set(self.preseason(2090, (first, second))), {first, second})             # no choice

    def test_the_club_with_fewer_home_games_is_the_home_side(self):
        count = {c: sum(g["home"] == c for g in GAMES if g["week"]) for c in range(32)}
        for year in range(2027, 2055):
            home, away = self.preseason(year)
            self.assertLessEqual(count[home], count[away])

    def test_another_preseason_or_league_stays_as_it_is(self):
        self.games = [dict(g, week=max(g["week"], 1) - 1) for g in GAMES[1:]]         # a first row with many games is no Hall of Fame week
        self.assertEqual(self.preseason(2028), (GAMES[1]["home"], GAMES[1]["away"]))
        self.games = GAMES
        self.put(0xE576A0, 1)
        self.assertEqual(self.preseason(2028), (CARDINALS, PANTHERS))

    def test_the_pair_is_saved_with_the_league(self):
        home, away = self.preseason(2027, (PATRIOTS, SAINTS, FALCONS))
        body = self.body()
        self.assertEqual(struct.unpack_from("<I", body, ext.BLOCK_BY_NAME["hall"].offset + 8)[0], 1 << home | 1 << away)
        self.assertEqual(ext.decode_hall(ext.block_of(body, "hall"))["inductees"][1]["club"], SAINTS)

    def test_the_real_retirees_stand_for_their_main_club(self):
        clubs = {row["name"]: row["club"] for row in json.loads(history.SEEDS_DATA.read_text(encoding="utf-8"))["candidates"]}
        for name, club in (("Tom Brady", "Patriots"), ("Matt Ryan", "Falcons"), ("Adrian Peterson", "Vikings"), ("J.J. Watt", "Texans"),
                           ("Julio Jones", "Falcons"), ("Philip Rivers", "Chargers"), ("Andrew Whitworth", "Bengals"), ("Zack Martin", "Cowboys"),
                           ("Marcus Peters", "Chiefs")):
            self.assertEqual(clubs[name], club)


for name in [n for n in dir(Base) if n.startswith("test")]:         # they run in their own file
    setattr(HallGame, name, None)
del Base

if __name__ == "__main__":
    unittest.main()
