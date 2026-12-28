"""Own plays and the 2026 playbooks: said while the play is saved and settled with one press, never after the artwork stage.

A complete 2026 playbook fits only the club's original book, so own plays (Create a Play, a designer, a copied route, an
installed pack) made the build refuse long after it had started. Offscreen Qt over the real facade methods, no disc."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).resolve().parent)]

from PyQt5.QtWidgets import QApplication, QMessageBox

from mod_editor.core import mod_build, modpack_sources
from mod_editor.core import nfl2k5_playbook_pack as packs
from mod_editor.core import nfl2k5_project_check as check
from mod_editor.gui import create_play_wizard_qt as wizard_qt
from mod_editor.gui import playbook_pack_dialog_qt as dialogs
from mod_editor.gui.playbooks_panel_qt import PlaybooksPanel
from test_b77_e5_book_set_ui import _FacadeHost, _SourceReadyFacade, build_panel
from test_playbooks_panel_qt import _book
from test_softdrink_book_set import host as real_facade

APP = QApplication.instance() or QApplication([])
ENTRIES = packs._outer_image().BOOK_ENTRIES
CODE = "0123456789abcdef0123_"
ROWS = {"play_assignment_route": "_play_route_edits", "play_formation_create": "_formation_creates",
        "play_create": "_play_creates", "play_formation_link": "_formation_links"}


def asset(team):
    return f"nfl2k5.resource.o{ENTRIES[team]:04d}.c0000.k504c4159"


def facade_with(own=(), modern=(), coded=False):
    """The real facade methods; ``own``: (club, kind of edit); ``modern``: the clubs on their 2026 playbook."""
    paths = [str(p) for p in mod_build.softdrink_book_paths(modern)]
    if coded:                                               # as the editable files of SOFTDRINK 2K28 have them
        paths = [f"/files/{CODE}{Path(p).name}" for p in paths]
    facade = real_facade({"playbook_packs": paths})
    session = facade._session
    session._undo_order = []
    for attribute in ROWS.values():
        setattr(session, attribute, {})
    for number, (team, kind) in enumerate(own):
        row = SimpleNamespace(asset_id=asset(team), selector=f"{team}-{number}", donor_play_index=1, target_play_index=1,
                              target_slot_index=1, formation_index=1, play_index=1, replace_index=1)
        getattr(session, ROWS[kind])[row.selector] = row
    return facade


class Shell(_SourceReadyFacade):
    modified_count = 0


class TheListTests(unittest.TestCase):
    def test_the_books_of_the_editable_files_are_recognised(self):
        facade = facade_with(modern=packs.TEAM_BOOKS, coded=True)
        self.assertEqual(facade.project_softdrink_book_set()["modern_count"], 32)
        before = facade.project_build_settings()["playbook_packs"]
        facade.set_softdrink_book_set([team for team in packs.TEAM_BOOKS if team != "DAL"])
        now = facade.project_build_settings()["playbook_packs"]
        self.assertEqual(now, [path for path in before if "_dal_" not in path])          # their own files stay
        self.assertEqual(facade.project_softdrink_book_set()["classic_teams"], ("DAL",))
        facade.set_softdrink_book_set(None)                                              # and one press back
        now = facade.project_build_settings()["playbook_packs"]
        self.assertEqual((len(now), facade.project_softdrink_book_set()["modern_count"]), (64, 32))
        self.assertFalse([path for path in before if path not in now and "_dal_" not in path])

    def test_every_kind_of_own_play_meets_a_2026_playbook(self):
        for kind in ROWS:
            for coded in (False, True):
                with self.subTest(kind=kind, coded=coded):
                    facade = facade_with([("DAL", kind)], ("DAL", "KC"), coded)
                    self.assertEqual((facade.own_play_teams(), facade.own_play_conflicts()), (("DAL",), ("DAL",)))
        self.assertEqual(facade_with([("DAL", "play_create")], ("KC",)).own_play_conflicts(), ())
        self.assertEqual(facade_with([("GEN", "play_create")], packs.TEAM_BOOKS).own_play_conflicts(), ())
        self.assertEqual(facade_with((), packs.TEAM_BOOKS).own_play_conflicts(), ())

    def test_classic_for_one_club_changes_nothing_else(self):
        generic = str(ROOT / "data/playbooks/softdrink_match_coverage.2k5book")
        for coded in (False, True):
            with self.subTest(coded=coded):
                facade = facade_with([("DAL", "play_create")], packs.TEAM_BOOKS, coded)
                state = facade.project_build_settings()
                facade.set_project_build_settings(dict(state, playbook_packs=[*state["playbook_packs"], generic]))
                info = facade.use_classic_books(("DAL",))
                self.assertEqual((info["classic_teams"], info["modern_count"]), (("DAL",), 31))
                self.assertIn(generic, facade.project_build_settings()["playbook_packs"])
                self.assertEqual((facade.own_play_conflicts(), facade.own_play_teams()), ((), ("DAL",)))

    def test_a_complete_playbook_of_the_players_own_counts_too(self):
        with tempfile.TemporaryDirectory() as folder:
            own = Path(folder) / "my cowboys.2k5book"
            shutil.copyfile(mod_build.softdrink_book_paths(["DAL"])[0], own)
            facade = facade_with([("DAL", "play_create")])
            facade.set_project_build_settings({"playbook_packs": [str(own)]})
            self.assertEqual(facade.own_play_conflicts(), ("DAL",))
            facade.use_classic_books(("DAL",))
            self.assertEqual(facade.project_build_settings()["playbook_packs"], [])

    def test_only_that_clubs_plays_leave_the_project_and_undo_has_them(self):
        facade = facade_with([("DAL", kind) for kind in ROWS] + [("KC", "play_create")])
        self.assertEqual(facade.remove_own_plays(("DAL",)), 4)
        self.assertEqual(facade.own_play_teams(), ("KC",))
        self.assertEqual(len(facade._session._undo_order), 4)


class WordsTests(unittest.TestCase):
    def test_what_is_given_up_what_stays_and_the_way_back(self):
        self.assertEqual(check.own_plays_problem(["DAL"]),
                         "The Cowboys use the 2026 playbook, and your own plays cannot go into a 2026 playbook yet.")
        text = check.classic_choice_words(["DAL"])
        for part in ("2004 playbook plus your own plays", "give up the 2026 plays", "All other clubs keep", "press Modern"):
            self.assertIn(part, text)
        self.assertEqual(check.classic_button_words(["DAL"]), "Use Classic for the Cowboys")
        self.assertEqual(check.club_words(["DAL", "NYG", "WAS"]), "the Cowboys, the Giants and Washington")
        self.assertEqual(check.club_words(packs.TEAM_BOOKS), "these 32 clubs")
        self.assertEqual(set(check.CLUB_NICKNAMES) | {"WAS"}, set(packs.TEAM_BOOKS))


class BeforeTheBuildTests(unittest.TestCase):
    edits = [dict(kind="play_create", asset_id=asset("DAL"))]

    def plan(self, teams):
        return mod_build.BuildPlan("", "", playbook_packs=tuple(map(str, mod_build.softdrink_book_paths(teams))))

    def test_the_project_check_stops_it_first(self):
        with mock.patch.object(mod_build, "validate_plan", return_value=[]):
            stops = check.check(self.plan(["DAL", "KC"]), document=dict(edits=self.edits), run_preflight=False).stops
            self.assertEqual([stop.code for stop in stops], ["playbooks.own_plays"])
            self.assertIn("Use Classic for the Cowboys", stops[0].fix)
            self.assertFalse(check.check(self.plan(["KC"]), document=dict(edits=self.edits), run_preflight=False).stops)

    def test_the_build_with_our_artwork_stops_before_it_composes_anything(self):
        with mock.patch.object(modpack_sources, "_with_own_edits") as compose, \
                mock.patch.object(modpack_sources, "_build_project") as build:
            with self.assertRaisesRegex(ValueError, "Use Classic for the Cowboys"):
                modpack_sources.build_project(self.plan(["DAL"]), "league.json", None, others=self.edits)
            compose.assert_not_called()
            build.assert_not_called()

    def test_a_disc_with_changed_books_is_named_at_once(self):
        retail = {team: packs.load_pack(mod_build.softdrink_book_paths([team])[0]).base.book_fingerprint for team in ("DAL", "KC")}

        class Image:
            def __init__(self, _path): pass
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read_entry(self, index): return bytes(packs.RESOURCE_HEADER_SIZE) + str(index).encode()

        changed = {str(ENTRIES["DAL"]).encode(): "changed", str(ENTRIES["KC"]).encode(): retail["KC"]}
        plan = self.plan(["DAL", "KC"])
        plan.source = "disc.iso"
        with mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), \
                mock.patch.object(packs._outer_image(), "OuterImage", Image), \
                mock.patch.object(packs, "book_fingerprint", side_effect=changed.__getitem__):
            with self.assertRaisesRegex(ValueError, "original playbook of the Cowboys any more"):
                check.require_original_books(plan)
            plan.playbook_packs = tuple(p for p in plan.playbook_packs if "_dal_" not in p)
            check.require_original_books(plan)


class PagesTests(unittest.TestCase):
    def test_build_page_says_it_and_one_press_settles_it(self):
        facade = Shell(facade_with([("DAL", "play_create")], packs.TEAM_BOOKS, coded=True))
        facade.modified_count = 1
        panel = build_panel(facade)
        self.addCleanup(panel.deleteLater)
        panel.set_playbook_packs(facade.project_build_settings()["playbook_packs"])
        with mock.patch("mod_editor.core.nfl2k5_model_project.validate_build_plan"):
            panel._refresh()
            self.assertIn("The Cowboys use the 2026 playbook", panel.blocker_label.text())
            self.assertFalse(panel.build_button.isEnabled())
            self.assertFalse(panel.classic_button.isHidden())
            self.assertEqual(panel.classic_button.text(), "Use Classic for the Cowboys")
            panel.classic_button.click()
            self.assertNotIn("Cowboys", panel.blocker_label.text())
        self.assertTrue(panel.classic_button.isHidden())
        self.assertEqual(len(panel.playbook_packs), 62)
        self.assertEqual(panel.book_set_status.text(), "Modern 31, Classic 1")
        self.assertIn("Modern 31, Classic 1)", panel._playbook_label())        # none of ours is counted as another pack

    def page(self, facade):
        host = _FacadeHost(facade)
        host.source_ready = True
        for name in ("own_play_teams", "own_play_counts", "own_play_conflicts", "use_classic_books", "remove_own_plays"):
            setattr(host, name, getattr(facade, name))
        panel = PlaybooksPanel(host)
        self.addCleanup(panel.deleteLater)
        book = _book(asset_id=asset("DAL"), name="DAL", formation_name="I Pro", play_name="Quick Test", family_id=0,
                     outer_index=ENTRIES["DAL"])
        panel._all_books = (book,)
        panel.selected_asset_id = book.asset_id
        panel.refresh_book_set()
        return panel

    def test_playbooks_page_says_it_and_asks_once_after_a_change(self):
        facade = facade_with([("DAL", "play_assignment_route")], packs.TEAM_BOOKS)
        panel = self.page(facade)
        self.assertFalse(panel.own_plays_note.isHidden())
        with mock.patch("mod_editor.gui.playbooks_panel_qt.ask_classic", return_value=False) as ask:
            panel._offer_classic()
            panel._offer_classic()
        ask.assert_called_once()
        panel.own_plays_button.click()
        self.assertTrue(panel.own_plays_note.isHidden())
        self.assertEqual(facade.project_softdrink_book_set()["classic_teams"], ("DAL",))

    def test_the_way_back_takes_the_own_plays_out_only_when_wanted(self):
        facade = facade_with([("DAL", "play_create")], [team for team in packs.TEAM_BOOKS if team != "DAL"])
        panel = self.page(facade)
        with mock.patch.object(dialogs, "ask_modern", return_value=False):
            panel.book_modern_button.click()
        self.assertEqual((facade.own_play_teams(), facade.project_softdrink_book_set()["classic_count"]), (("DAL",), 1))
        self.assertTrue(panel.book_classic_button.isChecked())
        with mock.patch.object(dialogs, "ask_modern", return_value=True):
            panel.book_modern_button.click()
        self.assertEqual((facade.own_play_teams(), facade.project_softdrink_book_set()["modern_count"]), ((), 32))

    def test_modern_for_all_clubs_asks_first_and_no_changes_nothing(self):
        facade = facade_with([("DAL", "play_formation_create"), ("DAL", "play_create"), ("NYG", "play_assignment_route")], ["KC"])
        self.assertEqual(facade.own_play_counts(), {"DAL": (1, 1, 0), "NYG": (0, 0, 1)})
        panel = self.page(facade)
        build = SimpleNamespace(_book_host=lambda: panel.host, refresh_book_set=mock.Mock(), _sync_packs_to_host=mock.Mock(),
                                set_playbook_packs=mock.Mock(), book_set_changed=mock.Mock())
        from mod_editor.gui.build_panel_qt import BuildPanel
        ways = (panel.book_all_modern_button.click, lambda: BuildPanel._apply_book_set(build, None),
                lambda: BuildPanel._apply_book_set(build, ["DAL", "NYG", "KC"]))
        for way in ways:
            with mock.patch.object(dialogs, "ask_modern", return_value=False) as ask:
                way()
            self.assertEqual(ask.call_args.args[1], {"DAL": (1, 1, 0), "NYG": (0, 0, 1)})
            self.assertEqual((facade.own_play_teams(), facade.project_softdrink_book_set()["modern_teams"]), (("DAL", "NYG"), ("KC",)))
        with mock.patch.object(dialogs, "ask_modern") as ask:                      # clubs without own plays, and None: no question
            BuildPanel._apply_book_set(build, ["KC", "GB"])
            BuildPanel._apply_book_set(build, [])
        ask.assert_not_called()
        self.assertEqual(facade.own_play_teams(), ("DAL", "NYG"))
        with mock.patch.object(dialogs, "ask_modern", return_value=True):
            panel.book_all_modern_button.click()
        self.assertEqual((facade.own_play_teams(), facade.project_softdrink_book_set()["modern_count"]), ((), 32))

    def test_the_question_names_what_goes_and_whose(self):
        self.assertEqual(check.own_play_words({"DAL": (2, 1, 0), "NYG": (0, 0, 1)}),
                         "2 own formations and 1 own play for the Cowboys, and 1 copied route for the Giants")
        said = []
        with mock.patch.object(QMessageBox, "exec_", lambda box: said.append(box.text()) or box.escapeButton().click()):
            self.assertFalse(dialogs.ask_modern(None, {"DAL": (2, 2, 0)}))
        self.assertEqual(said, ["Your project has 2 own formations and 2 own plays for the Cowboys. They cannot go into the 2026 playbook yet."])

    def test_the_questions_have_the_one_press_and_a_way_out(self):
        for ask, wanted in ((lambda: dialogs.ask_classic(None, ("DAL",)), "Use Classic for the Cowboys"),
                            (lambda: dialogs.ask_modern(None, {"DAL": (1, 1, 0)}), "Take my plays out, use 2026")):
            for take in (True, False):
                def answer(box):
                    texts = [button.text().replace("&", "") for button in box.buttons()]
                    self.assertIn(wanted, texts)
                    (box.buttons()[texts.index(wanted)] if take else box.escapeButton()).click()
                with self.subTest(wanted=wanted, take=take), mock.patch.object(QMessageBox, "exec_", answer):
                    self.assertIs(ask(), take)


class WizardTests(unittest.TestCase):
    def setUp(self):
        self.facade = _SourceReadyFacade(facade_with([], packs.TEAM_BOOKS))
        self.wizard = wizard_qt.CreatePlayWizard(self.facade)
        self.addCleanup(self.wizard.deleteLater)
        self.wizard.flush_build_choices, self.wizard.book_set_changed = mock.Mock(), mock.Mock()
        self.book = SimpleNamespace(book_name="DAL", asset_id=asset("DAL"))

    def save_a_play(self):
        self.facade._session._play_creates["x"] = SimpleNamespace(asset_id=asset("DAL"), selector="x")
        return self.wizard.settle_books()

    def test_asked_when_the_club_is_chosen_and_done_when_the_play_is_saved(self):
        with mock.patch.object(wizard_qt, "ask_classic", return_value=True) as ask:
            self.assertTrue(self.wizard.agree_classic(self.book))
            self.assertTrue(self.wizard.agree_classic(self.book))
            self.assertEqual(self.facade.project_softdrink_book_set()["modern_count"], 32)   # closing now changes nothing
            words = self.save_a_play()
        ask.assert_called_once()
        self.assertIn("The Cowboys now use the 2004 playbook plus your own plays", words)
        self.assertEqual(self.facade.project_softdrink_book_set()["classic_teams"], ("DAL",))
        self.wizard.flush_build_choices.assert_called_once()
        self.wizard.book_set_changed.assert_called_once()
        self.assertEqual(self.wizard.settle_books(), "")

    def test_choose_another_club_stays_on_the_first_page(self):
        with mock.patch.object(wizard_qt, "ask_classic", return_value=False):
            self.assertFalse(self.wizard.agree_classic(self.book))
            self.assertIn("press Use Classic for the Cowboys on the Build page", self.save_a_play())
        self.assertEqual(self.facade.project_softdrink_book_set()["modern_count"], 32)

    def test_a_club_on_classic_and_a_utility_book_are_not_asked(self):
        self.facade.set_softdrink_book_set(["KC"])
        with mock.patch.object(wizard_qt, "ask_classic") as ask:
            self.assertTrue(self.wizard.agree_classic(self.book))
            self.assertTrue(self.wizard.agree_classic(SimpleNamespace(book_name="GEN", asset_id=asset("GEN"))))
            self.assertEqual(self.save_a_play(), "")
        ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()
