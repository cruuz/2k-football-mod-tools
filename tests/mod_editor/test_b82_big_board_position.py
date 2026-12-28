"""ESPN.com > THE BIG BOARD: the triggers go through the positions, always the best 25 of the one that is chosen.

The original has the best 25 of all positions and nothing else. Its own list maker takes a position, so ours only sets it."""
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

PAGE, OPENING, AT, COUNT, LIST, VALUES = 0x53BE3C, 0x35F2F0, 0xCC0D44, 0xCC0D3C, 0xCC00D0, 0xCC0748
KEYS, LT, RT = 0xF3780, 0x4000, 0x8000                 # as in the running game; 0xF3B5B gives them to a page as 15 and 14


@unittest.skipIf(view_progress is None or WHY, WHY)
@needs_elf32
class BigBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = m = view_progress.Progress("SF")
        cls.pressed = 0
        m.trap(KEYS, lambda: cls.pressed if m.reg("EDX") == 0 else 0, 4)       # the first pad only
        m.call(OPENING, ecx=m.menu, budget=400_000_000)
        m.open(PAGE)

    def turn(self, key):
        m = self.m
        type(self).pressed = key
        m.log.clear()
        m.draw("table_step", budget=400_000_000)
        type(self).pressed = 0
        m.log.clear()
        m.draw("table_step", budget=400_000_000)         # the next picture, with the button up again
        men = [m.get(LIST + 4 * i) for i in range(m.get(COUNT))]
        return m.get(AT), men, [e[1] for e in m.log if e[0] == "word"]

    def test_all_positions_and_back(self):
        m, seen = self.m, []
        at, everybody, words = self.turn(0)
        self.assertEqual((at, len(everybody)), (17, 25))
        self.assertIn("ALL POSITIONS", words)
        self.assertIn("POSITION", words)
        for _ in range(17):
            m.put(m.table + 0xBC, 3)
            at, men, words = self.turn(RT)
            seen.append(at)
            self.assertEqual(m.get(m.table + 0xBC), 0)
            self.assertEqual(m.get(m.table + 0xA4), len(men))
            self.assertLessEqual(len(men), 25)
            worth = m.f(VALUES, len(men))
            self.assertEqual(list(worth), sorted(worth, reverse=True))
            if at < 17:
                self.assertTrue(men, at)
                self.assertEqual({m.uc.mem_read(man + 0x35, 1)[0] for man in men}, {at})
        self.assertEqual(seen, [0, 7, 8, 3, 9, 12, 13, 14, 1, 2, 15, 16, 11, 4, 6, 5, 17])
        self.assertEqual(sorted(men), sorted(everybody))          # equal men may swap places: the game's own sort
        self.assertEqual(self.turn(LT)[0], 5)
        self.assertEqual(self.turn(RT)[0], 17)

    def test_no_button_changes_nothing(self):
        before = self.turn(0)
        self.assertEqual(self.turn(0), before)
        for other in (0x100, 0x800, 0x1000, 0x2000, 0x1000000, 0x2000000, 0x4000000, 0x8000000):      # A, Y, black, white, up, down, left, right
            self.assertEqual(self.turn(other)[:2], before[:2], hex(other))


if __name__ == "__main__":
    unittest.main()
