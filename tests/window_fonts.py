"""A font for the tests that measure texts in a window.

Qt's offscreen screen finds no fonts by itself on Windows. Every letter is then drawn as a wide box, and a text that fits on every
real computer looks cut off. There the font Windows uses for its own windows is loaded."""

import os
from pathlib import Path
import unittest

from PyQt5.QtGui import QFont, QFontDatabase, QFontMetrics


def use_a_font(app):
    letters = QFontMetrics(app.font())
    if letters.horizontalAdvance("iiiiiiii") < letters.horizontalAdvance("WWWWWWWW"):
        return
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("segoeui.ttf", "tahoma.ttf", "arial.ttf"):
        number = QFontDatabase.addApplicationFont(str(folder / name))
        if number >= 0:
            app.setFont(QFont(QFontDatabase.applicationFontFamilies(number)[0], 9))
            return
    raise unittest.SkipTest("no font on this machine to measure texts with")
