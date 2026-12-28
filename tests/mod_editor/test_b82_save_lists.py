"""The lists of saves (running game, 12/26): Y chooses the save there like A, so the foot bar may not say SORT. And SAVE HISTORICTEAM."""
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/menu_look"))
SAVES = (0x506600, 0x506900)                     # lists of the pages SAVE HISTORIC TEAM and SAVE VIP RECORD


@needs_elf32
class SaveLists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import preview
        except Exception as error:                # noqa: BLE001 - no emulator, no imaging library
            raise unittest.SkipTest(f"needs the page bench: {error}")
        if not all(p.exists() for p in (preview.XBE, preview.ROSTER, preview.FONTS)):
            raise unittest.SkipTest("needs an executable, a roster body and the menus' fonts")
        cls.page = preview.Page(sources=preview.build.SOURCES)

    def table(self, column, rows=2, lit=1):
        """a list of two rows and three columns whose lit cell belongs to this column"""
        page = self.page
        t, cells = page.alloc(0x108), page.alloc(0x2C * 3)
        lines = page.alloc(4 * rows)
        for at, value in ((0x3C, lines), (0xA0, 3), (0xA4, rows), (0xBC, lit), (0xC0, 0)):
            page.put(t + at, value)
        for i in range(rows):
            page.put(lines + 4 * i, cells)
        page.put(cells, column)
        return t

    def same(self, t):
        return self.page.call(self.page.labels["y_is_a"], args=(t,))

    def test_every_list_of_saves_has_one_action_for_a_and_y(self):
        page = self.page
        for sheet in SAVES:
            columns = page.get(page.get(sheet + 0xF4) + 0x9C)
            with self.subTest(hex(sheet)):
                self.assertTrue(page.get(columns + 0x20))
                self.assertEqual(page.get(columns + 0x20), page.get(columns + 0x38))
                self.assertEqual(self.same(self.table(columns)), 1)

    def test_a_list_with_a_y_of_its_own_and_an_empty_list_keep_the_word(self):
        page = self.page
        column = page.alloc(0xB0)
        for a, y, wanted in ((0x16DFC0, 0x27CCD0, 0), (0, 0, 0), (0x16DFC0, 0, 0), (0x16DFC0, 0x16DFC0, 1)):
            page.put(column + 0x20, a)
            page.put(column + 0x38, y)
            self.assertEqual(self.same(self.table(column)), wanted, (hex(a), hex(y)))
        self.assertEqual(self.same(self.table(column, lit=2)), 0)
        self.assertEqual(self.same(self.table(0)), 0)

    def test_the_title_has_its_space(self):
        page = self.page
        name = page.get(0x508420)
        self.assertEqual(page.text_at(name), "Save HistoricTeam")
        self.assertEqual(page.text_at(page.call(page.labels["named"], args=(name,))), "SAVE HISTORIC TEAM")


if __name__ == "__main__":
    unittest.main()
