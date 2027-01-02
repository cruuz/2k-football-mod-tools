"""One place for a roster (hotfix 81.2; GreenBayPayton, 1/1/2027).

His own export from the Rosters page, built on the original disc's 2004 roster, took the place of SOFTDRINK 2K28's 2026
roster without a word. Our artwork still put 2026 faces over the 2004 men's, Check my project passed, and the build
stopped after 10:47 at "moment scans: the target ids are foreign". Now the page says whose roster the disc gets, an export
asks, a roster that our faces don't fit is named before the build with the button that puts ours back, and the build
itself asks the disc first.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402

from mod_editor.core import mod_build, modpack_sources, nfl2k5_moment_scans as scans  # noqa: E402
from mod_editor.core import nfl2k5_project_check as project_check, nfl2k5_softdrink_roster as sr  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402

HEADS = [row for row in scans.load()]


def write(folder, name, **more):
    """A roster-edits file as the Rosters page exports it; ``roster_refresh`` makes it SOFTDRINK's."""
    document = {"schema": sr.EDITS_SCHEMA, "name": name, "author": "", "source_body_sha256": sr.RETAIL_BODY_SHA256,
                "edits": [{"pool": "primary", "index": 78, "fields": {"speed": 91}}], **more}
    path = Path(folder) / f"{name}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def artwork_edits():
    """What our league project does to the heads of the men who are copied for the Moments and the classic teams."""
    return [{"kind": "player_portrait", "portrait_id": row["retail"], "png": "x.png"} if row["shape"] == "portrait"
            else {"kind": "live_face", "face_id": row["retail"], "png": "x.png"} for row in HEADS]


class TheWords(unittest.TestCase):
    """The rule itself, from the files alone."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.plan = types.SimpleNamespace(espn25_rosters=True, espn25_more_moments=True, classic_teams=True,
                                          historic_teams_quick_game=True, roster_edits="/x/mine.json", source="")
        self.heads = sr.replaced_heads(artwork_edits())
        self.mine = {"source_body_sha256": sr.RETAIL_BODY_SHA256, "edits": []}

    def test_the_2004_roster_under_our_faces_is_named_with_its_two_ways_out(self):
        words = sr.roster_problem(self.plan, self.mine, self.heads)
        self.assertIn("mine.json is built on the 2004 roster", words)
        self.assertIn('Press "Use SOFTDRINK\'s 2026 roster"', words)
        self.assertIn('untick "Include SOFTDRINK league artwork"', words)
        self.assertIn(f"over {len(sr._OLD_OWNERS)} of its men", words)
        self.assertNotIn("foreign", words)

    def test_no_roster_file_at_all_is_the_same_trap(self):
        plan = types.SimpleNamespace(**{**vars(self.plan), "roster_edits": ""})
        self.assertIn("no roster file is chosen", sr.roster_problem(plan, {}, self.heads))

    def test_what_fits_is_left_alone(self):
        ours = {"source_body_sha256": sr.RETAIL_BODY_SHA256, "roster_refresh": {"as_of": "2026-12-31"}, "edits": []}
        self.assertEqual(sr.roster_problem(self.plan, ours, self.heads), "")
        self.assertEqual(sr.roster_problem(self.plan, self.mine, (frozenset(), frozenset())), "")      # his own artwork only
        no_moments = types.SimpleNamespace(espn25_rosters=False, espn25_more_moments=False, classic_teams=False,
                                           historic_teams_quick_game=False, roster_edits="/x/mine.json")
        self.assertEqual(sr.roster_problem(no_moments, self.mine, self.heads), "")
        moved = {**self.mine, "edits": [{"pool": "primary", "index": index, "fields": {"photo_id": 9999}}
                                        for index in sr._OLD_OWNERS.values()]}
        self.assertEqual(sr.roster_problem(self.plan, moved, self.heads), "")

    def test_the_stored_owners_are_the_scan_table_s_own_ids(self):
        self.assertEqual(set(sr._OLD_OWNERS) | {544}, {row["slot"] for row in HEADS})
        self.assertEqual(len(set(sr._OLD_OWNERS.values())), len(sr._OLD_OWNERS))

    def test_the_line_on_the_page_says_whose_roster_it_is(self):
        ours = {"source_body_sha256": sr.RETAIL_BODY_SHA256, "roster_refresh": {"as_of": "2026-12-31"}}
        self.assertEqual(sr.words_for("/a/b.json", ours), "SOFTDRINK 2K28's 2026 roster (as of 2026-12-31).")
        self.assertEqual(sr.words_for("/a/mine.json", {**self.mine, "edits": [1]}),
                         "Your file mine.json: the original 2004 roster with changes to 1 player.")
        self.assertEqual(sr.words_for("", {}), "The original 2004 roster.")
        self.assertIn("could not be read", sr.words_for("/a/mine.json", {}))


class TheBuild(unittest.TestCase):
    """The engine asks before it writes anything, whoever calls it (Build page, Share, command line)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.project = self.folder / "SOFTDRINK-league-project.json"
        self.project.write_text(json.dumps({"schema": "x", "edits": artwork_edits()}), encoding="utf-8")
        self.photos = frozenset(row["slot"] for row in HEADS)

    def plan(self, **kw):
        return mod_build.BuildPlan("/never/read.iso", str(self.folder / "never.iso"), espn25_rosters=True, **kw)

    def run_league(self, plan, photos):
        from mod_editor.core import nfl2k5_roster_records as rr
        document = mock.Mock(original=b"", players=[mock.Mock(record=mock.Mock(values={"photo_id": value})) for value in photos])
        with mock.patch.object(rr, "load_image", return_value=document), mock.patch.object(rr, "RosterDocument", return_value=document), \
                mock.patch.object(rr, "apply_body", return_value=(b"", {})), \
                mock.patch.object(modpack_sources, "build_project", return_value={"built": True}) as build:
            try:
                return mod_build._build_with_league(plan, str(self.project), None, None), build
            except ValueError as exc:
                return str(exc), build

    def test_a_2004_based_file_stops_at_once_in_plain_words(self):
        said, build = self.run_league(self.plan(roster_edits=write(self.folder, "mine")), self.photos)
        self.assertIn("mine.json is built on the 2004 roster", str(said))
        build.assert_not_called()

    def test_our_roster_and_a_disc_whose_men_have_other_heads_go_on(self):
        ours = write(self.folder, "ours", roster_refresh={"as_of": "2026-12-31", "players": [], "teams": []})
        for plan, photos in ((self.plan(roster_edits=ours), self.photos), (self.plan(), frozenset())):
            with self.subTest(plan.roster_edits):
                with mock.patch.object(sr, "kind_of", lambda d: sr.SOFTDRINK if plan.roster_edits else sr.OTHER), \
                        mock.patch("mod_editor.core.nfl2k5_roster_records.read_edits", return_value={"roster_refresh": {}}):
                    said, build = self.run_league(plan, photos)
                self.assertEqual(said, {"built": True})
                build.assert_called_once()

    def test_check_my_project_stops_too(self):
        plan = self.plan(roster_edits=write(self.folder, "mine"))
        report = project_check.check(plan, document={"edits": artwork_edits()}, run_preflight=False)
        found = [f for f in report.stops if f.code == "roster.faces"]
        self.assertEqual(len(found), 1)
        self.assertIn("2004 roster", found[0].title)
        self.assertIn("Use SOFTDRINK's 2026 roster", found[0].fix)
        clean = project_check.check(self.plan(), document={"edits": []}, run_preflight=False)
        self.assertEqual([f for f in clean.stops if f.code == "roster.faces"], [])

    def test_the_scan_step_says_why_instead_of_foreign(self):
        reason = "the main roster uses head id 36, kept for a Moments or classic face"
        with mock.patch.object(scans, "image_status", return_value="foreign"), \
                mock.patch.object(scans, "plan", side_effect=ValueError(reason)):
            with self.assertRaisesRegex(ValueError, "the main roster uses head id 36"):
                scans._apply_to_image("new.iso", "old.iso", HEADS)


class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        files, project = self.folder / "files", self.folder / "project"
        files.mkdir()
        project.mkdir()
        self.ours = write(files, "softdrink-roster-edits-b81", roster_refresh={"as_of": "2026-12-31"})
        self.mine = write(self.folder, "roster_edits")
        league = project / "SOFTDRINK-league-project.json"
        league.write_text(json.dumps({"edits": artwork_edits()}), encoding="utf-8")
        source = self.folder / "retail.iso"
        source.write_bytes(b"\0" * 4096)
        self.recipe = {"schema": "softdrink_sources/v1", "preset": "softdrink_experimental", "project": str(league),
                       "console_memory": 128, "overrides": {"roster_edits": self.ours, "espn25_rosters": True, "classic_teams": False,
                                     "k128_memory": True, "k128_early": True, "k128_roster_heap": True}}
        # the small files above aren't whole roster documents: the page's reader hands them over as they are
        preview = mock.patch.object(mod_build, "roster_preview", lambda path: json.loads(Path(path).read_text()) if path else {})
        preview.start()
        self.addCleanup(preview.stop)
        self.panel = BuildPanel()
        self.addCleanup(self.panel.deleteLater)
        state = {key: "retail" for key in self.panel._boxes()}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail", roster_edits="retail")
        self.panel.load_softdrink_sources(self.recipe)
        self.panel.apply_state(state)
        self.panel.target_field.setText(str(self.folder / "out.iso"))
        self.app.processEvents()

    def roster(self):
        return self.panel.roster_edits_field.text()

    def answer(self, words):
        """Press one button of the question by its words; the question and its buttons are kept for the test."""
        self.asked = []

        def exec_(box):
            self.asked.append((box.windowTitle(), box.text(), box.informativeText(), [b.text() for b in box.buttons()]))
            box.pressed = next(b for b in box.buttons() if b.text() == words)
            return 0
        return mock.patch.multiple(QMessageBox, exec_=exec_, clickedButton=lambda box: box.pressed)

    def test_the_page_names_our_roster_after_the_recommended_start(self):
        self.assertEqual(self.roster(), self.ours)
        self.assertEqual(self.panel.roster_in_use.text(),
                         "Roster on the new disc: SOFTDRINK 2K28's 2026 roster (as of 2026-12-31).")
        self.assertTrue(self.panel.softdrink_roster_button.isHidden())

    def test_an_export_asks_and_keeps_ours_by_default(self):
        with self.answer("Keep SOFTDRINK's 2026 roster"):
            self.panel.offer_roster_edits(self.mine)
        self.assertEqual(self.roster(), self.ours)
        title, text, more, buttons = self.asked[0]
        # a Mac shows no title on a question, so the words below have to be enough there
        self.assertEqual(title, "" if sys.platform == "darwin" else "Which roster should the new disc have?")
        self.assertIn("A disc has one roster.", more)
        self.assertIn("roster_edits.json", text)
        self.assertIn("2004 roster", more)
        self.assertEqual(sorted(buttons), ["Keep SOFTDRINK's 2026 roster", "Use my file instead"])

    def test_his_own_roster_is_said_blocked_and_one_press_brings_ours_back(self):
        with self.answer("Use my file instead"):
            self.panel.offer_roster_edits(self.mine)
        self.assertEqual(self.roster(), self.mine)
        self.assertIn("Your file roster_edits.json: the original 2004 roster", self.panel.roster_in_use.text())
        self.assertIn("built on the 2004 roster", self.panel._plan_rule_blocker())
        self.assertIn("built on the 2004 roster", self.panel.blocker())
        self.assertFalse(self.panel.build_button.isEnabled())
        self.assertFalse(self.panel.softdrink_roster_button.isHidden())
        self.panel.softdrink_roster_button.click()
        self.assertEqual(self.roster(), self.ours)
        self.assertNotIn("2004 roster", self.panel.blocker())
        self.assertTrue(Path(self.mine).is_file())

    def test_without_our_artwork_his_roster_is_his_choice(self):
        self.panel.set_roster_edits(self.mine)
        self.panel.softdrink_project_check.setChecked(False)
        self.assertNotIn("2004 roster", self.panel.blocker())
        self.assertTrue(self.panel.softdrink_roster_button.isHidden())

    def test_no_question_when_nothing_of_ours_is_replaced(self):
        self.panel.set_roster_edits(self.mine)
        other = write(self.folder, "another")
        with self.answer("Keep SOFTDRINK's 2026 roster"):
            self.panel.offer_roster_edits(other)
            self.panel.offer_roster_edits(other)
        self.assertEqual(self.roster(), other)
        self.assertEqual(self.asked, [])

    def test_an_opened_project_finds_our_roster_beside_the_artwork(self):
        self.panel.set_roster_edits(self.mine)
        self.panel.forget_start()           # a saved project: the recipe is gone, its files are still there
        self.panel.use_softdrink_roster()
        self.assertEqual(self.roster(), self.ours)

    def test_the_rosters_page_reaches_the_question(self):
        source = (ROOT / "mod_editor/gui/studio_qt.py").read_text(encoding="utf-8")
        self.assertIn("roster_edits_changed.connect(self._build_panel.offer_roster_edits)", source)


if __name__ == "__main__":
    unittest.main()
