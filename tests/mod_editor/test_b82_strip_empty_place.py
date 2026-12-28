"""The league's strip remembers a place in a list from one picture to the next. The man there may be gone by then (traded, released,
healthy, another league): the console stopped on it in MyCareer on 12/25 (read of address 0x10). Real code, real roster, made up moves."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/league_ticker"), str(ROOT / "tools/menu_look"), str(ROOT / "tools"), str(ROOT), str(Path(__file__).parent)]
SCORES, STANDINGS, SIGNINGS, TRADES, PLAYOFFS, RELEASES, INJURIES, COMING, LEADERS, DRAFT = range(10)
HURT = 1 << 31 | 1 << 30 | 5 << 22
FROM, END, ROWS = 0xE3F068, 0xE3F06C, 0xE3F070


class Menus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import ticker_preview as p
            cls.p = p
            cls.m, cls.club, cls.pick = p.example()
        except (ImportError, FileNotFoundError) as exc:
            raise unittest.SkipTest(f"the roster, the letters or the emulator library is not on this machine: {exc}")
        cls.m.trap(0x246D90, lambda: 90)                              # every hurt man is a good one
        cls.m.draw("schedule")
        for _ in range(300):
            cls.m.draw("page_end")                                   # the places and the leaders are known
        cls.begin = cls.m.uc.context_save()
        cls.totals = dict(cls.m.totals)
        cls.memory = [(a, bytes(cls.m.uc.mem_read(a, b - a + 1))) for a, b, _ in cls.m.uc.mem_regions()]

    def setUp(self):
        for at, data in self.memory:
            self.m.uc.mem_write(at, data)
        self.m.uc.context_restore(self.begin)
        self.m.totals.clear(), self.m.totals.update(self.totals)
        self.team = self.m.team(self.club["MIN"])
        self.view = self.m.get(0xBD7F98)

    def word(self, n, v=None):                                        # 2 category, 3 club being looked up, 4 shown, 5 place
        at = self.p.TICKER_STATE + 12 + 4 * n
        return self.m.get(at) if v is None else self.m.put(at, v)

    def x(self, v=None):
        at = self.p.TICKER_STATE + 76
        return self.m.f(at)[0] if v is None else self.m.uc.mem_write(at, struct.pack("<f", v))

    def show(self, kind, at, x=600):
        self.word(2, kind), self.word(4, 0), self.word(5, at), self.x(x)
        self.assertIn(self.title(kind), self.strip(), "the strip shows it")

    def title(self, kind):
        return {SCORES: "SCORES", STANDINGS: "NFC NORTH", SIGNINGS: "SIGNINGS", TRADES: "TRADES", PLAYOFFS: "NFC PLAYOFF PICTURE", RELEASES: "RELEASES",
                INJURIES: "INJURIES", COMING: "NEXT GAME", LEADERS: "LEAGUE LEADERS", DRAFT: "DRAFT PICKS"}[kind]

    def strip(self):
        self.m.draw("schedule")
        words = [w[1] for w in self.m.log if w[0] == "word"]
        return words[words.index("BACK") + 1:]

    def names(self, p):
        return [self.m.text_at(self.m.get(p + k)).upper() for k in (0x10, 0x14)]

    def hurt(self, place):
        p = self.m.get(self.team + 4 * place)
        self.m.put(p + 0x20, self.m.get(p + 0x20) & ~(255 << 22) | HURT)
        return p

    def new_league(self):
        self.m.uc.mem_write(ROWS, bytes(12 * 600))
        self.m.put(FROM, 0), self.m.put(END, 0)

    def test_the_last_man_of_the_roster_is_released_while_his_line_runs(self):
        men = self.m.uc.mem_read(self.team + 0x11C, 1)[0]
        p, place = self.hurt(men - 1), self.club["MIN"] << 7 | men - 1
        self.show(INJURIES, place)
        self.assertIn(self.names(p)[1], [w.upper() for w in self.strip()])
        self.m.put(self.team + 4 * (men - 1), 0)
        self.m.uc.mem_write(self.team + 0x11C, bytes([men - 1]))
        words = self.strip()
        self.assertNotIn(self.names(p)[1], [w.upper() for w in words])
        self.assertEqual(self.word(2), INJURIES)                      # others are hurt too: the next one stands there at once
        self.assertGreater(len(words), 2)
        self.assertNotEqual(self.word(5), place)

    def test_place_61_of_a_club_with_54_men(self):                    # the memory of the stop
        self.word(2, INJURIES), self.word(4, 0), self.x(600)
        self.word(5, self.club["MIN"] << 7 | 61)
        self.assertGreater(len(self.strip()), 2)

    def test_a_man_who_is_healthy_again_makes_room_for_the_next(self):
        p = self.hurt(3)
        self.show(INJURIES, self.club["MIN"] << 7 | 3)
        self.m.put(p + 0x20, self.m.get(p + 0x20) & 0x3FFFFF)
        self.assertNotIn(self.names(p)[1], [w.upper() for w in self.strip()])

    def test_the_next_one_never_begins_behind_the_label(self):
        p = self.hurt(3)
        self.show(INJURIES, self.club["MIN"] << 7 | 3, x=-100)
        self.m.put(p + 0x20, self.m.get(p + 0x20) & 0x3FFFFF)
        self.strip()
        self.assertGreater(self.x(), 206)

    def test_another_league_in_the_same_week_with_an_empty_list(self):
        for kind, first in ((SIGNINGS, 0), (TRADES, 0), (RELEASES, 0), (INJURIES, 4096)):
            with self.subTest(self.title(kind)):
                self.setUp()
                at = self.find(kind, first)
                self.show(kind, at)
                self.new_league()
                for _ in range(3):
                    words = self.strip()
                self.assertGreater(len(words), 1)

    def find(self, kind, first):
        self.word(2, kind), self.word(4, 0), self.word(5, first), self.x(600)
        self.m.draw("schedule")
        self.assertEqual(self.word(2), kind)
        return self.word(5)

    def test_an_empty_draft_list(self):
        self.m.put(0xE576A4, 5)
        for i in range(3):
            self.m.uc.mem_write(ROWS + 12 * (20 + i), struct.pack("<3I", 4 | i << 21 | 1 << 31, self.m.get(self.team), self.team))
        self.m.put(END, 23)
        for _ in range(3):
            words = self.strip()
        self.assertEqual(self.word(2), DRAFT, words)
        self.new_league()
        for _ in range(3):
            self.strip()
        self.assertNotEqual(self.word(2), DRAFT)

    def test_a_line_that_still_holds_runs_on_and_the_scores_keep_their_order(self):
        for kind, at in ((INJURIES, self.club["MIN"] << 7 | 3), (SCORES, 0), (STANDINGS, 0), (LEADERS, 0)):
            with self.subTest(self.title(kind)):
                self.setUp()
                self.hurt(3)
                if kind == SCORES:
                    at = self.find(SCORES, 0)
                self.show(kind, at)
                before, x = self.strip(), self.x()
                near = bytes(self.m.uc.mem_read(self.p.TICKER_STATE + 212, 17))
                self.assertEqual(self.strip(), before)
                self.assertEqual(self.word(5), at)
                self.assertLess(x - self.x(), 60)
                self.assertEqual(bytes(self.m.uc.mem_read(self.p.TICKER_STATE + 212, 17)), near)

    def test_the_leaders_of_another_league_with_as_many_games(self):
        best = self.p.TICKER_STATE + 80
        self.assertGreater(self.m.get(best + 4), 0)
        self.m.totals.clear()                                         # nobody has any yards there
        self.m.uc.mem_write(0xE587F0, bytes([14, 14, 0, 0, 0, 3, 0, 0, 0, 0]))
        for _ in range(70):
            self.m.draw("page_end")
        self.assertEqual(self.m.get(best + 4), 0)

    def test_the_65th_man_of_a_preseason_roster(self):
        men, at = self.m.uc.mem_read(self.team + 0x11C, 1)[0], self.club["MIN"] << 7
        spare = [self.m.get(self.m.team(self.club["LV"]) + 4 * i) for i in range(65 - men)]
        for i, p in enumerate(spare):
            self.m.put(self.team + 4 * (men + i), p)
        self.m.uc.mem_write(self.team + 0x11C, bytes([65]))
        for i in range(64):                                           # nobody else of his club is hurt
            p = self.m.get(self.team + 4 * i)
            self.m.put(p + 0x20, self.m.get(p + 0x20) & 0x3FFFFF)
        p = self.hurt(64)
        self.word(2, INJURIES), self.word(4, 0), self.word(5, at), self.x(600)
        words = [w.upper() for w in self.strip()]
        self.assertEqual(self.word(5), at | 64)
        self.assertIn(self.names(p)[1], words)
        self.assertNotIn("INJURED RESERVE", words[:words.index(self.names(p)[1]) + 8])

    def test_only_a_man_listed_as_out_is_called_out(self):            # 0 to 3 may play, the desk beside the strip says so
        for state in range(5):
            with self.subTest(state):
                self.setUp()
                p = self.hurt(3)
                self.m.put(p + 0x24, self.m.get(p + 0x24) & ~(7 << 28) | state << 28)
                self.show(INJURIES, self.club["MIN"] << 7 | 3)
                words = [w.upper() for w in self.strip()]
                line = words[words.index(self.names(p)[1]):][:8]
                self.assertEqual("CAN PLAY HURT" in line, state != 4, line)
                self.assertEqual("OUT" in line, state == 4, line)

    def test_the_yards_of_a_game_stand_once_among_the_big_plays(self):          # M. EVANS 107, 116, 121, 121 REC YD, seen in the game
        week = 12
        self.m.put(0xE576B4, week), self.m.put(0xC177F0 + 0xBC, week)
        one, two, three = (self.m.get(self.team + 4 * i) for i in (0, 5, 7))
        last = lambda p: self.names(p)[1].split()[-1]

        def plays(*rows):
            for at in range(17 * 5):
                kind, man, to, yards, when = rows[at % 5] if at % 5 < len(rows) else (0, 0, 0, 0.0, 0)
                self.m.uc.mem_write(0xE5968C + at * 28, struct.pack("<3If3I", kind, man, to, yards, 0, 0, when))
            self.m.draw("schedule")
            words = [w[1].upper().strip() for w in self.m.log if w[0] == "word"]
            words = words[words.index("BIG PLAYS") + 1:]
            words = words[:next(i for i, w in enumerate(words) if w.startswith("|M_"))]
            return [words[i].split(" ", 1)[1] + " " + words[i + 1] for i in range(0, len(words), 2)]
        a, b, c = last(one), last(two), last(three)
        self.assertEqual(plays((4, three, 0, 36.0, 5), (14, one, two, 107.0, 40), (14, one, two, 116.0, 80), (14, one, two, 121.0, 90), (14, one, two, 121.0, 91)),
                         [f"{c} 36 YARD TD RUN", f"{b} 121 REC YD"])
        # the game writes a record again when a quarter had no better one: the yards stay, once
        self.assertEqual(plays(*[(14, one, two, 107.0, 40)] * 2), [f"{b} 107 REC YD"])
        self.assertEqual(plays((14, one, two, 107.0, 40), *[(14, one, two, 121.0, 90)] * 3), [f"{b} 121 REC YD"])
        self.assertEqual(plays(*[(12, three, 0, 98.0, 40)] * 5), [f"{c} 98 RUSH YD"])
        self.assertEqual(plays(*[(4, three, 0, 36.0, 40)] * 5), [f"{c} 36 YARD TD RUN"])
        # two receivers of one quarterback, and two runs into the end zone by one man, are two plays each
        self.assertEqual(plays((14, one, two, 80.0, 5), (14, one, three, 90.0, 40), (4, three, 0, 1.0, 60), (4, three, 0, 1.0, 70)),
                         [f"{b} 80 REC YD", f"{c} 90 REC YD", f"{c} 1 YARD TD RUN", f"{c} 1 YARD TD RUN"])

    def test_the_leaders_of_another_league_with_the_very_same_results(self):
        self.show(LEADERS, 0)
        self.assertIn("2,611", self.strip())
        first = next(k for k, v in self.m.totals.items() if v == 2611)
        self.m.totals[first] = 150
        for _ in range(70):
            words = self.strip()
            self.assertNotIn("2,611", words)
        self.assertEqual(self.m.get(self.p.TICKER_STATE + 80 + 4), 2574)          # looked up again: the second man leads now
        self.assertEqual(self.m.get(0xBD7F98), self.view)


if __name__ == "__main__":
    unittest.main()
