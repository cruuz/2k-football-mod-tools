"""b81 stream-redskins W4: keep Washington's retail Redskins identity (12/3).

The option is a build choice: ``BuildPlan.keep_washington_redskins`` (default False). When it is on, every layer
that would turn the retail Redskins into the 2026 Commanders leaves Washington as retail: names and menu colours,
the league-project artwork, the venue/board/fan/kit writers, the menu helmet and the booth routing. These tests read
the repository and small synthetic resources; the built-disc proof lives in the lane's REPORT.md.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_build_settings as settings  # noqa: E402
from mod_editor.core import modpack_sources  # noqa: E402
from mod_editor.core import nfl2k5_keep_redskins as keep  # noqa: E402
from mod_editor.core import nfl2k5_team_names_2026 as names  # noqa: E402
from mod_editor.core import nfl2k5_modern_venues_2026 as venues  # noqa: E402
from mod_editor.core import nfl2k5_board_kit as boards  # noqa: E402
from mod_editor.core import nfl2k5_modern_fans as fans  # noqa: E402
from mod_editor.core import nfl2k5_kit_fixes_2026 as kits  # noqa: E402
from mod_editor.core import nfl2k5_stale_speech as speech  # noqa: E402
from mod_editor.core import nfl2k5_stadium_welcome as welcome  # noqa: E402
from mod_editor.core import nfl2k5_scorebug_exact as scorebug  # noqa: E402
from mod_editor.core import nfl2k5_build_service as service  # noqa: E402
from tests.mod_editor.test_nfl2k5_team_names_2026 import synthetic_resource  # noqa: E402

RETAIL_PACK = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted")) / "ESPN NFL 2K5 (USA)" / "vc_53450030/0"


class PlanFlagTests(unittest.TestCase):
    def test_default_is_off_and_the_plan_field_is_boolean(self):
        plan = mod_build.BuildPlan("in.iso", "out.iso")
        self.assertIs(plan.keep_washington_redskins, False)
        checked = dataclasses.replace(plan, keep_washington_redskins=True)
        self.assertEqual(mod_build.validate_plan(checked), [])
        with self.assertRaisesRegex(ValueError, "keep_washington_redskins must be boolean"):
            mod_build.validate_plan(dataclasses.replace(plan, keep_washington_redskins="yes"))

    def test_every_preset_keeps_the_flag_off(self):
        self.assertTrue(mod_build.PRESETS)
        for name, preset in mod_build.PRESETS.items():
            self.assertIn(name, mod_build.PRESETS)
            self.assertIs(preset.get("keep_washington_redskins", False), False, name)

    def test_feature_keys_and_the_saved_recipe_carry_the_option(self):
        self.assertIn("keep_washington_redskins", settings.FEATURE_KEYS)
        plan = modpack_sources.build_plan({"preset": "softdrink_basic",
                                           "overrides": {"keep_washington_redskins": True}})
        self.assertIs(plan.keep_washington_redskins, True)
        plan = modpack_sources.build_plan({"preset": "softdrink_advanced", "overrides": {}})
        self.assertIs(plan.keep_washington_redskins, False)

class BuildPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_the_checkbox_is_off_tickable_and_roundtrips_through_a_project(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        try:
            panel.apply_state({"container": "xiso", "path": "/tmp/keep-washington.iso",
                               "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                               "keep_washington_redskins": "retail"})
            self.assertTrue(panel.keep_washington_redskins_check.isEnabled())
            self.assertFalse(panel.keep_washington_redskins_check.isChecked())
            self.assertFalse(panel.plan().keep_washington_redskins)
            panel.keep_washington_redskins_check.setChecked(True)
            self.assertTrue(panel.plan().keep_washington_redskins)
            saved = panel.project_build_settings()
            panel.keep_washington_redskins_check.setChecked(False)
            panel.restore_project_build_settings(saved)
            self.assertTrue(panel.keep_washington_redskins_check.isChecked())
        finally:
            panel.deleteLater()

    def test_a_disc_that_already_keeps_the_redskins_ticks_the_box_off_the_rebuild(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        try:
            panel.apply_state({"container": "xiso", "path": "/tmp/keep-washington.iso",
                               "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                               "keep_washington_redskins": "applied"})
            self.assertTrue(panel.keep_washington_redskins_check.isChecked())
            self.assertFalse(panel.keep_washington_redskins_check.isEnabled())
            self.assertTrue(panel.plan().keep_washington_redskins)
            panel.apply_state({"container": "xiso", "path": "/tmp/keep-washington.iso",
                               "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                               "keep_washington_redskins": "retail"})
            self.assertFalse(panel.keep_washington_redskins_check.isChecked())
            self.assertTrue(panel.keep_washington_redskins_check.isEnabled())
        finally:
            panel.deleteLater()

    def test_the_build_panel_plan_and_gate_follow_the_box_not_the_source_text(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        try:
            state = {"container": "xiso", "path": "/tmp/keep-washington.iso",
                     "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                     "keep_washington_redskins": "retail"}
            panel.apply_state(state)
            panel.keep_washington_redskins_check.setChecked(True)
            self.assertTrue(panel.plan().keep_washington_redskins)
            self.assertEqual(panel.plan().to_recipe()["keep_washington_redskins"], True)
            panel.apply_state({**state, "keep_washington_redskins": "n/a"})      # the image gate resets and disables it
            self.assertFalse(panel.keep_washington_redskins_check.isEnabled())
            self.assertFalse(panel.keep_washington_redskins_check.isChecked())
            self.assertFalse(panel.plan().keep_washington_redskins)
            # a bare default.xbe cannot carry the option either
            panel.apply_state({**state, "container": "xbe"})
            self.assertFalse(panel.keep_washington_redskins_check.isEnabled())
        finally:
            panel.deleteLater()


class NamesGateTests(unittest.TestCase):
    def test_keep_washington_manifest_leaves_team_25_retail_and_the_others_2026(self):
        default = names.manifest()
        kept = names.manifest(keep_washington=True)
        washington = next(t for t in default["teams"] if t["index"] == keep.WASHINGTON_TEAM_INDEX)
        self.assertNotEqual(washington["retail"], washington["written"])
        kept_washington = next(t for t in kept["teams"] if t["index"] == keep.WASHINGTON_TEAM_INDEX)
        self.assertEqual(kept_washington["written"], kept_washington["retail"])
        changed_elsewhere = next(t for t in kept["teams"] if t["index"] == 8)
        self.assertNotEqual(changed_elsewhere["retail"], changed_elsewhere["written"])
        self.assertEqual({cell["team_index"] for cell in names.cells(kept)}, {7, 8, 22, 23})

    def test_keeping_washington_writes_retail_redskins_and_reads_back(self):
        resource = synthetic_resource()
        after, receipt = names.apply(resource, keep_washington=True)
        self.assertEqual(names.status(after, keep_washington=True), "applied")
        self.assertNotIn(keep.WASHINGTON_TEAM_INDEX, {row["team"] for row in receipt["teams"]})
        self.assertIn(b"R\x00e\x00d\x00s\x00k\x00i\x00n\x00s\x00", after)
        self.assertNotIn(b"C\x00o\x00m\x00m\x00a\x00n\x00d\x00e\x00r\x00s\x00", after)
        # the default conversion is what today's build does; a kept ROST is a foreign state to it
        self.assertEqual(names.status(after), "foreign")
        self.assertEqual(names.status(resource), "retail")

    def test_xbe_sites_skip_the_washington_nickname_alias_and_colour_row(self):
        labels = {row[0] for row in names.xbe_sites(keep_washington=True)}
        self.assertNotIn("espn25_nickname_compare", labels)
        self.assertNotIn("espn25_alias_helper", labels)
        self.assertNotIn("menu_colours.29", labels)
        self.assertIn("menu_colours.28", labels)
        self.assertIn("schedule_codes", labels)

    def test_the_modern_form_puts_only_washingtons_colour_row_back(self):
        kept = names.xbe_sites(keep_washington=True)
        modern = names.xbe_sites(keep_washington=True, washington_colours=True)
        full = {row[0]: row for row in names.xbe_sites()}
        self.assertEqual([row for row in modern if row not in kept], [full["menu_colours.29"]])
        self.assertEqual([row for row in kept if row not in modern], [])
        self.assertIn(bytes.fromhex("14145aff"), full["menu_colours.29"][3])       # 5A1414, the 2026 burgundy
        self.assertIn(bytes.fromhex("12b6ffff"), full["menu_colours.29"][3])       # FFB612, the 2026 gold


class ProjectFilterTests(unittest.TestCase):
    def test_the_predicate_names_washington_identity_and_never_san_francisco(self):
        self.assertTrue(keep.is_washington_edit({"kind": "torso", "asset_code": "29"}))
        self.assertTrue(keep.is_washington_edit({"kind": "p8_texture", "asset_id": "p8:3859:logo"}))
        self.assertTrue(keep.is_washington_edit({"kind": "p8_texture", "asset_id": "p8:53:pdalogo"}))   # outer 53 is Washington's
        self.assertTrue(keep.is_washington_edit({"kind": "unif_color", "selector": "29H9"}))
        self.assertFalse(keep.is_washington_edit({"kind": "p8_texture", "asset_id": "p8:3829:splayer"}))
        self.assertFalse(keep.is_washington_edit({"kind": "unif_color", "selector": "25H0"}))
        self.assertFalse(keep.is_washington_edit({"kind": "player_portrait", "asset_code": "29"}))
        self.assertFalse(keep.is_washington_edit({"kind": "live_face", "asset_code": "29"}))

    def test_the_project_filter_drops_only_washington_edits(self):
        edits = [{"kind": "torso", "asset_code": "29"}, {"kind": "torso", "asset_code": "28"},
                 {"kind": "p8_texture", "asset_id": "p8:53:pdalogo"},
                 {"kind": "p8_texture", "asset_id": "p8:3829:logo"}]
        kept = keep.filter_project_edits(edits, keep_washington=True)
        self.assertEqual(len(kept), 2)
        self.assertEqual(kept[0]["asset_code"], "28")
        self.assertEqual(kept[1]["asset_id"], "p8:3829:logo")  # San Francisco is not Washington
        self.assertEqual(len(keep.filter_project_edits(edits, keep_washington=False)), 4)

    def test_the_service_filters_the_staged_recipe_only_when_asked(self):
        source = {"schema": service.PROJECT_SCHEMA, "purpose": "test",
                  "edits": [{"kind": "torso", "asset_code": "29"},
                            {"kind": "torso", "asset_code": "28"}]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            path.write_text(json.dumps(source), encoding="utf-8")
            stage = Path(temp) / "stage"
            stage.mkdir()
            filtered, _ = service.Nfl2k5BuildService._project_path(path, stage, edit_filter=keep.is_washington_edit)
            kept = json.loads(filtered.read_text(encoding="utf-8"))["edits"]
            self.assertEqual([row["asset_code"] for row in kept], ["28"])


class VenueGateTests(unittest.TestCase):
    def test_venue_renames_keep_washingtons_name_and_still_rename_others(self):
        default, kept = venues.renames(), venues.renames(keep_washington=True)
        self.assertEqual(default["s29"]["rename"]["name"], "Northwest Stadium")
        self.assertEqual(kept["s29"]["rename"], {"location": "Landover, MD"})   # today's town, the club's old name
        self.assertEqual({k: v for k, v in default.items() if k != "s29"}, {k: v for k, v in kept.items() if k != "s29"})

    def test_venue_art_skips_the_washington_bundles(self):
        art = {"venues": {}, "league": {"mark": "x"}}
        default = [prefix for prefix, _team in venues.venues_to_write(art)]
        kept = [prefix for prefix, _team in venues.venues_to_write(art, keep_washington=True)]
        self.assertIn("s29", default)
        self.assertNotIn("s29", kept)
        self.assertEqual(set(default) - {"s29"}, set(kept))

    def test_board_kit_keeps_washington_as_it_is_and_boards_other_stadiums(self):
        states = {"s29dd.iff": "retail", "s27dd.iff": "retail"}
        default = boards.plan_venues(states)
        kept = boards.plan_venues(states, keep_washington=True)
        self.assertIn("s29", default["write"])
        self.assertIn("s27", kept["write"])
        self.assertEqual(kept["skip"]["s29"]["kind"], "kept")
        self.assertTrue(any("Washington" in line for line in boards.skip_notes(kept)))

    def test_fans_drop_only_washington_and_keep_the_other_crowd_scenes(self):
        document = fans.pins()
        default = fans.document(document)
        kept = fans.document(document, keep_washington=True)
        self.assertEqual(len({p["team"] for p in default["parts"]}), 32)
        self.assertTrue(default["scenes"])
        self.assertNotIn("WAS", {p["team"] for p in kept["parts"]})
        self.assertEqual({scene.get("team") for scene in kept["scenes"]},
                         {scene.get("team") for scene in default["scenes"]} - {"WAS"})
        self.assertIn("KC", {scene.get("team") for scene in kept["scenes"]})  # another club's close-ups stay
        self.assertEqual(len(kept["parts"]), len(default["parts"]) - len([p for p in default["parts"] if p["team"] == "WAS"]))
        # the build plans, writes and reads back through the same document: filtering twice must not refuse it
        again = fans.document(kept, keep_washington=True)
        self.assertEqual({(p["outer_id"], p["chunk_index"]) for p in again["parts"]},
                         {(p["outer_id"], p["chunk_index"]) for p in kept["parts"]})
        self.assertEqual(again["scenes"], kept["scenes"])

    def test_kit_fixes_skip_the_washington_selectors(self):
        default, kept = kits.selectors(), kits.selectors(keep_washington=True)
        self.assertIn("29H0", default)
        self.assertIn("29A0", default)
        self.assertFalse([s for s in kept if s.startswith("29")])
        self.assertEqual({s for s in default if not s.startswith("29")}, set(kept))
        self.assertEqual([r["selector"] for r in kits._sideline_rows() if r["selector"].startswith("29")], ["29A9"])
        rows = kits._sideline_rows(keep_washington=True)
        self.assertFalse([row for row in rows if row["selector"].startswith("29")])


class SpeechGateTests(unittest.TestCase):
    def _facts(self):
        return {"rows": {29: "Northwest Stadium"}, "season_2026": True,
                "teams": {29: {"nickname": "Redskins", "city": "Washington", "coach": "Gibbs"}}}

    def test_speech_routing_leaves_washington_when_kept(self):
        default = speech.decide(self._facts())
        kept = speech.decide(self._facts(), keep_washington=True)
        self.assertIn(29, default[38506])
        self.assertIn(29, default[38800])
        self.assertNotIn(29, kept.get(38506, {}))
        self.assertNotIn(29, kept.get(38800, {}))
        self.assertEqual(kept.get(38506, {}).keys() - {29}, default.get(38506, {}).keys() - {29})

    def test_welcome_keeps_the_retail_washington_stadium(self):
        stadiums = {29: "Northwest Stadium", 30: "New Cleveland Stadium"}
        self.assertEqual(welcome.stale_rows(stadiums), [29, 30])
        self.assertEqual(welcome.stale_rows(stadiums, keep_washington=True), [30])

    def test_scorebug_nickname_defaults_to_commanders_and_honours_the_flag(self):
        self.assertEqual(scorebug.nickname("WAS"), "COMMANDERS")
        self.assertEqual(scorebug.nickname("WAS", keep_washington=True), "REDSKINS")
        self.assertEqual(scorebug.nickname("DAL", keep_washington=True), "COWBOYS")

    @unittest.skipUnless(RETAIL_PACK.is_file(), "needs the retail pack 0 (NFL2K5_RETAIL_EXTRACTION / extracted/ at the repo root)")
    def test_the_exact_panel_draws_the_nickname_wordmark_the_option_names(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        def logo(team):
            record = ingame.TEAM_LOGOS[team]
            with RETAIL_PACK.open("rb") as stream:
                return os.pread(stream.fileno(), record["span_size"], record["pack_offset"])
        span = logo("WAS")
        default = scorebug.panel(span, "WAS", "home")
        kept = scorebug.panel(span, "WAS", "home", keep_washington=True)
        self.assertNotEqual(default.tobytes(), kept.tobytes())
        self.assertEqual(scorebug.wordmark("REDSKINS").width, 47)      # 8 letters
        self.assertEqual(scorebug.wordmark("COMMANDERS").width, 59)    # 10 letters
        # the wordmark band (top four rows, centred on the logo) is where the two differ; the timeouts and plate agree
        band = lambda im: [im.getpixel((x, y)) for y in range(4) for x in range(128)]
        self.assertNotEqual(band(default), band(kept))
        dallas = logo("DAL")
        self.assertEqual(scorebug.panel(dallas, "DAL", "home").tobytes(),
                         scorebug.panel(dallas, "DAL", "home", keep_washington=True).tobytes())


if __name__ == "__main__":
    unittest.main()
