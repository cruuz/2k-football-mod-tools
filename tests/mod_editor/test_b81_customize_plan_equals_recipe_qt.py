"""A Build-tab build of the release recipe equals the release build, offscreen.

Load the SOFTDRINK 2K28 release recipe the way the main window does (Share > Customize SOFTDRINK -> BuildPanel
.load_softdrink_sources), read the user's retail disc, change nothing, and take the plan the page would build. It must
equal, field by field, the plan build-sources builds from the same recipe (modpack_sources.build_plan). Five fields are
written differently by the two routes. Each is proved equivalent to what the build does with it:
  xbe_space            the page True, the recipe False: both plans have coach_ai, and _build sets xbe_space=True for
                       coach_ai, so both build with it;
  modern_numbers       True vs "modern": _modern_numbers_level reads both as "modern" (the full build's only reader);
  indicator_names_folder  "" vs the data folder: read only when indicator_names_style is "scorebug" (retail in both);
  modern_color_settings   the page's explicit values vs {}: nfl2k5_modern_color.normalize_settings gives the same.
  dynamic_kickoff_settings  the same four values; the recipe is JSON, so its pair of yard lines is a list and not a tuple.
Any other difference fails: a GUI build must equal the release disc. Failing first at d916e8a11: custom_intro was ""
on the page (the intro rows read "requires image") where the recipe names the SOFTDRINK intro montage.
"""
from __future__ import annotations

import dataclasses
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

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO") or ROOT / "ESPN NFL 2K5 (USA).xiso.iso")
SOURCES = os.environ.get("NFL2K5_B81_STANDARD_SOURCES", "")
RECIPE = Path(SOURCES) / "SOFTDRINK-build-recipe.json" if SOURCES else None


@unittest.skipUnless(RETAIL_XISO.is_file() and RECIPE is not None and RECIPE.is_file(),
                     "the retail disc image (NFL2K5_RETAIL_XISO) and the release sources (NFL2K5_B81_STANDARD_SOURCES) "
                     "are needed")
class CustomizePlanEqualsRecipe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        from mod_editor.core import mod_build, modpack_sources
        from mod_editor.gui.build_panel_qt import BuildPanel
        cls.app = QApplication.instance() or QApplication([])
        cls.mod_build = mod_build
        recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
        state = mod_build.inspect(RETAIL_XISO)
        cls.folder = tempfile.TemporaryDirectory()
        panel = BuildPanel(available=mod_build.availability())
        panel.load_softdrink_sources(recipe)
        panel.begin_reading(str(RETAIL_XISO))
        panel.apply_state(dict(state))
        panel.target_field.setText(str(Path(cls.folder.name) / "never-written.iso"))
        cls.app.processEvents()
        cls.panel = panel
        cls.gui = panel._plan_for_build()
        cls.cli = modpack_sources.build_plan(recipe, cls.gui.source, cls.gui.target)

    @classmethod
    def tearDownClass(cls):
        cls.panel.deleteLater()
        cls.app.processEvents()
        cls.folder.cleanup()

    def test_the_page_builds_the_recipe(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        gui, cli, build = self.gui, self.cli, self.mod_build
        diff = {f.name for f in dataclasses.fields(gui) if getattr(gui, f.name) != getattr(cli, f.name)}
        equivalent = {
            "xbe_space": lambda: gui.coach_ai and cli.coach_ai,
            "modern_numbers": lambda: build._modern_numbers_level(gui) == build._modern_numbers_level(cli),
            "indicator_names_folder": lambda: gui.indicator_names_style == cli.indicator_names_style == "retail",
            "modern_color_settings": lambda: (colour.normalize_settings(gui.modern_color_settings)
                                              == colour.normalize_settings(cli.modern_color_settings)),
            "dynamic_kickoff_settings": lambda: (json.dumps(gui.dynamic_kickoff_settings, sort_keys=True)
                                                 == json.dumps(cli.dynamic_kickoff_settings, sort_keys=True)),
        }
        self.assertEqual(sorted(diff - set(equivalent)), [], "fields the page builds differently from the recipe")
        for name in sorted(diff):
            self.assertTrue(equivalent[name](), f"{name}: page {getattr(gui, name)!r} vs recipe {getattr(cli, name)!r}")

    def test_the_intro_montage_is_kept_and_nothing_blocks(self):
        self.assertTrue(self.cli.custom_intro)
        self.assertEqual(Path(self.gui.custom_intro).name, Path(self.cli.custom_intro).name)
        self.assertEqual(self.panel.blocker(), "")


if __name__ == "__main__":
    unittest.main()
