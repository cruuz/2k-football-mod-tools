"""APF Studio: the small Xenia patch windows show all of their text (beta 82).

"Charged abilities" opened 340 pixels high: its explanation stopped in the middle of a sentence and the last line was cut off."""

import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication, QDialog, QLabel

from mod_editor.apf_studio import gui
from tests.window_fonts import use_a_font


class ToolWindowTests(unittest.TestCase):
    def test_no_wrapped_text_is_cut_off(self):
        app = QApplication.instance() or QApplication([])
        use_a_font(app)
        cut, opened = [], []

        def look(dialog):
            dialog.show()
            app.processEvents()
            opened.append(dialog.windowTitle())
            cut.extend((dialog.windowTitle(), label.text()[:50], label.height(), label.heightForWidth(label.width()))
                       for label in dialog.findChildren(QLabel)
                       if label.isVisible() and label.wordWrap() and label.height() < label.heightForWidth(label.width()))
            dialog.hide()
            return 0

        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            window = gui.ApfStudioMainWindow()
            try:
                with patch.object(QDialog, "exec_", look):
                    window._fourth_down_triggers()
                    window._charge_abilities()
                    window._gold_abilities()
                    window._community_patches()
            finally:
                window.deleteLater()
        self.assertEqual(len(opened), 4, opened)
        self.assertEqual(cut, [])


if __name__ == "__main__":
    unittest.main()
