"""MyCareer setup and independent Crib movie cut. Offscreen-capable Qt page."""
from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                            QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from mod_editor.gui.task_delivery import writing
from mod_editor.core import nfl2k5_my_career as career
from mod_editor.core import nfl2k5_my_career_prospects as prospects
from mod_editor.core import nfl2k5_my_career_advisory as advisory
from mod_editor.core import nfl2k5_my_career_save as career_save
from mod_editor.core import nfl2k5_crib_reclaim as crib
from mod_editor.core import nfl2k5_roster_records as roster


class _Signals(QObject):
    finished = pyqtSignal(object, object)


class _Task(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = _Signals()

    def run(self):
        try:
            self.signals.finished.emit(self.action(), None)
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))


class MyCareerPanel(QWidget):
    """Shell calls set_source(image); setup_ready supplies the Build setup path.

    Creating a setup or inspecting movies does not enable either Build option.
    Long archive work runs in a worker. No action starts merely by opening a disc.
    """
    setup_ready = pyqtSignal(str)
    earned_events_ready = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._task = None
        self._plan = None
        self.setup_path = ""
        # Position scheme follows the Build panel's position-pools option (wired by
        # the studio through position_pools_enabled / set_position_pools).
        self._position_scheme = "retail"
        self.position_pools_enabled = lambda: False
        layout = QVBoxLayout(self)
        title = QLabel("MyCareer")
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        layout.addWidget(title)
        description = QLabel(
            "Create MyPlayer in the game, or prepare a signed draft save here. "
            "Choose who calls the plays in Apartment Settings. Fast forward handles "
            "MyPlayer's time off the field. Experimental: this build still needs a played check.")
        description.setWordWrap(True)
        layout.addWidget(description)

        # Beta 66 (Mud): the stat line is an in-game Settings row, not a build-time preference.
        stat_line_help = QLabel(
            "In-game MyCareer: Apartment > Settings > MyPlayer stat line. "
            "On by default; shows MyPlayer's current game stats in the top right. "
            "The choice is saved with the career."
        )
        stat_line_help.setWordWrap(True)
        layout.addWidget(stat_line_help)

        group = QGroupBox("Create MyPlayer")
        form = QFormLayout(group)
        self.save = QLineEdit()
        self.save.setPlaceholderText("A signed Franchise save at the NFL Draft")
        choose = QPushButton("Choose save")
        choose.clicked.connect(self._choose_save)
        row = QHBoxLayout()
        row.addWidget(self.save)
        row.addWidget(choose)
        form.addRow("Draft save", row)
        self.first, self.last = QLineEdit(), QLineEdit()
        self.first.setMaxLength(30)
        self.last.setMaxLength(30)
        form.addRow("First name", self.first)
        form.addRow("Last name", self.last)
        for field, label in (("jersey", "Jersey number"), ("height", "Height (inches)"), ("weight", "Weight (lb)")):
            control = QSpinBox()
            low, high = roster.NUMERIC_LIMITS[field]
            control.setRange(low - 1, high)
            control.setSpecialValueText("Keep prospect value")
            control.setValue(low - 1)
            setattr(self, field, control)
            form.addRow(label, control)
        self.college = QComboBox()
        self.college.addItem("Keep prospect college", None)
        self.college_load = QPushButton("Load colleges from draft save")
        self.college_load.clicked.connect(self._load_colleges)
        college_row = QHBoxLayout()
        college_row.addWidget(self.college)
        college_row.addWidget(self.college_load)
        form.addRow("College", college_row)
        self.save.textChanged.connect(self._reset_colleges)
        self.position = QComboBox()
        for code, short, long_name in career.position_choices(self._position_scheme):
            self.position.addItem(f"{short} ({long_name})", code)
        self.position.currentIndexChanged.connect(self._position_changed)
        form.addRow("Position", self.position)
        self.template = QComboBox()
        form.addRow("Prototype", self.template)
        self.prospect = QComboBox()
        for tier, (label, overall, goal) in enumerate(prospects.TIERS):
            self.prospect.addItem(label if overall is None else f"{label} ({overall} OVR)", tier)
        form.addRow("Prospect tier", self.prospect)
        prospect_help = QLabel(
            "1st Day: backup, Slot WR or Nickel CB. 2nd Day: third string or fourth WR/CB. "
            "3rd Day: third string or fifth WR/CB. Undrafted: bottom of the depth chart. "
            "The career keeps the tier's goal label. Playable pre-draft events are planned. "
            "Gunslinger QB has distinct studio ratings. Earned ratings are host-side bookkeeping only.")
        prospect_help.setWordWrap(True)
        form.addRow(prospect_help)
        self.contract = QLabel()
        self.contract.setWordWrap(True)
        form.addRow("On the field", self.contract)
        self.starter = QCheckBox("Lock MyPlayer as a starter at his first club (depth row 1 with a rank lock)")
        self.starter.setChecked(True)
        form.addRow(self.starter)
        self.prospect.currentIndexChanged.connect(
            lambda: self.starter.setEnabled(self.prospect.currentData() == 0))
        self.port = QSpinBox()
        self.port.setRange(1, 8)
        form.addRow("Controller", self.port)
        self.camera = QComboBox()
        self.camera.addItems(["Standard", "Far"])
        form.addRow("Camera", self.camera)
        self._position_changed()
        self.output = QLineEdit()
        self.output.setPlaceholderText("A new folder for the signed save and setup")
        choose_output = QPushButton("Choose folder")
        choose_output.clicked.connect(self._choose_output)
        row = QHBoxLayout()
        row.addWidget(self.output)
        row.addWidget(choose_output)
        form.addRow("Output", row)
        self.create_button = QPushButton("Create MyPlayer")
        self.create_button.clicked.connect(self._create)
        form.addRow(self.create_button)
        layout.addWidget(group)

        preview = QGroupBox("Draft Advisory and 53-man cut risk")
        preview_form = QFormLayout(preview)
        self.advisory_setup = QLineEdit()
        self.advisory_setup.setPlaceholderText("Prepared MyCareer.json")
        self.advisory_choose = QPushButton("Choose prepared setup")
        self.advisory_choose.clicked.connect(self._choose_advisory)
        preview_row = QHBoxLayout()
        preview_row.addWidget(self.advisory_setup)
        preview_row.addWidget(self.advisory_choose)
        preview_form.addRow("Prepared save", preview_row)
        self.advisory_button = QPushButton("Review estimates from save")
        self.advisory_button.clicked.connect(self._review_advisory)
        preview_form.addRow(self.advisory_button)
        self.advisory_result = QLabel("Estimates only. Review a prepared save to see club needs and cut risk.")
        self.advisory_result.setWordWrap(True)
        self.advisory_result.setTextFormat(Qt.PlainText)
        preview_form.addRow(self.advisory_result)
        self.advisory_setup.textChanged.connect(self._invalidate_advisory)
        layout.addWidget(preview)

        # Beta 66 (Supersim job): the saved Supersim choice of an in-game career.
        settings = QGroupBox("MyCareer Settings")
        settings_form = QFormLayout(settings)
        self._career_settings_source = ""
        self.career_settings_path = QLineEdit()
        self.career_settings_path.setReadOnly(True)
        self.career_settings_path.setPlaceholderText("Choose a saved in-game MyCareer")
        self.career_settings_load = QPushButton("Choose career save")
        self.career_settings_load.clicked.connect(self._choose_career_settings)
        source_row = QHBoxLayout()
        source_row.addWidget(self.career_settings_path, 1)
        source_row.addWidget(self.career_settings_load)
        settings_form.addRow("Career", source_row)
        self.career_supersim = QComboBox()
        self.career_supersim.addItems(career_save.SUPERSIM_CHOICES)
        self.career_supersim.setCurrentText("Fast forward")
        self.career_supersim.setEnabled(False)
        settings_form.addRow("Supersim", self.career_supersim)
        self.career_playcall = QComboBox()
        self.career_playcall.addItems(career_save.PLAYCALL_CHOICES)
        self.career_playcall.setEnabled(False)
        settings_form.addRow("Who calls the plays", self.career_playcall)
        caller_help = QLabel(
            "You call every play is the default. By position lets a QB call offense and an ILB "
            "(LB in the one-pool roster) call defense. Coach calls the plays lets you execute "
            "the coach's choice. You keep control before the snap and during the play. "
            "Change the same saved choice in Apartment > Settings.")
        caller_help.setWordWrap(True)
        settings_form.addRow(caller_help)
        note = QLabel("New in-game careers default to Fast forward. Choose a save to "
                      "read its setting, then export a copy to change it. "
                      "During a game, B cancels fast forward. The same three choices "
                      "are in-game under Apartment > Settings > Supersim.")
        note.setWordWrap(True)
        settings_form.addRow(note)
        self.career_settings_export = QPushButton("Export career save copy")
        self.career_settings_export.setEnabled(False)
        self.career_settings_export.clicked.connect(self._export_career_settings)
        settings_form.addRow(self.career_settings_export)
        layout.addWidget(settings)

        group = QGroupBox("Crib movie cut")
        form = QFormLayout(group)
        help_text = QLabel(crib.HELP_TEXT)
        help_text.setWordWrap(True)
        form.addRow(help_text)
        self.image = QLineEdit()
        self.image.setPlaceholderText("Open a game image in Studio, or choose one here")
        choose_image = QPushButton("Choose image")
        choose_image.clicked.connect(self._choose_image)
        row = QHBoxLayout()
        row.addWidget(self.image)
        row.addWidget(choose_image)
        form.addRow("Game image", row)
        self.review_button = QPushButton("Review movie cut")
        self.review_button.clicked.connect(self._review)
        self.rebuild_button = QPushButton("Build smaller image")
        self.rebuild_button.setEnabled(False)
        self.rebuild_button.clicked.connect(self._rebuild)
        self.image.textChanged.connect(self._invalidate_plan)
        row = QHBoxLayout()
        row.addWidget(self.review_button)
        row.addWidget(self.rebuild_button)
        form.addRow(row)
        layout.addWidget(group)
        self.result = QLabel("Both options are off in all presets. Noah reports QB play works; this build's "
                             "position behavior still needs a gameplay witness.")
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(self.result.textInteractionFlags() | Qt.TextSelectableByMouse)
        layout.addWidget(self.result)
        layout.addStretch()

    def set_source(self, source):
        self.image.setText(str(source or ""))

    def set_position_pools(self, enabled):
        """Switch the design picker between eleven retail and ten one-pool rows."""
        scheme = "one_pool" if enabled else "retail"
        if scheme == self._position_scheme:
            return
        old_code = self.position.currentData()
        old_variant = self.template.currentData()
        self._position_scheme = scheme
        self._invalidate_advisory()
        code = roster.replacement_position_code(old_code or 0, scheme)
        self.position.blockSignals(True)
        try:
            self.position.clear()
            for value, short, long_name in career.position_choices(scheme):
                self.position.addItem(f"{short} ({long_name})", value)
            self.position.setCurrentIndex(max(0, self.position.findData(code)))
        finally:
            self.position.blockSignals(False)
        self._position_changed()
        variant_index = self.template.findData(old_variant)
        if variant_index >= 0:
            self.template.setCurrentIndex(variant_index)

    def showEvent(self, event):
        self.set_position_pools(bool(self.position_pools_enabled()))
        super().showEvent(event)

    def _position_changed(self):
        """Templates follow the position: the native styles of the active scheme."""
        code = self.position.currentData()
        self.template.clear()
        for label, variant in prospects.prototypes(code, scheme=self._position_scheme):
            self.template.addItem(label, variant)
        if code == 0:
            self.template.setCurrentIndex(3)  # historical Pocket default
        if self.template.count() == 0:
            self.template.addItem("Keep the generated prospect ratings (no retail template)", None)
        group = career.position_group(code)
        proved, hypothesis = career.POSITION_CONTRACT[group]
        self.contract.setText(f"{group}: {proved}. {hypothesis}. This build's rendered play is unwitnessed.")

    def _invalidate_plan(self):
        self._plan = None
        self.rebuild_button.setEnabled(False)

    def _choose_career_settings(self):
        if self._task is not None:
            return
        source, _ = QFileDialog.getOpenFileName(
            self, "Choose a saved MyCareer", "",
            "Xbox saves (*.zip SAVEGAME.DAT);;All files (*)")
        if not source:
            return

        def read_choice():
            container = roster.SaveContainer.load(source)
            return (career_save.supersim_choice(container.savegame),
                    career_save.playcall_choice(container.savegame))

        def loaded(choices):
            choice, caller = choices
            self._career_settings_source = source
            self.career_settings_path.setText(source)
            self.career_supersim.setCurrentText(choice)
            self.career_playcall.setCurrentText(caller)
            self.career_playcall.setEnabled(True)
            self.career_supersim.setEnabled(True)
            self.career_settings_export.setEnabled(True)
            self.result.setText(f"Saved settings: {choice}. {caller}.")

        self._run(read_choice, loaded, writes=False)

    def _export_career_settings(self):
        if self._task is not None or not self._career_settings_source:
            return
        source = self._career_settings_source
        choice = self.career_supersim.currentText()
        caller = self.career_playcall.currentText()
        target, _ = QFileDialog.getSaveFileName(
            self, "Export MyCareer save copy", "MyCareer-settings.zip",
            "Xbox save (*.zip)")
        if not target:
            return

        def exported(receipt):
            self.result.setText(
                f"Exported {receipt['target']}. Supersim: {receipt['supersim']}. "
                f"{receipt['playcall']}. The save signature and read-back passed.")

        self._run(lambda: career_save.write_settings(
            source, target, supersim=choice, playcall=caller), exported, label="The MyCareer settings file")

    def _reset_colleges(self):
        self.college.clear()
        self.college.addItem("Keep prospect college", None)

    def _load_colleges(self):
        source = self.save.text().strip()
        if not source:
            self.result.setText("Choose a draft save before loading its colleges.")
            return

        def read():
            payload = roster.SaveContainer.load(source).savegame
            doc = roster.RosterDocument(payload, base=roster.find_block_base(payload))
            return doc.colleges

        def done(colleges):
            if source != self.save.text().strip():
                self.result.setText("The draft save changed. Load its colleges again.")
                return
            self._reset_colleges()
            for name in colleges:
                self.college.addItem(name, name)
            self.result.setText("Colleges loaded from the draft save.")

        self._run(read, done, writes=False)

    def _invalidate_advisory(self):
        self.advisory_result.setText("Estimates need a fresh review of the prepared save and roster mode.")

    def _choose_advisory(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose prepared MyCareer setup", "", "MyCareer setup (*.json)")
        if path:
            self.advisory_setup.setText(path)

    def _review_advisory(self):
        source, scheme = self.advisory_setup.text().strip(), self._position_scheme
        self._invalidate_advisory()
        if not source:
            self.result.setText("Create MyPlayer or choose a prepared MyCareer.json before reviewing estimates.")
            return

        def done(report):
            if source != self.advisory_setup.text().strip() or scheme != self._position_scheme:
                self._invalidate_advisory()
                return
            rows = [report['label'], report['note']]
            for club in report['clubs'][:6]:
                rows.append(f"{club['club']}: {club['position_count']} at position, target {club['target']}, "
                            f"maximum {club['maximum']}; need {club['shortfall']}. "
                            f"53-man cut risk: {club['cut_risk']} (estimated position rank "
                            f"{club['projected_position_rank']}, roster {club['projected_roster']}).")
            rows.append("Equal ratings favor incumbents. Risk reflects position capacity and the 53-man limit.")
            self.advisory_result.setText("\n".join(rows))
            self.result.setText("Draft Advisory refreshed from the prepared save. Estimates only.")

        self._run(lambda: advisory.review_prepared(source, scheme=scheme), done, writes=False)

    def _choose_save(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Franchise draft save", "",
                                             "Xbox saves (*.zip SAVEGAME.DAT);;All files (*)")
        if path:
            self.save.setText(path)

    def _choose_output(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a parent folder")
        if path:
            self.output.setText(str(Path(path) / "MyCareer"))

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose game image", "", "Game images (*.iso)")
        if path:
            self.set_source(path)

    def _run(self, action, done, *, writes=True, label="The MyCareer save"):
        if self._task is not None:
            return
        if writes:
            # b81: a close is refused while this runs (task_delivery.writes_in_progress)
            action = writing(self, label, action, QThreadPool.globalInstance())
        self.career_settings_load.setEnabled(False)
        self.career_settings_export.setEnabled(False)
        self.career_supersim.setEnabled(False)
        self.career_playcall.setEnabled(False)
        self.create_button.setEnabled(False)
        self.college_load.setEnabled(False)
        self.advisory_button.setEnabled(False)
        self.review_button.setEnabled(False)
        self.rebuild_button.setEnabled(False)
        self.result.setText("Working. The source stays available while this copy is prepared.")
        task = _Task(action)
        self._task = task

        def finished(result, error):
            self._task = None
            self.career_settings_load.setEnabled(True)
            self.career_settings_export.setEnabled(bool(self._career_settings_source))
            self.career_supersim.setEnabled(bool(self._career_settings_source))
            self.career_playcall.setEnabled(bool(self._career_settings_source))
            self.create_button.setEnabled(True)
            self.college_load.setEnabled(True)
            self.advisory_button.setEnabled(True)
            self.review_button.setEnabled(True)
            self.rebuild_button.setEnabled(self._plan is not None)
            if error:
                self.result.setText(error)
            else:
                done(result)

        task.signals.finished.connect(finished)
        QThreadPool.globalInstance().start(task)

    def _create(self):
        source, output = self.save.text().strip(), self.output.text().strip()
        if not source or not output or not self.first.text().strip() or not self.last.text().strip():
            self.result.setText("Choose the draft save and output folder, and enter MyPlayer's first and last name.")
            return
        options = dict(first=self.first.text().strip(), last=self.last.text().strip(),
                       position=self.position.currentData(), template=self.template.currentData(),
                       port=self.port.value() - 1, camera=self.camera.currentIndex(),
                       starter_lock=self.starter.isChecked(), scheme=self._position_scheme,
                       prospect_tier=self.prospect.currentData(), college=self.college.currentData())
        for field in ("jersey", "height", "weight"):
            control = getattr(self, field)
            options[field] = control.value() if control.value() > control.minimum() else None

        def done(receipt):
            self.setup_path = str(Path(receipt["output"]) / "MyCareer.json")
            self.advisory_setup.setText(self.setup_path)
            self.setup_ready.emit(self.setup_path)
            if "earned_events" in receipt:
                self.earned_events_ready.emit(receipt["earned_events"])
            self.result.setText(f"Created {receipt['myplayer']} ({receipt.get('position', '?')}). Import MyCareer.zip as a "
                                "save, then enable MyCareer in Build with the matching MyCareer.json setup. The normal "
                                "draft chooses the team; choose MyCareer from Game Modes in the built game.")

        self._run(lambda: career.prepare_save(source, output, **options), done)

    def _review(self):
        source = self.image.text().strip()
        if not source:
            self.result.setText("Choose a game image first.")
            return

        def done(planned):
            if self.image.text().strip() != source:
                self.result.setText("The selected image changed. Review the new image first.")
                return
            self._plan = planned
            self.rebuild_button.setEnabled(True)
            mib = planned["disc_bytes_reclaimed"] / 1048576
            self.result.setText(f"23 movies selected. Image saving: {mib:.2f} MiB. "
                                "Trophy Room, awards, profiles, games and furniture stay.")

        self._run(lambda: crib.plan(source), done, writes=False)

    def _rebuild(self):
        if self._plan is None:
            return
        output, _ = QFileDialog.getSaveFileName(self, "Write a smaller game image", "", "Game images (*.iso)")
        if not output:
            return
        source, planned = self.image.text().strip(), self._plan

        def done(receipt):
            self.result.setText(f"Built {receipt['output']}. All retained resource hashes passed. "
                                "EXPERIMENTAL / UNWITNESSED: check the Trophy Room and movie choices in game.")

        self._run(lambda: crib.rebuild(source, output, expected_plan=planned), done, label="The rebuilt MyCareer disc")


__all__ = ["MyCareerPanel"]
