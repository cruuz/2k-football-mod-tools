"""b780 studio1: Build tab bugs found by driving the real panel the way a player does (offscreen, no disc builds)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.gui import option_texts  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel, PREVIOUS_MULTIPLE_RELEASES  # noqa: E402


class _PanelCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "retail.xiso.iso"
        self.source.write_bytes(b"x" * 4096)

    def panel(self, **state_overrides) -> BuildPanel:
        panel = BuildPanel()
        self.addCleanup(self.app.processEvents)
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail")
        state.update(state_overrides)
        panel.apply_state(state)
        panel.target_field.setText(str(Path(self.tmp.name) / "out.xiso.iso"))
        self.app.processEvents()
        return panel


class SpeedSeparationIsCountedTests(_PanelCase):
    """Speed separation is a number row, not a check box, so the check-box walks (has_work, the change list) skipped it."""

    def test_the_strength_alone_is_work_and_is_named_in_every_summary(self) -> None:
        panel = self.panel()
        self.assertIn("Nothing is selected", panel.blocker())      # untouched: still a plain copy
        panel.speed_threshold_spin.setValue(40)
        self.app.processEvents()
        self.assertEqual(panel.plan().speed_threshold, 40)
        self.assertTrue(panel.has_work())
        self.assertNotIn("Nothing is selected", panel.blocker())
        self.assertIn("Speed separation (40)", panel.selected_labels())
        self.assertIn("Speed separation (40)", panel.summary_label.text())
        self.assertIn("Speed separation (40)", panel.confirmation_text(panel.plan()))
        self.assertTrue(panel.check_button.isEnabled())

    def test_the_strength_is_named_beside_other_changes(self) -> None:
        panel = self.panel()
        panel.cpu_clock2_check.setChecked(True)
        panel.speed_threshold_spin.setValue(70)
        self.app.processEvents()
        changes = [line for line in panel.confirmation_text(panel.plan()).splitlines() if line.startswith("Changes:")]
        self.assertEqual(len(changes), 1)
        self.assertIn("Speed separation (70)", changes[0])
        self.assertIn("Modern CPU clock management", changes[0])

    def test_zero_is_off_and_a_locked_row_is_not_a_change(self) -> None:
        panel = self.panel()
        self.assertEqual([label for label in panel.selected_labels() if "Speed separation" in label], [])
        # the disc already carries a strength: the row is locked at it and building on it changes nothing by itself
        locked = self.panel(speed_threshold="applied", speed_threshold_settings={"status": "applied", "value": 30})
        self.assertFalse(locked.speed_threshold_spin.isEnabled())
        self.assertEqual(locked.plan().speed_threshold, 30)
        self.assertFalse(locked.has_work())
        self.assertEqual([label for label in locked.selected_labels() if "Speed separation" in label], [])


class NeedsUpdateWordingTests(_PanelCase):
    """The badge, locked checkbox and recipe should agree about an installed option."""

    def test_older_coin_clock_and_historical_teams_stay_in_the_build_recipe(self) -> None:
        keys = ("coin_defer", "decided_clock", "historic_teams_quick_game")
        settings = dict(status="previous", settings=dict(margin=25, seconds=30))
        panel = self.panel(**dict.fromkeys(keys, "previous"), decided_clock_settings=settings)
        plan = panel._plan_for_build()
        for key in keys:
            box = panel._boxes()[key]
            self.assertTrue(box.isChecked() and not box.isEnabled(), key)
            self.assertEqual(panel._badges[key].text(), "Needs update")
            self.assertTrue(getattr(plan, key))
        self.assertEqual((plan.decided_clock_margin, plan.decided_clock_seconds), (25, 30))

    def test_previous_franchise_loader_can_be_updated_in_the_shared_build_recipe(self) -> None:
        panel = self.panel(load_user_team_guard="previous")
        box = panel._boxes()["load_user_team_guard"]
        self.assertTrue(box.isEnabled())
        self.assertEqual(panel._badges["load_user_team_guard"].text(), "Needs update")
        self.assertIn("saved coaching gameplans", box.text())
        box.setChecked(True)
        self.assertTrue(panel._plan_for_build().to_recipe()["load_user_team_guard"])

    def test_hf812_older_clock_rules_and_weekly_preparation_can_be_updated_in_place(self) -> None:
        """A disc of one's own from beta 81.1: both read "applied" or sat greyed out without a word, so the fixes stayed out."""
        prep = ("weekly_prep", "weekly_prep_cpu", "weekly_prep_remember")
        panel = self.panel(**dict.fromkeys(("cpu_clock2",) + prep, "previous"))
        for key in ("cpu_clock2",) + prep:
            self.assertTrue(panel._boxes()[key].isEnabled(), key)
            self.assertEqual(panel._badges[key].text(), "Needs update", key)
        panel._boxes()["cpu_clock2"].setChecked(True)
        plan = panel._plan_for_build()
        self.assertEqual((plan.cpu_clock2, plan.weekly_prep), (True, False))
        panel._boxes()["weekly_prep"].setChecked(True)         # its installed parts come along: the owner keeps its settings
        plan = panel._plan_for_build()
        self.assertEqual([getattr(plan, key) for key in prep], [True] * 3)
        other = self.panel(weekly_prep="previous", weekly_prep_cpu="previous", weekly_prep_remember="retail")
        other._boxes()["weekly_prep"].setChecked(True)
        plan = other._plan_for_build()
        self.assertEqual([getattr(plan, key) for key in prep], [True, True, False])

    def test_boxes_that_stay_ticked_do_not_tell_the_player_to_select_them(self) -> None:
        panel = self.panel(honors_page="previous", k128_memory="previous", camera="previous")
        for key in ("honors_page", "k128_memory"):
            box = getattr(panel, key + "_check")
            self.assertTrue(box.isChecked() and not box.isEnabled(), key)           # locked on: the build updates it
            self.assertEqual(panel._badges[key].text(), "Needs update", key)
            self.assertNotIn("Select to update", box.toolTip(), key)
            self.assertIn("stays ticked", box.toolTip(), key)
            self.assertTrue(panel.plan().__dict__[key], key)
        camera = panel.camera_check                                                   # this one the player ticks
        self.assertTrue(camera.isEnabled() and not camera.isChecked())
        self.assertIn("Select to update", camera.toolTip())


class LegacyInstallsCanBeUpdatedTests(_PanelCase):
    """A v0.8 disc reads 'legacy' for progression and the franchise economy, and the build upgrades both in place. The CPU
    returner fix reads 'legacy' on a beta-79 or older disc once b780 st1 is merged (its engine side accepts it the same way),
    so the page treats it the same; before that merge the state never occurs and the entry is dormant."""

    def test_the_boxes_are_an_update_with_a_badge_and_a_line_in_the_disc_summary(self) -> None:
        panel = self.panel(progression="legacy", franchise_economy="legacy", returner_fix="legacy")
        for key, words in (("progression", "player growth, decline and retirement"), ("franchise_economy", "2026 franchise economy"),
                           ("returner_fix", "CPU kick and punt returner fix")):
            box = panel._boxes()[key]
            self.assertTrue(box.isEnabled(), key)
            self.assertFalse(box.isChecked(), key)
            self.assertEqual(panel._badges[key].text(), "Needs update", key)
            self.assertIn("Select to update it", box.toolTip(), key)
            self.assertIn(f"{words}: older revision (needs update)", panel.source_status.text(), key)
            box.setChecked(True)
            self.assertTrue(getattr(panel.plan(), key), key)
            self.assertTrue(panel.has_work(), key)
            box.setChecked(False)

    def test_a_foreign_install_is_still_refused_and_a_retail_one_is_still_plain(self) -> None:
        panel = self.panel(progression="foreign", franchise_economy="retail")
        self.assertFalse(panel.progression_check.isEnabled())
        self.assertEqual(panel._badges["progression"].text(), "Not recognized by this Studio")
        self.assertTrue(panel.franchise_economy_check.isEnabled())
        self.assertNotEqual(panel._badges["franchise_economy"].text(), "Needs update")


class InstalledBasesMeetDependenciesTests(_PanelCase):
    """On the released v0.8 disc the Anniversary rules by season are installed with their bases, the bases' boxes read
    'Already installed' (unticked, greyed out), and Make my disc was blocked for every choice by 'Anniversary rules by season
    requires: Dynamic kickoff ...'; the build's own check (era rules need the four bases in the plan) refused it too."""

    V08 = dict(espn25_more_moments="applied", espn25_era_rules="applied", espn25_named_previews="applied",
               dynamic_kickoff="applied", defensive_try="applied", overtime="applied", catch_slider="previous",
               coverage_trail="applied", cpu_ball_carriers="applied")

    def test_the_disc_with_era_rules_installed_can_still_be_built_on(self) -> None:
        panel = self.panel(**self.V08)
        for key in ("dynamic_kickoff", "defensive_try", "overtime"):
            self.assertFalse(getattr(panel, key + "_check").isChecked(), key)          # installed, not ticked
        self.assertTrue(panel.espn25_era_rules_check.isChecked())
        self.assertFalse(panel.espn25_era_rules_check.isEnabled())
        panel.catch_check.setChecked(True)                                              # an in-place update
        self.assertEqual(panel.blocker(), "")
        self.assertTrue(panel.build_button.isEnabled())

    def test_the_released_discs_earlier_overtime_is_a_base_and_offered_as_an_update(self) -> None:
        # b81 ot-crash review D2: the released v0.8 and v0.9 discs read "previous" for the overtime owner (its beta-79 ..
        # v0.9 revision); the box offers the in-place update and era rules still find their base
        panel = self.panel(**dict(self.V08, overtime="previous"))
        self.assertTrue(panel.overtime_check.isEnabled())
        self.assertFalse(panel.overtime_check.isChecked())
        self.assertEqual(panel._badges["overtime"].text(), "Needs update")
        self.assertIn("modern overtime rules", panel.overtime_check.toolTip())
        panel.catch_check.setChecked(True)
        self.assertEqual(panel.blocker(), "")
        build = panel._plan_for_build()
        self.assertTrue(build.espn25_era_rules and build.overtime)

    def test_the_plan_for_a_build_carries_the_installed_bases_and_the_plain_plan_does_not(self) -> None:
        panel = self.panel(**self.V08)
        build = panel._plan_for_build()
        self.assertTrue(all(getattr(build, key) for key in
                            ("espn25_era_rules", "espn25_more_moments", "dynamic_kickoff", "defensive_try", "overtime")))
        plain = panel.plan()
        self.assertFalse(plain.dynamic_kickoff or plain.defensive_try or plain.overtime)   # what the page shows stays what it shows
        from mod_editor.core import mod_build
        self.assertEqual(mod_build.validate_plan(build), [])

    def test_a_build_keeps_the_runtime_options_the_disc_carries(self) -> None:
        """The build refuses to drop an installed runtime option ("4:3 menus in widescreen is installed; rebuild from a
        verified base to turn it off"); this page shows it unticked and greyed out, so the plan for a build keeps it."""
        panel = self.panel(widescreen="applied", dynamic_kickoff="applied", modern_goalposts="applied", letter_grades="applied",
                           coach_ai="applied", modern_practice_field_team_logo="applied", modern_practice_field="foreign")
        plain, build = panel.plan(), panel._plan_for_build()
        self.assertFalse(plain.widescreen or plain.dynamic_kickoff or plain.modern_goalposts)       # as the page shows them
        self.assertTrue(build.widescreen and build.dynamic_kickoff and build.modern_goalposts)       # as the build needs them
        self.assertTrue(build.letter_grades and build.coach_ai)
        # a sub-option whose parent is not installed is not kept on its own (the build would name the wrong box)
        self.assertFalse(build.modern_practice_field_team_logo or build.modern_practice_field)
        # nothing installed, nothing kept
        clean, clean_plan = self.panel(), self.panel().plan()
        self.assertEqual(clean._plan_for_build(), clean_plan)

    def test_a_base_the_disc_cannot_take_still_blocks_with_its_name(self) -> None:
        # a base that is neither installed nor tickable (foreign bytes) is still missing, and still named
        panel = self.panel(dynamic_kickoff="foreign")
        self.assertFalse(panel.dynamic_kickoff_check.isEnabled())
        panel.espn25_era_rules_check.setChecked(True)
        self.app.processEvents()
        self.assertTrue(panel.espn25_era_rules_check.isChecked())
        self.assertTrue(panel.blocker().startswith("NFL Moments: rules by season requires: "), panel.blocker())
        self.assertIn(panel.dynamic_kickoff_check.text(), panel.blocker())
        # on a disc where the base is simply there, ticking the rules is fine
        fine = self.panel(dynamic_kickoff="applied")
        fine.espn25_era_rules_check.setChecked(True)
        self.assertNotIn("requires", fine.blocker())

    def test_the_hitch_brake_on_an_installed_close_pursuit_recovery_saves_and_builds(self) -> None:
        panel = self.panel(coverage_trail="applied")
        self.assertFalse(panel.coverage_trail_check.isEnabled())
        panel.coverage_hitch_brake_check.setChecked(True)
        self.assertFalse(panel.coverage_trail_check.isChecked())                        # nobody can tick the installed parent
        plan = panel.plan()
        self.assertTrue(plan.coverage_trail and plan.coverage_hitch_brake)             # the installed parent is in the plan
        self.assertTrue(panel.project_build_settings()["coverage_hitch_brake"])         # Save Project used to fail here
        self.assertEqual(panel.blocker(), "")

    def test_the_hitch_brake_without_an_installed_parent_still_ticks_the_parent(self) -> None:
        panel = self.panel()
        panel.coverage_hitch_brake_check.setChecked(True)
        self.assertTrue(panel.coverage_trail_check.isChecked())
        panel.coverage_trail_check.setChecked(False)
        self.assertFalse(panel.coverage_hitch_brake_check.isChecked())

    def test_carrier_vision_cannot_be_added_to_installed_ball_carriers(self) -> None:
        installed = self.panel(cpu_ball_carriers="applied", cpu_runner_vision="retail")
        box = installed.cpu_runner_vision_check
        self.assertFalse(box.isEnabled())
        self.assertFalse(box.isChecked())
        self.assertEqual(installed._badges["cpu_runner_vision"].text(), "Build from retail to add")
        self.assertIn("needs a disc built from your retail game", box.toolTip())
        fresh = self.panel()
        self.assertTrue(fresh.cpu_runner_vision_check.isEnabled())
        fresh.cpu_runner_vision_check.setChecked(True)
        self.assertTrue(fresh.cpu_ball_carriers_check.isChecked())                      # the cascade still ticks its parent


class V08DiscStatesTests(_PanelCase):
    """What the released v0.8 disc reads (inspect of the real disc): every 'previous' option is either an update or a rebuild."""

    PREVIOUS = ("camera", "catch_slider", "honors_page", "k128_memory", "my_career", "my_career_home", "pass_rush_stats",
                "player_progress", "player_progress_visible", "rookie_faces", "scorebug_runtime", "sim_cb_tackles",
                "sim_realism")

    def test_no_previous_option_is_left_greyed_out_with_a_generic_badge(self) -> None:
        panel = self.panel(**{key: "previous" for key in self.PREVIOUS})
        for key in self.PREVIOUS:
            box = getattr(panel, key + "_check", None)
            if box is None:
                continue                                            # my_career_home has no box of its own
            rebuild_label = "Earlier version: rebuild from retail" if key in PREVIOUS_MULTIPLE_RELEASES else "Beta 79 version: rebuild from retail"
            self.assertIn(panel._badges[key].text(), ("Needs update", rebuild_label), key)
            if panel._badges[key].text() != "Needs update":
                self.assertFalse(box.isEnabled(), key)
                self.assertIn("build from your retail game", box.toolTip(), key)

    def test_a_preset_says_why_a_beta_79_option_was_skipped(self) -> None:
        panel = self.panel(**{key: "previous" for key in self.PREVIOUS})
        result = panel.apply_preset("softdrink_experimental")
        self.assertIn("rookie_faces", result["skipped"])
        note = panel.preset_note.text()
        self.assertIn("the beta 79 version is installed; rebuild from retail to update it", note)
        self.assertNotIn("full disc required", note)


class RebuildOnlyDiscTests(_PanelCase):
    """Q69. A disc an older release built (the released SOFTDRINK 2K28 discs) carries the practice field's team logo while its
    practice facility reads foreign here: the engine stops every build at its first check, and behind it waits "128 MB memory
    options differ". The page used to enable Needs update boxes there and let the engine refuse; it now says so first."""

    LOGO = dict(modern_practice_field_team_logo="applied", modern_practice_field="foreign")
    OLDER = dict(camera="previous", catch_slider="previous", draft_ai="legacy", progression="legacy", franchise_economy="legacy",
                 honors_page="previous", k128_memory="previous")

    def test_the_rule_is_the_logo_without_its_facility(self) -> None:
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        self.assertEqual(rebuild_only_reason({}), "")
        self.assertEqual(rebuild_only_reason(dict(modern_practice_field="foreign")), "")                 # no logo, nothing to keep
        self.assertEqual(rebuild_only_reason(dict(modern_practice_field_team_logo="retail")), "")
        # a disc this release built has both, and the build keeps them together
        self.assertEqual(rebuild_only_reason(dict(modern_practice_field_team_logo="applied", modern_practice_field="applied")), "")
        # a facility that can still be put in the plan beside the logo is not a reason; one that cannot be read is
        self.assertEqual(rebuild_only_reason(dict(modern_practice_field_team_logo="applied", modern_practice_field="retail")), "")
        for unreadable in ("n/a", "requires image", "partial", None):
            self.assertNotEqual(rebuild_only_reason(dict(modern_practice_field_team_logo="applied", modern_practice_field=unreadable)), "", unreadable)
        disc = rebuild_only_reason(dict(self.LOGO, container="xiso"))
        self.assertIn("practice field's team logo at midfield", disc)
        self.assertIn("build again from a dump of your own retail disc", disc)
        self.assertIn("this disc", disc)
        self.assertNotIn("older build", disc)   # b81 relrev M1: this release's own standard discs read this way too
        self.assertIn("this executable", rebuild_only_reason(dict(self.LOGO, container="xbe")))
        self.assertNotIn("\u2014", disc)

    def test_make_my_disc_and_check_my_project_say_it_before_anything_is_chosen_and_whatever_is(self) -> None:
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        panel = self.panel(**self.LOGO, **self.OLDER)
        reason = rebuild_only_reason(panel._state)
        self.assertEqual(panel.blocker(), reason)                                   # nothing chosen: not "Nothing is selected"
        self.assertEqual(panel.blocker_label.text(), reason)
        panel.cpu_scrambles_level.setCurrentIndex(panel.cpu_scrambles_level.findData("modern"))
        panel.momentum_check.setChecked(True)
        self.assertTrue(panel.has_work())
        self.assertEqual(panel.blocker(), reason)                                   # and not after choosing something else
        self.assertFalse(panel.build_button.isEnabled() or panel.check_button.isEnabled())
        self.assertEqual(panel.build_button.toolTip(), reason)

    def test_updates_are_not_invited_on_such_a_disc(self) -> None:
        panel = self.panel(**self.LOGO, **self.OLDER)
        for key in self.OLDER:
            box = panel._boxes()[key]
            self.assertFalse(box.isEnabled(), key)
            self.assertEqual(box.isChecked(), key in ("honors_page", "k128_memory"), key)    # installed ones stay ticked, locked
            self.assertEqual(panel._badges[key].text(), "Older revision: rebuild from retail", key)
            self.assertNotIn("Select to update", box.toolTip(), key)
            self.assertNotIn("stays ticked", box.toolTip(), key)                              # the build cannot bring it up to date
            self.assertIn("build again from a dump of your own retail disc", box.toolTip(), key)
        summary = panel.source_status.text()
        self.assertIn("older revision (rebuild from retail to update)", summary)
        self.assertNotIn("needs update", summary)

    def test_the_same_states_stay_an_invitation_on_a_disc_the_build_can_try(self) -> None:
        panel = self.panel(modern_practice_field_team_logo="applied", modern_practice_field="applied", **self.OLDER)
        for key in ("camera", "catch_slider", "draft_ai", "progression", "franchise_economy"):
            self.assertTrue(panel._boxes()[key].isEnabled(), key)
            self.assertEqual(panel._badges[key].text(), "Needs update", key)
        self.assertIn("older revision (needs update)", panel.source_status.text())
        panel.catch_check.setChecked(True)
        self.assertEqual(panel.blocker(), "")
        plain = self.panel(**self.OLDER)                                              # no logo at all
        self.assertEqual(plain._badges["camera"].text(), "Needs update")

    def test_game_fixes_agrees_with_build(self) -> None:
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        for logo, badge, enabled in ((self.LOGO, "Older revision: rebuild from retail", False),
                                     (dict(modern_practice_field_team_logo="applied", modern_practice_field="applied"),
                                      "Needs update", True)):
            fixes = GameplayPatchesPanel()
            self.addCleanup(fixes.deleteLater)
            state = {key: "retail" for key in fixes.checks}
            state.update(path="v08.xiso.iso", container="xiso", throw=None, **logo, **self.OLDER)
            fixes.apply_state(state)
            for key in ("camera", "catch_slider", "draft_ai", "progression"):
                if key not in fixes.checks:
                    continue
                self.assertEqual(fixes.checks[key].isEnabled(), enabled, key)
                self.assertEqual(fixes.badges[key].text(), badge, key)
            if not enabled:
                self.assertIn("build again from a dump of your own retail disc", fixes.checks["camera"].toolTip())
                self.assertNotIn("stays ticked", fixes.checks["honors_page"].toolTip())
            # Game Fixes has its own Make disc button; it says the same thing instead of leaving it to the engine
            fixes.target_field.setText("out.xiso.iso")
            fixes.checks["momentum"].setChecked(True)
            fixes._refresh()
            self.assertEqual(fixes.write_button.isEnabled(), enabled, logo)
            if not enabled:
                self.assertIn("cannot build on top of this disc", fixes.write_button.toolTip())


class MemoryLockMirrorTests(unittest.TestCase):
    """At Console memory 64 MB Build greys out the options a 64 MB build cannot carry. Game Fixes still showed them enabled: a
    click there looked like nothing, but was recorded on Build's locked box as a tick to bring back, and switching to 128 MB
    then ticked it on both pages and put it in the plan."""

    KEYS = ("reserves_16", "created_teams_extra", "guardian_overlay", "k128_memory", "k128_roster_heap", "k128_early")

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from mod_editor.gui.build_panel_qt import BuildPanel
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        from mod_editor.gui.gameplay_project_ui import GameplayBuildLink
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        source = Path(self.tmp.name) / "retail.iso"
        source.write_bytes(b"\0" * 4096)
        self.build, self.fixes = BuildPanel(), GameplayPatchesPanel()
        for panel in (self.build, self.fixes):
            self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in set(self.build._boxes()) | set(self.fixes.checks)}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail")
        self.build.apply_state(dict(state))
        self.fixes._state = dict(state)
        self.fixes.apply_state(dict(state))
        self.build.target_field.setText(str(Path(self.tmp.name) / "out.iso"))
        self.link = GameplayBuildLink(self.build, self.fixes, lambda: None)
        self.keys = [key for key in self.KEYS if key in self.link.shared]
        self.assertGreaterEqual(len(self.keys), 4)
        self.app.processEvents()

    def test_game_fixes_shows_build_s_lock_and_a_click_changes_nothing(self) -> None:
        self.build.set_console_memory(64)
        self.app.processEvents()
        for key in self.keys:
            build_box, fix_box = self.build._boxes()[key], self.fixes.checks[key]
            self.assertFalse(build_box.isEnabled(), key)
            self.assertFalse(fix_box.isEnabled(), key)                                    # was enabled
            self.assertEqual(fix_box.toolTip(), build_box.toolTip(), key)
            self.assertIn("Off in LITE (64 MB)", fix_box.toolTip(), key)
            self.assertEqual(self.fixes.badges[key].text(), self.build._badges[key].text(), key)
            self.assertFalse(self.fixes.badges[key].isHidden(), key)
            fix_box.click()                                                               # a disabled box ignores a click
            fix_box.setChecked(True)                                                      # and a stray programmatic tick is not copied
            self.app.processEvents()
            self.assertFalse(build_box.isChecked(), key)
            self.assertFalse(fix_box.isChecked(), key)                                    # shown as the plan holds it
        self.assertEqual(self.build._memory_ticks, set())                                 # nothing to bring back at 128 MB
        plan = self.build.plan()
        self.assertFalse(plan.reserves_16 or plan.guardian_overlay or plan.k128_memory or plan.created_teams_extra)
        self.build.set_console_memory(128)
        self.app.processEvents()
        for key in self.keys:
            self.assertFalse(self.build._boxes()[key].isChecked() or self.fixes.checks[key].isChecked(), key)

    def test_switching_back_to_128_mb_gives_back_exactly_what_the_user_had(self) -> None:
        before = {key: (self.fixes.checks[key].isEnabled(), self.fixes.checks[key].toolTip(), self.fixes.badges[key].text())
                  for key in self.keys}
        self.fixes.checks["reserves_16"].setChecked(True)                                 # the user's own choices, on Game Fixes
        self.fixes.checks["guardian_overlay"].setChecked(True)
        self.app.processEvents()
        self.build.set_console_memory(64)
        self.app.processEvents()
        for key in self.keys:                                                             # taken away on both pages
            self.assertFalse(self.build._boxes()[key].isChecked() or self.fixes.checks[key].isChecked(), key)
            self.fixes.checks[key].click()
        self.app.processEvents()
        self.assertEqual(self.build._memory_ticks, {"reserves_16", "guardian_overlay"})
        self.build.set_console_memory(128)
        self.app.processEvents()
        for key in self.keys:
            want = key in ("reserves_16", "guardian_overlay")
            self.assertEqual((self.build._boxes()[key].isChecked(), self.fixes.checks[key].isChecked()), (want, want), key)
            self.assertEqual((self.fixes.checks[key].isEnabled(), self.fixes.checks[key].toolTip(), self.fixes.badges[key].text()),
                             before[key], key)                                            # the box is handed back as it was
        plan = self.build.plan()
        self.assertTrue(plan.reserves_16 and plan.guardian_overlay)
        self.assertFalse(plan.k128_memory or plan.created_teams_extra)


class GameFixesNeedsUpdateTests(unittest.TestCase):
    """Game Fixes read the same disc as Build; on a v0.8 disc it said 'Unknown state.' with no badge for what Build calls Needs
    update, and its legacy tooltip talked about the beta 58-60 star for the draft AI and progression."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def fixes(self, **overrides):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        panel = GameplayPatchesPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel.checks}
        state.update(path="v08.xiso.iso", container="xiso", throw=None)
        state.update(overrides)
        panel.apply_state(state)
        return panel

    def test_older_coin_clock_and_historical_teams_stay_in_the_game_fixes_recipe(self) -> None:
        keys = ("coin_defer", "decided_clock", "historic_teams_quick_game")
        settings = dict(status="previous", settings=dict(margin=25, seconds=30))
        panel = self.fixes(**dict.fromkeys(keys, "previous"), decided_clock_settings=settings)
        plan = panel.plan()
        summary = panel.source_status.text()
        self.assertIn("Earlier revisions are installed for", summary)
        for key in keys:
            self.assertTrue(panel.checks[key].isChecked() and not panel.checks[key].isEnabled(), key)
            self.assertTrue(getattr(plan, key))
            self.assertEqual(panel.badges[key].text(), "Needs update")
            self.assertIn(option_texts.label_of(key, next(label for name, label, _help in panel._patches if name == key)), summary)
        self.assertEqual((plan.decided_clock_margin, plan.decided_clock_seconds), (25, 30))

    def test_previous_franchise_loader_updates_in_game_fixes(self) -> None:
        panel = self.fixes(load_user_team_guard="previous")
        box = panel.checks["load_user_team_guard"]
        self.assertTrue(box.isEnabled())
        self.assertEqual(panel.badges["load_user_team_guard"].text(), "Needs update")
        box.setChecked(True)
        self.assertTrue(panel.plan().to_recipe()["load_user_team_guard"])
        panel = self.fixes(load_user_team_guard="foreign")
        self.assertFalse(panel.checks["load_user_team_guard"].isEnabled())

    def test_each_beta_79_state_is_an_update_a_locked_update_or_a_rebuild(self) -> None:
        panel = self.fixes(catch_slider="previous", camera="previous", draft_ai="legacy", progression="legacy",
                           honors_page="previous", k128_memory="previous", my_career="previous", scorebug_runtime="previous")
        for key in ("catch_slider", "camera", "draft_ai", "progression"):
            self.assertTrue(panel.checks[key].isEnabled(), key)
            self.assertEqual(panel.badges[key].text(), "Needs update", key)
            self.assertIn("Select to update it", panel.checks[key].toolTip(), key)
            self.assertNotIn("star", panel.checks[key].toolTip(), key)
        for key in ("honors_page", "k128_memory"):
            self.assertFalse(panel.checks[key].isEnabled(), key)                    # kept ticked by the build, as on Build
            self.assertEqual(panel.badges[key].text(), "Needs update", key)
            self.assertIn("stays ticked", panel.checks[key].toolTip(), key)
        for key in ("my_career", "scorebug_runtime"):
            self.assertFalse(panel.checks[key].isEnabled(), key)
            version = "Earlier" if key in PREVIOUS_MULTIPLE_RELEASES else "Beta 79"      # b81.2: v0.10.1's MyCareer too
            self.assertEqual(panel.badges[key].text(), version + " version: rebuild from retail", key)
            self.assertIn("build from your retail game", panel.checks[key].toolTip(), key)

    def test_the_states_it_already_knew_read_as_before(self) -> None:
        panel = self.fixes(catch_slider="applied", draft_ai="foreign", progression="retail", player_star="legacy")
        self.assertEqual(panel.badges["catch_slider"].text(), "Already installed")
        self.assertEqual(panel.badges["draft_ai"].text(), "Not recognized by this Studio")
        self.assertTrue(panel.checks["progression"].isEnabled())
        self.assertIn("never drew the star", panel.checks["player_star"].toolTip())          # the star's own legacy text stays


class LongOutputNameTests(_PanelCase):
    """A disc copy name over the drive's 255 limit raised OSError out of plan() (Path.exists) on every keystroke in the field,
    and out of Save Project, which saves the plan's settings."""

    def test_a_name_the_drive_cannot_hold_is_a_sentence_not_an_exception(self) -> None:
        panel = self.panel()
        panel.catch_check.setChecked(True)
        from mod_editor.core import platform_compat
        # The limit is the drive's: 255 bytes on Linux and macOS, 255 UTF-16 units on Windows (b780 CI: 100 kanji are
        # 300 bytes but only 109 characters, a valid Windows name). Each name is over the limit of the OS running.
        if platform_compat.IS_WINDOWS:
            names = ("a" * 260 + ".xiso.iso", "\u65e5" * 250 + ".xiso.iso", "\U0001F3C8" * 125 + ".xiso.iso")  # 259, 259 units
        else:
            names = ("a" * 260 + ".xiso.iso", "\u65e5" * 100 + ".xiso.iso")                   # 260 bytes, 300 bytes of kanji
        for name in names:
            panel.target_field.setText(str(Path(self.tmp.name) / name))
            self.app.processEvents()
            self.assertFalse(panel.plan().overwrite, name[:4])
            self.assertIn("too long", panel.blocker(), name[:4])
            self.assertFalse(panel.build_button.isEnabled())
            self.assertTrue(panel.project_build_settings()["catch_slider"])                 # Save Project still works
        panel.target_field.setText(str(Path(self.tmp.name) / ("a" * 200 + ".xiso.iso")))     # 209 bytes: fine
        self.assertEqual(panel.blocker(), "")

    def test_the_name_limit_follows_the_drive_of_each_os(self) -> None:
        from unittest import mock
        from mod_editor.core import platform_compat
        from mod_editor.gui import build_panel_qt
        too_long = build_panel_qt.BuildPanel._name_too_long if hasattr(build_panel_qt, "BuildPanel") else None
        too_long = too_long or next(getattr(c, "_name_too_long") for c in vars(build_panel_qt).values()
                                    if isinstance(c, type) and hasattr(c, "_name_too_long"))
        kanji, emoji, plain = "\u65e5" * 100 + ".xiso.iso", "\U0001F3C8" * 125 + ".xiso.iso", "a" * 250 + ".iso"
        with mock.patch.object(platform_compat, "IS_WINDOWS", False):                        # bytes
            self.assertEqual([too_long(n) for n in (kanji, emoji, plain)], [True, True, False])
        with mock.patch.object(platform_compat, "IS_WINDOWS", True):                         # UTF-16 units (NTFS)
            self.assertEqual([too_long(n) for n in (kanji, emoji, plain)], [False, True, False])

    def test_a_venue_art_folder_name_the_drive_cannot_hold_is_not_found_not_an_exception(self) -> None:
        panel = self.panel()
        panel._state = dict(panel._state or {}, modern_venues_2026="retail")
        panel.modern_venues_check.setEnabled(True)
        panel.modern_venues_check.setChecked(True)
        panel.modern_venues_field.setText(str(Path(self.tmp.name) / ("d" * 300)))
        panel.target_field.setText(str(Path(self.tmp.name) / "out.xiso.iso"))
        self.assertIn("venue art folder was not found", panel.blocker())

    def test_a_long_source_name_gets_a_suggested_copy_the_page_can_hold(self) -> None:
        source = Path(self.tmp.name) / ("s" * 240 + ".xiso.iso")
        source.write_bytes(b"x" * 4096)
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(source), container="xiso", throw=None)
        panel.apply_state(state)                                                           # the suggestion is 240 + " (modded)" long
        panel.suggest_target()
        self.app.processEvents()
        panel.plan()                                                                       # must not raise
        self.assertIsInstance(panel.blocker(), str)


class SpeedSeparationSurvivesAProjectSaveTests(_PanelCase):
    """The project is saved from the plan; a disabled row used to plan 0 even when no disc had been read yet."""

    def test_a_restored_strength_is_kept_by_a_save_made_before_the_disc_is_read(self) -> None:
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        panel.restore_project_build_settings({"speed_threshold": 60})
        self.assertFalse(panel.speed_threshold_spin.isEnabled())            # no disc read yet
        self.assertEqual(panel.project_build_settings()["speed_threshold"], 60)

    def test_it_is_still_zero_where_the_disc_cannot_take_it(self) -> None:
        for state in (dict(path="default.xbe", container="xbe", speed_threshold="retail"),
                      dict(path="d.iso", container="xiso", speed_threshold="foreign")):
            panel = self.panel()
            panel.speed_threshold_spin.setValue(60)
            panel.apply_state(state)
            panel.speed_threshold_spin.setValue(60)
            self.assertFalse(panel.speed_threshold_spin.isEnabled(), state)
            self.assertEqual(panel.plan().speed_threshold, 0, state)

    def test_a_read_disc_keeps_the_restored_strength(self) -> None:
        panel = self.panel()
        panel.restore_project_build_settings({"speed_threshold": 60})
        self.assertTrue(panel.speed_threshold_spin.isEnabled())
        self.assertEqual(panel.project_build_settings()["speed_threshold"], 60)


class StandaloneOptionsAreWorkTests(_PanelCase):
    """Options mod_build builds on their own were refused as "Nothing is selected" when they were the only tick."""

    def test_each_standalone_option_alone_is_a_change(self) -> None:
        for key in ("espn25_rosters", "honors_history", "trophy_room"):
            with self.subTest(option=key):
                panel = self.panel()
                box = panel._boxes()[key]
                self.assertTrue(box.isEnabled(), key)
                box.setChecked(True)
                self.app.processEvents()
                self.assertTrue(panel.has_work(), key)
                self.assertNotIn("Nothing is selected", panel.blocker(), key)
                self.assertTrue(panel.build_button.isEnabled(), panel.blocker())
                self.assertIn(box.text(), panel.selected_labels())

    def test_a_plain_copy_is_still_refused(self) -> None:
        panel = self.panel()
        self.assertFalse(panel.has_work())
        self.assertIn("Nothing is selected", panel.blocker())


class GameFixesFollowsBuildTests(unittest.TestCase):
    """Game Fixes and Build share one set of check boxes; the Build page owns the plan. A rule that fired on the other
    page while a copy was in flight used to be dropped, so Game Fixes showed unticked boxes the plan had ticked."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from mod_editor.gui.studio_qt import BrowseOnlyFacade, StudioMainWindow
        required = ROOT / "reports/assets/nfl2k5_team_select_card_inventory.json"
        if not required.exists():
            raise unittest.SkipTest(f"Missing asset: {required}")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        source = Path(self.tmp.name) / "retail.xiso.iso"
        source.write_bytes(b"x" * 4096)
        self.window = StudioMainWindow(eager_pages=True, facade=BrowseOnlyFacade(), offer_recovery=False)
        self.addCleanup(self.app.processEvents)
        self.addCleanup(self.window.deleteLater)
        self.build, self.fixes = self.window._build_panel, self.window._gameplay_patches_panel
        state = {key: "retail" for key in self.build._boxes()}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail")
        for panel in (self.build, self.fixes):
            panel.apply_state(state)
        self.app.processEvents()

    def view(self, keys):
        return ([self.build._boxes()[key].isChecked() for key in keys], [self.fixes.checks[key].isChecked() for key in keys])

    def test_ticking_scorebug_effects_on_game_fixes_shows_what_the_plan_ticks(self) -> None:
        keys = ("scorebug_runtime", "scorebug", "xbe_space")
        self.fixes.checks["scorebug_runtime"].setChecked(True)
        self.app.processEvents()
        build_view, fixes_view = self.view(keys)
        self.assertEqual(build_view, [True, True, True])          # the rule on Build ticks the scorebug and the space
        self.assertEqual(fixes_view, build_view)
        self.assertTrue(self.build.plan().xbe_space)
        # and the other way: untick on Game Fixes; the parents stay on Build (they may serve other options) and both agree
        self.fixes.checks["scorebug_runtime"].setChecked(False)
        self.app.processEvents()
        build_view, fixes_view = self.view(keys)
        self.assertEqual(fixes_view, build_view)

    def test_ticking_a_dependent_option_on_game_fixes_keeps_the_option_and_ticks_its_parent(self) -> None:
        """The settle used to refresh every Game Fixes box from Build in the middle of the user's own click: Game Fixes' rule
        ticked the parent first, the link copied it, the settle then reset the child the user had just ticked (its own copy
        was still to come), and the child ended unticked on both pages."""
        pairs = (("coverage_hitch_brake", "coverage_trail"), ("weekly_prep_cpu", "weekly_prep"),
                 ("weekly_prep_remember", "weekly_prep"), ("k128_roster_heap", "k128_memory"), ("k128_early", "k128_memory"))
        for child, parent in pairs:
            with self.subTest(child=child):
                for box in self.build._boxes().values():
                    box.setChecked(False)
                self.app.processEvents()
                self.fixes.checks[child].setChecked(True)
                self.app.processEvents()
                for key in (child, parent):
                    self.assertEqual(self.view((key,)), ([True], [True]), key)
                self.assertTrue(getattr(self.build.plan(), child))

    def test_a_rule_that_puts_the_box_back_shows_on_both_pages(self) -> None:
        """Unticking the extra patch space on Game Fixes while the scorebug effects need it: Build ticks it again, and Game
        Fixes has to show that too (the copy of the unticking and Build's answer are different values of one box)."""
        self.build._boxes()["scorebug_runtime"].setChecked(True)
        self.app.processEvents()
        self.assertEqual(self.view(("xbe_space",)), ([True], [True]))
        self.fixes.checks["xbe_space"].setChecked(False)
        self.app.processEvents()
        self.assertEqual(self.view(("xbe_space",)), ([True], [True]))

    def test_random_ticks_on_either_page_never_leave_the_pages_apart(self) -> None:
        import random
        shared = sorted(set(self.build._boxes()) & set(self.fixes.checks))
        rng = random.Random(3)           # the seed that found it in five steps
        for step in range(150):
            if rng.random() < 0.06:
                self.build.apply_preset(rng.choice(("softdrink_basic", "softdrink_advanced", "softdrink_experimental")))
            else:
                key = rng.choice(shared)
                box = rng.choice((self.build._boxes()[key], self.fixes.checks[key]))
                if not box.isEnabled():
                    continue
                box.setChecked(not box.isChecked())
            self.app.processEvents()
            apart = [(key, self.build._boxes()[key].isChecked(), self.fixes.checks[key].isChecked()) for key in shared
                     if self.build._boxes()[key].isChecked() != self.fixes.checks[key].isChecked()]
            self.assertEqual(apart, [], f"step {step}")


if __name__ == "__main__":
    unittest.main()
