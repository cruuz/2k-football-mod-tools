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

    def test_on_in_advanced_and_experimental_off_in_basic(self):
        # Basic stays the 2004 game with gameplay fixes only (Noah, 9/16); the option can still be ticked by hand there
        wanted = {"softdrink_basic": False, "softdrink_advanced": True, "softdrink_experimental": True}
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
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out2.xbe"), majestic13=True,
                                                    majestic13_super_bowl="yes"))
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


if __name__ == "__main__":
    unittest.main()
