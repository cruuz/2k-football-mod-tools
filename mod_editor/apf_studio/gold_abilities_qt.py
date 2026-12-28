"""Install, remove or export the opt-in five-abilities patch for Gold created players."""
from pathlib import Path
import tempfile

from PyQt5.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                             QMessageBox, QPushButton, QVBoxLayout)

from mod_editor.core import apf2k8_gold_abilities as model
from mod_editor.core.errors import ValidationError
from .launcher import LaunchError

KIND = "gold_abilities"
HELP = ("In All-Pro Football 2K8 a created player can have one ability at Bronze, two at Silver and three at Gold. "
        "The game raises Gold to five after you unlock all 50 trophies. This Xenia patch gives you the five right "
        "away. Install it, restart Xenia, then create or edit a Gold player and pick up to five abilities. "
        "Your profile's trophies are not changed. It does not add abilities by itself, and it is a Xenia patch: "
        "on a console the 50 trophies are the way to get it.")


class GoldAbilitiesDialog(QDialog):
    def __init__(self, launcher, parent=None):
        super().__init__(parent)
        self.launcher = launcher
        self.setWindowTitle("Five abilities for Gold players")
        self.resize(620, 300)
        root = QVBoxLayout(self)
        note = QLabel(HELP)
        note.setWordWrap(True)
        root.addWidget(note)
        self.profile = QComboBox()
        for profile, label in zip(model.PROFILES, ("Base game (no Title Update)", "Title Update 1.1")):
            self.profile.addItem(label, profile)
        self.profile.setAccessibleName("Game version")
        root.addWidget(self.profile)
        buttons = QHBoxLayout()
        self.install_button = QPushButton("Install…")
        self.remove_button = QPushButton("Remove")
        self.export_button = QPushButton("Export…")
        for button, action in ((self.install_button, self.install), (self.remove_button, self.remove),
                               (self.export_button, self.export)):
            button.clicked.connect(lambda _=False, action=action: action())
            buttons.addWidget(button)
        root.addLayout(buttons)
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        root.addWidget(close)
        self.refresh()

    def refresh(self):
        self.status.setText(self.launcher.pass_fetch_status(kind=KIND)["message"])

    def _attempt(self, action):
        try:
            action()
        except (OSError, ValueError, ValidationError, LaunchError) as exc:
            self.status.setText(str(exc))
            return False
        return True

    def install(self):
        if not self.launcher.settings.configured:
            self.status.setText("Configure Xenia Edge or Canary in the Studio first, then install the patch.")
            return
        if QMessageBox.question(
                self, "Install the patch?",
                "Install the five-abilities patch and enable Xenia patches? This also activates other installed "
                "patches marked enabled. Restart Xenia after changing patches.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return

        def action():
            with tempfile.TemporaryDirectory(prefix="apf-gold-abilities-") as temporary:
                source = Path(temporary) / model.FILENAME
                model.write_patch(model.PatchDocument(self.profile.currentData(), True), source)
                self.launcher.install_pass_fetch_patch(source, kind=KIND, consent=True)
        if self._attempt(action):
            self.refresh()

    def remove(self):
        if self._attempt(lambda: self.launcher.remove_pass_fetch_patch(kind=KIND)):
            self.refresh()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export patch", model.FILENAME, "Xenia patch (*.patch.toml)")
        if path and self._attempt(lambda: model.write_patch(
                model.PatchDocument(self.profile.currentData(), True), Path(path))):
            self.status.setText(f"Exported to {path}. {self.profile.currentText()} only.")
