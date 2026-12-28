"""Build page: gates toggles on the source's state, composes one BuildPlan."""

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

from mod_editor.core import mod_build  # noqa: E402
from dataclasses import replace  # noqa: E402  b81 integration: the modern-numbers equivalence
from mod_editor.core import nfl2k5_abilities_runtime as abilities_patch  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402
from nfl2k5_throw_tuning_test import _build_synthetic_xbe  # noqa: E402


class BuildPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_intro_trim_is_build_only_off_and_roundtrips_project_settings(self):
        panel = BuildPanel()
        try:
            self.assertEqual(panel.trim_intro_videos_check.text(), "Trim intro videos")
            self.assertFalse(panel.plan().trim_intro_videos)
            panel.trim_intro_videos_check.setEnabled(True)
            panel.trim_intro_videos_check.setChecked(True)
            self.assertTrue(panel.plan().trim_intro_videos)
            self.assertFalse(panel.plan().crib_reclaim)
            saved = panel.project_build_settings()
            panel.trim_intro_videos_check.setChecked(False)
            panel.restore_project_build_settings(saved)
            self.assertTrue(panel.plan().trim_intro_videos)
        finally:
            panel.deleteLater()

    def test_watermark_choice_survives_project_restore(self):
        panel=BuildPanel()
        try:
            self.assertEqual(panel.plan().scorebug_watermark,'auto')
            panel.scorebug_watermark_combo.setCurrentIndex(2)
            settings=panel.project_build_settings()
            self.assertEqual(settings['scorebug_watermark'],'off')
            panel.scorebug_watermark_combo.setCurrentIndex(0)
            panel.restore_project_build_settings(settings)
            self.assertEqual(panel.plan().scorebug_watermark,'off')
        finally:panel.deleteLater()

    def test_plain_project_allows_verified_copy_with_explicit_no_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'default.xbe'
            source.write_bytes(_build_synthetic_xbe())
            panel = BuildPanel()
            try:
                panel.apply_state(mod_build.inspect(source))
                panel.target_field.setText(str(Path(tmp) / 'plain.xbe'))
                self.assertEqual(panel.blocker(), '')
                self.assertTrue(panel.build_button.isEnabled())
                self.assertIn('Changes: none', panel.confirmation_text(panel.plan()))
            finally:
                panel.deleteLater()

    def test_final_archive_state_is_read_by_build_operation_and_consumed_without_gui_io(self):
        from unittest.mock import patch
        from PyQt5.QtWidgets import QMessageBox
        panel = BuildPanel(available={})
        try:
            plan = mod_build.BuildPlan('input.iso', 'output.iso')
            stale = {'path': 'output.iso', 'espn25_rosters': 'retail'}
            fresh = {'path': 'output.iso', 'espn25_rosters': 'applied'}
            receipt = {'target': 'output.iso', 'steps': [], 'result': stale}
            with patch.object(mod_build, 'build', return_value=receipt), \
                 patch('mod_editor.core.studio_inspection.inspect_source', return_value=fresh) as inspect:
                result = panel._build_operation(plan, lambda *args: None)
            inspect.assert_called_once_with(Path('output.iso'), marks_pack='')
            with patch('mod_editor.core.studio_inspection.inspect_source', side_effect=AssertionError('GUI disc read')), \
                 patch.object(panel, 'apply_state') as apply, \
                 patch.object(QMessageBox, 'information'):
                panel._done(result)
            apply.assert_called_once_with(fresh)
            self.assertNotIn('_build_panel_state', result)
        finally:
            panel.deleteLater()

    def test_a_real_disc_inspection_does_not_recurse_and_keeps_the_users_lock_choice(self) -> None:
        """Every real disc reports abilities rules v2 (model_version 2) even at retail, and the beta-63 refresh
        re-entered itself through set_abilities_lock_settings: RecursionError on every open. A retail disc must
        leave the lock boxes to the user; a disc with the rules installed dictates them."""

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            panel = BuildPanel()
            try:
                state = mod_build.inspect(source)
                retail = dict(state, abilities_settings={
                    "status": "retail", "abilities_off_week": None, "lock_right_stick": True,
                    "lock_special_moves": True, "lock_speedster": True, "model_version": 2,
                    "experimental": True, "runtime_witnessed": False})
                panel.apply_state(retail)   # recursed before the fix
                box = panel.abilities_lock_checks["abilities_lock_speedster"]
                box.setChecked(False)
                panel._refresh()
                self.assertFalse(box.isChecked(), "a retail disc must not overwrite the user's lock choice")
                self.assertFalse(panel.abilities_lock_settings()["lock_speedster"])
                applied = dict(retail, abilities_settings=dict(retail["abilities_settings"], status="applied",
                                                               lock_speedster=False, lock_right_stick=False))
                panel.apply_state(applied)
                self.assertFalse(panel.abilities_lock_checks["abilities_lock_right_stick"].isChecked())
                self.assertTrue(panel.abilities_lock_checks["abilities_lock_special_moves"].isChecked())
                # the Rosters page setter still reaches the boxes on a disc without the rules installed
                panel.apply_state(retail)
                panel.set_abilities_lock_settings({"lock_special_moves": False})
                self.assertFalse(panel.abilities_lock_checks["abilities_lock_special_moves"].isChecked())
                # and a retail inspection leaves every other box exactly as it was
                self.assertFalse(panel.abilities_lock_checks["abilities_lock_right_stick"].isChecked())
            finally:
                panel.deleteLater()
                self.app.processEvents()

    def test_state_gates_toggles_and_plan_reflects_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            panel = BuildPanel()
            try:
                panel.apply_state(mod_build.inspect(source))
                self.assertTrue(panel.catch_check.isEnabled())
                self.assertTrue(panel.draft_check.isEnabled())
                self.assertFalse(panel.scorebug_check.isEnabled())      # bare xbe: no mesh
                self.assertFalse(panel.build_button.isEnabled())        # no target, nothing ticked
                panel.target_field.setText(str(Path(tmp) / "out.xbe"))
                panel.throw_check.setChecked(True)
                panel.draft_check.setChecked(True)
                self.assertTrue(panel.build_button.isEnabled())
                plan = panel.plan()
                self.assertTrue(plan.throw and plan.draft_ai and not plan.catch_slider)
                self.assertEqual(plan.max_deep_yards, 80.0)
                # already-applied sources disable the toggle
                patched, _ = __import__("mod_editor.core.nfl2k5_draft_ai", fromlist=["apply"]).apply(source.read_bytes())
                applied = Path(tmp) / "applied.xbe"
                applied.write_bytes(patched)
                panel.apply_state(mod_build.inspect(applied))
                self.assertFalse(panel.draft_check.isEnabled())
                self.assertIn("draft AI: applied", panel.source_status.text())
            finally:
                panel.deleteLater()
                self.app.processEvents()




class PresetButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_presets_tick_only_what_the_source_can_take(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            panel = BuildPanel()
            panel.apply_state(mod_build.inspect(source))
            result = panel.apply_preset("softdrink_basic")
            plan = panel.plan()
            self.assertTrue(plan.throw and plan.realistic_flight and plan.catch_slider)
            self.assertFalse(plan.scorebug or plan.accel_ramp or plan.progression or plan.edge_rename
                             or plan.kick_rules or plan.overtime)
            self.assertIn("throw", result["applied"])
            # the synthetic XBE has no FG tables, so the power-only kick fix is skipped, never silently dropped
            self.assertIn("kick_power", result["skipped"])
            self.assertFalse(plan.kick_power)
            result = panel.apply_preset("softdrink_advanced")
            plan = panel.plan()
            self.assertTrue(plan.arc_by_distance)
            # Advanced leaves the unwitnessed scorebug off on every source.
            self.assertNotIn("scorebug", result["skipped"])
            self.assertFalse(panel.scorebug_check.isChecked())
            self.assertIn("position_pools", result["skipped"])
            self.assertIn("season_2026", result["skipped"])
            self.assertFalse(plan.scorebug)
            self.assertIn("not available", panel.preset_note.text())
            result = panel.apply_preset("softdrink_experimental")
            plan = panel.plan()
            # the synthetic XBE has neither the widescreen sites nor a disc: both experimental toggles are skipped, named
            self.assertIn("widescreen", result["skipped"])
            self.assertIn("kickoff_alignment", result["skipped"])
            self.assertFalse(plan.widescreen or plan.kickoff_alignment)
            self.assertTrue(plan.arc_by_distance and plan.accel_ramp)
            self.assertIn("not seen in the game yet", panel.preset_note.text())
            panel.deleteLater()
            self.app.processEvents()

    def test_preset_clears_a_leftover_move_lock_instead_of_refusing_the_build(self) -> None:
        """N35: a lock ticked before a preset used to survive it, so charge-stars-only made Make my disc refuse."""

        panel = BuildPanel()
        try:
            panel.abilities_lock_checks["abilities_lock_right_stick"].setChecked(True)
            panel.abilities_lock_checks["abilities_lock_special_moves"].setChecked(True)
            panel.apply_preset("softdrink_advanced")   # the SOFTDRINK presets clear both locks and turn charge stars-only on
            plan = panel.plan()
            self.assertFalse(plan.abilities_lock_right_stick)
            self.assertFalse(plan.abilities_lock_special_moves)
            self.assertTrue(plan.abilities_charge_stars_only)
            self.assertTrue(plan.abilities_lock_speedster)   # the separate Speedster lock keeps its preset value
            self.assertEqual(mod_build.validate_plan(plan), [])
            # the runtime that produces the user's refusal accepts the plan's settings unchanged
            abilities_patch.code_for(
                0x14DA000, abilities_off_week=plan.abilities_off_week,
                lock_right_stick=plan.abilities_lock_right_stick,
                lock_special_moves=plan.abilities_lock_special_moves,
                lock_speedster=plan.abilities_lock_speedster,
                right_stick_stars_only=plan.abilities_right_stick_stars_only,
                button_moves_stars_only=plan.abilities_button_moves_stars_only,
                charge_stars_only=plan.abilities_charge_stars_only,
                star_access=plan.abilities_star_access)
        finally:
            panel.deleteLater()
            self.app.processEvents()

class PresetPlanEqualsPresetTests(unittest.TestCase):
    """fx1: a GUI preset gives exactly mod_build.PRESETS[name], key for key (the Experimental preset used to tick
    historic teams in Quick Game through the classic teams cascade)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_every_preset_on_an_all_retail_source_is_the_preset_plan(self) -> None:
        import dataclasses
        from mod_editor.core import nfl2k5_espn_marks, nfl2k5_espn_wipes_boards
        from mod_editor.gui.build_panel_qt import ANNIVERSARY_DEPENDENCIES
        fields = {field.name for field in dataclasses.fields(mod_build.BuildPlan)}
        logo_art = {
            "espn_marks_2026": nfl2k5_espn_marks.available(),
            "espn_wipes_boards_2026": nfl2k5_espn_wipes_boards.available(),
        }
        for name, values in mod_build.PRESETS.items():
            with self.subTest(preset=name):
                panel = BuildPanel()
                try:
                    state = {key: "retail" for key in panel._boxes()}
                    state.update(path="retail.iso", container="xiso", throw=None,
                                 speed_threshold="retail")  # b780-cv5: a number row, not a check box, so not in _boxes()
                    panel.apply_state(state)
                    panel.historic_teams_quick_game_check.setChecked(True)   # a leftover choice the preset must clear
                    result = panel.apply_preset(name)
                    plan = panel.plan()
                    for key, want in values.items():
                        self.assertIn(key, fields)
                        got = getattr(plan, key)
                        if key in logo_art:
                            self.assertIs(want, name == "softdrink_experimental", key)
                            self.assertIs(got, want and logo_art[key], key)
                            self.assertIs(key in result["skipped"], want and not logo_art[key], key)
                            continue
                        if got == want:
                            continue
                        parents = ANNIVERSARY_DEPENDENCIES.get(key, ())
                        if want is True and any(values.get(parent) is False for parent in parents):
                            # a child whose parent the preset leaves off: mod_build needs both, so it never acts
                            self.assertIs(got, False, key)
                        elif key == "xbe_space" and values.get("scorebug_runtime"):
                            # the GUI ticks the space with the scorebug runtime; _apply_all takes either flag the same way
                            self.assertIs(got, True)
                        elif key == "modern_numbers":
                            # b81 modern numbers: the box is ticked for True or "modern" and clear for None, False or
                            # "retail"; the panel reads back True/False, which builds exactly what the preset builds
                            self.assertEqual(mod_build._modern_numbers_level(plan),
                                             mod_build._modern_numbers_level(replace(plan, modern_numbers=want)), name)
                        elif key == "franchise_economy" and values.get("sim_qb_injuries") == "realistic":
                            # b82: the page checks what simulated injuries need at once; the build adds it by itself
                            built, _note = mod_build._with_qb_floor_needs(replace(plan, franchise_economy=want))
                            self.assertIs(built.franchise_economy, got, name)
                        elif key == "modern_everbank_construction" and not values.get("modern_everbank"):
                            self.assertIs(got, False)              # it says which form of a stadium this preset leaves off
                        elif key == "indicator_names_folder" and values.get("indicator_names_style") == "retail":
                            # the folder is read only for a non-retail label style
                            self.assertEqual(plan.indicator_names_style, "retail")
                        else:
                            self.fail(f"{name}: {key} is {got!r}, the preset says {want!r}")
                    self.assertFalse(plan.historic_teams_quick_game)   # b76-h1: every preset keeps the 2004 menus
                    self.assertNotIn(" requires: ", panel.blocker())   # no dependency refusal after a preset
                finally:
                    panel.deleteLater()
                    self.app.processEvents()

    def test_older_depth_locks_are_an_upgrade_not_a_disabled_box(self) -> None:
        """fx1 (review pr68 #4): revision 1/2 locks read "legacy"; the box was disabled with no badge or listing."""
        panel = BuildPanel()
        try:
            state = {key: "retail" for key in panel._boxes()}
            state.update(path="b776.iso", container="xiso", throw=None, depth_locks="legacy")
            panel.apply_state(state)
            self.assertTrue(panel.depth_locks_check.isEnabled())
            self.assertFalse(panel.depth_locks_check.isChecked())
            self.assertEqual(panel._badges["depth_locks"].text(), "Needs update")
            self.assertIn("depth locks: older revision (needs update)", panel.source_status.text())
            panel.depth_locks_check.setChecked(True)
            self.assertTrue(panel.plan().depth_locks)
        finally:
            panel.deleteLater()
            self.app.processEvents()

    def test_beta79_catch_slider_and_cornerback_credit_are_upgrades_not_disabled_boxes(self) -> None:
        """b780 rev1: on a v0.8 disc both read "previous" and the build upgrades them in place, but their boxes were
        disabled with no badge or listing (the depth-locks case above)."""
        panel = BuildPanel()
        try:
            state = {key: "retail" for key in panel._boxes()}
            state.update(path="v08.iso", container="xiso", throw=None, catch_slider="previous", sim_cb_tackles="previous",
                         sim_rb_injuries="previous")   # b780 db2: the beta-79 RB injury guard (no fullback rule)
            panel.apply_state(state)
            for key, box, name in (("catch_slider", panel.catch_check, "catching slider"),
                                   ("sim_cb_tackles", panel.sim_cb_tackles_check, "cornerback tackle credit"),
                                   ("sim_rb_injuries", panel.sim_rb_injuries_check, "simulated RB injuries")):
                with self.subTest(key=key):
                    self.assertTrue(box.isEnabled())
                    self.assertFalse(box.isChecked())
                    self.assertEqual(panel._badges[key].text(), "Needs update")
                    self.assertIn(f"{name}: older revision (needs update)", panel.source_status.text())
                    box.setChecked(True)
                    self.assertTrue(getattr(panel.plan(), key))
        finally:
            panel.deleteLater()
            self.app.processEvents()

    def test_preset_hands_the_rosters_page_its_lock_values(self) -> None:
        panel = BuildPanel()
        try:
            seen = []
            panel.abilities_locks_changed.connect(seen.append)
            panel.abilities_lock_checks["abilities_lock_right_stick"].setChecked(True)
            seen.clear()
            panel.apply_preset("softdrink_advanced")
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[-1], panel.abilities_lock_settings())
        finally:
            panel.deleteLater()
            self.app.processEvents()


class IntegrationBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def panel(self):
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel._boxes()}
        state.update(path="retail.iso", container="xiso", throw=None)
        panel.apply_state(state)
        return panel

    def test_beta62_optins_flight_exclusion_hires_summary_and_preset_reset(self):
        panel = self.panel()
        panel.hires_folder_field.setText("my Hi-res")
        panel.hires_scale_combo.setCurrentIndex(1)
        keys = ("all_stadiums", "team_names_2026", "coverage_slider", "scramble_tuning",
                "flatter_deep_ball", "chop_block_toggle", "hires_pack")
        for key in keys:
            box = panel._boxes()[key]
            self.assertTrue(box.isEnabled(), key)
            self.assertLessEqual(len(box.text()), 60)
            box.setChecked(True)
        plan = panel.plan()
        self.assertTrue(all(getattr(plan, key) for key in keys))
        self.assertTrue(plan.throw)
        self.assertEqual(plan.max_deep_yards, 80)
        self.assertFalse(plan.realistic_flight or plan.arc_by_distance or plan.arc)
        self.assertEqual((plan.hires_folder, plan.hires_scale, plan.hires_target),
                         ("my Hi-res", 1, "xemu-64"))
        self.assertIn("my Hi-res", " ".join(panel.selected_labels()))
        self.assertFalse(panel.hires_target_combo.model().item(1).isEnabled())
        details = panel._team_names_details()
        self.assertIn("St. Louis Rams (STL) / Los Angeles Rams (LAR)", details)
        self.assertIn("Washington Redskins (WAS) / Washington Commanders (WAS)", details)
        self.assertIn("ARZ-pb.iff, SD-pb.iff, OAK-pb.iff, STL-pb.iff", details)
        self.assertNotIn("Cmdrs", details)
        panel.arc_by_distance_check.setChecked(True)
        self.assertFalse(panel.plan().flatter_deep_ball)
        for preset in mod_build.PRESETS:
            panel.apply_preset(preset)
            self.assertTrue(all(getattr(panel.plan(), key) is False for key in keys))
            self.assertEqual(panel.plan().hires_folder, "my Hi-res")
            self.assertEqual(panel.plan().hires_scale, 1)

    def test_team_identity_facade_uses_2026_names_and_rechecks_staged_values(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from mod_editor.gui.studio_qt import _EmbeddedOperationGuardedHost
        from mod_editor.core import nfl2k5_team_names_2026 as names
        from mod_editor.core.nfl2k5_text_catalog import Nfl2k5TextCatalog, RosterTeam
        assets = [SimpleNamespace(asset_id=f"nfl2k5.text.rost.5.{c['domain']}.{c['team_index']}.{c['field']}",
                                  value=c['retail'], label=c['field']) for c in names.cells()]
        fields = tuple((key, f"nfl2k5.text.rost.5.team.23.{key}") for key in ('city','nickname','abbreviation'))
        team = RosterTeam('rams', 5, 'Roster', False, 23, 'St. Louis Rams', '23', fields, True, '')
        catalog = Nfl2k5TextCatalog((), assets, (team,), (), ())
        staged = {a.asset_id:a.value for a in assets}
        raw = SimpleNamespace(text_catalog_snapshot=lambda _:catalog,
                              text_value=lambda a:staged[a if isinstance(a,str) else a.asset_id],
                              replace_text=Mock())
        enabled = [True]
        facade = _EmbeddedOperationGuardedHost(raw, requester='text', require_mutation_admission=lambda *_:None,
                                               team_names_enabled=lambda:enabled[0])
        asset_id = dict(fields)['city']
        self.assertEqual(facade.text_value(asset_id), 'Los Angeles')
        self.assertEqual(facade.text_catalog_snapshot(None).teams[0].display_name, 'Los Angeles Rams')
        self.assertEqual(catalog.teams[0].display_name, 'St. Louis Rams')
        # u3: the team code is renamed too (the XBE key paths keep the lookups); the nickname is unchanged.
        self.assertEqual(facade.text_value(dict(fields)['abbreviation']), 'LAR')
        self.assertEqual(facade.text_value(dict(fields)['nickname']), 'Rams')
        with self.assertRaisesRegex(ValueError,'Turn off'):
            facade.replace_text(asset_id,'Manual',None)
        raw.replace_text.assert_not_called()
        enabled[0] = False
        self.assertEqual(facade.text_value(asset_id), 'St. Louis')
        staged[asset_id] = 'Manual'
        enabled[0] = True
        with self.assertRaisesRegex(ValueError, 'manual edit'):
            facade.text_value(asset_id)
        staged[asset_id] = 'St. Louis'
        self.assertEqual(facade.text_value(asset_id), 'Los Angeles')

    def test_music_size_preview_includes_staging_and_rejects_stale_selection(self):
        panel = self.panel()
        panel.music_library_field.setText("my-library.json")
        panel._music_preview_identity = ("retail.iso", "my-library.json")
        result = {"layout": {"image_size": 1200}, "scratch_bytes": 1600, "source_size": 1000}
        panel._music_preview_done(result)
        self.assertIn("1,200 bytes", panel.music_preview_label.text())
        self.assertIn("2,600 bytes", panel.music_preview_label.text())
        self.assertFalse(panel.cancel_button.isEnabled())
        panel.music_library_field.setText("another-library.json")
        panel._music_preview_done(result)
        self.assertIn("Preview again", panel.music_preview_label.text())

    def test_experimental_flags_roundtrip_and_clear_on_preset_switch(self):
        plan = mod_build.BuildPlan("source.iso", "copy.iso", xbe_space=True, kickoff_relocated=True)
        for name, season, cap, screen in (("softdrink_experimental", True, True, "D"),
                                         ("softdrink_advanced", False, False, None),
                                         ("softdrink_basic", False, False, None)):
            plan = mod_build.apply_preset(plan, name)
            restored = mod_build.BuildPlan("source.iso", "copy.iso", **plan.to_recipe())
            self.assertEqual((restored.season_cap, restored.guardian_cap, restored.screen_timing),
                             (season, cap, screen))
            self.assertFalse(restored.xbe_space or restored.kickoff_relocated)
        for key, value in (("guardian_cap", True), ("screen_timing", "A")):
            self.assertFalse(mod_build.BuildPlan("s", "t", **{key: value}).wants_xbe_patch())

    def test_each_checkbox_reaches_plan_and_work_predicate(self):
        panel = self.panel()
        for key in ("season_cap", "guardian_cap", "screen_timing", "xbe_space", "kickoff_relocated", "depth_locks"):
            box = panel._boxes()[key]
            self.assertTrue(box.isEnabled(), key)
            box.setChecked(True)
            self.assertEqual(getattr(panel.plan(), key), "D" if key == "screen_timing" else True)
            self.assertTrue(panel.has_work(), key)
            box.setChecked(False)
        self.assertFalse(panel.has_work())

    def test_screen_level_change_preserves_other_choices_and_detects_foreign_level(self):
        from unittest.mock import patch
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        for panel in (self.panel(), GameplayPatchesPanel()):
            self.addCleanup(panel.deleteLater)
            boxes = panel._boxes() if isinstance(panel, BuildPanel) else panel.checks
            state = {key: "retail" for key in boxes}
            state.update(path="retail.iso", container="xiso", throw=None)
            panel.apply_state(state)
            boxes["season_cap"].setChecked(True)
            boxes["screen_timing"].setChecked(True)
            with patch.object(mod_build, "inspect_screen_timing", return_value={"status":"retail", "level":"A", "books":[]}) as inspect:
                panel.screen_timing_combo.setCurrentText("A")
                inspect.assert_called_once_with("retail.iso", "A")
            self.assertTrue(panel.plan().season_cap)
            self.assertEqual(panel.plan().screen_timing, "A")
            with patch.object(mod_build, "inspect_screen_timing", return_value={"status":"foreign", "level":"B", "books":[]}):
                panel.screen_timing_combo.setCurrentText("B")
            self.assertFalse(boxes["screen_timing"].isEnabled())
            self.assertIsNone(panel.plan().screen_timing)
            self.assertTrue(panel.plan().season_cap)

    def test_screen_invalid_levels_refuse_before_copy(self):
        from unittest.mock import patch
        for level in (True, False, "", "E", 1):
            with patch.object(mod_build.shutil, "copyfile") as copy:
                with self.assertRaisesRegex(ValueError, "screen_timing"):
                    mod_build._build(mod_build.BuildPlan("s", "t", screen_timing=level))
                copy.assert_not_called()

    def test_image_only_features_are_gated_but_season_cap_accepts_xbe(self):
        panel = self.panel()
        state = {key: "retail" for key in panel._boxes()}
        state.update(path="default.xbe", container="xbe", throw=None)
        panel.apply_state(state)
        self.assertTrue(panel.season_cap_check.isEnabled())
        for key in ("guardian_cap", "screen_timing", "xbe_space", "kickoff_relocated"):
            self.assertFalse(panel._boxes()[key].isEnabled(), key)

    def test_modern_defense_shortcut_deduplicates_explicit_choice(self):
        panel = self.panel()
        self.assertEqual(panel.plan().playbook_packs, ())
        panel._add_modern_defense_pack()
        panel._add_modern_defense_pack()
        self.assertEqual(len(panel.plan().playbook_packs), 1)
        self.assertTrue(panel.plan().playbook_packs[0].endswith("softdrink_modern_defense.2k5book"))


if __name__ == "__main__":
    unittest.main()
