"""Opening a page shows no label as a window of its own (139 of them flashed up on the Gameplay page)."""
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PyQt5.QtCore import QEvent, QObject
from PyQt5.QtWidgets import QApplication, QWidget

from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel


class LooseWindows(QObject):
    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Show and isinstance(watched, QWidget) and watched.isWindow():
            self.seen.append(f"{type(watched).__name__} {getattr(watched, 'text', str)()[:40]!r}")
        return False


class PagesOpenWithoutLooseWindows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The class holds it: as a local name it was gone, with every window, before the clean-up ran.
        cls.app = QApplication.instance() or QApplication([])

    def test_the_gameplay_page(self):
        app = self.app
        watcher = LooseWindows()
        app.installEventFilter(watcher)
        try:
            panel = GameplayPatchesPanel()
        finally:
            app.removeEventFilter(watcher)
        self.addCleanup(panel.deleteLater)
        self.assertEqual(watcher.seen, [])
        shown = [key for key, label in panel._helpers.items() if not label.isHidden()]
        self.assertTrue(shown, "the explanations are still there")
        self.assertTrue(all(label.text() for key, label in panel._helpers.items() if key in shown))


if __name__ == "__main__":
    unittest.main()
