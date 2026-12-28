"""The season awards of a MyNFL (tools/rest_pages/awards.c), drawn on the page bench: seven in the original game, eight with the
Franchise History patch (Comeback Player of the Year is number 5 then). The page knew seven only and left that award out (12/26)."""
import importlib.util
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/menu_look"), str(ROOT)]
AWARDS, VIEW, AT = 0x561750, 0xCBFAF4, 0xCBFAF8
NAMES = ["MOST VALUABLE PLAYER", "OFFENSIVE PLAYER OF THE YEAR", "DEFENSIVE PLAYER OF THE YEAR", "OFFENSIVE ROOKIE OF THE YEAR",
         "DEFENSIVE ROOKIE OF THE YEAR", "RUSHING TITLE", "SUPER BOWL MVP"]
COMEBACK = "COMEBACK PLAYER OF THE YEAR"
HIGH = {"MOST VALUABLE PLAYER": 400, "OFFENSIVE PLAYER OF THE YEAR": 340, "DEFENSIVE PLAYER OF THE YEAR": 400, "OFFENSIVE ROOKIE OF THE YEAR": 224,
        "DEFENSIVE ROOKIE OF THE YEAR": 372, COMEBACK: 400, "RUSHING TITLE": 190, "SUPER BOWL MVP": 400}


@needs_elf32
class AwardsPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import preview
        except Exception as error:                # noqa: BLE001 - no emulator, no imaging library
            raise unittest.SkipTest(f"needs the page bench: {error}")
        if not all(p.exists() for p in (preview.XBE, preview.ROSTER, preview.FONTS)):
            raise unittest.SkipTest("needs an executable, a roster body and the menus' fonts")
        spec = importlib.util.spec_from_file_location("rest_build_awards", ROOT / "tools/rest_pages/build.py")
        rest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rest)
        page = cls.page = preview.Page()
        body, page.labels = rest.code(preview.CODE, preview.STATE)
        page.uc.mem_write(preview.CODE, body)
        page.uc.hook_add(page.u.UC_HOOK_CODE, page.own_label, begin=page.labels["write_label"], end=page.labels["write_label"])
        page.season("SF", 18)
        page.put(0xE3C0A0, page.team(14))
        page.put(page.menu, AWARDS), page.put(page.menu + 0x100, 0)
        # the winners: another man for each award, the Super Bowl's not named yet
        cls.old = [page.get(0xAEA06C + 4 * i) for i in range(7)]
        cls.men = {}
        for i, get in enumerate(cls.old[:6] + [0x116530]):
            team = page.team(i)
            man, row = page.get(team + 4 * i), page.alloc(8)
            page.put(row, man), page.put(row + 4, team)
            page.trap(get, lambda row=row: row)
            cls.men[get] = page.text_at(page.get(man + 0x14)).upper()
        page.trap(cls.old[6], lambda: 0)
        # the scene with the figures: a square picture for every name in the list
        names = [page.get(0xAEA088 + 16 * i) for i in range(7)]
        scene, rows, square, thing = page.alloc(0x40), page.alloc(0x80 * 7), page.alloc(64), page.alloc(4)
        page.put(square + 12, 8 << 20 | 8 << 24), page.put(scene + 0x1C, 7), page.put(scene + 0x20, rows), page.put(thing, scene)
        for i, name in enumerate(names):
            page.put(rows + 0x80 * i, name), page.put(rows + 0x80 * i + 0x30, square)
        page.uc.mem_write(0x449E0, b"\xc2\4\0\x90")
        page.trap(0x449E0, lambda: thing if page.text_at(page.get(page.reg("ESP") + 4)) == "seasonAwards" else page.picture(), 4)

    def history(self, on):
        """What nfl2k5_history_screen writes for the eighth award (CPOY_SITE_TABLE), or the original."""
        page = self.page
        last = b"\7" if on else b"\6"
        page.uc.mem_write(0x358793, last), page.uc.mem_write(0x3587CD, last)
        for va, old in ((0x35812A, 0xAEA06C), (0x35856C, 0xAEA088)):
            page.put(va, old)
        if on:
            get, art = page.alloc(32), page.alloc(128)
            page.uc.mem_write(get, struct.pack("<8I", *self.old[:5], 0x116530, *self.old[5:]))
            row = lambda i: bytes(page.uc.mem_read(0xAEA088 + 16 * i, 16))
            page.uc.mem_write(art, b"".join(map(row, (0, 1, 2, 3, 4, 0, 5, 6))))
            page.put(0x35812A, get), page.put(0x35856C, art)
        page.uc.ctl_flush_tb()                                   # the emulator keeps code it has run

    def draw(self, at):
        page = self.page
        page.put(VIEW, 1), page.put(AT, at)
        page.log.clear()
        page.call(page.labels["rest_page"], ecx=page.menu, edx=8, budget=90_000_000)
        return [e[1] for e in page.log if e[0] == "word"]

    def heights(self):
        out = set()
        for e in self.page.log:
            if e[0] == "shape" and len(e[2]) == 4:
                ys = [v[1] for v in e[2]]
                out.add(round((max(ys) - min(ys)) / .466667))
        return out

    def test_every_award_the_game_counts_has_its_row_and_its_figure(self):
        for on in (False, True):
            self.history(on)
            want = NAMES[:5] + [COMEBACK] + NAMES[5:] if on else NAMES
            for at, name in enumerate(want):
                with self.subTest(history=on, award=name):
                    words = self.draw(at)
                    rows = [w for w in words if w in NAMES + [COMEBACK]]
                    self.assertEqual(rows, want + [name])                    # the list, then the holder over the figure
                    self.assertIn(390 if name == "SUPER BOWL MVP" else HIGH[name], self.heights())
                    self.assertEqual("NAMED AFTER THE SUPER BOWL" in words, name == "SUPER BOWL MVP")
                    self.assertEqual(any(w.endswith(self.men[0x116530]) for w in words), on)

    def test_the_buttons_reach_each_award_once(self):
        page = self.page
        for on in (False, True):
            self.history(on)
            n = 8 if on else 7
            page.put(VIEW, 1), page.put(AT, 0)
            seen = []
            for _ in range(n + 1):
                page.call(0x358780)
                seen.append(page.get(AT))
            self.assertEqual(seen, [*range(1, n), 0, 1])
            page.put(AT, 0), page.call(0x3587B0)
            self.assertEqual(page.get(AT), n - 1)


if __name__ == "__main__":
    unittest.main()
