"""The Build page blocks, before Make my disc, every plan mod_build.validate_plan refuses (review, 12/10), offscreen.

Measured on the real page: Jersey choice over 2026 team names, the 64 MB save messages at 128 MB, and Experimental ->
"Use the recommended LITE set" -> 128 MB (Simulated injuries on Realistic without Simulated season realism) all showed
no blocker and were refused after the confirmation. Failing first at d916e8a11: blocker "" for each.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests" / "mod_editor", ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402


class PageBlocksPlanRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "retail.iso"
        self.source.write_bytes(b"\0" * 4096)

    def page(self) -> BuildPanel:
        panel = BuildPanel()
        self.addCleanup(lambda: (panel.deleteLater(), self.app.processEvents()))
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail")
        panel.apply_state(state)
        panel.target_field.setText(str(Path(self.tmp.name) / "out.iso"))
        return panel

    def assert_page_agrees(self, panel):
        problems = mod_build.validate_plan(panel._plan_for_build())
        blocker = panel.blocker()
        if problems:
            self.assertTrue(blocker, f"validate_plan refuses {problems[0]!r} but the page shows no blocker")
        return problems, blocker

    def test_jersey_choice_over_2026_team_names_is_blocked_on_the_page(self):
        panel = self.page()
        panel.team_names_2026_check.setChecked(True)
        panel.uniform_choice_check.setChecked(True)
        panel._refresh()
        problems, blocker = self.assert_page_agrees(panel)
        self.assertTrue(problems)
        self.assertEqual(blocker, problems[0])
        self.assertIn("2026 team names", blocker)

    def test_a_preset_after_the_pack_clears_its_on_demand_career_home(self):
        # Customize SOFTDRINK, then a preset: MyCareer went off, On-demand Career Home stayed on and blocked the build
        panel = self.page()
        for name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
            panel._boxes()["my_career"].setChecked(True)
            panel._boxes()["module_loader"].setChecked(True)
            panel.apply_preset(name)
            self.assertFalse(panel._plan_for_build().module_loader, name)
            self.assertNotIn("Career Home", panel.blocker(), name)

    def test_the_64mb_save_messages_box_is_off_and_greyed_at_128(self):
        panel = self.page()
        box = panel._boxes()["edition_save_notes"]
        panel.set_console_memory(64)
        self.assertTrue(box.isEnabled())
        box.setChecked(True)
        self.assertTrue(panel.plan().edition_save_notes)
        panel.set_console_memory(128)
        self.assertFalse(box.isEnabled())
        box.setChecked(True)           # even if something ticks it, the plan and the rule refuse it
        panel._refresh()
        self.assertFalse(box.isChecked())
        self.assertFalse(panel.plan().edition_save_notes)
        panel.set_console_memory(64)
        self.assertTrue(box.isEnabled())

    def test_the_rule_itself_refuses_the_notes_in_a_128mb_plan(self):
        panel = self.page()
        plan = panel._plan_for_build()
        plan.edition_save_notes = True
        self.assertIn("is for the 64 MB edition", mod_build.validate_plan(plan)[0])

    def test_experimental_64mb_set_and_back_to_128_is_a_valid_plan(self):
        panel = self.page()
        panel.apply_preset("softdrink_experimental")
        mode = panel.qb_injury_mode
        realistic = mode.findData("realistic")
        if realistic >= 0 and mode.isEnabled():
            mode.setCurrentIndex(realistic)
        panel.apply_recommended_64()
        panel.set_console_memory(128)
        panel._refresh()
        plan = panel._plan_for_build()
        self.assertEqual(mod_build.validate_plan(plan), [])
        if plan.sim_qb_injuries in ("realistic", "custom"):
            self.assertTrue(plan.sim_realism and plan.k128_memory)
        if plan.gadget_play:
            self.assertTrue(plan.depth_chart_rows)
        self.assert_page_agrees(panel)


    def test_a_custom_intro_disc_says_why_trim_is_unavailable(self):
        # project rule 12/10: the release disc carries the intro montage; Trim read "Not recognized" there
        panel = BuildPanel()
        self.addCleanup(lambda: (panel.deleteLater(), self.app.processEvents()))
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail",
                     custom_intro="custom", trim_intro_videos="foreign")
        panel.apply_state(state)
        badge = panel._badges["trim_intro_videos"].text()
        self.assertIn("Custom intro video installed", badge)
        self.assertNotIn("Not recognized", badge)
        self.assertFalse(panel.trim_intro_videos_check.isEnabled())

    def test_build_time_requirements_are_said_on_the_boxes(self):
        panel = self.page()
        for key, note in BuildPanel.BUILD_TIME_REQUIREMENTS.items():
            self.assertIn(note, panel._detail_labels[key].text())

    def test_the_coaching_carousel_on_a_retail_roster_is_blocked_on_the_page(self):
        panel = self.page()            # every state "retail": the roster is the retail one
        box = panel._boxes()["coach_carousel"]
        if not box.isEnabled():
            self.skipTest("the coaching carousel is not offered in this installation")
        box.setChecked(True)
        panel._refresh()
        self.assertEqual(panel.blocker(), BuildPanel.COACH_CAROUSEL_RETAIL_ROSTER)

if __name__ == "__main__":
    unittest.main()
