"""b82: a fresh Studio with the recommended SOFTDRINK 2K28 build shows every menu area switched on, each with its help text.

The recipe is the release's own (the softdrink gate of data/nfl2k5_release_gates.json, which the staged recipe repeats). Read on the page
without a disc: the boxes keep what the project asks for until the disc is inspected.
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build, modpack_sources  # noqa: E402
from mod_editor.gui import option_texts  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402

MENUS = ("menu_look", "field_message_look", "player_marker_look", "audible_panel_look", *mod_build.MENU_AREAS, "trade_slots", "new_league_settings")


class MenusOnThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        gates = json.loads((ROOT / "data" / "nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]
        gate = next(g for g in gates if g["id"] == "softdrink")
        cls.recipe = {"preset": gate["preset"], "overrides": {k: v for k, v in gate["overrides"].items() if not isinstance(v, dict)}}

    def test_the_recipe_names_every_part_of_the_menus_and_equals_the_preset(self):
        self.assertEqual({key: self.recipe["overrides"].get(key) for key in MENUS},
                         {key: key in mod_build.MENUS_ON for key in MENUS})
        self.assertEqual({key: mod_build.PRESETS[self.recipe["preset"]][key] for key in MENUS},
                         {key: key in mod_build.MENUS_ON for key in MENUS})
        plan = modpack_sources.build_plan(self.recipe)
        self.assertEqual({key for key in MENUS if getattr(plan, key)}, set(mod_build.MENUS_ON))

    def test_the_boxes_are_on_with_their_help(self):
        panel = BuildPanel(available=mod_build.availability())
        self.addCleanup(panel.deleteLater)
        with tempfile.TemporaryDirectory() as folder:
            project, film = Path(folder) / "league.json", Path(folder) / "main_menu"
            project.write_text("{}")
            film.mkdir()
            panel.load_softdrink_sources({**self.recipe, "project": str(project),
                                          "overrides": {**self.recipe["overrides"], "main_menu_film": str(film)}})
            boxes = panel._boxes()
            self.assertEqual({key: boxes[key].isChecked() for key in MENUS}, {key: key in mod_build.MENUS_ON for key in MENUS})
            self.assertEqual(panel._head_banks["main_menu_film"], str(film))
            for key in MENUS:
                with self.subTest(key=key):
                    self.assertTrue(boxes[key].text().strip())
                    self.assertTrue(option_texts.helper_of(key, "").strip())

    def test_what_the_menus_need_takes_them_along_and_the_film_goes_with_the_look(self):
        """12/25: with the menus on, a build without widescreen, without the Crib cut or for 64 MB must not end in a refusal nobody can answer."""
        panel = BuildPanel(available=mod_build.availability())
        self.addCleanup(panel.deleteLater)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "retail.xiso.iso"
            source.write_bytes(b"x" * 4096)
            state = {key: "retail" for key in panel._boxes()}
            panel.apply_state({**state, "path": str(source), "container": "xiso", "throw": None, "speed_threshold": "retail"})
            film = str(Path(folder) / "main_menu")
            chosen = {**self.recipe["overrides"], "main_menu_film": film}
            base = {k: v for k, v in mod_build.PRESETS[self.recipe["preset"]].items() if k in MENUS or k in ("widescreen", "k128_memory", "crib_reclaim")}

            def fresh():
                panel.set_console_memory(128)
                panel.restore_project_build_settings({**base, **{k: chosen[k] for k in (*MENUS, "main_menu_film")},
                                                      "widescreen": True, "k128_memory": True, "crib_reclaim": True})
                self.assertEqual({key for key in MENUS if getattr(panel.plan(), key)}, set(mod_build.MENUS_ON))
                self.assertEqual(panel.plan().main_menu_film, film)

            for parent in ("widescreen", "k128_memory"):
                fresh()
                panel._boxes()[parent].setChecked(False)
                plan = panel.plan()
                self.assertEqual([key for key in MENUS if key != "new_league_settings" and getattr(plan, key)], [], parent)
                self.assertEqual(plan.main_menu_film, "")
                self.assertEqual(panel.project_build_settings()["main_menu_film"], film)       # kept for the day the look goes on again
            fresh()
            panel._boxes()["roster_table"].setChecked(False)
            self.assertFalse(panel.plan().trade_slots)
            fresh()
            panel._boxes()["crib_reclaim"].setChecked(False)
            self.assertIn("shows a film behind the main menu", panel.blocker())
            panel._boxes()["menu_look"].setChecked(False)
            self.assertNotIn("film behind the main menu", panel.blocker())
            fresh()
            panel.set_console_memory(64)
            plan = panel.plan()
            self.assertEqual(([key for key in MENUS if getattr(plan, key)], plan.main_menu_film), ([], ""))

    def test_the_experimental_button_keeps_the_film_of_a_loaded_pack_and_says_so_without_one(self):
        """12/26: no mix of the new menus with the original main menu, and never a stop nobody can answer."""
        panel = BuildPanel(available=mod_build.availability())
        self.addCleanup(panel.deleteLater)
        with tempfile.TemporaryDirectory() as folder:
            source, film = Path(folder) / "retail.xiso.iso", Path(folder) / "main_menu"
            source.write_bytes(b"x" * 4096)
            film.mkdir()
            panel.apply_state({**{key: "retail" for key in panel._boxes()}, "path": str(source), "container": "xiso", "throw": None, "speed_threshold": "retail"})
            sentence = "The main menu stays the original one"
            panel.apply_preset("softdrink_experimental")
            plan = panel.plan()
            self.assertEqual((plan.menu_look, plan.crib_reclaim, plan.main_menu_film), (True, True, ""))
            self.assertIn(sentence, panel.preset_note.text())
            self.assertNotIn("film behind the main menu", panel.blocker())
            self.assertFalse(plan.classic_teams)
            self.assertIn(f"{panel._short_label('classic_teams')} stays off: it needs {panel._short_label('historic_teams_quick_game')}.", panel.preset_note.text())
            for name in ("softdrink_basic", "softdrink_advanced"):
                panel.apply_preset(name)
                self.assertNotIn("stays off: it needs", panel.preset_note.text(), name)
            panel.restore_project_build_settings({"main_menu_film": str(film), "menu_look": True, "crib_reclaim": True})
            for name, on in (("softdrink_basic", False), ("softdrink_experimental", True), ("softdrink_advanced", False), ("softdrink_experimental", True)):
                panel.apply_preset(name)
                plan = panel.plan()
                self.assertEqual((plan.menu_look, plan.crib_reclaim, plan.main_menu_film), (on, on, str(film) if on else ""), name)
                self.assertNotIn(sentence, panel.preset_note.text())
                self.assertNotIn("film behind the main menu", panel.blocker())
            panel.set_console_memory(64)
            panel.apply_preset("softdrink_experimental")
            plan = panel.plan()
            self.assertEqual((plan.menu_look, plan.crib_reclaim, plan.main_menu_film), (False, False, ""))
            film.rmdir()
            panel.set_console_memory(128)
            panel.apply_preset("softdrink_experimental")
            self.assertEqual(panel.plan().main_menu_film, "")
            self.assertIn(sentence, panel.preset_note.text())


if __name__ == "__main__":
    unittest.main()
