"""Create a Play — the step-by-step playbook wizard for NFL 2K5.

Five steps a 12-year-old can follow: pick a team's playbook, lay out a formation
(templates, grid snapping, click a player to move or swap him), choose run or
pass, hand out assignments by clicking players, then finalize: the wizard
suggests outdated stock formations/plays to replace, stages everything through
the studio facade, and offers Build + Launch.  All football logic lives in
:mod:`mod_editor.core.nfl2k5_play_library`; every play is checked against the
ported retail validator before it can be staged.
"""

from __future__ import annotations

from mod_editor.gui.ux_text import failure_body

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PyQt5.QtCore import QPointF, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QCursor, QFont, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
    QMessageBox, QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
    QTableWidget, QTabWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QWizard, QWizardPage,
)

from mod_editor.core import nfl2k5_play_codec as codec
from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.core import nfl2k5_offense_concepts as _modern_catalog  # noqa: F401  (registers modern concepts)
from mod_editor.core import nfl2k5_play_rules as rules
from mod_editor.core.errors import ModEditorError, ValidationError
from mod_editor.core.nfl2k5_project_check import classic_button_words, club_words, own_plays_problem
from mod_editor.core.nfl2k5_playbook_inspector import PLAY_CAPACITY, Nfl2k5Playbook
from mod_editor.gui.play_designer_qt import FieldScene, FieldView, PlayerToken, from_scene, game_play_art, game_side, to_scene
from mod_editor.gui.play_info_panel_qt import PlayInfoPanel
from mod_editor.gui.play_rules_panel_qt import PlayRulesPanel
from mod_editor.gui.playbook_pack_dialog_qt import ask_classic, own_play_conflicts

YD = codec.YD_CM
BIG = "font-size: 15px;"
HUGE = "font-size: 20px; font-weight: 600;"


def _quiet(*_args: object) -> None:
    pass


# ---------------------------------------------------------------------------
# QB read progression: the four ordered 1-5 values every Dropback node carries
# ---------------------------------------------------------------------------
# Opcode 0x06 ("Dropback / Pass") stores five small fields; operands 1-4 are four
# ordered values in 1..5 (171 distinct tuples over the 3,225 retail Dropback
# nodes) and are the quarterback's read order.  They are editable today and no
# retail play ever set them from this studio: a wizard play inherited whatever
# the generator hard-coded.  What the four numbers select *is* a reading of the
# corpus, not a witnessed runtime behaviour, so the wizard labels them "read
# order" and never claims more.

DROPBACK_OPCODE = 0x06
READ_ORDER_SLICE = slice(1, 5)
READ_ORDER_MIN, READ_ORDER_MAX = 1, 5


def read_order_of(chain: list) -> tuple[int, int, int, int] | None:
    """The four ordered values of a chain's Dropback node, or ``None`` when the
    chain has no Dropback node (a run, a sneak, a blocker)."""

    for node in chain:
        op, vals = node[:2]
        if op == DROPBACK_OPCODE and len(vals) >= 5:
            return tuple(int(v) for v in vals[READ_ORDER_SLICE])  # type: ignore[return-value]
    return None


def with_read_order(chain: list, order: "tuple[int, ...] | list[int]", *, allow_zero: bool = False) -> list:
    """A copy of ``chain`` whose Dropback node carries ``order`` (four 1-5 values)."""

    values = [max(0 if allow_zero else READ_ORDER_MIN, min(READ_ORDER_MAX, int(v))) for v in order]
    if len(values) != 4:
        raise ValueError("a read order is four values")
    out = []
    for node in chain:
        op, vals = node[:2]
        if op == DROPBACK_OPCODE and len(vals) >= 5:
            fresh = list(vals)
            fresh[READ_ORDER_SLICE] = values
            out.append((op, fresh, *node[2:]))
        else:
            out.append((op, list(vals), *node[2:]))
    return out


#: Offensive menus use groups 0, 1 and 2 for the three audible slots.
#: All 5,013 observed retail defensive links use group 3; it also appears
#: in tutorial menus. Do not label defensive group 3 as tutorial-only.
AUDIBLE_GROUPS: tuple[tuple[str, object], ...] = (
    ("Default: the ordinary list (group 3)", None),
    ("Audible 1 (group 0)", 0),
    ("Audible 2 (group 1)", 1),
    ("Audible 3 (group 2)", 2),
    ("Group 3 (defense and tutorials)", 3),
)


@dataclass
class DesignedFormation:
    name: str
    category_index: int
    donor_formation_index: int
    positions: list[tuple[int, int]]
    kinds: list[int]
    labels: list[str]
    replace_index: int | None = None
    selector: str | None = None
    plays: list["DesignedPlay"] = field(default_factory=list)
    codes: list[int] = field(default_factory=list)           # eleven position codes (who lines up where)
    category_positions: list[int] | None = None              # codes written into the group when no stock group fits
    personnel_note: str = ""


@dataclass
class DesignedPlay:
    name: str
    play_type: str
    concept_or_scheme: str
    chains: list[lib.Chain]
    donor_play_index: int
    replace_index: int | None = None
    play_flags: int | None = None   # same-shape retail donor
    spy_slots: tuple[int, ...] = ()
    front_index: int | None = None
    option_intent: dict | None = None
    rule_label: str = ""


class CreatePlayWizard(QWizard):
    """The whole flow.  ``host`` is the studio facade (playbook_raw_body, browse_playbooks, create_*, build_iso, launch_xemu)."""

    def __init__(self, host, parent: QWidget | None = None):
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Create a Play")
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True)
        self.setOption(QWizard.HaveHelpButton, False)
        self.setMinimumSize(1380, 860)
        self.book: Nfl2k5Playbook | None = None
        self.body: bytes | None = None
        self.designed: list[DesignedFormation] = []
        self.current: DesignedFormation | None = None
        self._reference_cache: dict[tuple[str, str | None], tuple[int, int]] = {}
        #: Set by the main window: called before and after the playbook of a club is changed here.
        self.flush_build_choices: Callable[[], object] | None = None
        self.book_set_changed: Callable[[], object] | None = None
        self._classic_agreed: set[str] = set()
        self.page_team = TeamPage(self)
        self.page_formation = FormationPage(self)
        self.page_type = PlayTypePage(self)
        self.page_assign = AssignPage(self)
        self.page_finalize = FinalizePage(self)
        for page in (self.page_team, self.page_formation, self.page_type, self.page_assign, self.page_finalize):
            self.addPage(page)
        self.setButtonText(QWizard.FinishButton, "Close")

    @property
    def is_defense(self) -> bool:
        return self.page_team.family.currentData() == "defense"

    # -- own plays and the 2026 playbooks
    def modern_team(self, book: Nfl2k5Playbook) -> str | None:
        """The club of ``book`` when it is set to its 2026 playbook, which own plays cannot go into yet."""
        ask = getattr(self.host, "project_softdrink_book_set", None)
        if not callable(ask) or not callable(getattr(self.host, "use_classic_books", None)):
            return None
        try:
            state = ask()["per_team"].get(book.book_name)
        except ModEditorError:
            return None
        return book.book_name if state in ("modern", "incomplete") else None

    def agree_classic(self, book: Nfl2k5Playbook) -> bool:
        """Asked as soon as the club is chosen, before anything is designed; the change itself comes with the play."""
        team = self.modern_team(book)
        if team is None or team in self._classic_agreed:
            return True
        if not ask_classic(self, (team,), "Choose another club"):
            return False
        self._classic_agreed.add(team)
        return True

    def settle_books(self) -> str:
        """After a play is in the project: Classic for its club, asked for here unless it was agreed before."""
        clubs = own_play_conflicts(self.host)
        open_clubs = tuple(team for team in clubs if team not in self._classic_agreed)
        if open_clubs and ask_classic(self, open_clubs):
            self._classic_agreed |= set(open_clubs)
        agreed = tuple(team for team in clubs if team in self._classic_agreed)
        if agreed:
            try:
                if self.flush_build_choices is not None:
                    self.flush_build_choices()
                self.host.use_classic_books(agreed)
            except (ModEditorError, ValueError, OSError) as exc:
                QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
                return ""
            if self.book_set_changed is not None:
                self.book_set_changed()
        left = own_play_conflicts(self.host)
        if left:
            return " " + own_plays_problem(left) + f" Before you make your disc, press {classic_button_words(left)} on the Build page."
        if agreed:
            clubs = club_words(agreed)
            return (f" {clubs[:1].upper() + clubs[1:]} now use the 2004 playbook plus your own plays; all other clubs keep "
                    "theirs. To go back, press Modern on Playbooks & Plays; your own plays then leave the project.")
        return ""

    # -- helpers
    def load_book(self, book: Nfl2k5Playbook) -> None:
        if self.book is not None and (self.book.asset_id != book.asset_id or any(
                (p.play_type == "defense") != self.is_defense for f in self.designed for p in f.plays)):
            self.designed.clear()
            self.current = None
            self.page_formation.positions = []
        self.book = book
        self.body = self.host.playbook_raw_body(book.asset_id)
        self._reference_cache.clear()

    def reference_play(self, play_type: str, scheme: str | None = None) -> tuple[int, int]:
        """(donor play index, header flags) for a play of this type: a stock play of the same
        shape (dropback pass, play-action pass, handoff, draw, QB run).  The header flags
        carry the CLASS the game plays the play as; the first offensive play of a book is a
        run, and a pass staged under its header is played as a run (icons vanish, the QB
        cannot throw)."""
        assert self.book is not None and self.body is not None
        key = (play_type, scheme)
        if key not in self._reference_cache:
            self._reference_cache[key] = lib.reference_play_for(self.book, self.body, play_type, scheme)
        return self._reference_cache[key]

    def donor_play_for(self, play_type: str, scheme: str | None = None) -> int:
        return self.reference_play(play_type, scheme)[0]


# ---------------------------------------------------------------------------
# Step 1 — team
# ---------------------------------------------------------------------------

class TeamPage(QWizardPage):
    def __init__(self, wizard: CreatePlayWizard):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Step 1 — Whose playbook are we changing?")
        self.setSubTitle("Pick the team you'll play as. Your new formations and plays go into that team's playbook.")
        layout = QVBoxLayout(self)
        self.family = QComboBox()
        self.family.addItem("Offense", "offense")
        self.family.addItem("Defense (not seen in the game yet)", "defense")
        layout.addWidget(self.family)
        self.list = QListWidget()
        self.list.setStyleSheet(HUGE)
        self.list.setSpacing(4)
        layout.addWidget(self.list, 1)
        self.status = QLabel("Load your NFL 2K5 disc first (File → Open), then the 37 playbooks appear here.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        # Somebody else already did the work: a community pack is the same recipe
        # this wizard produces, so it installs into the same edit list.
        self.pack_card = QGroupBox("Already have a playbook pack?")
        card = QVBoxLayout(self.pack_card)
        card_text = QLabel(
            "A playbook pack (.2k5book) is a set of formations and plays someone shared. It carries "
            "no game data; you will see exactly which stock entries it replaces before anything is added."
        )
        card_text.setWordWrap(True)
        card_text.setStyleSheet(BIG)
        card.addWidget(card_text)
        self.install_pack_button = QPushButton("Install a playbook pack…")
        self.install_pack_button.setStyleSheet(HUGE)
        self.install_pack_button.clicked.connect(self._install_pack)
        card.addWidget(self.install_pack_button)
        self.pack_status = QLabel("")
        self.pack_status.setWordWrap(True)
        card.addWidget(self.pack_status)
        layout.addWidget(self.pack_card)

        self.list.itemSelectionChanged.connect(self.completeChanged)
        self.list.itemDoubleClicked.connect(lambda _i: self.wiz.next())
        self._books: list[Nfl2k5Playbook] = []

    def _install_pack(self) -> None:
        from mod_editor.gui.playbook_pack_dialog_qt import (
            PlaybookPackInstallDialog, choose_pack_to_open,
        )

        path = choose_pack_to_open(self)
        if path is None:
            return
        try:
            dialog = PlaybookPackInstallDialog(self.wiz.host, path, self)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
            return
        if dialog.exec_() != dialog.Accepted:
            return
        self.pack_status.setText(getattr(dialog, "result_message", "Playbook pack staged.") + self.wiz.settle_books())

    def initializePage(self) -> None:
        self.list.clear()
        self._books = []
        try:
            books = list(self.wiz.host.browse_playbooks("", _quiet))
        except Exception as exc:  # noqa: BLE001
            self.status.setText(f"Playbooks are not available yet: {exc}")
            return
        for book in sorted(books, key=lambda b: b.book_name):
            item = QListWidgetItem(f"{book.book_name}   —   {len(book.formations)} formations, {len(book.plays)} plays")
            item.setData(Qt.UserRole, book.asset_id)
            self.list.addItem(item)
            self._books.append(book)
        self.status.setText("Tip: GEN, PRACTICE and Editor are utility playbooks, not NFL teams.")

    def isComplete(self) -> bool:
        return bool(self.list.selectedItems())

    def validatePage(self) -> bool:
        items = self.list.selectedItems()
        if not items:
            return False
        asset_id = items[0].data(Qt.UserRole)
        book = next(b for b in self._books if b.asset_id == asset_id)
        if not self.wiz.agree_classic(book):
            return False
        try:
            self.wiz.load_book(book)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
            return False
        return True


# ---------------------------------------------------------------------------
# Step 2 — formation
# ---------------------------------------------------------------------------

class FormationPage(QWizardPage):
    def __init__(self, wizard: CreatePlayWizard):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Step 2 — Line them up")
        self.setSubTitle("Start from a modern template or a stock formation. Drag players (they snap to the grid), "
                         "click one to move / swap him or change his position (WR, TE, RB, FB). Green = NFL-legal.")
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        root.addLayout(left, 2)
        left.addWidget(QLabel("<b>Modern templates</b>"))
        self.templates = QListWidget()
        self.templates.setStyleSheet(BIG)
        for name, (blurb, _players) in lib.FORMATION_TEMPLATES.items():
            item = QListWidgetItem(name)
            item.setToolTip(blurb)
            self.templates.addItem(item)
        self.templates.itemClicked.connect(lambda item: self._use_template(item.text()))
        left.addWidget(self.templates, 2)
        left.addWidget(QLabel("<b>…or start from a stock formation</b>"))
        self.stock = QComboBox()
        self.stock.setStyleSheet(BIG)
        self.stock.activated.connect(self._use_stock)
        left.addWidget(self.stock)
        self.blurb = QLabel("")
        self.blurb.setWordWrap(True)
        left.addWidget(self.blurb)
        self.scene = FieldScene(True)
        self.view = FieldView(self.scene)
        root.addWidget(self.view, 4)
        right = QVBoxLayout()
        root.addLayout(right, 2)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(40)
        self.name_edit.setStyleSheet(BIG)
        self.name_edit.setPlaceholderText("Formation name (e.g. Gun Trips Rt)")
        form.addRow("Name", self.name_edit)
        self.personnel = QLabel("—")
        self.personnel.setWordWrap(True)
        form.addRow("Personnel", self.personnel)
        right.addLayout(form)
        box = QGroupBox("Selected player")
        bl = QFormLayout(box)
        self.sel_label = QLabel("click a player on the field")
        bl.addRow("Who", self.sel_label)
        self.pos_combo = QComboBox()
        self.pos_combo.setStyleSheet(BIG)
        for label, kind in lib.SKILL_CHOICES:
            self.pos_combo.addItem(label, kind)
        self.pos_combo.setToolTip("Change who plays this spot: a second RB instead of the FB, a WR instead of the TE…")
        self.pos_combo.activated.connect(self._position_changed)
        self.pos_combo.setEnabled(False)
        bl.addRow("Position", self.pos_combo)
        self.x_spin = QDoubleSpinBox(); self.x_spin.setRange(-26, 26); self.x_spin.setSingleStep(0.5); self.x_spin.setSuffix(" yd")
        self.z_spin = QDoubleSpinBox(); self.z_spin.setRange(-15, 1); self.z_spin.setSingleStep(0.5); self.z_spin.setSuffix(" yd")
        self.x_spin.valueChanged.connect(self._spin_changed)
        self.z_spin.valueChanged.connect(self._spin_changed)
        bl.addRow("Left / right", self.x_spin)
        bl.addRow("Depth (− = backfield)", self.z_spin)
        self.swap_combo = QComboBox()
        self.swap_button = QPushButton("Swap spots with…")
        self.swap_button.clicked.connect(self._swap)
        row = QHBoxLayout(); row.addWidget(self.swap_combo, 1); row.addWidget(self.swap_button)
        bl.addRow("Swap", row)
        right.addWidget(box)
        self.flip = QPushButton("Flip left ↔ right")
        self.flip.clicked.connect(self._flip)
        right.addWidget(self.flip)
        self.mug_button = QPushButton("Double A look")
        self.mug_button.clicked.connect(self._double_a)
        right.addWidget(self.mug_button)
        right.addWidget(QLabel("<b>NFL alignment check</b>"))
        self.legal = QListWidget()
        self.legal.setMaximumHeight(140)
        right.addWidget(self.legal)
        self.allow_illegal = QCheckBox("Let me use an illegal alignment anyway")
        right.addWidget(self.allow_illegal)
        right.addStretch(1)
        self.positions: list[list[float]] = []
        self.kinds: list[int] = []
        self.codes: list[int] = []
        self.labels: list[str] = []
        self.category_index = 0
        self.category_positions: list[int] | None = None
        self.note = ""
        self.warnings: list[str] = []
        self.donor_index = 0
        self.selected: int | None = None
        self._updating = False
        self._issues: list[str] = ["nothing laid out yet"]

    def initializePage(self) -> None:
        book, body = self.wiz.book, self.wiz.body
        assert book is not None and body is not None
        self.stock.clear()
        self.scene.offense = not self.wiz.is_defense
        self.templates.setVisible(not self.wiz.is_defense)
        self.mug_button.setVisible(self.wiz.is_defense)
        self.allow_illegal.setVisible(not self.wiz.is_defense)
        self.setSubTitle("Defense: choose native personnel with a stock donor, then move any of eleven players. "
                         + lib.DEFENSE_EVIDENCE if self.wiz.is_defense else "Start from a template or a stock formation.")
        for idx in (lib.defense_formations(book, body) if self.wiz.is_defense else lib.offense_formations(book, body)):
            self.stock.addItem(book.formations[idx].name, idx)
        if self.wiz.is_defense:
            preferred = next((n for n in range(self.stock.count()) if self.stock.itemText(n) == "Nickel"), 0)
            if self.stock.count():
                previous = self.stock.findData(self.donor_index)
                if not self.positions or not self.kinds or self.kinds[0] < 12 or previous < 0:
                    self._use_stock(preferred)
                    previous = preferred
                self.stock.setCurrentIndex(previous)
            return
        if not self.positions or (self.kinds and self.kinds[0] >= 12):
            self._use_template(list(lib.FORMATION_TEMPLATES)[0])
            self.templates.setCurrentRow(0)

    # -- personnel
    def _claimed(self) -> dict[int, list[int]]:
        """Groups already written by the other designs of this session."""
        return {f.category_index: list(f.category_positions) for f in self.wiz.designed
                if f.category_positions is not None and f is not self.wiz.current}

    def _take_plan(self, plan: lib.PersonnelPlan) -> None:
        self.codes = list(plan.codes)
        self.kinds = [c & 0x1F for c in plan.codes]
        self.labels = [codec.position_label(c) for c in plan.codes]
        self.category_index = plan.category_index
        self.category_positions = None if plan.category_positions is None else list(plan.category_positions)
        self.note = plan.note
        self.warnings = list(plan.warnings)
        self.donor_index = lib.donor_for_personnel(self.wiz.book, self.wiz.body, plan)
        self._show_personnel()

    def _show_personnel(self) -> None:
        text = ", ".join(self.labels if self.wiz.is_defense else self.labels[6:]) + "   -   " + self.note
        if self.warnings:
            text += "\n⚠ " + " ".join(self.warnings)
        self.personnel.setText(text)

    def _replan(self) -> None:
        """Re-rank the depth-chart codes and find the group that fields this mix."""
        xs = [p[0] for p in self.positions]
        codes = lib.ranked_codes(self.kinds, xs)
        try:
            plan = lib.resolve_personnel(self.wiz.book, self.wiz.body, codes, self._claimed())
        except ValueError as exc:
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
            return
        old_selected = self.selected
        self.positions = [self.positions[plan.slot_order[s]] for s in range(11)]
        self._take_plan(plan)
        self._refresh()
        if old_selected is not None:
            self._select(plan.slot_order.index(old_selected))

    def _position_changed(self, combo_index: int) -> None:
        if self.selected is None or self.selected not in lib.SKILL_SLOTS:
            return
        kind = self.pos_combo.itemData(combo_index)
        if kind is None or self.kinds[self.selected] == kind:
            return
        self.kinds[self.selected] = int(kind)
        self._replan()

    # -- sources
    def _use_template(self, name: str) -> None:
        blurb, players = lib.FORMATION_TEMPLATES[name]
        fit = lib.fit_template(self.wiz.book, self.wiz.body, players, self._claimed())
        self.positions = [[float(x), float(z)] for x, z in fit.slot_positions]
        self.codes = list(fit.codes)
        self.kinds = list(fit.slot_kinds)
        self.labels = list(fit.labels)
        self.category_index = fit.category_index
        self.category_positions = None if fit.category_positions is None else list(fit.category_positions)
        self.note = fit.note
        self.warnings = list(fit.warnings)
        self.donor_index = fit.donor_formation_index
        self.name_edit.setText(name[:40])
        self._show_personnel()
        self.blurb.setText(blurb)
        self._refresh()

    def _use_stock(self, combo_index: int) -> None:
        idx = self.stock.itemData(combo_index)
        rec = lib.formation_record(self.wiz.body, idx)
        self.category_index = lib.formation_category(self.wiz.body, idx)
        self.donor_index = idx
        self.codes = list(lib.category_positions(self.wiz.body, self.category_index))
        self.kinds = [c & 0x1F for c in self.codes]
        self.labels = [codec.position_label(c) for c in self.codes]
        self.category_positions = None
        self.note = f"stock group “{self.wiz.book.categories[self.category_index].name}”"
        if self.wiz.is_defense:
            info = lib.defense_personnel(self.wiz.book, self.wiz.body, idx)
            self.note = (f"Native personnel row {info['category_index']}, CPU category {info['category_code']}. "
                         f"Shared by {len(info['category_users'])} formation(s); kept unchanged.")
        self.warnings = []
        self.positions = [[float(s.x[0]), float(s.z[0])] for s in rec.slots]
        self.name_edit.setText(f"{self.wiz.book.formations[idx].name} v2"[:40])
        self._show_personnel()
        self.blurb.setText(f"Started from stock “{self.wiz.book.formations[idx].name}”.")
        self._refresh()

    # -- field
    def _refresh(self) -> None:
        self.scene.set_tokens([(x, z) for x, z in self.positions], self.labels, True, self._moved, self._select)
        self.swap_combo.clear()
        for s in range(11):
            self.swap_combo.addItem(f"{self.labels[s]} (slot {s})", s)
        self._legality()
        self.completeChanged.emit()

    def _select(self, slot: int) -> None:
        self.selected = slot
        self.scene.highlight(slot)
        self._updating = True
        self.sel_label.setText(f"{self.labels[slot]}  (slot {slot})")
        self.x_spin.setValue(self.positions[slot][0] / YD)
        self.z_spin.setValue(self.positions[slot][1] / YD)
        skill = slot in lib.SKILL_SLOTS and not self.wiz.is_defense
        self.pos_combo.setEnabled(skill)
        if skill:
            row = next((k for k in range(self.pos_combo.count()) if self.pos_combo.itemData(k) == self.kinds[slot]), 0)
            self.pos_combo.setCurrentIndex(row)
        self._updating = False

    def _moved(self, slot: int) -> None:
        x, z = from_scene(self.scene.tokens[slot].pos())
        self.positions[slot] = [x, z]
        if slot == self.selected:
            self._select(slot)
        self._legality()

    def _spin_changed(self, _v: float) -> None:
        if self._updating or self.selected is None:
            return
        self.positions[self.selected] = [self.x_spin.value() * YD, self.z_spin.value() * YD]
        self.scene.tokens[self.selected].setPos(to_scene(*self.positions[self.selected]))
        self._legality()

    def _swap(self) -> None:
        if self.selected is None:
            return
        other = self.swap_combo.currentData()
        if other is None or other == self.selected:
            return
        self.positions[self.selected], self.positions[other] = self.positions[other], self.positions[self.selected]
        self._refresh()
        self._select(self.selected)

    def _flip(self) -> None:
        for p in self.positions:
            p[0] = -p[0]
        self._refresh()

    def _double_a(self) -> None:
        try:
            self.positions = [list(p) for p in lib.double_a_positions(self.wiz.book, self.wiz.body, self.donor_index)]
            self.name_edit.setText("SD Double A EXPERIMENTAL")
            self._refresh()
        except ValueError as exc:
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))

    def _legality(self) -> None:
        slots = [codec.FormationSlot(0, codec.NO_MIRROR, 3, [int(round(x))] * 3, [int(round(z))] * 3) for x, z in self.positions]
        self._issues = codec.formation_legality(slots, self.codes, not self.wiz.is_defense)
        self.legal.clear()
        if not self._issues:
            it = QListWidgetItem("Legal ✔")
            it.setForeground(QBrush(QColor("#2e7d32")))
            self.legal.addItem(it)
        for issue in self._issues:
            it = QListWidgetItem(issue)
            it.setForeground(QBrush(QColor("#c62828")))
            self.legal.addItem(it)
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        return bool(self.positions) and (not self._issues or (not self.wiz.is_defense and self.allow_illegal.isChecked()))

    def validatePage(self) -> bool:
        name = self.name_edit.text().strip() or "Custom"
        current = DesignedFormation(
            name=name, category_index=self.category_index, donor_formation_index=self.donor_index,
            positions=[(int(round(x)), int(round(z))) for x, z in self.positions],
            kinds=list(self.kinds), labels=list(self.labels),
            codes=list(self.codes), category_positions=None if self.category_positions is None else list(self.category_positions),
            personnel_note=self.note,
        )
        # Re-entering this page for the same design keeps its plays.
        cur = self.wiz.current
        if cur is not None and cur.positions == current.positions and cur.name == name and cur.codes == current.codes:
            return True
        self.wiz.current = current
        self.wiz.designed.append(current)
        return True


# ---------------------------------------------------------------------------
# Step 3 — play type
# ---------------------------------------------------------------------------

class PlayTypePage(QWizardPage):
    def __init__(self, wizard: CreatePlayWizard):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Step 3 — Run or pass?")
        self.setSubTitle("Pick the kind of play. The next step fills in every player's job automatically; you can change any of them.")
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        root.addLayout(left, 1)
        self.radios: dict[str, QRadioButton] = {}
        for key, label, tip in (
            ("pass", "Pass", "drop back and throw"),
            ("pa_pass", "Play-action pass", "fake the handoff, then throw"),
            ("run", "Run", "hand off (dive, zone, power, toss, draw…)"),
            ("sneak", "QB sneak / Tush push", "QB follows the center, backs push"),
            ("keeper", "QB keeper", "QB keeps it around the edge"),
            ("option", "Option reads", "speed option and plays where the quarterback reads one defender"),
            ("reverse", "Reverse", "handoff to the back, who hands to a receiver going the other way"),
            ("flea", "Flea flicker", "hand off, the back pitches it back, the QB throws deep (retail script)"),
        ):
            rb = QRadioButton(label)
            rb.setStyleSheet(HUGE)
            rb.setToolTip(tip)
            rb.toggled.connect(self._refresh_options)
            self.radios[key] = rb
            left.addWidget(rb)
        self.radios["pass"].setChecked(True)
        left.addStretch(1)
        right = QVBoxLayout()
        root.addLayout(right, 1)
        self.concept_box = QGroupBox("Pass concept")
        cl = QVBoxLayout(self.concept_box)
        self.concepts = QListWidget()
        self.concepts.setStyleSheet(BIG)
        for name, con in lib.PASS_CONCEPTS.items():
            separator = ": " if name in lib.SCREEN_CONCEPTS else " — "
            it = QListWidgetItem(f"{name}{separator}{con['blurb']}")
            it.setData(Qt.UserRole, name)
            self.concepts.addItem(it)
        self.concepts.setCurrentRow(0)
        cl.addWidget(self.concepts)
        right.addWidget(self.concept_box)
        self.run_box = QGroupBox("Run scheme")
        rl = QFormLayout(self.run_box)
        self.schemes = QListWidget()
        self.schemes.setStyleSheet(BIG)
        for name, sch in lib.RUN_SCHEMES.items():
            it = QListWidgetItem(f"{name} — {sch['blurb']}")
            it.setData(Qt.UserRole, name)
            self.schemes.addItem(it)
        self.schemes.setCurrentRow(0)
        rl.addRow(self.schemes)
        self.direction = QComboBox()
        for d in ("left", "middle", "right"):
            self.direction.addItem(d.title(), d)
        self.direction.setCurrentIndex(2)
        rl.addRow("Direction", self.direction)
        self.carrier = QComboBox()
        rl.addRow("Ball carrier", self.carrier)
        self.direct_snap = QCheckBox("Snap straight to the carrier (wildcat)")
        rl.addRow(self.direct_snap)
        self.reverse_to = QComboBox()
        rl.addRow("Reverse to", self.reverse_to)
        right.addWidget(self.run_box)
        self.defense_box = QGroupBox("Defense (not seen in the game yet)")
        dl = QVBoxLayout(self.defense_box)
        self.coverages = QComboBox()
        dl.addWidget(self.coverages)
        self.defense_note = QLabel("Spot coverages, retail exchanges and replacement pressures. " + lib.SPY_NOTICE)
        self.defense_note.setWordWrap(True)
        dl.addWidget(self.defense_note)
        right.addWidget(self.defense_box)
        self.fake_box = QGroupBox("Play action")
        fl = QFormLayout(self.fake_box)
        self.fake_to = QComboBox()
        fl.addRow("Fake handoff to", self.fake_to)
        right.addWidget(self.fake_box)
        self._make_screen_options(right)
        self._make_option_options(right)
        right.addStretch(1)

    def _make_option_options(self, layout):
        self.option_box = QGroupBox("Option reads (not seen in the game yet)")
        form = QFormLayout(self.option_box)
        self.option_preset = QComboBox()
        self.option_preset.addItems(lib.OPTION_PRESETS)
        form.addRow("Preset", self.option_preset)
        self.option_side = QComboBox()
        self.option_side.addItem("Strong (stock left)", False)
        self.option_side.addItem("Weak (stock right)", True)
        form.addRow("Run side", self.option_side)
        self.option_back = QComboBox()
        form.addRow("Pitch / run back", self.option_back)
        self.option_defense = QComboBox()
        form.addRow("Expected opponent test formation", self.option_defense)
        self.option_read = QSpinBox(); self.option_read.setRange(0, 10); self.option_read.setValue(2)
        self.option_read.setPrefix("Opponent slot ")
        form.addRow("Intended read defender", self.option_read)
        self.option_receiver = QComboBox()
        form.addRow("RPO quick slant receiver", self.option_receiver)
        note = QLabel(lib.OPTION_NOTICE + " Native I formations, or Shotgun with a back for Zone read and RPO. "
            "Speed option keeps stock supporting blocks. With Read option mesh controls, "
            "the QB holds for one second and the back approaches beside him. Hold snap "
            "through the window to keep; release or do nothing to give. On an RPO, hold "
            "snap and press the named receiver to throw. Watch the edge marked by the "
            "snap-button icon. The selected defender is not guaranteed to remain unblocked. "
            "Without Read option controls on the Build page, the play runs with the original game's own steps. "
            "Not seen in the game yet.")
        note.setWordWrap(True); form.addRow(note)
        layout.addWidget(self.option_box)
        for combo in (self.option_preset, self.option_side, self.option_back, self.option_defense, self.option_receiver):
            combo.currentIndexChanged.connect(lambda _i: self.completeChanged.emit())
        self.option_read.valueChanged.connect(lambda _i: self.completeChanged.emit())
        self.option_problem = QLabel()
        self.option_problem.setWordWrap(True)
        form.addRow(self.option_problem)
        self.option_preset.currentIndexChanged.connect(self._option_controls)
        self._option_controls()
        self.option_box.hide()

    def _option_controls(self, *_args):
        preset = self.option_preset.currentText()
        read = preset != lib.OPTION_PRESETS[0]
        self.option_defense.setEnabled(read)
        self.option_read.setEnabled(read)
        self.option_receiver.setEnabled(preset == lib.OPTION_PRESETS[2])
        self.option_read.setValue(6 if preset == lib.OPTION_PRESETS[2] else 2)

    def option_design(self):
        cur = self.wiz.current
        if any(not p.option_intent for f in self.wiz.designed for p in f.plays):
            raise ValueError("Stage the existing designs first, then open a separate wizard for option presets")
        rec = lib.formation_record(self.wiz.body, cur.donor_formation_index)
        actual = [(s.x[0], s.z[0]) for s in rec.slots]
        if list(cur.positions) != actual or cur.category_positions is not None:
            raise ValueError("Option presets keep the native formation. Restore its stock positions and personnel first.")
        return lib.make_option_design(self.wiz.book, self.wiz.body, cur.donor_formation_index,
            self.option_preset.currentText(), weak=self.option_side.currentData(),
            back_slot=self.option_back.currentData(), opponent_formation_index=self.option_defense.currentData(),
            read_slot=self.option_read.value(), receiver_slot=self.option_receiver.currentData())

    def _make_screen_options(self, layout: QVBoxLayout) -> None:
        self.screen_box = QGroupBox("Screen (not seen in the game yet)")
        form = QFormLayout(self.screen_box)
        self.screen_receiver = QComboBox()
        form.addRow("Intended receiver", self.screen_receiver)
        self.screen_side = QComboBox()
        self.screen_side.addItem("Left", -1)
        self.screen_side.addItem("Right", 1)
        form.addRow("Release side", self.screen_side)
        self.screen_level = QComboBox()
        for label, level in (("Retail timing", "Retail"), ("A: Longer line hold", "A"),
                             ("B: Shallower QB drop", "B"), ("C: Explicit pass delay", "C"),
                             ("D: Combine A, B and C", "D")):
            self.screen_level.addItem(label, level)
        self.screen_level.setCurrentIndex(4)
        form.addRow("Timing starting point", self.screen_level)
        self.screen_hold = QDoubleSpinBox()
        self.screen_hold.setRange(0.1, 6.3); self.screen_hold.setSingleStep(0.1)
        self.screen_hold.setDecimals(1); self.screen_hold.setSuffix(" seconds")
        form.addRow("Line hold before release", self.screen_hold)
        self.screen_drop = QDoubleSpinBox()
        self.screen_drop.setRange(0, 20); self.screen_drop.setSingleStep(1)
        self.screen_drop.setSuffix(" yards")
        form.addRow("Nominal QB drop", self.screen_drop)
        self.screen_delay = QDoubleSpinBox()
        self.screen_delay.setRange(0, 6.3); self.screen_delay.setSingleStep(0.1)
        self.screen_delay.setDecimals(1); self.screen_delay.setSuffix(" seconds")
        self.screen_delay.setSpecialValueText("Retail default timer")
        form.addRow("Pass delay", self.screen_delay)
        note = QLabel("Three linemen hold, release, then block. Two keep protecting. "
                      "A zero pass delay uses the retail timer; it does not mean an immediate throw. "
                      "The QB looks at the chosen slot first, but may choose another receiver. "
                      "WR and TE screens adapt the HB sequence and need separate play tests.")
        note.setWordWrap(True)
        form.addRow(note)
        layout.addWidget(self.screen_box)
        self.screen_level.currentIndexChanged.connect(self._screen_timing)
        self.concepts.currentItemChanged.connect(self._screen_options)
        self.screen_receiver.currentIndexChanged.connect(lambda _i: self.completeChanged.emit())
        self._screen_timing()
        self.screen_box.hide()

    def _screen_timing(self, *_args: object) -> None:
        settings = lib.screen_preset("HB", level=self.screen_level.currentData())
        self.screen_hold.setValue(settings.hold_seconds)
        self.screen_drop.setValue(settings.drop_yards)
        self.screen_delay.setValue(settings.pass_delay)

    def _screen_options(self, *_args: object) -> None:
        if not hasattr(self, "screen_box"):
            return
        item = self.concepts.currentItem()
        concept = item.data(Qt.UserRole) if item else None
        active = concept in lib.SCREEN_CONCEPTS and self.play_type() in ("pass", "pa_pass")
        self.screen_box.setVisible(active)
        previous = self.screen_receiver.currentData()
        self.screen_receiver.blockSignals(True)
        self.screen_receiver.clear()
        cur = self.wiz.current
        if active and cur is not None:
            kind = {"HB": lib.HB, "WR": lib.WR, "TE": lib.TE}[lib.SCREEN_CONCEPTS[concept]]
            for slot in range(6, 11):
                if cur.kinds[slot] == kind:
                    self.screen_receiver.addItem(f"{cur.labels[slot]} (assignment slot {slot})", slot)
            index = self.screen_receiver.findData(previous)
            if index >= 0:
                self.screen_receiver.setCurrentIndex(index)
        self.screen_receiver.blockSignals(False)
        self.screen_box.setToolTip("Choose Pass and a formation containing the receiver's position.")
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        if self.play_type() == "option":
            try:
                self.option_design()
                self.option_problem.clear()
                return True
            except (ValueError, TypeError, IndexError) as exc:
                self.option_problem.setText(str(exc))
                return False
        item = self.concepts.currentItem()
        if (item and item.data(Qt.UserRole) in lib.SCREEN_CONCEPTS
                and self.play_type() in ("pass", "pa_pass")):
            return self.play_type() == "pass" and self.screen_receiver.currentData() is not None
        return super().isComplete()

    def initializePage(self) -> None:
        cur = self.wiz.current
        assert cur is not None
        self.setTitle("Step 3 - Choose coverage or pressure" if self.wiz.is_defense else "Step 3 - Run or pass?")
        for rb in self.radios.values():
            rb.setVisible(not self.wiz.is_defense)
        existing = [p for f in self.wiz.designed for p in f.plays]
        for kind, rb in self.radios.items():
            rb.setEnabled(not existing or (kind == 'option') == bool(existing[0].option_intent))
        if existing and existing[0].option_intent:
            self.radios['option'].setChecked(True)
        elif existing and self.radios['option'].isChecked():
            self.radios['pass'].setChecked(True)
        self.coverages.clear()
        if self.wiz.is_defense:
            for preset in lib.DEFENSE_PRESETS:
                try:
                    lib.make_defense_design(self.wiz.book, self.wiz.body, cur.donor_formation_index, preset)
                except ValueError:
                    continue
                self.coverages.addItem(preset)
        for combo in (self.carrier, self.reverse_to, self.fake_to):
            combo.clear()
        for s in range(11):
            if cur.kinds[s] in (lib.HB, lib.FB, lib.WR, lib.TE):
                self.carrier.addItem(f"{cur.labels[s]} (slot {s})", s)
            if cur.kinds[s] in (lib.HB, lib.FB):
                self.fake_to.addItem(f"{cur.labels[s]} (slot {s})", s)
            if cur.kinds[s] in (lib.WR, lib.TE):
                self.reverse_to.addItem(f"{cur.labels[s]} (slot {s})", s)
        self.option_back.clear(); self.option_receiver.clear(); self.option_defense.clear()
        for slot in (9, 10):
            if cur.kinds[slot] in lib.BACK_KINDS:
                self.option_back.addItem(f"{cur.labels[slot]} (assignment slot {slot})", slot)
        self.option_back.setCurrentIndex(self.option_back.findData(10))
        for slot in (6, 7, 8):
            if cur.kinds[slot] in (lib.WR, lib.TE):
                self.option_receiver.addItem(f"{cur.labels[slot]} (assignment slot {slot})", slot)
        self.option_receiver.setCurrentIndex(self.option_receiver.findData(7))
        if self.wiz.book is not None:
            for f in self.wiz.book.formations:
                try:
                    lib.opponent_signature(self.wiz.book, self.wiz.body, f.index)
                except ValueError:
                    continue
                self.option_defense.addItem(f.name, f.index)
        self._refresh_options()

    def play_type(self) -> str:
        if self.wiz.is_defense:
            return "defense"
        return next(k for k, rb in self.radios.items() if rb.isChecked())

    def _refresh_options(self, *_a: object) -> None:
        if not hasattr(self, "fake_box"):
            return
        t = self.play_type()
        self.defense_box.setVisible(t == "defense")
        self.concept_box.setVisible(t in ("pass", "pa_pass"))
        self.run_box.setVisible(t in ("run", "keeper", "sneak", "reverse"))
        self.fake_box.setVisible(t == "pa_pass")
        self.schemes.setVisible(t == "run")
        self.reverse_to.setVisible(t == "reverse")
        self.carrier.setVisible(t in ("run", "reverse"))
        self.direct_snap.setVisible(t == "run")
        self._screen_options()
        if hasattr(self, "option_box"):
            self.option_box.setVisible(t == "option")

    def build_spec(self) -> tuple[lib.PlaySpec, str]:
        cur = self.wiz.current
        assert cur is not None
        t = self.play_type()
        if t == "option":
            return lib.PlaySpec("", "option", list(cur.positions), list(cur.kinds), {}), self.option_preset.currentText()
        if t == "defense":
            return lib.PlaySpec("", "defense", list(cur.positions), list(cur.kinds), {}), self.coverages.currentText()
        concept = self.concepts.currentItem().data(Qt.UserRole) if self.concepts.currentItem() else "4 Verts"
        scheme = self.schemes.currentItem().data(Qt.UserRole) if self.schemes.currentItem() else "Inside Zone"
        sch = lib.RUN_SCHEMES.get(scheme, {})
        spec = lib.PlaySpec(
            name="", play_type=t, positions=list(cur.positions), kinds=list(cur.kinds), assignments={},
            carrier_slot=self.carrier.currentData() if t in ("run", "reverse") else self.fake_to.currentData(),
            handoff_kind=(sch.get("kind") or 0) if t == "run" else 0,
            run_direction=self.direction.currentData() or "right",
            reverse_slot=self.reverse_to.currentData() if t == "reverse" else None,
            direct_snap=self.direct_snap.isChecked() if t == "run" else False,
        )
        if concept in lib.SCREEN_CONCEPTS and t in ("pass", "pa_pass"):
            spec.screen = lib.ScreenPreset(
                lib.SCREEN_CONCEPTS[concept], self.screen_receiver.currentData(),
                self.screen_side.currentData(), self.screen_hold.value(),
                self.screen_drop.value(), self.screen_delay.value(),
            )
        lib.default_assignments(spec, concept=concept, scheme=scheme if t == "run" else None)
        current = spec.assignments.get(spec.carrier_slot) if spec.carrier_slot is not None else None
        if t == "pa_pass" and spec.carrier_slot is not None and (current is None or current.kind != "custom"):
            spec.assignments[spec.carrier_slot] = lib.PlayerAssignment("fake_carry")
        label = concept if t in ("pass", "pa_pass") else (scheme if t == "run" else t)
        return spec, label


# ---------------------------------------------------------------------------
# Step 4 — assignments
# ---------------------------------------------------------------------------

RUN_TYPES = ("run", "sneak", "keeper", "reverse")


class DrawScene(FieldScene):
    """A field where dragging from a player draws his route (or the carrier's path);
    a plain click opens his job menu."""

    def __init__(self, on_click: Callable[[int], None], on_drawn: Callable[[int, list], None],
                 can_draw: Callable[[int], bool]):
        super().__init__(True)
        self.on_click = on_click
        self.on_drawn = on_drawn
        self.can_draw = can_draw
        self._slot: int | None = None
        self._pts: list[tuple[float, float]] = []
        self._path = None

    def token_at(self, pos: QPointF):
        for tok in self.tokens.values():
            if (tok.pos() - pos).manhattanLength() <= PlayerToken.RADIUS * 1.8:
                return tok
        return None

    def mousePressEvent(self, event):
        tok = self.token_at(event.scenePos()) if event.button() == Qt.LeftButton else None
        if tok is None:
            super().mousePressEvent(event)
            return
        self._slot = tok.slot
        self._pts = [from_scene(tok.pos())]
        event.accept()

    def mouseMoveEvent(self, event):
        if self._slot is None:
            super().mouseMoveEvent(event)
            return
        if not self.can_draw(self._slot):
            return
        self._pts.append(from_scene(event.scenePos()))
        path = QPainterPath(to_scene(*self._pts[0]))
        for x, z in self._pts[1:]:
            path.lineTo(to_scene(x, z))
        if self._path is None:
            pen = QPen(QColor("#ff8a65"), 2.5, Qt.DashLine)
            pen.setCosmetic(True)
            self._path = self.addPath(path, pen)
            self._path.setZValue(5)
        else:
            self._path.setPath(path)

    def mouseReleaseEvent(self, event):
        if self._slot is None:
            super().mouseReleaseEvent(event)
            return
        slot, pts = self._slot, self._pts
        self._slot, self._pts = None, []
        if self._path is not None:
            self.removeItem(self._path)
            self._path = None
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
        if length < 1.5 * YD or not self.can_draw(slot):
            self.on_click(slot)
        else:
            self.on_drawn(slot, pts)
        event.accept()

    def finish_drawing(self, slot: int, points_cm: list[tuple[float, float]]) -> None:
        """Programmatic equivalent of a drag (tests / scripts)."""
        self.on_drawn(slot, list(points_cm))


class AssignPage(QWizardPage):
    def __init__(self, wizard: CreatePlayWizard):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Step 4 — Give everyone a job")
        self.setSubTitle("Drag from a player to DRAW his route (or the ball carrier's path). Click him for a menu of "
                         "routes, blocks, carries, lead blocks and fakes. The play is checked against the game's rules as you go.")
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs)
        assignments_tab = QWidget()
        root = QHBoxLayout(assignments_tab)
        self.tabs.addTab(assignments_tab, 'Assignments')
        self.scene = DrawScene(self._menu_for, self._drawn, self._can_draw)
        self.view = FieldView(self.scene)
        root.addWidget(self.view, 4)
        side = QVBoxLayout()
        root.addLayout(side, 2)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(40)
        self.name_edit.setStyleSheet(BIG)
        form.addRow("Play name", self.name_edit)
        side.addLayout(form)
        side.addWidget(QLabel("<b>Jobs</b> (click a player on the field or in this list to change)"))
        self.jobs = QListWidget()
        self.jobs.setStyleSheet(BIG)
        self.jobs.itemClicked.connect(lambda item: self._menu_for(item.data(Qt.UserRole)))
        side.addWidget(self.jobs, 1)
        self.mirror_preview = QCheckBox("Mirror defense preview")
        self.mirror_preview.toggled.connect(lambda _checked: self._refresh() if self.spec is not None else None)
        side.addWidget(self.mirror_preview)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        side.addWidget(self.status)
        self.add_button = QPushButton("Add this play and design another in this formation")
        self.add_button.setStyleSheet(BIG)
        self.add_button.clicked.connect(self._add_and_continue)
        side.addWidget(self.add_button)
        hint = QLabel("✏ Drawing: press on a receiver, drag the route, let go. The game runs up to three moves "
                      "(stems, 30/45/60° breaks in, 45° out, ins/outs, comebacks) — what it will run shows in white.\n"
                      "A back straight behind the quarterback has to run around him if his first move goes straight up.\n"
                      "Next ➜ adds this play and goes to Finalize. Use “Back” twice to lay out another formation.")
        hint.setWordWrap(True)
        side.addWidget(hint)
        self.option_design: lib.OptionDesign | None = None
        self._option_error: str | None = None
        self.defense_design: lib.DefenseDesign | None = None
        self.spec: lib.PlaySpec | None = None
        self.label = ""
        self.scheme: str | None = None
        self.concept: str | None = None
        self._error: str | None = None
        self._raw: dict[int, list[tuple[float, float]]] = {}
        self.rule_application: rules.RuleApplication | None = None
        self._rule_replaced_slots: set[int] = set()
        self.rules_panel = PlayRulesPanel(self._apply_retail_rules, self._reset_rules)
        self.info_panel = PlayInfoPanel()
        self.tabs.addTab(self.rules_panel, 'Rules library')
        self.tabs.addTab(self.info_panel, 'Info')

    def initializePage(self) -> None:
        self.rule_application = None
        self._rule_replaced_slots.clear()
        self.spec, self.label = self.wiz.page_type.build_spec()
        self.defense_design = None
        self.option_design = None
        self._option_error = None
        if self.spec.play_type == "option":
            try:
                self.option_design = self.wiz.page_type.option_design()
            except (ValueError, TypeError, IndexError) as exc:
                self._option_error = str(exc)
        self.mirror_preview.setVisible(self.spec.play_type == "defense")
        if self.spec.play_type == "defense":
            self.defense_design = lib.make_defense_design(self.wiz.book, self.wiz.body,
                                                         self.wiz.current.donor_formation_index, self.label)
            if self.label == "Double A Show EXPERIMENTAL":
                self.wiz.current.positions = lib.double_a_positions(self.wiz.book, self.wiz.body, self.wiz.current.donor_formation_index)
                self.wiz.current.name = "SD Double A EXPERIMENTAL"
            self.scene.offense = False
            self.setSubTitle("Click any of eleven defenders for man, zone, rush, paired exchange or Spy. " + lib.SPY_NOTICE)
        self.scheme = self.label if self.spec.play_type == "run" else None
        self.concept = self.label if self.spec.play_type in ("pass", "pa_pass") else None
        self._raw = {}
        cur = self.wiz.current
        n = len(cur.plays) + 1
        self.name_edit.setText(f"{self.label} {n}"[:40] if self.spec.play_type != "run" else f"{self.spec.run_direction.title()} {self.label}"[:40])
        self.scene.set_tokens([(float(x), float(z)) for x, z in cur.positions], cur.labels, False, lambda _s: None, lambda _s: None)
        self.rules_panel.set_book(self.wiz.book, self.wiz.body)
        self._refresh()

    def _chains(self) -> list[lib.Chain]:
        if self.rule_application is not None:
            return self.rule_application.chains
        if self.option_design is not None:
            return self.option_design.chains
        if self.defense_design is not None:
            return self.defense_design.chains
        return self._past_the_quarterback(lib.build_chains(self.spec, self.scheme))

    def _past_the_quarterback(self, chains: list[lib.Chain]) -> list[lib.Chain]:
        """A back straight behind the quarterback goes to the flat at 45 degrees first, as the original plays send him.

        ``back_flat_chain`` leads a deep back straight up, here into the quarterback's back; in the game he ran around
        him and lost his way (12/27). The new leg ends at the same depth."""
        spec = self.spec
        if spec.play_type not in ("pass", "pa_pass"):
            return chains
        qb = spec.kinds.index(lib.QB)
        for slot, a in spec.assignments.items():
            x, z = spec.positions[slot]
            if (a.kind == "route" and a.route == "Flat" and spec.kinds[slot] in lib.BACK_KINDS
                    and abs(x - spec.positions[qb][0]) < YD and z < spec.positions[qb][1]
                    and [(op, vals[0]) for op, vals in chains[slot][1:]] == [(0x12, 0), (0x12, 5)]):
                up = chains[slot][1][1][2] / YD
                chains[slot] = [chains[slot][0], lib.seg(6, up / math.cos(math.radians(45))), chains[slot][2]]
        return chains

    def _refresh(self) -> None:
        if self.rule_application is not None:
            self._refresh_rules()
            return
        cur = self.wiz.current
        if self.spec.play_type == "option":
            self._refresh_option()
            return
        chains = self._chains()
        if self.defense_design is not None:
            self._refresh_defense()
            return
        self.scene.clear_art()
        faint = QColor(255, 138, 101, 110)
        for s, pts in self._raw.items():
            segs = [codec.ArtSegment([(x, z) for x, z in pts], style="dashed")]
            self.scene.draw_art(segs, faint)
        for s in range(11):
            x0, z0 = cur.positions[s]
            nodes = [codec.Node(op, 0, list(vals)) for op, vals in chains[s]]
            segs = game_play_art(nodes, (float(x0), float(z0)))
            if self.spec.screen and self.spec.assignments[s].kind == "screen_receiver":
                # Show the proved behind-line endpoint band; lateral movement needs gameplay.
                _x, endpoint_z = lib.screen_endpoint(x0, x0)
                segs = [codec.ArtSegment([(-1798.32, endpoint_z), (1798.32, endpoint_z)], style="dashed"),
                        codec.ArtSegment([(x0, z0), (x0, endpoint_z)], style="dashed", end_marker="arrow")]
            self.scene.draw_art(segs, QColor("#ffd54f") if s == self.spec.carrier_slot else QColor("#ffffff"))
        self.jobs.clear()
        for s in range(11):
            it = QListWidgetItem(f"{cur.labels[s]}: {self._describe(s)}")
            it.setData(Qt.UserRole, s)
            self.jobs.addItem(it)
        donor, flags = self.wiz.reference_play(self.spec.play_type, self.scheme)
        _donor_flags, donor_chains = lib.play_chains(self.wiz.body, donor)
        self._error = lib.validate_chains(flags, donor_chains, chains)
        screen_note = ""
        if self.spec.screen:
            from mod_editor.core.nfl2k5_formation_play_writer import NODE_CAPACITY, authored_node_cost
            cost = authored_node_cost(chains)
            staged = sum(authored_node_cost(p.chains) for f in self.wiz.designed for p in f.plays)
            remaining = NODE_CAPACITY - self.wiz.book.node_count - staged
            if cost > remaining:
                self._error = f"This screen needs {cost} nodes, with {remaining} remaining in this design."
            screen_note = (f"{cost} nodes ({cost * 8} bytes); "
                           f"{remaining} available before this play. Receiver: assignment slot "
                           f"{self.spec.screen.receiver_slot}. Dashed guide: endpoint 1.5 yards behind "
                           "the line, bounded laterally to 19 2/3 yards unless already outside. "
                           "The guide does not predict lateral travel, arrival time or a catch.")
        if self._error:
            self.status.setText("✖ " + self._error)
            self.status.setStyleSheet("color:#c62828;" + BIG)
        else:
            self.status.setText("The play passes the data checks. " + screen_note if self.spec.screen
                                else "✔ The game accepts this play.")
            self.status.setStyleSheet("color:#2e7d32;" + BIG)
        self.completeChanged.emit()

    def _apply_retail_rules(self, bundle: rules.RuleBundle) -> str:
        if self.spec is None:
            raise ValidationError('Choose a formation and play type first.')
        family = (bundle.play_flags >> 6) & 7
        if (family == 1) != self.wiz.is_defense:
            raise ValidationError('Choose the same offense or defense family before copying these rules.')
        if family not in (0, 1):
            raise ValidationError('Special-teams rules are inspectable; use their dedicated authoring controls.')
        if self.option_design is not None and len(bundle.slots) != 11:
            raise ValidationError('Copy the complete retail option or keep the existing option preset and its intent.')
        if len(bundle.slots) == 11:
            donor, flags, base = bundle.play_index, bundle.play_flags, None
        else:
            if self.rule_application is not None:
                donor, flags = self.rule_application.donor_play_index, self.rule_application.play_flags
            elif self.defense_design is not None:
                donor, flags = self.defense_design.donor_play_index, self.defense_design.play_flags
            else:
                donor, flags = self.wiz.reference_play(self.spec.play_type, self.scheme)
            base = self._chains()
        cur = self.wiz.current
        application = rules.apply_bundle(bundle, self.wiz.book, self.wiz.body,
            cur.donor_formation_index, donor, chains=base, position_codes=cur.codes, play_flags=flags)
        from mod_editor.core.nfl2k5_formation_play_writer import NODE_CAPACITY, authored_node_cost, rule_play_request
        request = rule_play_request(self.wiz.book.asset_id, self.wiz.body, donor,
                                    application.chains, play_flags=flags)
        cost = authored_node_cost(request.assignments)
        staged = sum(authored_node_cost(rule_play_request(self.wiz.book.asset_id, self.wiz.body,
            p.donor_play_index, p.chains, play_flags=p.play_flags).assignments if p.rule_label else p.chains)
            for f in self.wiz.designed for p in f.plays)
        if self.wiz.book.node_count + staged + cost > NODE_CAPACITY:
            raise ValidationError('The copied assignments exceed the remaining node pool for this design.')
        self.rule_application = application
        self._rule_replaced_slots.update(application.target_slots)
        self.name_edit.setText(('Copy ' + bundle.label)[:40])
        self._refresh()
        return ('Copied rules to ' + ', '.join(cur.labels[s] for s in application.target_slots) +
                '. Complete combined-play data checks passed. ' + rules.EVIDENCE)

    def _reset_rules(self):
        self.rule_application = None
        self._rule_replaced_slots.clear()
        if self.spec is not None:
            self._refresh()
        self.rules_panel.status.setText('Copied rules cleared. The designed assignments are active.')

    def _refresh_rules(self):
        application = self.rule_application
        self.scene.clear_art()
        self.jobs.clear()
        self._error = None
        try:
            donor = lib.play_chains(self.wiz.body, application.donor_play_index)[1]
            self._error = lib.validate_chains(application.play_flags, donor, application.chains)
            for slot, chain in enumerate(application.chains):
                nodes = codec.encode_chain(chain, donor[slot][1])
                self.scene.draw_art(game_play_art(nodes, self.wiz.current.positions[slot]), QColor('#ffd54f'))
                item = QListWidgetItem(self.wiz.current.labels[slot] + ': ' + ' / '.join(n.name for n in nodes))
                item.setData(Qt.UserRole, slot)
                item.setToolTip('\n'.join(n.describe() for n in nodes))
                self.jobs.addItem(item)
        except (ValueError, ValidationError) as exc:
            self._error = str(exc)
        self.status.setText((self._error or 'Copied retail rules pass the data checks.') + ' ' +
                            rules.EVIDENCE + '. ' + rules.RUNTIME_NOTICE)
        self.completeChanged.emit()

    def _refresh_option(self):
        self.scene.clear_art(); self.jobs.clear()
        self._error = self._option_error
        if self.option_design is not None:
            from mod_editor.core.nfl2k5_formation_play_writer import NODE_CAPACITY, authored_node_cost
            d = self.option_design
            cost = authored_node_cost(d.chains)
            staged = sum(authored_node_cost(p.chains) for f in self.wiz.designed for p in f.plays)
            available = NODE_CAPACITY - self.wiz.book.node_count - staged
            try:
                self._error = lib.validate_chains(d.play_flags, lib.play_chains(self.wiz.body, d.donor_play_index)[1], d.chains)
            except ValueError as exc:
                self._error = str(exc)
            if cost > available:
                self._error = f"This option needs {cost} nodes, with {available} remaining in this design."
            for slot, chain in enumerate(d.chains):
                nodes = codec.encode_chain(chain)
                self.scene.draw_art(game_play_art(nodes, self.wiz.current.positions[slot]), QColor('#ffd54f'))
                item = QListWidgetItem(f"{self.wiz.current.labels[slot]}: " + " / ".join(n.name for n in nodes))
                item.setToolTip("\n".join(n.describe() for n in nodes)); item.setData(Qt.UserRole, slot)
                self.jobs.addItem(item)
            self.status.setText((self._error + " " if self._error else "Data checks passed. ") +
                f"{cost} nodes ({cost * 8} bytes); {available} available. Each chain 1-15 nodes; "
                "condition/cache indices 0-7, alternate 1-7. " + lib.OPTION_NOTICE)
        else:
            self.status.setText(self._error or "Choose an option preset")
        self.completeChanged.emit()

    def _describe(self, s: int) -> str:
        a = self.spec.assignments.get(s)
        kinds = self.spec.kinds
        if self.spec.screen and a is not None:
            if a.kind == "screen_release":
                return f"hold {self.spec.screen.hold_seconds:g} seconds, release, then block"
            if a.kind == "screen_receiver":
                return f"intended screen receiver (assignment slot {s}); endpoint behind the line"
            if a.kind == "qb":
                return f"drop, look at assignment slot {self.spec.screen.receiver_slot}, then pass"
        if a is not None and a.kind == "custom":
            return f"✏ drawn — {a.route}"
        if kinds[s] == lib.QB and not self.spec.direct_snap:
            return {"pass": "drop back and throw", "pa_pass": "fake, then throw", "sneak": "sneak", "keeper": "keep it", "reverse": "hand off"}.get(self.spec.play_type, "hand off")
        if a is None:
            return "block"
        if a.kind == "route":
            return f"route: {a.route}" + (f" ({a.depth:.0f} yd)" if a.depth else "")
        if a.kind == "carry":
            return "BALL CARRIER"
        if a.kind == "fake_carry":
            return "fake handoff, then block"
        if a.kind == "lead":
            return "lead block"
        if a.kind == "stalk":
            return "release and block downfield"
        if a.kind == "block":
            return {"pass": "pass block", "straight": "run block ahead", "left": "run block left", "right": "run block right",
                    "pull-left": "pull left", "pull-right": "pull right"}.get(a.block_style, a.block_style)
        return a.kind

    # -- drawing
    def _can_draw(self, slot: int) -> bool:
        if self.rule_application is not None:
            return False
        if self.spec is None or self.spec.play_type == "option":
            return False
        kind = self.spec.kinds[slot]
        if kind in (lib.WR, lib.TE, lib.HB, lib.FB):
            return True
        if kind == lib.QB:
            return self.spec.direct_snap or self.spec.play_type in ("keeper", "sneak")
        return False

    def _drawn(self, slot: int, pts: list) -> None:
        cur = self.wiz.current
        x0 = cur.positions[slot][0]
        kind = self.spec.kinds[slot]
        run = self.spec.play_type in RUN_TYPES
        try:                                 # a run keeps the left and right it was drawn with, wherever the man stands
            if kind == lib.QB and self.spec.play_type in ("keeper", "sneak") and not self.spec.direct_snap:
                qb_slot = slot
                shotgun = self.spec.positions[qb_slot][1] <= codec.SHOTGUN_DEPTH_THRESHOLD_CM
                _lane, path, desc = lib.drawn_run_path(pts, 1)
                chain = [lib.start(4), (0x03, [0]), (0x04, [0, 0.0, (-1.0 if shotgun else -3.0) * YD, 0]),
                         (0x15, [0, path[1] * YD, path[2] * YD, 2, 15, 0, 0])]
                desc = "QB " + desc
            elif run and slot == self.spec.carrier_slot and self.spec.direct_snap:
                _lane, path, desc = lib.drawn_run_path(pts, 1)
                chain = [lib.start(4), (0x03, [0]), (0x15, [0, path[1] * YD, path[2] * YD, 2, 15, 0, 0])]
                desc = "takes the snap, " + desc
            elif run and slot == self.spec.carrier_slot and self.spec.play_type in ("run", "reverse"):
                lane, path, desc = lib.drawn_run_path(pts, 1)
                chain = lib.carrier_chain(lane, path)
                desc = "BALL CARRIER, " + desc
            else:
                # Inside / outside as the game resolves it from the alignment.
                chain, desc = lib.quantize_drawn_route(pts, game_side(x0))
        except ValueError as exc:
            self.status.setText("✖ " + str(exc))
            self.status.setStyleSheet("color:#c62828;" + BIG)
            return
        self.spec.assignments[slot] = lib.PlayerAssignment("custom", route=desc, custom=chain)
        self._raw[slot] = [(float(x), float(z)) for x, z in pts]
        self._refresh()

    def _default_for(self, slot: int) -> lib.PlayerAssignment:
        probe = lib.PlaySpec(name="", play_type=self.spec.play_type, positions=list(self.spec.positions),
                             kinds=list(self.spec.kinds), assignments={}, carrier_slot=self.spec.carrier_slot,
                             handoff_kind=self.spec.handoff_kind, run_direction=self.spec.run_direction,
                             reverse_slot=self.spec.reverse_slot, direct_snap=self.spec.direct_snap)
        if self.spec.screen:
            from dataclasses import replace
            probe.screen = replace(self.spec.screen)
        lib.default_assignments(probe, concept=self.concept, scheme=self.scheme)
        return probe.assignments.get(slot) or lib.PlayerAssignment("block", block_style="pass")

    def _clear_drawn(self, slot: int) -> None:
        self._raw.pop(slot, None)
        self.spec.assignments[slot] = self._default_for(slot)
        self._refresh()

    # -- menu
    def _refresh_defense(self) -> None:
        from mod_editor.gui.play_designer_qt import draw_defense_design
        design = self.defense_design
        mirrored = self.mirror_preview.isChecked()
        for slot, (x, z) in enumerate(self.wiz.current.positions):
            self.scene.tokens[slot].setPos(to_scene(-x if mirrored else x, z))
        draw_defense_design(self.scene, design, self.wiz.current.positions, mirrored=mirrored)
        self.jobs.clear()
        active = lib.defense_active(design.chains)
        for slot, chain in enumerate(design.effective()):
            mark = "Spy intent" if slot in design.spy_slots else ("coverage override" if slot in active else "inherited front")
            self.jobs.addItem(f"{self.wiz.current.labels[slot]}: {mark}, " + " / ".join(codec.OPCODE_NAMES[op] for op, _ in chain[1:]))
            self.jobs.item(slot).setData(Qt.UserRole, slot)
        self._error = lib.validate_chains(design.play_flags, lib.play_chains(self.wiz.body, design.donor_play_index)[1], design.chains)
        count = lib.defense_counts(design.effective())
        nodes = sum(len(c) for c in design.chains)
        remaining = 3500 - self.wiz.book.node_count
        if nodes > remaining:
            self._error = "The cloned nodes do not fit the remaining pool"
        text = (f"{lib.DEFENSE_EVIDENCE}. {len(count['rushers'])} rushers, {len(count['deep'])} deep defenders. "
                f"Front: {self.wiz.book.plays[design.front_index].name}. "
                f"Cloned nodes {nodes} / {remaining} free; pool {nodes * 8} bytes. ")
        self.status.setText(text + (self._error or "Structure check passed. ") + "\n" + lib.SPY_NOTICE)
        self.completeChanged.emit()

    def _menu_for(self, slot: int) -> None:
        if self.rule_application is not None:
            QMessageBox.information(self, 'Copied rule details', '\n'.join(
                n.describe() for n in codec.encode_chain(self.rule_application.chains[slot])) +
                '\nUse Reset copied rules to return to the assignment drawing controls.')
            return
        if self.spec.play_type == "option":
            if self.option_design:
                QMessageBox.information(self, "Option branch details", "\n".join(
                    n.describe() for n in codec.encode_chain(self.option_design.chains[slot])))
            return
        if self.defense_design is not None:
            from mod_editor.gui.play_designer_qt import edit_defense_assignment
            edit_defense_assignment(self, self.defense_design, self.wiz.book, self.wiz.body, slot)
            self._refresh()
            return
        cur = self.wiz.current
        kind = self.spec.kinds[slot]
        menu = QMenu(self)
        menu.setStyleSheet(BIG)
        menu.addSection(f"{cur.labels[slot]} — what does he do?")
        run = self.spec.play_type in RUN_TYPES
        a = self.spec.assignments.get(slot)
        if a is not None and a.kind == "custom":
            act = menu.addAction("Clear the drawn route (back to the default job)")
            act.triggered.connect(lambda: self._clear_drawn(slot))
        if self._can_draw(slot):
            menu.addAction("✏ Tip: drag from him on the field to draw his route").setEnabled(False)
        if kind in (lib.WR, lib.TE, lib.HB, lib.FB) or (kind == lib.QB and self.spec.direct_snap):
            routes = menu.addMenu("Run a route")
            for r in lib.ROUTE_LIBRARY:
                act = routes.addAction(f"{r.name} — {r.blurb}")
                act.triggered.connect(lambda _c=False, name=r.name: self._set(slot, lib.PlayerAssignment("route", route=name)))
            depth = menu.addAction("Set route depth…")
            depth.triggered.connect(lambda: self._depth(slot))
            if run and self.spec.play_type in ("run", "reverse"):
                act = menu.addAction("Carry the ball")
                act.triggered.connect(lambda: self._carrier(slot))
            if kind in (lib.HB, lib.FB):
                act = menu.addAction("Lead block")
                act.triggered.connect(lambda: self._set(slot, lib.PlayerAssignment("lead")))
                if self.spec.play_type == "pa_pass":
                    act = menu.addAction("Fake handoff to him, then block")
                    act.triggered.connect(lambda: self._fake(slot))
            act = menu.addAction("Release and block downfield")
            act.triggered.connect(lambda: self._set(slot, lib.PlayerAssignment("stalk")))
            act = menu.addAction("Stay in and pass block")
            act.triggered.connect(lambda: self._set(slot, lib.PlayerAssignment("block", block_style="pass")))
        elif kind in lib.OL_KINDS:
            for label, style in (("Block straight ahead", "straight"), ("Block to the left", "left"), ("Block to the right", "right"),
                                 ("Pull left", "pull-left"), ("Pull right", "pull-right"), ("Pass set", "pass")):
                act = menu.addAction(label)
                act.triggered.connect(lambda _c=False, st=style: self._set(slot, lib.PlayerAssignment("block", block_style=st)))
        else:
            menu.addAction("The quarterback's job comes from the play type (step 3)" +
                           (" — or draw his path on the field." if self._can_draw(slot) else ".")).setEnabled(False)
        menu.exec_(QCursor.pos())

    def _set(self, slot: int, a: lib.PlayerAssignment) -> None:
        if slot == self.spec.carrier_slot and a.kind not in ("carry",):
            self.spec.carrier_slot = None if self.spec.play_type != "run" else self.spec.carrier_slot
        self._raw.pop(slot, None)
        self.spec.assignments[slot] = a
        self._refresh()

    def _depth(self, slot: int) -> None:
        a = self.spec.assignments.get(slot)
        if a is None or a.kind != "route":
            QMessageBox.information(self, "Route depth", "Give him a route first.")
            return
        value, ok = QInputDialog.getDouble(self, "Route depth", f"How many yards before {a.route} breaks / ends?", a.depth or lib.ROUTES_BY_NAME[a.route].default_depth, 1, 40, 0)
        if ok:
            a.depth = value
            self._refresh()

    def _carrier(self, slot: int) -> None:
        old = self.spec.carrier_slot
        self.spec.carrier_slot = slot
        if old is not None and old != slot:
            self._raw.pop(old, None)
            self.spec.assignments[old] = lib.PlayerAssignment("stalk" if self.spec.kinds[old] in (lib.WR, lib.TE) else "lead")
        self._raw.pop(slot, None)
        self.spec.assignments[slot] = lib.PlayerAssignment("carry")
        self._refresh()

    def _fake(self, slot: int) -> None:
        old = self.spec.carrier_slot
        self.spec.carrier_slot = slot
        if old is not None and old != slot:
            self.spec.assignments[old] = lib.PlayerAssignment("block", block_style="pass")
        self._raw.pop(slot, None)
        self.spec.assignments[slot] = lib.PlayerAssignment("fake_carry")
        self._refresh()

    def isComplete(self) -> bool:
        return self.spec is not None and self._error is None

    def _commit(self) -> None:
        cur = self.wiz.current
        if self.rule_application is not None:
            d = self.rule_application
            family = (d.play_flags >> 6) & 7
            play_type = ('defense' if family == 1 else
                         'pa_pass' if d.play_flags & lib.PLAY_FLAG_PLAY_ACTION else
                         'run' if d.play_flags & lib.PLAY_CLASS_MASK == lib.PLAY_CLASS_RUN else 'pass')
            spy = tuple(sorted(s for s in self.defense_design.spy_slots
                               if s not in self._rule_replaced_slots)) if self.defense_design else ()
            cur.plays.append(DesignedPlay(self.name_edit.text().strip() or d.label,
                play_type, d.label, d.chains, d.donor_play_index, play_flags=d.play_flags,
                spy_slots=spy, front_index=self.defense_design.front_index if self.defense_design else None,
                rule_label=d.label))
            return
        if self.option_design is not None:
            d = self.option_design
            cur.plays.append(DesignedPlay(self.name_edit.text().strip() or self.label,
                "pass" if d.intent['preset'] == lib.OPTION_PRESETS[2] else "run", self.label,
                d.chains, d.donor_play_index, play_flags=d.play_flags, option_intent=d.intent))
            return
        if self.defense_design is not None:
            design = self.defense_design
            cur.plays.append(DesignedPlay(self.name_edit.text().strip() or self.label, "defense", self.label,
                                          design.chains, design.donor_play_index, play_flags=design.play_flags,
                                          spy_slots=tuple(sorted(design.spy_slots)), front_index=design.front_index))
            return
        donor, flags = self.wiz.reference_play(self.spec.play_type, self.scheme)
        cur.plays.append(DesignedPlay(
            name=self.name_edit.text().strip() or self.label, play_type=self.spec.play_type,
            concept_or_scheme=self.label, chains=self._chains(), donor_play_index=donor, play_flags=flags,
        ))

    def _add_and_continue(self) -> None:
        if self._error:
            QMessageBox.warning(self, "Create a Play", self._error)
            return
        self._commit()
        QMessageBox.information(self, "Play added", f"“{self.name_edit.text()}” is in the list. Pick the next play type.")
        self.wiz.back()

    def validatePage(self) -> bool:
        if self._error:
            return False
        self._commit()
        return True


# ---------------------------------------------------------------------------
# Step 5 — finalize
# ---------------------------------------------------------------------------

def names_in_words(names: list[str], most: int = 3) -> str:
    """Ace, Triple and I Pro; a long list ends with how many more there are."""
    if len(names) > most:
        names = [*names[:most], f"{len(names) - most} more"]
    return " and ".join(([", ".join(names[:-1])] if names[:-1] else []) + names[-1:])


@dataclass
class LineUp:
    """One offensive formation of the playbook as it will be: who stands where, and the original plays in its list."""
    name: str
    kinds: list[int]
    positions: list[tuple[float, float]]
    plays: set[int]


def runs_right_from(chains, own: LineUp, other: LineUp) -> bool:
    """Does a play made for one formation run right from another one that lists it too?

    A play keeps each man's job, and the formation decides where the man stands. Receivers may stand anywhere, as in the
    original books. Not so the quarterback's drop, a back who would be split wide there, a middle back's side, and whoever
    goes in motion, carries the ball or takes a handoff or a fake.
    """
    def in_backfield(spot) -> bool:
        return abs(spot[0]) <= 5 * YD and spot[1] <= -3 * YD

    def apart(slot: int) -> float:
        return max(abs(a - b) for a, b in zip(own.positions[slot], other.positions[slot]))

    if lib.QB not in own.kinds or own.kinds.index(lib.QB) >= len(chains):
        return False
    qb = own.kinds.index(lib.QB)
    depth, there = own.positions[qb][1], other.positions[qb][1]
    gun = codec.SHOTGUN_DEPTH_THRESHOLD_CM
    # From the gun he drops a yard. Under center that is no drop at all: he would throw right behind the line.
    if depth <= gun < there and any(node[0] == 0x04 and node[1][2] > there for node in chains[qb]):
        return False
    if any(node[0] == 0x02 and int(node[1][0]) != qb for chain in chains for node in chain) and apart(qb) > 1.5 * YD:
        return False                                    # a direct snap goes past the quarterback, who must stand the same
    given = {int(node[1][0]) for chain in chains for node in chain if node[0] in (0x13, 0x14)}
    for slot, chain in enumerate(chains):
        line = {*lib.OL_KINDS, lib.QB}
        if (own.kinds[slot] in line or other.kinds[slot] in line) and own.kinds[slot] != other.kinds[slot]:
            return False
        ops = {node[0] for node in chain}
        if 0x15 in ops and slot not in given:           # a keeper, a sneak or a direct snap
            if apart(slot) > 1.5 * YD:
                return False
        elif slot != qb and in_backfield(own.positions[slot]):
            if not in_backfield(other.positions[slot]):
                return False
            if 0x12 in ops and game_side(own.positions[slot][0]) != game_side(other.positions[slot][0]):
                return False
        elif slot != qb and (slot in given or ops & {0x15, 0x18}) and apart(slot) > 2 * YD:
            return False
        # A screen's receiver and a man who releases late: the blockers' way is fixed, so his side is too.
        if (any(node[0] == 0x12 and int(node[1][0]) in (9, 10) for node in chain)
                and game_side(own.positions[slot][0]) != game_side(other.positions[slot][0])):
            return False
    return True


class FinalizePage(QWizardPage):
    def __init__(self, wizard: CreatePlayWizard):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Step 5 — Put it in the playbook")
        self.setSubTitle("Each design is added as new or replaces an outdated stock entry. A suggestion is chosen for you. "
                         "Then press “Add to project”. How to make the disc is said below the buttons.")
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["What", "Name", "Put it where?", "Why that suggestion", "QB read order", "Audible slot"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setStyleSheet(BIG)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.apply = QPushButton("Add to project")
        self.apply.setStyleSheet(HUGE)
        self.apply.clicked.connect(self._apply)
        self.build = QPushButton("Make disc from project…")
        self.build.setStyleSheet(HUGE)
        self.build.setEnabled(False)
        self.build.clicked.connect(self._build)
        self.launch = QPushButton("Play this disc in xemu")
        self.launch.setStyleSheet(HUGE)
        self.launch.setEnabled(False)
        self.launch.clicked.connect(self._launch)
        row.addWidget(self.apply); row.addWidget(self.build); row.addWidget(self.launch)
        layout.addLayout(row)
        self.hint = QLabel(
            "QB read order: which receiver each number stands for is not seen in the game yet. "
            "Audible slot: choose a group, or keep the default (the ordinary list, group 3)."
        )
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet(BIG)
        layout.addWidget(self.status)
        self._choices: list[tuple[object, QComboBox]] = []
        self._read_orders: dict[int, tuple[object, list[QSpinBox], int]] = {}
        self._groups: dict[int, tuple[object, QComboBox]] = {}

    def initializePage(self) -> None:
        book, body = self.wiz.book, self.wiz.body
        self.table.setRowCount(0)
        self._choices = []
        self._read_orders = {}
        self._groups = {}
        used_f: set[int] = set()
        used_p: set[int] = set()
        try:
            staged_f, staged_p = self.wiz.host.staged_replace_targets(book.asset_id)
            used_f |= set(staged_f)
            used_p |= set(staged_p)
        except Exception:  # noqa: BLE001 - hosts without staging still get suggestions
            pass
        self._used_plays = set(used_p)
        for f in self.wiz.designed:
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem("Formation"))
            self.table.setItem(r, 1, QTableWidgetItem(f.name + (f"   ({f.personnel_note})" if f.personnel_note else "")))
            combo = QComboBox()
            suggestions = [] if self.wiz.is_defense else [(i, why) for i, why in lib.suggest_formations_to_replace(book, body, f.category_index) if i not in used_f]
            for i, why in suggestions[:8]:
                combo.addItem(f"Replace “{book.formations[i].name}”", ("formation", i, why))
            if any(p.option_intent for p in f.plays):
                combo.clear()
                combo.addItem("Keep native formation", ("formation", f.donor_formation_index, "native option alignment"))
            else:
                combo.addItem("Add as a new formation", ("formation", None, "keeps every stock formation"))
            if f.replace_index is not None:
                combo.setCurrentIndex(max(0, next((k for k in range(combo.count()) if combo.itemData(k)[1] == f.replace_index), 0)))
            combo.currentIndexChanged.connect(lambda _i, c=combo, r=r: self.table.setItem(r, 3, QTableWidgetItem(c.currentData()[2])))
            self.table.setCellWidget(r, 2, combo)
            self.table.setItem(r, 3, QTableWidgetItem(combo.currentData()[2]))
            if suggestions:
                used_f.add(suggestions[0][0])
            self._choices.append((f, combo))
            for p in f.plays:
                r = self.table.rowCount(); self.table.insertRow(r)
                self.table.setItem(r, 0, QTableWidgetItem("    Play"))
                self.table.setItem(r, 1, QTableWidgetItem(p.name))
                pc = QComboBox()
                # plays are suggested from the donor formation's menu (the plays the new formation inherits)
                psugg = [(p.donor_play_index, "same defensive donor; all linked menus checked")] if self.wiz.is_defense and p.play_type == "defense" and p.donor_play_index not in used_p else []
                for i, why in psugg[:8]:
                    pc.addItem(f"Replace “{book.plays[i].name}”", ("play", i, why))
                if self.wiz.is_defense:
                    pc.addItem("Add as a new play", ("play", None, "keeps every stock play"))
                pc.setSizeAdjustPolicy(QComboBox.AdjustToContents)
                if self.wiz.is_defense:
                    pc.currentIndexChanged.connect(lambda _i, c=pc, r=r: self.table.setItem(r, 3, QTableWidgetItem(c.currentData()[2])))
                else:
                    pc.currentIndexChanged.connect(lambda _i: self._offer_plays())
                self.table.setCellWidget(r, 2, pc)
                self.table.setItem(r, 3, QTableWidgetItem(pc.currentData()[2] if pc.currentData() else "No unused replacement remains"))
                if psugg:
                    used_p.add(psugg[0][0])
                self._choices.append((p, pc))
                self._add_read_order(r, p, f)
                self._add_audible_group(r, p)
        self.table.resizeColumnsToContents()
        if any(p.option_intent for f in self.wiz.designed for p in f.plays):
            self.apply.setEnabled(all(combo.currentData() is not None for _, combo in self._choices))
        self.status.setText(f"{len(self.wiz.designed)} formation(s), {sum(len(f.plays) for f in self.wiz.designed)} play(s) designed. "
                            "Replacing keeps the playbook the same size; adding grows it (50 formations / 270 plays max).")
        if not self.wiz.is_defense:
            for obj, combo in self._choices:
                if isinstance(obj, DesignedFormation):
                    combo.currentIndexChanged.connect(lambda _i: self._offer_plays())
            self._offer_plays()
        if self.wiz.is_defense:
            for _, combo in self._choices:
                combo.currentIndexChanged.connect(lambda _i: self._defense_preview())
            self._defense_preview()

    def _line_ups(self) -> dict[object, LineUp]:
        """Every offensive formation the playbook will have with this page's choices; own designs by their id()."""
        book, body = self.wiz.book, self.wiz.body

        def original(index: int) -> LineUp:
            spots = lib.formation_record(body, index).slots
            return LineUp(book.formations[index].name, group(lib.formation_category(body, index)),
                          [(float(s.x[0]), float(s.z[0])) for s in spots], {l.play_index for l in book.formations[index].play_links})

        def group(category: int) -> list[int]:
            return [code & 0x1F for code in lib.category_positions(body, category)]

        ups: dict[object, LineUp] = {index: original(index) for index in lib.offense_formations(book, body)}
        lists = {index: set(up.plays) for index, up in ups.items()}
        try:
            formations = self.wiz.host.staged_own_creates(book.asset_id)[0]
        except Exception:  # noqa: BLE001 - a host without a project has no own formations
            formations = ()
        own = [(r.selector, r.custom_name, r.donor_formation_index, r.replace_index,
                None if r.category_positions is None else [c & 0x1F for c in r.category_positions],
                r.category_index, r.slot_positions) for r in formations]
        for obj, combo in self._choices:
            if isinstance(obj, DesignedFormation):
                own.append((id(obj), obj.name, obj.donor_formation_index, combo.currentData()[1], list(obj.kinds), None, obj.positions))
        keys = {index: index for index in ups}
        for key, name, donor, target, kinds, category, spots in own:
            if donor not in lists:
                continue
            base = original(donor)
            if kinds is None:
                kinds = base.kinds if category is None else group(category)
            # A new formation takes the list it is made from; one that replaces another keeps the list that is there.
            ups.pop(target, None)
            keys[target] = key
            ups[key] = LineUp(name or base.name, kinds, [tuple(s) for s in spots] if spots is not None else base.positions,
                              set(lists.get(donor if target is None else target, ())))
        try:
            links = self.wiz.host.staged_own_creates(book.asset_id)[2]
        except Exception:  # noqa: BLE001 - a host without a project has no links of its own
            links = ()
        for link in links:                              # old plays the user has listed in another formation
            if link.formation_index in keys and keys[link.formation_index] in ups and link.play_index < len(book.plays):
                ups[keys[link.formation_index]].plays.add(link.play_index)
        return ups

    def _replaceable(self, play: "DesignedPlay", formation: "DesignedFormation", ups: dict[object, LineUp]) -> list[tuple[int, str]]:
        """Old plays the new one can take the place of: it has to run right wherever the old one is listed."""
        book = self.wiz.book
        own = ups[id(formation)]
        fits = {key: runs_right_from(play.chains, own, up) for key, up in ups.items() if up is not own}
        listed: dict[int, list[object]] = {}
        for key, up in ups.items():
            for index in up.plays:
                if up is not own:
                    listed.setdefault(index, []).append(key)
        offense = set(lib.offense_formations(book, self.wiz.body))
        special = {link.play_index for f in book.formations if f.index not in offense for link in f.play_links}
        rows = []
        for index in own.plays.union(listed) - special - self._used_plays:
            others = listed.get(index, [])
            if not all(fits[key] for key in others) or (play.option_intent and index not in own.plays):
                continue
            name = book.plays[index].name
            word = next((w for w in lib.OLD_PLAY_WORDS if w in name.lower()), None)
            why = [f"“{word}” looks dated."] if word else []
            why.append(f"This play is also in {names_in_words([ups[key].name for key in others])}. It is replaced there too."
                       if others else "Only listed in this formation.")
            rows.append(((len(others) > 0, index not in own.plays, word is None, len(others), index), index, " ".join(why)))
        return [(index, why) for _order, index, why in sorted(rows)]

    def _offer_plays(self) -> None:
        """Fill "Put it where?" of every play; again when a choice above it changes, so no two take the same place."""
        book, ups = self.wiz.book, self._line_ups()
        try:
            staged = sum(1 for r in self.wiz.host.staged_own_creates(book.asset_id)[1] if r.replace_index is None)
        except Exception:  # noqa: BLE001 - a host without a project has no own plays
            staged = 0
        room = PLAY_CAPACITY - len(book.plays) - staged
        formation, taken = None, set()
        for row, (obj, combo) in enumerate(self._choices):
            if isinstance(obj, DesignedFormation):
                formation = obj
                continue
            kept = combo.currentData()
            choices = [(f"Replace “{book.plays[i].name}”", ("play", i, why)) for i, why in self._replaceable(obj, formation, ups) if i not in taken][:8]
            if not obj.option_intent and room > 0:
                choices.insert(0, ("Add as a new play", ("play", None, "Only in your formation. Every old play stays.")))
            if choices != [(combo.itemText(k), combo.itemData(k)) for k in range(combo.count())]:
                combo.blockSignals(True)
                combo.clear()
                for text, data in choices:
                    combo.addItem(text, data)
                combo.setCurrentIndex(next((k for k, (_t, data) in enumerate(choices) if kept is not None and data[1] == kept[1]), 0 if choices else -1))
                combo.blockSignals(False)
            if choices:
                why = combo.currentData()[2]
                taken.add(combo.currentData()[1])
                room -= combo.currentData()[1] is None
            elif obj.option_intent:
                why = "No unused replacement remains"
            else:
                why = "This playbook is full, and no old play can go without harm to another formation. Choose an old formation to replace instead."
            self.table.setItem(row, 3, QTableWidgetItem(why))
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(3, min(self.table.columnWidth(3), 420))
        self.table.resizeRowsToContents()
        self.apply.setEnabled(all(combo.currentData() is not None for _, combo in self._choices))

    def _add_read_order(self, row: int, play: "DesignedPlay", formation: "DesignedFormation") -> None:
        """Four 1-5 spin boxes over the QB's Dropback node (pass plays only)."""

        qb_slot = next((s for s in range(11) if formation.kinds[s] == lib.QB), 0)
        order = read_order_of(play.chains[qb_slot]) if qb_slot < len(play.chains) else None
        if play.option_intent:
            self.table.setItem(row, 4, QTableWidgetItem("Preset receiver slot " + str(play.option_intent.get('receiver_slot', 'none'))))
            return
        if play.rule_label:
            self.table.setItem(row, 4, QTableWidgetItem(
                'Copied read order: ' + ', '.join(map(str, order)) if order else 'No dropback'))
            return
        if order is None:
            item = QTableWidgetItem("— (no dropback)")
            item.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 4, item)
            return
        holder = QWidget()
        box = QHBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        spins: list[QSpinBox] = []
        for value in order:
            spin = QSpinBox()
            screen = play.concept_or_scheme in lib.SCREEN_CONCEPTS
            spin.setRange(0 if screen else READ_ORDER_MIN, READ_ORDER_MAX)
            spin.setValue(int(value))
            spin.setToolTip(
                "One of the Dropback node's four ordered 1-5 values — the quarterback's read "
                "order. Retail sets them on every dropback; what each number selects is read "
                "from the original plays and not seen in the game yet."
            )
            if screen:
                spin.setToolTip("1 to 5 select assignment slots 6 to 10. First zero defaults to slot 7; "
                                "later zeros skip reads. The quarterback may still throw to someone else. Not seen in the game yet.")
            box.addWidget(spin)
            spins.append(spin)
        self.table.setCellWidget(row, 4, holder)
        self._read_orders[row] = (play, spins, qb_slot)

    def _add_audible_group(self, row: int, play: "DesignedPlay") -> None:
        if play.option_intent:
            self.table.setItem(row, 5, QTableWidgetItem("Keep native audible group"))
            return
        combo = QComboBox()
        for label, value in (("Defense menu (group 3)", 3),) if play.play_type == "defense" else AUDIBLE_GROUPS:
            combo.addItem(label, value)
        combo.setToolTip(
            "Which of the formation's three audible slots lists this play. Every populated "
            "retail formation carries exactly one link in each of groups 0, 1 and 2."
        )
        self.table.setCellWidget(row, 5, combo)
        self._groups[row] = (play, combo)

    def _apply(self) -> None:
        if any(p.option_intent for f in self.wiz.designed for p in f.plays):
            self._apply_options()
            return
        if self.wiz.is_defense:
            self._apply_defense()
            return
        book = self.wiz.book
        host = self.wiz.host
        staged = 0
        for play, spins, qb_slot in self._read_orders.values():
            play.chains[qb_slot] = with_read_order(
                play.chains[qb_slot], [spin.value() for spin in spins],
                allow_zero=play.concept_or_scheme in lib.SCREEN_CONCEPTS,
            )
        groups = {id(play): combo.currentData() for play, combo in self._groups.values()}
        try:
            current_formation: DesignedFormation | None = None
            for obj, combo in self._choices:
                kind, target, _why = combo.currentData()
                if isinstance(obj, DesignedFormation):
                    obj.replace_index = target
                    host.create_formation(book.asset_id, obj.donor_formation_index, obj.name, _quiet,
                                          slot_positions=[list(p) for p in obj.positions], category_index=obj.category_index,
                                          replace_index=target, category_positions=obj.category_positions)
                    obj.selector = host.stage_formation_selector(book.asset_id, obj.donor_formation_index, obj.name,
                                                                 [list(p) for p in obj.positions], obj.category_index, target,
                                                                 obj.category_positions)
                    current_formation = obj
                    staged += 1
                else:
                    assert current_formation is not None
                    obj.replace_index = target
                    assignments = [codec.chain_json(chain) for chain in obj.chains]
                    if obj.rule_label:
                        from mod_editor.core.nfl2k5_formation_play_writer import rule_play_request
                        request = rule_play_request(book.asset_id, self.wiz.body, obj.donor_play_index,
                                                    obj.chains, play_flags=obj.play_flags)
                        assignments = request.provider_edit()['assignments']
                    link_index = None
                    link_selector = None
                    if target is None or not any(l.play_index == target for l in book.formations[current_formation.replace_index].play_links) if current_formation.replace_index is not None else True:
                        if current_formation.replace_index is not None:
                            link_index = current_formation.replace_index
                        else:
                            link_selector = current_formation.selector
                    host.create_authored_play(book.asset_id, obj.donor_play_index, obj.name, assignments,
                                              link_index, link_selector, _quiet, replace_index=target,
                                              play_flags=obj.play_flags,
                                              link_group=groups.get(id(obj)))
                    staged += 1
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Create a Play", f"Could not stage everything:\n\n{exc}")
            return
        self.status.setText(f"✔ Staged {staged} item(s). For SOFTDRINK 2K28 with your plays, press Close and make the disc on Build & Share. "
                            "“Make disc from project…” only puts your project's changes on the disc you opened (about two minutes)."
                            + self.wiz.settle_books())
        self.build.setEnabled(True)
        self.apply.setEnabled(False)

    def _option_pack(self):
        from mod_editor.core import nfl2k5_playbook_pack as pk
        book, body = self.wiz.book, self.wiz.body
        plays = []
        for obj, combo in self._choices:
            choice = combo.currentData()
            if choice is None or choice[1] is None:
                raise ValueError("Option designs replace existing plays and keep native formations")
            target = choice[1]
            if isinstance(obj, DesignedFormation):
                if target != obj.donor_formation_index or not obj.plays or any(not p.option_intent for p in obj.plays):
                    raise ValueError("Option presets need a separate design batch with native formations")
                continue
            donor_flags, donor = lib.play_chains(body, obj.donor_play_index)
            plays.append(pk.PackPlay(f"custom-option-{len(plays)}", obj.name, obj.play_type,
                tuple(tuple((n[0], tuple(n[1]), *n[2:]) for n in c) for c in obj.chains),
                pk.PackDonor(obj.donor_play_index, book.plays[obj.donor_play_index].name,
                             donor_flags, lib.qb_signature(donor[0][1])),
                obj.play_flags, target, book.plays[target].name, obj.concept_or_scheme,
                option_intent=obj.option_intent))
        return pk.PlaybookPack(pk.PackBook(book.book_name, "Custom option reads", "unknown", "1.0.0", "CC0-1.0", notes=lib.OPTION_NOTICE),
            pk.PackBase(pk.book_fingerprint(body), len(book.formations), len(book.plays), book.node_count),
            (), tuple(plays), pk.OPTION_SCHEMA)

    def _apply_options(self):
        from mod_editor.core import nfl2k5_playbook_pack as pk
        try:
            pack = self._option_pack()
            check = pk.check_pack(pack, self.wiz.book, self.wiz.body, xbe=self.wiz.host.source_path)
            if not check.ok:
                raise ValueError("; ".join(check.errors))
            self.wiz.host.install_playbook_pack(pack, (self.wiz.book.book_name,), _quiet)
        except Exception as exc:
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
            return
        self.status.setText("Option reads staged with branch flags and expected opponent fixture. " + lib.OPTION_NOTICE
                            + self.wiz.settle_books())
        self.apply.setEnabled(False); self.build.setEnabled(True)

    def _defense_pack(self):
        from mod_editor.core import nfl2k5_playbook_pack as pk
        book, body = self.wiz.book, self.wiz.body
        formations, plays = [], []
        current = None
        for obj, combo in self._choices:
            _, target, _ = combo.currentData()
            if isinstance(obj, DesignedFormation):
                current = f"defense-f{len(formations)}"
                formations.append(pk.PackFormation(current, obj.name, tuple(obj.positions), tuple(obj.codes),
                    pk.PackDonor(obj.donor_formation_index, book.formations[obj.donor_formation_index].name),
                    target, book.formations[target].name if target is not None else "", obj.category_index))
            else:
                donor = book.plays[obj.donor_play_index]
                formation = formations[-1]
                assignments = obj.chains
                if obj.rule_label:
                    from mod_editor.core.nfl2k5_formation_play_writer import rule_play_request
                    assignments = rule_play_request(book.asset_id, body, donor.index,
                        obj.chains, play_flags=obj.play_flags).assignments
                plays.append(pk.PackPlay(f"defense-p{len(plays)}", obj.name, "defense", pk._freeze_chains(assignments),
                    pk.PackDonor(donor.index, donor.name, donor.flags_or_id, lib.defense_signature(body, donor.index)),
                    donor.flags_or_id, target, book.plays[target].name if target is not None else "", obj.concept_or_scheme,
                    current, 3, formation.donor.name, obj.front_index, lib.defense_component(obj.chains), obj.spy_slots))
        return pk.PlaybookPack(pk.PackBook(book.book_name, "Custom defense", "unknown", "1.0.0", "CC0-1.0",
                               notes=lib.DEFENSE_EVIDENCE + ". " + lib.SPY_NOTICE),
                              pk.PackBase(pk.book_fingerprint(body), len(book.formations), len(book.plays), book.node_count),
                              tuple(formations), tuple(plays),
                              pk.OPTION_SCHEMA if any(p.rule_label for f in self.wiz.designed for p in f.plays) else pk.DEFENSE_SCHEMA)

    def _defense_preview(self):
        from mod_editor.core import nfl2k5_playbook_pack as pk
        try:
            pack = self._defense_pack()
            report = pk.check_pack(pack, self.wiz.book, self.wiz.body, xbe=self.wiz.host.source_path)
            self.apply.setEnabled(report.ok)
            totals = report.totals
            self.status.setText(f"{lib.DEFENSE_EVIDENCE}. Cloned nodes {totals['cloned_nodes']}; "
                f"node pool {totals['node_pool_bytes']} bytes, names {totals['name_pool_bytes']} bytes. "
                f"Total nodes {totals['nodes']}/3500. " + ("; ".join(report.errors) if not report.ok else "All affected menus checked."))
        except Exception as exc:
            self.apply.setEnabled(False)
            self.status.setText(str(exc))

    def _apply_defense(self):
        try:
            pack = self._defense_pack()
            self.wiz.host.install_playbook_pack(pack, (self.wiz.book.book_name,), _quiet)
        except Exception as exc:
            QMessageBox.warning(self, "Couldn't finish that", failure_body(exc))
            return
        self.status.setText("Defense staged with versioned Spy intent. " + lib.DEFENSE_EVIDENCE + "."
                            + self.wiz.settle_books())
        self.apply.setEnabled(False)
        self.build.setEnabled(True)

    def _build(self) -> None:
        preferred = Path.home() / "2K5 Mod Studio Builds"
        preferred.mkdir(exist_ok=True)
        filename, _ = QFileDialog.getSaveFileName(self, "Build the modded disc", str(preferred / "NFL 2K5 Create-a-Play.xiso.iso"), "Xbox XISO (*.iso)")
        if not filename:
            return
        dest = Path(filename)
        if dest.suffix.lower() != ".iso":
            dest = dest.with_suffix(".iso")
        self.status.setText("Building… this copies the whole disc and verifies it (about two minutes).")
        self.build.setEnabled(False)
        from PyQt5.QtWidgets import QApplication
        QApplication.processEvents()
        try:
            result = self.wiz.host.build_iso(dest, lambda stage, done, total: (self.status.setText(f"{stage} ({done}/{total})"), QApplication.processEvents()))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Build failed", failure_body(exc))
            self.build.setEnabled(True)
            return
        self.status.setText(f"✔ Built and verified: {getattr(result, 'output_xiso', dest)}")
        self.launch.setEnabled(True)

    def _launch(self) -> None:
        try:
            result = self.wiz.host.launch_xemu(_quiet)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Launch failed", failure_body(exc))
            return
        self.status.setText(f"✔ {getattr(result, 'message', result)}  In-game: Practice → your team → formations are where you put them.")


__all__ = ["CreatePlayWizard", "DesignedFormation", "DesignedPlay", "DrawScene"]
