"""MyCareer's two packed menus hold addresses, so the room they take depends on the other options. With MyCareer, music
shuffle, the defensive try, honors, Career Home, Player Progress, the loader, the footer and the history screen, and no
roster table, the runtime was 2 bytes too long and the build stopped (12/28). Where it does not fit, the menus are now
packed in their shortest form, which the game's own unpacker reads the same way; everywhere else no byte changes."""
import hashlib
import os
import random
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_my_career as legacy
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b780_n8_history_compose as composed
from tests.nfl2k5_my_career_fixture import HAVE_UC

STATE = 0x14F24B0
HOME = {"title": 0x1672820, "handler": 0x1672900, "rows": 0x1672860}


def short(code, data, fields=None):
    return mode._code_for(code, data, lambda menu: mode._encode_menu_shortest(bytes(menu)), home=fields, previous=False)


def usual(code, data, fields=None):
    return mode._code_for(code, data, mode._encode_menu, home=fields, previous=False)


class Packing(unittest.TestCase):
    def test_both_packers_give_the_same_bytes_back(self):
        pick = random.Random(1228)
        samples = [b"", b"a", bytes(500), bytes(range(256)) * 2, b"abcabcabc" * 60, b"xyz" + bytes(131) + b"xyz"]
        samples += [bytes(pick.choice(b"\0\0\0\1\2MENU") for _ in range(pick.randrange(1, 700))) for _ in range(25)]
        for source in samples:
            packed, shortest = mode._encode_menu(source), mode._encode_menu_shortest(source)
            self.assertEqual(home._unpack_template(shortest), source)
            self.assertEqual(home._unpack_template(packed), source)
            self.assertLessEqual(len(shortest), len(packed))

    def test_the_usual_form_stays_wherever_it_fits(self):
        """code_for differs from the packer every release used only where that one stops; then there is room to spare."""
        kept = shortened = 0
        for i in range(24):
            code, data = 0x14D8000 + 0x5A50 * i, 0x14F2000 + 0x4B0 * i
            for fields in (None, HOME):
                try:
                    expected = usual(code, data, fields)
                except mode.CodeRoom:
                    expected = short(code, data, fields)
                    shortened += 1
                    self.assertGreaterEqual(mode.TAG_OFFSET - (expected[1]["content_end"] - code), 16)
                else:
                    kept += 1
                self.assertEqual(mode.code_for(code, data, home=fields), expected)
        self.assertGreater(kept, 0)

    def test_an_older_release_is_never_packed_anew(self):
        room = mode.TAG_OFFSET
        try:
            mode.TAG_OFFSET = 19000
            for previous in ("beta-79", "beta-80"):
                with self.assertRaises(mode.CodeRoom):
                    mode.code_for(0x14E61B0, STATE, previous=previous)
        finally:
            mode.TAG_OFFSET = room

    @unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
    def test_the_games_own_unpacker_reads_both(self):
        import unicorn
        import unicorn.x86_const as x
        code, seen = 0x14E61B0, []
        for build in (usual, short):
            for fields in (None, HOME):
                blob, labels = build(code, STATE, fields)
                uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
                uc.mem_map(0x14E0000, 0x20000)
                uc.mem_map(mode.EXTRA_VA & ~0xFFFF, 0x20000)
                uc.mem_map(0x700000, 0x10000)
                uc.mem_write(code, blob)
                uc.mem_write(0x708000, struct.pack("<I", 0x700000))
                uc.reg_write(x.UC_X86_REG_ESP, 0x708000)
                uc.emu_start(labels["init_menus"], labels["settings_labels"], count=200000)
                self.assertEqual(uc.reg_read(x.UC_X86_REG_EIP), labels["settings_labels"])
                menus = (bytes(uc.mem_read(STATE + 200, 1080)), bytes(uc.mem_read(mode.EXTRA_VA + 256, labels["m3_menu_bytes"])))
                offsets = (labels["menu_template"] - code, labels["m3_menu_template"] - code)
                self.assertEqual([home._unpack_template(blob[at:]) for at in offsets],
                                 [menus[0][:labels["menu_bytes"]], menus[1]])
                self.assertFalse(any(menus[0][labels["menu_bytes"]:]))
                seen.append((build, fields is None, menus))
        self.assertEqual(seen[0][1:], seen[2][1:])
        self.assertEqual(seen[1][1:], seen[3][1:])


class Selection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = composed.compose()

    def test_the_selection_that_stopped_is_built_and_recognized(self):
        code, data = legacy.allocations(self.built)
        fields = mode._home_fields(self.built, code, data)
        with self.assertRaises(mode.CodeRoom):
            usual(code["va"], data["va"], fields)
        blob = XbeImage(self.built).read(code["va"], mode.CODE_SIZE)
        self.assertEqual(blob, short(code["va"], data["va"], fields)[0])
        self.assertEqual((mode.status(self.built), home.status(self.built)), ("applied", "applied"))
        self.assertFalse(mode.previous_revision(self.built))
        self.assertGreaterEqual(home.check_static(self.built)["mycareer_spare_bytes"], 16)
        self.assertEqual(mode.apply(self.built)[0], self.built)

    def test_a_changed_byte_in_a_short_menu_is_seen(self):
        code, _ = legacy.allocations(self.built)
        labels = mode.installed_labels(self.built)
        image = XbeImage(self.built)
        for name in ("menu_template", "m3_menu_template"):
            changed = bytearray(self.built)
            changed[image.offset(labels[name] + 3, 1)] ^= 1
            self.assertEqual(mode.status(bytes(changed)), "foreign")


class Finished(unittest.TestCase):
    """NFL2K5_B82_FULL_XBE: the release's finished full program keeps the usual form, byte for byte."""

    def test_the_finished_program_keeps_its_bytes(self):
        path = os.environ.get("NFL2K5_B82_FULL_XBE")
        if not path:
            self.skipTest("NFL2K5_B82_FULL_XBE is not set")
        payload = Path(path).read_bytes()
        code, data = legacy.allocations(payload)
        fields = mode._home_fields(payload, code, data)
        blob = XbeImage(payload).read(code["va"], mode.CODE_SIZE)
        self.assertEqual(hashlib.sha256(blob).digest(), hashlib.sha256(usual(code["va"], data["va"], fields)[0]).digest())
        self.assertEqual(blob, mode.code_for(code["va"], data["va"], home=fields)[0])


if __name__ == "__main__":
    unittest.main()
