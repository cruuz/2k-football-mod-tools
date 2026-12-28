"""b81: thicker necks for heavy players (nfl2k5_heavy_neck): values, bytes and build wiring."""
import os
from pathlib import Path
import struct
import unittest
from unittest import mock

from mod_editor.core import mod_build, nfl2k5_build_settings as settings, nfl2k5_heavy_neck as neck
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

XBE = os.environ.get("NFL2K5_RETAIL_XBE", "")


class ValueTests(unittest.TestCase):
    def test_one_even_line_for_both_heavier_types(self):
        for pounds in range(200, 406):
            a, b = neck.neck_scale(2, pounds), neck.neck_scale(3, pounds)
            self.assertAlmostEqual(a, b, places=6)
            self.assertAlmostEqual(a, 1.10 + 0.0016 * (pounds - 240), places=6)

    def test_never_thinner_than_retail_from_240_pounds(self):
        for body in (2, 3):
            for pounds in range(240, 406):
                self.assertGreaterEqual(neck.neck_scale(body, pounds) + 1e-9,
                                        neck.neck_scale(body, pounds, neck.RETAIL), (body, pounds))

    def test_below_the_ring_under_the_jaw(self):
        self.assertLess(neck.neck_scale(3, 405), 1.38)

    def test_build_option(self):
        self.assertIs(mod_build.BuildPlan(Path("s"), Path("t")).heavy_neck, False)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["heavy_neck"], name in ("softdrink_advanced", "softdrink_experimental"), name)
        self.assertIs(mod_build.availability()["heavy_neck"], True)
        self.assertTrue(mod_build.BuildPlan(Path("s"), Path("t"), heavy_neck=True).wants_xbe_patch())
        self.assertIn("heavy_neck", settings.FEATURE_KEYS)


@unittest.skipUnless(XBE and Path(XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class ByteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = Path(XBE).read_bytes()
        cls.patched, cls.receipt = neck.apply(cls.retail)

    def test_apply_replay_and_restore(self):
        self.assertEqual(neck.status(self.retail), "retail")
        self.assertEqual(neck.status(self.patched), "applied")
        again, receipt = neck.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertTrue(receipt["already_applied"])
        self.assertEqual(neck.restore(self.patched)[0], self.retail)
        self.assertEqual(neck.restore(self.retail)[0], self.retail)

    def test_only_the_neck_of_the_two_heavier_types_changes(self):
        old, new = XbeImage(self.retail), XbeImage(self.patched)
        size = 4 * neck.STRIDE
        a = struct.unpack(f"<{size // 4}f", old.read(neck.TABLE, size))
        b = struct.unpack(f"<{size // 4}f", new.read(neck.TABLE, size))
        changed = {neck.TABLE + 4 * i for i, (x, y) in enumerate(zip(a, b)) if x != y}
        self.assertEqual(changed, {0x4EF21C, 0x4EF2E8, 0x4EF2EC})
        table = set(range(old.offset(neck.TABLE, 4), old.offset(neck.TABLE, 4) + size))
        outside = [i for i, (x, y) in enumerate(zip(self.retail, self.patched)) if x != y and i not in table]
        self.assertTrue(outside)
        self.assertLessEqual(outside[-1] - outside[0], 19)           # the section's own digest

    def test_foreign_refuses(self):
        foreign = bytearray(self.retail)
        at = XbeImage(self.retail).offset(neck.site(3), 4)
        foreign[at:at + 4] = struct.pack("<f", 1.3)
        self.assertEqual(neck.status(bytes(foreign)), "foreign")
        for write in (neck.apply, neck.restore):
            with self.assertRaises(neck.HeavyNeckError):
                write(bytes(foreign))

    def test_build_step_applies_and_off_restores(self):
        disc = {"xbe": self.retail}
        with mock.patch.object(mod_build, "_xbe_bytes", lambda path: disc["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda path, data: disc.update(xbe=data)):
            for on, before, wanted in ((False, {}, None), (True, {}, "applied"), (False, {}, "retail"),
                                       # an ordinary build's result starts as the inspection of the disc, this state included
                                       (True, {"heavy_neck": "retail"}, "applied"), (False, {"heavy_neck": "applied"}, "retail")):
                receipt = {"steps": [], "result": dict(before)}
                mod_build._apply_heavy_neck(mod_build.BuildPlan(Path("s"), Path("t"), heavy_neck=on), Path("t"), receipt,
                                            lambda *a: None)
                self.assertEqual(receipt["result"].get("heavy_neck"), wanted)
        self.assertEqual(disc["xbe"], self.retail)


if __name__ == "__main__":
    unittest.main()
