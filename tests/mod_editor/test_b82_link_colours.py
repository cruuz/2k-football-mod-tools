"""The links of the first page have the theme's colour (they were Qt's dark blue on the dark page)."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [str(Path(__file__).resolve().parents[2])]

from PyQt5.QtCore import QPoint  # noqa: E402
from PyQt5.QtWidgets import QApplication, QLabel  # noqa: E402

from mod_editor.gui import studio_qt  # noqa: E402
from mod_editor.gui.home_qt import HomePage  # noqa: E402
from mod_editor.gui.ux_text import theme_tokens  # noqa: E402

APP = QApplication.instance() or QApplication([])


class LinkColours(unittest.TestCase):
    def test_the_first_pages_links_in_both_themes(self):
        before = APP.palette()
        self.addCleanup(APP.setPalette, before)
        for theme in ("dark", "light"):
            with self.subTest(theme):
                APP.setPalette(APP.style().standardPalette())
                window = studio_qt.StudioMainWindow(studio_qt.BrowseOnlyFacade(), theme=theme)
                self.addCleanup(window.deleteLater)
                window.resize(1200, 760)
                window.show()
                APP.processEvents()
                label = next(item for item in window.findChild(HomePage).findChildren(QLabel) if '<a href="faq"' in item.text())
                picture = label.grab().toImage()
                colours = {picture.pixelColor(QPoint(x, y)).name() for x in range(picture.width()) for y in range(picture.height())}
                self.assertIn(theme_tokens(theme)["link"].lower(), colours)
                self.assertNotIn("#0000ff", colours)
                window.close()


class WindowsScale(unittest.TestCase):
    def test_only_windows_keeps_its_scale_of_150_percent(self):
        code = ("import os, sys; sys.path.insert(0, os.getcwd())\n"
                "from PyQt5.QtWidgets import QApplication\n"
                "from mod_editor.gui import studio_qt\n"
                "QApplication.exec_ = lambda *_a: 0\n"
                "studio_qt.launch_studio(studio_qt.BrowseOnlyFacade())\n"
                "print(int(QApplication.highDpiScaleFactorRoundingPolicy()), flush=True); os._exit(0)")
        done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
                              timeout=180, env=dict(os.environ, QT_QPA_PLATFORM="offscreen", MOD_STUDIO_NO_UPDATE_CHECK="1"))
        # 5 = PassThrough on Windows, 1 = Round elsewhere: Linux desktops report odd values too (98, 101 dpi)
        self.assertEqual(done.stdout.split()[-1:], ["5" if sys.platform == "win32" else "1"], done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
