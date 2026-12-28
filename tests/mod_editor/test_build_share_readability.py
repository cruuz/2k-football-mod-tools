"""Build & Share readability: WCAG contrast, wrapped descriptions and 1280-wide fit.

Discord 10/23 (SharkMagick, tinpanalley): the Build and Share menus were hard to
read, and option descriptions could only be read by hovering for the tooltip.
The page is sized from its minimum height, so a plain wrapped QLabel reported a
one-line minimum and was cut off.  These tests hold the palette pairs to WCAG AA
and check that every description reserves the height its full text needs.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtCore import QEvent, QObject  # noqa: E402
from PyQt5.QtGui import QFontInfo, QPalette  # noqa: E402
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea  # noqa: E402

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402
from mod_editor.gui.studio_qt import StudioMainWindow  # noqa: E402
from mod_editor.gui.ux_text import (  # noqa: E402
    STUDIO_THEMES, THEME_TEXT_PAIRS, Details, FlowLayout, WrappedLabel, WrappingCheckBox,
    contrast_ratio, studio_palette,
)
from mod_editor.gui.studio_style import shell_stylesheet  # noqa: E402

APP = QApplication.instance() or QApplication([])


def _last_colour(sheet: str, selector: str) -> str | None:
    """The last colour declared by a selector block in the effective style sheet."""
    pattern = re.escape(selector) + r"[^{]*\{([^}]*)\}"
    matches = re.findall(pattern, sheet, flags=re.S)
    for block in reversed(matches):
        colour = re.search(r"color\s*:\s*(#[0-9a-fA-F]{6})", block)
        if colour:
            return colour.group(1).lower()
    return None


def _scroll_host(panel: BuildPanel) -> QScrollArea:
    host = QScrollArea()
    host.setWidgetResizable(True)
    host.setWidget(panel)
    host.resize(1032, 720)
    host.show()
    return host


def _font_pixels(widget) -> int:
    font = widget.font()
    if font.pixelSize() > 0:
        return font.pixelSize()
    return max(1, round(font.pointSizeF() * widget.logicalDpiY() / 72))


class ContrastTests(unittest.TestCase):
    def test_theme_pairs_meet_wcag_aa(self) -> None:
        for theme in ("dark", "light"):
            tokens = STUDIO_THEMES[theme]
            for foreground, background in THEME_TEXT_PAIRS:
                with self.subTest(theme=theme, pair=(foreground, background)):
                    ratio = contrast_ratio(tokens[foreground], tokens[background])
                    self.assertGreaterEqual(
                        ratio, 4.5,
                        f"{theme}: {foreground} on {background} is {ratio:.2f}:1",
                    )

    def test_build_panel_stylesheet_text_colours(self) -> None:
        for theme in ("dark", "light"):
            tokens = STUDIO_THEMES[theme]
            sheet = shell_stylesheet(theme)     # one sheet for the whole window; the Build page has none of its own
            disabled = _last_colour(sheet, "QCheckBox:disabled")
            badge = _last_colour(sheet, "QLabel#optionBadge")
            self.assertEqual(disabled, tokens["checkbox_disabled"])
            self.assertEqual(badge, tokens["badge_text"])
            self.assertGreaterEqual(contrast_ratio(disabled, tokens["canvas"]), 4.5)
            self.assertGreaterEqual(contrast_ratio(badge, tokens["badge_bg"]), 4.5)

    def test_shell_stylesheet_disabled_text_is_legible(self) -> None:
        expected = {
            "dark": ("#8d949c", "#202327"),
            "light": ("#626970", "#eceef0"),
        }
        for theme in ("dark", "light"):
            window = StudioMainWindow(theme=theme)
            self.addCleanup(window.close)
            sheet = window.styleSheet()
            foreground = _last_colour(sheet, "QPushButton:disabled")
            background = _last_colour(sheet, "QPushButton:disabled")
            # The disabled block sets both; read the background from its block.
            block = re.findall(
                re.escape("QPushButton:disabled") + r"[^{]*\{([^}]*)\}", sheet, flags=re.S
            )[-1]
            background = re.search(r"background\s*:\s*(#[0-9a-fA-F]{6})", block).group(1).lower()
            self.assertEqual((foreground, background), expected[theme])
            self.assertGreaterEqual(contrast_ratio(foreground, background), 4.5)
            field = _last_colour(sheet, "QLineEdit:disabled, QComboBox:disabled")
            self.assertIsNotNone(field)
            field_block = re.findall(
                re.escape("QLineEdit:disabled, QComboBox:disabled") + r"[^{]*\{([^}]*)\}",
                sheet, flags=re.S,
            )[-1]
            field_bg = re.search(r"background\s*:\s*(#[0-9a-fA-F]{6})", field_block).group(1).lower()
            self.assertGreaterEqual(contrast_ratio(field, field_bg), 4.5)

    def test_palette_pairs_meet_wcag_aa(self) -> None:
        for theme in ("dark", "light"):
            palette = studio_palette(theme)
            pairs = (
                (QPalette.WindowText, QPalette.Window),
                (QPalette.Text, QPalette.Base),
                (QPalette.ButtonText, QPalette.Button),
                (QPalette.HighlightedText, QPalette.Highlight),
            )
            for foreground, background in pairs:
                with self.subTest(theme=theme, pair=(foreground, background)):
                    ratio = contrast_ratio(
                        palette.color(foreground).name(), palette.color(background).name()
                    )
                    self.assertGreaterEqual(ratio, 4.5)
            disabled = contrast_ratio(
                palette.color(QPalette.Disabled, QPalette.WindowText).name(),
                palette.color(QPalette.Window).name(),
            )
            self.assertGreaterEqual(disabled, 4.5)


class DescriptionVisibilityTests(unittest.TestCase):
    def test_option_descriptions_stay_inside_the_panel_during_construction(self):
        shown = []

        class WindowObserver(QObject):
            def eventFilter(self, widget, event):
                if (event.type() == QEvent.Show and isinstance(widget, QLabel)
                        and widget.isWindow() and widget.objectName() in {"optionBadge", "throwMuted"}):
                    shown.append(widget.objectName())
                return False

        observer = WindowObserver()
        APP.installEventFilter(observer)
        try:
            panel = BuildPanel()
            self.addCleanup(panel.deleteLater)
        finally:
            APP.removeEventFilter(observer)
        self.assertFalse(shown, f"{len(shown)} option labels showed as separate windows")

    def _panel_on_scroll(self, theme: str) -> tuple[BuildPanel, QScrollArea]:
        panel = BuildPanel(theme=theme)
        host = _scroll_host(panel)
        self.addCleanup(host.deleteLater)
        self.addCleanup(panel.deleteLater)
        # b778 ship: settle until every wrapped label stops resizing. Six fixed passes were not
        # enough on a slow hosted Windows runner (a description still had its pre-wrap height).
        last, steady = None, 0
        for _ in range(60):
            APP.processEvents()
            heights = tuple(label.height() for label in panel._helpers.values())
            steady = steady + 1 if heights == last else 0
            last = heights
            if steady >= 3:
                break
        return panel, host

    def test_every_option_description_reserves_its_full_wrapped_height(self) -> None:
        for theme in ("dark", "light"):
            panel, _host = self._panel_on_scroll(theme)
            for key in panel._helpers:
                with self.subTest(theme=theme, option=key):
                    label = panel._helpers[key]
                    # b778 ship: a hidden row (7-on-7 is held back) is never laid out, so its height is a stale
                    # default; hosted Windows fonts wrap it to one more line. Only visible descriptions are read.
                    if not label.text() or not label.isVisibleTo(panel):
                        continue
                    self.assertIsInstance(label, WrappedLabel)
                    self.assertTrue(label.wordWrap())
                    self.assertTrue(label.text())
                    wrapped = label._wrapped_height(label.width())
                    self.assertGreaterEqual(label.height() + 1, wrapped)
                    self.assertGreaterEqual(label.minimumSizeHint().height() + 1, wrapped)

    def test_detached_details_text_also_wraps(self) -> None:
        for theme in ("dark", "light"):
            panel, _host = self._panel_on_scroll(theme)
            for details in panel.findChildren(Details):
                details.set_expanded(True)
            for _ in range(8):
                APP.processEvents()
            def state():
                return [(label.text(), label.geometry()) for label in panel.findChildren(WrappedLabel)]
            # two texts come from worker threads (art preview, disk space); measured 12/26: a row has its new height one to four
            # passes after its text, so the page counts as settled only after eight passes without a change
            now, still = state(), 0
            for _ in range(400):
                if still == 8:
                    break
                APP.processEvents()
                before, now = now, state()
                still = still + 1 if before == now else 0
            checked = 0
            for label in panel.findChildren(WrappedLabel):
                if not label.isVisible() or not label.text() or label.width() <= 0:
                    continue
                checked += 1
                with self.subTest(theme=theme, text=label.text()[:40]):
                    wrapped = label._wrapped_height(label.width())
                    self.assertGreaterEqual(label.height() + 1, wrapped)
            self.assertGreater(checked, 20)

    def test_preset_captions_are_not_cut_off(self) -> None:
        for theme in ("dark", "light"):
            panel, _host = self._panel_on_scroll(theme)
            for name, caption in panel.preset_captions.items():
                with self.subTest(theme=theme, preset=name):
                    self.assertGreaterEqual(
                        caption.height() + 1, caption._wrapped_height(caption.width())
                    )

    def test_disabled_options_keep_a_visible_reason(self) -> None:
        for theme in ("dark", "light"):
            panel, _host = self._panel_on_scroll(theme)
            for key in ("senior_bowl", "franchise_2026_rules"):
                with self.subTest(theme=theme, option=key):
                    box = getattr(panel, key + "_check")
                    badge = panel._badges[key]
                    self.assertFalse(box.isEnabled())
                    self.assertTrue(box.toolTip())
                    self.assertTrue(badge.isVisible())
                    self.assertIn("Not available", badge.text())


class WindowFitTests(unittest.TestCase):
    def test_sidebar_brand_fits_when_text_doubles(self):
        window = StudioMainWindow(offer_recovery=False)
        try:
            window.resize(1480, 920)
            window.show()
            APP.processEvents()
            brand = window.findChild(QLabel, "brandTitle")
            subtitle = next(label for label in brand.parentWidget().findChildren(QLabel)
                            if label.text().startswith("NFL 2K5, "))
            for widget in window.findChildren(QLabel) + window.findChildren(QPushButton):
                if widget.isVisible():
                    pixels = _font_pixels(widget) * 2
                    widget.setStyleSheet(f"font-size: {pixels}px;")
            for _ in range(4):
                APP.processEvents()
            for label in (brand, subtitle):
                fits_on_one_line = label.fontMetrics().horizontalAdvance(label.text()) <= label.contentsRect().width()
                fits_when_wrapped = label.wordWrap() and label.heightForWidth(label.width()) <= label.height()
                self.assertTrue(fits_on_one_line or fits_when_wrapped, label.text())
        finally:
            window._allow_close = True
            window.close()

    def test_getting_started_heading_fits_with_enlarged_header_text(self):
        window = StudioMainWindow(offer_recovery=False)
        try:
            header = window.page_title.parentWidget()
            header.setFixedWidth(690)
            window.show()
            APP.processEvents()
            for widget in header.findChildren(QLabel) + header.findChildren(QPushButton):
                pixels = round(_font_pixels(widget) * 1.25)
                widget.setStyleSheet(f"font-size: {pixels}px;")
            for _ in range(4):
                APP.processEvents()
            title = window.page_title
            fits_on_one_line = title.fontMetrics().horizontalAdvance(title.text()) <= title.contentsRect().width()
            fits_when_wrapped = title.wordWrap() and title.heightForWidth(title.width()) <= title.height()
            self.assertTrue(fits_on_one_line or fits_when_wrapped, title.text())
        finally:
            window._allow_close = True
            window.close()

    def _window(self, theme: str, width: int, height: int) -> StudioMainWindow:
        window = StudioMainWindow(theme=theme)
        window.resize(width, height)
        window.show()
        window.open_workspace("build_share")
        self.addCleanup(window.close)
        for _ in range(12):
            APP.processEvents()
        return window

    def test_supported_sizes_have_no_horizontal_scroll(self) -> None:
        # b779-ui3: this used to skip 1280x720 on Windows because the page needed about 1530 px
        # there. The preset buttons, option badges, the colour lever rows and the long Details
        # title no longer set the width, so the same check now runs on every platform.
        sizes = ((1280, 720), (1366, 768), (1920, 1080))
        for width, height in sizes:
            for theme in ("dark", "light"):
                window = self._window(theme, width, height)
                scroll = window._build_panel.parent()
                while scroll is not None and not isinstance(scroll, QScrollArea):
                    scroll = scroll.parent()
                self.assertIsInstance(scroll, QScrollArea)
                with self.subTest(size=(width, height), theme=theme, tab="build"):
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                    self.assertLessEqual(
                        window._build_panel.minimumSizeHint().width(), scroll.viewport().width()
                    )
                window._build_share_page.setCurrentWidget(window._share_panel)
                for _ in range(4):
                    APP.processEvents()
                with self.subTest(size=(width, height), theme=theme, tab="share"):
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)

    def test_125_percent_text_keeps_the_build_tab_fitting(self) -> None:
        # Windows at 125% draws every point size larger. 13 px * 1.25 is 16.25, so 16 px is the
        # nearest whole-pixel body size; the shell's 13 px rule is the one the whole page uses.
        for theme in ("dark", "light"):
            window = self._window(theme, 1280, 720)
            window.setStyleSheet(window.styleSheet() + "\nQWidget { font-size: 16px; }")
            for _ in range(20):
                APP.processEvents()
            scroll = window._build_panel.parent()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = scroll.parent()
            self.assertIsInstance(scroll, QScrollArea)
            with self.subTest(theme=theme):
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(
                    window._build_panel.minimumSizeHint().width(), scroll.viewport().width()
                )

    def test_the_minimum_window_fits_with_much_wider_text(self) -> None:
        # b780 CI (windows-latest): Windows has neither stylesheet font (Noto Sans, DejaVu Sans), and with its
        # substitute the Build tab needed 82 px more than the 1040x600 window: the console-memory box sized itself to
        # its ~100-character 64 MB label (671 px even with Linux fonts), and buttons and one-line captions set rows'
        # widths. "Much wider" is relative to this platform's own text: every font-size in the stylesheet is scaled
        # 1.5x of what this OS draws (about 3x Linux on the Windows runner); the tab must still fit without a
        # horizontal scroll.
        import re
        for theme in ("dark", "light"):
            window = self._window(theme, 1040, 600)
            window.setStyleSheet(re.sub(r"font-size:\s*(\d+)px",
                                        lambda m: f"font-size: {round(int(m.group(1)) * 1.5)}px", window.styleSheet()))
            for _ in range(20):
                APP.processEvents()
            scroll = window._build_panel.parent()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = scroll.parent()
            with self.subTest(theme=theme):
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(window._build_panel.minimumSizeHint().width(), scroll.viewport().width())
                combo = window._build_panel.console_memory_combo
                longest = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
                self.assertLess(combo.minimumSizeHint().width(), longest)      # the box no longer sizes to its longest label

    def test_the_minimum_window_has_no_horizontal_scroll(self) -> None:
        from PyQt5.QtGui import QFontInfo
        probe = self._window("dark", 1040, 600)._build_panel
        print(f"FONTS build panel: drawn {QFontInfo(probe.font()).family()!r} {QFontInfo(probe.font()).pointSizeF():.1f}pt, "
              f"'Advanced: updated gameplay and season' = "
              f"{probe.fontMetrics().horizontalAdvance('Advanced: updated gameplay and season')} px", file=sys.stderr)
        # 1040x600 is the shell's own floor and the closest a 1280x720 screen at 125% scaling can
        # get (the logical desktop is 1024x576). The Build tab must still fit inside it.
        for theme in ("dark", "light"):
            window = self._window(theme, 1040, 600)
            scroll = window._build_panel.parent()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = scroll.parent()
            self.assertIsInstance(scroll, QScrollArea)
            tabs = window._build_share_page
            for page in (window._build_panel, window._share_panel):
                tabs.setCurrentWidget(page)
                for _ in range(4):
                    APP.processEvents()
                with self.subTest(theme=theme, tab=tabs.tabText(tabs.currentIndex())):
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                    self.assertLessEqual(tabs.minimumSizeHint().width(), scroll.viewport().width())

    def test_a_missing_official_marks_pack_does_not_widen_the_page(self) -> None:
        # b778 ci2: a lean checkout has no saved logo pack. The old full "missing"
        # paragraph was used as an unwrapped badge and made the Build tab scroll.
        from unittest import mock

        from mod_editor.core import nfl2k5_marks_store as store
        from mod_editor.core import nfl2k5_official_marks as marks

        with mock.patch.object(store, "registered_source", return_value=None), \
                mock.patch.object(marks, "selected_root", return_value=""), \
                mock.patch.dict(os.environ, {marks.ENVIRONMENT: ""}), \
                mock.patch.object(mod_build, "_espn_marks_available", return_value=False), \
                mock.patch.object(mod_build, "_espn_wipes_boards_available", return_value=False):
            window = self._window("dark", 1280, 720)
            scroll = window._build_panel.parent()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = scroll.parent()
            self.assertIsInstance(scroll, QScrollArea)
            self.assertIn("Official marks pack missing", window._build_panel._badges["espn_marks_2026"].text())
            self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
            self.assertLessEqual(
                window._build_panel.minimumSizeHint().width(), scroll.viewport().width()
            )


class WrappingWidgetTests(unittest.TestCase):
    """b779 rv1: widgets that must never set the page width (the Windows 1280x720 blocker)."""

    CAPTION = "Coin toss: CPU defer (modern, experimental; CPU winners only) and then some more words"

    def test_a_check_box_keeps_its_caption_and_wraps_to_the_width_it_has(self) -> None:
        box = WrappingCheckBox(self.CAPTION)
        self.addCleanup(box.deleteLater)
        self.assertEqual(box.text(), self.CAPTION)
        self.assertEqual(box.accessibleName(), self.CAPTION)
        box.show()
        one_line = box.sizeHint()
        self.assertLess(box.minimumSizeHint().width(), one_line.width() // 2)
        box.resize(box.minimumSizeHint().width() + 60, 200)
        for _ in range(6):
            APP.processEvents()
        self.assertEqual(box.text(), self.CAPTION)
        shown = super(WrappingCheckBox, box).text()
        self.assertGreaterEqual(shown.count("\n"), 1)
        self.assertEqual(" ".join(shown.split()), self.CAPTION)
        box.resize(one_line.width() + 40, 40)
        for _ in range(6):
            APP.processEvents()
        self.assertNotIn("\n", super(WrappingCheckBox, box).text())

    def test_an_ampersand_caption_is_escaped_for_qt_and_read_back_whole(self) -> None:
        box = WrappingCheckBox("Rosters && positions")
        self.addCleanup(box.deleteLater)
        self.assertEqual(box.text(), "Rosters && positions")
        self.assertEqual(box.accessibleName(), "Rosters & positions")

    def test_a_flow_layout_wraps_buttons_and_its_minimum_is_one_button(self) -> None:
        host = QPushButton()          # any widget; it only owns the layout
        self.addCleanup(host.deleteLater)
        flow = FlowLayout(host)
        buttons = [QPushButton("A button with a fairly long caption " + str(i)) for i in range(3)]
        for button in buttons:
            flow.addWidget(button)
        widest = max(button.sizeHint().width() for button in buttons)
        self.assertEqual(flow.minimumSize().width(), widest)
        host.resize(widest + 10, 300)
        host.show()
        for _ in range(4):
            APP.processEvents()
        tops = {button.geometry().top() for button in buttons}
        self.assertEqual(len(tops), 3)                 # one per line at this width
        host.resize(widest * 3 + 60, 300)
        for _ in range(4):
            APP.processEvents()
        self.assertEqual(len({button.geometry().top() for button in buttons}), 1)
        self.assertGreater(flow.heightForWidth(widest + 10), flow.heightForWidth(widest * 3 + 60))


class FooterReadabilityTests(unittest.TestCase):
    """The bottom bar messages must stay readable and the bar must stay small.

    At 1280x720 the operation status and the Build tab caption shared one row and each got about
    half the footer, so both ended mid-word ("browse what's" / "Projec"). Wrapping them beside the
    buttons then crushed the status into a one-letter column and grew the footer to about 210 px
    over the page (b780-uxfix, both reviews). The messages now have their own row above the
    buttons: the status shows at most two lines, the caption one, the rest ends in "…", and the
    whole text is in ``text()`` and the tooltip. These tests hold that at the logical sizes behind
    100%, 125% and 150% scaling.
    """

    def _window(self, theme: str, width: int, height: int) -> StudioMainWindow:
        window = StudioMainWindow(theme=theme)
        window.resize(width, height)
        window.show()
        window.open_workspace("build_share")
        self.addCleanup(window.close)
        for _ in range(20):
            APP.processEvents()
        return window

    def test_footer_messages_have_their_own_row_and_fit(self) -> None:
        from mod_editor.gui.studio_qt import FOOTER_MAX_HEIGHT
        from mod_editor.gui.ux_text import ElidedStatusLabel
        for width, height in ((1280, 720), (1536, 864), (1920, 1080)):
            for theme in ("dark", "light"):
                window = self._window(theme, width, height)
                footer = window.operation_status.parentWidget()
                buttons = [b for b in footer.findChildren(QPushButton) if b.isVisible()]
                self.assertTrue(buttons)
                top_of_buttons = min(b.geometry().top() for b in buttons)
                self.assertLessEqual(footer.height(), FOOTER_MAX_HEIGHT)
                for name in ("operation_status", "build_share_caption"):
                    label = getattr(window, name)
                    with self.subTest(size=(width, height), theme=theme, label=name):
                        self.assertIsInstance(label, ElidedStatusLabel)
                        self.assertTrue(label.isVisible())
                        self.assertTrue(label.text())
                        self.assertEqual(label.toolTip(), label.text())
                        self.assertGreaterEqual(label.width(), ElidedStatusLabel.MIN_WIDTH)
                        lines = label.shown_text().count("\n") + 1
                        self.assertGreaterEqual(label.height() + 1, label.fontMetrics().lineSpacing() * lines)
                        self.assertLessEqual(label.geometry().bottom(), top_of_buttons)

    def test_the_build_page_says_that_project_changes_go_into_the_disc(self) -> None:
        """b82: it sent people with own plays to Make disc from project, although Make my disc takes them along."""
        text = self._window("dark", 1280, 720).build_share_caption.text()
        self.assertIn("“Make my disc”", text)
        self.assertIn("all changes in your project", text)
        self.assertNotIn("Make disc from project", text)

    def test_a_long_status_ends_in_an_ellipsis_instead_of_growing_the_footer(self) -> None:
        from mod_editor.gui.studio_qt import FOOTER_MAX_HEIGHT
        window = self._window("dark", 1280, 720)
        footer = window.operation_status.parentWidget()
        message = "A longer operation status " * 30
        window._set_status(message)
        for _ in range(20):
            APP.processEvents()
        label = window.operation_status
        self.assertEqual(label.text(), message)
        self.assertEqual(label.toolTip(), message)
        self.assertLessEqual(label.shown_text().count("\n"), 1)
        self.assertTrue(label.shown_text().endswith("…"))
        self.assertLessEqual(footer.height(), FOOTER_MAX_HEIGHT)


if __name__ == "__main__":
    unittest.main()
