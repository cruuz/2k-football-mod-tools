"""The checks before the build say what they are doing and stop on Cancel between checks (coordinator, 12/10).

Reviewer 1 measured 7 to 35 minutes of first checks on the v0.10 recipe with no progress line, and Cancel only took effect
at the first line after them. _build now says "Checks before the build (n of 14): <group>" before each group; the Studio's
progress sink raises BuildCancelled on Cancel, so a Cancel stops at the next group. What is checked is unchanged.
Failing first at d916e8a11: no "Checks before the build" line at all.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core.nfl2k5_project_fit import BuildCancelled  # noqa: E402


class PreflightProgressAndCancel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_mod_build_performance import synthetic_disc
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.source = Path(cls.folder.name) / "in.iso"
        synthetic_disc(cls.source)

    def plan(self):
        return replace(mod_build.BuildPlan(str(self.source), str(Path(self.folder.name) / "out.iso")), catch_slider=True)

    def test_each_group_of_checks_says_so(self):
        said = []
        try:
            mod_build._build(self.plan(), lambda message, done, total: said.append((message, done, total)),
                             _preflight_only=True)
        except ValueError:
            pass        # a synthetic disc may be refused by a later check; the lines before it are what matter
        ticks = [row for row in said if row[0].startswith("Checks before the build (")]
        self.assertGreaterEqual(len(ticks), 2)
        self.assertEqual([done for _m, done, _t in ticks], list(range(1, len(ticks) + 1)))
        self.assertTrue(all(total == 14 for _m, _d, total in ticks))

    def test_cancel_stops_at_the_next_group(self):
        said = []

        def progress(message, done, total):
            said.append(message)
            if message.startswith("Checks before the build (2 of 14)"):
                raise BuildCancelled("cancelled by the user")
        with self.assertRaises(BuildCancelled):
            mod_build._build(self.plan(), progress, _preflight_only=True)
        self.assertFalse(any(m.startswith("Checks before the build (3 of 14)") for m in said))
        self.assertFalse((Path(self.folder.name) / "out.iso").exists())


if __name__ == "__main__":
    unittest.main()
