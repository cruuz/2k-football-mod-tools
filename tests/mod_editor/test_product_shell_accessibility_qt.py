"""Headless keyboard, scaling, and screen-reader checks for both product shells."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


import os
import unittest
from unittest.mock import patch


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication, QFrame, QTabWidget  # noqa: E402

from mod_editor.apf_studio.gui import ApfStudioMainWindow  # noqa: E402
from mod_editor.core.product_catalog import ProductCategory  # noqa: E402
from mod_editor.gui.studio_qt import (  # noqa: E402
    BrowseOnlyFacade,
    StudioMainWindow,
)


class ProductShellAccessibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        required_asset = _REPO_ROOT / "reports/assets/nfl2k5_team_select_card_inventory.json"
        if not required_asset.exists():
            raise unittest.SkipTest(f"Missing asset: {required_asset}")
        self.two_k5 = StudioMainWindow(eager_pages=True,
            facade=BrowseOnlyFacade(), offer_recovery=False
        )
        self.apf = ApfStudioMainWindow(offer_recovery=False)
        self.application.processEvents()

    def tearDown(self) -> None:
        self.two_k5.deleteLater()
        self.apf.deleteLater()
        self.application.processEvents()

    def test_shell_navigation_is_named_and_keyboard_reachable(self) -> None:
        for window in (self.two_k5, self.apf):
            with self.subTest(product=window.windowTitle()):
                self.assertEqual(window.sidebar_shortcut.key().toString(), "Ctrl+1")
                self.assertEqual(window.navigation.accessibleName(), "Modding categories")
                self.assertIn("Ctrl+1", window.navigation.accessibleDescription())
                self.assertIn("Ctrl+1", window.navigation.toolTip())

    def test_2k5_find_shortcut_targets_the_active_page_search(self) -> None:
        self.assertEqual(self.two_k5.find_shortcut.key().toString(), "Ctrl+F")
        self.two_k5.navigation.setCurrentRow(self.two_k5._navigation_row("uniforms_equipment"))   # b780-uxfix: by key
        self.application.processEvents()
        self.assertIs(self.two_k5._current_search_field(), self.two_k5.uniform_search)
        self.two_k5.uniform_search.setText("Giants away")

        self.two_k5._focus_current_search()

        self.assertEqual(self.two_k5.uniform_search.selectedText(), "Giants away")
        self.assertEqual(
            self.two_k5.operation_status.text(),
            "Search ready • type to filter • Esc clears • Ctrl+/ keyboard help",
        )
        self.assertTrue(self.two_k5.uniform_search.property("studioSearch"))
        self.assertIn("Ctrl+F", self.two_k5.uniform_search.accessibleDescription())

    def test_2k5_find_shortcut_reaches_visible_specialist_searches(self) -> None:
        assert self.two_k5._text_roster_panel is not None
        assert self.two_k5._roster_panel is not None
        assert self.two_k5._crib_panel is not None
        assert self.two_k5._playbooks_panel is not None
        expectations = (
            (self.two_k5._navigation_row("rosters_players"), self.two_k5._roster_panel.current_search, "Eli Manning"),
            (self.two_k5._navigation_row("team_identity"), self.two_k5._text_roster_panel.text_search, "salary cap"),
            (self.two_k5._navigation_row("crib"), self.two_k5._crib_panel.search, "team photos"),
            (self.two_k5._navigation_row("playbooks_plays"), self.two_k5._playbooks_panel.search, "shotgun routes"),
        )
        for row, field, query in expectations:
            with self.subTest(page=self.two_k5.navigation.item(row).text().strip()):
                self.two_k5.navigation.setCurrentRow(row)
                self.application.processEvents()
                page = self.two_k5.pages.currentWidget()
                self.assertIsNotNone(page)
                assert page is not None
                self.assertTrue(field.isVisibleTo(page))
                self.assertIs(self.two_k5._current_search_field(), field)

                field.setText(query)
                self.two_k5._focus_current_search()

                self.assertEqual(field.selectedText(), query)
                self.assertEqual(
                    self.two_k5.operation_status.text(),
                    "Search ready • type to filter • Esc clears • Ctrl+/ keyboard help",
                )

    def test_2k5_ctrl_f_on_star_rosters_is_finns_find_player(self) -> None:
        # b81 R1: Finn's Ctrl+F searched the whole league; on Rosters the studio key does the same
        from mod_editor.core import nfl2k5_roster_records as rr
        from tests.mod_editor.test_nfl2k5_roster_records import synthetic_body

        panel = self.two_k5._roster_editor_panel
        self.two_k5.navigation.setCurrentRow(self.two_k5._navigation_row("rosters"))
        self.application.processEvents()
        self.assertEqual(self.two_k5._page_find_handler(), panel.studio_find)
        self.two_k5._show_keyboard_hints()
        self.assertIn("Ctrl+F find player", self.two_k5.operation_status.text())
        self.two_k5._focus_current_search()
        self.assertIsNone(panel._find_dialog, "no roster loaded: the list search takes the key")
        self.assertTrue(self.two_k5.operation_status.text().startswith("Search ready"))
        panel.load_document(rr.load_body(synthetic_body()), label="synthetic")
        self.two_k5._focus_current_search()
        self.assertIsNotNone(panel._find_dialog)
        self.assertTrue(panel._find_dialog.isVisible())
        self.assertTrue(self.two_k5.operation_status.text().startswith("Find player"))
        panel._find_dialog.close()
        self.two_k5.navigation.setCurrentRow(self.two_k5._navigation_row("crib"))
        self.application.processEvents()
        self.assertIsNone(self.two_k5._page_find_handler(), "other pages keep their own search")

    def test_2k5_roster_editors_live_with_players_not_team_identity(self) -> None:
        assert self.two_k5._roster_panel is not None
        assert self.two_k5._text_roster_panel is not None
        rosters_page = self.two_k5._category_pages[
            ProductCategory.ROSTERS_PLAYERS
        ]
        self.assertIsInstance(rosters_page, QTabWidget)
        assert isinstance(rosters_page, QTabWidget)
        self.assertEqual(
            [
                rosters_page.tabText(index)
                for index in range(rosters_page.count())
            ],
            # Player Assets joins a player to the face textures and
            # portrait that belong to them, which the app could not
            # answer before.
            ["Names && Numbers", "Portraits && Faces", "Find player images"],
        )
        self.assertIs(rosters_page.widget(0), self.two_k5._roster_panel)
        self.assertEqual(
            [
                self.two_k5._roster_panel.tabs.tabText(index)
                for index in range(self.two_k5._roster_panel.tabs.count())
            ],
            ["Current Roster Players", "Historical Teams && Players"],
        )
        self.assertEqual(
            [
                self.two_k5._text_roster_panel.tabs.tabText(index)
                for index in range(self.two_k5._text_roster_panel.tabs.count())
            ],
            ["All Text", "Modern mode names"],
        )

    def test_shell_status_and_build_actions_have_screen_reader_copy(self) -> None:
        expectations = (
            (
                self.two_k5,
                self.two_k5.progress_bar,
                "Build a separate modded XISO",
                "xemu",
            ),
            (
                self.apf,
                self.apf.progress,
                "Build a separate modded game folder",
                "Xenia",
            ),
        )
        for window, progress, build_name, emulator in expectations:
            with self.subTest(product=window.windowTitle()):
                self.assertEqual(
                    window.operation_status.accessibleName(),
                    "Current operation status",
                )
                self.assertEqual(
                    progress.accessibleName(), "Current operation progress"
                )
                self.assertEqual(window.build_button.accessibleName(), build_name)
                self.assertIn(
                    emulator.casefold(),
                    window.launch_button.accessibleName().casefold(),
                )
                self.assertTrue(window.build_button.accessibleDescription())
                self.assertTrue(window.launch_button.accessibleDescription())

        hostile_status = '<img src="file:///tmp/status-probe"> Undo literal'
        self.two_k5._set_status(hostile_status)
        self.assertEqual(self.two_k5.operation_status.textFormat(), Qt.PlainText)
        self.assertEqual(self.two_k5.operation_status.text(), hostile_status)

    def test_shell_chrome_can_expand_for_larger_system_fonts(self) -> None:
        for window in (self.two_k5, self.apf):
            header = window.findChild(QFrame, "header")
            footer = window.findChild(QFrame, "footer")
            with self.subTest(product=window.windowTitle()):
                self.assertIsNotNone(header)
                self.assertIsNotNone(footer)
                assert header is not None and footer is not None
                self.assertGreater(header.maximumHeight(), header.minimumHeight())
                self.assertGreater(footer.maximumHeight(), footer.minimumHeight())
                # beta 66: the APF studio installs its theme on the application, not the window
                style = window.styleSheet() or QApplication.instance().styleSheet()
                self.assertIn("QListWidget#assetList:focus", style)
                if window is self.apf:
                    self.assertIn("QListWidget#navigation:focus", style)
                    self.assertIn("border: 2px solid", style)

    def test_2k5_page_list_shows_that_it_has_the_keyboard(self) -> None:
        # beta 81: a mark beside the selected page instead of a frame around the whole list
        nav = self.two_k5.navigation
        def drawn(focused: bool):
            with patch.object(type(nav), "hasFocus", return_value=focused):
                return nav.viewport().grab(nav.visualItemRect(nav.currentItem())).toImage()
        self.assertNotEqual(drawn(True), drawn(False))


if __name__ == "__main__":
    unittest.main()
