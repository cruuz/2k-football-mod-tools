"""APF Studio: every page and tab stays usable on a laptop screen (beta 82).

At the default window size the scorebug page and the custom team colors, and at 1366 x 768 or 1920 x 1080 with 150 % nearly every
page, had buttons and fields squeezed on top of each other. A page that needs more height scrolls now."""

import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QPoint, QPointF, QRect, Qt
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QHeaderView, QLabel, QLineEdit, QPlainTextEdit,
    QScrollArea, QSpinBox, QTabBar, QTabWidget, QVBoxLayout, QWidget,
)

from mod_editor.apf_studio import gui, page_layout
from tests.window_fonts import use_a_font

KINDS = (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QComboBox, QLabel, QLineEdit, QPlainTextEdit)


def overlaps(page):
    groups = {}
    for widget in page.findChildren(QWidget):
        parent, inside = widget.parentWidget(), False
        while parent is not None and not inside:
            inside, parent = isinstance(parent, (QAbstractItemView, QComboBox, QAbstractSpinBox, QLineEdit)), parent.parentWidget()
        if isinstance(widget, KINDS) and not isinstance(widget, QHeaderView) and not inside and widget.isVisible():
            groups.setdefault(widget.parentWidget(), []).append(widget)
    found = []
    for group in groups.values():
        for index, one in enumerate(group):
            for other in group[index + 1:]:
                both = one.geometry() & other.geometry()
                if both.width() > 3 and both.height() > 3:
                    found.append(" / ".join(f"{type(w).__name__} {getattr(w, 'text', str)()[:30]!r}" for w in (one, other)))
    return found


def out_of_reach(window):
    """Buttons and fields that lie outside their panel, where no scroll bar leads to them."""
    found = []
    for widget in window.findChildren(QWidget):
        if not isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QAbstractSpinBox)) or not widget.isVisible():
            continue
        if isinstance(widget.parentWidget(), (QAbstractItemView, QComboBox, QAbstractSpinBox, QLineEdit, QTabBar)):
            continue
        shown, child = widget.rect(), widget
        while child is not window and child.parentWidget() is not None and not shown.isEmpty():
            parent = child.parentWidget()
            area = parent.parentWidget()
            shown = QRect(child.mapToParent(shown.topLeft()), shown.size())
            if isinstance(area, QScrollArea) and area.viewport() is parent:
                room = parent.rect()                                # what a scroll bar can bring into view
                if area.horizontalScrollBar().maximum():
                    room = room.united(QRect(child.x(), room.y(), child.width(), room.height()))
                room = room.united(QRect(room.x(), child.y(), room.width(), child.height()))
                shown = QRect(0, 0, min((shown & room).width(), parent.width()), min((shown & room).height(), parent.height()))
            else:
                shown &= parent.rect()
            child = parent
        if shown.width() < min(24, widget.width()) or shown.height() < widget.height() // 2:
            found.append(f"{type(widget).__name__} {getattr(widget, 'text', str)()[:30]!r}")
    return found


class PagesFitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        use_a_font(cls.app)

    def test_nothing_lies_on_top_of_anything(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"HOME": folder, "USERPROFILE": folder}):
            window = gui.ApfStudioMainWindow()
            self.addCleanup(window.deleteLater)
            window.show()
            for size in ((887, 464), (1256, 672), (1480, 920)):
                window.resize(*size)
                for row, (category, page) in enumerate(window._pages.items()):
                    window.navigation.setCurrentRow(row)
                    tabs = next(iter(page.findChildren(QTabWidget)), None)
                    for index in range(tabs.count() if tabs else 1):
                        if tabs:
                            tabs.setCurrentIndex(index)
                        for _ in range(4):
                            self.app.processEvents()
                        with self.subTest(size=size, page=category.value, tab=tabs.tabText(index) if tabs else ""):
                            self.assertEqual(overlaps(page), [])
                            self.assertEqual(out_of_reach(window), [])
                            view = window.pages.currentWidget()
                            cut = [type(state.view).__name__ for state in view.empty_states if state.isVisible()
                                   and state.view.maximumHeight() > 300 and state.height() < state.sizeHint().height()]
                            self.assertEqual(cut, [], "the note in an empty list is cut off")
                            self.assertLessEqual(page.width(), view.viewport().width())
            window.hide()

    def test_the_wheel_scrolls_the_page_and_changes_no_value(self):
        page = QWidget()
        rows = QVBoxLayout(page)
        number, choice = QSpinBox(), QComboBox()
        number.setValue(50)
        choice.addItems(["one", "two", "three"])
        choice.setCurrentIndex(1)
        rows.addWidget(number)
        rows.addWidget(choice)
        rows.addStretch(1)
        page_layout.prepare_page(page)
        page.setMinimumHeight(3000)
        area = QScrollArea()
        self.addCleanup(area.deleteLater)
        area.setWidgetResizable(True)
        area.setWidget(page)
        area.resize(300, 300)
        area.show()
        self.app.processEvents()
        area.setFocus()

        def turn(field):
            point = QPointF(field.rect().center())
            self.app.sendEvent(field, QWheelEvent(point, QPointF(field.mapToGlobal(point.toPoint())), QPoint(), QPoint(0, -120),
                                                  Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
        for field in (number, choice):
            before = area.verticalScrollBar().value()
            turn(field)
            self.assertGreater(area.verticalScrollBar().value(), before)
        self.assertEqual((number.value(), choice.currentIndex()), (50, 1))
        area.activateWindow()
        number.setFocus()
        self.app.processEvents()
        if number.hasFocus():
            turn(number)
            self.assertEqual(number.value(), 49)
        area.hide()


if __name__ == "__main__":
    unittest.main()
