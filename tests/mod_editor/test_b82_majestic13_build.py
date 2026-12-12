"""Majestic 13 in the build (beta 82): the option, its presets, its place among the steps and its registrations.

Synthetic data only (no game files): what the Studio offers and in which order it would run. The step's own work is
covered by test_b82_majestic13_venue / _model / _xbe / _speech / _site_pick.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import build_steps, mod_build  # noqa: E402
from mod_editor.core import nfl2k5_build_settings as build_settings  # noqa: E402
from mod_editor.core import nfl2k5_majestic13_venue as venue  # noqa: E402
from mod_editor.core import nfl2k5_majestic13_xbe as owner  # noqa: E402

BUILD_SOURCE = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")


class Option(unittest.TestCase):
    def test_off_by_default_and_in_the_recipe(self):
        plan = mod_build.BuildPlan("s", "t")
        self.assertIs(plan.majestic13, False)
        self.assertIs(plan.majestic13_super_bowl, False)
        self.assertIn("majestic13", plan.to_recipe())
        self.assertIn("majestic13_super_bowl", plan.to_recipe())

    def test_on_in_experimental_only_for_now(self):
        # Basic stays the 2004 game with gameplay fixes only (Noah, 9/16). Advanced is a holding position (coordinator
        # 12/10): off until the venue has been played on a build without the 128 MB memory option (the beta 82 gate
        # check), then on. The option can be ticked by hand in every preset.
        wanted = {"softdrink_basic": False, "softdrink_advanced": False, "softdrink_experimental": True}
        for name, values in mod_build.PRESETS.items():
            with self.subTest(preset=name):
                self.assertIs(values["majestic13"], wanted.get(name, False))
                self.assertIs(values["majestic13_super_bowl"], False)
        self.assertEqual(set(wanted) & set(mod_build.PRESETS), set(wanted))
        for name, on in wanted.items():
            self.assertIs(mod_build.apply_preset(mod_build.BuildPlan("s", "t"), name).majestic13, on)

    def test_available_saved_and_dependent(self):
        available = mod_build.availability()
        self.assertTrue(available["majestic13"])
        self.assertTrue(available["majestic13_super_bowl"])
        for key in ("majestic13", "majestic13_super_bowl"):
            self.assertIn(key, build_settings.FEATURE_KEYS)
        saved = build_settings.build_settings({"majestic13": True, "majestic13_super_bowl": True})
        plan = build_settings.to_plan(saved, "s", "t")
        self.assertIs(plan.majestic13, True)
        self.assertIs(plan.majestic13_super_bowl, True)
        self.assertEqual(build_settings.REQUIRES["majestic13_super_bowl"], ("majestic13",))

    def test_refusals_before_any_copy(self):
        from nfl2k5_throw_tuning_test import _build_synthetic_xbe
        with tempfile.TemporaryDirectory(prefix="majestic13-plan-") as raw:
            root = Path(raw)
            xbe = root / "default.xbe"
            xbe.write_bytes(_build_synthetic_xbe())
            with self.assertRaisesRegex(ValueError, "Majestic 13 must be Off or On"):
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out1.xbe"), majestic13=1))
            with self.assertRaisesRegex(ValueError, "must be Off or On"):
                # b82 12/12: with an option that builds the scale-out, so the type check is what refuses it (a bare
                # plan meets the scale-out requirement first: test_b82_majestic13_requirement)
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out2.xbe"), majestic13=True,
                                                    majestic13_super_bowl="yes", contract_college_guard=True))
            with self.assertRaisesRegex(ValueError, "needs Majestic 13"):
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out3.xbe"), majestic13_super_bowl=True))
            self.assertEqual(mod_build.inspect(xbe)["majestic13"], "needs_image")
            for name in ("out1.xbe", "out2.xbe", "out3.xbe"):
                self.assertFalse((root / name).exists(), name)


class Step(unittest.TestCase):
    def test_the_step_is_optional_and_named(self):
        self.assertIn("majestic13", mod_build.OPTIONAL_STEPS)
        self.assertIn("majestic13", build_steps.STEP_LABELS)
        self.assertIn("Alien Arena", build_steps.KEPT["majestic13"])

    def test_it_runs_after_the_hosts_and_before_the_speech_steps(self):
        # the nine bundles are appended after the hosts' append; the welcome and the stale booth lines read the row's
        # new name, so they must come after it
        hosts = BUILD_SOURCE.index('_optional(receipt, target, progress, "super_bowl_hosts")')
        booth = BUILD_SOURCE.index('_optional(receipt, target, progress, "super_bowl_booth")')
        step = BUILD_SOURCE.index('_optional(receipt, target, progress, "majestic13")')
        welcome = BUILD_SOURCE.index('_optional(receipt, target, progress, "stadium_welcome")')
        stale = BUILD_SOURCE.index('_optional(receipt, target, progress, "stale_speech")')
        compaction = BUILD_SOURCE.index("compacted = _compact_build_disc(target")
        self.assertTrue(hosts < booth < step < welcome < stale < compaction)

    def test_the_step_writes_the_executable_and_is_checked_after_compaction(self):
        for needle in ("majestic.apply_to_image(target, retail_source=retail, progress=progress,",
                       "franchise_super_bowl=plan.majestic13_super_bowl)", '"step": "majestic13"',
                       '_core_module("nfl2k5_majestic13_venue").verify(target)',
                       "verify(_xbe_bytes(target), franchise_super_bowl=plan.majestic13_super_bowl)",
                       'out["majestic13"] = majestic.status(source)',
                       "majestic_xbe.franchise_status(_xbe_bytes(source))"):
            self.assertIn(needle, BUILD_SOURCE)
        final = BUILD_SOURCE.index('_core_module("nfl2k5_majestic13_venue").verify(target)')
        self.assertGreater(final, BUILD_SOURCE.index("compacted = _compact_build_disc(target"))

    def test_the_retail_disc_is_named_as_the_steps_source(self):
        at = BUILD_SOURCE.index('_optional(receipt, target, progress, "majestic13")')
        self.assertIn('require_step_source(source if _retail_source is None else _retail_source, "Majestic 13")',
                      BUILD_SOURCE[at:at + 900])


class Registrations(unittest.TestCase):
    def test_the_cave_manifest_observes_the_owner_and_probes_the_switch(self):
        source = (ROOT / "mod_editor/core/nfl2k5_cave_manifest.py").read_text(encoding="utf-8")
        for needle in ("modules[majestic13_xbe.__name__] = majestic13_xbe",
                       "majestic13_xbe.reservations(final)",
                       "majestic13_xbe.apply(final, franchise_super_bowl=True)"):
            self.assertIn(needle, source)
        # the recorder wraps module-level functions named "apply": the owner's must be one of its own
        self.assertEqual(owner.apply.__module__, owner.__name__)

    def test_the_venue_is_in_the_memory_budget_and_under_the_heaviest_stadium(self):
        from mod_editor.core import nfl2k5_memory_budget as budget
        name, charge, without, field = budget.VENUES["s49"]
        self.assertEqual((name, without, field), ("Majestic 13", 0, "majestic13"))
        self.assertEqual(charge, 2_828_672)
        self.assertLess(charge, budget.VENUES["s37"][1])          # NRG Stadium with the 2026 venue art
        self.assertEqual(budget.venue_charge({"majestic13": False}, "s49"), 0)
        self.assertEqual(budget.venue_charge({"majestic13": True}, "s49"), 2_828_672)

    def test_the_texture_tool_names_the_new_code(self):
        from mod_editor.core import nfl2k5_stadium_texture_writer as writer
        self.assertEqual(writer._STADIUM_VENUES["s49"], "Majestic 13")
        self.assertEqual(writer._STADIUM_VENUES["s51"], "Alien Arena")     # the source packages keep their retail label

    def test_the_captions_fit_the_build_tab(self):
        for caption in (venue.BUILD_CAPTION, venue.SUPER_BOWL_CAPTION):
            self.assertLessEqual(len(caption), 60, caption)
        self.assertIn("second created team", venue.HELP_TEXT)
        self.assertIn("untested without it and at 64 MB", venue.HELP_TEXT)
        self.assertIn("Alien Arena", venue.HELP_TEXT)
        self.assertIn("not yet seen in a running franchise", venue.SUPER_BOWL_HELP_TEXT)
        self.assertIn("Not seen in a running franchise", owner.FRANCHISE_EVIDENCE)

    def test_the_new_files_are_in_the_release_allowlist(self):
        listed = set((ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").split())
        data = ROOT / "data" / "nfl2k5_majestic13"
        for path in [p for p in data.rglob("*") if p.is_file()]:
            self.assertIn(path.relative_to(ROOT).as_posix(), listed)
        for name in ("mod_editor/core/nfl2k5_majestic13_model.py", "mod_editor/core/nfl2k5_majestic13_venue.py",
                     "mod_editor/core/nfl2k5_majestic13_xbe.py", "tools/b82/majestic13_delta.py",
                     "tools/b82/majestic13_site_pick.py"):
            self.assertIn(name, listed)
        for test in sorted((ROOT / "tests/mod_editor").glob("test_b82_majestic13_*.py")):
            self.assertIn(test.relative_to(ROOT).as_posix(), listed)

    def test_the_build_tab_offers_both_options(self):
        try:
            from mod_editor.gui import build_panel_qt as panel
        except ImportError as exc:                              # no Qt on this machine
            self.skipTest(str(exc))
        rows = {key: (caption, text) for key, caption, text in panel.BUILD_OPTIONS}
        self.assertEqual(rows["majestic13"], (venue.BUILD_CAPTION, venue.HELP_TEXT))
        self.assertEqual(rows["majestic13_super_bowl"], (venue.SUPER_BOWL_CAPTION, venue.SUPER_BOWL_HELP_TEXT))


class SixtyFourMegabytes(unittest.TestCase):
    """Coordinator, 2026-12-10: off in the recommended 64 MB set and in any 64 MB recipe by default (nobody has run it
    there), still tickable by hand when the memory model passes, the page says it is untested at 64 MB, and the round
    trip back to 128 MB restores the tick the recommended set took."""

    def test_a_64_mb_preset_and_recipe_leave_it_off_unless_named(self):
        from mod_editor.core import modpack_sources
        for name in ("softdrink_advanced", "softdrink_experimental"):
            small = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
            self.assertIs(small.majestic13, False, name)
            self.assertIs(small.majestic13_super_bowl, False, name)
        self.assertIs(mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_experimental").majestic13, True)
        recipe = {"preset": "softdrink_experimental", "overrides": {"console_memory": 64}}
        self.assertIs(modpack_sources.build_plan(recipe).majestic13, False)
        named = {"preset": "softdrink_experimental", "overrides": {"console_memory": 64, "majestic13": True}}
        self.assertIs(modpack_sources.build_plan(named).majestic13, True)
        self.assertIs(modpack_sources.build_plan({"preset": "softdrink_experimental", "overrides": {}}).majestic13, True)

    def test_the_recommended_64_mb_set_turns_it_off_but_64_mb_does_not_forbid_it(self):
        from mod_editor.core import nfl2k5_console_memory as console_memory
        from mod_editor.core import nfl2k5_memory_budget as budget
        plan = mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_experimental")
        self.assertIs(budget.recommended_64_profile(plan)["majestic13"], False)
        self.assertIs(console_memory.recommended_profile(plan)["majestic13"], False)
        self.assertIn("majestic13", budget.PROFILE_64_TRIM)
        self.assertNotIn("majestic13", budget.REQUIRES_128)
        self.assertNotIn("majestic13", console_memory.requires_128())
        self.assertNotIn("majestic13", dict(console_memory.forced_off(plan)))
        self.assertEqual(sorted(console_memory.untested_64()), ["majestic13", "majestic13_super_bowl"])
        # a plan without the venue is not touched by the set on its account
        without = mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_basic")
        self.assertNotIn("majestic13", budget.recommended_64_profile(without))
        # the switch never stays on without the venue
        both = mod_build.BuildPlan("s", "t", majestic13=True, majestic13_super_bowl=True)
        profile = budget.recommended_64_profile(both)
        self.assertEqual((profile["majestic13"], profile["majestic13_super_bowl"]), (False, False))

    def test_the_memory_model_counts_the_venue_when_it_is_ticked(self):
        from mod_editor.core import nfl2k5_memory_budget as budget
        # NRG Stadium's bundle is heavier (2,853,888 B with the 2026 venue art), but its home kit is always Houston's. A
        # venue any two clubs can play at takes the two heaviest kits, so with any uniforms Majestic 13 becomes the
        # model's hardest game; with primary uniforms (what the CPU wears) NRG stays the hardest.
        with_art = {"majestic13": True, "modern_venues_2026": "folder"}
        without = {"majestic13": False, "modern_venues_2026": "folder"}
        self.assertEqual(budget.hardest_matchup(with_art)["venue"], "s49")
        self.assertEqual(budget.hardest_matchup(without)["venue"], "s37")
        self.assertEqual(budget.hardest_matchup(with_art, "primary")["venue"], "s37")
        more = budget.hardest_matchup(with_art)["delta"] - budget.hardest_matchup(without)["delta"]
        self.assertTrue(0 < more < budget.SAFETY_MARGIN, more)
        self.assertEqual(budget.hardest_matchup({"majestic13": True})["venue"], "s49")
        self.assertNotEqual(budget.hardest_matchup({"majestic13": False})["venue"], "s49")

    def test_with_the_128_mb_memory_option_the_verdict_and_the_spare_room_do_not_move(self):
        from mod_editor.core import nfl2k5_memory_budget as budget
        # the Experimental preset (the SOFTDRINK recipe's base) has the 128 MB memory option: the in-game block is capped
        # there, so the venue costs room but no spare
        on = budget.predict({"preset": "softdrink_experimental", "overrides": {}}, 128)
        off = budget.predict({"preset": "softdrink_experimental", "overrides": {"majestic13": False}}, 128)
        self.assertTrue(on["fits"] and off["fits"])
        self.assertEqual(on["spare_bytes"], off["spare_bytes"])
        self.assertTrue(0 < off["room"] - on["room"] < budget.SAFETY_MARGIN)

    def test_without_the_128_mb_memory_option_the_model_counts_the_venue_as_the_heaviest_game(self):
        """KNOWN, REPORTED (2026-12-10): the Advanced preset has no 128 MB memory option, so its games run in the
        retail-size main heap. The model (conservative there: it already calls the preset over without the venue) counts
        a game at Majestic 13 in the two heaviest kits as heavier than the heaviest retail game, by less than its safety
        margin. Nobody has played the venue on such a build."""
        from mod_editor.core import nfl2k5_memory_budget as budget
        on = budget.predict({"preset": "softdrink_advanced", "overrides": {"majestic13": True}}, 128)
        off = budget.predict({"preset": "softdrink_advanced", "overrides": {}}, 128)
        self.assertIs(mod_build.PRESETS["softdrink_advanced"]["k128_memory"], False)
        self.assertIs(mod_build.PRESETS["softdrink_experimental"]["k128_memory"], True)
        self.assertEqual((on["fits"], off["fits"]), (False, False))            # the model's verdict does not move
        self.assertIn("Majestic 13", on["hardest"])
        self.assertTrue(0 < on["over_bytes"] - off["over_bytes"] < budget.SAFETY_MARGIN)

    def test_the_build_tab_says_untested_at_64_mb_and_the_round_trip_restores_the_tick(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PyQt5.QtWidgets import QApplication
            from mod_editor.gui.build_panel_qt import BuildPanel
        except ImportError as exc:
            self.skipTest(str(exc))
        from mod_editor.core import nfl2k5_console_memory as console_memory
        app = QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        source = Path(folder.name) / "retail.iso"
        source.write_bytes(b"\0" * 4096)
        panel = BuildPanel()
        self.addCleanup(lambda: (panel.deleteLater(), app.processEvents()))
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail")
        panel.apply_state(state)
        panel.target_field.setText(str(Path(folder.name) / "out.iso"))
        panel.apply_preset("softdrink_experimental")
        box, badge = panel.majestic13_check, panel._badges["majestic13"]
        self.assertTrue(box.isEnabled() and box.isChecked())
        static = badge.text()
        self.assertNotEqual(static, console_memory.UNTESTED_BADGE)
        # the 64 MB target alone leaves the user's tick and says what it is
        panel.set_console_memory(64)
        self.assertTrue(box.isEnabled() and box.isChecked())
        self.assertEqual(badge.text(), console_memory.UNTESTED_BADGE)
        # the recommended set takes it off; it can be ticked again by hand
        panel.apply_recommended_64()
        self.assertFalse(box.isChecked())
        self.assertTrue(box.isEnabled())
        self.assertIs(panel.plan().majestic13, False)
        box.setChecked(True)
        self.assertIs(panel.plan().majestic13, True)
        panel.apply_recommended_64()
        self.assertFalse(box.isChecked())
        # back at 128 MB the tick and the option's own badge return
        panel.set_console_memory(128)
        self.assertTrue(box.isChecked())
        self.assertEqual(badge.text(), static)
        self.assertIs(panel.plan().majestic13, True)
        # a tick the user took off himself at 64 MB does not come back
        panel.set_console_memory(64)
        box.setChecked(False)
        panel.set_console_memory(128)
        self.assertFalse(box.isChecked())
        # at 128 MB without the 128 MB memory option the page says the venue is untested on that memory layout
        box.setChecked(True)
        memory = panel._boxes()["k128_memory"]
        self.assertTrue(memory.isChecked())                       # the Experimental preset has it
        self.assertEqual(badge.text(), static)
        memory.setChecked(False)
        panel._refresh()
        self.assertEqual(badge.text(), console_memory.UNTESTED_HEAP_BADGE)
        self.assertTrue(box.isEnabled() and box.isChecked())      # a note, not a lock
        memory.setChecked(True)
        panel._refresh()
        self.assertEqual(badge.text(), static)


if __name__ == "__main__":
    unittest.main()
