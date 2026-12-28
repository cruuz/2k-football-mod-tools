"""b82: with the new audible panel on, the old audible panel button legend switches off by itself, never with a refusal: on
the Studio's page, in a project saved by an earlier beta and in a build from a recipe file, whose receipt says so. With the
panel off the legend stays as chosen. The build test needs the retail disc (``NFL2K5_RETAIL_XISO``); no disc is written.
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build, modpack_sources, nfl2k5_build_settings as saved  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))
NEW, OLD = "audible_panel_look", "audible_legend"
NOTE = mod_build.REPLACED_BY[NEW][1]


def recipe(**changes):
    """The release's own recipe, as a recipe file of an earlier beta has it: with the legend."""
    gates = json.loads((ROOT / "data" / "nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]
    gate = next(g for g in gates if g["id"] == "softdrink")
    return {"preset": gate["preset"],
            "overrides": {**{k: v for k, v in gate["overrides"].items() if not isinstance(v, dict)}, OLD: True, **changes}}


class ThePlan(unittest.TestCase):
    def test_the_legend_is_left_out_and_the_plan_is_judged_without_it(self):
        both = dataclasses.replace(mod_build.BuildPlan("a", "b"), audible_panel_look=True, audible_legend=True)
        plan, notes = mod_build._without_replaced_options(both)
        self.assertEqual((plan.audible_panel_look, plan.audible_legend, notes), (True, False, [NOTE]))
        self.assertEqual(mod_build._without_replaced_options(plan), (plan, []))
        self.assertEqual(mod_build.validate_plan(both), mod_build.validate_plan(plan))

    def test_without_the_panel_the_legend_stays_as_chosen(self):
        for legend in (True, False):
            plan = dataclasses.replace(mod_build.BuildPlan("a", "b"), audible_legend=legend)
            self.assertEqual(mod_build._without_replaced_options(plan), (plan, []))


class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = BuildPanel(available=mod_build.availability())
        self.addCleanup(self.panel.deleteLater)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def disc(self):
        source = Path(self.folder.name) / "retail.xiso.iso"
        source.write_bytes(b"x" * 4096)
        self.panel.apply_state({**{key: "retail" for key in self.panel._boxes()}, "path": str(source), "container": "xiso",
                                "throw": None, "speed_threshold": "retail"})

    def boxes(self):
        boxes = self.panel._boxes()
        return boxes[NEW], boxes[OLD]

    def state(self):
        return tuple(box.isChecked() for box in self.boxes())

    def helper(self):
        return self.panel._helpers[OLD].text()

    def test_ticking_the_panel_takes_the_legend_off_and_unticking_gives_it_back(self):
        self.disc()
        new, old = self.boxes()
        new.setChecked(False)
        old.setChecked(True)
        self.assertEqual(self.state(), (False, True))
        new.click()
        self.assertEqual(self.state(), (True, False))
        self.assertTrue(self.helper().startswith("Off while"))
        old.click()                                     # by hand beside the panel: stays off, the row says why
        self.assertEqual(self.state(), (True, False))
        self.assertFalse(self.panel.plan().audible_legend)
        new.click()
        self.assertEqual(self.state(), (False, True))
        self.assertFalse(self.helper().startswith("Off while"))
        old.click()
        new.click()
        new.click()
        self.assertEqual(self.state(), (False, False))   # it was not chosen: it does not come back

    def test_a_preset_after_a_choice_is_the_preset(self):
        self.disc()
        new, old = self.boxes()
        new.setChecked(False)
        old.setChecked(True)
        for name, values in mod_build.PRESETS.items():
            with self.subTest(name):
                self.panel.apply_preset(name)
                self.assertEqual(self.state(), (values[NEW], values[OLD]))

    def test_a_project_of_an_earlier_beta_opens_with_the_panel_alone(self):
        for with_disc in (False, True):
            for new_on, legend in ((True, True), (False, True), (False, False), (True, False)):
                with self.subTest(with_disc=with_disc, panel=new_on, legend=legend):
                    if with_disc:
                        self.disc()
                    choices = saved.from_plan(modpack_sources.build_plan(recipe(**{NEW: new_on, OLD: legend})))
                    self.panel.restore_project_build_settings(choices)
                    self.assertEqual(self.state(), (new_on, legend and not new_on))
                    kept = self.panel.project_build_settings()
                    self.assertEqual((kept[NEW], kept[OLD]), (new_on, legend and not new_on))
        old_project = {key: value for key, value in saved.from_plan(modpack_sources.build_plan(recipe())).items() if key != NEW}
        self.panel.restore_project_build_settings(old_project)      # it does not know the panel: its legend stays
        self.assertEqual(self.state(), (False, True))
        self.boxes()[0].click()
        self.assertEqual(self.state(), (True, False))

    def test_the_release_recipe_of_an_earlier_beta_loads_the_same_way(self):
        project = Path(self.folder.name) / "league.json"
        project.write_text("{}")
        self.panel.load_softdrink_sources({**recipe(), "project": str(project)})
        self.assertEqual(self.state(), (True, False))


@unittest.skipUnless(RETAIL.is_file(), "A retail USA disc image is required")
class TheBuildFromARecipeFile(unittest.TestCase):
    def check(self, new_on):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recipe.json"
            path.write_text(json.dumps({"preset": "softdrink_basic", "overrides": {
                OLD: True, NEW: new_on, "scorebug_runtime": True, "play_call_look": new_on, "widescreen": True, "k128_memory": True}}))
            values = json.loads(path.read_text())
            plan = mod_build.apply_preset(mod_build.BuildPlan(str(RETAIL), str(Path(folder) / "never.iso")), values["preset"])
            plan = dataclasses.replace(plan, **values["overrides"])
            said = []
            receipt = mod_build.preflight_plan(plan, lambda message, *_: said.append(message))
            self.assertFalse((Path(folder) / "never.iso").exists())
            return receipt, said

    def test_the_build_goes_on_without_the_legend_and_the_receipt_says_so(self):
        receipt, said = self.check(True)
        self.assertEqual(receipt["user_notes"].count(NOTE), 1)
        self.assertIn(NOTE, said)
        self.assertEqual((receipt["plan"][NEW], receipt["plan"][OLD]), (True, False))

    def test_without_the_panel_the_legend_is_built_without_a_note(self):
        receipt, said = self.check(False)
        self.assertNotIn(NOTE, receipt.get("user_notes", []) + said)
        self.assertTrue(receipt["plan"][OLD])


if __name__ == "__main__":
    unittest.main()
