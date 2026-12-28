"""Custom slider default (nfl2k5_slider_default): bytes, build wiring and the game's own option routines in Unicorn.

The native tests run the boot initializer, the difficulty setters, the online reset and the save copy routines.
No game boot, renderer or save device is claimed.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_build_settings as build_settings
from mod_editor.core import nfl2k5_camera as camera
from mod_editor.core import nfl2k5_catch_slider as catch
from mod_editor.core import nfl2k5_option_defaults as od
from mod_editor.core import nfl2k5_save_writer as saves
from mod_editor.core import nfl2k5_slider_default as sd
from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UNICORN = True
except ImportError:  # pragma: no cover
    HAVE_UNICORN = False

BLOCK, SIZE = 0xE5FF80, 0x2E0
HUMAN, CPU, INJURY = 0xE600D4, 0xE600F8, 0xE60204
WANT_HUMAN, WANT_CPU = [r[1] for r in sd.SLIDERS], [r[2] for r in sd.SLIDERS]


def retail_bytes():
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes as _retail
    return _retail()


def floats(block, va, n=9):
    return [round(v, 6) for v in struct.unpack_from(f"<{n}f", block, va - BLOCK)]


def word(block, va):
    return struct.unpack_from("<I", block, va - BLOCK)[0]


class BytesTests(unittest.TestCase):
    def test_table(self):
        self.assertEqual(sd.SLIDER_NAMES, saves.SLIDER_ORDER)
        self.assertEqual(len(sd.table()), 72)
        self.assertAlmostEqual(sum(sd.SLIDERS[8][1:]), 1.0)       # the catch slider's sum, see its docstring
        self.assertEqual({round(sum(p), 6) for p in catch.DIFFICULTY_PRESETS.values()}, {1.0})
        for bad in (sd.SLIDERS[:8], sd.SLIDERS[::-1], sd.SLIDERS[:8] + (("Catching", 0.5, 0.6),),
                    (("Blocking", 1.1, 0.5),) + sd.SLIDERS[1:], (("Blocking", 1, 0.5),) + sd.SLIDERS[1:],
                    (("Blocking", float("nan"), 0.5),) + sd.SLIDERS[1:]):
            with self.assertRaises(sd.SliderDefaultError):
                sd.site(bad)
        self.assertLessEqual(len(sd.BUILD_CAPTION), 60)
        self.assertNotIn("\u2014", sd.BUILD_CAPTION + sd.HELP_TEXT)
        self.assertIn(sd.values_text(), sd.HELP_TEXT)             # the players' way back to our set: all 18 values
        self.assertEqual(sd.values_text((("Blocking", 0.25, 0.725),)), "Blocking 25 / 72.5")
        self.assertEqual(sd.values_text().count(" / "), 9)

    def test_apply_replay_digest_scope_and_new_values(self):
        retail = retail_bytes()
        self.assertEqual(sd.settings(retail), {"state": "retail"})
        patched, receipt = sd.apply(retail)
        self.assertEqual(sd.settings(patched), {"state": "applied", "sliders": sd.SLIDERS, "fumble": sd.FUMBLE})
        self.assertEqual((receipt["code_bytes"], receipt["writable_bytes"], receipt["readonly_bytes"]), (0, 0, 0))
        image = XbeImage(retail)
        allowed = set()
        for va, n in ((sd.SITE, sd.SITE_SIZE), (sd.ONLINE_SITE, 5), (sd.PICK_SITE, 7), (sd.ROW_SITE, 5),
                      (sd.TAIL_SITE, sd.TAIL_SIZE)):
            off = image.offset(va, n)
            section = _section_for_offset(_sections(patched), off)
            allowed |= set(range(off, off + n)) | set(range(section.header_offset + 36, section.header_offset + 56))
            self.assertEqual(section_digest(patched, section), section.stored_digest)
        self.assertLessEqual({i for i, (a, b) in enumerate(zip(retail, patched)) if a != b}, allowed)
        again, replay = sd.apply(patched)
        self.assertEqual((again, replay["changed_bytes"]), (patched, 0))
        # the lock-day change: other values rewrite an installed image, exactly as a build from retail would
        new = (("Blocking", 0.35, 0.7),) + sd.SLIDERS[1:]
        self.assertEqual(sd.apply(patched, sliders=new)[0], sd.apply(retail, sliders=new)[0])
        self.assertEqual(sd.settings(sd.apply(patched, sliders=new)[0])["sliders"], new)

    def test_fumble_default_bytes(self):
        from capstone import CS_ARCH_X86, CS_MODE_32, Cs
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        retail = retail_bytes()
        self.assertEqual(XbeImage(retail).read(sd.TAIL_SITE, sd.TAIL_SIZE), sd.RETAIL_TAIL)
        old, new = ([f"{x.mnemonic} {x.op_str}" for x in md.disasm(raw, sd.TAIL_SITE) if x.mnemonic != "nop"]
                    for raw in (sd.RETAIL_TAIL, sd.tail_site()))
        self.assertEqual((old[1], new[1][:31]), ("mov dword ptr [0xe60208], ebx", "mov dword ptr [0xe60208], 0x3f0"))
        self.assertEqual((old[:1] + old[2:], new[-1]), (new[:1] + new[2:], "ret "))
        patched = sd.apply(retail)[0]
        other = sd.apply(patched, fumble=0.6)[0]                  # the number may still change
        self.assertEqual((other, sd.settings(other)["fumble"]), (sd.apply(retail, fumble=0.6)[0], 0.6))
        self.assertIn(f"Fumble starts at {sd.FUMBLE * 100:g} instead of 50", sd.HELP_TEXT)
        for bad in (55, 1.1, -0.1, float("nan")):
            with self.assertRaises(sd.SliderDefaultError):
                sd.apply(retail, fumble=bad)

    def test_foreign_refuses(self):
        for base in (retail_bytes(), sd.apply(retail_bytes())[0]):
            for va in (sd.HEAD, sd.SITE, sd.SITE + 4, sd.SITE_END - 1, sd.ONLINE_SITE + 1, sd.PICK_SITE,
                       sd.PICK_SITE + 6, sd.ROW_SITE, sd.ROW_SITE + 4, sd.TAIL_SITE, sd.TAIL_SITE + 7,
                       sd.TAIL_SITE + sd.TAIL_SIZE - 1):
                bad = bytearray(base)
                bad[XbeImage(base).offset(va, 1)] ^= 0xFF
                self.assertEqual(sd.status(bytes(bad)), "foreign", hex(va))
                with self.assertRaises(sd.SliderDefaultError):
                    sd.apply(bytes(bad))

    def test_camera_and_default_options_compose_in_every_order(self):
        """The camera pins 0xE3B98..0xE3C67. It must accept the retail bytes, ours, and nothing else."""
        retail = retail_bytes()
        ours = sd.apply(retail)[0]
        camera_only = camera.apply(retail)[0]
        self.assertEqual((camera.status(retail), camera.status(camera_only)), ("retail", "applied"))
        self.assertEqual(camera.status(ours), "retail")
        first, second = camera.apply(ours)[0], sd.apply(camera_only)[0]
        self.assertEqual(first, second)
        self.assertEqual((camera.status(first), sd.status(first)), ("applied", "applied"))
        for va in (sd.SITE - 1, sd.SITE, sd.SITE + 60, sd.SITE_END - 1):
            bad = bytearray(first)
            bad[XbeImage(first).offset(va, 1)] ^= 0xFF
            self.assertEqual(camera.status(bytes(bad)), "foreign", hex(va))
        both, swapped = od.apply(ours)[0], sd.apply(od.apply(retail)[0])[0]
        self.assertEqual(both, swapped)
        self.assertEqual((od.status(both), sd.status(both)), ("applied", "applied"))

    def test_build_option(self):
        plan = mod_build.BuildPlan(Path("s"), Path("t"))
        self.assertIs(plan.custom_slider_default, False)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["custom_slider_default"], name in ("softdrink_advanced", "softdrink_experimental"), name)
        self.assertIn("custom_slider_default", build_settings.FEATURE_KEYS)
        self.assertIs(mod_build.availability()["custom_slider_default"], True)
        on = mod_build.BuildPlan(Path("s"), Path("t"), custom_slider_default=True)
        self.assertTrue(on.wants_xbe_patch())
        self.assertIs(build_settings.to_plan(build_settings.from_plan(on), "s", "t").custom_slider_default, True)


@unittest.skipUnless(HAVE_UNICORN, "unicorn is not installed")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.patched = sd.apply(cls.retail)[0]

    @staticmethod
    def boot(payload):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(payload, trace_writes=False)
        m.call(0x77D20, budget=2_000_000, stop=0x77D45)
        return m

    @staticmethod
    def block(m):
        return bytes(m.uc.mem_read(BLOCK, SIZE))

    def check_ours(self, block):
        self.assertEqual(word(block, sd.DIFFICULTY), 4)
        self.assertEqual((floats(block, HUMAN), floats(block, CPU)), (WANT_HUMAN, WANT_CPU))
        self.assertEqual(floats(block, sd.CUSTOM_ARRAY, 18), WANT_CPU + WANT_HUMAN)

    def test_fresh_profile_starts_on_our_custom_set_and_nothing_else_changes(self):
        base, new = self.block(self.boot(self.retail)), self.block(self.boot(self.patched))
        self.assertEqual((word(base, sd.DIFFICULTY), floats(base, HUMAN), floats(base, CPU)), (1, [0.75] * 9, [0.25] * 9))
        self.check_ours(new)
        self.assertEqual((floats(base, INJURY, 3), floats(new, INJURY, 3)), ([0.5] * 3, [0.5, sd.FUMBLE, 0.5]))
        mine = {sd.DIFFICULTY, sd.FUMBLE_VA} | set(range(HUMAN, HUMAN + 72, 4)) | set(range(sd.CUSTOM_ARRAY, sd.CUSTOM_ARRAY + 72, 4))
        changed = {BLOCK + i for i in range(0, SIZE, 4) if base[i:i + 4] != new[i:i + 4]}
        self.assertLessEqual(changed, mine)

    def test_menu_shows_custom_and_play_uses_the_values(self):
        m = self.boot(self.patched)
        name = m.call(0x14C420)                                  # the difficulty row's label callback
        self.assertEqual(bytes(m.uc.mem_read(name, 14)).decode("utf-16le"), "Custom\0")
        m.call(0x17B8A0, budget=100_000)                         # the per-side table that a game fills at its start
        # each side's getter list (0xAAB820 CPU, 0xAAB848 Human) names its slider: `fld dword ptr [slider]`
        for getters, table, base, wanted in ((0xAAB824, 0xAAB8C4, CPU, WANT_CPU), (0xAAB84C, 0xAAB8EC, HUMAN, WANT_HUMAN)):
            seen = set()
            for i in range(9):
                getter = bytes(m.uc.mem_read(m.get(getters + 4 * i), 7))
                self.assertEqual((getter[:2], getter[6]), (b"\xd9\x05", 0xC3))
                index = (struct.unpack_from("<I", getter, 2)[0] - base) // 4
                seen.add(index)
                self.assertEqual(round(m.f32(table + 4 * i), 6), wanted[index], sd.SLIDER_NAMES[index])
            self.assertEqual(seen, set(range(9)))

    def test_every_difficulty_and_back_to_our_set(self):
        m = self.boot(self.patched)
        for expected, human, cpu in ((3, 0.25, 0.75), (2, 0.5, 0.5), (1, 0.75, 0.25), (0, 1.0, 0.0)):
            m.call(0x125F70)                                     # difficulty row: left
            block = self.block(m)
            self.assertEqual((word(block, sd.DIFFICULTY), floats(block, HUMAN), floats(block, CPU)),
                             (expected, [human] * 9, [cpu] * 9))
        for _ in range(4):
            m.call(0x125F30)                                     # right, up to Custom
            self.assertEqual(floats(self.block(m), INJURY, 3), [0.5, sd.FUMBLE, 0.5])   # no difficulty touches it
        self.check_ours(self.block(m))

    def test_online_session_still_starts_on_pro(self):
        """FUN_00127A70 (online start and end) gives the same block as retail, apart from the unused Custom array."""
        results = []
        for payload in (self.retail, self.patched):
            m = self.boot(payload)
            m.call(0x127A70, budget=2_000_000)
            block = bytearray(self.block(m))
            self.assertEqual((word(block, sd.DIFFICULTY), floats(block, HUMAN), floats(block, CPU)),
                             (1, [0.75] * 9, [0.25] * 9))
            at = sd.CUSTOM_ARRAY - BLOCK
            block[at:at + 72] = bytes(72)
            block[0xE60088 - BLOCK:0xE60088 - BLOCK + 4] = bytes(4)   # FUN_000E2DB0: a random seed
            results.append(bytes(block))
        self.assertEqual(*results)

    def test_a_save_keeps_its_own_sliders_and_ours_survive_a_round_trip(self):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        old, new = self.block(self.boot(self.retail)), self.block(self.boot(self.patched))
        for stored in (old, new):
            m = self.boot(self.patched)
            m.uc.mem_write(Machine.ARENA + 0x100000, stored)
            m.call(0xE2E20, ecx=Machine.ARENA + 0x100000)        # the loaders' copy into the live block
            self.assertEqual(self.block(m), stored)
            m.call(0xE2E10, ecx=Machine.ARENA + 0x110000)        # the savers' copy out of it
            self.assertEqual(bytes(m.uc.mem_read(Machine.ARENA + 0x110000, SIZE)), stored)

    def old_profile(self, difficulty=1, custom=None):
        """The new build with a block loaded that an older build saved."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        stored = bytearray(self.block(self.boot(self.retail)))
        struct.pack_into("<I", stored, sd.DIFFICULTY - BLOCK, difficulty)
        if custom:
            struct.pack_into("<18f", stored, sd.CUSTOM_ARRAY - BLOCK, *custom)
        m = self.boot(self.patched)
        m.uc.mem_write(Machine.ARENA + 0x100000, bytes(stored))
        m.call(0xE2E20, ecx=Machine.ARENA + 0x100000)
        self.assertEqual(self.block(m), bytes(stored))           # loading alone changes nothing
        return m

    def test_old_profile_untouched_custom_becomes_ours_when_picked(self):
        for right in (0x125F30, 0x148D00, 0x2C2AA0):              # options, pause and franchise menus
            m = self.old_profile()
            for expected in (2, 3):
                m.call(right)
                block = self.block(m)
                self.assertEqual(word(block, sd.DIFFICULTY), expected)
                self.assertEqual(floats(block, sd.CUSTOM_ARRAY, 18), [0.5] * 18)
            m.call(right)
            self.check_ours(self.block(m))
            self.assertEqual(floats(self.block(m), INJURY, 3), [0.5] * 3)

    def test_old_profile_with_any_moved_slider_keeps_its_own(self):
        for i in range(18):
            own = [0.5] * 18
            own[i] = 0.525                                       # the smallest step a slider row makes
            m = self.old_profile(custom=own)
            for _ in range(3):
                m.call(0x125F30)
            block = self.block(m)
            self.assertEqual(word(block, sd.DIFFICULTY), 4)
            self.assertEqual(floats(block, sd.CUSTOM_ARRAY, 18), own)
            self.assertEqual(floats(block, CPU) + floats(block, HUMAN), own)

    def test_sliders_put_back_to_50_by_hand_stay_there(self):
        for payload in (self.retail, self.patched):
            m = self.boot(payload)
            for va in range(HUMAN, HUMAN + 72, 4):
                m.uc.mem_write(va, struct.pack("<f", 0.5))
            m.uc.mem_write(0xA903B8, struct.pack("<I", 1))       # what a slider row has set while the player moves it
            m.call(0xE3DC0)
            block = self.block(m)
            self.assertEqual(word(block, sd.DIFFICULTY), 4)
            self.assertEqual(floats(block, sd.CUSTOM_ARRAY, 18), [0.5] * 18)
            self.assertEqual(floats(block, HUMAN, 18), [0.5] * 18)

    def test_picking_custom_keeps_the_registers_the_caller_uses(self):
        for custom in (None, [0.3] * 18):
            m = self.old_profile(difficulty=4, custom=custom)
            m.uc.mem_write(0xA903B8, struct.pack("<I", 1))
            m.call(0xE3740)
            self.assertEqual(m.get(0xA903B8), 1)                 # the branch restores it from EDI

    def test_new_franchise_starts_on_ours(self):
        m = self.boot(self.patched)
        m.configure_fresh_franchise(seed=2501, quarter_minutes=12)
        self.check_ours(self.block(m))


if __name__ == "__main__":
    unittest.main()
