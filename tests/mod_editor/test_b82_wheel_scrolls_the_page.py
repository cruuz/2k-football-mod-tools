"""The wheel over a number, a list or a slider scrolls the page; the value changes only after a click into the field.

Every page of the Studio changed what lay under the pointer while a person scrolled past, a rating or a contract too, and
the field even took the focus from the wheel."""
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QDialog, QDoubleSpinBox, QGraphicsScene, QScrollArea, QSlider,
    QSpinBox, QTableWidget, QVBoxLayout, QWidget,
)

from mod_editor.gui import studio_qt, ux_text
from mod_editor.gui.play_designer_qt import FieldView

APP = QApplication.instance() or QApplication([])


def value(field):
    return field.currentIndex() if isinstance(field, QComboBox) else field.value()


def wheel(field, to, delta=-120):
    middle = field.mapToGlobal(field.rect().center())
    return QWheelEvent(QPointF(to.mapFromGlobal(middle)), QPointF(middle), QPoint(), QPoint(0, delta), Qt.NoButton, Qt.NoModifier,
                       Qt.NoScrollPhase, False)


def turn(field, delta=-120):
    """The wheel as the window system gives it: to the window, at the middle of ``field``."""
    window = field.window()
    APP.sendEvent(window.windowHandle(), wheel(field, window, delta))
    APP.processEvents()


def in_sight(field):
    window = field.window()
    under = window.childAt(window.mapFromGlobal(field.mapToGlobal(field.rect().center())))
    return under is not None and (under is field or field.isAncestorOf(under))


def caught(field, delta=-120):
    """Whether the Studio keeps the wheel from ``field``."""
    guard = APP.findChild(ux_text._WheelScrollsThePage)
    return guard.eventFilter(field.window().windowHandle(), wheel(field, field.window(), delta))


def number():
    field = QSpinBox()
    field.setValue(50)
    return field


def decimal():
    field = QDoubleSpinBox()
    field.setValue(50)
    return field


def choice(editable=False):
    field = QComboBox()
    field.addItems([f"choice {n}" for n in range(60)])
    field.setEditable(editable)
    field.setCurrentIndex(30)
    return field


def slider():
    field = QSlider(Qt.Horizontal)
    field.setRange(0, 100)
    field.setValue(50)
    return field


KINDS = dict(number=number, decimal=decimal, choice=choice, typed=lambda: choice(True), slider=slider)


class WheelTests(unittest.TestCase):
    def page(self, field, window=None, scrolls=True):
        """``field`` between other things; a page that scrolls, or a plain one."""
        window = window or QWidget()
        self.addCleanup(window.deleteLater)
        window.resize(300, 300)
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.addWidget(field)
        rows.addStretch(1)
        area = QScrollArea() if scrolls else content
        if scrolls:
            content.setMinimumHeight(3000)
            area.setWidgetResizable(True)
            area.setWidget(content)
        QVBoxLayout(window).addWidget(area)
        window.show()
        ux_text.wheel_scrolls_the_page(window)
        window.activateWindow()
        area.setFocusPolicy(Qt.StrongFocus)
        area.setFocus()
        APP.processEvents()
        return area

    def test_each_kind_scrolls_the_page_and_keeps_its_value_and_the_focus_stays(self):
        for name, make in KINDS.items():
            with self.subTest(kind=name):
                field = make()
                area, before = self.page(field), value(field)
                turn(field)
                self.assertGreater(area.verticalScrollBar().value(), 0)
                self.assertEqual((value(field), field.hasFocus()), (before, False))

    def test_after_a_click_into_the_field_the_wheel_changes_it(self):
        for name, make in KINDS.items():
            with self.subTest(kind=name):
                field = make()
                area, before = self.page(field), value(field)
                field.setFocus()
                self.assertTrue(field.hasFocus())
                self.assertFalse(caught(field))
                APP.sendEvent(field, wheel(field, field))         # Qt hands a made-up event to one widget only
                self.assertNotEqual(value(field), before)
                self.assertEqual(area.verticalScrollBar().value(), 0)

    def test_outside_a_scrolling_page_nothing_is_different(self):
        field = choice()
        self.page(field, scrolls=False)
        turn(field)
        self.assertEqual(value(field), 31)

    def test_an_open_list_scrolls_itself(self):
        field = choice()
        area = self.page(field)
        field.showPopup()
        APP.processEvents()
        view = field.view()
        before = view.verticalScrollBar().value()
        turn(view.viewport())
        self.assertGreater(view.verticalScrollBar().value(), before)
        self.assertEqual(area.verticalScrollBar().value(), 0)
        field.hidePopup()

    def test_a_field_in_a_table_scrolls_the_table(self):
        table = QTableWidget(80, 1)
        field = number()
        table.setCellWidget(1, 0, field)
        area = self.page(table)
        area.widget().setMinimumHeight(0)
        turn(field)
        self.assertEqual(field.value(), 50)
        self.assertGreater(table.verticalScrollBar().value(), 0)
        self.assertEqual(area.verticalScrollBar().value(), 0)

    def test_a_table_at_its_end_lets_the_page_scroll(self):
        table, field = QTableWidget(1, 1), number()
        table.setCellWidget(0, 0, field)
        area = self.page(table)
        turn(field)
        self.assertEqual(field.value(), 50)
        self.assertGreater(area.verticalScrollBar().value(), 0)

    def test_a_dialog_that_opens_later_has_it_too(self):
        self.page(number())
        dialog, field = QDialog(), number()
        self.addCleanup(dialog.deleteLater)
        area = QScrollArea(dialog)
        content = QWidget()
        content.setMinimumSize(200, 3000)
        field.setParent(content)
        area.setWidget(content)
        QVBoxLayout(dialog).addWidget(area)
        dialog.resize(300, 300)
        dialog.show()
        dialog.activateWindow()
        area.setFocus()
        APP.processEvents()
        turn(field)
        self.assertEqual(field.value(), 50)
        self.assertGreater(area.verticalScrollBar().value(), 0)

    def test_the_play_field_keeps_its_own_wheel(self):
        view = FieldView(QGraphicsScene(0, 0, 400, 400))
        area = self.page(view)
        view.window().resize(800, 700)
        APP.processEvents()
        before = view.transform().m11()
        turn(view.viewport(), 120)
        self.assertNotEqual(view.transform().m11(), before)
        self.assertEqual(area.verticalScrollBar().value(), 0)


class StudioTests(unittest.TestCase):
    def test_no_page_changes_what_lies_under_the_pointer(self):
        window = studio_qt.StudioMainWindow(studio_qt.BrowseOnlyFacade(), theme="dark", offer_recovery=False)
        self.addCleanup(window.close)
        window.resize(1366, 768)
        window.show()
        tried = 0
        for row in range(window.pages.count()):
            window._ensure_workspace(row)
            window.pages.setCurrentIndex(row)
            APP.processEvents()
            window.setFocus()
            for field in window.pages.widget(row).findChildren(QWidget):
                if not isinstance(field, (QAbstractSpinBox, QComboBox, QSlider)) or not field.isVisible() or not field.isEnabled():
                    continue
                above = field.parentWidget()
                while above is not None and not isinstance(above, QAbstractScrollArea):
                    above = above.parentWidget()
                if above is None or not in_sight(field):
                    continue
                read = (lambda: value(field)) if hasattr(field, "value") or isinstance(field, QComboBox) else field.text
                with self.subTest(page=window._navigation_key(row), field=field.accessibleName() or field.objectName()):
                    before = read()
                    for delta in (-120, 120):
                        if in_sight(field):                  # the first turn may have scrolled it away
                            self.assertTrue(caught(field, delta))
                            turn(field, delta)
                        self.assertEqual((read(), field.hasFocus()), (before, False))
                tried += 1
        self.assertGreater(tried, 10)


if __name__ == "__main__":
    unittest.main()
