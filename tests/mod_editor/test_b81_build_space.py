"""b81: the space check before a full build asks for what such a build really takes, on the drive that is used."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
from mod_editor.core import mod_build
from dataclasses import fields

DATA = json.loads((ROOT / "data/nfl2k5_build_space.json").read_text(encoding="utf-8"))
RETAIL_SIZE = 6_300_499_968


class BuildSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = tempfile.TemporaryDirectory()
        cls.addClassCleanup(made.cleanup)
        cls.big = Path(made.name) / "retail.iso"
        with cls.big.open("wb") as stream:
            stream.truncate(RETAIL_SIZE)      # sparse: takes no room, but Windows writes all of it, so it is made once
        cls.as_made = (RETAIL_SIZE, cls.big.stat().st_mtime_ns)

    def shared_disc_is_untouched(self):
        now = self.big.stat()
        self.assertEqual((now.st_size, now.st_mtime_ns), self.as_made, "a case wrote into the shared disc")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "retail.iso"
        try:
            os.link(self.big, self.source)
        except (OSError, NotImplementedError):        # no hard links here: every case gets its own file, as before
            with self.source.open("wb") as stream:
                stream.truncate(RETAIL_SIZE)
        self.addCleanup(self.shared_disc_is_untouched)
        self.target = Path(self.temp.name) / "out.iso"
        patcher = mock.patch.object(mod_build.tt, "is_disc_image", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def plan(self, **options):
        return mod_build.BuildPlan(str(self.source), str(self.target), **options)

    def problem(self, free, plan):
        with mock.patch.object(mod_build.platform_compat, "available_bytes", return_value=free):
            return mod_build.output_space_problem(self.source, self.target, plan=plan)

    def test_every_measured_option_is_a_build_option(self):
        self.assertLessEqual(set(DATA["growth_mb"]) | set(DATA["after_intro_mb"]), {f.name for f in fields(mod_build.BuildPlan)})

    def test_a_full_build_asks_for_the_measured_need_with_its_reserve(self):
        full = self.plan(**{name: True for name in DATA["growth_mb"]})
        need = mod_build.measured_build_space(full, RETAIL_SIZE)["folder"]
        self.assertEqual(need, (RETAIL_SIZE + sum(DATA["growth_mb"].values()) * 10**6 + DATA["finished_mb"] * 10**6) * 115 // 100)
        self.assertGreater(need, 25 * 10**9)
        self.assertEqual(self.problem(need, full), "")
        text = self.problem(need - 1024**3, full)
        self.assertIn(str(self.target.parent), text)
        self.assertIn(f"this build needs about {need / 1024**3:.1f} GiB", text)
        self.assertIn("Free another 1.0 GiB or choose a folder on a drive with more space. Nothing was written.", text)

    def test_a_build_with_the_intro_asks_for_its_larger_second_half(self):
        # the rehearsal of 12/23: 20.82 GB of working copy with the finished 7.16 GB beside it; the check had asked for 27.7
        names = set(DATA["growth_mb"]) | set(DATA["after_intro_mb"])
        full = self.plan(custom_intro="intro.mov", **{name: True for name in names})
        need = mod_build.measured_build_space(full, RETAIL_SIZE)["folder"]
        self.assertGreater(need, (20_818_814_976 + 7_156_727_808) * 112 // 100)
        self.assertLess(need, 36 * 10**9)      # 35.2 with the menus of b82 and their film
        self.assertIn("about 35 GB", (ROOT / "docs/START_HERE.md").read_text(encoding="utf-8"))
        # the private cache of a whole build, measured on the rehearsal of 2026-12-23: 6,017 + 3,870 + 381 + 265 MB
        for name in ("docs/START_HERE.md", "docs/mod_editor/2k5_mod_studio_faq.md"):
            self.assertIn("about 11 GB", (ROOT / name).read_text(encoding="utf-8"), name)
        self.assertAlmostEqual(need / 10**9, 35, delta=0.6)
        # the first half counts when the second is small
        first = mod_build.measured_build_space(self.plan(custom_intro="intro.mov", classic_teams=True), RETAIL_SIZE)["folder"]
        self.assertEqual(first, (RETAIL_SIZE + (DATA["growth_mb"]["classic_teams"] + DATA["compacted_mb"]) * 10**6) * 115 // 100)

    def test_the_confirmation_does_not_promise_minutes_for_a_long_build(self):
        self.assertFalse(mod_build.rewrites_archives(self.plan(throw=True)))
        self.assertFalse(mod_build.rewrites_archives(mod_build.apply_preset(self.plan(), "softdrink_basic")))
        self.assertTrue(mod_build.rewrites_archives(mod_build.apply_preset(self.plan(), "softdrink_experimental")))
        text = (ROOT / "mod_editor/gui/build_panel_qt.py").read_text(encoding="utf-8")
        self.assertIn('(LONG_BUILD if mod_build.rewrites_archives(plan) else "Takes a few minutes. ")', text)

    def test_a_small_build_keeps_the_small_check(self):
        plain = self.plan()
        self.assertIsNone(mod_build.measured_build_space(plain, RETAIL_SIZE))
        self.assertEqual(self.problem(RETAIL_SIZE + mod_build.STAGE_SPACE_MARGIN, plain), "")
        one = mod_build.measured_build_space(self.plan(hair_styles=True), RETAIL_SIZE)["folder"]
        self.assertLess(one, 16 * 10**9)
        self.assertIsNone(mod_build.measured_build_space(self.plan(hair_styles=True), 100 * 1024**2))

    def test_the_drive_for_temporary_files_is_checked_when_it_is_another_one(self):
        folder, need = Path(tempfile.gettempdir()), 3 * 1024**3
        real = os.stat
        with mock.patch.object(mod_build.platform_compat, "available_bytes", return_value=1024**3):
            with mock.patch.object(mod_build.os, "stat", side_effect=lambda p, *a, **k: SimpleNamespace(st_dev=1)):
                self.assertEqual(mod_build.temp_space_problem(self.target, need), "")
            with mock.patch.object(mod_build.os, "stat",
                                   side_effect=lambda p, *a, **k: SimpleNamespace(st_dev=1 if Path(p) == folder else 2)):
                text = mod_build.temp_space_problem(self.target, need)
        self.assertIs(os.stat, real)
        self.assertIn(str(folder), text)
        self.assertIn("Free another 2.0 GiB on that drive. Nothing was written.", text)

    def test_the_copy_of_an_interrupted_build_is_named(self):
        # a crash or a power cut leaves the hidden private folder behind, and only its space was missed
        left = Path(self.temp.name) / ".studio-build-abcdefgh"
        left.mkdir()
        with (left / "out.iso").open("wb") as stream:
            stream.truncate(3 * 1024**3)
        for plan in (self.plan(), self.plan(hair_styles=True)):
            self.assertIn("interrupted build: .studio-build-abcdefgh (3.0 GiB). If no other build is running, you can delete it.",
                          self.problem(1024**3, plan))
            self.assertEqual(self.problem(100 * 1024**3, plan), "")

    def test_the_build_stops_before_it_writes_anything(self):
        with mock.patch.object(mod_build.platform_compat, "available_bytes", return_value=10 * 1024**3), \
                mock.patch.object(mod_build, "validate_plan", return_value=[]), \
                mock.patch.object(mod_build, "require_build_source"):
            with self.assertRaisesRegex(ValueError, "this build needs about"):
                mod_build.build(self.plan(classic_teams=True, rookie_faces=True))
        self.assertEqual([p.name for p in Path(self.temp.name).iterdir()], ["retail.iso"])

    def test_a_missing_folder_is_named_as_missing(self):
        missing = Path(self.temp.name) / "not there" / "out.iso"
        text = mod_build.output_space_problem(self.source, missing, plan=self.plan())
        self.assertIn("The output folder does not exist", text)
        self.assertNotIn("Errno", text)
        self.assertFalse(missing.parent.exists())

    def test_a_folder_chosen_as_the_new_disc_is_told_plainly(self):
        from mod_editor.core import image_use
        from mod_editor.core.errors import ValidationError
        folder = Path(self.temp.name) / "games"
        folder.mkdir()
        for overwrite in (False, True):
            with self.assertRaisesRegex(ValidationError, "This is a folder, not a file name"):
                image_use.check_image_destination(folder, overwrite=overwrite)
        self.assertEqual(list(folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
