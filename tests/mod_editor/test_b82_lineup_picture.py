"""The eleven above the table of Substitution and Select Replacement Player: our own drawing (tools/menu_look/eleven.c).

The compiled program draws into a list here. Formations are written out below in the game's own record: kind at +5, eleven
records of 14 bytes with the column at +28 and the depth at +34; a package has the eleven positions at +5."""
from pathlib import Path
import os
import struct
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look")]
from mod_editor.core import nfl2k5_menu_look as look  # noqa: E402

LINE = [(-457, -40), (-229, -40), (0, 0), (229, -40), (457, -40)]
OFFENSE = [0, 5, 7, 6, 7, 5]
FORMATIONS = {                                    # kind, positions, places
    "I form": (2, OFFENSE + [8, 9, 9, 11, 10], [(0, -91), *LINE, (640, -40), (-1900, -40), (1900, -100), (0, -420), (0, -640)]),
    "empty": (1, OFFENSE + [9, 9, 9, 8, 9], [(0, -460), *LINE, (-2000, -40), (-1100, -90), (900, -90), (1000, -90), (2000, -40)]),
    "goal line": (2, OFFENSE + [8, 8, 8, 11, 10], [(0, -91), *LINE, (640, -40), (-640, -40), (820, -90), (60, -400), (0, -640)]),
    "4-3": (5, [12, 13, 13, 12, 15, 14, 15, 18, 18, 16, 17],
            [(-500, 60), (-150, 60), (150, 60), (500, 60), (-500, 420), (0, 420), (500, 420), (-1900, 600), (1900, 600), (-600, 1200), (700, 1100)]),
    "kick return": (9, [4, 4, 5, 5, 6, 7, 7, 15, 15, 16, 17],
                    [(-300, -5400), (300, -5400), (-1500, 900), (-800, 900), (0, 900), (800, 900), (1500, 900), (-900, -900), (900, -900), (-400, -1900), (400, -1900)]),
}
BOX = (82.0, 120.0, 1624.0, 500.0)
RED, SPOT_CORNERS = 0xCC0000, 28


@needs_elf32
class Drawn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import preview
        except Exception as error:                # noqa: BLE001 - no emulator, no imaging library
            raise unittest.SkipTest(f"needs the page bench: {error}")
        if not all(p.exists() for p in (preview.XBE, preview.ROSTER, preview.FONTS)):
            raise unittest.SkipTest("needs an executable, a roster body and the menus' fonts")
        page = cls.page = preview.Page(sources=preview.build.SOURCES)
        cls.team = page.team(3)
        # The game's lineup call and its choice of a formation for a package are answered here.
        cls.asked = []
        page.uc.mem_write(0xE89F0, b"\xc2\x10\x00")
        page.uc.hook_add(page.u.UC_HOOK_CODE, cls.lineup, begin=0xE89F0, end=0xE89F0)
        page.trap(0xE10D0, lambda: cls.asked.append(page.reg("EDX")) or cls.formation)
        cls.area, cls.package, cls.formation = page.alloc(16), page.alloc(16), page.alloc(0xB4)
        page.uc.mem_write(cls.area, struct.pack("<4f", *BOX))

    @classmethod
    def lineup(cls, *_):
        page = cls.page
        page.uc.mem_write(page.get(page.reg("ESP") + 12), struct.pack("<11I", *cls.men))

    def draw(self, name, marked=None, slot=11, by_package=False):
        page, (kind, roles, places) = self.page, FORMATIONS[name]
        type(self).men = [page.get(self.team + 4 * i) for i in range(11)]
        raw = bytearray(0xB4)
        raw[5] = kind
        for i, (x, z) in enumerate(places):
            struct.pack_into("<h", raw, 28 + 14 * i, x)
            struct.pack_into("<h", raw, 34 + 14 * i, z)
        page.uc.mem_write(self.formation, bytes(raw))
        page.uc.mem_write(self.package, bytes(5) + bytes(roles))
        for at, value in {0xC39EF0: self.team, 0xC39EF4: self.package, 0xC39EF8: self.package,
                          0xC39EFC: 0 if by_package else self.formation, 0xC39F04: self.package}.items():
            page.put(at, value)
        page.log.clear()
        page.call(page.labels["eleven"], args=(self.area, self.men[marked] if marked is not None else 0, slot), budget=9_000_000)
        kx, ky = 1706 / 640, 960 / 448
        spots, names = [], []
        for item in page.log:
            if item[0] != "shape":
                continue
            x, y = [p[0] * kx for p in item[2]], [p[1] * ky for p in item[2]]
            box = min(x), min(y), max(x), max(y)
            if len(x) == SPOT_CORNERS:
                spots.append((*box, item[2][0][2] & 0xFFFFFF))
            elif len(x) == 20 and box[3] - box[1] < 40:
                names.append(box)
        return spots[::2], names                 # rim and middle of a spot come one after the other

    def touches(self, a, b):
        ax, ay, bx, by = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return ((ax - bx) ** 2 + (ay - by) ** 2) ** .5 < (a[2] - a[0] + b[2] - b[0]) / 2 - .5

    def test_eleven_players_inside_the_box_and_nobody_on_another(self):
        for name in FORMATIONS:
            with self.subTest(name):
                spots, names = self.draw(name)
                self.assertEqual((len(spots), names), (11, []))
                for i, a in enumerate(spots):
                    self.assertTrue(BOX[0] <= a[0] and a[2] <= BOX[2] and BOX[1] <= a[1] and a[3] <= BOX[3], a)
                    self.assertFalse([b for b in spots[:i] if self.touches(a, b)])

    def test_the_chosen_player_is_marked_and_his_name_covers_nobody(self):
        red = None
        for name in FORMATIONS:
            plain, _ = self.draw(name)
            for i in range(11):
                with self.subTest(name, player=i):
                    spots, names = self.draw(name, marked=i)
                    self.assertEqual((len(spots), len(names)), (11, 1))
                    colours = {s[4] for s in plain}
                    marked = [s for s in spots if s[4] not in colours]
                    self.assertEqual(marked, spots[-1:])                    # drawn last, over the others
                    red = red or marked[0][4]
                    self.assertEqual(marked[0][4], red)
                    for k in (0, 1):                                        # at his own place
                        self.assertAlmostEqual(marked[0][k] + marked[0][k + 2], plain[i][k] + plain[i][k + 2], delta=.1)
                    n = names[0]
                    self.assertFalse([s for s in spots[:-1] if s[0] < n[2] - 1 and s[2] > n[0] + 1 and s[1] < n[3] - 1 and s[3] > n[1] + 1])
        self.assertGreater(red >> 16, 0xB0)

    def test_the_second_page_marks_the_place_that_gets_a_new_player(self):
        by_man, by_place = self.draw("I form", marked=4)[0], self.draw("I form", marked=7, slot=4)[0]
        self.assertEqual(by_man, by_place)

    def test_by_package_the_games_own_choice_of_a_formation_is_shown(self):
        self.asked.clear()
        self.assertEqual(len(self.draw("4-3", by_package=True)[0]), 11)
        self.assertEqual(self.asked, [self.package])
        self.asked.clear()
        self.draw("4-3")
        self.assertEqual(self.asked, [])


class OldPicture(unittest.TestCase):
    def test_the_old_picture_behind_our_page_is_off_on_both_pages(self):
        rows = {va: (before, after) for name, va, before, after in look.hooks(0x4000000) if name == "eleven"}
        nothing = struct.pack("<I", 0x4000000 + look.LABELS["nothing"])
        self.assertEqual(rows, {va: (struct.pack("<I", 0x26B800), nothing) for va in (0x515EA4, 0x516134)})


if __name__ == "__main__":
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    unittest.main()
