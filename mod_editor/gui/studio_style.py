"""The one look of 2K5 Mod Studio: type sizes, spacing, one accent colour, one button system, one card.

Every page takes its look from the sheet made here.  Pages no longer carry colours of their own; they give a widget
an object name, and this file says what that name means.  The rules:

* Four text sizes: page title 20, section 15, body 13, secondary 12.  Bold is for titles, never for whole paragraphs.
* Spacing in steps of 4: 8 inside a group, 16 between groups, 24 at the page edge.
* One accent colour.  It marks the primary button, the selected row or tab, a ticked box, a link and the focus ring.
* One primary button on a page.  Every other button is quiet; a destructive one differs only by its text colour.
* One card.  A group inside a card has no box of its own.
* No gradients, no glow, no symbols in names.  The font is the one the computer already uses.
"""

from __future__ import annotations

from pathlib import Path
from string import Template
import sys

from PyQt5.QtGui import QImageReader

from mod_editor.gui.ux_text import theme_tokens

#: Text sizes in pixels.  Nothing in the Studio's own pages uses another one.
SIZE_TITLE, SIZE_SECTION, SIZE_BODY, SIZE_SMALL = 20, 15, 13, 12
SPACE_SMALL, SPACE, SPACE_LARGE = 8, 16, 24


def font_family(platform: str | None = None) -> str:
    """The computer's own interface font, as a style sheet list.

    The sheet used to ask for Noto Sans and DejaVu Sans, which Windows and macOS do not have: there Qt fell back to
    an old bitmap-era face.  Segoe UI and the macOS system face are always present on those systems."""
    platform = sys.platform if platform is None else platform
    if platform.startswith("win"):
        return '"Segoe UI", Tahoma'
    if platform == "darwin":
        return '".AppleSystemUIFont", "Helvetica Neue"'
    return '"Noto Sans", "DejaVu Sans"'


_SHELL = Template("""
QMainWindow#studioWindow, QWidget { background: $canvas; color: $text; }
QWidget { font-family: $font; font-size: ${body}px; }
QLabel, QCheckBox, QRadioButton { background: transparent; }
QMenuBar { background: $surface; color: $text; border-bottom: 1px solid $border; }
QMenuBar::item { background: transparent; padding: 5px 10px; }
QMenuBar::item:selected, QMenu::item:selected { background: $selection_bg; color: $selection_text; }
QMenu { background: $surface_alt; color: $text; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 24px 6px 12px; }
QMenu::item:disabled { color: $disabled_text; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }

/* tabs: the weight sits on the bar, never on ::tab, or Qt clips the captions */
QTabWidget::pane { border: none; border-top: 1px solid $border; background: $canvas; top: -1px; }
QTabBar { background: transparent; font-weight: 400; }
QTabBar::tab { background: transparent; color: $muted; border: none; border-bottom: 2px solid transparent;
    padding: 8px 14px; margin-right: 4px; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $primary_bg; }
QTabBar::tab:hover:!selected { color: $text; }
QTabBar::tab:disabled { color: $disabled_text; }

/* the frame: sidebar, header, footer */
QFrame#sidebar { background: $surface; border-right: 1px solid $border; }
QFrame#header { background: $canvas; border-bottom: 1px solid $border; }
QFrame#footer { background: $surface; border-top: 1px solid $border; }
QFrame#sidebar QLabel, QFrame#footer QLabel, QFrame#header QLabel, QFrame#header > QWidget { background: transparent; }
QFrame#sidebar QLabel#brandMark { background: $primary_bg; color: $primary_text; border-radius: 4px; font-size: ${section}px;
    font-weight: 700; padding: 6px 7px; }
QLabel#brandTitle { color: $page_title; font-size: ${section}px; font-weight: 600; }
QListWidget#navigation { background: transparent; border: 1px solid transparent; outline: none; }
QListWidget#navigation::item { color: $tab_text; border-radius: 4px; padding: 6px 8px; }
QListWidget#navigation::item:hover { background: $tab_bg; color: $text; }
QListWidget#navigation::item:selected { background: $selection_bg; color: $selection_text; }

/* text */
QLabel#pageTitle, QLabel#heroTitleSmall, QLabel#playTitle, QLabel#audioTitle, QLabel#cribTitle, QLabel#throwTitle,
QLabel#inspectionTitle, QLabel#menuInspectionTitle, QLabel#textPanelHeading, QLabel#bigTitle {
    color: $page_title; font-size: ${title}px; font-weight: 600; }
QLabel#heroTitle { color: $page_title; font-size: 26px; font-weight: 600; }
QLabel#cardTitle, QLabel#panelTitle, QLabel#playDetailTitle, QLabel#audioDetailTitle, QLabel#cribDetailTitle,
QLabel#textEditorTitle, QLabel#sectionTitle { color: $page_title; font-size: ${section}px; font-weight: 600; }
QLabel#heroSubtitle, QLabel#cardBody { color: $muted; font-size: ${body}px; }
QLabel#mutedLabel, QLabel#throwMuted, QLabel#playMuted, QLabel#playFieldLabel, QLabel#audioMuted, QLabel#cribMuted,
QLabel#inspectionMuted, QLabel#menuInspectionMuted, QLabel#textPanelMuted, QLabel#safetyCard, QLabel#operationStatus,
QLabel#textPanelSummary, QLabel#editCount, QLabel#countPill, QLabel#playCountPill, QLabel#audioCountPill,
QLabel#cribCountPill, QLabel#buildShareCaption {
    color: $muted; font-size: ${small}px; }
QLabel#statusPill { color: $subtle; border: 1px solid $border_strong; border-radius: 4px; padding: 2px 8px;
    font-size: ${small}px; }
QLabel#sourcePill { color: $muted; font-size: ${small}px; padding: 0 4px; min-height: 32px; }
QLabel#sourcePill[ready="true"] { color: $text; }
QLabel#stepNumber { color: $muted; font-size: ${small}px; font-weight: 600; }
QLabel#eyebrow { color: $muted; font-size: ${small}px; }
QLabel#codeLabel { color: $muted; font-family: "Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono"; font-size: ${small}px; }

QLabel#audioPackPathHeading { color: $muted; font-size: ${small}px; }
QFrame#audioDropZone { background: $field_bg; border: 1px dashed $border_strong; border-radius: 4px; }
QFrame#audioDropZone QLabel { background: transparent; }
QScrollArea#audioDetailScroll, QWidget#audioDetailContent { background: transparent; border: none; }
QWidget#buttonRow { background: transparent; }
QLabel#saveInfoCard { padding: 8px 10px; }
QLabel#fieldCaption { color: $muted; }
QLabel#settingValue { color: $text; font-weight: 600; }
QLabel#stepWaiting { color: $muted; }
QLabel#stepNow { color: $text; font-weight: 600; }
QLabel#stepDone { color: $subtle; }
QFrame#rule { background: $border; border: none; }

/* one card; a group inside a card has no box of its own */
QFrame#stepCard, QFrame#capabilityCard, QFrame#panel, QFrame#callout, QFrame#teamKitBar, QFrame#card, QFrame#playCard,
QFrame#cribCard, QFrame#textEditorCard, QFrame#audioCard, QFrame#audioBatchCard, QFrame#audioPackPathCard,
QFrame#audioAnnotationCard, QFrame#nameEditorCard, QLabel#saveInfoCard, QGroupBox {
    background: $surface_alt; border: 1px solid $border; border-radius: 6px; }
QFrame#stepCard QWidget, QFrame#capabilityCard QLabel, QFrame#panel QLabel, QFrame#callout QLabel, QFrame#card QLabel {
    background: transparent; }
QGroupBox { margin-top: 32px; padding: 12px 10px 10px 10px; font-size: ${section}px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 0; padding: 0 0 6px 0; color: $page_title; }
QGroupBox QWidget { font-size: ${body}px; font-weight: 400; }
QGroupBox > QWidget, QGroupBox QLabel, QGroupBox QCheckBox { background: transparent; }
QGroupBox QGroupBox { background: transparent; border: none; border-radius: 0; padding: 6px 0 0 0; margin-top: 26px;
    font-size: ${body}px; font-weight: 600; }

/* messages: a note is quiet, a warning keeps its colour */
QLabel#findingsBanner, QLabel#findingsNote, QLabel#playRawNote, QLabel#audioNote, QLabel#cribNote, QLabel#inspectionNote,
QLabel#menuInspectionNote, QLabel#textPanelStatus, QLabel#audioStatus, QLabel#cribStatus {
    color: $subtle; background: $surface_alt; border: 1px solid $border; border-radius: 4px; padding: 8px 10px; }
QLabel#playBoundary, QLabel#inspectionBoundary, QLabel#inspectionWarning, QLabel#menuInspectionBoundary,
QLabel#textPanelCallout, QLabel#saveBoundary, QLabel#warningNote {
    color: $badge_text; background: $badge_bg; border: 1px solid $badge_border; border-radius: 4px; padding: 8px 10px; }
QLabel#teamKitWarning { color: $warning; font-size: ${small}px; }
QLabel#optionBadge { color: $badge_text; background: transparent; border: 1px solid $badge_border; border-radius: 4px;
    padding: 1px 6px; font-size: ${small}px; }

/* buttons: one primary, everything else quiet */
QPushButton { background: $button_bg; color: $button_text; border: 1px solid $border_strong; border-radius: 4px;
    min-height: 30px; padding: 0 14px; font-weight: 400; }
QPushButton:hover:!disabled { background: $button_hover; }
QPushButton:pressed:!disabled { background: $surface; }
QPushButton:focus { border: 1px solid $primary_bg; }
QPushButton:checked { background: $selection_bg; color: $selection_text; border-color: $primary_bg; }
QPushButton#primaryButton, QPushButton#buildButton, QPushButton#audioPrimaryButton, QPushButton#cribPrimaryButton,
QPushButton#playPrimaryButton { background: $primary_bg; color: $primary_text;
    border-color: $primary_bg; font-weight: 600; }
QPushButton#primaryButton:hover:!disabled, QPushButton#buildButton:hover:!disabled, QPushButton#audioPrimaryButton:hover:!disabled,
QPushButton#cribPrimaryButton:hover:!disabled, QPushButton#playPrimaryButton:hover:!disabled { background: $primary_hover;
    border-color: $primary_hover; }
QPushButton#primaryButton:focus, QPushButton#buildButton:focus { border: 1px solid $text; }
QPushButton#heroButton { background: $primary_bg; color: $primary_text; border-color: $primary_bg; min-height: 42px;
    padding: 0 26px; font-size: ${section}px; font-weight: 600; }
QPushButton#heroButton:hover:!disabled { background: $primary_hover; border-color: $primary_hover; }
QPushButton#heroButton:focus { border: 1px solid $text; }
QPushButton#dangerQuietButton { color: $danger_text; }
QPushButton#linkButton { background: transparent; border: 1px solid transparent; color: $link; padding: 0; font-weight: 400;
    text-align: left; }
QPushButton#linkButton:hover:!disabled { background: transparent; color: $text; }
QPushButton#linkButton:focus { border: 1px solid $primary_bg; }
QPushButton:disabled, QPushButton#primaryButton:disabled, QPushButton#buildButton:disabled, QPushButton#heroButton:disabled,
QPushButton#audioPrimaryButton:disabled, QPushButton#cribPrimaryButton:disabled, QPushButton#playPrimaryButton:disabled,
QPushButton#dangerQuietButton:disabled { background: $disabled_bg; color: $disabled_text; border: 1px solid $border; }
QToolButton { background: transparent; color: $text; border: 1px solid transparent; border-radius: 4px; padding: 4px 8px; }
QToolButton:hover:!disabled { background: $tab_bg; }
QToolButton::menu-indicator, QPushButton::menu-indicator { image: none; width: 0; }     /* the captions carry the arrow */
QToolButton:focus { border: 1px solid $primary_bg; }
QToolButton[checkable="true"] { border: 1px solid $border; }
QToolButton:checked { background: $selection_bg; color: $selection_text; border-color: $primary_bg; }
QToolButton[popupMode="1"], QToolButton[popupMode="2"] { background: $button_bg; border: 1px solid $border_strong; min-height: 22px; }
QToolButton:disabled { color: $disabled_text; }
QToolButton#detailsButton { background: transparent; border-color: transparent; color: $link; padding: 2px 0; }
QToolButton#detailsButton:hover { color: $text; }
QToolButton#detailsButton:checked { background: transparent; border-color: transparent; color: $link; }

QPushButton#sidebarButton { background: transparent; border: 1px solid transparent; color: $tab_text; text-align: left;
    padding: 0 8px; font-weight: 400; }
QPushButton#sidebarButton:hover:!disabled { background: $tab_bg; color: $text; }
QPushButton#sidebarButton:focus { border: 1px solid $border_strong; }

/* fields and lists */
QLineEdit, QComboBox, QAbstractSpinBox { background: $field_bg; color: $field_text; border: 1px solid $border_strong;
    border-radius: 4px; min-height: 28px; padding: 0 8px; selection-background-color: $selection_bg;
    selection-color: $selection_text; }
${arrow}QAbstractSpinBox { padding-right: 18px; }
QPlainTextEdit, QTextEdit, QTextBrowser { background: $field_bg; color: $field_text; border: 1px solid $border;
    border-radius: 4px; selection-background-color: $selection_bg; selection-color: $selection_text; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus, QPlainTextEdit:focus { border-color: $primary_bg; }
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled { background: $field_disabled_bg;
    color: $field_disabled_text; border-color: $border; }
QComboBox QAbstractItemView { background: $surface_alt; color: $text; selection-background-color: $selection_bg;
    selection-color: $selection_text; border: 1px solid $border_strong; }
QListWidget, QListView, QTreeWidget, QTreeView, QTableWidget, QTableView { background: $field_bg; color: $field_text;
    alternate-background-color: $surface_alt; border: 1px solid $border; border-radius: 4px; gridline-color: $border;
    selection-background-color: $selection_bg; selection-color: $selection_text; outline: none; }
QListWidget#assetList::item { padding: 6px 8px; }
QListWidget::item:hover, QListView::item:hover, QTreeWidget::item:hover { background: $tab_bg; }
QListWidget::item:selected, QListView::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected,
QTableView::item:selected { background: $selection_bg; color: $selection_text; }
QListWidget#assetList:focus, QTreeWidget#componentTree:focus, QTableWidget:focus, QTableView:focus { border-color: $primary_bg; }
QListWidget#assetList:disabled { color: $disabled_text; }
QTreeWidget#componentTree::item { min-height: 26px; }
QHeaderView { background: $surface; }
QHeaderView::section { background: $surface; color: $muted; border: none; border-bottom: 1px solid $border;
    padding: 6px 8px; font-size: ${small}px; font-weight: 500; }
QTableCornerButton::section { background: $surface; border: none; }

/* ticks */
QCheckBox { padding: 4px 2px; spacing: 10px; }
QRadioButton { padding: 4px 2px; spacing: 10px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid $indicator_border; border-radius: 3px; background: $indicator_bg; }
QCheckBox::indicator:unchecked:hover { border-color: $text; }
QCheckBox::indicator:checked { background: $indicator_checked; border-color: $indicator_checked;
    image: url("$tick"); }
QCheckBox::indicator:disabled { border-color: $indicator_disabled_border; background: $indicator_disabled_bg; }
QCheckBox::indicator:focus { border-color: $primary_bg; }
QCheckBox:disabled, QRadioButton:disabled { color: $checkbox_disabled; }
QRadioButton::indicator { width: 14px; height: 14px; border: 1px solid $indicator_border; border-radius: 8px; background: $indicator_bg; }
QRadioButton::indicator:checked { width: 6px; height: 6px; border: 5px solid $indicator_checked; border-radius: 8px; background: $primary_text; }
QRadioButton::indicator:disabled { border-color: $indicator_disabled_border; background: $indicator_disabled_bg; }
QRadioButton::indicator:focus { border-color: $primary_bg; }

/* pictures, progress, scrolling */
QLabel#previewImage, QLabel#cribPreviewImage { color: $muted; background: $surface; }
QFrame#pngPreview, QFrame#cribPreviewFrame { background: $surface; border: 1px dashed $border_strong; border-radius: 6px; }
QFrame#pngPreview:hover { border-color: $primary_bg; }
QScrollArea { background: transparent; border: none; }
QProgressBar { background: $track; border: none; border-radius: 3px; min-height: 6px; color: $text; text-align: center; }
QProgressBar::chunk { background: $primary_bg; border-radius: 3px; }
QSplitter::handle { background: $canvas; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle { background: $scroll_handle; border-radius: 4px; margin: 1px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:hover { background: $indicator_border; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: $tooltip_bg; color: $tooltip_text; border: 1px solid $tooltip_border; padding: 6px; }
""")


_ARROW = """QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 22px; border: none; }
QComboBox::down-arrow { image: url("%s"); width: 10px; height: 6px; }
"""

ART = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_studio_home"


def shell_stylesheet(theme: str = "dark", *, platform: str | None = None) -> str:
    """The Studio window's whole sheet for one theme."""
    values = theme_tokens(theme)
    kind = "light" if theme == "light" else "dark"
    # A system PyQt5 without Qt's SVG plugin keeps the platform's own arrow; its checked boxes are still filled.
    arrow = _ARROW % (ART / f"down-{kind}.svg").as_posix() if b"svg" in QImageReader.supportedImageFormats() else ""
    values.update(tick=(ART / f"tick-{kind}.svg").as_posix(), arrow=arrow, font=font_family(platform), title=SIZE_TITLE, section=SIZE_SECTION, body=SIZE_BODY, small=SIZE_SMALL)
    return _SHELL.substitute(values)
