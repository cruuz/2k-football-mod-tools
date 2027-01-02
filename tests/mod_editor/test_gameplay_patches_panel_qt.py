"""Gameplay Patches page: gates each executable patch on the source state, composes a BuildPlan."""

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
from mod_editor.gui.gameplay_patches_panel_qt import NEEDS_IMAGE, PATCHES, GameplayPatchesPanel  # noqa: E402
from nfl2k5_throw_tuning_test import _build_progression_xbe as _build_synthetic_xbe   # every gameplay patch reads retail on it  # noqa: E402


class GameplayPatchesPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_three_patches_with_explanations_and_gating(self) -> None:
        self.assertEqual([k for k, _l, _e in PATCHES], ['catch_slider', 'accel_ramp', 'momentum', 'momentum_contact', 'team_names_2026', 'keep_washington_redskins', 'coverage_slider', 'scramble_tuning', 'chop_block_toggle', 'flatter_deep_ball', 'all_stadiums', 'music_shuffle', 'practice_squad_screen', 'abilities', 'qb_spy', 'defensive_try', 'zone_drop_cap', 'draft_ai', 'returner_fix', 'progression', 'team_column', 'kick_rules', 'dynamic_kickoff', 'overtime', 'camera', 'position_row', 'probowl_order', 'penalties', 'uniform_choice', 'kick_laces', 'punter_holder', 'prospect_names', 'franchise_practice', 'player_star', 'position_pools', 'depth_roles', 'depth_chart_rows', 'practice_squad', 'xbe_space', 'kickoff_relocated', 'helmet_finish', 'screen_timing', 'music_policy', 'music_unlock', 'music_userlist', 'scorebug', 'scorebug_runtime', 'guardian_cap', 'season_cap', 'depth_locks', 'espn25_plan', 'espn25_rosters', 'load_user_team_guard', 'weather_plan', 'weather_haze', 'cpu_scrambles', 'momentum_collisions', 'read_option_runtime', 'screen_hooks', 'coverage_trail', 'coverage_hitch_brake', 'franchise_edit_player', 'cpu_money_downs', 'accelerated_clock', 'coach_ai', 'playbook_pair', 'deep_zone_facing', 'deep_zone_bail', 'weekly_prep', 'weekly_prep_cpu', 'weekly_prep_remember', 'franchise_2026_rules', 'senior_bowl', 'guardian_overlay', 'my_career', 'franchise_autosave', 'crib_reclaim', 'modern_naming', 'reserves_16', 'created_teams_extra', 'coin_defer', 'decided_clock', 'historic_teams_quick_game', 'kickoff_return_blocking', 'espn25_more_moments', 'k128_memory', 'k128_roster_heap', 'k128_early', 'letter_grades', 'honors_page'])
        new_help = {
            "uniform_choice": ("choice form", "Build also offers rule", "Controller Assign",
                               "exhibition Team Select", "retail Cowboys rule", "UNWITNESSED"),
            "load_user_team_guard": ("own coaching gameplan", "shared franchises", "saved CPU or human control"),
            "weather_plan": ("Edits temperature", "new franchise"),
            "weather_haze": ("0.8 to 1.0", "Does not force fog"),
            "cpu_scrambles": ("0.25 to 0.3125", "per game are not established"),
            "coin_defer": ("240 of 272", "You then get the ball first", "never kicks off the second half"),
            "decided_clock": ("your selected margin", "not mathematical elimination"),
            # hf812: seen in running games; the text says what a player sees and where the switch is
            "accelerated_clock": ("count down quickly", "never in no huddle", "Options > Game Options"),
            "scorebug_runtime": ("one PNG and JSON design", "Preview it over a screenshot", "Requires Scorebug and a disc image"),
            # b773 lg2: the letter grades option states its scale and its Studio behaviour directly.
            "letter_grades": ("2K scale", "The Studio keeps numeric ratings", "Off in every preset"),
        }
        for key, _label, explanation in PATCHES:
            # These job captions describe their retail constraints directly;
            # the older rows use literal Retail/Patch headings.
            for phrase in new_help.get(key, ("Retail", "Patch")):
                self.assertIn(phrase, explanation, key)
            if key in new_help and key not in ("coin_defer", "load_user_team_guard", "accelerated_clock"):
                self.assertIn("unwitnessed", explanation.lower(), key)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            panel = GameplayPatchesPanel()
            try:
                panel.apply_state(mod_build.inspect(source))
                # the throw-tuning synthetic XBE models every cave site but not the camera preset
                # table, the dry-weather coefficient, the Edit Player row lists, the Pro Bowl tab list, the penalty curves or the held-ball hook, so those toggles must gate
                # themselves off as "foreign" there
                for key, check in panel.checks.items():
                    if key == "depth_roles":          # lives in the playbooks: a bare default.xbe cannot take it
                        self.assertFalse(check.isEnabled(), key)
                        self.assertIn("Full disc required", check.toolTip())
                        continue
                    # b778-pg1: progression's native career sites (0x2BE0F0, 0xE6488, 0xE63C8, 0xACEDE0) are not modelled
                    if key in ("load_user_team_guard", "weather_haze", "chop_block_toggle", "depth_locks", "music_policy", "music_unlock", "music_userlist", "camera", "kick_rules", "overtime", "position_row", "probowl_order", "penalties", "uniform_choice", "helmet_finish", "kick_laces", "punter_holder", "prospect_names", "dynamic_kickoff", "depth_chart_rows", "franchise_practice", "practice_squad", "player_star", "progression"):
                        self.assertFalse(check.isEnabled(), key)
                        self.assertIn("Haze reader unavailable; choose a supported USA source"
                                      if key == "weather_haze" else "Not recognized by this Studio", check.toolTip())
                    elif key in NEEDS_IMAGE:
                        self.assertFalse(check.isEnabled(), key)  # disc-only change on a loose executable
                    else:
                        self.assertTrue(check.isEnabled(), key)
                self.assertFalse(panel.write_button.isEnabled())
                panel.target_field.setText(str(Path(tmp) / "out.xbe"))
                panel.checks["draft_ai"].setChecked(True)
                self.assertTrue(panel.write_button.isEnabled())
                plan = panel.plan()
                self.assertTrue(plan.draft_ai and not plan.catch_slider and not plan.throw)
                self.assertEqual(plan.uniform_choice, "")
                panel.checks["uniform_choice"].setChecked(True)
                self.assertEqual(panel.plan().uniform_choice, "choice")
            finally:
                panel.deleteLater()
                self.app.processEvents()

    def test_keep_redskins_box_is_ticked_only_on_a_disc_that_already_keeps_them(self) -> None:
        """b81 W4: the Gameplay Patches page offers the same Keep Washington Redskins box as Build."""
        panel = GameplayPatchesPanel()
        try:
            base = {"path": "/tmp/keep-redskins.xiso.iso", "container": "xiso", "team_names_2026": "retail"}
            panel.apply_state({**base, "keep_washington_redskins": "retail"})
            check = panel.checks["keep_washington_redskins"]
            self.assertTrue(check.isEnabled())
            self.assertFalse(check.isChecked())
            check.setChecked(True)
            self.assertTrue(panel.plan().keep_washington_redskins)
            panel.apply_state({**base, "keep_washington_redskins": "applied"})
            self.assertTrue(check.isChecked())
            self.assertFalse(check.isEnabled())
            self.assertIn("already keeps Washington as the Redskins", check.toolTip())
            # a loose default.xbe cannot carry the team-name edits, so the box says so instead of writing them
            panel.apply_state({"path": "/tmp/default.xbe", "container": "xbe",
                               "keep_washington_redskins": "n/a"})
            self.assertFalse(check.isEnabled())
            self.assertIn("Not recognized by this Studio", check.toolTip())
        finally:
            panel.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
