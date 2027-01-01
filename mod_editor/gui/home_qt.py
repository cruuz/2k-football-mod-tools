"""The first page: one button that installs SOFTDRINK 2K28, and what to do with the disc afterwards.

The page has four faces and shows one at a time:

* start    one button, one sentence about what is needed, and the way to everything else (Customize)
* choose   the game file, Full or LITE, where the new disc goes, what is downloaded from where, and the space it needs
* working  download, check and install with MB, time left and Cancel
* ready    the new disc's name and folder, Open folder, Play in xemu, and the three settings xemu needs once

Nothing is fetched before the person presses the button on the choose face.
"""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QEvent, QSize, Qt, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QRadioButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from mod_editor.core import softdrink_pack as sp, update_check
from mod_editor.gui.ux_text import Details, FlowLayout, WrappedLabel

CONTENT_WIDTH = 720
PICTURE = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_studio_home" / "game.png"
PICTURE_FROM, PICTURE_FROM_READY = 900, 1200     # narrower pages show no picture; the text comes first
TEXT_WIDTH = 600        # beside the picture
MINIMUM_WIDTH = 400


def _label(text: str = "", name: str = "", *, wrap: bool = True) -> QLabel:
    label = WrappedLabel(text) if wrap else QLabel(text)
    if wrap:
        label.setWordWrap(True)
    if name:
        label.setObjectName(name)
    return label


def _button(text: str, name: str = "", tip: str = "") -> QPushButton:
    button = QPushButton(text)
    if name:
        button.setObjectName(name)
    if tip:
        button.setToolTip(tip)
        button.setAccessibleDescription(tip)
    if name == "linkButton":
        button.setCursor(Qt.PointingHandCursor)
    return button


def _rule() -> QFrame:
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


class GamePicture(QWidget):
    """One picture of the running game, as large as its column allows and always 16:9."""

    def __init__(self, path: Path = PICTURE) -> None:
        super().__init__()
        self._picture = QPixmap(str(path))
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setAccessibleName("SOFTDRINK 2K28 in the game")
        self.setMaximumWidth(self._picture.width() or 1)

    @property
    def available(self) -> bool:
        return not self._picture.isNull()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return width * 9 // 16

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(560, 315)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        width = min(self.width(), self.height() * 16 // 9)
        ratio = self.devicePixelRatioF()
        shown = self._picture.scaled(round(width * ratio), round(width * 9 / 16 * ratio), Qt.IgnoreAspectRatio,
                                     Qt.SmoothTransformation)
        shown.setDevicePixelRatio(ratio)
        painter.drawPixmap(0, 0, shown)


#: Under the Install page's Keep Washington Redskins box, for the edition chosen (the Build page's help, shorter).
REDSKINS_HELP = {
    sp.FULL: "Washington keeps the Redskins name and logo, in today's uniforms with new field art.",
    sp.LITE: "Washington stays exactly as in the original game, 2004 uniforms and field included.",
}


class HomePage(QWidget):
    """Install SOFTDRINK 2K28 with one button; everything else is behind Customize."""

    install_requested = pyqtSignal()
    have_file_requested = pyqtSignal()
    start_requested = pyqtSignal()
    cancel_requested = pyqtSignal()
    back_requested = pyqtSignal()
    change_source_requested = pyqtSignal()
    change_target_requested = pyqtSignal()
    edition_changed = pyqtSignal(str)
    redskins_changed = pyqtSignal(bool)     # hf811: Keep Washington Redskins on the Install page
    customize_requested = pyqtSignal()
    continue_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()
    play_requested = pyqtSignal()
    questions_requested = pyqtSignal()
    setup_xemu_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(32, 32, 32, 24)
        self.faces = QStackedWidget()
        self.faces.setMaximumWidth(CONTENT_WIDTH)
        self.faces.setMinimumWidth(MINIMUM_WIDTH)       # else the widest hidden face would set it
        self.faces.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        outer.addWidget(self.faces, 1, Qt.AlignTop)
        self.picture = GamePicture()
        outer.addWidget(self.picture, 0, Qt.AlignTop)
        outer.addStretch(0)
        outer.setSpacing(32)
        for name in ("start", "choose", "working", "ready"):
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(12)
            getattr(self, f"_build_{name}")(layout)
            layout.addStretch(1)
            setattr(self, f"{name}_face", page)
            self.faces.addWidget(page)
        self.set_can_play(False)
        self.show_face("start")

    def show_face(self, name: str) -> None:
        self.faces.setCurrentWidget(getattr(self, f"{name}_face"))
        self._place_picture()

    def _place_picture(self) -> None:
        """The picture belongs to the first and the last face; the questions in between need the width."""
        from_width = {self.start_face: PICTURE_FROM, self.ready_face: PICTURE_FROM_READY}.get(self.faces.currentWidget())
        shown = from_width is not None and self.picture.available and self.width() >= from_width * self.logicalDpiX() / 96
        # Very large text: the picture gives way, and the column may grow, before a button is cut off.
        need = max(button.sizeHint().width() for button in (self.install_button, self.have_file_button))
        margins = self.layout().contentsMargins()
        room = self.width() - margins.left() - margins.right() - self.layout().spacing()
        shown = shown and need <= min(TEXT_WIDTH, room * 9 // 20)
        self.picture.setVisible(shown)
        self.faces.setMaximumWidth(TEXT_WIDTH if shown else max(CONTENT_WIDTH, need))
        for index, factor in ((0, 9 if shown else 1000), (1, 11 if shown else 0), (2, 0 if shown else 1)):
            self.layout().setStretch(index, factor)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_picture()

    def event(self, event) -> bool:
        done = super().event(event)
        if event.type() == QEvent.LayoutRequest and hasattr(self, "ready_face"):      # a button's text or font changed
            self._place_picture()
        return done

    # ------------------------------------------------------------------ start
    def _build_start(self, box: QVBoxLayout) -> None:
        box.addWidget(_label("SOFTDRINK 2K28", "heroTitle"))
        box.addWidget(_label("The 2026 season for ESPN NFL 2K5: current rosters, uniforms, stadiums and rules.", "heroSubtitle"))
        box.addSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.install_button = _button("Install SOFTDRINK 2K28", "heroButton",
                                      "Choose your NFL 2K5 game file. The Studio does the rest.")
        self.install_button.clicked.connect(self.install_requested)
        row.addWidget(self.install_button)
        row.addStretch(1)
        box.addLayout(row)
        self.start_note = _label(
            f"You need your own NFL 2K5 game file (.iso or .xiso). The Studio downloads the rest ({sp.about(sp.FULL)}) and makes "
            "a new disc file. Your original file is never changed.", "cardBody")
        box.addWidget(self.start_note)
        have = QHBoxLayout()
        self.have_file_button = _button("I already have the SOFTDRINK download", "linkButton",
                                        "Choose the .2k5patch file you downloaded yourself. Nothing is downloaded then.")
        self.have_file_button.clicked.connect(self.have_file_requested)
        have.addWidget(self.have_file_button)
        have.addStretch(1)
        box.addLayout(have)
        box.addSpacing(20)
        box.addWidget(_rule())
        box.addSpacing(8)
        box.addWidget(_label("Make it your own", "sectionTitle"))
        box.addWidget(_label("Edit rosters, uniforms, stadiums, sliders and sound, or choose every option of the build "
                             "yourself.", "cardBody"))
        row = FlowLayout(spacing=12)        # a long file name or a wide font moves Continue to a line of its own
        self.customize_button = _button("Customize", "", "Show every page of the Studio.")
        self.customize_button.clicked.connect(self.customize_requested)
        row.addWidget(self.customize_button)
        self.continue_button = _button("", "linkButton")
        self.continue_button.clicked.connect(self.continue_requested)
        self.continue_button.hide()
        row.addWidget(self.continue_button)
        box.addLayout(row)
        box.addSpacing(20)
        self.help_note = _label(
            'Stuck? Read the <a href="faq">questions and answers</a>, '
            f'<a href="{update_check.ISSUES_PAGE}">report a bug</a> or '
            f'<a href="{update_check.COMMUNITY_DISCORD}">ask on the Discord</a>. All three are also in the Help menu.',
            "mutedLabel")
        self.help_note.setTextFormat(Qt.RichText)
        self.help_note.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.help_note.setAccessibleName("Community help link")
        self.help_note.linkActivated.connect(self._open_help)
        box.addWidget(self.help_note)

    def _open_help(self, link: str) -> None:
        if link == "faq":
            self.questions_requested.emit()
        else:
            QDesktopServices.openUrl(QUrl(link))

    def set_recent(self, path: Path | None) -> None:
        """Offer the game file of the last visit; None hides the offer."""
        self.continue_button.setVisible(path is not None)
        if path is not None:
            name = self.continue_button.fontMetrics().elidedText(path.name, Qt.ElideMiddle, 260)
            self.continue_button.setText(f"Continue with {name}")
            self.continue_button.setToolTip(f"Open the game file you used last time: {path}")

    # ------------------------------------------------------------------ choose
    def _build_choose(self, box: QVBoxLayout) -> None:
        box.addWidget(_label("Install SOFTDRINK 2K28", "heroTitle"))
        box.addSpacing(4)
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(14)
        grid.setColumnMinimumWidth(0, 84)
        grid.setColumnStretch(1, 1)
        self.source_value = _label()
        self.change_source_button = _button("Change…", "", "Choose another game file.")
        self.change_source_button.clicked.connect(self.change_source_requested)
        self._row(grid, 0, "Game file", self.source_value, self.change_source_button)
        editions = QVBoxLayout()
        editions.setSpacing(2)
        self.edition_group = QButtonGroup(self)
        self.edition_buttons: dict[str, QRadioButton] = {}
        self.edition_notes: dict[str, QLabel] = {}
        for edition in sp.EDITIONS.values():
            button = QRadioButton(edition.label + (" (recommended)" if edition.key == sp.FULL else ""))
            button.setAccessibleDescription(edition.description)
            button.toggled.connect(lambda on, key=edition.key: self.edition_changed.emit(key) if on else None)
            note = _label(f"{edition.description} Download: {sp.about(edition.key)}.", "mutedLabel")
            note.setContentsMargins(28, 0, 0, 8)
            self.edition_group.addButton(button)
            self.edition_buttons[edition.key], self.edition_notes[edition.key] = button, note
            editions.addWidget(button)
            editions.addWidget(note)
        # hf811 (12/31): the main button can make the Redskins too; the box picks that pack of the edition
        self.redskins_box = QCheckBox("Keep Washington Redskins")
        self.redskins_box.setAccessibleDescription("Install the edition made with Keep Washington Redskins.")
        self.redskins_box.toggled.connect(self.redskins_changed)
        self.redskins_help = _label(REDSKINS_HELP[sp.FULL], "mutedLabel")
        self.redskins_help.setContentsMargins(28, 0, 0, 0)
        editions.addSpacing(4)
        editions.addWidget(self.redskins_box)
        editions.addWidget(self.redskins_help)
        holder = QWidget()
        editions.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(editions)
        self._row(grid, 1, "Edition", holder)
        self.target_value = _label()
        self.change_target_button = _button("Change…", "", "Choose where the new disc file is saved.")
        self.change_target_button.clicked.connect(self.change_target_requested)
        self._row(grid, 2, "New disc", self.target_value, self.change_target_button)
        self.download_value = _label()
        self.download_value.setTextFormat(Qt.RichText)
        self.download_value.setOpenExternalLinks(True)
        self.download_value.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self._row(grid, 3, "Download", self.download_value)
        self.space_value = _label()
        self._row(grid, 4, "Space", self.space_value)
        box.addLayout(grid)
        # hf811 S4: a disc on a USB flash drive took people hours and looked stuck at "100%"
        self.drive_note = _label("Keep the game file and the new disc on an internal drive of this computer. On a USB flash "
                                 "drive the install is far slower and can take hours.", "mutedLabel")
        box.addWidget(self.drive_note)
        self.choose_problem = _label("", "warningNote")
        self.choose_problem.hide()
        box.addWidget(self.choose_problem)
        box.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.start_button = _button("Download and install", "primaryButton")
        self.start_button.clicked.connect(self.start_requested)
        row.addWidget(self.start_button)
        self.back_button = _button("Back")
        self.back_button.clicked.connect(self.back_requested)
        row.addWidget(self.back_button)
        row.addSpacing(12)
        self.choose_file_button = _button("I already have the file…", "linkButton",
                                          "Choose the .2k5patch file you downloaded yourself.")
        self.choose_file_button.clicked.connect(self.have_file_requested)
        row.addWidget(self.choose_file_button)
        row.addStretch(1)
        box.addLayout(row)

    @staticmethod
    def _row(grid: QGridLayout, index: int, caption: str, value: QWidget, action: QWidget | None = None) -> None:
        label = _label(caption, "fieldCaption", wrap=False)
        grid.addWidget(label, index, 0, Qt.AlignTop | Qt.AlignLeft)
        grid.addWidget(value, index, 1)
        if action is not None:
            grid.addWidget(action, index, 2, Qt.AlignTop)

    # ------------------------------------------------------------------ working
    def _build_working(self, box: QVBoxLayout) -> None:
        self.working_title = _label("Installing SOFTDRINK 2K28", "heroTitle")
        box.addWidget(self.working_title)
        box.addSpacing(8)
        self.step_labels: list[QLabel] = []
        for text in ("Download", "Check the download", "Make the new disc"):
            label = _label(text, "stepWaiting")
            self.step_labels.append(label)
            box.addWidget(label)
        box.addSpacing(8)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setRange(0, 1000)
        self.bar.setAccessibleName("Install progress")
        box.addWidget(self.bar)
        self.progress_text = _label("", "cardBody")
        self.progress_text.setAccessibleName("Install progress in words")
        box.addWidget(self.progress_text)
        box.addSpacing(8)
        row = QHBoxLayout()
        self.cancel_button = _button("Cancel")
        self.cancel_button.clicked.connect(self.cancel_requested)
        row.addWidget(self.cancel_button, 0, Qt.AlignLeft)      # its own width while the note is hidden, too
        row.addSpacing(8)
        self.cancel_note = _label("The part already downloaded is kept, so you can go on later.", "mutedLabel")
        row.addWidget(self.cancel_note, 1)
        box.addLayout(row)

    def set_step(self, index: int) -> None:
        """Mark the running step; the ones before it are done."""
        for number, label in enumerate(self.step_labels):
            label.setObjectName("stepDone" if number < index else "stepNow" if number == index else "stepWaiting")
            label.style().unpolish(label)
            label.style().polish(label)

    # ------------------------------------------------------------------ ready
    def _build_ready(self, box: QVBoxLayout) -> None:
        box.addWidget(_label("Your disc is ready", "heroTitle"))
        self.ready_path = _label("", "cardBody")
        self.ready_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.ready_path)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.play_button = _button("Play in xemu", "primaryButton")
        self.play_button.clicked.connect(self.play_requested)
        self.folder_button = _button("Open folder", "", "Open the folder that holds the new disc.")
        self.folder_button.clicked.connect(self.open_folder_requested)
        self.setup_xemu_button = _button("Set up xemu…", "", "Show the Studio where xemu is. Then it can open the new disc "
                                         "there and check the memory and BIOS settings.")
        self.setup_xemu_button.clicked.connect(self.setup_xemu_requested)
        row.addWidget(self.play_button)
        row.addWidget(self.folder_button)
        row.addWidget(self.setup_xemu_button)
        row.addStretch(1)
        box.addLayout(row)
        box.addSpacing(12)
        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(16, 14, 16, 14)
        inner.setSpacing(10)
        inner.addWidget(_label("Set these once in xemu", "sectionTitle"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(2, 1)
        self.setting_values: list[QLabel] = []
        for index, (name, value, where) in enumerate(sp.XEMU_SETTINGS[sp.FULL]):
            value_label = _label(value, "settingValue", wrap=False)
            self.setting_values.append(value_label)
            grid.addWidget(_label(name, "", wrap=False), index, 0)
            grid.addWidget(value_label, index, 1)
            grid.addWidget(_label(where, "mutedLabel"), index, 2)
        inner.addLayout(grid)
        self.settings_note = _label("", "mutedLabel")
        inner.addWidget(self.settings_note)
        box.addWidget(card)
        self.ready_note = _label("In the game, start a new franchise. The new players are already on the disc.", "cardBody")
        box.addWidget(self.ready_note)
        self.ready_details = Details("Details")
        self.ready_details_text = self.ready_details.add_text("")
        box.addWidget(self.ready_details)
        box.addWidget(_rule())
        row = QHBoxLayout()
        self.again_button = _button("Install again", "linkButton", "Make another disc from your original game file.")
        self.again_button.clicked.connect(self.install_requested)
        self.ready_customize_button = _button("Customize", "linkButton", "Show every page of the Studio.")
        self.ready_customize_button.clicked.connect(self.customize_requested)
        row.addWidget(self.again_button)
        row.addSpacing(16)
        row.addWidget(self.ready_customize_button)
        row.addStretch(1)
        box.addLayout(row)

    def set_ready(self, disc: str | Path, edition: str = sp.FULL, details: str = "") -> None:
        path = Path(disc)
        self.ready_path.setText(f"{path.name}\n{path.parent}")
        for label, (_name, value, _where) in zip(self.setting_values, sp.XEMU_SETTINGS[edition]):
            label.setText(value)
        self.ready_details_text.setText(details)
        self.ready_details.setVisible(bool(details))
        self.show_face("ready")

    def set_can_play(self, found: bool) -> None:
        """Without a known xemu the folder is the next step, and the page says how to open the disc."""
        self.play_button.setVisible(found)
        self.setup_xemu_button.setVisible(not found)
        self.settings_note.setText("Then close xemu and open it again."
                                   + (" Play in xemu checks the memory and the BIOS for you." if found else ""))
        self.folder_button.setObjectName("" if found else "primaryButton")
        self.folder_button.style().unpolish(self.folder_button)
        self.folder_button.style().polish(self.folder_button)
        self.ready_note.setText(("" if found else "In xemu, choose Machine > Load Disc and pick the new file. ")
                                + "In the game, start a new franchise. The new players are already on the disc.")
