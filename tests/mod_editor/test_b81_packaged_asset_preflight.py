"""A build whose steps need a packaged file this installation lacks is refused in its first checks, in seconds
(coordinator, 12/10: a Setup without data/nfl2k5_scorebug_assets/logos/jax.png let every SOFTDRINK build die 20-30
minutes in with "missing Jaguars 2013+ logo: jax.png"). validate_plan (and so the Build page) names the file and says to
reinstall. Failing first at d916e8a11: validate_plan returned [] with the file gone.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import mod_build  # noqa: E402


class PackagedAssetPreflight(unittest.TestCase):
    def test_every_declared_asset_exists_in_this_tree(self):
        for _fields, _what, paths in mod_build.PACKAGED_STEP_ASSETS:
            for relative in paths:
                self.assertTrue((ROOT / relative).is_file(), relative)

    def test_a_missing_asset_is_refused_before_anything_is_written(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            for _fields, _what, paths in mod_build.PACKAGED_STEP_ASSETS:
                for relative in paths:
                    (app / relative).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / relative, app / relative)
            missing = "data/nfl2k5_scorebug_assets/logos/jax.png"
            plan = replace(mod_build.BuildPlan(str(app / "in.iso"), str(app / "out.iso")), season_2026=True)
            with mock.patch.object(mod_build, "ROOT", app):
                self.assertEqual(mod_build.missing_packaged_asset(plan), "")
                (app / missing).unlink()                      # an installation without the logo
                started = time.process_time()             # CPU seconds: a loaded battery worker stretches wall time
                problems = mod_build.validate_plan(plan)
                elapsed = time.process_time() - started
                self.assertEqual(len(problems), 1)
                self.assertIn(missing, problems[0])
                self.assertIn("Reinstall", problems[0])
                self.assertLess(elapsed, 30)
                self.assertEqual(mod_build.missing_packaged_asset(replace(plan, season_2026=False)), "")
                with self.assertRaises(ValueError) as caught:  # the engine's first check, before any copy
                    mod_build.build(plan)
                self.assertIn(missing, str(caught.exception))
            self.assertFalse((app / "out.iso").exists())


    def test_the_install_manifest_check_names_any_missing_shipped_file(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            for relative in ("data/a.json", "reports/assets/b.json", "data/nfl2k5_scorebug_assets/logos/jax.png"):
                (app / relative).parent.mkdir(parents=True, exist_ok=True)
                (app / relative).write_bytes(b"x")
            (app / mod_build.INSTALL_MANIFEST).write_text(
                "# shipped files\ndata/a.json\nreports/assets/b.json\n\ndata/nfl2k5_scorebug_assets/logos/jax.png\n",
                encoding="utf-8")
            plan = mod_build.BuildPlan(str(app / "in.iso"), str(app / "out.iso"))     # no step needs them
            with mock.patch.object(mod_build, "ROOT", app):
                self.assertEqual(mod_build.missing_packaged_asset(plan, fresh=True), "")
                (app / "reports/assets/b.json").unlink()
                (app / "data/nfl2k5_scorebug_assets/logos/jax.png").unlink()
                started = time.process_time()             # CPU seconds (see above)
                problem = mod_build.validate_plan(plan, fresh_install_check=True)[0]
                self.assertLess(time.process_time() - started, 5)
                self.assertIn("missing reports/assets/b.json (1 more files are missing too)", problem)
                (app / "reports/assets/b.json").write_bytes(b"x")
                named = mod_build.missing_packaged_asset(plan, fresh=True)
                self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png, which the 2026 season's Jaguars", named)

    def test_no_manifest_no_generic_check(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(mod_build, "ROOT", Path(folder)):
                self.assertEqual(mod_build._missing_installed_files(fresh=True), [])

    def test_only_files_a_build_reads_are_checked_and_the_season_options_count(self):
        # Gemini review 12/10: the allowlist ships tests and docs too; their absence must not refuse a build. season_cap
        # and calendar_engine turn the 2026 season (and its Jaguars logo step) on inside _build.
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            (app / mod_build.INSTALL_MANIFEST).write_text(
                "README.md\ndocs/guide.md\ntests/mod_editor/test_x.py\nreports/notes.md\n", encoding="utf-8")
            plan = mod_build.BuildPlan(str(app / "in.iso"), str(app / "out.iso"))
            with mock.patch.object(mod_build, "ROOT", app):
                self.assertEqual(mod_build.missing_packaged_asset(plan, fresh=True), "")
                for field in ("season_cap", "calendar_engine"):
                    problem = mod_build.missing_packaged_asset(replace(plan, **{field: True}), fresh=True)
                    self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png", problem, field)

    def test_an_unreadable_manifest_is_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            (app / mod_build.INSTALL_MANIFEST).mkdir()          # exists, cannot be read as text
            with mock.patch.object(mod_build, "ROOT", app):
                self.assertEqual(mod_build._missing_installed_files(fresh=True), [])

if __name__ == "__main__":
    unittest.main()
