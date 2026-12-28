"""FRONT OFFICE > TRADING BLOCK with something on the block: three slots, the chosen one lit, and A's place shown where it is.

Seen in the running game on 12/26: the common menus showed the old page's words of that box, three positions on top of each other,
every name twice, one cut, and lit a row of the offers while A worked on the box below."""
import importlib.util
import random
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/menu_look"), str(ROOT / "tools/mynfl_pages")]
try:
    import view_progress
    import preview as menus
    WHY = None if menus.XBE.is_file() else "the game's program is not here"
except Exception as error:                               # unicorn, gcc or the game's own files are missing
    view_progress, WHY = None, f"{type(error).__name__}: {error}"
from mod_editor.core import nfl2k5_roster_table as table

PAGE, BLOCK, STEP, PLACE, COUNT, WORKS, THING, TEAM = 0x55A544, 0xE3C2B8, 0x3C, 0xCB8C54, 0xCB8C50, 0xCB8C58, 0xCB8C61, 0xCB8C60


@unittest.skipIf(view_progress is None or WHY, WHY)
@needs_elf32
class TradingBlock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = m = view_progress.Progress("SF")
        at = menus.CODE + 0x700000
        body, labels, _changes = table._image(at, at + 0x18000, m.get, 2026)
        m.uc.mem_write(at, body)
        m.put(table.BLOCK_DRAW[0], 0x7F)
        m.put(table.BLOCK_DRAW[1], labels["block_box"])
        cls.box = labels["block_box"]
        spec = importlib.util.spec_from_file_location("roster_build", ROOT / "tools/roster_table/build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        ink = build.code(at, at + 0x18000)[1]["write_label"]     # the box is another program than the page: its letters go through its own copy
        m.uc.hook_add(m.u.UC_HOOK_CODE, m.own_label, begin=ink, end=ink)
        cls.men = [m.get(m.club + 4 * i) for i in range(m.uc.mem_read(m.club + 0x11C, 1)[0])]

    def block(self, things, others=()):
        """things = players of ours or (round, pick, next year), in the game's own 14 records; others = records that are no business of the box"""
        m = self.m
        m.uc.mem_write(BLOCK, bytes(14 * STEP))
        for k, thing in enumerate(things):
            r = BLOCK + STEP * (3 * k + 1)
            m.put(r, 1)
            m.put(r + 8, m.club)
            if isinstance(thing, tuple):
                m.uc.mem_write(r + 24, struct.pack("<H", thing[0] | thing[1] << 6 | thing[2] << 12))
            else:
                m.put(r + 12, thing)
        for k, (kind, team, man) in enumerate(others):
            r = BLOCK + STEP * (3 * k + 2)
            m.put(r, kind)
            m.put(r + 8, team)
            m.put(r + 12, man)

    def picture(self, place, works, thing=1, team=None):
        m = self.m
        m.open(PAGE)
        m.uc.mem_write(TEAM, bytes([[m.team(i) for i in range(32)].index(team or m.club)]))
        for va, value in ((PLACE, place), (WORKS, works)):
            m.put(va, value)
        m.uc.mem_write(THING, bytes([thing]))
        for _ in range(2):
            m.call(m.labels["watch"], ecx=m.menu)
        m.log.clear()
        m.draw("table_step", budget=60_000_000)
        return [e[1] for e in m.log if e[0] == "word"]

    def full(self, man):
        m = self.m
        return f"{m.text_at(m.get(man + 16))} {m.text_at(m.get(man + 20))}".upper()

    def test_every_thing_stands_there_once_and_whole(self):
        a, b = sorted(self.men, key=lambda p: -len(self.full(p)))[:2]
        self.block([a, b, (3, 11, 0)], [(2, self.m.club, self.men[9]), (1, self.m.team(3), self.men[8])])
        said = self.picture(0, 1)
        for man in (a, b):
            self.assertEqual(said.count(self.full(man)), 1, said)
        self.assertIn("DRAFT PICK, ROUND 3", said)
        self.assertIn("THIS YEAR", said)
        self.assertNotIn(self.full(self.men[9]), said)       # an offer
        self.assertNotIn(self.full(self.men[8]), said)       # another team's
        self.assertNotIn("EMPTY SLOT", said)
        self.block([(1, 0, 1)])
        said = self.picture(0, 1)
        self.assertIn("NEXT YEAR", said)
        self.assertEqual(said.count("EMPTY SLOT"), 2)

    def test_how_far_right_goes_is_counted_as_the_old_pass_did(self):
        """0xCB8C50: the pass that drew the portraits counted the slots while it drew, and RIGHT stops there."""
        m, rnd = self.m, random.Random(26)
        m.open(PAGE)
        seen = set()
        m.fonts = {0: 0} | m.fonts                       # the old pass prints with none of the pages' fonts
        for _ in range(60):
            m.uc.mem_write(BLOCK, bytes(14 * STEP))
            for i in rnd.sample(range(14), rnd.randrange(5)):
                r = BLOCK + STEP * i
                m.put(r, rnd.choice((1, 1, 1, 2, 3)))
                m.put(r + 8, rnd.choice((m.club, m.club, m.team(5))))
                if rnd.random() < .3:
                    m.uc.mem_write(r + 24, struct.pack("<H", rnd.randrange(1, 8)))
                else:
                    m.put(r + 12, rnd.choice(self.men))
            for team in (m.team(5), m.club):
                m.uc.mem_write(0xCB8C60, bytes([[m.team(i) for i in range(32)].index(team)]))
                mine = [i for i in range(14) if m.get(BLOCK + STEP * i) == 1 and m.get(BLOCK + STEP * i + 8) == team]
                if len(mine) > 3:                            # the game never holds more than three of one team
                    continue
                m.put(COUNT, 77)
                area = m.alloc(16)
                m.uc.mem_write(area, struct.pack("<4f", 72, 678, 1634, 836))
                m.call(self.box, ecx=area, budget=9_000_000)
                ours = m.get(COUNT)
                m.put(COUNT, 77)
                m.call(table.BLOCK_DRAW[2], ecx=m.menu, budget=9_000_000)
                self.assertEqual(ours, m.get(COUNT))
                seen.add((ours, team == m.club))
        self.assertGreaterEqual(len(seen), 6)

    def test_the_lit_place_is_the_one_a_works_on(self):
        self.block(self.men[:3])
        with self.subTest("the box"):
            self.assertIn("CHOOSE", self.picture(1, 1))
            self.assertIn("SELECT", self.picture(1, 1))
        with self.subTest("an empty slot of our own: A opens the list to fill it (0x349541)"):
            self.assertIn("SELECT", self.picture(3, 1, thing=0))
        with self.subTest("the offers: neither another slot nor another team can be chosen there (0x349740)"):
            self.assertTrue({"CHOOSE", "TEAM"}.isdisjoint(self.picture(1, 0)))
        self.assertIn("TEAM", self.picture(1, 1))

    def test_another_team_has_its_own_mark_and_only_the_buttons_that_act(self):
        m, other = self.m, self.m.team(5)
        head = lambda: m.get(m.labels["state"] + 20)         # State.page.team, the mark and the colour of the head
        self.block(self.men[:3])
        self.picture(0, 1)
        self.assertEqual(head(), m.club)
        said = self.picture(0, 1, thing=0, team=other)
        self.assertEqual(head(), other)
        self.assertEqual(said.count("EMPTY SLOT"), 3)
        self.assertTrue({"SELECT", "CHOOSE"}.isdisjoint(said), said)
        self.assertIn("TEAM", said)
        self.block([], [(1, other, self.men[8]), (1, other, self.men[7])])
        said = self.picture(0, 1, thing=3, team=other)       # A makes them an offer for it
        self.assertLessEqual({"SELECT", "CHOOSE", self.full(self.men[8])}, set(said))

    def test_only_with_both_programs(self):
        """Without the common menus the game draws the page itself and needs its own pass; without our box the menus show the old words."""
        read = self.m.get
        kept = [(va, read(va)) for va in table.BLOCK_DRAW[:2]]
        try:
            self.m.put(table.BLOCK_DRAW[0], 8)
            self.m.put(table.BLOCK_DRAW[1], table.BLOCK_DRAW[2])
            names = {n: 0x1000 for n in (*table.LABELS, "extra")}
            have = {va: new for va, _old, new in table.edits(read, names, beside=True)}
            self.assertEqual((have[table.BLOCK_DRAW[0]], have[table.BLOCK_DRAW[1]]), (0x7F, 0x1000))
            self.assertFalse({va for va, *_ in table.edits(read, names)} & set(table.BLOCK_DRAW[:2]))
            self.assertNotIn("ON THE BLOCK", self.picture(0, 1))
        finally:
            for va, value in kept:
                self.m.put(va, value)


if __name__ == "__main__":
    unittest.main()
