"""MyCareer's Upgrades: A buys a point of the lit rating and the light stays there (12/28: after a
point for route running the light stood on coverage). The pad goes through the game's own step for a menu (0xF3E90, message 6): the lit row first, then the keys."""
import struct
import unittest

from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_progression as progression
from tests.mod_editor import test_b82_prior_season_page as pages

MENU, BLOCK, ROOT, PLAYER, ROWS = pages.MENU, pages.BLOCK, 0x188A000, 0x188B000, 0x4F55B8
A, DOWN, RIGHT = 0x100, 0x2000000, 0x8000000
FIELD = [f for f, _, _ in progression.FIELDS]
KEYS = [k for _, k, _ in progression.FIELDS]
RECEIVER, PASSER = 3, 0


Base = pages.PriorSeason
Base.__test__ = False


class Upgrades(Base):
    __test__ = True

    def upgrades(self, xp=100, position=RECEIVER, value=60, answers=()):
        handler = self.behind_event()
        uc = self.machine(playing=0)
        n = home.career_labels(self.on)
        state, m3, page = n["state"], n["m3"], n["m3_upgrade_menu"]
        put, get = uc.put, uc.get
        put(0xB72918, ROOT)
        put(ROOT, 1, PLAYER)
        uc.mem_write(PLAYER, bytes(84))
        for f in FIELD:
            uc.mem_write(PLAYER + f, bytes((value,)))
        uc.mem_write(PLAYER + 0x35, bytes((position,)))
        self.start(uc, n, position, xp)
        # the page as MyCareer lays it: its four rows, the light on the first one as the game leaves it on opening
        actions = ("m3_upgrade_previous", "m3_upgrade_next", "m3_upgrade_buy", "m3_back")
        rows = 0x188C000
        for i, name in enumerate(actions):
            put(rows + 52 * i, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0, n[name], 0, 0)
            put(BLOCK + 0x2C * i + 0x14, rows + 52 * i)
        put(BLOCK + 8, 4)
        put(page, 0, 0, handler, 0, rows, 0, 0, 0, 0, 0, 3)
        put(MENU, n["apartment"], 0, page, 0)
        put(MENU + 0x100, 1, 0, 0, BLOCK)
        put(0xBD8050, 1)
        self.keys, self.asked, self.told, answers = 0, [], [], list(answers)
        pad = lambda: self.keys if uc.flags("EDX") == 0 else 0
        import unicorn.x86_const as x
        uc.hook(0x709B0, lambda: uc.leave(0, int(uc.flags("ECX") == 0)))
        uc.hook(0xF3780, lambda: uc.leave(4, pad()))
        uc.hook(0xF3750, lambda: uc.leave(4, pad()))
        uc.hook(0xF3720, lambda: uc.leave(4, pad()))
        for at in (0xF2660, 0xF2DA0, 0x143C30, 0x2498A0, 0x14D390, 0x2C8880, 0x70A50, 0x2C8960, 0x14FF80, 0x14FD80):
            uc.hook(at, lambda at=at: uc.leave({0x143C30: 4}.get(at, 0), 0))
        uc.hook(0x14E540, lambda: (self.asked.append(KEYS[get(m3 + 72)]), uc.leave(0, answers.pop(0) if answers else 1)))
        uc.hook(0x14E520, lambda: (self.told.append(KEYS[get(m3 + 72)]), uc.leave(0, 1)))
        self.uc, self.n = uc, n

        def step(keys=0, message=6):
            self.keys = keys
            uc.call(handler, MENU, message)
            self.keys = 0
        step()                                              # the first picture
        return step

    def start(self, uc, n, position, xp):
        s = n["state"]
        uc.put(s, 0x4251434D, 0x31303030, 1280)
        uc.put(0xE576A0, 2)
        uc.put(s + 24, 3, 0)
        uc.put(s + 40, 1, 2, 3, 4)
        uc.put(s + 64, xp)
        for at in (84, 88, 92):                             # who he is: the places of his names in the roster
            uc.put(s + at, -ROOT)
        uc.mem_write(s + 149, bytes((position,)))
        uc.put(s + 2580, 2)
        uc.put(s + 2672, MENU)

    lit = property(lambda self: KEYS[self.uc.get(self.n["m3"] + 72)])

    def light(self, key):
        self.uc.put(self.n["m3"] + 72, KEYS.index(key))

    def worth(self, key):
        return self.uc.mem_read(PLAYER + FIELD[KEYS.index(key)], 1)[0]

    def test_every_rating_gets_its_own_point_and_keeps_the_light(self):
        step = self.upgrades(xp=5000)
        for key in KEYS:
            self.light(key)
            for more in (1, 2, 3):
                step(A)
                step()
                self.assertEqual((key, 60 + more), (self.lit, self.worth(key)))
        self.assertEqual([k for k in KEYS for _ in range(3)], self.asked)

    def test_a_no_and_nothing_more_to_buy(self):
        step = self.upgrades(xp=20, answers=(0, 1, 1))
        self.light("run_route")
        step(A)                                             # No
        self.assertEqual(("run_route", 60, 20), (self.lit, self.worth("run_route"), self.uc.get(self.n["state"] + 64)))
        step(A)
        step(A)                                             # the last point he can pay
        self.assertEqual(("run_route", 62, 0), (self.lit, self.worth("run_route"), self.uc.get(self.n["state"] + 64)))
        step(A)                                             # no XP left: the window without a question
        self.assertEqual(("run_route", 62, ["run_route"]), (self.lit, self.worth("run_route"), self.told))
        self.assertEqual(["run_route"] * 3, self.asked)
        self.assertEqual(sum(self.worth(k) for k in KEYS), 25 * 60 + 2)

    def test_the_pad_still_moves_and_a_buys_there(self):
        step = self.upgrades(xp=500, position=PASSER)
        self.light("speed")
        seen = set()
        for keys in (DOWN, DOWN, RIGHT, DOWN):
            was = self.lit
            step(keys)
            self.assertNotEqual(was, self.lit)
            key, had = self.lit, self.worth(self.lit)
            step(A)
            self.assertEqual((key, had + 1), (self.lit, self.worth(key)))
            seen.add(key)
        self.assertGreater(len(seen), 2)


for name in [n for n in dir(Base) if n.startswith("test")]:         # they run in their own file
    setattr(Upgrades, name, None)
del Base

if __name__ == "__main__":
    unittest.main()
