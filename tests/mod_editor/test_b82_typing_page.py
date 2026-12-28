"""The page behind the keyboard for a jersey number, a code and a clip name (tools/rest_pages/typing.c), called the way the game calls
it: 0x249F40 with its menu in ECX. The page took the menu from the stack instead, read words at an address made of program code and
stopped the game (running game, STADIUM MUSIC, naming a clip, 12/26)."""
import importlib.util
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/menu_look"))


@needs_elf32
class BehindTheKeyboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import preview
        except Exception as error:                # noqa: BLE001 - no emulator, no imaging library
            raise unittest.SkipTest(f"needs the page bench: {error}")
        if not all(p.exists() for p in (preview.XBE, preview.ROSTER, preview.FONTS)):
            raise unittest.SkipTest("needs an executable, a roster body and the menus' fonts")
        spec = importlib.util.spec_from_file_location("rest_build_typing", ROOT / "tools/rest_pages/build.py")
        rest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rest)
        page = cls.page = preview.Page()
        body, labels = rest.code(preview.CODE, preview.STATE)
        page.labels = labels
        page.uc.mem_write(preview.CODE, body)
        page.uc.mem_write(0x249F41, struct.pack("<i", labels["typing_behind"] - 0x249F45))       # as nfl2k5_rest_pages.apply does
        page.uc.hook_add(page.u.UC_HOOK_CODE, page.own_label, begin=labels["write_label"], end=labels["write_label"])
        page.trap(0x249F20, lambda: None)         # the keyboard itself comes behind it
        page.season("SF", 3)
        page.put(0xE3C0A0, page.team(14))

    def shown(self, name, typed=""):
        page = self.page
        page.put(0xAC5940, name)
        page.put(0xAC5730, page.string(typed))
        page.log.clear()
        page.call(0x249F40, ecx=page.menu, budget=60_000_000)
        return [e[1] for e in page.log if e[0] == "word"]

    def test_the_three_questions_are_drawn_with_the_menu_the_game_gives(self):
        page = self.page
        self.assertEqual(page.text_at(0xE99648), "Jersey Number")
        self.assertIn("CLIP NAME", self.shown(page.string("Clip Name")))
        words = self.shown(0xE99648, "1")
        self.assertIn("JERSEY NUMBER", words)
        self.assertIn("FREE NUMBERS", words)

    def test_the_foot_shows_the_menus_own_words(self):
        page = self.page
        page.prompts(s7="Shift")
        try:
            self.assertIn("SHIFT", self.shown(page.string("Code")))
        finally:
            page.prompts(s7="")


if __name__ == "__main__":
    unittest.main()
