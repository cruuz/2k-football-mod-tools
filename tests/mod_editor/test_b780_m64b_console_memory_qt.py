"""b780-m64b: the Build tab's console memory target, offscreen.

"Full (128 MB, recommended: xemu set to 128 MB)" is the default; "LITE (64 MB: xbased, original Xbox, Android)" turns off and
greys out every option that needs 128 MB or the real Xbox kernel (with a plain reason), shows what each remaining option
costs from the memory model, says whether the selection is predicted to fit, applies the recommended 64 MB set, and
refuses a selection that will not fit. Back at 128 MB the page, its plan and its recipe are exactly what they were.
"""
from __future__ import annotations

import json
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
from mod_editor.core import nfl2k5_console_memory as cm  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402
from test_b780_m64b_console_memory import fake_model, grown_roster_edits, with_model, without_model  # noqa: E402

FORCED = ("k128_memory", "k128_roster_heap", "k128_early", "guardian_overlay", "reserves_16", "created_teams_extra")


class _Page(unittest.TestCase):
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

    def softdrink(self, panel: BuildPanel) -> None:
        """The SOFTDRINK 2K28 recipe's base (Experimental) plus every option that needs 128 MB (its recipe has K128 and
        the roster heap on; the others are ticked here so each lock is seen)."""
        panel.apply_preset("softdrink_experimental")
        for key in FORCED:
            getattr(panel, key + "_check").setChecked(True)


class Selector(_Page):
    def test_switching_back_to_standard_clears_the_compact_save_warning(self):
        panel = self.page()
        for via_widget in (False, True):
            with self.subTest(via_widget=via_widget):
                panel.set_console_memory(64)
                panel._boxes()["edition_save_notes"].setChecked(True)
                self.assertTrue(panel.plan().edition_save_notes)
                if via_widget:
                    panel.console_memory_combo.setCurrentIndex(panel.console_memory_combo.findData(128))
                else:
                    panel.set_console_memory(128)
                self.assertEqual(panel.plan().console_memory, 128)
                self.assertFalse(panel.plan().edition_save_notes)

    def test_a_preset_pressed_in_lite_builds_without_a_greyed_out_requirement_and_comes_back_whole(self):
        # 12/23: Advanced and Experimental in LITE stopped at "song openings requires: Real stadium sounds" (greyed out)
        for name in mod_build.PRESETS:
            with self.subTest(preset=name), without_model():
                panel = self.page()
                panel.apply_preset(name)
                full = {key for key, box in panel._boxes().items() if box.isChecked()}
                panel.set_console_memory(64)
                self.assertNotIn("requires", panel.blocker())
                panel.apply_preset(name)
                self.assertNotIn("requires", panel.blocker())
                want = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
                for key in ("stadium_sound_songs", "name_small_c", "modern_officials", "majestic13", "modern_injured_reserve"):
                    self.assertEqual(getattr(panel.plan(), key), getattr(want, key), key)
                    self.assertFalse(getattr(want, key), key)
                panel.set_console_memory(128)
                if name == "softdrink_experimental":
                    # b82: at 128 MB this preset has simulated injuries, which check the 2026 franchise economy they need;
                    # pressed in LITE it has none, and none come back by themselves
                    self.assertNotIn(panel.qb_injury_mode.currentData(), ("realistic", "custom"))
                    full = full - {"franchise_economy"}
                self.assertEqual({key for key, box in panel._boxes().items() if box.isChecked()}, full)

    def test_the_selector_offers_both_targets_and_defaults_to_128(self):
        with without_model():
            panel = self.page()
            combo = panel.console_memory_combo
            self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                             ["Full (128 MB, recommended: xemu set to 128 MB)", "LITE (64 MB: xbased, original Xbox, Android)"])
            self.assertEqual([combo.itemData(i) for i in range(combo.count())], [128, 64])
            self.assertEqual(panel.console_memory(), 128)
            self.assertEqual(panel.plan().console_memory, 128)
            self.assertNotIn("console_memory", panel.plan().to_recipe())
            self.assertEqual(panel.console_memory_caption.text(), "Console memory")
            self.assertEqual(combo.accessibleName(), "Console memory")
            self.assertIn(cm.STATUS_64, combo.toolTip())
            self.assertEqual(panel.console_memory_note.text(), cm.NOTE_128)
            self.assertFalse(panel.memory_budget_label.isVisibleTo(panel))
            self.assertFalse(panel.memory_recommended_button.isVisibleTo(panel))

    def test_choosing_64_shows_the_experimental_note(self):
        with without_model():
            panel = self.page()
            panel.console_memory_combo.setCurrentIndex(panel.console_memory_combo.findData(64))
            self.assertEqual(panel.console_memory(), 64)
            self.assertEqual(panel.plan().console_memory, 64)
            self.assertEqual(panel.plan().to_recipe()["console_memory"], 64)
            self.assertEqual(panel.console_memory_note.text(), cm.NOTE_64)
            self.assertIn(cm.STATUS_64, panel.console_memory_note.text())
            self.assertIn("For the full experience use xemu at 128 MB", panel.console_memory_note.text())
            self.assertTrue(panel.memory_budget_label.isVisibleTo(panel))
            self.assertTrue(panel.memory_recommended_button.isVisibleTo(panel))
            self.assertEqual(panel.memory_recommended_button.text(), "Use the recommended LITE set")
            text = panel.confirmation_text(panel.plan())
            self.assertIn("Console memory: " + cm.LABELS[64], text)
            self.assertIn("LITE (64 MB", text)


class ForcedOff(_Page):
    def test_64_turns_off_and_greys_out_every_option_that_needs_128_with_the_reason(self):
        with without_model():
            panel = self.page()
            self.softdrink(panel)
            before = panel.plan()
            self.assertTrue(all(getattr(before, key) for key in FORCED))
            panel.set_console_memory(64)
            plan = panel.plan()
            for key in FORCED:
                box = getattr(panel, key + "_check")
                with self.subTest(option=key):
                    self.assertFalse(box.isChecked())
                    self.assertFalse(box.isEnabled())
                    self.assertFalse(getattr(plan, key))
                    self.assertTrue(panel._badges[key].text().startswith("Off at 64 MB: "), panel._badges[key].text())
                    self.assertIn("Off in LITE (64 MB)", box.toolTip())
                    self.assertIn("Choose Console memory Full (128 MB)", box.toolTip())
            self.assertEqual(panel._badges["k128_memory"].text(),
                             "Off at 64 MB: needs xemu at 128 MB and the real Xbox kernel")
            self.assertEqual(panel._badges["guardian_overlay"].text(), "Off at 64 MB: needs 128 MB")
            self.assertEqual(panel._badges["k128_roster_heap"].text(), "Off at 64 MB: needs the memory above 64 MB")
            self.assertEqual(mod_build.validate_plan(plan), [])
            # everything else the preset ticked is still ticked
            for key in ("throw", "catch_slider", "hair_styles", "modern_coaches", "scorebug"):
                self.assertTrue(getattr(plan, key), key)
            # a ticked option the target refuses cannot be ticked back while 64 MB is chosen
            panel.k128_memory_check.setChecked(True)
            self.assertFalse(panel.plan().k128_memory)

    def test_back_to_128_gives_every_option_back_exactly(self):
        with without_model():
            panel = self.page()
            self.softdrink(panel)
            plan = panel.plan()
            recipe = json.dumps(plan.to_recipe(), sort_keys=True, default=str)
            badges = {key: panel._badges[key].text() for key in FORCED}
            tips = {key: getattr(panel, key + "_check").toolTip() for key in FORCED}
            panel.set_console_memory(64)
            panel.set_console_memory(128)
            again = panel.plan()
            self.assertEqual(again.console_memory, 128)
            self.assertEqual(json.dumps(again.to_recipe(), sort_keys=True, default=str), recipe)
            for key in FORCED:
                box = getattr(panel, key + "_check")
                self.assertTrue(box.isEnabled(), key)
                self.assertTrue(box.isChecked(), key)
                self.assertEqual(panel._badges[key].text(), badges[key])
                self.assertEqual(box.toolTip(), tips[key])
            self.assertEqual(panel.console_memory_note.text(), cm.NOTE_128)

    def test_presets_at_64_name_the_reason_and_come_back_at_128(self):
        with without_model():
            panel = self.page()
            panel.set_console_memory(64)
            result = panel.apply_preset("softdrink_experimental")
            panel.guardian_overlay_check.setChecked(True)     # disabled at 64: stays off
            self.assertFalse(panel.plan().guardian_overlay)
            self.assertNotIn("guardian_overlay", result["applied"])

    def test_a_disc_that_already_has_k128_cannot_make_a_64_mb_build(self):
        with without_model():
            panel = self.page()
            state = {key: "retail" for key in panel._boxes()}
            state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail",
                         k128_memory="applied")
            panel.apply_state(state)
            panel.target_field.setText(str(Path(self.tmp.name) / "out.iso"))
            panel.throw_check.setChecked(True)
            panel.set_console_memory(64)
            self.assertTrue(panel.k128_memory_check.isChecked())     # it is on the disc; the page says so
            blocker = panel.blocker()
            self.assertIn("This disc already has 128 MB memory, which needs 128 MB", blocker)
            self.assertIn("unmodified game disc", blocker)
            self.assertFalse(panel.build_button.isEnabled())
            panel.set_console_memory(128)
            self.assertEqual(panel.blocker(), "")

    def test_a_disc_read_at_64_mb_keeps_each_disc_own_state(self):
        with without_model():
            panel = self.page()
            panel.set_console_memory(64)                       # retail disc: K128 locked, its box was enabled
            self.assertFalse(panel.k128_memory_check.isEnabled())
            state = {key: "retail" for key in panel._boxes()}
            state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail",
                         k128_memory="applied")
            panel.apply_state(state)                           # now a disc with K128 installed, still at 64 MB
            panel.set_console_memory(128)
            self.assertFalse(panel.k128_memory_check.isEnabled())   # installed: stays as the disc read set it
            self.assertTrue(panel.k128_memory_check.isChecked())


class RosterCapacity(_Page):
    def test_roster_edits_that_grow_the_roster_file_are_fitted_at_64_and_the_page_says_what_goes(self):
        with without_model():
            panel = self.page()
            grown = Path(self.tmp.name) / "softdrink-rosters.json"
            grown.write_text(json.dumps(grown_roster_edits(records=612)))
            panel.throw_check.setChecked(True)
            panel.position_pools_check.setChecked(True)   # a dated roster update needs the merged positions, 64 MB too
            panel.roster_edits_check.setChecked(True)
            panel.roster_edits_field.setText(str(grown))
            before = panel.blocker()                   # 128 MB: the page says what it said before this option
            self.assertFalse(panel.memory_roster_label.isVisibleTo(panel))
            panel.set_console_memory(64)
            self.assertEqual(panel.blocker(), "")      # kept: the build fits them to the original roster size
            self.assertTrue(panel.build_button.isEnabled())
            self.assertTrue(panel.memory_roster_label.isVisibleTo(panel))
            self.assertEqual(panel.memory_roster_label.text(), cm.ROSTER_FIT_NOTE)
            self.assertIn(cm.ROSTER_FIT_NOTE, panel.confirmation_text(panel.plan()))
            panel.set_console_memory(128)
            self.assertFalse(panel.memory_roster_label.isVisibleTo(panel))
            self.assertNotIn(cm.ROSTER_FIT_NOTE, panel.confirmation_text(panel.plan()))
            self.assertEqual(panel.blocker(), before)

    def test_roster_edits_the_fit_refuses_are_refused_by_name_at_64(self):
        with without_model():
            panel = self.page()
            document = grown_roster_edits(records=612)
            document["edits"].append({"index": 2620, "pool": "primary"})
            grown = Path(self.tmp.name) / "softdrink-rosters.json"
            grown.write_text(json.dumps(document))
            panel.throw_check.setChecked(True)
            panel.roster_edits_check.setChecked(True)
            panel.roster_edits_field.setText(str(grown))
            panel.set_console_memory(64)
            blocker = panel.blocker()
            self.assertIn("The 64 MB build cannot fit the roster edits softdrink-rosters.json", blocker)
            self.assertFalse(panel.build_button.isEnabled())
            self.assertTrue(panel.roster_edits_check.isEnabled())   # still the user's to untick or change
            self.assertFalse(panel.memory_roster_label.isVisibleTo(panel))
            panel.roster_edits_check.setChecked(False)
            self.assertEqual(panel.blocker(), "")


class Budget(_Page):
    def test_each_remaining_option_shows_its_memory_cost_at_64_only(self):
        model = fake_model(costs={"hair_styles": 150 * 1024, "modern_coaches": 600, "k128_memory": 4096})
        with with_model(model):
            panel = self.page()
            for key in ("hair_styles", "modern_coaches", "k128_memory"):
                getattr(panel, key + "_check").setChecked(True)
            self.assertEqual(panel._memory_cost_labels, {})
            panel.set_console_memory(64)
            self.assertTrue(panel.wait_for_memory_budget())
            hair = panel._memory_cost_labels["hair_styles"]
            self.assertTrue(hair.isVisibleTo(panel))
            self.assertEqual(hair.text(), "Memory at 64 MB: 150 KB (estimate)")
            self.assertEqual(panel._memory_cost_labels["modern_coaches"].text(), "Memory at 64 MB: under 1 KB (estimate)")
            self.assertNotIn("k128_memory", panel._memory_cost_labels)  # forced off: its reason, not a cost
            panel.set_console_memory(128)
            self.assertFalse(hair.isVisibleTo(panel))

    def test_budget_line_when_it_fits(self):
        with with_model(fake_model(fits=True, spare=412 * 1024)):
            panel = self.page()
            panel.throw_check.setChecked(True)
            panel.set_console_memory(64)
            # the model answers off the page thread: until then the line says so and Make my disc waits
            self.assertEqual(panel.memory_budget_label.text(), cm.CHECKING)
            self.assertEqual(panel.blocker(), cm.CHECKING)
            self.assertFalse(panel.build_button.isEnabled())
            self.assertTrue(panel.wait_for_memory_budget())
            self.assertEqual(panel.memory_budget_label.text(),
                             "Predicted to fit with 412 KB to spare at the hardest stadium, Lambeau Field (s10). This is "
                             "an estimate from the memory model, not a measurement on a console.")
            self.assertEqual(panel.blocker(), "")
            self.assertTrue(panel.build_button.isEnabled())

    def test_budget_line_and_refusal_when_it_does_not_fit(self):
        model = fake_model(fits=False, spare=0, over=300 * 1024,
                           suggestions=[("hair_styles", 200 * 1024), ("modern_coaches", 150 * 1024)])
        with with_model(model):
            panel = self.page()
            panel.hair_styles_check.setChecked(True)
            panel.modern_coaches_check.setChecked(True)
            panel.set_console_memory(64)
            self.assertTrue(panel.wait_for_memory_budget())
            line = panel.memory_budget_label.text()
            self.assertTrue(line.startswith("Will not fit: remove 300 KB (hardest stadium, Lambeau Field (s10)); for "
                                            "example turn off "), line)
            self.assertIn(panel.hair_styles_check.text() + " (200 KB)", line)
            self.assertIn(panel.modern_coaches_check.text() + " (150 KB)", line)
            blocker = panel.blocker()
            self.assertTrue(blocker.startswith("The 64 MB build will not fit: remove 300 KB"), blocker)
            self.assertIn(panel.hair_styles_check.text(), blocker)
            self.assertFalse(panel.build_button.isEnabled())
            self.assertEqual(panel.blocker_label.text(), blocker)
            # a changed selection is a new question: the old answer is never shown for it
            panel.throw_check.setChecked(True)
            self.assertEqual(panel.memory_budget_label.text(), cm.CHECKING)
            self.assertTrue(panel.wait_for_memory_budget())
            self.assertTrue(panel.memory_budget_label.text().startswith("Will not fit"))
            panel.set_console_memory(128)
            self.assertEqual(panel.blocker(), "")      # the 128 MB build never asks the 64 MB model
            self.assertFalse(panel.memory_budget_label.isVisibleTo(panel))

    def test_a_model_that_cannot_estimate_says_so_and_does_not_refuse(self):
        model = fake_model()
        model.predict = lambda plan, target_mb=64: 1 / 0
        with with_model(model):
            panel = self.page()
            panel.throw_check.setChecked(True)
            panel.set_console_memory(64)
            self.assertTrue(panel.wait_for_memory_budget())
            self.assertEqual(panel.memory_budget_label.text(), cm.NO_ESTIMATE)
            self.assertEqual(panel.blocker(), "")

    def test_no_model_says_so(self):
        with without_model():
            panel = self.page()
            panel.set_console_memory(64)
            self.assertIn("cannot predict whether this selection fits in 64 MB", panel.memory_budget_label.text())

    def test_the_recommended_set_applies_the_model_profile(self):
        model = fake_model(profile={"hair_styles": False, "modern_coaches": False, "throw": True, "my_career_home": False})
        with with_model(model):
            panel = self.page()
            self.softdrink(panel)
            self.assertTrue(panel.hair_styles_check.isChecked())
            result = panel.apply_recommended_64()
            plan = panel.plan()
            self.assertEqual(plan.console_memory, 64)
            self.assertFalse(plan.hair_styles)
            self.assertFalse(plan.modern_coaches)
            self.assertFalse(plan.my_career_home)
            self.assertTrue(plan.throw)
            for key in FORCED:
                self.assertFalse(getattr(plan, key), key)
            self.assertIn("hair_styles", result["off"])
            self.assertIn("Recommended 64 MB set applied: turned off", panel.memory_action_label.text())
            self.assertIn(panel.hair_styles_check.text(), panel.memory_action_label.text())
            # the set's own choices stay when going back to 128 MB; only what 64 MB forced off comes back
            panel.set_console_memory(128)
            self.assertFalse(panel.plan().hair_styles)
            for key in FORCED:
                self.assertTrue(getattr(panel.plan(), key), key)

    def test_the_recommended_set_without_a_model(self):
        with without_model():
            panel = self.page()
            panel.apply_recommended_64()
            self.assertEqual(panel.console_memory(), 64)
            self.assertIn("no recommendation in this build", panel.memory_action_label.text())


class WithTheModel(_Page):
    """The memory model this build carries (b780-m64a), unpatched: the page's line, refusal and recommended set."""

    def setUp(self):
        super().setUp()
        if cm.model() is None:
            self.skipTest("no memory model in this build")

    def test_experimental_is_refused_and_the_recommended_set_is_not(self):
        panel = self.page()
        panel.apply_preset("softdrink_experimental")
        panel.set_console_memory(64)
        self.assertTrue(panel.wait_for_memory_budget())
        self.assertTrue(panel.memory_budget_label.text().startswith("Will not fit: remove "),
                        panel.memory_budget_label.text())
        self.assertTrue(panel.blocker().startswith("The 64 MB build will not fit: remove "), panel.blocker())
        self.assertFalse(panel.build_button.isEnabled())
        self.assertTrue(any(label.isVisibleTo(panel) and label.text().startswith("Memory at 64 MB: ")
                            for label in panel._memory_cost_labels.values()))
        panel.apply_recommended_64()
        self.assertTrue(panel.wait_for_memory_budget())
        self.assertTrue(panel.memory_budget_label.text().startswith("Predicted to fit with "),
                        panel.memory_budget_label.text())
        self.assertEqual(panel.blocker(), "")
        self.assertTrue(panel.build_button.isEnabled())
        self.assertEqual(mod_build.validate_plan(panel.plan()), [])
        confirmation = panel.confirmation_text(panel.plan())
        self.assertIn("Console memory: LITE (64 MB", confirmation)
        prediction = panel._memory_budget_result[0]
        if cm.alternate_kit_shortfall(prediction):
            self.assertIn("if a game loops on the stadium shots, use the default uniforms", confirmation)
            self.assertIn("A player-picked alternate kit at ", panel.memory_budget_label.text())


    def test_customize_softdrink_for_64_mb_starts_from_the_recommended_set(self):
        panel = self.page()
        project = Path(self.tmp.name) / "league.json"
        project.write_text("{}")
        panel.load_softdrink_sources({"preset": "softdrink_experimental", "project": str(project), "console_memory": 64,
                                      "overrides": {"k128_memory": True, "k128_roster_heap": True}})
        self.assertEqual(panel.console_memory(), 64)
        self.assertTrue(panel.memory_action_label.text().startswith("Recommended 64 MB set applied: turned off "),
                        panel.memory_action_label.text())
        self.assertTrue(panel.wait_for_memory_budget())
        self.assertFalse(cm.refuses(panel._memory_budget_result[0]), panel.memory_budget_label.text())
        self.assertFalse(panel.blocker().startswith("The 64 MB build"), panel.blocker())
        panel.set_console_memory(128)                       # the full pack build gives K128 back
        self.assertTrue(panel.plan().k128_memory)


class SavedAndShared(_Page):
    def test_career_home_choice_survives_save_restore_and_old_presets(self):
        panel = self.page()
        for choice in (False, True):
            with self.subTest(career_home=choice):
                panel.restore_project_build_settings({"my_career": True, "my_career_home": choice})
                self.assertIs(panel.plan().my_career_home, choice)
                self.assertIs(panel.project_build_settings()["my_career_home"], choice)
        panel.restore_project_build_settings({"my_career_home": False})
        panel.restore_project_build_settings({})
        self.assertTrue(panel.plan().my_career_home)
        panel.restore_project_build_settings({"my_career_home": False})
        panel.apply_preset("softdrink_experimental")
        self.assertTrue(panel.plan().my_career_home)
        panel.restore_project_build_settings({"my_career_home": False})
        panel.apply_state({**panel._state, "path": str(Path(self.tmp.name) / "other.iso")})
        self.assertTrue(panel.plan().my_career_home)

    def test_project_settings_round_trip_and_old_projects_read_128(self):
        with without_model():
            panel = self.page()
            self.softdrink(panel)
            old = panel.project_build_settings()
            self.assertNotIn("console_memory", old)
            panel.set_console_memory(64)
            saved64 = panel.project_build_settings()
            self.assertEqual(saved64["console_memory"], 64)
            panel.restore_project_build_settings(old)       # a project saved before the option: 128 MB
            self.assertEqual(panel.console_memory(), 128)
            self.assertTrue(panel.k128_memory_check.isEnabled())
            self.assertTrue(panel.plan().k128_memory)
            panel.restore_project_build_settings(saved64)
            self.assertEqual(panel.console_memory(), 64)
            self.assertFalse(panel.plan().k128_memory)
            self.assertFalse(panel.k128_memory_check.isEnabled())

    def test_customize_softdrink_for_64_mb_sets_the_build_tab(self):
        with without_model():
            panel = self.page()
            project = Path(self.tmp.name) / "league.json"
            project.write_text("{}")
            recipe = {"preset": "softdrink_experimental", "project": str(project),
                      "overrides": {"k128_memory": True, "k128_roster_heap": True}}
            panel.load_softdrink_sources({**recipe, "console_memory": 64})
            self.assertEqual(panel.console_memory(), 64)
            self.assertFalse(panel.plan().k128_memory)
            panel.set_console_memory(128)                   # the pack's 128 MB options come back
            self.assertTrue(panel.plan().k128_memory)
            self.assertTrue(panel.plan().k128_roster_heap)
            panel.load_softdrink_sources(recipe)            # no choice: the full 128 MB build
            self.assertEqual(panel.console_memory(), 128)

    def test_share_follows_the_pack_by_default_and_offers_both_overrides(self):
        from mod_editor.gui.share_panel_qt import SharePanel
        share = SharePanel()
        self.addCleanup(share.deleteLater)
        combo = share.customize_memory_combo
        self.assertEqual([combo.itemData(i) for i in range(combo.count())], [None, 128, 64])
        self.assertEqual(share.customize_memory(), 128)
        self.assertEqual(share.customize_memory_caption.text(), "Build for")
        self.assertIn("xemu at 128 MiB", share.memory_note.text())
        self.assertIn("64 MB roster fits the original game's roster size", share.memory_note.text())
        combo.setCurrentIndex(combo.findData(64))
        self.assertEqual(share.customize_memory(), 64)

    def test_next_steps_of_a_64_mb_disc(self):
        from mod_editor.gui.ux_text import disc_next_steps
        self.assertEqual(disc_next_steps("x.iso"), disc_next_steps("x.iso", console_memory=128))
        self.assertIn("System Memory to 128 MiB", disc_next_steps("x.iso"))
        text = disc_next_steps("x.iso", console_memory=64, next_steps_64=cm.NEXT_STEPS_64)  # the 2K5 build page passes it
        self.assertIn("LITE (64 MB) build", text)
        self.assertIn(cm.STATUS_64, text)
        self.assertNotIn("\u2014", text)


if __name__ == "__main__":
    unittest.main()
