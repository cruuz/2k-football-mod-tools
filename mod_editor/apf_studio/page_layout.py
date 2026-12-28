"""Shared APF workspace spacing, responsive controls and persistent actions."""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer
from PyQt5.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QFrame, QHBoxLayout, QLabel,
    QAbstractScrollArea, QFormLayout, QGridLayout, QHeaderView, QLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QTableView, QTabWidget, QToolButton, QTreeView, QVBoxLayout, QWidget,
)


class FlowLayout(QLayout):
    """Wrap a toolbar without shrinking button labels or hiding controls."""
    def __init__(self):
        super().__init__()
        self.items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientations(Qt.Horizontal)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    def sizeHint(self):
        return QSize(320, self.heightForWidth(640))

    def minimumSize(self):
        return QSize(0, 0)

    def _arrange(self, rect, apply):
        x, y, height = rect.x(), rect.y(), 0
        for item in self.items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            width = min(size.width(), rect.width())
            if x > rect.x() and x + width > rect.right() + 1:
                x, y, height = rect.x(), y + height + self.spacing(), 0
            h = item.heightForWidth(width) if item.hasHeightForWidth() else size.height()
            if apply:
                item.setGeometry(QRect(x, y, width, h))
            x += width + self.spacing()
            height = max(height, h)
        return y - rect.y() + height


class WorkspaceTabs(QTabWidget):
    """An inactive workspace must not set the active workspace's minimum size."""
    def minimumSizeHint(self):
        return QSize(0, 0)

    def sizeHint(self):
        return QSize(760, 420)


def _responsive_layout(layout):
    """Only flat control toolbars wrap; content splitters keep their identities."""
    for index in range(layout.count()):
        item = layout.itemAt(index)
        child = item.layout()
        if child is None:
            continue
        widgets = [child.itemAt(i).widget() for i in range(child.count())
                   if child.itemAt(i).widget() is not None]
        controls = (QPushButton, QToolButton, QComboBox, QLineEdit, QLabel)
        if (isinstance(child, QHBoxLayout) and len(widgets) >= 3
                and all(isinstance(w, controls) for w in widgets)
                and sum(w.sizeHint().width() for w in widgets) > 540
                and all(child.itemAt(i).layout() is None for i in range(child.count()))):
            replacement = FlowLayout()
            while child.count():
                replacement.addItem(child.takeAt(0))
            layout.removeItem(child)
            child.setParent(None)
            if isinstance(layout, QVBoxLayout):
                layout.insertLayout(index, replacement)
            else:
                layout.addItem(replacement)
        else:
            _responsive_layout(child)


class WheelScrollsThePage(QObject):
    """The wheel over a number or a list scrolls the page. It changes the value only after a click into the field."""

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel and not watched.hasFocus():
            area = watched.parentWidget()
            while area is not None and not (isinstance(area, QAbstractScrollArea) and area.verticalScrollBar().maximum()):
                area = area.parentWidget()
            if area is not None:
                QApplication.sendEvent(area.verticalScrollBar(), event)
            return True
        return False


def prepare_page(page):
    wheel = WheelScrollsThePage(page)
    layout = QWidget.layout(page)
    if layout:
        layout.setContentsMargins(16, 12, 16, 10)
        layout.setSpacing(8)
    for widget in (page, *page.findChildren(QWidget)):
        if isinstance(widget, QHeaderView):
            continue
        if isinstance(widget, (QAbstractSpinBox, QComboBox)):
            if widget.focusPolicy() == Qt.WheelFocus:
                widget.setFocusPolicy(Qt.StrongFocus)
            widget.installEventFilter(wheel)
        if isinstance(widget, QPushButton) and widget.sizePolicy().horizontalPolicy() == QSizePolicy.Ignored:
            # A row counts an 'Ignored' width as 0: the scorebug page's buttons lay on top of each other.
            widget.setSizePolicy(QSizePolicy.Preferred, widget.sizePolicy().verticalPolicy())
        child_layout = QWidget.layout(widget)
        if child_layout:
            child_layout.setSizeConstraint(QLayout.SetNoConstraint)
            _responsive_layout(child_layout)
        if isinstance(widget, QTabWidget):
            widget.setUsesScrollButtons(True)
            widget.setElideMode(Qt.ElideRight)
            widget.tabBar().setExpanding(False)
            widget.setMinimumWidth(0)
        elif isinstance(widget, QComboBox):
            widget.setMinimumWidth(min(widget.minimumWidth(), 100))
            widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        elif isinstance(widget, QAbstractItemView):
            widget.setMinimumSize(0, 80)
            widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        elif isinstance(widget, QLabel):
            if widget.minimumWidth() > 0 and widget.minimumWidth() == widget.maximumWidth():
                continue  # Fixed artwork previews and data swatches keep their canvas.
            if len(widget.text()) > 65 or widget.wordWrap():
                widget.setMinimumWidth(0)
                widget.setWordWrap(True)
                widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                if widget.objectName() in ("findingText", "contractText", "metadataText", "mutedLabel", "pageSummary"):
                    widget.setMaximumHeight(42)
                    widget.setProperty("apfCompact", len(widget.text()) > 160)
                    if widget.text() and not widget.toolTip():
                        widget.setToolTip(widget.text())
        elif isinstance(widget, QSplitter):
            widget.setChildrenCollapsible(False)
            for i in range(widget.count()):
                child = widget.widget(i)
                child.setMinimumWidth(0)
                child.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
    page.setMinimumWidth(0)


def _needed(item, width):
    """The height a widget or layout needs at this width, with only the open tab of each tab stack counted.

    Qt's own minimum is no help here: the tab stacks and wrapped toolbars report none (see above), so that a page never widens
    the window. On a 1366 x 768 or a 150 % laptop their contents were squeezed until buttons and fields lay on top of each other."""
    if isinstance(item, QLayout):
        margins = item.contentsMargins()
        inner, frame = width - margins.left() - margins.right(), margins.top() + margins.bottom()
        if isinstance(item, FlowLayout):
            return item.heightForWidth(width)
        parts = [item.itemAt(index) for index in range(item.count())]
        if isinstance(item, (QGridLayout, QFormLayout)):
            rows = {}
            for index, part in enumerate(parts):
                if isinstance(item, QGridLayout):
                    row, column, tall, wide = item.getItemPosition(index)
                    share = inner * wide // max(1, item.columnCount())
                else:
                    (row, role), tall, share = item.getItemPosition(index), 1, inner
                rows[row] = max(rows.get(row, 0), _needed(part, share) // tall)
            heights = [height for height in rows.values() if height]
            return frame + sum(heights) + max(0, item.verticalSpacing()) * max(0, len(heights) - 1)
        # Beside a picture a row of buttons has less width and wraps into more lines than over the full width.
        side_by_side = isinstance(item, QHBoxLayout)
        heights = [height for height in (_needed(part, part.geometry().width() if side_by_side and part.geometry().width() > 40 else inner)
                                         for part in parts) if height]
        if side_by_side or not heights:
            return frame + max(heights, default=0)
        return frame + sum(heights) + item.spacing() * (len(heights) - 1)
    if not isinstance(item, QWidget):                   # a QLayoutItem
        inside = item.layout() or item.widget()
        height = _needed(inside, width) if inside is not None else item.minimumSize().height()
        if item.widget() is not None and QWidget.layout(inside) is not None and item.hasHeightForWidth() and not inside.isHidden():
            height = max(height, min(item.heightForWidth(width), inside.maximumHeight()))   # Qt 5 never makes such a panel lower
        return height
    if item.isHidden():
        return 0
    if isinstance(item, QTabWidget):
        page = item.currentWidget()
        height = item.tabBar().sizeHint().height() + 6 + (_needed(page, width - 4) if page else 0)
    elif isinstance(item, QSplitter):
        across = item.orientation() == Qt.Horizontal
        parts = [_needed(item.widget(i), item.widget(i).width() if across and item.widget(i).width() > 40 else width)
                 for i in range(item.count())]
        height = max(parts, default=0) if across else sum(parts) + item.handleWidth() * max(0, len(parts) - 1)
    elif isinstance(item, QAbstractScrollArea):
        height = max(item.minimumHeight(), 120 if isinstance(item, (QAbstractItemView, QScrollArea)) else 60)
    elif QWidget.layout(item) is not None and item.minimumHeight() == 0:
        height = _needed(QWidget.layout(item), width)
    else:
        height = item.minimumHeight() or item.minimumSizeHint().height()
        if item.minimumHeight() == 0 and item.hasHeightForWidth():
            height = max(height, item.heightForWidth(max(1, width)))
    return min(height, item.maximumHeight())


class EmptyState(QFrame):
    """A list viewport owns its empty guidance; model rows remain untouched."""
    def __init__(self, view, window):
        super().__init__(view.viewport())
        self.view, self.window = view, window
        self._list_floor = view.minimumHeight()
        self.setObjectName("emptyState")
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 12, 12, 12)
        self.text = QLabel("Load your APF game to browse this list.")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.load = QToolButton()
        self.load.setText("Load APF Game")
        self.load.setObjectName("primaryButton")
        self.load.setPopupMode(QToolButton.InstantPopup)
        self.load.setMenu(window.open_source_button.menu())
        box.addWidget(self.text)
        box.addWidget(self.load, 0, Qt.AlignHCenter)
        view.viewport().installEventFilter(self)
        model = view.model()
        if model:
            model.rowsInserted.connect(self.update_state)
            model.rowsRemoved.connect(self.update_state)
            model.modelReset.connect(self.update_state)
        self.update_state()

    def update_state(self, *_args):
        ready = self.window.facade.source_ready
        self.text.setText("No matching items. Clear the search or change the filters." if ready
                          else "Load your APF game to browse this list.")
        self.load.setVisible(not ready)
        model = self.view.model()
        shown = not ready or model is not None and model.rowCount() == 0
        self.setVisible(shown)
        width = min(360, max(0, self.parentWidget().width() - 16))
        # The list stays high enough for the whole note and its button. On a small screen a table with a header cut both off.
        floor = self._list_floor
        if shown and width > 100:
            header = self.view.horizontalHeader() if isinstance(self.view, QTableView) else self.view.header() if isinstance(self.view, QTreeView) else None
            around = 2 * self.view.frameWidth() + self.view.horizontalScrollBar().sizeHint().height() + (header.sizeHint().height() if header and not header.isHidden() else 0)
            floor = max(floor, min(self.sizeHint().height() + around, self.view.maximumHeight()))
        if self.view.minimumHeight() != floor:
            self.view.setMinimumHeight(floor)
        self.resize(width, min(self.sizeHint().height(), self.parentWidget().height()))
        self.move(max(0, (self.parentWidget().width() - width) // 2),
                  max(0, (self.parentWidget().height() - self.height()) // 2))

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Resize, QEvent.Show):
            self.update_state()
        return False


class PageViewport(QScrollArea):
    """Bounded workspace with a fixed action footer and an adaptive page width.

    Scroll only when the selected editor needs more vertical room. Every page
    shares the same footer; its buttons delegate to the existing writer actions,
    retaining the source gates, progress runner and error handling.
    """
    def __init__(self, page, window):
        super().__init__()
        self.page, self.window = page, window
        self.setObjectName("pageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        prepare_page(page)
        self.setWidget(page)
        page.setAutoFillBackground(False)
        self.footer = QFrame(self)
        self.footer.setObjectName("footer")
        row = QHBoxLayout(self.footer)
        row.setContentsMargins(16, 6, 16, 6)
        self.status = QLabel("Select an item to inspect it.")
        self.status.setObjectName("mutedLabel")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status, 1)
        self.actions = []
        for _ in range(3):
            button = QPushButton()
            button.setProperty("apfActionProxy", True)
            row.addWidget(button)
            self.actions.append(button)
        self._targets = []
        self.header_action = next((button for button in page.findChildren(QPushButton)
                                   if button.property("apfActionProxy")), None)
        if self.header_action:
            self.header_action.clicked.connect(lambda: self._trigger(0))
        for i, button in enumerate(self.actions):
            button.clicked.connect(lambda _checked=False, index=i: self._trigger(index))
        views = []
        for view in page.findChildren(QAbstractItemView):
            ancestor = view.parentWidget()
            while ancestor is not None and not isinstance(ancestor, QComboBox):
                ancestor = ancestor.parentWidget()
            if ancestor is None and not isinstance(view, QHeaderView) and view.objectName() != "workspaceLauncher":
                views.append(view)
                view.activated.connect(lambda _index, selected=view: self.focus_inspector(selected))
        self.empty_states = [EmptyState(view, window) for view in views if view.model() is not None]
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh_actions)
        self._timer.timeout.connect(self._fit_height)
        self._tab_stacks = page.findChildren(WorkspaceTabs)
        self._fitting = False
        for tabs in page.findChildren(QTabWidget):
            tabs.currentChanged.connect(self._fit_height)
        self.refresh_actions()

    def _trigger(self, index):
        if index < len(self._targets):
            self._targets[index].click()

    def focus_inspector(self, view):
        """Selection already opens the record; Enter transfers keyboard focus."""
        child = view
        while child is not self.page and child.parentWidget() is not None:
            parent = child.parentWidget()
            if isinstance(parent, QSplitter):
                position = parent.indexOf(child)
                if 0 <= position < parent.count() - 1:
                    inspector = parent.widget(position + 1)
                    fields = [widget for widget in inspector.findChildren(QWidget)
                              if widget.isVisibleTo(self.page) and widget.isEnabled()
                              and widget.focusPolicy() & Qt.TabFocus]
                    target = fields[0] if fields else inspector
                    if not fields:
                        target.setFocusPolicy(Qt.StrongFocus)
                    target.setFocus(Qt.ShortcutFocusReason)
                    self.ensureWidgetVisible(target)
                    return
            child = parent

    def refresh_actions(self):
        buttons = [b for b in self.page.findChildren(QPushButton)
                   if b.isVisibleTo(self.page) and not b.property("apfActionProxy")
                   and b.objectName() in ("primaryButton", "secondaryButton", "dangerQuietButton")]
        primary = [b for b in buttons if b.objectName() == "primaryButton"]
        primary.sort(key=lambda b: (not b.text().casefold().startswith(("replace", "apply", "stage", "design")),
                                    not b.isEnabled()))
        chosen = primary[:1]
        chosen += [b for b in buttons if b.objectName() != "primaryButton"
                   and b.text().casefold().startswith(("export", "revert", "preview"))][:2]
        self._targets = chosen
        if self.header_action is not None:
            self.header_action.setVisible(bool(chosen))
            if chosen:
                self.header_action.setText(chosen[0].text())
                self.header_action.setToolTip(chosen[0].toolTip())
                self.header_action.setEnabled(chosen[0].isEnabled())
        for index, button in enumerate(self.actions):
            button.setVisible(index < len(chosen))
            if index < len(chosen):
                target = chosen[index]
                button.setText(target.text())
                button.setEnabled(target.isEnabled())
                button.setToolTip(target.toolTip())
                if button.objectName() != target.objectName():
                    button.setObjectName(target.objectName())
                    button.style().unpolish(button)
                    button.style().polish(button)
        self.status.setText("Select an item to inspect it.  Ctrl+F Search · Enter Inspect" if self.window.facade.source_ready
                            else "Load your APF game to begin.")
        for state in self.empty_states:
            state.update_state()

    def resizeEvent(self, event):
        self.setViewportMargins(0, 0, 0, 48)
        super().resizeEvent(event)
        self.footer.setGeometry(0, max(0, self.height() - 48), self.width(), 48)
        self.page.setMaximumWidth(self.viewport().width())
        self._fit_height()
        self.page.resize(self.viewport().width(), self.page.height())

    def _fit_height(self, *_args):
        # Top-level tab stacks get the available height. Long individual
        # inspectors retain their own vertical scroll areas. A page that needs
        # more than there is scrolls.
        if not self._tab_stacks or self._fitting:
            return
        self._fitting = True
        try:
            # A row beside a picture is measured at the width it has now. Right after a change of tab or size that is still the
            # old width: measure again with the new layout until the heights hold, or buttons lie on the preview for a moment.
            for _ in range(5):
                room = self.viewport().height()
                needed = _needed(QWidget.layout(self.page), self.viewport().width())
                heights = [_needed(tabs, tabs.width()) if needed > room else 0 for tabs in self._tab_stacks]
                wanted = (needed if needed > room else 0, max(needed, room), heights)
                if wanted == (self.page.minimumHeight(), self.page.maximumHeight(), [t.minimumHeight() for t in self._tab_stacks]):
                    break
                for tabs, height in zip(self._tab_stacks, heights):     # or the panels above them keep what the tabs need
                    tabs.setMinimumHeight(height)
                self.page.setMinimumHeight(wanted[0])
                self.page.setMaximumHeight(wanted[1])
                if not self.isVisible():
                    break
                QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        finally:
            self._fitting = False

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_actions()
        self._fit_height()
        self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)
