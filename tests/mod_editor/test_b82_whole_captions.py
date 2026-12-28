"""A button is as wide as its caption: no "esign Formation" on the Playbooks page, no text cut on a small screen."""
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PyQt5.QtCore import QRect
from PyQt5.QtWidgets import QApplication, QPushButton, QWidget

from mod_editor.gui import fit_first_window, studio_qt
from mod_editor.gui.home_qt import HomePage


class WholeCaptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_every_page_holds_its_captions(self):
        """Measured without the style's padding, the row under the plays read "esign Formation" on Windows."""
        window = studio_qt.StudioMainWindow(studio_qt.BrowseOnlyFacade(), theme="dark", offer_recovery=False)
        self.addCleanup(window.close)
        window.resize(1073, 569)
        window.show()
        for row in range(1, window.pages.count()):
            key = window._navigation_key(row)
            window._ensure_workspace(row)
            window.pages.setCurrentIndex(row)
            self.app.processEvents()
            buttons = [b for b in window.pages.widget(row).findChildren(QPushButton)
                       if b.text() and not b.property("elidesText") and b.maximumWidth() >= b.sizeHint().width()]
            for button in buttons:
                with self.subTest(page=key, button=button.text()):
                    self.assertGreaterEqual(button.minimumWidth(), button.sizeHint().width())

    def test_the_first_window_has_room_for_its_title_bar(self):
        for width, height in ((1366, 768), (1280, 672), (1097, 569), (1920, 1040)):
            window = QWidget()
            window.resize(1480, 920)
            area = QRect(0, 0, width, height)
            fit_first_window(window, area)
            self.assertGreaterEqual(window.y(), 0)
            self.assertLessEqual(window.y() + window.height() + 40, height)

    def test_cancel_keeps_its_width_and_place_while_the_disc_is_made(self):
        """The line beside it is hidden then, and Cancel went across the whole page."""
        window = studio_qt.StudioMainWindow(studio_qt.BrowseOnlyFacade(), theme="dark", offer_recovery=False)
        self.addCleanup(window.close)
        window.resize(1480, 920)
        window.show()
        page = window.findChild(HomePage)
        places = []
        for button, face in ((page.start_button, "choose"), (page.cancel_button, "working")):
            page.show_face(face)
            page.cancel_note.setVisible(False)
            self.app.processEvents()
            places.append(button.mapTo(page, button.rect().topLeft()).x())
        self.assertEqual(places[0], places[1])
        self.assertLessEqual(page.cancel_button.width(), page.cancel_button.sizeHint().width() + 8)


if __name__ == "__main__":
    unittest.main()
