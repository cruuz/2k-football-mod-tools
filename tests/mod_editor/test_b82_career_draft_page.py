"""MyCareer's draft night (12/28: the page ran through every pick at once and went on after his own):
one club at a time by the menu's own clock until he is picked, then his club stands still while the rest is worked out. The picks are the
same calls in the same order; the page only decides in which picture the next one comes."""
import struct
import unittest

from tests.mod_editor import test_b82_career_upgrades as upgrades
from tests.mod_editor import test_b82_prior_season_page as pages

MENU, STATE, ROOT, PLAYER, TEAMS = pages.MENU, 0x188D000, 0x188A000, 0x188B000, 0x189A000
A = 0x100
Base = upgrades.Upgrades
Base.__test__ = False


class DraftNight(Base):
    __test__ = True
    start = Base.start

    def draft(self, picked=None):
        """picked = (round, pick) from 0 when a club takes him, None: nobody does"""
        handler = self.behind_event()
        uc = self.machine(playing=0, stage=5, week=0, year=1)
        n, put, get = self.names, uc.put, uc.get
        put(0xB72918, ROOT)
        put(ROOT, 1, PLAYER)
        uc.mem_write(PLAYER, bytes(84))
        put(PLAYER + 8, 0x14)                                # a rookie nobody has yet
        uc.mem_write(PLAYER + 0x35, b"\3")
        self.start(uc, n, 3, 0)
        page = n["m3_draft_menu"]
        put(page, pages.WORDS, 0, handler)
        put(MENU, n["m3_draft_menu"], 0, page, 0)
        put(MENU + 0x100, 1, 0, 0, pages.BLOCK)
        put(MENU + 4 * 67, STATE)
        self.clock = 100.0
        self.made, self.left, self.told = [], [], []
        place = lambda: (get(0xE3C0A8), get(0xE3C0A4))
        club = lambda: TEAMS + 500 * (place()[1] % 32)
        for i in range(32):
            put(TEAMS + 500 * i + 0x138, pages.WORDS)
            put(TEAMS + 500 * i + 0x104, pages.WORDS)
        uc.mem_write(pages.WORDS, "CLUB\0".encode("utf-16le"))

        def pick():
            self.made.append(place())
            if place() == picked:
                put(PLAYER + 8, get(PLAYER + 8) & ~0x10)
            uc.leave(0)

        def on():
            r, p = place()
            put(0xE3C0A8, r + (p == 31))
            put(0xE3C0A4, 0 if p == 31 else p + 1)
            uc.leave(0)

        def league():
            put(0xE576A4, 6)
            uc.leave(0)
        uc.hook(0x325D00, lambda: uc.leave(0, int(place()[0] > 6)))
        uc.hook(0x3254D0, lambda: uc.leave(0, club()))
        uc.hook(0x325B90, pick)
        uc.hook(0x325A50, on)
        uc.hook(0x246D90, lambda: uc.leave(0, 70))
        uc.hook(0x2BD260, lambda: uc.leave(4))
        uc.hook(0x49F00, lambda: uc.leave(8))
        uc.hook(0x2480B0, league)
        uc.hook(0x13EC90, lambda: uc.leave(0))
        uc.hook(0x6E2E0, lambda: (self.left.append(uc.flags("EDX")), uc.leave(0)))
        uc.hook(0x14E520, lambda: (get(0xE576A4) == 5 and self.told.append((place(), get(n["m3"] + 80))), uc.leave(0, 1)))
        uc.hook(0xF3E90, lambda: uc.leave(0, 1))             # the menu's own keys and rows: not asked here
        uc.hook(0x6E390, lambda: uc.leave(0))
        self.uc, self.n = uc, n

        def frame(seconds=1 / 60):
            self.clock += seconds
            uc.mem_write(STATE + 12, struct.pack("<f", self.clock))
            uc.call(handler, MENU, 6)
        return frame

    def words(self):
        self.uc.call(self.behind, MENU, 7)
        return list(self.uc.seen["words"])

    def behind_event(self):
        self.behind = super().behind_event()
        return self.behind

    def test_a_club_every_three_quarters_of_a_second_then_a_calm_count(self):
        frame, t = self.draft(), 0
        times = []
        while not self.left and t < 60 * 90:
            t += 1
            n = len(self.made)
            frame()
            self.assertIn(len(self.made) - n, (0, 1))
            times += [t] * (len(self.made) - n)
        self.assertEqual([(r, p) for r in range(7) for p in range(32)], self.made)      # every pick once, in order
        first = [b - a for a, b in zip(times[:32], times[1:32])]
        later = [b - a for a, b in zip(times[33:], times[34:])]
        self.assertTrue(all(44 <= n <= 46 for n in first), first)
        self.assertTrue(all(4 <= n <= 6 for n in later), later)
        self.assertLess(times[-1] - times[32], 60 * 20)
        self.assertEqual(0, self.uc.get(self.n["m3"] + 80))

    def test_after_his_pick_his_club_stands_still(self):
        for picked in ((0, 3), (2, 13), (6, 31)):
            with self.subTest(picked=picked):
                frame = self.draft(picked)
                while not self.told:
                    frame(.8)
                self.assertEqual(1, self.told[0][1])          # MyCareer's own word while its window is open
                self.assertEqual(0, self.uc.get(self.n["m3"] + 80))
                self.assertEqual(picked, self.made[-1])
                still, left, frames = self.words(), self.made[-1], 0
                self.assertIn("YOU WERE DRAFTED", still)
                self.assertIn(f"ROUND {picked[0] + 1}, PICK {picked[1] + 1}", still)
                self.assertIn("THE OTHER TEAMS FINISH THE DRAFT", still)
                while not self.left:
                    frame()
                    frames += 1
                    self.left or self.assertEqual(still, self.words())
                self.assertEqual(max(1, 7 * 32 - 1 - (left[0] * 32 + left[1])), frames)   # a pick in every picture
                self.assertEqual([(r, p) for r in range(7) for p in range(32)], self.made)
                self.assertEqual(1, len(self.told))

    def test_the_games_own_work_stands_behind_the_page(self):
        """0x177990 draws the league's bare menu behind its band, several times in a draft and for seconds after it: an empty wall flashed up."""
        frame = self.draft((1, 7))
        while not self.told:
            frame(.8)
        still = self.words()
        uc, m3 = self.uc, self.n["m3"]
        league = m3 + 3600
        self.assertEqual(0, uc.get(m3 + 100))                 # only while the draft's own step runs
        self.assertNotIn("YOU WERE DRAFTED", self.wall(league))
        uc.put(m3 + 100, MENU)
        self.assertEqual(still, self.wall(league))
        uc.put(0xE576A4, 6)                                   # the league goes on, his flag changes: the page doesn't
        uc.put(PLAYER + 8, 0x14)
        self.assertEqual(still, self.wall(league))
        self.assertNotIn(0x6E6E0, [at for at, _ in uc.seen["calls"]])
        kept = [c for at, c in uc.seen["calls"] if at == 0x2AD80]
        self.assertEqual(kept[0], [c for at, c in uc.seen["calls"] if at == 0x2AC80][-1])

    def wall(self, menu):
        """what 0x177990 shows from the page behind to the band's end; its frame ends here, the band's words are the last ones"""
        return self.picture(self.uc, menu)

    def test_the_page_before_his_pick(self):
        frame = self.draft()
        frame()
        self.assertIn("ROUND 1, PICK 1", self.words())
        self.assertIn("ON THE CLOCK", self.words())
        while self.made[-1] != (1, 4):
            frame(.8)
        frame(.01)                                            # the next club's turn, no pick yet
        self.assertIn("ROUND 2, PICK 6", self.words())
        self.assertNotIn("ON THE CLOCK", self.words())
        self.assertNotIn("YOU WERE DRAFTED", self.words())


for name in [n for n in dir(Base) if n.startswith("test")]:         # they run in their own file
    setattr(DraftNight, name, None)
del Base

if __name__ == "__main__":
    unittest.main()
