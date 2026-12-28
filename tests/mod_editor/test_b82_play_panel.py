"""The play beside a list: the three pages each of the offense's audibles, the defense's audibles and the no huddle offense, Edit
Playbook, Add Plays. The game's old box (0x6D400: grass, a club's logo) lay across the new panels there; both its calls now come
to play_box (tools/menu_look/play_panel.c). PLAY_PAGES = False gives these eleven pages, and only them, back to the game."""
from pathlib import Path
import os
import re
import struct
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look"), str(ROOT / "tests/mod_editor")]
from mod_editor.core import nfl2k5_menu_look as look  # noqa: E402
from test_b82_lineup_picture import FORMATIONS, SPOT_CORNERS  # noqa: E402

PAGES = (0x517BC8, 0x518350, 0x5184F0, 0x517D68, 0x518690, 0x518830, 0x517F08, 0x5189D0, 0x518B70, 0x5193B0, 0x5195F0)
OTHER = 0x5160B8
OLD_BOX = 0x6D400
WORDS = (7, 0x11, *struct.unpack("<4I", struct.pack("<4f", 340, 160, 260, 158)), 0, 0, 0x1234, 1, 2)     # book, colour, the nine on the stack


class Switch(unittest.TestCase):
    def test_both_calls_of_the_old_box_come_to_ours(self):
        rows = {va: (before, after) for name, va, before, after in look.hooks(0x4000000) if name == "play box"}
        self.assertEqual(set(rows), {0x161607, 0x26B99F})
        for va, (before, after) in rows.items():
            to = [va + 5 + struct.unpack("<i", b[1:])[0] for b in (before, after)]
            self.assertEqual((before[0], after[0], *to), (0xE8, 0xE8, OLD_BOX, 0x4000000 + look.LABELS["play_box"]))

    def test_the_switch_is_one_word_of_the_program(self):
        self.assertIs(look.PLAY_PAGES, True)
        on = look.program(0x4000000, 0x5000000, (1, 2, 3))
        look.PLAY_PAGES = False
        try:
            off = look.program(0x4000000, 0x5000000, (1, 2, 3))
        finally:
            look.PLAY_PAGES = True
        at = look.LABELS["play_pages"]
        self.assertEqual((on[at:at + 4], off[at:at + 4]), (b"\1\0\0\0", bytes(4)))
        self.assertEqual(on[:at] + on[at + 4:], off[:at] + off[at + 4:])

    def test_the_eleven_pages_are_these(self):
        source = (ROOT / "tools/menu_look/pages.c").read_text()
        listed = re.search(r"static U play_list\(U d\) \{\n  static const U page\[\] = \{([^}]*)\}", source)[1]
        self.assertEqual(sorted(int(x, 16) for x in listed.split(",")), sorted(PAGES))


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
        cls.old = []
        page.trap(OLD_BOX, lambda: cls.old.append((page.reg("ECX"), page.reg("EDX"), *(page.get(page.reg("ESP") + 4 + 4 * i) for i in range(9)))), 36)
        page.trap(0xE1A80, lambda: cls.package)
        cls.package, cls.formation, cls.name = page.alloc(16), page.alloc(0xB4), page.string("I FORM")

    def box(self, page_at, switch=1, formation=0):
        page = self.page
        page.put(page.labels["play_pages"], switch)
        page.put(page.labels["pages_state"] + 156, page_at)
        self.old.clear()
        page.log.clear()
        words = list(WORDS)
        words[6] = formation
        self.stack_after = page.call(page.labels["play_box"], ecx=words[0], edx=words[1], args=words[2:], budget=9_000_000)
        return tuple(words)

    def men(self, name):
        page, (kind, roles, places) = self.page, FORMATIONS[name]
        raw = bytearray(0xB4)
        struct.pack_into("<I", raw, 0, self.name)
        raw[5] = kind
        for i, (x, z) in enumerate(places):
            struct.pack_into("<h", raw, 28 + 14 * i, x)
            struct.pack_into("<h", raw, 34 + 14 * i, z)
        page.uc.mem_write(self.formation, bytes(raw))
        page.uc.mem_write(self.package, bytes(5) + bytes(roles))

    def test_switched_off_the_eleven_pages_get_the_games_box_with_its_own_words(self):
        for page_at in PAGES:
            with self.subTest(hex(page_at)):
                words = self.box(page_at, switch=0, formation=0x4321)
                self.assertEqual((self.old, len(self.page.log)), ([words], 0))

    def test_any_other_page_keeps_the_games_box_in_both_positions(self):
        for switch in (0, 1):
            words = self.box(OTHER, switch=switch, formation=0x4321)
            self.assertEqual((self.old, len(self.page.log)), ([words], 0))

    def test_ours_shows_eleven_players_inside_the_panel_and_never_the_old_box(self):
        kx, ky = 1706 / 640, 960 / 448
        for page_at in PAGES:
            left = 1706 * (.645 if page_at == 0x5195F0 else .5) + 30
            for name in FORMATIONS:
                with self.subTest(hex(page_at), formation=name):
                    self.men(name)
                    self.box(page_at, formation=self.formation)
                    self.assertEqual(self.old, [])
                    spots = []
                    for item in self.page.log:
                        if item[0] == "shape" and len(item[2]) == SPOT_CORNERS:
                            x, y = [p[0] * kx for p in item[2]], [p[1] * ky for p in item[2]]
                            spots.append((min(x), min(y), max(x), max(y)))
                    spots = spots[::2]           # rim and middle of a spot come one after the other
                    self.assertEqual(len(spots), 11)
                    for i, a in enumerate(spots):
                        self.assertTrue(left < a[0] and a[2] < 1706 - 72 and 110 + 84 <= a[1] and a[3] < 700, a)
                        for b in spots[:i]:
                            apart = ((a[0] + a[2] - b[0] - b[2]) ** 2 + (a[1] + a[3] - b[1] - b[3]) ** 2) ** .5 / 2
                            self.assertGreater(apart, (a[2] - a[0] + b[2] - b[0]) / 2 * .9)

    def test_a_fake_kick_is_drawn_as_an_offense(self):
        page = self.page
        seen = []
        page.trap(page.labels["render"], lambda: seen.append(page.get(page.reg("ESP") + 16)))
        play = page.alloc(0x60)
        page.put(play, self.name)
        name = next(iter(FORMATIONS))
        for kind, flags, expected in ((1, 0, [1]), (4, 0, [0]), (10, 0x1000, [1]), (12, 0x1000, [1]), (10, 0, []), (12, 0, [])):
            with self.subTest(kind=kind, flags=flags):
                self.men(name)
                page.uc.mem_write(self.formation + 5, bytes([kind]))
                page.put(play + 4, flags)
                seen.clear()
                words = list(WORDS)
                words[6], words[7] = self.formation, play
                page.put(page.labels["play_pages"], 1)
                page.put(page.labels["pages_state"] + 156, PAGES[0])
                page.call(page.labels["play_box"], ecx=words[0], edx=words[1], args=words[2:], budget=9_000_000)
                self.assertEqual(seen, expected)

    def test_without_a_formation_nothing_is_drawn(self):
        self.box(PAGES[0])
        self.assertEqual((self.old, len(self.page.log)), ([], 0))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    unittest.main()
