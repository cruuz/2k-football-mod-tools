"""Shared plain-language UI pieces for the 2K5 Mod Studio pages.

Every page used to explain itself in its own words (XISO, default.xbe, retail, RSA
signature, cave, receipt).  The pieces here keep the few sentences that repeat on many
pages in one place, so they read the same everywhere:

* :func:`tab_title` -- escape a literal ``&`` for the controls that read it as a
  keyboard mnemonic (tabs, buttons, check boxes).  Sidebar rows and plain labels do
  not interpret it and must not be escaped.
* :data:`XEMU_LINE` / :data:`NOT_TESTED` -- the two qualifiers that belong beside every
  executable patch: it runs in xemu, and some changes have not been seen in-game yet.
* :class:`Details` -- a collapsed "Details ▸" section for the long technical story.
  Nothing is removed from a page: it moves under the button, which is a normal focusable
  tool button (Tab reaches it, Space / Enter toggles it).
* :func:`show_operation_error` -- one error dialog shape: a plain title, the real
  cause, a known ``Fix:`` when there is one, and the full text under Details.
* :func:`suggest_copy_name` -- the ``{stem} (modded).xiso.iso`` name a disc-copying
  page suggests next to the source, never reusing an existing file.
"""

from __future__ import annotations

from pathlib import Path
import re
from string import Template

from PyQt5.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, pyqtSignal
from mod_editor.core import platform_compat
from mod_editor.core.errors import COMMUNITY_DISCORD
from PyQt5.QtGui import QColor, QPalette, QWheelEvent
from PyQt5.QtWidgets import QStylePainter
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import (
    QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QLabel, QLayout, QMessageBox,
    QScrollBar, QSizePolicy, QStyle, QStyleOptionButton, QToolButton, QVBoxLayout, QWidget,
)
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser  # b780-uxfix: the help window

#: The compatibility line every executable-patch page shows once.
XEMU_LINE = "For xemu; original Xbox support is not provided."

#: b780-uxfix: where the two xemu settings a SOFTDRINK 2K28 disc needs are set (the Disc ready box and the Help page).
XEMU_SETUP_STEPS = ("Before you play, once, in xemu: open Machine > Settings > System, set System Memory to 128 MiB "
                    "and Flash ROM (BIOS) to your Complex 4627 file, then close xemu and open it again.")

#: The one label for an option nobody has seen in the running game yet.
NOT_TESTED = "Not seen in the game yet"


def badge_words(badge: str) -> str:
    """An option's badge in plain words; the options keep their short codes."""
    match = re.fullmatch(r"(?:EXPERIMENTAL|ADVANCED) / (?:UNWITNESSED|LAB OBSERVED)(?: \((.+)\))?", badge)
    if match is None:
        return badge
    return match.group(1)[:1].upper() + match.group(1)[1:] if match.group(1) else NOT_TESTED


# b81 owner pass W1: a part whose bytes are neither retail nor this release's patch is
# "not recognized by this Studio". The Studio cannot know who changed it (the release that composed it, an earlier
# revision, or another tool), so the words say only what is always true: it is kept as it is on this disc, and a
# rebuild from the retail disc changes it. The same words on every disc; a released disc only adds its label line.
NOT_RECOGNIZED_BADGE = "Not recognized by this Studio"
NOT_RECOGNIZED_TIP = ("Not recognized by this Studio. Kept as it is on this disc; rebuild from your retail disc to "
                      "change it.")
# b81 W4: the Keep Washington Redskins box on a disc whose Washington is not the untouched retail set (it already took
# the Commanders conversion, or its names and executable key paths are something else). Keeping only means leaving
# retail alone; it cannot turn a converted club back.
KEEP_REDSKINS_FOREIGN_TIP = ("Washington is not the untouched retail Redskins on this disc (it already carries the Commanders "
                             "conversion, or its names are something this Studio does not recognize), so it cannot be kept "
                             "from here. Build from your retail disc with this ticked to keep the Redskins.")
NOT_RECOGNIZED_SUMMARY = ("Not recognized by this Studio (kept as they are on this disc; rebuild from your retail disc "
                          "to change them): ")
# Build page, a disc whose whole image is a released SOFTDRINK disc (mod_build.released_disc_name): every part the Studio
# cannot re-read is that release's own work, so the long list of names is replaced by this one sentence.
RELEASED_DISC_FIXED_PARTS = ("On a released disc, the art, stadiums, rosters and presentation are part of that build and "
                             "cannot be changed on it. To change them, build again from your own retail disc. Options "
                             "that are not greyed out can still be changed here.")
# Hotfix 81.2: a finished v0.10 disc takes no update. Build and Game Fixes say so in the same words, before anything is chosen.
FINISHED_RELEASE_DISC = ("This is a finished SOFTDRINK 2K28 disc. It can't be updated. To get the newest version, build a new "
                         "disc from your original game.")
# Build page, a disc that a build of this Studio finished (mod_build "own_build_parts"): its options share files, so many
# cannot be read one by one any more.
OWN_BUILD_FIXED_PARTS = ("This disc was built with this Studio. To change its art, stadiums, rosters or presentation, build "
                         "again from your original game disc.")
OTHER_VERSION_DISC = ("This disc was made with another version of the Studio, so to change it, build again from your original "
                      "game disc.")
OWN_BUILD_BADGE = "Part of this disc's build"
OWN_BUILD_TIP = "The build that made this disc installed it. Build again from your original game disc to change it."
NOT_RECOGNIZED_ROWS_TIP = ("Not recognized by this Studio: the position groups, scheme names or playbook roles these "
                           "rows depend on. Kept as they are on this disc; rebuild from your retail disc to change them.")

#: Where a lost first-timer should ask.  The Help menu carries the same link.
DISCORD_HINT = f"Share that text on the Discord ({COMMUNITY_DISCORD}) if you need help."


#: Every colour the Build & Share pages paint text on.  The two themes use the
#: same names so a test can compare the same semantic pair in both.  Values are
#: kept as literals because Qt stylesheets cannot read Python tokens.
STUDIO_THEMES = {
    "dark": {
        "canvas": "#1c1e21", "surface": "#17191c", "surface_alt": "#222529",
        "text": "#e6e8ea", "muted": "#a0a6ad", "subtle": "#b9bec4",
        "disabled_text": "#8d949c", "disabled_bg": "#202327",
        "field_disabled_text": "#8d949c", "field_disabled_bg": "#1d2023",
        "field_bg": "#17191c", "field_text": "#e6e8ea",
        "selection_bg": "#31373d", "selection_text": "#ffffff",
        "button_bg": "#2a2e33", "button_hover": "#343940", "button_text": "#e6e8ea",
        "primary_bg": "#37a99b", "primary_hover": "#47b9ab", "primary_text": "#071412", "link": "#5fc4b8",
        "badge_text": "#d9b36c", "badge_bg": "#2b2720", "badge_border": "#5c4f36",
        "checkbox_disabled": "#969da5", "checkbox_checked": "#e6e8ea",
        "indicator_border": "#7d858e", "indicator_bg": "#17191c", "indicator_checked": "#37a99b",
        "indicator_disabled_border": "#4a5057", "indicator_disabled_bg": "#24272b",
        "tab_bg": "#26292d", "tab_text": "#b4bac0",
        "tab_selected_bg": "#1c1e21", "tab_selected_text": "#e6e8ea",
        "border": "#30343a", "border_strong": "#40464d", "track": "#2d3136",
        "muted_card": "#a0a6ad", "muted_card_bg": "#222529",
        "eyebrow": "#a0a6ad", "page_title": "#f3f4f5", "card_text": "#a0a6ad",
        "warning": "#d9b36c", "open_bg": "#1c1e21", "open_text": "#5fc4b8",
        "danger_text": "#e08e8e", "scroll_handle": "#41474e",
        "tooltip_bg": "#2a2e33", "tooltip_text": "#e6e8ea", "tooltip_border": "#40464d",
    },
    "light": {
        "canvas": "#f7f8f9", "surface": "#eef0f2", "surface_alt": "#ffffff",
        "text": "#1d2124", "muted": "#555c63", "subtle": "#434a51",
        "disabled_text": "#626970", "disabled_bg": "#eceef0",
        "field_disabled_text": "#626970", "field_disabled_bg": "#f0f2f3",
        "field_bg": "#ffffff", "field_text": "#1d2124",
        "selection_bg": "#dde3e6", "selection_text": "#14181b",
        "button_bg": "#ffffff", "button_hover": "#eceef0", "button_text": "#1d2124",
        "primary_bg": "#0f766b", "primary_hover": "#0c665c", "primary_text": "#ffffff", "link": "#0b655b",
        "badge_text": "#6b4e00", "badge_bg": "#fbf4e1", "badge_border": "#d9c28a",
        "checkbox_disabled": "#5e656c", "checkbox_checked": "#1d2124",
        "indicator_border": "#6b737b", "indicator_bg": "#ffffff", "indicator_checked": "#0f766b",
        "indicator_disabled_border": "#b3b9bf", "indicator_disabled_bg": "#eceef0",
        "tab_bg": "#e5e8ea", "tab_text": "#3d444a",
        "tab_selected_bg": "#f7f8f9", "tab_selected_text": "#1d2124",
        "border": "#d9dde0", "border_strong": "#bcc2c8", "track": "#dfe3e6",
        "muted_card": "#434a51", "muted_card_bg": "#ffffff",
        "eyebrow": "#555c63", "page_title": "#14181b", "card_text": "#555c63",
        "warning": "#7a4a00", "open_bg": "#f7f8f9", "open_text": "#0b655b",
        "danger_text": "#a32031", "scroll_handle": "#b7bdc3",
        "tooltip_bg": "#ffffff", "tooltip_text": "#1d2124", "tooltip_border": "#bcc2c8",
    },
}

#: Semantic text/background pairs checked by the readability tests.  Body text
#: needs 4.5:1; large text (18 pt, or 14 pt bold) needs 3:1, but none of the
#: pairs below is large, so every one is held to 4.5:1.
THEME_TEXT_PAIRS = (
    ("text", "canvas"),
    ("muted", "canvas"),
    ("subtle", "canvas"),
    ("disabled_text", "disabled_bg"),
    ("field_disabled_text", "field_disabled_bg"),
    ("field_text", "field_bg"),
    ("selection_text", "selection_bg"),
    ("button_text", "button_bg"),
    ("primary_text", "primary_bg"),
    ("badge_text", "badge_bg"),
    ("checkbox_disabled", "canvas"),
    ("checkbox_checked", "canvas"),
    ("tab_text", "tab_bg"),
    ("tab_selected_text", "tab_selected_bg"),
    ("page_title", "canvas"),
    ("card_text", "canvas"),
    ("warning", "muted_card_bg"),
    ("open_text", "open_bg"),
    ("danger_text", "canvas"),
    ("tooltip_text", "tooltip_bg"),
)


def _luminance(colour: str) -> float:
    value = colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2.x contrast ratio for two ``#rrggbb`` colours."""

    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def theme_tokens(theme: str) -> dict[str, str]:
    return dict(STUDIO_THEMES.get(theme, STUDIO_THEMES["dark"]))


def studio_palette(theme: str) -> QPalette:
    """The palette for native dialogs and unstyled widgets in one theme."""

    t = theme_tokens(theme)
    result = QPalette()
    roles = {
        QPalette.Window: t["canvas"], QPalette.WindowText: t["text"],
        QPalette.Base: t["field_bg"], QPalette.AlternateBase: t["surface_alt"],
        QPalette.Text: t["field_text"], QPalette.Button: t["button_bg"],
        QPalette.ButtonText: t["button_text"], QPalette.Highlight: t["selection_bg"],
        QPalette.HighlightedText: t["selection_text"], QPalette.ToolTipBase: t["tooltip_bg"],
        QPalette.ToolTipText: t["tooltip_text"], QPalette.Link: t["link"], QPalette.LinkVisited: t["link"],
        QPalette.PlaceholderText: t["muted"],
    }
    for group in (QPalette.Active, QPalette.Inactive):
        for role, colour in roles.items():
            result.setColor(group, role, QColor(colour))
    for role, colour in roles.items():
        result.setColor(QPalette.Disabled, role, QColor(t["disabled_text"]))
    result.setColor(QPalette.Disabled, QPalette.Base, QColor(t["field_disabled_bg"]))
    result.setColor(QPalette.Disabled, QPalette.Button, QColor(t["disabled_bg"]))
    result.setColor(QPalette.Disabled, QPalette.Highlight, QColor(t["selection_bg"]))
    return result


class WrappedLabel(QLabel):
    """A word-wrapped label that reserves the height its full text needs.

    A QScrollArea sizes a page to the page's minimum size.  A plain wrapped
    QLabel reports a one-line minimum, so long descriptions were cut off and
    could only be read from their tooltip.  This label folds the wrapped height
    into its size hints and refreshes them when the width changes.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def _wrapped_height(self, width: int) -> int:
        margins = self.contentsMargins()
        indent = max(0, self.indent())
        available = max(1, width - margins.left() - margins.right() - indent)
        rect = self.fontMetrics().boundingRect(
            0, 0, available, 1_000_000, int(Qt.TextWordWrap), self.text()
        )
        return rect.height() + margins.top() + margins.bottom()

    def minimumSizeHint(self):  # type: ignore[override]
        hint = super().minimumSizeHint()
        if self.wordWrap() and self.width() > 0 and self.text():
            hint.setHeight(self._wrapped_height(self.width()))
        return hint

    def sizeHint(self):  # type: ignore[override]
        hint = super().sizeHint()
        if self.wordWrap() and self.width() > 0 and self.text():
            hint.setHeight(max(hint.height(), self._wrapped_height(self.width())))
        return hint

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self.updateGeometry()

    def setText(self, text: str) -> None:  # type: ignore[override]
        super().setText(text)
        self.updateGeometry()


class ElidedStatusLabel(WrappedLabel):
    """A footer message that never sets the footer's size: it wraps to at most ``max_lines`` lines, then "…".

    b780-uxfix: the footer status was a wrapped label beside the buttons and took whatever width
    they left. At 1280x720 that was a one-letter column, and the footer grew to about 210 px over
    the page. This label keeps the whole message in ``text()`` and in its tooltip, shows what fits
    in its lines, and reserves only the height of the lines it shows.
    """

    #: The narrowest the message column may be squeezed to.
    MIN_WIDTH = 240

    def __init__(self, text: str = "", parent: QWidget | None = None, *, max_lines: int = 2) -> None:
        self._full_text = ""
        self._max_lines = max(1, int(max_lines))
        super().__init__("", parent)
        self.setWordWrap(False)          # the lines are folded here, to the width the label has
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(self.MIN_WIDTH)
        self.setText(text)

    def text(self) -> str:  # type: ignore[override]
        return self._full_text

    def shown_text(self) -> str:
        """What is on screen (the message, or its first lines ending in "…")."""
        return QLabel.text(self)

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        self._refit()

    def _lines(self, width: int) -> list[str]:
        metrics = self.fontMetrics()
        lines: list[str] = []
        for paragraph in self._full_text.split("\n"):
            current = ""
            for word in paragraph.split(" "):
                trial = word if not current else current + " " + word
                if current and metrics.horizontalAdvance(trial) > width:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            lines.append(current)
        if len(lines) > self._max_lines:
            # the last line shown carries the rest of the message, cut with "…" where it runs out
            lines = lines[: self._max_lines - 1] + [" ".join(lines[self._max_lines - 1:])]
        return [metrics.elidedText(line, Qt.ElideRight, width) for line in lines]

    def _refit(self) -> None:
        width = max(1, self.contentsRect().width() - max(0, self.indent()))
        shown = "\n".join(self._lines(width))
        if shown != QLabel.text(self):
            lines_before = QLabel.text(self).count("\n")
            QLabel.setText(self, shown)
            if shown.count("\n") != lines_before:
                self.updateGeometry()

    def _wrapped_height(self, width: int) -> int:
        margins = self.contentsMargins()
        lines = max(1, QLabel.text(self).count("\n") + 1)
        return self.fontMetrics().lineSpacing() * lines + margins.top() + margins.bottom()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(self.MIN_WIDTH, self._wrapped_height(self.width()))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(self.MIN_WIDTH, self._wrapped_height(self.width()))

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        QLabel.resizeEvent(self, event)
        self._refit()

    def changeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._refit()


class FlowLayout(QLayout):
    """Lays widgets left to right and wraps to a new line when the width runs out.

    Used for rows of buttons whose captions together are wider than a small window
    (Qt's own flow-layout recipe). Its minimum width is its widest single item, so a row
    of buttons never sets the width of the page it sits on.
    """

    def __init__(self, parent: QWidget | None = None, *, spacing: int = 6, align_right: bool = False,
                 pin_parent_height: bool = False) -> None:
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self._align_right = align_right   # b780 CI: the footer's buttons keep to the right edge
        # b780 CI round 4: the widget holding this layout gets, as its minimum height, its layout's exact height for
        # its current width (see _pin_parent_height)
        self._pin_parent = pin_parent_height
        self._pin_pending = False
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # type: ignore[no-untyped-def]
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # type: ignore[no-untyped-def]
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # type: ignore[no-untyped-def]
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # type: ignore[no-untyped-def]
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        """The exact height of the rows at ``width``: every row's tallest item, the spacing between rows and the
        top and bottom margins (computed from the same arrangement setGeometry applies, never cached)."""
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, apply=True)
        if self._pin_parent and not self._pin_pending:
            self._pin_pending = True
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(0, self._pin_parent_height)    # not from inside the parent's own layout pass

    def _pin_parent_height(self) -> None:
        """b780 CI round 4: Qt caches each widget's height-for-width in its parent's layout, so when the rows changed
        (a wider font, a narrower window) the scroll page went on sizing the box that holds this layout from a stale
        height and squeezed it: Continue, placed below the rows, overlapped the last row by 2 px on the Windows
        runner. The box's minimum height is now its layout's exact height for its current width; Qt never gives a
        widget less than its minimum height, so the rows and whatever follows them always get their real height."""
        self._pin_pending = False
        holder = self.parentWidget()
        if holder is None or holder.layout() is None:
            return
        layout = holder.layout()
        needed = (layout.totalHeightForWidth(holder.width()) if layout.hasHeightForWidth()
                  else layout.totalMinimumSize().height())
        if needed > 0 and holder.minimumHeight() != needed:
            holder.setMinimumHeight(needed)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _arrange(self, rect: QRect, *, apply: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        rows: list[list] = [[]]
        for item in self._items:
            if item.widget() is not None and item.widget().isHidden():
                continue
            hint = item.sizeHint()
            if x > area.x() and x + hint.width() > area.right() + 1:
                x, y, line_height = area.x(), y + line_height + self._spacing, 0
                rows.append([])
            width = min(hint.width(), area.width())     # b780 CI: an item wider than the row gets the row (it elides)
            rows[-1].append((item, QRect(QPoint(x, y), QSize(width, hint.height()))))
            x += width + self._spacing
            line_height = max(line_height, hint.height())
        if apply:
            for row in rows:
                shift = 0
                if self._align_right and row:
                    shift = max(0, area.right() + 1 - row[-1][1].right() - 1)
                for item, place in row:
                    item.setGeometry(place.translated(shift, 0))
        return y + line_height - rect.y() + margins.bottom()


class WrappingCheckBox(QCheckBox):
    """A check box whose caption wraps to the width it is given instead of setting the page width.

    A plain QCheckBox never wraps, so its one-line caption is the minimum width of everything
    above it. The longest Build option captions (about 830 px under Windows Python) made the
    Build tab scroll sideways at 1280x720 and at 125% text. This one folds its caption into
    lines at word breaks for the width it has, keeps the full caption in ``text()`` and reports
    a small minimum width so the layout can narrow it.
    """

    #: The narrowest caption column the box asks for (about two short words).
    MIN_TEXT_WIDTH = 120

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        self._full_text = ""
        self._shown_text = ""
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        if text:
            self.setText(text)

    def text(self) -> str:  # type: ignore[override]
        return self._full_text

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = text
        self.setAccessibleName(text.replace("&&", "\0").replace("&", "").replace("\0", "&"))
        self._rewrap()

    def _measure(self, text: str) -> int:
        return self.fontMetrics().horizontalAdvance(text.replace("&&", "\0").replace("&", "").replace("\0", "&"))

    def _chrome_width(self) -> int:
        """Indicator, spacing and padding: the width of the box that is not caption.

        b780-uxfix: never through ``sizeHint()``. ``sizeHint()`` asks for this width, so a box laid out
        narrower than its indicator (no caption room yet) went round the two forever: 215 RecursionError
        reports and about 51 MB of errors.log on every Gameplay page visit. The style measures the chrome
        on its own: the size of a check box whose caption is zero pixels wide.
        """
        option = QStyleOptionButton()
        self.initStyleOption(option)
        style = self.style()
        if self.width() > 0:
            option.rect = self.rect()
            contents = style.subElementRect(QStyle.SE_CheckBoxContents, option, self)
            if contents.width() > 0:
                return max(0, self.width() - contents.width())
        return max(0, style.sizeFromContents(QStyle.CT_CheckBox, option, QSize(0, 0), self).width())

    def _wrapped(self, available: int) -> str:
        lines: list[str] = []
        current = ""
        for word in self._full_text.split(" "):
            trial = word if not current else current + " " + word
            if current and self._measure(trial) > available:
                lines.append(current)
                current = word
            else:
                current = trial
        lines.append(current)
        return "\n".join(lines)

    def _rewrap(self) -> None:
        if self.width() > 0:
            available = max(self.MIN_TEXT_WIDTH, self.width() - self._chrome_width() - 2)
            shown = self._wrapped(available)
        else:
            shown = self._full_text
        if shown != self._shown_text:
            self._shown_text = shown
            QCheckBox.setText(self, shown)
            self.updateGeometry()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        hint = super().sizeHint()
        one_line = self._chrome_width() + self._measure(self._full_text) + 2
        return QSize(max(hint.width(), one_line), hint.height())

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        hint = super().minimumSizeHint()
        return QSize(min(hint.width(), self._chrome_width() + self.MIN_TEXT_WIDTH), hint.height())

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self._rewrap()

    def changeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._rewrap()


def tab_title(text: str) -> str:
    """Escape a literal ampersand for a tab, button or check box caption."""

    return text.replace("&&", "&").replace("&", "&&")


def source_captions(is_image: bool) -> tuple[str, str]:
    """The source / output row captions for a page that takes a disc or a bare executable."""

    if is_image:
        return "Game disc (.iso)", "Save disc copy as"
    return "Game executable (default.xbe)", "Save executable copy as"


def write_caption(is_image: bool, disc_caption: str = "Make disc with these changes") -> str:
    """What the write button says: a disc copy, or a patched executable."""

    return disc_caption if is_image else "Save patched executable…"


def disc_next_steps(target: str | Path, console_memory: int = 128, next_steps_64: str = "") -> str:
    """Name the completed image and the roster/save steps shared by both builders (b780-m64b: and a 64 MB disc's).

    ``next_steps_64`` is the 64 MB disc's own paragraph (nfl2k5_console_memory.NEXT_STEPS_64), passed in by the 2K5 build
    page: this module also ships in the APF Studio, whose staged import closure has no console memory model."""
    text = (f"Next: in xemu, choose Machine > Load Disc and open {target}, "
            "or click Play latest disc in xemu in Studio.\n"
            "In the game, start a fresh franchise: the disc's players are there from the start. "
            "An existing franchise keeps its saved roster. For SOFTDRINK, set xemu System Memory to 128 MiB.")
    if console_memory == 64:
        text = (f"Next: load {target} in xbased, on your original Xbox or in your Android emulator the way you load other "
                "disc images there, or in xemu choose Machine > Load Disc.\n"
                "In the game, start a fresh franchise: the disc's players are there from the start. "
                "An existing franchise keeps its saved roster.\n" + next_steps_64)
    return text


class MarkdownHelpDialog(QDialog):
    """A packaged Markdown help page shown inside the Studio (b780-uxfix).

    Links to other packaged pages open here, ``#anchors`` scroll, and web links open in the browser.
    The window is not modal, so the page can stay open beside the Studio while you follow it.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._path: Path | None = None
        self.setModal(False)
        layout = QVBoxLayout(self)
        self.browser = QTextBrowser(self)
        self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self._follow)
        self.browser.setAccessibleName("Help page")
        layout.addWidget(self.browser, 1)
        close = QPushButton("Close", self)
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        from mod_editor.gui import first_window_usable, pointer_screen_area
        self.resize(QSize(860, 680).boundedTo(first_window_usable(pointer_screen_area(self))))

    @property
    def path(self) -> Path | None:
        return self._path

    def load(self, path: str | Path) -> None:
        target = Path(path)
        text = target.read_text(encoding="utf-8")
        self._path = target
        self.browser.setSearchPaths([str(target.parent)])
        if hasattr(self.browser, "setMarkdown"):
            self.browser.setMarkdown(text)
        else:  # Qt before 5.14: the words still read, without formatting
            self.browser.setPlainText(text)
        heading = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), target.stem)
        self.setWindowTitle(f"{heading.replace('**', '')} - 2K5 Mod Studio help")

    def _follow(self, url) -> None:  # type: ignore[no-untyped-def]
        from PyQt5.QtGui import QDesktopServices
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        if not url.path() and url.fragment():
            self.browser.scrollToAnchor(url.fragment())
            return
        if self._path is not None and url.scheme() in ("", "file"):
            target = Path(url.toLocalFile()) if url.isLocalFile() else self._path.parent / url.path()
            if target.suffix.lower() == ".md" and target.is_file():
                self.load(target)
                if url.fragment():
                    self.browser.scrollToAnchor(url.fragment())
                return
        QDesktopServices.openUrl(url)


def show_in_folder(path: str | Path) -> bool:
    """Open the folder that holds ``path`` in the file manager (b780-uxfix: Disc ready's Show in folder)."""

    from PyQt5.QtCore import QUrl
    from PyQt5.QtGui import QDesktopServices
    target = Path(path)
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent if target.suffix else target))))


def show_disc_ready(parent: QWidget | None, title: str, text: str, disc: str | Path, *, play=None) -> str:
    """The Disc ready box: [Play in xemu] when ``play`` is given, [Show in folder] and [Close].

    b780-uxfix: the box had only OK, so the next step (find the file, or start it) meant hunting through
    folders or the footer. Returns which button was used: "play", "folder" or "close".
    """

    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(title)
    box.setText(text)
    box.setTextInteractionFlags(Qt.TextSelectableByMouse)
    play_button = box.addButton("Play in xemu", QMessageBox.AcceptRole) if play is not None else None
    folder_button = box.addButton("Show in folder", QMessageBox.ActionRole)
    close_button = box.addButton(QMessageBox.Close)
    box.setDefaultButton(play_button or close_button)
    box.setEscapeButton(close_button)
    box.exec_()
    clicked = box.clickedButton()
    if play_button is not None and clicked is play_button:
        play()
        return "play"
    if clicked is folder_button:
        show_in_folder(disc)
        return "folder"
    return "close"


class Details(QWidget):
    """A collapsed section behind a "Details ▸" button.

    ``content`` is the layout callers add their widgets to.  The button is a normal
    focusable QToolButton, so keyboard users reach it with Tab and open it with Space; the
    content stays in the widget tree either way and keeps whatever the user set in it.
    """

    toggled = pyqtSignal(bool)

    def __init__(self, title: str = "Details", parent: QWidget | None = None, *,
                 expanded: bool = False) -> None:
        super().__init__(parent)
        self._title = title
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)
        self.button = QToolButton()
        self.button.setCheckable(True)
        self.button.setAutoRaise(True)
        self.button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.button.setFocusPolicy(Qt.StrongFocus)
        self.button.setObjectName("detailsButton")
        self.button.setAccessibleName(f"{title} (show or hide)")
        self.button.setCursor(Qt.PointingHandCursor)
        outer.addWidget(self.button, 0, Qt.AlignLeft)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(18, 2, 0, 4)
        self.content.setSpacing(6)
        outer.addWidget(self.body)
        self.button.toggled.connect(self._apply)
        self.button.setChecked(expanded)
        self._apply(expanded)

    def _apply(self, expanded: bool) -> None:
        self.body.setVisible(expanded)
        self.button.setText(self._title)
        self.button.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.toggled.emit(expanded)

    def add_text(self, text: str, *, object_name: str = "throwMuted") -> QLabel:
        """Add one wrapped paragraph and return it."""

        label = WrappedLabel(text)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if object_name:
            label.setObjectName(object_name)
        self.content.addWidget(label)
        return label

    def set_expanded(self, expanded: bool) -> None:
        self.button.setChecked(bool(expanded))

    def is_expanded(self) -> bool:
        return self.button.isChecked()

    def set_title(self, title: str) -> None:
        self._title = title
        self._apply(self.button.isChecked())


# Known refusals a first-timer meets, and the one thing to do about each.  The matching is on
# the backend's own words; nothing here changes what is refused.
_FIX_HINTS: tuple[tuple[str, str], ...] = (
    # Opening a disc fills the Studio's own private game copy, which lives in the user's
    # profile, not beside the disc image. The message names the folder and its drive.
    ("private copy of the game's art", "Fix: free up room on the drive named above, then open the disc again."),
    ("already exists", "Fix: choose a new filename."),
    # A finished disc whose startup movies were changed takes no other intro; the original disc does.
    ("boot movie loop is not retail", "Fix: build again from your original game disc."),
    ("foreign Intro movie", "Fix: build again from your original game disc."),
    ("must not be the source", "Fix: choose a different output file."),
    ("target must not be the source", "Fix: choose a different output file."),
    ("neither retail nor this patch", "Fix: start from a disc this patch recognises, or turn that change off."),
    ("free space", "Fix: free up room where the copy is being written, or choose another folder."),
    # The operating system's own words when a drive fills mid-write (POSIX errno 28 and
    # Windows ERROR_DISK_FULL). They name no drive, so say which one to look at.
    ("No space left on device",
     "Fix: a drive is full. Free up room on the drive you are writing to, and on the drive that holds your user profile "
     "(C: on Windows), where the Studio keeps its private game copy and the textures it has already compiled (the "
     "project-stage folder beside it; deleting that folder is safe and only makes the next build compile them again), "
     "then try again."),
    ("not enough space on the disk",
     "Fix: a drive is full. Free up room on the drive you are writing to, and on the drive that holds your user profile "
     "(C: on Windows), where the Studio keeps its private game copy and the textures it has already compiled (the "
     "project-stage folder beside it; deleting that folder is safe and only makes the next build compile them again), "
     "then try again."),
    ("inside OneDrive", "Fix: choose a folder OneDrive does not sync, such as a new folder directly on your C: drive."),
    # The Studio's own .studio-build-* folder is named for the user by what the
    # file in it was for, never by its random temporary path, so the hint is
    # about the build rather than about a file they could go and look for.
    ("private copy of the disc", "Fix: build again. If it happens twice, copy this message and share it on the "
                                 f"Discord ({COMMUNITY_DISCORD})."),
    # A helper process of the project compiler was ended from outside; Python's sentence says neither why nor what to do.
    ("process pool was terminated abruptly", "Fix: the computer ran short of memory, or a security program ended one of the "
                                             "Studio's helpers. Close other programs, then build again."),
    ("Permission denied", "Fix: choose a folder you can write to."),
    ("cannot write in the output folder", "Fix: choose a folder you can write to."),
    ("not a regular file", "Fix: choose the disc file itself."),
    ("file is not an XBE", "This file is neither a game disc nor a game program. Fix: choose the .iso you made from your "
     "own ESPN NFL 2K5 (USA) disc, or its default.xbe."),
    ("no longer on this computer", "Fix: open the file you want to build from, then build again."),
    ("No such file", "Fix: check that the file is still where it was."),
    # Windows words a missing file its own way, so the POSIX needle above never
    # matched there and a renamed build copy reached a tester with no next step
    # at all: "[WinError 2] The system cannot find the file specified".
    ("cannot find the file", "Fix: check that the file is still where it was."),
    ("cannot find the path", "Fix: check that the folder is still where it was."),
)


def fix_hint(message: str) -> str | None:
    """A plain next step for a known refusal, or None."""

    lowered = message.casefold()
    for needle, hint in _FIX_HINTS:
        if needle.casefold() in lowered:
            return hint
    return None


# These patterns recognize diagnostics coming from workers, never product copy.
_CLASS_PREFIX = re.compile(r"\b(?:[A-Za-z_][A-Za-z0-9_.]*)?(?:Error|Exception):\s*")
_PHASE_LINE = re.compile(r"(?:NFL2K5_)?BUILD" r"_PHASE\b[^\n]*")


def plain_error(message: object) -> str:
    """Keep the actual cause, excluding worker class names and progress records."""
    text = str(message).strip()
    text = _PHASE_LINE.sub("", text)
    if "Traceback (most recent call last):" in text:
        lines = text.splitlines()
        causes = [i for i, line in enumerate(lines) if _CLASS_PREFIX.match(line)]
        if causes:
            text = "\n".join(lines[causes[-1]:])
    text = _CLASS_PREFIX.sub("", text)
    text = text.replace("rebuild from a verified base", "build again from your original game disc")   # the build's own word for it
    return text.strip() or "The operation stopped without an explanation."


def failure_body(message: object, *, hint: str | None = None,
                 source_unchanged: bool = True) -> str:
    """A cause, a useful next step, and a narrowly scoped source assurance."""
    cause = plain_error(message)
    step = hint or fix_hint(cause)
    if not step:
        step = ("Review the selected file and options, then try again. If it still fails, copy this message and "
                f"share it on the Discord ({COMMUNITY_DISCORD}).")
    lines = [cause, step]
    if source_unchanged and "Your original game disc was not changed." not in cause:
        lines.append("Your original game disc was not changed.")
    return "\n\n".join(lines)


def plain_failure(operation: str, message: str) -> str:
    """The sentence a status line shows for a failed operation."""

    message = plain_error(message)
    hint = fix_hint(message)
    text = f"Couldn't {operation}: {message}"
    return f"{text} {hint}" if hint else text


def show_operation_error(parent: QWidget | None, operation: str, message: str,
                         *, source_unchanged: bool = True, record: bool = True) -> None:
    """One error dialog shape for every page: plain title, real cause, next step, full text.

    ``record=False`` when the caller has already written a fuller errors.log entry (a failed build, b791-h3)."""

    # Every caught failure the user sees also lands in errors.log with the
    # Studio version, so a report can be a file rather than a phone photo.
    # Logging must never be the reason a dialog fails to appear.
    if record:
        try:
            from mod_editor.gui import crash_report
            crash_report.record_operation(operation, message, "2K5 Mod Studio")
        except Exception:  # noqa: BLE001
            pass
    hint = fix_hint(message)
    lines = [f"Couldn't {operation}."]
    detail = plain_error(message)
    # The cause is the first line of what the backend said; the rest stays under Details.
    first = detail.splitlines()[0] if detail else ""
    if first:
        lines.append(first)
    lines.append(hint or f"Review the selected file and options, then try again. {DISCORD_HINT}")
    if source_unchanged:
        lines.append("Your original file was not changed.")
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(f"Couldn't {operation}")
    box.setText("\n\n".join(lines))
    if detail:
        box.setDetailedText(detail)
    box.setStandardButtons(QMessageBox.Ok)
    box.exec_()


#: Where a failed build's diagnostic report should go (b791-h3).
DIAGNOSTIC_DESTINATION = f"the SOFTDRINK Discord, {COMMUNITY_DISCORD}"


def finished_elsewhere(message: str) -> str:
    """The sentence of a build whose disc is complete but got another name ("" for a real failure)."""
    start = str(message or "").find("Your disc is finished, but it could not be saved as")
    return str(message)[start:].strip() if start >= 0 else ""


def build_failure_texts(record: dict, message: str = "") -> tuple[str, str]:
    """(dialog text, details) for a build that stopped, from ``build_report.BuildRecord.as_dict()``.

    "Couldn't make the disc. It stopped during <step> (<resource>): <reason>." Then the fix when one is known, where
    the build log and the diagnostic report are, and "send that .zip to the SOFTDRINK Discord"."""

    label = str(record.get("label") or "the build")
    where = label + (f" ({record['resource']})" if record.get("resource") else "")
    reason = str(record.get("reason") or plain_error(message) or "it stopped without saying why").strip().rstrip(".")
    full = str(record.get("message") or message or "")
    lines = [f"Couldn't make the disc. It stopped during {where}: {reason}."]
    hint = fix_hint(full) or fix_hint(reason)
    lines.append(hint or "The build log and the diagnostic report below say exactly what the build was doing when it "
                         "stopped.")
    if record.get("build_log"):
        lines.append(f"The build log is here:\n{record['build_log']}")
    if record.get("zip"):
        lines.append(f"The diagnostic report is here:\n{record['zip']}\n"
                     f"If you need help, send that .zip to {DIAGNOSTIC_DESTINATION}.")
    elif record.get("build_log"):
        lines.append(f"If you need help, send that build log to {DIAGNOSTIC_DESTINATION}.")
    else:
        lines.append(f"If you need help, copy the Build summary and share it on {DIAGNOSTIC_DESTINATION}.")
    lines.append("Your original game disc was not changed.")
    details = [plain_error(full) if full else reason]
    if record.get("last_progress"):
        details.append(f"Last progress line in that step: {record['last_progress']}")
    if record.get("undo"):
        details.append(f"This step could not be left out: {record['undo']}")
    if record.get("left_out"):
        details.append("Left out earlier in this build:\n" + "\n".join(f"- {note}" for note in record["left_out"]))
    if record.get("colour"):
        details.append(f"Modern colour values: {record['colour']}")
    if record.get("errors_log"):
        details.append(f"errors.log: {record['errors_log']}")
    if record.get("log_copy") and record.get("log_copy") != record.get("build_log"):
        details.append(f"A copy of the build log: {record['log_copy']}")
    doctor = record.get("doctor")
    if doctor == "ok":
        details.append("The project doctor's report is in the diagnostic .zip.")
    elif doctor in ("failed", "unavailable", "cancelled"):
        details.append(f"The project doctor did not finish ({doctor}); the .zip says why.")
    return "\n\n".join(lines), "\n\n".join(details)


def build_summary_lines(record: dict, message: str = "") -> list[str]:
    """The lines a failed build adds to Copy Build summary: the error, step, resource, colour values, file paths."""

    out = [f"First error: {record.get('message') or plain_error(message)}"]
    if record.get("label"):
        out.append(f"Step: {record['label']} ({record.get('step', '')})")
    if record.get("resource"):
        out.append(f"Resource: {record['resource']}")
    if record.get("last_progress"):
        out.append(f"Last progress line in that step: {record['last_progress']}")
    if record.get("undo"):
        out.append(f"Could not be left out: {record['undo']}")
    for note in record.get("left_out") or ():
        out.append(f"Left out: {note}")
    if record.get("colour"):
        out.append(f"Modern colour values: {record['colour']}")
    if record.get("build_log"):
        out.append(f"Build log: {record['build_log']}")
    if record.get("zip"):
        out.append(f"Diagnostic report: {record['zip']} (send it to {DIAGNOSTIC_DESTINATION})")
    if record.get("errors_log"):
        out.append(f"errors.log: {record['errors_log']}")
    return out


def show_build_failure(parent: QWidget | None, record: dict, message: str = "") -> None:
    """The dialog of a build that stopped: step, resource, reason, fix, where the log and the report are."""

    text, details = build_failure_texts(record, message)
    finished = finished_elsewhere(record.get("message") or message)
    if finished:                        # not a failure: the disc plays
        QMessageBox.information(parent, "Your disc is finished", finished)
        return
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle("Couldn't make the disc")
    box.setText(text)
    box.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if details:
        box.setDetailedText(details)
    box.setStandardButtons(QMessageBox.Ok)
    box.exec_()


def suggest_copy_name(source: str | Path, *, suffix: str = "modded", edition: str = "") -> str:
    """``{stem} ({suffix}){edition}.xiso.iso`` next to ``source``; a numeric suffix when that exists.

    Beside a game file in a folder this account may not write in (C:\\, a read-only drive) no copy can be made: then the
    name is one in Downloads, or in the person's own folder (beta 81)."""

    path = Path(str(source))
    if not str(source).strip():
        return ""
    if platform_compat.output_folder_problem(path.parent):
        path = next((place / path.name for place in (Path.home() / "Downloads", Path.home())
                     if place.is_dir() and not platform_compat.output_folder_problem(place)), path)
    name = path.name
    for ending in (".xiso.iso", ".xiso", ".iso", ".img"):
        if name.casefold().endswith(ending):
            stem = name[: -len(ending)]
            break
    else:
        stem = path.stem
    stem = stem.strip() or "ESPN NFL 2K5"
    candidate = path.with_name(f"{stem} ({suffix}){edition}.xiso.iso")
    counter = 2
    while candidate.exists():
        candidate = path.with_name(f"{stem} ({suffix} {counter}){edition}.xiso.iso")
        counter += 1
    return str(candidate)


class _ElidingPaint(QObject):
    """Paints a button's caption elided (with a tooltip) when the layout gives it less width than the caption needs.

    The button keeps its full ``text()``; only what is drawn is shortened. See make_shrinkable."""

    def eventFilter(self, widget, event):  # type: ignore[no-untyped-def]
        if event.type() != QEvent.Paint or not isinstance(widget, (QPushButton, QToolButton)):
            return False
        text = widget.text()
        metrics = widget.fontMetrics()
        lines = text.split("\n")
        needed = max(metrics.horizontalAdvance(line) for line in lines) if lines else 0
        padding = max(0, widget.sizeHint().width() - needed)
        room = widget.width() - padding
        if needed <= room:
            return False
        shown = "\n".join(metrics.elidedText(line, Qt.ElideRight, max(room, metrics.horizontalAdvance("…"))) for line in lines)
        if not widget.toolTip():
            widget.setToolTip(text.replace("\n", " "))
        painter = QStylePainter(widget)
        if isinstance(widget, QPushButton):
            option = QStyleOptionButton()
            widget.initStyleOption(option)
            option.text = shown
            painter.drawControl(QStyle.CE_PushButton, option)
        else:
            from PyQt5.QtWidgets import QStyleOptionToolButton
            option = QStyleOptionToolButton()
            widget.initStyleOption(option)
            option.text = shown
            painter.drawComplexControl(QStyle.CC_ToolButton, option)
        return True


def make_shrinkable(button, minimum_width: int = 72):
    """Let a layout narrow ``button`` below its caption's width; the caption is then drawn elided, with a tooltip.

    b780 CI: buttons sized themselves to their captions, so with the Windows runner's wide text (about twice Linux)
    a row of them set the page width and the Build tab scrolled sideways. ``text()`` is unchanged."""
    button.setMinimumWidth(minimum_width)
    if button.property("elidesText"):
        return button
    button.setProperty("elidesText", True)      # polish_qt.polish_controls leaves its minimum alone
    # One filter per button, owned by it: a shared module-level filter outlived its C++ object across test apps
    button.installEventFilter(_ElidingPaint(button))
    return button


class _WheelScrollsThePage(QObject):
    """The wheel over a number, a list or a slider in a scrolling page scrolls the page; the value changes only after a click
    into the field. It is caught at the window, before Qt hands the wheel to the field and the field takes the focus from it."""

    def eventFilter(self, window, event):
        if event.type() != QEvent.Wheel or QApplication.activePopupWidget() is not None:       # an open list scrolls itself
            return False
        # Not by winId(): it ends the whole program for a window without a native one (seen with the Windows Qt, no screen).
        shown = next((widget for widget in QApplication.topLevelWidgets() if widget.windowHandle() == window), None)
        field = shown.childAt(event.pos()) if shown is not None else None
        while field is not None and not (isinstance(field, (QAbstractSpinBox, QComboBox, QAbstractSlider))
                                         and not isinstance(field, QScrollBar)):
            field = field.parentWidget()
        focus = QApplication.focusWidget()
        if field is None or not field.isEnabled() or focus is not None and (focus is field or field.isAncestorOf(focus)):
            return False
        pages, above = [], field.parentWidget()
        while above is not None:
            if isinstance(above, QAbstractScrollArea):
                pages.append(above.viewport())
            above = above.parentWidget()
        for page in pages:                                   # a table first, and the page around it when the table is at its end
            turned = QWheelEvent(
                QPointF(page.mapFromGlobal(event.globalPos())), event.globalPosF(), event.pixelDelta(), event.angleDelta(),
                event.buttons(), event.modifiers(), event.phase(), event.inverted(), event.source())
            QApplication.sendEvent(page, turned)
            if turned.isAccepted():
                break
        return bool(pages)                                   # none: a toolbar, a dialog that does not scroll, as it always was


def wheel_scrolls_the_page(shown: QWidget) -> None:
    """For ``shown`` and every window that opens after it. One filter for the program; it sees only what a window gets."""
    app = QApplication.instance()
    guard = app.findChild(_WheelScrollsThePage)
    if guard is None:
        guard = _WheelScrollsThePage(app)
        app.focusWindowChanged.connect(lambda window: window is not None and window.installEventFilter(guard))
    if shown.windowHandle() is not None:
        shown.windowHandle().installEventFilter(guard)


SHORT_CAPTION = 26      # characters


def fit_narrow_windows(root: QWidget, combo_chars: int = 14) -> None:
    """Nothing in ``root`` sets its width from a long text (b780 CI; the Build and Install & Share tabs).

    Multi-word plain labels wrap; buttons narrow and draw their caption elided with a tooltip (make_shrinkable);
    choice boxes size to a short label (the current choice elides; the drop-down list shows every choice in full).
    With the Windows runner's text (about 2x Linux) these set the tab's width and put a horizontal scroll on the
    1040-px minimum window."""
    from PyQt5.QtWidgets import QAbstractButton, QCheckBox, QComboBox, QLabel, QRadioButton
    for label in root.findChildren(QLabel):
        if label.property("ownMinimum"):
            continue
        text = label.text().strip()
        if not label.wordWrap() and 0 < len(text) <= SHORT_CAPTION and "<" not in text and "\n" not in text:
            # the caption of a field stays on one line; only very large text folds it
            label.ensurePolished()
            label.setMinimumWidth(max(label.minimumWidth(), min(label.fontMetrics().horizontalAdvance(text) + 6, 190)))
        if not label.wordWrap() and "<" not in text and " " in text:
            label.setWordWrap(True)
        if label.wordWrap() and label.minimumWidth() == 0:
            # Qt's own minimum for a wrapped label stays wide (about 500 px at large text); let rows narrow it
            label.setMinimumWidth(min(label.minimumSizeHint().width(), 96))
    # b780 CI round 3: buttons sized themselves to their captions (the preset buttons, Custom data ▸, More inputs ▸)
    # and with the Windows runner's text a row of them set the page width; they now narrow, drawing the caption
    # elided with a tooltip
    for button in root.findChildren(QAbstractButton):
        if not isinstance(button, (QCheckBox, QRadioButton)):
            make_shrinkable(button)
    for combo in root.findChildren(QComboBox):
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(min(combo_chars, max((len(combo.itemText(i)) for i in range(combo.count())),
                                                                 default=combo_chars)))
        view = combo.view()
        view.setTextElideMode(Qt.ElideNone)
        view.setMinimumWidth(view.sizeHintForColumn(0) + 2 * combo.style().pixelMetric(combo.style().PM_ScrollBarExtent))
        combo.setMinimumWidth(min(combo.minimumSizeHint().width(), 120))   # the current choice elides
        if combo.count() and not combo.toolTip():
            combo.setToolTip(combo.currentText())


#: the widest the label of a choose-one dialog may be, in pixels (b780 CI: a character count is no bound, Windows
#: font metrics made 88 characters 1,518 px wide)
ITEM_DIALOG_TEXT_WIDTH = 560


def item_dialog(parent, title: str, text: str, items, current: int = 0):
    """A choose-one dialog like ``QInputDialog`` whose explanation wraps at a fixed pixel width.

    ``QInputDialog.getItem`` never wraps its label, so a long explanation set the dialog's width (4,027 px for the number
    sheet help in the b780 review, OK and Cancel off screen). Here the label wraps at ITEM_DIALOG_TEXT_WIDTH, or less on a
    small screen, whatever the font. Returns the dialog (the caller ``exec_()``s it)."""
    from PyQt5.QtWidgets import QApplication, QInputDialog
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(text)
    dialog.setComboBoxItems([str(item) for item in items])
    dialog.setComboBoxEditable(False)
    if items:
        dialog.setTextValue(str(list(items)[max(0, min(current, len(items) - 1))]))
    width = ITEM_DIALOG_TEXT_WIDTH
    screen = (parent.screen() if parent is not None and hasattr(parent, "screen") else None) or QApplication.primaryScreen()
    if screen is not None:
        width = min(width, int(screen.availableGeometry().width() * 0.6))
    for label in dialog.findChildren(QLabel):
        label.setWordWrap(True)
        label.setMaximumWidth(width)
        label.setMinimumWidth(min(width, label.fontMetrics().averageCharWidth() * 40))
    from PyQt5.QtWidgets import QComboBox
    for combo in dialog.findChildren(QComboBox):      # b780 CI round 3: the choice box sized to its longest choice
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(16)
        combo.setMaximumWidth(width)
        combo.view().setTextElideMode(Qt.ElideNone)
        combo.view().setMinimumWidth(min(combo.view().sizeHintForColumn(0) + 24, int(width * 1.6)))
    return dialog


def get_item(parent, title: str, text: str, items, current: int = 0) -> tuple[str, bool]:
    """``QInputDialog.getItem`` with a wrapping explanation (see item_dialog): (chosen item, accepted)."""
    dialog = item_dialog(parent, title, text, items, current)
    accepted = bool(dialog.exec_())
    return dialog.textValue(), accepted


__all__ = [
    "DISCORD_HINT", "Details", "NOT_TESTED", "XEMU_LINE", "fix_hint", "plain_failure",
    "plain_error", "failure_body", "show_operation_error", "source_captions", "suggest_copy_name", "tab_title", "write_caption", "disc_next_steps",
    "build_failure_texts", "build_summary_lines", "show_build_failure", "DIAGNOSTIC_DESTINATION",
    "ITEM_DIALOG_TEXT_WIDTH", "item_dialog", "get_item", "make_shrinkable", "fit_narrow_windows", "wheel_scrolls_the_page",
]


# b81: with the shared shuffle on, the menus of the running game stay silent, so the Studio does not offer it: the box is
# off and grayed out on every page, and a project or a playlist file saved with it on opens with it off.
SHUFFLE_BADGE = "NOT IN THIS VERSION"
SHUFFLE_HELP = ("With this on, the game's menus stay silent, so this version does not offer it. The game plays its own menu "
                "music. Projects saved with it on open with it off.")


def keep_shuffle_off(box):
    """Off and grayed out, whatever a project, a preset or a playlist file asks for."""
    box.setChecked(False)
    box.setEnabled(False)
