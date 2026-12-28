"""Share tab: create a ``.2k5patch`` from a patched copy, or apply one to your own disc.

Sits next to the ESPN Scorebug & Ticker tab.  A patch file carries only the bytes that
differ from the base disc image (each run pinned to the hash of the bytes it replaces),
the creator's source assets and a recipe of the studio operations -- never the disc.
Applying copies the reader's own disc image and splices the runs into the copy after
verifying every run; a wrong base is refused before anything is written.  All disc work
runs in the background so the studio stays responsive.
"""

from __future__ import annotations

from mod_editor.gui.ux_text import plain_error

from collections.abc import Callable
from pathlib import Path
import time
import threading

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal
from mod_editor.gui.task_delivery import roomy_pool, writing  # b780 CI: 8 MiB worker stacks (macOS)
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from mod_editor.core import mod_build, modpack, platform_compat
from mod_editor.core import nfl2k5_console_memory as console_memory  # b780-m64b
from mod_editor.gui.ux_text import XEMU_LINE, Details, FlowLayout, WrappedLabel, disc_next_steps
from mod_editor.gui.ux_text import XEMU_SETUP_STEPS  # b780-uxfix
from mod_editor.gui.task_delivery import bound

IMAGE_FILTER = "Disc images (*.iso *.xiso);;All files (*)"
PACK_FILTER = f"2K5 disc patches (*{modpack.EXTENSION});;All files (*)"
PROJECT_FILTER = f"2K5 Mod Studio projects (*{modpack.PROJECT_EXTENSION});;All files (*)"
ASSET_FILTER = "Source files (*.png *.wav *.json *.txt *.csv);;All files (*)"


PATH_CAPTION = 170      # the captions of the file rows, so their fields line up


def _human(count: int) -> str:
    value = float(count)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{count} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{count} B"


class _Signals(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(str, object, object)  # disc byte counts exceed signed 32-bit Qt ints


class _Task(QRunnable):
    def __init__(self, operation: Callable[[modpack.ProgressSink], object]) -> None:
        super().__init__()
        self.signals = _Signals()
        self._operation = operation
        self.cancelled = threading.Event()

    def run(self) -> None:
        try:
            last = ["", 0.0]
            def progress(stage, done, total):
                if self.cancelled.is_set():
                    raise modpack.ModpackError("Cancelled. Any completed source files can be verified and reused when you resume.")
                now = time.monotonic()
                if stage != last[0] or now - last[1] >= 0.1 or done == total:
                    self.signals.progress.emit(stage, done, total)
                    last[:] = [stage, now]
            self.signals.finished.emit(self._operation(progress))
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(plain_error(exc))


class _Note(WrappedLabel):
    """A result line that takes no room while it has nothing to say."""

    def __init__(self) -> None:
        super().__init__("")
        self.hide()

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.setVisible(bool(text))


class SharePanel(QWidget):
    """Create and apply ``.2k5patch`` files (disc images only, always on copies)."""

    disc_written = pyqtSignal(str)   # a disc copy Apply wrote and verified (Play latest can start it)
    customization_ready = pyqtSignal(dict)

    def __init__(self, facade: object | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._facade = facade
        self._pool = roomy_pool(QThreadPool(self))
        self._task: _Task | None = None
        self.busy = False
        self._pack: modpack.Pack | None = None
        self._check_state: str | None = None
        self._asset_paths: list[Path] = []
        self.last_export: dict | None = None
        self.last_check: dict | None = None
        self.last_apply: dict | None = None
        self._last_build_pair = None
        self._last_build_memory = {}
        self._last_build_identity = None
        self._last_build_compacted = False
        self._build_pair_owned = False     # a finished Build owns base/patched; the open disc must not replace them
        self._progress_stage = None
        self._progress_started = 0.0
        self._followed_source = ""         # the last open disc the install form followed
        self._ready_disc = ""              # b780-uxfix: the disc the Disc ready box offers to show or play
        #: b780-uxfix: set by the Studio: () -> callable or None; the callable starts the latest disc in xemu.
        self.play_hook = None
        self.install_hook = None           # set by the Studio: opens the Home page's installer
        self._build()
        from mod_editor.gui.ux_text import fit_narrow_windows
        fit_narrow_windows(self)    # b780 CI: at the Windows runner's text this tab set the page width (923 px)

    # ------------------------------------------------------------------ the open-disc hook
    def follow_source(self, source: Path | str) -> None:
        """Fill the export "Starting disc" (only while no build owns the pair) and the install "Your disc".

        The install source follows the open disc when it is empty or still holds the previous
        open disc; a disc the user chose by hand stays.  A changed install source invalidates the
        old check report.
        """

        text = str(source)
        if not self._build_pair_owned and not self.base_field.text().strip():
            self.base_field.setText(text)
        current = self.source_field.text().strip()
        if not current or current == self._followed_source:
            if current != text:
                self.source_field.setText(text)
                self._check_state = None
                self.check_status.setText("")
                self.describe_source()
        self._followed_source = text
        self._refresh()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        intro = WrappedLabel(
            "Install SOFTDRINK 2K28 on your own game disc, install another mod file (.2k5patch), or export the disc you built "
            "as a mod file. Your game disc stays as it is.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        intro_details = Details("How a mod file works")
        intro_details.add_text(
            "A mod file holds the bytes that differ from the disc you started from, each pinned to the "
            "bytes it replaces, plus any source files you choose to include and a description of the "
            "studio changes it recognises. Someone with their own copy of the game applies it to a COPY "
            "of their disc; a disc that is not the same starting disc is refused before anything is written.")
        layout.addWidget(intro_details)

        # ---- the easy way: the copy the Build tab just wrote
        quick = QGroupBox("Export mod file")
        quick_layout = QVBoxLayout(quick)
        self.quick_hint = WrappedLabel("Make a disc on the Build tab, then export a .2k5patch to share yourself.")
        self.quick_hint.setWordWrap(True)
        quick_layout.addWidget(self.quick_hint)
        self.quick_target_label = WrappedLabel("")
        self.quick_target_label.setWordWrap(True)
        self.quick_target_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.quick_target_label.hide()
        quick_layout.addWidget(self.quick_target_label)
        quick_row = QHBoxLayout()
        self.quick_export_button = QPushButton("Export mod file…")
        self.quick_export_button.setObjectName("primaryButton")
        self.quick_export_button.setEnabled(False)
        self.quick_export_button.setToolTip("Make a disc on the Build tab first.")
        self.quick_export_button.clicked.connect(self.start_export)
        quick_row.addWidget(self.quick_export_button)
        self.quick_reason = WrappedLabel("Make a disc on the Build tab first.")
        self.quick_reason.setObjectName("throwMuted")
        quick_row.addWidget(self.quick_reason, 1)
        quick_layout.addLayout(quick_row)
        # ---- the same export from any two disc files (collapsed; every field stays reachable)
        self.export_details = Details("Export from existing disc files")
        create_layout = self.export_details.content
        self.base_field, self.base_button = self._path_row(create_layout, "Starting disc", self._choose_base)
        self.patched_field, self.patched_button = self._path_row(create_layout, "Modified disc", self._choose_patched)
        # A patch built on a working copy still applies to retail when every run's expected bytes
        # are the retail bytes. Point this at a retail dump and the pack says so, instead of
        # warning everyone who opens it about a "custom base" that never affected them.
        self.retail_field, self.retail_button = self._path_row(
            create_layout, "Unmodified reference disc (optional)", self._choose_retail)
        form = QFormLayout()
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText("What this mod does, e.g. ESPN scorebug + 80-yard bombs")
        self.name_field.textChanged.connect(self._refresh)
        form.addRow("Name", self.name_field)
        self.author_field = QLineEdit()
        form.addRow("Author", self.author_field)
        self.version_field = QLineEdit()
        self.version_field.setPlaceholderText("1")
        form.addRow("Version", self.version_field)
        self.description_field = QPlainTextEdit()
        self.description_field.setPlaceholderText("Optional notes for the people who install it")
        self.description_field.setMaximumHeight(64)
        form.addRow("Description", self.description_field)
        create_layout.addLayout(form)

        assets_box = QGroupBox("Your source files (optional)")
        assets_layout = QVBoxLayout(assets_box)
        self.assets_list = QListWidget()
        self.assets_list.setMaximumHeight(90)
        assets_layout.addWidget(self.assets_list)
        assets_buttons = QHBoxLayout()
        self.add_assets_button = QPushButton("Add source files…")
        self.add_assets_button.clicked.connect(self._choose_assets)
        assets_buttons.addWidget(self.add_assets_button)
        self.remove_asset_button = QPushButton("Remove selected")
        self.remove_asset_button.clicked.connect(self._remove_selected_assets)
        assets_buttons.addWidget(self.remove_asset_button)
        assets_buttons.addStretch(1)
        assets_layout.addLayout(assets_buttons)
        self.project_field, self.project_button = self._path_row(assets_layout, "Project file (.2k5mod)", self._choose_project)
        assets_note = WrappedLabel("Recognized changes are described automatically. Optional files help others edit your work.")
        assets_note.setWordWrap(True)
        assets_layout.addWidget(assets_note)
        create_layout.addWidget(assets_box)

        self.out_field, self.out_button = self._path_row(create_layout, "Save mod file as", self._choose_out)
        create_actions = QHBoxLayout()
        self.export_button = QPushButton("Export mod file")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.start_export)
        create_actions.addWidget(self.export_button)
        create_actions.addStretch(1)
        create_layout.addLayout(create_actions)
        self.export_status = _Note()
        self.export_status.setWordWrap(True)
        create_layout.addWidget(self.export_status)
        quick_layout.addWidget(self.export_details)

        apply_box = QGroupBox("Install SOFTDRINK 2K28")
        apply_layout = QVBoxLayout(apply_box)
        self.install_hint = WrappedLabel(
            "The Studio downloads the pack for you. To load it yourself, use "
            f"{console_memory.PACK_DOWNLOAD_LINKS}, and choose it below as downloaded.")
        self.install_hint.setOpenExternalLinks(True)
        self.install_hint.setWordWrap(True)
        apply_layout.addWidget(self.install_hint)
        self.install_softdrink_button = QPushButton("Install SOFTDRINK 2K28")
        self.install_softdrink_button.setObjectName("primaryButton")
        self.install_softdrink_button.setToolTip("Choose your NFL 2K5 game file (.iso). The Studio downloads the rest, "
                                                 "or uses a file you already have. Your original is never changed.")
        self.install_softdrink_button.clicked.connect(self.install_softdrink)
        install_row = QHBoxLayout()
        install_row.addWidget(self.install_softdrink_button)
        install_row.addStretch(1)
        apply_layout.addLayout(install_row)
        self.customize_softdrink_button = QPushButton("Customize SOFTDRINK 2K28…")
        self.customize_softdrink_button.clicked.connect(self.customize_softdrink)
        customize_row = QHBoxLayout()
        customize_row.addWidget(self.customize_softdrink_button)
        self.customize_memory_caption = QLabel(console_memory.SHARE_CHOICE_CAPTION)
        customize_row.addWidget(self.customize_memory_caption)
        self.customize_memory_combo = QComboBox()
        self.customize_memory_combo.addItem("Use the selected pack's edition", None)
        for value in console_memory.CHOICES:
            self.customize_memory_combo.addItem(console_memory.LABELS[value], value)
        self.customize_memory_combo.setAccessibleName("Customize SOFTDRINK 2K28: build for console memory")
        self.customize_memory_combo.setToolTip(
            "Use the pack's edition or choose a target for this customization. " + console_memory.SHARE_CHOICE_HELP)
        self.customize_memory_combo.setMinimumWidth(220)
        self.customize_memory_caption.setBuddy(self.customize_memory_combo)
        customize_row.addWidget(self.customize_memory_combo, 1)
        apply_layout.addLayout(customize_row)
        self.memory_note = WrappedLabel(console_memory.SHARE_NOTE)
        self.memory_note.setObjectName("throwMuted")
        self.memory_note.setWordWrap(True)
        self.memory_note.setAccessibleName("SOFTDRINK 2K28 pack memory")
        apply_layout.addWidget(self.memory_note)
        self.pack_field, self.pack_button = self._path_row(apply_layout, "Mod file (.2k5patch)", self._choose_pack)
        self.pack_summary = WrappedLabel("Choose a .2k5patch file to see what it does.")
        self.pack_summary.setWordWrap(True)
        self.pack_summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        apply_layout.addWidget(self.pack_summary)
        self.source_field, self.source_button = self._path_row(apply_layout, "Your game disc (.iso)", self._choose_source)
        # Which disc this is decides whether a byte-run patch can ever apply, so say it as soon
        # as the path is known rather than after a check has counted 2,802 mismatching runs.
        self.source_identity = _Note()
        self.source_identity.setWordWrap(True)
        self.source_identity.setTextInteractionFlags(Qt.TextSelectableByMouse)
        apply_layout.addWidget(self.source_identity)
        self.check_status = _Note()
        self.check_status.setWordWrap(True)
        apply_layout.addWidget(self.check_status)
        self.target_field, self.target_button = self._path_row(apply_layout, "Save disc copy as", self._choose_target)
        apply_actions = FlowLayout()      # b779 rv1: wraps instead of setting the page width
        self.check_button = QPushButton("Check it fits my disc")
        self.check_button.setEnabled(False)
        self.check_button.clicked.connect(self.start_check)
        apply_actions.addWidget(self.check_button)
        self.apply_button = QPushButton("Make disc with this mod")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.start_apply)
        apply_actions.addWidget(self.apply_button)
        apply_layout.addLayout(apply_actions)
        self.apply_status = _Note()
        self.apply_status.setWordWrap(True)
        apply_layout.addWidget(self.apply_status)
        layout.addWidget(apply_box)
        layout.addWidget(quick)

        self.progress_label = _Note()
        layout.addWidget(self.progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(lambda: self._task.cancelled.set() if self._task else None)
        self.cancel_button.hide()
        layout.addWidget(self.cancel_button)
        layout.addStretch(1)
        self.pack_field.textChanged.connect(self._pack_edited)
        self.pack_field.editingFinished.connect(self._open_typed_pack)
        self.source_field.textChanged.connect(self._source_edited)
        self.source_field.editingFinished.connect(self.describe_source)

    def _invalidate_check(self):
        self._check_state = None
        self.last_check = None
        self.check_status.clear()
        self.apply_status.clear()
        self._refresh()

    def _pack_edited(self):
        if self._pack is not None:
            self.customize_memory_combo.setCurrentIndex(0)
        self._pack = None
        self.pack_summary.clear()
        self.memory_note.setText(console_memory.SHARE_NOTE)
        self._invalidate_check()

    def _open_typed_pack(self):
        path = self.pack_field.text().strip()
        if path and self._pack is None:
            self.load_pack(Path(path))

    def _source_edited(self):
        self.source_identity.clear()
        self._invalidate_check()

    def _path_row(self, parent: QVBoxLayout, label: str, chooser: Callable[[], None]) -> tuple[QLineEdit, QPushButton]:
        row = QHBoxLayout()
        caption = WrappedLabel(label)
        caption.ensurePolished()
        caption.setFixedWidth(max(PATH_CAPTION, caption.fontMetrics().horizontalAdvance("Save the new disc as") + 8))
        row.addWidget(caption)
        field = QLineEdit()
        field.textChanged.connect(self._refresh)
        row.addWidget(field, 1)
        button = QPushButton("Choose…")
        button.clicked.connect(chooser)
        row.addWidget(button)
        parent.addLayout(row)
        return field, button

    # ------------------------------------------------------------------ hooks (overridable in tests)
    def _confirm(self, title: str, text: str) -> bool:
        answer = QMessageBox.question(self, title, text, QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel)
        return answer == QMessageBox.Ok

    def _notify(self, kind: str, title: str, text: str) -> None:
        if kind == "error":
            QMessageBox.critical(self, title, text)
        elif title == "Disc ready" and self._ready_disc:
            # b780-uxfix: Play in xemu (when the Studio can start it) and Show in folder, not only OK
            from mod_editor.gui.ux_text import show_disc_ready
            play = self.play_hook() if callable(self.play_hook) else None
            show_disc_ready(self, title, text, self._ready_disc, play=play)
        else:
            QMessageBox.information(self, title, text)

    # ------------------------------------------------------------------ state
    def _refresh(self) -> None:
        self.install_softdrink_button.setEnabled(not self.busy)
        self.customize_softdrink_button.setEnabled(not self.busy)
        self.customize_memory_combo.setEnabled(not self.busy)  # b780-m64b
        for widget in (self.pack_field, self.pack_button, self.source_field, self.source_button, self.target_field, self.target_button):
            widget.setEnabled(not self.busy)
        self.quick_export_button.setEnabled(self._build_pair_owned and not self.busy and
                                            self._last_build_pair == (Path(self.base_field.text()), Path(self.patched_field.text())))
        if self.busy:
            for button in (self.export_button, self.check_button, self.apply_button):
                button.setEnabled(False)
            return
        self.export_button.setEnabled(bool(self.base_field.text() and self.patched_field.text()
                                           and self.out_field.text() and self.name_field.text().strip()))
        have_pack = self._pack is not None
        self.check_button.setEnabled(have_pack and bool(self.source_field.text()))
        self.apply_button.setEnabled(have_pack and self._check_state == "ready" and bool(self.target_field.text()))

    def prefill_from_build(self, receipt: dict) -> None:
        """Fill the export form from a Build-tab receipt so one click exports a .2k5patch beside the copy."""
        source, target = Path(str(receipt.get("source", ""))), Path(str(receipt.get("target", "")))
        if not source.name or not target.name:
            return
        pair = (source, target)
        plan = receipt.get("plan") if isinstance(receipt.get("plan"), dict) else {}
        self._last_build_compacted = bool(receipt.get("disc_compaction"))
        self._last_build_memory = {key: plan[key] for key in ("console_memory", "k128_memory") if key in plan}
        digest = (receipt.get("outcome") or {}).get("output", {}).get("sha256") or (receipt.get("result") or {}).get("image_sha256")
        identity = (pair, digest, plan)
        if self._last_build_identity != identity:
            self.set_assets([])
            self.project_field.clear()
            self.retail_field.clear()
            self.name_field.setText(str(plan.get("name") or "My NFL 2K5 patch"))
            self.author_field.setText(str(plan.get("author") or ""))
            self.version_field.setText(str(plan.get("version") or "1"))
            self.description_field.setPlainText(str(plan.get("notes") or ""))
        self._last_build_identity = identity
        self._last_build_pair = pair
        self.base_field.setText(str(source))
        self.patched_field.setText(str(target))
        self._build_pair_owned = True
        self.out_field.setText(str(target.with_name(target.name.split(".xiso")[0] + modpack.EXTENSION)))
        self.quick_export_button.setToolTip("Writes the mod file named below, next to the disc you just made.")
        self.quick_reason.hide()
        self.quick_target_label.setText(f"From {source.name} to {target.name}.\nMod file: {self.out_field.text()}")
        self.quick_target_label.show()
        self.export_status.setText("Ready: press Export mod file to write the mod file next to your copy.")
        self._refresh()

    def set_assets(self, paths: list[Path]) -> None:
        self._asset_paths = [Path(path) for path in paths]
        self.assets_list.clear()
        for path in self._asset_paths:
            self.assets_list.addItem(str(path))
        self._refresh()

    def load_pack(self, path: Path, *, keep_customization_target: bool = False) -> None:
        """Read a patch file's manifest (fast; no disc access) and show its summary."""

        if not keep_customization_target and self._pack is not None and not platform_compat.paths_alias(path, self._pack.path):
            self.customize_memory_combo.setCurrentIndex(0)
        self.pack_field.blockSignals(True)
        self.pack_field.setText(str(path))
        self.pack_field.blockSignals(False)
        self._invalidate_check()
        try:
            self._pack = modpack.load(path)
        except (modpack.ModpackError, OSError) as exc:
            self._pack = None
            self.pack_summary.setText(f"Couldn't open this mod file: {exc}")
            self._refresh()
            return
        self.pack_summary.setText(self.summarize(modpack.inspect(self._pack)))
        if console_memory.of(self._pack.manifest.recipe) == 64:
            self.memory_note.setText("This patch installs a 64 MB disc. In xemu, set System Memory to 64 MiB. "
                                     "Customize uses the Build for choice above.")
        else:
            self.memory_note.setText(console_memory.SHARE_NOTE)
        self._refresh()

    @staticmethod
    def summarize(info: dict) -> str:
        if info.get("format") == 3:
            bundle = (info.get("recipe") or {}).get("sources_bundle")
            sources = (f"Installing needs nothing else. To customize it, also download {bundle['name']} "
                       f"({_human(bundle['size'])}) from the same page." if bundle else
                       f"Sources: {_human(info['assets_bytes'])}.")
            base = ("clean USA Xbox dumps" if info["base"].get("is_retail_equivalent") else "the author’s starting game files")
            return (f"{info['name']}  v{info['version'] or '-'}  by {info['author'] or 'unknown'}\n"
                    f"{info['description']}\n{len(info['files'])} verified game files. Pack {_human(info['pack_bytes'])}. "
                    f"Accepts {base} with different file order or a video partition. {sources}")
        base = info["base"]
        lines = [f"{info['name']}  v{info['version'] or '-'}  by {info['author'] or 'unknown'}"]
        if info["description"]:
            lines.append(info["description"])
        lines.append(f"{info['runs']} run(s), {_human(info['bytes'])} changed; patch file {_human(info['pack_bytes'])}; "
                     f"created {info['created'] or '?'} with {info['tool'].get('name') or '?'} {info['tool'].get('version') or ''}")
        if info.get("patch_operations"):
            labels = {"byte_runs": "Byte changes", "xbe_grow": "SPECIAL executable growth",
                      "file_replace": "Named file replacement", "file_grow": "Named file growth", "file_shrink": "Named file shrink"}
            lines.append("Disc operations: " + ", ".join(labels.get(op["name"], op["name"]) for op in info["patch_operations"]))
        if info.get("result", {}).get("size", base["size"]) != base["size"]:
            lines.append(f"Disc size: {_human(base['size'])} → {_human(info['result']['size'])}.")
        if base["is_retail"]:
            lines.append("Base: the retail disc image.")
        elif base.get("is_retail_equivalent"):
            lines.append("Base: retail-equivalent. The author built on a working copy, but every byte this "
                         "patch changes was proved against the retail disc image, so a retail dump takes it.")
        else:
            lines.append(f"Base: NOT the retail disc image ({base['label'] or 'custom'}); your copy must match that base.")
        if info["regions"]:
            lines.append("Touches: " + ", ".join(f"{region['name']} ({region['runs']} run(s), {_human(region['bytes'])})"
                                                 for region in info["regions"]))
        if info["recipe_lines"]:
            lines.append("Recipe: " + "; ".join(info["recipe_lines"]))
        if info["assets"]:
            lines.append(f"Assets ({len(info['assets'])}, {_human(info['assets_bytes'])}): "
                         + ", ".join(asset["path"].split("/", 1)[1] for asset in info["assets"]))
        else:
            lines.append("Assets: none bundled")
        return "\n".join(lines)

    def apply_check_report(self, report: dict) -> None:
        """Populate from a check report (also used by tests)."""

        self.last_check = report
        self._check_state = report["state"]
        word = {"ready": "Ready to apply", "applied": "Already installed",
                "mismatch": "Doesn't match this mod's required starting disc"}.get(
            str(report["state"]), str(report["state"]).replace("_", " ").capitalize())
        self.check_status.setText(f"{word}: {report['explanation']}")
        self._refresh()

    # ------------------------------------------------------------------ choosers
    def _choose_file(self, field: QLineEdit, title: str, filters: str) -> Path | None:
        chosen, _f = QFileDialog.getOpenFileName(self, title, str(Path.home()), filters)
        if not chosen:
            return None
        field.setText(chosen)
        return Path(chosen)

    def _choose_base(self) -> None:
        self._choose_file(self.base_field, "Choose the base disc image", IMAGE_FILTER)

    def _choose_patched(self) -> None:
        self._choose_file(self.patched_field, "Choose the patched copy", IMAGE_FILTER)

    def _choose_retail(self) -> None:
        self._choose_file(self.retail_field, "Choose a retail disc image to prove the patch against", IMAGE_FILTER)

    def _choose_project(self) -> None:
        self._choose_file(self.project_field, "Choose a studio project to embed", PROJECT_FILTER)

    def _choose_assets(self) -> None:
        chosen, _f = QFileDialog.getOpenFileNames(self, "Choose source files to bundle", str(Path.home()), ASSET_FILTER)
        if chosen:
            self.set_assets(self._asset_paths + [Path(item) for item in chosen])

    def _remove_selected_assets(self) -> None:
        rows = sorted({index.row() for index in self.assets_list.selectedIndexes()}, reverse=True)
        for row in rows:
            del self._asset_paths[row]
        self.set_assets(self._asset_paths)

    def _choose_out(self) -> None:
        suggested = (self.name_field.text().strip() or "my-edits").replace("/", "-") + modpack.EXTENSION
        chosen, _f = QFileDialog.getSaveFileName(self, "Save the mod file as", suggested, PACK_FILTER)
        if chosen:
            if not chosen.casefold().endswith(modpack.EXTENSION):
                chosen += modpack.EXTENSION
            self.out_field.setText(chosen)

    def _choose_pack(self) -> None:
        path = self._choose_file(self.pack_field, "Choose a mod file (.2k5patch)", PACK_FILTER)
        if path is not None:
            self.load_pack(path)

    def _choose_source(self) -> None:
        if self._choose_file(self.source_field, "Choose your game disc (.iso)", IMAGE_FILTER) is not None:
            self._check_state = None
            self.check_status.setText("")
            self.describe_source()
            self._refresh()
            if self._pack is not None:
                self.start_check()

    def _wrong_file(self, title: str, text: str, details: str) -> bool:
        """Say in plain words why a chosen file cannot be used; True means "Choose again" (b780-uxfix)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        box.setInformativeText("Nothing was changed.")
        if details:
            box.setDetailedText(details)
        again = box.addButton("Choose again", QMessageBox.AcceptRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(again)
        box.setEscapeButton(cancel)
        box.exec_()
        return box.clickedButton() is again

    @staticmethod
    def game_file_problem(path: str | Path, *, original: bool = False) -> tuple[str, str] | None:
        """Plain words for a step-1 choice that is clearly not a game file, plus the technical reason; else None.

        b780-uxfix: a text file or a folder was only refused after all three choosers, in words like
        "no XDVDFS game partition found", without naming the file. Only what is plainly not an Xbox game
        file is stopped here; a disc of the wrong game or a modified one still gets the full check later.
        ``original`` (the first page, beta 81) also stops those and a dump with files left out: SOFTDRINK 2K28 can't be made from
        them, which was only said after the 2 GB download.
        """
        target = Path(path)
        name = target.name or str(target)
        if target.is_dir():
            return (f'"{name}" is a folder. The installer needs the single NFL 2K5 game file that ends in .iso '
                    "(usually 4 to 7 GB). A folder of game files has to be made into one .iso file first.",
                    f"Folder: {target}")
        if target.suffix.casefold() in (".zip", ".7z", ".rar"):
            return (f'"{name}" is a {target.suffix.lower()} file. Unzip it first, then choose the .iso inside.',
                    f"File: {target}")
        try:
            from mod_editor.core import nfl2k5_disc_identity as identity
            found = identity.identify(target)
        except Exception as exc:  # noqa: BLE001 -- an unreadable file is a wrong file here
            return (f'"{name}" could not be read as a game file. Choose the NFL 2K5 file that ends in .iso.',
                    f"{target}\n{exc}")
        if found.kind == identity.KIND_NOT_A_DISC:
            return (f'"{name}" is not an NFL 2K5 game file. Choose the file that ends in .iso (usually 4 to 7 GB).',
                    f"{target}\n{found.headline}\n{found.detail}")
        if original:
            details = f"{target}\n{found.headline}\n{found.detail}"
            wanted = "SOFTDRINK 2K28 is made from your original ESPN NFL 2K5 (USA) game file. Choose that one."
            if found.kind == identity.KIND_STUDIO_BUILT:
                return f'"{name}" is a disc that was already made with the 2K5 Mod Studio. {wanted}', details
            if found.kind == identity.KIND_MODIFIED:
                return f'"{name}" is NFL 2K5, but another mod or roster is already on it. {wanted}', details
            if not {"default.xbe", "vc_53450030/0"} <= found.files.keys():
                return f'"{name}" is an Xbox disc of another game. {wanted}', details
            short = [file for file, _offset, _size in identity.RETAIL_LAYOUT if not found.files.get(file, {}).get("retail_size_ok")]
            if short:   # the install compares every file of the disc, so it would refuse this one too, after the download
                return (f'"{name}" is NFL 2K5, but not the whole disc. Missing, or not in the original size: {", ".join(short[:3])}'
                        f'{" and more" if len(short) > 3 else ""}. Dump your own disc again as one full .iso, with a tool or '
                        "setting that leaves nothing out. If you made the .iso from a game folder, the folder needs these files "
                        "too: copy them from your disc, then make the .iso again.",
                        f"{target}\nMissing, or not in the original size: {', '.join(short)}")
        return None

    def install_softdrink(self) -> None:
        """One action: choose source, pack and destination; verification is part of apply."""
        if self.busy:
            return
        if self.install_hook is not None:   # in the Studio the Home page installs (it can also download the file)
            self.install_hook()
            return
        # b780-uxfix: the choosers start at the game file already open (or chosen last) and at Downloads for the
        # patch, not in the program's own folder
        opened = self.source_field.text().strip()
        downloads = Path.home() / "Downloads"
        while True:
            source, _ = QFileDialog.getOpenFileName(self, "1 of 3: Choose your unmodified ESPN NFL 2K5 USA Xbox image file (an .iso or .xiso, not a game folder)", opened, IMAGE_FILTER)
            if not source:
                return
            problem = self.game_file_problem(source)   # b780-uxfix: checked now, not after step 3
            if problem is None:
                break
            if not self._wrong_file("That file is not the NFL 2K5 game", *problem):
                return
        last_pack = self.pack_field.text().strip()
        while True:
            pack_path, _ = QFileDialog.getOpenFileName(
                self, "2 of 3: Choose the downloaded .2k5patch file (do not extract it)",
                last_pack or (str(downloads) if downloads.is_dir() else ""), PACK_FILTER)
            if not pack_path:
                return
            self.load_pack(Path(pack_path))
            if self._pack is not None:
                break
            # b780-uxfix: a wrong patch file stopped the installer with one small status line
            if not self._wrong_file(
                    "That file is not a SOFTDRINK 2K28 patch",
                    f'"{Path(pack_path).name}" is not a SOFTDRINK 2K28 patch. Choose the file that ends in .2k5patch '
                    "(about 2 GB for Full, 1.5 GB for LITE) from the SOFTDRINK download page, as downloaded.",
                    self.pack_summary.text()):
                return
        if self._pack.manifest.raw.get("format") != 3:
            self._notify("error", "Choose a file pack", "This installer needs the SOFTDRINK format-3 pack. Older packs use the controls below.")
            return
        target, _ = QFileDialog.getSaveFileName(self, "3 of 3: Save the new SOFTDRINK 2K28 image", str(Path(source).with_name(
            f"SOFTDRINK 2K28{console_memory.FILE_NAME_ENDING[console_memory.of(self._pack.manifest.recipe)]}.xiso.iso")), IMAGE_FILTER)
        if not target:
            return
        if not Path(target).suffix:
            target += ".xiso.iso"
        self.source_field.setText(source)
        self.target_field.setText(target)
        self.check_status.setText("")    # b780-uxfix: an earlier try's error must not sit beside the new files
        self.apply_status.setText("")
        self.describe_source()
        self.start_file_install()

    def start_file_install(self) -> None:
        if self._pack is None or self._pack.manifest.raw.get("format") != 3:
            return
        pack = self._pack
        source, target = (platform_compat.io_path(self.source_field.text()),
                          platform_compat.io_path(self.target_field.text()))
        if any(platform_compat.paths_alias(target, p) for p in (source, pack.path)):
            self._apply_failed("Output must be a different file from every input.")
            return
        replacing = target.stat() if target.exists() else None
        overwrite = replacing is not None
        if overwrite and not self._confirm("Replace existing output?", f"Replace {target} with the verified installation?"):
            return
        self.apply_status.setText("Checking clean game files before installation…")
        def operation(progress):
            from mod_editor.core import nfl2k5_marks_store
            receipt = modpack.apply(pack, source, target, overwrite=overwrite, replacing=replacing, progress=progress)
            return nfl2k5_marks_store.after_install(pack, receipt)
        self._start(operation, self._apply_done, self._apply_failed)

    def customize_softdrink(self) -> None:
        if self.busy:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose the SOFTDRINK pack", "", PACK_FILTER)
        if not path:
            return
        self.load_pack(Path(path), keep_customization_target=True)
        if self._pack is None:
            return
        pack = self._pack
        if pack.manifest.recipe.get("schema") != "softdrink_sources/v1" and not pack.manifest.recipe.get("sources_bundle"):
            self._notify("error", "Editable sources required", "Choose a SOFTDRINK patch that includes editable Studio sources or its matching sources bundle.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder for editable sources (existing verified files can be resumed)")
        if not folder:
            return
        bundle = None
        if pack.manifest.recipe.get("sources_bundle"):
            wanted = pack.manifest.recipe["sources_bundle"]
            bundle, _ = QFileDialog.getOpenFileName(self, f"Choose {wanted.get('name') or 'the sources file'}", str(pack.path.parent),
                                                    "SOFTDRINK sources (*.2k5sources);;All files (*)")
            if not bundle:
                self.apply_status.setText(f"Customizing needs {wanted.get('name') or 'the sources file'} "
                                          f"({_human(wanted['size'])}) from the page where you downloaded the pack. "
                                          "Installing works without it.")
                return
        def operation(progress):
            from mod_editor.core import modpack_sources
            progress("Extracting editable sources", 0, 0)
            if bundle:
                recipe = modpack_sources.extract_bundle(bundle, folder, pack.manifest.recipe["sources_bundle"], resume=True, progress=progress)
            else:
                modpack.extract_assets(pack, folder, resume=True, progress=progress)
                recipe = pack.manifest.recipe
            from mod_editor.core import nfl2k5_marks_store
            # The extracted sources carry their own logos; a failed save for later builds only reports.
            _saved, error = nfl2k5_marks_store.try_register(pack)
            if error:
                progress(error, 0, 0)
            progress("Preparing editable project", 0, 0)
            return modpack_sources.materialize(recipe, folder, resume=True, console_target=memory)
        memory = self.customize_memory()
        def done(recipe):
            self.customize_memory_combo.setCurrentIndex(0)
            self.customization_ready.emit(recipe)
            text = "Sources ready. Build now has the frozen recipe and league artwork. Change its options, then Make my disc. Custom builds use the full builder and take longer than installation."
            if memory == 64:
                text += f" Console memory is set to LITE, 64 MB ({console_memory.STATUS_64})."
                if console_memory.of(pack.manifest.recipe) != 64:
                    text += " The working recipe includes the recommended LITE settings."
                text += " " + console_memory.ROSTER_FIT_NOTE
            self.apply_status.setText(text)
        self._start(operation, done, self._apply_failed)

    def customize_memory(self) -> int:
        """The explicit target or the selected pack's memory edition."""
        value = self.customize_memory_combo.currentData()
        if value in console_memory.CHOICES:
            return value
        return console_memory.of(self._pack.manifest.recipe if self._pack else {})

    def describe_source(self) -> str:
        """Name the disc image in the source field (also used by tests)."""

        path = self.source_field.text().strip()
        text = ""
        if path:
            try:
                from mod_editor.core import nfl2k5_disc_identity as identity
                found = identity.identify(path)
            except Exception:  # noqa: BLE001 -- naming the disc must never break the panel
                found = None
            if found is not None:
                # a Studio-built disc's own line already says what to do (build from a retail dump); "make this mod yourself"
                # would send its owner to the Build tab to build on top of it
                text = ("Your image: " + found.line()
                        + ("" if found.can_take_a_byte_run_patch or found.kind == "studio-built"
                           else " Use the Build tab to make this mod yourself instead."))
        self.source_identity.setText(text)
        return text

    def _choose_target(self) -> None:
        chosen, _f = QFileDialog.getSaveFileName(self, "Where should the new disc go?",
                                                 "ESPN NFL 2K5 (patched).xiso.iso", IMAGE_FILTER)
        if chosen:
            self.target_field.setText(mod_build.image_target_path(chosen))

    # ------------------------------------------------------------------ background work
    def _start(self, operation: Callable[[modpack.ProgressSink], object], done: Callable[[object], None], failed: Callable[[str], None],
               *, writes: bool = True) -> None:
        if self.busy:
            return
        if writes:
            operation = writing(self, "The Share page's file", operation, self._pool)
        self.busy = True
        self._progress_stage = None
        self.progress_bar.show()
        self.cancel_button.show()
        self._refresh()
        task = _Task(operation)
        task.signals.progress.connect(self._on_progress)

        def finish(result: object) -> None:
            self.busy = False
            self._task = None
            self.progress_label.setText("")
            self.progress_bar.hide()
            self.cancel_button.hide()
            done(result)
            self._refresh()

        def fail(message: str) -> None:
            self.busy = False
            self._task = None
            self.progress_label.setText("")
            self.progress_bar.hide()
            self.cancel_button.hide()
            failed(message)
            self._refresh()

        task.signals.finished.connect(bound(self, finish))
        task.signals.failed.connect(bound(self, fail))
        self._task = task
        self._pool.start(task)

    def _on_progress(self, stage: str, done: int, total: int) -> None:
        now = time.monotonic()
        if stage != self._progress_stage:
            self._progress_stage, self._progress_started = stage, now
        if total:
            elapsed = now - self._progress_started
            eta = (total - done) * elapsed / done if done > 0 and elapsed > 1 else None
            remaining = f"; about {max(0, round(eta))} s left in this step" if eta is not None else "; estimating time left"
            self.progress_label.setText(f"{stage}: {done * 100 // total}%{remaining}")
            self.progress_bar.setValue(min(100, done * 100 // total))
        else:
            self.progress_label.setText(f"{stage}…")

    def start_export(self) -> None:
        base = Path(self.base_field.text())
        patched = Path(self.patched_field.text())
        out = Path(self.out_field.text())
        if out.suffix.casefold() != modpack.EXTENSION:
            out = out.with_name(out.name + modpack.EXTENSION)
            self.out_field.setText(str(out))
        meta = {
            "name": self.name_field.text(),
            "author": self.author_field.text(),
            "version": self.version_field.text(),
            "description": self.description_field.toPlainText(),
            "assets": list(self._asset_paths),
            "project": self.project_field.text().strip() or None,
            "retail_image": self.retail_field.text().strip() or None,
        }
        if self._last_build_pair == (base, patched):
            meta["file_based"] = self._last_build_compacted
            meta["console_settings"] = dict(self._last_build_memory)
        overwrite = False
        if out.exists():
            if not self._confirm("Replace the mod file?", f"{out} already exists. Replace it?"):
                return
            overwrite = True
        self.export_status.setText("Comparing the two images…")

        def operation(progress: modpack.ProgressSink) -> object:
            from mod_editor.core import modpack_files
            return modpack_files.export_for_share(base, patched, out, meta, overwrite=overwrite, progress=progress)

        self._start(operation, self._export_done, self._export_failed)

    def _export_done(self, receipt: object) -> None:
        assert isinstance(receipt, dict)
        self.last_export = receipt
        if receipt.get("format") == 3:
            self.export_status.setText(f"Wrote {Path(receipt['pack']).name}. " + self.summarize(receipt))
            self._notify("info", "Mod file written", receipt["pack"])
            return
        base = receipt["base"]
        text = (f"Wrote {Path(receipt['pack']).name} ({_human(receipt['pack_bytes'])}): {receipt['runs']} run(s), "
                f"{_human(receipt['bytes'])} changed, {len(receipt['assets'])} asset(s), in {receipt['elapsed_seconds']} s. "
                + ("Base is the retail disc image." if base["is_retail"]
                   else "Base is retail-equivalent: every changed byte was proved against the retail disc image."
                   if base.get("is_retail_equivalent")
                   else "Base is NOT the retail disc image: only people with the same base can apply this."))
        if receipt["recipe_lines"]:
            text += " Recipe: " + "; ".join(receipt["recipe_lines"]) + "."
        self.export_status.setText(text)
        self._notify("info", "Mod file written", f"{receipt['pack']}\n\nShare this file, never the disc.")

    def _export_failed(self, message: str) -> None:
        self.export_status.setText(f"Couldn't export the mod file: {message}")
        self._notify("error", "Couldn't export the mod file", message)

    def start_check(self) -> None:
        if self._pack is None or not self.source_field.text():
            return
        pack = self._pack
        source = Path(self.source_field.text())
        self.check_status.setText("Checking every run against your disc image…")

        def operation(progress: modpack.ProgressSink) -> object:
            return modpack.check(pack, source, progress=progress)

        def current():
            return self._pack is pack and Path(self.source_field.text()) == source
        self._start(operation, lambda report: self._check_done(report) if current() else None,
                    lambda message: self._check_failed(message) if current() else None, writes=False)

    def _check_done(self, report: object) -> None:
        assert isinstance(report, dict)
        self.apply_check_report(report)

    def _check_failed(self, message: str) -> None:
        self._check_state = None
        self.check_status.setText(f"Couldn't check this mod: {message}")
        self._refresh()

    def start_apply(self) -> None:
        if self._pack is not None and self._pack.manifest.raw.get("format") == 3:
            self.start_file_install()
            return
        if self._pack is None or self._check_state != "ready":
            return
        pack = self._pack
        source = Path(self.source_field.text())
        target = Path(self.target_field.text())
        if platform_compat.paths_alias(target, source):
            self._notify("error", "Same file", "Source and output are the same file. Fix: choose a different output file.")
            return
        overwrite = target.exists()
        if not self._confirm(
            "Make disc with this mod?",
            f"Mod: {pack.manifest.name}\nSource (unchanged): {source}\n"
            + (f"Replace existing disc copy: {target}" if overwrite else f"New disc: {target}")
            + f"\n\nThis copies the whole disc and writes {len(pack.manifest.patch_operations) or len(pack.manifest.runs)} verified change(s) "
              f"({_human(pack.manifest.total_bytes)}) into the copy.\n\n" + XEMU_LINE,
        ):
            return
        self.apply_status.setText("Copying your disc image and applying the patch…")

        def operation(progress: modpack.ProgressSink) -> object:
            receipt = modpack.apply(pack, source, target, overwrite=overwrite, progress=progress)
            receipt["console_memory"] = console_memory.of(pack.manifest.recipe)
            return receipt

        self._start(operation, self._apply_done, self._apply_failed)

    def _apply_done(self, receipt: object) -> None:
        assert isinstance(receipt, dict)
        self.last_apply = receipt
        target = receipt["target"]
        result = ("byte-identical to the author's patched image" if target["matches_author_result"]
                  else "every game file verified against the finished disc" if target.get("all_game_files_verified")
                  else "every run verified; the rest of the file is your own base"
                  if target["matches_author_result"] is False else "every run verified")
        extra = ""
        if receipt.get("wanted_path"):
            extra += (f" Note: {Path(receipt['wanted_path']).name} was not replaced, because another program has it open or the "
                      f"file changed meanwhile. The new disc is complete and has the name {Path(target['path']).name}.")
        if target.get("matches_author_result") is False:
            # project rule 12/10: a plain warning, never an error (every game file was still checked)
            extra += (" Note: the finished disc is not byte-identical to the pack author's disc (your disc image is "
                      "laid out differently or carries other files); every file the pack writes was checked.")
        moved = receipt.get("source_metadata_changed")
        if moved:
            # Beta 77 E1: a synced folder (OneDrive), a virus scanner or the search indexer rewrites a
            # file's dates while it is read. That never makes the install fail; say so instead of alarming.
            what = ", ".join(moved) if isinstance(moved, (list, tuple)) else "file details"
            extra += (f" Note: your disc file's details changed while this ran ({what}). OneDrive, a virus scanner"
                      " or the search indexer often do that. The new disc was still checked byte for byte, so it is not affected.")
        if receipt.get("official_marks"):
            extra += " SOFTDRINK logos saved for your builds."
        if receipt.get("official_marks_error"):
            extra += " " + receipt["official_marks_error"]
        if receipt.get("memory_tip"):
            extra += " " + receipt["memory_tip"]
        self.apply_status.setText(f"Disc ready: {Path(target['path']).name} in {receipt['elapsed_seconds']} s; {result}." + extra)
        self._check_state = None
        self.disc_written.emit(str(target["path"]))
        memory = receipt.get("console_memory", 128)
        next_steps = disc_next_steps(target["path"], memory, console_memory.NEXT_STEPS_64)
        self.apply_status.setText(self.apply_status.text() + "\n" + next_steps)
        # b780-uxfix: a disc that needs the 128 MiB / Complex 4627 setup says where to set it, before play
        setup = ("\n\n" + XEMU_SETUP_STEPS) if memory == 128 and receipt.get("memory_tip") else ""
        self._ready_disc = str(target["path"])
        self._notify("info", "Disc ready", f"{target['path']}\n\n{next_steps}" + ("\n\n" + XEMU_LINE if memory == 128 else "") + extra + setup)

    def _apply_failed(self, message: str) -> None:
        self.apply_status.setText(f"Couldn't make the disc: {message}")
        self._notify("error", "Couldn't make the disc with this mod", message)


__all__ = ["SharePanel"]
