"""A chosen part whose own shipped files are missing or changed is named before a build writes anything.

12/23: the list of sizes and checksums of the full-size Highmark Stadium had never been made. The list of shipped files did
not name it either, so its check said nothing, and the release build stopped 84 minutes later, at that step.
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from dataclasses import fields, replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import mod_build, nfl2k5_stadium_room as room  # noqa: E402

SOURCE = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")


def plan(**choices):
    return replace(mod_build.BuildPlan("in.iso", "out.iso"), **choices)


def everything():
    names = {f.name for f in fields(mod_build.BuildPlan)}
    wanted = ("season_2026 modern_highmark modern_surfaces modern_fans modern_coaches modern_officials modern_goalposts kick_meter_2026 "
              "hair_styles guardian_caps_2026 super_bowl_patches title_shield_2026 start_screen_2028 stadium_sounds stadium_sound_songs").split()
    assert set(wanted) <= names, set(wanted) - names
    return plan(**{name: True for name in wanted})


class ShippedStepPreflight(unittest.TestCase):
    def test_every_question_says_yes_in_this_tree(self):
        self.assertEqual(mod_build.unready_shipped_steps(everything()), [])
        self.assertTrue(all(chosen(everything()) for chosen, _what, _ready in mod_build._SHIPPED_STEP_QUESTIONS))

    def test_the_missing_highmark_list_stops_the_build_before_the_first_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.iso"
            chosen = replace(plan(modern_highmark=True), source=str(Path(folder) / "in.iso"), target=str(target))
            with mock.patch.object(room, "pins", return_value={}), mock.patch.object(room, "switched_off", return_value=False):
                with self.assertRaises(ValueError) as caught:
                    mod_build.build(chosen)
                self.assertIn("The full-size Highmark Stadium", str(caught.exception))
                self.assertIn("Nothing was written", str(caught.exception))
                self.assertFalse(target.exists())
                self.assertEqual(mod_build.unready_shipped_steps(plan()), [])           # not chosen: not asked

    def test_a_stadium_switched_off_on_purpose_is_no_missing_file(self):
        with mock.patch.object(room, "pins", return_value={}), mock.patch.object(room, "switched_off", return_value=True):
            self.assertEqual(mod_build.unready_shipped_steps(plan(modern_highmark=True)), [])

    def test_every_question_can_say_no_and_an_error_counts_as_no(self):
        chosen = everything()
        for at, (_wanted, what, _ready) in enumerate(mod_build._SHIPPED_STEP_QUESTIONS):
            for answer in (mock.Mock(return_value=False), mock.Mock(side_effect=OSError("unreadable"))):
                rows = list(mod_build._SHIPPED_STEP_QUESTIONS)
                rows[at] = (rows[at][0], what, answer)
                with mock.patch.object(mod_build, "_SHIPPED_STEP_QUESTIONS", tuple(rows)):
                    self.assertEqual(mod_build.unready_shipped_steps(chosen), [what])

    def test_every_step_that_can_report_missing_files_later_is_asked_first(self):
        later = set(re.findall(r'_shipped_step_missing\(receipt, progress, "([^"]+)"', SOURCE))
        self.assertGreaterEqual(len(later), 6)
        self.assertLessEqual(later, {what for _chosen, what, _ready in mod_build._SHIPPED_STEP_QUESTIONS})

    def test_every_part_the_build_names_can_be_loaded(self):
        """Many steps end without a word when their module does not load."""
        named = set(re.findall(r'_core_module\(\s*"(\w+)"', SOURCE))
        self.assertGreater(len(named), 200)
        self.assertEqual([name for name in sorted(named) if mod_build._core_module(name) is None], [])

    def test_the_page_is_not_slowed_down(self):
        with mock.patch.object(mod_build, "unready_shipped_steps", side_effect=AssertionError("asked by the page")):
            mod_build.validate_plan(plan(modern_highmark=True))


if __name__ == "__main__":
    unittest.main()
