"""After "SOFTDRINK 2K28 (recommended)" every option of the recipe is on, whatever happened before, during or after.

Found on 12/27 with the packed Studio: pressed after the disc had been read, on a computer without saved logos, Modern
MetLife Stadium and the EverBank construction were off and Make my disc stayed grey. Pressed while the disc was still
being read, 29 options were off and the button was free, so the disc would have come out without them. The Build page
alone kept them; the window gave the page back an older copy of its own choices once the read ended.

The whole window runs here. Only the read of the disc is a stand-in: it answers "original" for every option (and, as the
real read does without logos, "unknown" for MetLife) at the moment the test chooses. The comparison is the recipe's whole
plan, field by field. With NFL2K5_B81_STANDARD_SOURCES set the release's own recipe is used, else the Experimental preset
with every stadium and logo option on.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests", ROOT / "tests" / "mod_editor"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402

from mod_editor.core import mod_build, modpack_sources, nfl2k5_build_settings as saved, studio_inspection  # noqa: E402
from mod_editor.core import nfl2k5_modern_color as colour  # noqa: E402
from mod_editor.core import nfl2k5_official_marks as marks  # noqa: E402
from mod_editor.gui.build_panel_qt import START_LOADED, BuildPanel  # noqa: E402
from mod_editor.gui.gameplay_project_ui import wanted  # noqa: E402
from mod_editor.gui.studio_qt import BrowseOnlyFacade, StudioMainWindow  # noqa: E402

SOURCES = os.environ.get("NFL2K5_B81_STANDARD_SOURCES", "")
STATE_FILE = os.environ.get("NFL2K5_START_ORDERS_STATE", "")        # a pickled real read of the original disc
LOGO_OPTIONS = {row["feature"] for row in marks.CATALOG.values()} | {"espn_marks_2026", "espn_wipes_boards_2026"}


class Facade(BrowseOnlyFacade):
    """The project's build settings as the real session keeps them: checked, detached, empty for a new disc."""
    settings: dict = {}

    def project_build_settings(self):
        return saved.build_settings(self.settings)

    def set_project_build_settings(self, value):
        self.settings = saved.build_settings(value)


class SoftdrinkStartOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        panel = BuildPanel()
        cls.boxes = set(panel._boxes())
        panel.shutdown()
        panel.deleteLater()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        home = self.folder / "home"         # a new player's computer: no saved logos, settings or projects
        home.mkdir()
        env = {name: str(home) for name in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME",
                                            "XDG_CACHE_HOME", "XDG_STATE_HOME")}
        clean = mock.patch.dict(os.environ, {**env, "MOD_STUDIO_NO_UPDATE_CHECK": "1"})     # else its first-start note waits for a click
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop("NFL2K5_MARKS_PACK", None)
        logos = self.folder / "logos"
        logos.mkdir()
        self.logos = str(logos)
        self.discs = [self.folder / "first.iso", self.folder / "second.iso"]
        for disc in self.discs:
            disc.write_bytes(b"x")
        self.recipe = self._recipe()
        self.release = threading.Event()
        self.release.set()
        self.reads, self.finished = [], []
        for patch in self._patches():
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self._close)
        self.new_window()

    def new_window(self, page=True):
        self.window = StudioMainWindow(eager_pages=False, facade=Facade(), offer_recovery=False)
        self.windows = [*getattr(self, "windows", ()), self.window]
        if page:
            self.window._ensure_workspace(self.window._navigation_row("build_share"))
            self._until(lambda: self.window._build_panel is not None)

    @property
    def panel(self):
        return self.window._build_panel

    def _close(self):
        self.release.set()
        self._until(lambda: not self.window._source_inspect_pending, strict=False)
        for window in self.windows:
            window.deleteLater()
        self.app.processEvents()

    # ---------------------------------------------------------------- stand-ins
    def _recipe(self):
        if SOURCES:
            recipe = json.loads((Path(SOURCES) / "SOFTDRINK-build-recipe.json").read_text(encoding="utf-8"))
            self.logos = recipe["overrides"].get("official_marks_pack") or self.logos
            return recipe
        return self._stand_in()

    def _recipe_for_64_mb(self):
        """Always from the stand-in: the released Full recipe can't be turned into LITE by its memory size alone."""
        recipe = self._stand_in()
        recipe["console_memory"] = 64
        recipe["overrides"].update(k128_memory=False, k128_early=False, k128_roster_heap=False,
                                   sim_qb_injuries=None)
        return recipe

    def _stand_in(self):
        project = self.folder / "SOFTDRINK-league-project.json"
        project.write_text("{}", encoding="utf-8")
        overrides = {key: True for key in LOGO_OPTIONS | {"modern_everbank_construction", "k128_memory", "k128_early",
                                                          "k128_roster_heap"}}
        overrides["official_marks_pack"] = self.logos
        overrides.update(sim_qb_injuries="realistic", franchise_economy=True)      # as in the released recipe
        return {"schema": "softdrink_sources/v1", "preset": "softdrink_experimental", "project": str(project),
                "console_memory": 128, "overrides": overrides}

    def _patches(self):
        """Logos are there exactly when a folder is named, as on a computer that has none saved."""
        yield mock.patch.object(marks, "selected_root", lambda folder="": Path(folder) if folder else None)
        yield mock.patch.object(marks, "asset_path", lambda name, folder=None: Path(folder or "") / name)

        def validate(key, folder=None):
            if not folder:
                raise ValueError(marks.MISSING)
        yield mock.patch.object(marks, "validate_feature", validate)
        for name, key in (("_espn_marks_available", "espn_marks_2026"), ("_espn_wipes_boards_available", "espn_wipes_boards_2026")):
            yield mock.patch.object(mod_build, name, lambda folder="", **_k: bool(folder))
        yield mock.patch.object(studio_inspection, "inspect_source", self._read)
        yield mock.patch.object(mod_build, "validate_plan", lambda *_a, **_k: [])

    def _read(self, source, marks_pack=""):
        self.reads.append(str(source))
        self.release.wait(60)
        if Path(source) in self.finished:
            state = {key: "applied" for key in self.boxes}
            state.update(container="xiso", layout={}, path=str(source), music_library="", weather_plan="applied",
                         screen_timing_details={"level": "D"}, own_build_parts=())
            return state
        if STATE_FILE:
            import pickle
            state = dict(pickle.loads(Path(STATE_FILE).read_bytes()))
        else:
            state = {key: "retail" for key in self.boxes}
            state.update(container="xiso", weather_plan="available", screen_timing_details={"level": "D"}, layout={})
        state.update(path=str(source), music_library="")
        state["modern_metlife"] = "retail" if marks_pack else "unknown"
        return state

    # ---------------------------------------------------------------- what a person does
    def _until(self, done, strict=True):
        end = time.monotonic() + 60
        while not done() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.005)
        for _ in range(5):
            self.app.processEvents()
        if strict:
            self.assertTrue(done(), "still busy after a minute")

    def open_disc(self, index=0, wait=True):
        facade = self.window.facade
        facade.source_ready, facade.source_path = True, self.discs[index]
        facade.source_display_name, facade.settings = self.discs[index].name, {}      # a new disc is a new session
        if not wait:
            self.release.clear()
        self.window._prefill_panels_from_source(self.discs[index])
        if wait:
            self.finish()

    def finish(self):
        self.release.set()
        self._until(lambda: not self.window._source_inspect_pending and not getattr(self.panel, "_reading", False))

    def customize(self):
        """The button on the first page."""
        self.window.home_page.customize_requested.emit()
        self._until(lambda: self.panel is not None)

    def start(self, wait=True):
        self.window.softdrink_setup.customization_ready.emit(self.recipe)
        if wait:
            self.finish()

    def assert_is_the_recipe(self):
        panel = self.panel
        choices = {**saved.defaults(), **saved.from_plan(modpack_sources.build_plan(self.recipe))}
        expected = {key for key in panel._boxes() if wanted(choices, key)}
        on = {key for key, box in panel._boxes().items() if box.isChecked()}
        self.assertEqual(sorted(expected - on), [], "options of the recipe that are off")
        gui = panel._plan_for_build()
        cli = modpack_sources.build_plan(self.recipe, gui.source, gui.target)
        differ = {f.name for f in dataclasses.fields(gui) if getattr(gui, f.name) != getattr(cli, f.name)}
        same = {        # written differently, built the same: test_b81_customize_plan_equals_recipe_qt says why for each
            "xbe_space": gui.coach_ai and cli.coach_ai,
            "modern_numbers": mod_build._modern_numbers_level(gui) == mod_build._modern_numbers_level(cli),
            "indicator_names_folder": gui.indicator_names_style == cli.indicator_names_style == "retail",
            "modern_color_settings": colour.normalize_settings(gui.modern_color_settings) == colour.normalize_settings(cli.modern_color_settings),
            "dynamic_kickoff_settings": json.dumps(gui.dynamic_kickoff_settings, sort_keys=True) == json.dumps(cli.dynamic_kickoff_settings, sort_keys=True),
        }
        self.assertEqual(sorted(name for name in differ if not same.get(name)), [], "fields built differently from the recipe")
        self.assertEqual(panel.softdrink_status.text(), START_LOADED)
        self.assertNotIn("MetLife", panel.blocker())

    # ---------------------------------------------------------------- the orders
    def test_disc_first(self):
        self.open_disc()
        self.start()
        self.assert_is_the_recipe()

    def test_recipe_first(self):
        self.start(wait=False)
        self.open_disc()
        self.assert_is_the_recipe()

    def test_recipe_while_the_disc_is_read(self):
        self.open_disc(wait=False)
        self.start(wait=False)
        self.assertEqual(self.panel.blocker(), "Reading disc…")
        self.finish()
        self.assert_is_the_recipe()

    def test_disc_first_then_customize_on_the_first_page(self):
        self.new_window(page=False)
        self.open_disc()
        self.assertIsNone(self.panel)
        self.customize()
        self.start()
        self.assert_is_the_recipe()

    def test_customize_on_the_first_page_while_the_disc_is_read(self):
        self.new_window(page=False)
        self.open_disc(wait=False)
        self.assertIsNone(self.panel)
        self.customize()
        self.start(wait=False)
        self.finish()
        self.assert_is_the_recipe()

    def test_customize_on_the_first_page_then_the_disc(self):
        self.new_window(page=False)
        self.customize()
        self.start(wait=False)
        self.open_disc()
        self.assert_is_the_recipe()

    def test_customize_carries_the_install_pages_redskins_box(self):
        """hf811 (12/31): the box works for a custom build and for the one-button build alike: Keep Washington Redskins
        ticked on the Install page is ticked on the Build page, whatever comes first, and stays through the read."""
        for order in ("disc, customize, start", "customize, start, disc", "customize, disc, start"):
            with self.subTest(order=order):
                self.new_window(page=False)
                self.window.home_page.redskins_box.setChecked(True)
                for step in order.split(", "):
                    {"disc": self.open_disc, "customize": self.customize, "start": self.start}[step]()
                    if step == "customize":     # at once, before SOFTDRINK 2K28 is loaded
                        self.assertTrue(self.panel.keep_washington_redskins_check.isChecked(), order)
                self.assertTrue(self.panel.keep_washington_redskins_check.isChecked())
                self.assertTrue(self.panel._plan_for_build().keep_washington_redskins)
                self.assertIn("keep_washington_redskins", self.panel._start_own_on)

    def test_a_box_already_on_from_the_disc_is_kept_as_the_persons_choice(self):
        """Astra: a disc that keeps Washington ticks and locks the box; the Install page's wish is recorded all the same."""
        self.new_window(page=False)
        self.window.home_page.redskins_box.setChecked(True)
        self.open_disc()
        self.customize()
        self.start()
        self.panel.keep_washington_redskins_check.setChecked(True)
        self.window._carry_install_redskins()
        self.assertIn("keep_washington_redskins", self.panel._start_own_on)
        self.assertNotIn("keep_washington_redskins", self.panel._start_own_off)
        self.panel.renew_start()
        self.assertTrue(self.panel.keep_washington_redskins_check.isChecked())

    def test_customize_without_the_box_leaves_washington_as_the_recipe_has_it(self):
        self.new_window(page=False)
        self.open_disc()
        self.customize()
        self.start()
        self.assertFalse(self.panel.keep_washington_redskins_check.isChecked())
        self.assert_is_the_recipe()

    def test_twice(self):
        self.open_disc()
        self.start()
        self.start()
        self.assert_is_the_recipe()

    def test_twice_while_the_disc_is_read(self):
        self.open_disc(wait=False)
        self.start(wait=False)
        self.start(wait=False)
        self.finish()
        self.assert_is_the_recipe()

    def test_a_second_disc(self):
        self.open_disc()
        self.start()
        self.open_disc(1)
        self.assertEqual(self.reads[-1], str(self.discs[1]))
        self.assert_is_the_recipe()

    def test_a_finished_disc_first(self):
        """Pressed with the wrong disc open; then the page's own advice: the original 2004 disc."""
        self.finished = [self.discs[0]]
        self.open_disc()
        self.start()
        self.open_disc(1)
        self.assert_is_the_recipe()

    def test_the_build_pages_own_choose_button(self):
        """Choose... on the Build page reads the disc without the window: a finished disc, the start, then the 2004 disc."""
        self.finished = [self.discs[0]]
        chosen = mock.patch("mod_editor.gui.build_panel_qt.QFileDialog.getOpenFileName",
                            side_effect=[(str(self.discs[0]), ""), (str(self.discs[1]), "")])
        with chosen:
            self.panel._choose_source()
            self.finish()
            self.start()
            self.panel._choose_source()
            self.finish()
        self.assertEqual(self.panel.source_field.text(), str(self.discs[1]))
        self.assert_is_the_recipe()

    def _choose(self, index):
        with mock.patch("mod_editor.gui.build_panel_qt.QFileDialog.getOpenFileName", return_value=(str(self.discs[index]), "")):
            self.panel._choose_source()

    def test_choose_reads_beside_the_window(self):
        """The window goes on while the chosen disc is read, and nothing can be built from half a page."""
        self.release.clear()
        self._choose(0)                                     # comes back at once; the read waits for finish()
        panel = self.panel
        self.assertEqual((panel._reading, panel.blocker(), panel.source_status.text()), (True, "Reading disc…", "Reading disc…"))
        self.assertFalse(panel.build_button.isEnabled() or panel.source_button.isEnabled())
        self.start()                                        # SOFTDRINK 2K28 pressed meanwhile
        self.finish()
        self.assertTrue(panel.source_button.isEnabled())
        self.assert_is_the_recipe()

    def test_choose_alone_then_the_start(self):
        """No disc open at the top right, no logos on this computer: the page reads its own disc again with them."""
        self._choose(0)
        self.finish()
        self.start()
        self.finish()
        self.assertEqual(len(self.reads), 2)
        self.assert_is_the_recipe()
        self.start()                                        # pressed again, as after a build: the logos are known
        self.finish()
        self.assertEqual(len(self.reads), 2)
        self.assert_is_the_recipe()

    def test_two_discs_chosen_one_after_the_other(self):
        self.finished = [self.discs[0]]
        self.start()
        for index in (0, 1):
            self._choose(index)
            self.finish()
        self.assertEqual(self.panel.source_field.text(), str(self.discs[1]))
        self.assert_is_the_recipe()

    def test_a_disc_opened_later_wins_over_choose(self):
        self.finished = [self.discs[0]]
        self.release.clear()
        self._choose(0)
        self.open_disc(1)
        self.panel._pool.waitForDone(10000)
        self._until(lambda: len(self.reads) == 2)
        self.assertEqual(self.panel.source_field.text(), str(self.discs[1]))
        self.start()
        self.assert_is_the_recipe()

    def test_the_window_reads_its_disc_while_the_file_dialog_is_open(self):
        def dialog(*_a, **_k):
            self.open_disc(1, wait=False)
            return str(self.discs[0]), ""
        with mock.patch("mod_editor.gui.build_panel_qt.QFileDialog.getOpenFileName", side_effect=dialog), \
                mock.patch("mod_editor.gui.build_panel_qt.QMessageBox.information") as said:
            self.panel._choose_source()
        self.assertIn("Press Choose… again", said.call_args.args[2])
        self.finish()
        self.assertEqual(self.reads, [str(self.discs[1])])
        self.assertEqual((self.panel.source_field.text(), self.panel._state["path"]), (str(self.discs[1]),) * 2)
        self.start()
        self.assert_is_the_recipe()

    def test_the_screen_timing_changed_while_another_disc_is_read(self):
        self.open_disc()
        panel, looked = self.panel, []

        def timing(path, level):
            looked.append((path, level))
            return {"status": "retail", "level": level}
        with mock.patch.object(mod_build, "inspect_screen_timing", timing):
            self.release.clear()
            self._choose(1)
            panel.screen_timing_combo.setCurrentText("B")
            self.assertEqual((panel._reading, panel.blocker(), looked), (True, "Reading disc…", []))
            self.finish()
        self.assertEqual(looked, [(str(self.discs[1]), "B")])
        self.assertEqual((panel._state["path"], panel._state["screen_timing_details"]["level"]), (str(self.discs[1]), "B"))
        panel.screen_timing_check.setChecked(True)
        self.assertEqual(panel.plan().screen_timing, "B")

    def test_choose_with_an_unreadable_file_keeps_the_disc(self):
        self.open_disc()
        self.start()
        panel, on, said, blocker = self.panel, self._ticks(), self.panel.source_status.text(), self.panel.blocker()
        with mock.patch("mod_editor.core.studio_inspection.inspect_source", side_effect=ValueError("not a disc")), \
                mock.patch("mod_editor.gui.build_panel_qt.show_operation_error") as error:
            self._choose(1)
            self._until(lambda: error.called)
        self.assertIn("not a disc", error.call_args.args[2])
        self.assertEqual((panel.source_field.text(), panel.source_status.text()), (str(self.discs[0]), said))
        self.assertEqual((self._ticks(), panel.blocker()), (on, blocker))
        self.assertTrue(panel.source_button.isEnabled())
        self._choose(1)                                     # and the next try works
        self.finish()
        self.assertEqual(panel.source_field.text(), str(self.discs[1]))
        self.assert_is_the_recipe()

    def test_back_to_the_project_disc_after_a_build(self):
        """With own plays or pictures open the page goes back from the finished disc to the 2004 disc: for the next build."""
        self.open_disc()
        self.start()
        panel, before = self.panel, self.panel._state
        panel.widescreen_check.click()
        on = self._ticks()
        panel._state_before_build = before
        self.finished = [self.discs[1]]
        panel.apply_state(self._read(self.discs[1]))
        with mock.patch.object(panel, "_project_source_path", lambda: str(self.discs[0])):
            panel._point_at_the_next_source(str(self.discs[1]))
        self.assertEqual(panel.source_field.text(), str(self.discs[0]))
        self.assertEqual(self._ticks(), on)

    def test_a_finished_disc_first_for_64_mb(self):
        self.recipe = self._recipe_for_64_mb()
        self.open_disc()
        self.start()
        self.assertEqual(self.panel.console_memory(), 64)
        expected, plan = self._ticks(), saved.from_plan(self.panel.plan())
        self.new_window()
        self.finished = [self.discs[1]]
        self.open_disc(1)
        self.start()
        self.open_disc(0)
        self.assertEqual(self._ticks(), expected)
        self.assertEqual(saved.from_plan(self.panel.plan()), plan)
        self.assertEqual(self.panel.softdrink_status.text(), START_LOADED)

    def test_own_changes_stay_through_every_later_read(self):
        """Boxes and amounts, changed before the first disc, while one is read and between two discs."""
        panel = self.panel
        self.start(wait=False)
        panel.widescreen_check.click()
        self.open_disc(wait=False)
        self.assertTrue(panel.overtime_check.isEnabled())
        panel.overtime_check.click()
        self.finish()
        level = next(i for i in range(panel.momentum_level.count()) if panel.momentum_level.itemData(i) not in
                     (0, panel.momentum_level.currentData()))
        panel.momentum_level.setCurrentIndex(level)
        panel.momentum_level.activated.emit(level)          # as a person's choice does; it unchecks the acceleration ramp
        off = self._ticks()
        self.assertFalse({"widescreen", "overtime"} & off)
        for index in (1, 0, 0):
            self.open_disc(index)
            self.assertEqual(self._ticks(), off)
            self.assertEqual(panel.momentum_level.currentIndex(), level)
            self.assertEqual(panel.softdrink_status.text(), START_LOADED)

    def test_recipe_while_a_second_disc_is_read(self):
        self.open_disc()
        self.open_disc(1, wait=False)
        self.start(wait=False)
        self.finish()
        self.assert_is_the_recipe()

    def test_own_choices_before_it_give_way(self):
        self.open_disc()
        for name in ("softdrink_basic", "softdrink_experimental", "softdrink_advanced"):
            self.panel.apply_preset(name)
        self.panel.modern_metlife_model_check.setChecked(True)
        self.app.processEvents()
        self.start()
        self.assert_is_the_recipe()

    def test_a_choice_made_after_it_stays(self):
        """The repair must not turn an option on again that the person took off."""
        self.open_disc()
        self.start()
        for box in (self.panel.modern_metlife_check, self.panel.modern_metlife_model_check, self.panel.widescreen_check):
            if box.isChecked():
                box.click()
        if self.panel.throw_check.isChecked():
            self.panel.throw_check.click()          # its two sub-options are not named on their own
        off = {key for key, box in self.panel._boxes().items() if not box.isChecked()}
        self.app.processEvents()
        self.window._prefill_panels_from_source(self.discs[0])
        self.finish()
        self.assertEqual({key for key, box in self.panel._boxes().items() if not box.isChecked()}, off)
        self.assertEqual(self.panel.start_off_unasked(), [])
        self.assertEqual(self.panel.softdrink_status.text(), START_LOADED)
        self.assertEqual(self._question(), "")

    def test_an_option_that_is_off_is_named(self):
        self.open_disc()
        self.start()
        real = self.panel._put_start

        def broken(*args):
            real(*args)
            for box in (self.panel.modern_metlife_check, self.panel.rain_snow_check):
                box.setChecked(False)
        with mock.patch.object(self.panel, "_put_start", broken):
            self.panel.renew_start()
        text = self.panel.softdrink_status.text()
        self.assertIn("2 of its options are off", text)
        self.assertIn(self.panel._short_label("rain_snow"), text)
        self.assertIn(self.panel._short_label("modern_metlife"), text)

    def _question(self):
        """The extra sentence in "Make my disc?"."""
        shown = []

        def answer(box):
            shown.append(box.informativeText())
            return QMessageBox.Cancel
        with mock.patch.object(QMessageBox, "exec_", answer):
            self.assertFalse(self.panel._confirm_make_disc(self.panel._plan_for_build()))
        return shown[0]

    def test_make_my_disc_names_what_nobody_took_off(self):
        self.open_disc()
        self.start()
        self.assertEqual(self._question(), "")
        self.panel.widescreen_check.click()                 # the person's own choice stays quiet
        self.panel.rain_snow_check.setChecked(False)        # any fault in the page that loses an option
        self.assertEqual(self.panel.start_off_unasked(), ["rain_snow"])
        text = self._question()
        self.assertIn(self.panel._short_label("rain_snow"), text)
        self.assertNotIn(self.panel._short_label("widescreen"), text)
        self.panel.widescreen_check.click()
        self.panel.widescreen_check.setChecked(False)       # on again by hand, then lost
        self.assertIn("widescreen", self.panel.start_off_unasked())
        self.panel.preset_basic_button.click()              # another starting point: the recipe no longer counts
        self.assertEqual(self._question(), "")

    def test_64_mb_is_the_persons_choice(self):
        self.open_disc()
        self.start()
        on = self._ticks()
        self.panel.set_console_memory(64)
        self.assertLess(self._ticks(), on)
        self.assertEqual(self.panel.start_off_unasked(), [])
        at_64 = self._ticks()
        self.open_disc(1)                                   # the next disc keeps the choice
        self.assertEqual((self._ticks(), self.panel.console_memory()), (at_64, 64))
        self.panel.set_console_memory(128)
        self.assert_is_the_recipe()

    def test_back_to_128_mb_and_to_the_source_setting_stay(self):
        """Values at their default are left out of a saved form; a change back to one counts like any other."""
        self.recipe = self._recipe_for_64_mb()
        self.open_disc()
        self.start()
        self.assertEqual(self.panel.console_memory(), 64)
        self.panel.set_console_memory(128)
        self.open_disc(1)
        self.assertEqual(self.panel.console_memory(), 128)
        self.new_window()
        self.recipe = self._recipe()
        self.open_disc()
        self.start()
        mode = self.panel.qb_injury_mode
        self.assertEqual(mode.currentData(), "realistic")
        mode.setCurrentIndex(0)
        self.open_disc(1)
        self.assertEqual(mode.currentIndex(), 0)

    def test_choices_set_aside_at_64_mb_come_back(self):
        """64 MB switches simulated injuries and computer trades off; a disc read meanwhile must not make that the choice."""
        self.open_disc()
        self.start()
        injuries, trades = self.panel.qb_injury_mode, self.panel.cpu_trades_mode
        injuries.setCurrentIndex(0)
        trades.setCurrentIndex(trades.count() - 1)
        chosen = trades.currentData()
        self.assertIsNotNone(chosen)
        self.panel.set_console_memory(64)
        self.open_disc(1)
        self.assertEqual(self.panel.console_memory(), 64)
        self.panel.set_console_memory(128)
        self.assertEqual((injuries.currentIndex(), trades.currentData()), (0, chosen))

    def test_the_recommended_64_mb_set_stays_on_the_next_disc(self):
        self.open_disc()
        self.start()
        self.panel.set_console_memory(64)
        self.panel.memory_recommended_button.click()
        self.assertEqual(self.panel.console_memory(), 64)
        on, plan = self._ticks(), saved.from_plan(self.panel.plan())
        self.assertEqual(self.panel.start_off_unasked(), [])
        self.open_disc(1)
        # the extra patch space comes by itself with every option that needs it (mod_build: space_step)
        self.assertEqual(self._ticks() - {"xbe_space"}, on - {"xbe_space"})
        self.assertEqual({**saved.from_plan(self.panel.plan()), "xbe_space": plan["xbe_space"]}, plan)
        self.assertEqual(self.panel.softdrink_status.text(), START_LOADED)

    def test_what_another_page_switches_stays(self):
        self.open_disc()
        self.start()
        panel, boxes = self.panel, self.panel._boxes()
        before = {key: boxes[key].isChecked() for key in ("music_unlock", "music_userlist")}
        with panel.own_choice():
            for key, on in before.items():
                boxes[key].setChecked(not on)
        plan_file = self.folder / "climate.json"
        plan_file.write_text("{}", encoding="utf-8")
        panel.set_weather_plan(str(plan_file))
        now = {key: boxes[key].isChecked() for key in before}
        self.assertNotEqual(now, before)
        self.open_disc(1)
        self.assertEqual({key: boxes[key].isChecked() for key in before}, now)
        self.assertEqual(panel.plan().weather_plan, str(plan_file))

    def test_amounts_changed_after_another_screen_timing_level_stay(self):
        """Another level makes the page apply its disc state again; what is changed after that counts as well."""
        self.open_disc()
        self.start()
        panel = self.panel
        with mock.patch.object(mod_build, "inspect_screen_timing", lambda _path, level: {"status": "retail", "level": level}):
            panel.screen_timing_combo.setCurrentIndex((panel.screen_timing_combo.currentIndex() + 1) % panel.screen_timing_combo.count())
            level = panel.screen_timing_combo.currentText()
            panel.ceiling_spin.setValue(panel.ceiling_spin.value() - 1)
            ceiling = panel.ceiling_spin.value()
            for index in (1, 0):
                self.open_disc(index)
                self.assertEqual((panel.ceiling_spin.value(), panel.screen_timing_combo.currentText()), (ceiling, level))

    def test_a_recipe_that_is_gone_is_said(self):
        self.open_disc()
        self.start()
        with mock.patch.object(modpack_sources, "build_plan", side_effect=ValueError("The project file is missing.")):
            self.open_disc(1)
        text = self.panel.softdrink_status.text()
        self.assertIn("The project file is missing. Press SOFTDRINK 2K28 (recommended) again.", text)
        self.start()
        self.assert_is_the_recipe()

    def test_a_preset_after_the_recipe_replaces_it(self):
        self.open_disc()
        self.start()
        self.panel.preset_basic_button.click()
        on = self._ticks()
        self.window._prefill_panels_from_source(self.discs[0])
        self.finish()
        self.assertEqual(self._ticks(), on)

    # ---------------------------------------------------------------- without a starting point
    def test_the_throw_option_by_hand_has_realistic_flight(self):
        """Seen by the reader of this repair: its first form lost the flight that every read of a disc puts on."""
        for reads in (1, 2):
            with self.subTest(reads=reads):
                self.new_window()
                for _ in range(reads):
                    self.open_disc()
                self.panel.throw_check.click()
                self.assertTrue(self.panel.realistic_check.isChecked())
                self.assertTrue(self.panel.plan().realistic_flight)

    # ---------------------------------------------------------------- the three presets
    def _ticks(self):
        return {key for key, box in self.panel._boxes().items() if box.isChecked()}

    def test_a_preset_is_the_same_in_every_order(self):
        for name, button in (("softdrink_basic", "preset_basic_button"), ("softdrink_advanced", "preset_advanced_button"),
                             ("softdrink_experimental", "preset_experimental_button")):
            with self.subTest(name):
                panel = self.panel
                self.open_disc()
                getattr(panel, button).click()
                expected, plan = self._ticks(), saved.from_plan(panel.plan())
                self.window._prefill_panels_from_source(self.discs[0])      # read again
                self.finish()
                self.assertEqual(self._ticks(), expected)
                self.assertEqual(saved.from_plan(panel.plan()), plan)
                self.open_disc(1)
                getattr(panel, button).click()
                self.assertEqual(self._ticks(), expected)

    def test_a_preset_before_the_disc(self):
        for name, button in (("softdrink_basic", "preset_basic_button"), ("softdrink_advanced", "preset_advanced_button"),
                             ("softdrink_experimental", "preset_experimental_button")):
            with self.subTest(name):
                self.new_window()
                self.open_disc()
                getattr(self.panel, button).click()
                expected = self._ticks()
                self.new_window()
                getattr(self.panel, button).click()
                self.open_disc()
                self.assertEqual(self._ticks(), expected)

    def test_the_presets_wait_while_a_disc_is_read(self):
        buttons = (self.panel.preset_basic_button, self.panel.preset_advanced_button, self.panel.preset_experimental_button)
        self.open_disc(wait=False)
        for button in buttons:
            self.assertFalse(button.isEnabled())
            self.assertEqual(button.toolTip(), "Wait until your disc has been read.")
        self.finish()
        self.assertTrue(all(button.isEnabled() for button in buttons))
        self.panel.show_softdrink_progress("Unpacking", 10)
        self.assertFalse(any(button.isEnabled() for button in (*buttons, self.panel.softdrink_start_button)))
        self.panel.show_softdrink_progress("", 0)
        self.assertTrue(all(button.isEnabled() for button in (*buttons, self.panel.softdrink_start_button)))


if __name__ == "__main__":
    unittest.main()
