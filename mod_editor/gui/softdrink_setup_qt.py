"""What the first page's buttons do: install SOFTDRINK 2K28, or open it on the Build page to change it.

``SoftdrinkSetup`` drives ``HomePage`` (game file, edition, folder, download, install, ready) and the Build page's
"SOFTDRINK 2K28" starting point.  The files come from ``core.softdrink_pack``; the disc is written by the same
installer the Install & Share page uses (``modpack.apply``), which checks every file of the pack and of the disc.
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from pathlib import Path
import time

from PyQt5.QtCore import QObject, QStandardPaths, QThreadPool, pyqtSignal
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from mod_editor.core import modpack, platform_compat, softdrink_pack as sp
from mod_editor.core import nfl2k5_console_memory as console_memory
from mod_editor.gui.home_qt import HomePage
from mod_editor.gui.share_panel_qt import IMAGE_FILTER, PACK_FILTER, SharePanel, _Task
from mod_editor.gui.task_delivery import bound, roomy_pool, writing

SOURCES_FILTER = "SOFTDRINK 2K28 editable files (*.2k5sources);;All files (*)"


def downloads_folder() -> Path:
    found = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
    for folder in (Path(found) if found else None, Path.home() / "Downloads", Path.home()):
        if folder is not None and folder.is_dir():
            return folder
    return Path.home()


def edition_of(pack: modpack.Pack) -> str:
    return sp.LITE if console_memory.of(pack.manifest.recipe) == 64 else sp.FULL


class Pace:
    """Progress in words: MB, percent and time left, measured from where this step began."""

    def __init__(self) -> None:
        self.stage, self.first, self.started = None, 0, 0.0
        self.mark, self.speed = (0.0, 0), 0.0       # the last few seconds, to see whether the pace is steady

    def words(self, stage: str, done: int, total: int, now: float | None = None) -> str:
        now = time.monotonic() if now is None else now
        # Unpacking names each of its 12,000 files: one step here, or its clock starts again with every file.
        if stage.startswith("Extracting or verifying "):
            stage = "Unpacking"
        elif stage in ("Checking the download", "Hashing", "Verifying recipe.json", "Verifying manifest.json"):
            stage = "Checking"
        if stage != self.stage or done < self.first:
            self.stage, self.first, self.started = stage, done, now
            self.mark, self.speed = (now, done), 0.0
        if now - self.mark[0] >= 5:
            self.speed = (done - self.mark[1]) / (now - self.mark[0])
            self.mark = (now, done)
        if not total:
            return f"{stage}…"
        if stage == "Downloading":
            text = f"{sp.megabytes(done)} of {sp.megabytes(total)}"
        else:
            text = f"{stage}: {min(100, done * 100 // total)}%"
        passed, moved = now - self.started, done - self.first
        steady = stage != "Unpacking" or (passed >= 10 and moved / 2 <= self.speed * passed <= moved * 2)
        if passed >= 3 and moved > 0 and done < total and steady:
            text += f", {sp.time_left((total - done) * passed / moved)}"
        return text


class SoftdrinkSetup(QObject):
    """One install or one Customize at a time, in the background."""

    disc_ready = pyqtSignal(object)            # the installer's receipt
    customization_ready = pyqtSignal(object)   # the recipe for BuildPanel.load_softdrink_sources
    customization_progress = pyqtSignal(str, int)   # words, 0..1000; "" when it ended
    customization_failed = pyqtSignal(str)
    busy_changed = pyqtSignal(bool)

    def __init__(self, page: HomePage, *, open_disc: Callable[[], str] | None = None,
                 folder: Path | None = None, find=sp.find_release) -> None:
        super().__init__(page)
        self.page = page
        self._open_disc = open_disc or (lambda: "")
        self.folder = Path(folder) if folder else downloads_folder()
        self._find = find
        self.source, self.target, self._target_by_hand = "", "", False
        self.edition = sp.FULL
        self.pack: modpack.Pack | None = None      # a file the person chose himself
        self.release: sp.Release | None = None
        self._asking = False
        self.busy = False
        self.receipt: dict | None = None
        self._task: _Task | None = None
        self._pool = roomy_pool(QThreadPool(self))
        self._pace = Pace()
        page.install_requested.connect(self.begin)
        page.have_file_requested.connect(self.choose_pack)
        page.change_source_requested.connect(self.choose_source)
        page.change_target_requested.connect(self.choose_target)
        page.edition_changed.connect(self._edition_changed)
        page.back_requested.connect(lambda: page.show_face("start"))
        page.start_requested.connect(self.start)
        page.cancel_requested.connect(self.cancel)

    # ------------------------------------------------------------------ questions
    def begin(self, _checked: bool = False) -> None:
        """The one button: the game file (asked for unless it is known), then the choose face."""
        if self.busy:
            self.page.show_face("working")
            return
        self.pack = None
        self._target_by_hand = False
        if not self._known_source() and not self.choose_source():
            return
        self._show_choices()

    def _known_source(self) -> bool:
        if self.source and Path(self.source).is_file():
            return True
        opened = str(self._open_disc() or "")
        if opened and Path(opened).is_file() and SharePanel.game_file_problem(opened, original=True) is None:
            self.source = opened
            return True
        return False

    def choose_source(self, _checked: bool = False) -> bool:
        start = self.source or str(self._open_disc() or "") or str(self.folder)
        while True:
            path, _ = QFileDialog.getOpenFileName(self.page, "Choose your original NFL 2K5 game file (.iso)", start, IMAGE_FILTER)
            if not path:
                return False
            problem = SharePanel.game_file_problem(path, original=True)
            if problem is None:
                break
            if not self._again("That file is not the NFL 2K5 game", *problem):
                return False
            start = path
        self.source = path
        self._refresh()
        return True

    def choose_target(self, _checked: bool = False) -> None:
        path, _ = QFileDialog.getSaveFileName(self.page, "Save the new disc file as", self.target or self._suggested(), IMAGE_FILTER)
        if path:
            self.target = path if Path(path).suffix else path + ".xiso.iso"
            self._target_by_hand = True
            self._refresh()

    def choose_pack(self, _checked: bool = False) -> None:
        """I already have the file: nothing is downloaded."""
        found = sp.existing_files(sp.FULL, [self.folder]) + sp.existing_files(sp.LITE, [self.folder])
        start = str(found[0] if found else self.folder)
        while True:
            path, _ = QFileDialog.getOpenFileName(self.page, "Choose the SOFTDRINK 2K28 file you downloaded (.2k5patch)", start,
                                                  PACK_FILTER)
            if not path:
                return
            try:
                pack = modpack.load(path)
                if pack.manifest.raw.get("format") != 3:
                    raise modpack.ModpackError("This is an older kind of mod file. Install it on the Install & Share page.")
                break
            except Exception as exc:  # noqa: BLE001 -- any unreadable file is a wrong file here
                if not self._again("That file is not SOFTDRINK 2K28",
                                   f'"{Path(path).name}" can\'t be used. Choose the file that ends in .2k5patch, as '
                                   "downloaded. Do not unzip it.", str(exc)):
                    return
                start = path
        self._target_by_hand = False
        if not self._known_source() and not self.choose_source():
            return
        self.pack = pack
        self.edition = edition_of(pack)
        self._show_choices()

    def _again(self, title: str, text: str, details: str) -> bool:
        box = QMessageBox(QMessageBox.Warning, title, text, QMessageBox.NoButton, self.page)
        box.setInformativeText("Nothing was changed.")
        if details:
            box.setDetailedText(details)
        again = box.addButton("Choose again", QMessageBox.AcceptRole)
        box.setEscapeButton(box.addButton(QMessageBox.Cancel))
        box.setDefaultButton(again)
        box.exec_()
        return box.clickedButton() is again

    def _confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self.page, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    # ------------------------------------------------------------------ the choose face
    def _show_choices(self) -> None:
        self.page.edition_buttons[self.edition].setChecked(True)
        self._problem("")
        self._refresh()
        self.page.show_face("choose")
        if self.pack is None and self.release is None:
            self._ask_release()

    def _edition_changed(self, key: str) -> None:
        if key != self.edition and not self.busy:
            self.edition = key
            self._refresh()

    def _suggested(self) -> str:
        """Beside the game file, with a name that is still free. A game file in C:\\, on a FAT32 or read-only drive or in a
        OneDrive folder gets its new disc in the person's own folders instead (beta 81)."""
        first = Path(self.source).parent if self.source else self.folder
        folder = next((place for place in (first, self.folder, Path.home()) if not self._unusable(place)), first)
        ending = console_memory.FILE_NAME_ENDING[sp.EDITIONS[self.edition].memory]
        for number in range(1, 1000):
            path = folder / f"SOFTDRINK 2K28{ending}{f' ({number})' if number > 1 else ''}.xiso.iso"
            if not path.exists():
                break
        return str(path)

    def _asset(self) -> sp.Asset | None:
        return self.release.assets.get(self.edition) if self.release else None

    def _on_disk(self) -> Path | None:
        asset = self._asset()
        found = sp.existing_files(self.edition, [self.folder], asset.size if asset else 0)
        return found[0] if found else None

    def _download_bytes(self) -> int:
        if self.pack is not None or self._on_disk():
            return 0
        asset = self._asset()
        size = asset.size if asset and asset.size else sp.EDITIONS[self.edition].download_bytes
        part = sp.part_path(self.folder, asset.name if asset else sp.EDITIONS[self.edition].file_name)
        try:
            return max(0, size - part.stat().st_size)
        except OSError:
            return size

    def _disc_bytes(self) -> int:
        result = self.pack.manifest.raw.get("result") if self.pack is not None else None
        return int((result or {}).get("size") or sp.EDITIONS[self.edition].disc_bytes)

    def _unusable(self, folder: Path) -> bool:
        from mod_editor.core import nfl2k5_build_service as service
        try:
            return bool(service._cloud_synced_root(folder) or platform_compat.large_output_problem(folder, self._disc_bytes()))
        except (OSError, ValueError):
            return True

    def folder_problem(self) -> str:
        """Said before anything is downloaded: may the Studio write in both folders, can the drive hold the disc."""
        target = Path(self.target).parent
        if not target.is_dir():
            return f"The folder {target} does not exist. Click Change… beside New disc and choose another one."
        problem = platform_compat.large_output_problem(target, self._disc_bytes())
        if problem:
            return f"{problem} Click Change… beside New disc."
        return platform_compat.output_folder_problem(self.folder) if self._download_bytes() else ""

    def space_problem(self) -> str:
        download, disc, target = self._download_bytes(), self._disc_bytes(), Path(self.target).parent
        download += sp.SPACE_MARGIN if download else 0          # the download asks for that much too
        if download and sp.same_drive(self.folder, target):
            return sp.space_problem(target, download + disc)
        return (sp.space_problem(self.folder, download) if download else "") or sp.space_problem(target, disc)

    def _refresh(self) -> None:
        page = self.page
        if not self._target_by_hand:
            self.target = self._suggested()
        for label, value in ((page.source_value, self.source), (page.target_value, self.target)):
            path = Path(value)
            label.setText(f"{path.name}\n{path.parent}" if value else "")
        waiting = self.pack is None and self.release is None and self._asking
        for key, edition in sp.EDITIONS.items():
            missing = self.pack is None and self.release is not None and not self.release.available(key)
            page.edition_buttons[key].setEnabled(not missing and (self.pack is None or key == self.edition))
            asset = self.release.assets.get(key) if self.release else None
            size = sp.gigabytes(asset.size) if asset and asset.size else sp.about(key)
            page.edition_notes[key].setText(edition.description + (
                " Not available yet." if missing else "" if self.pack is not None else f" Download: {size}."))
        link = f'<a href="{sp.RELEASE_PAGE}">github.com/{sp.REPOSITORY}</a>'
        have = self._on_disk()
        if self.pack is not None:
            text = f"Nothing. Your file is used: {escape(self.pack.path.name)}"
        elif have:
            text = f"Already downloaded: {escape(have.name)}"
        else:
            size = sp.about(self.edition) if not (self._asset() and self._asset().size) else sp.gigabytes(self._download_bytes())
            text = f"{size[0].upper()}{size[1:]} from {link}, saved in {escape(str(self.folder))}"
        page.download_value.setText(text)
        needed = self._download_bytes() + self._disc_bytes()
        problem = self.folder_problem() or self.space_problem()
        free = sp.free_bytes(Path(self.target).parent)
        page.space_value.setText(problem or f"Needs about {sp.gigabytes(needed)}. {sp.gigabytes(free or 0)} are free.")
        unavailable = self.pack is None and self.release is not None and not self.release.available(self.edition) and not have
        if unavailable:
            self._problem(f"SOFTDRINK 2K28 {sp.RELEASE} is not on the release page yet. Look at {sp.ALL_RELEASES_PAGE}, or "
                          "use a file you already have.")
        page.start_button.setText("Install" if self.pack is not None or have else "Download and install")
        page.start_button.setEnabled(not problem and not unavailable and not waiting)

    def _problem(self, text: str) -> None:
        self.page.choose_problem.setText(text)
        self.page.choose_problem.setVisible(bool(text))

    def _ask_release(self) -> None:
        """After the click: which files the release has and how large they are."""
        if self._asking:
            return
        self._asking = True
        self._refresh()

        def done(release: object) -> None:
            self._asking = False
            self.release = release
            self._refresh()

        def failed(message: str) -> None:
            self._asking = False
            self._refresh()
            if self.pack is None and not self._on_disk():
                self._problem(message)
        task = _Task(lambda _progress: self._find())
        task.signals.finished.connect(bound(self, done))
        task.signals.failed.connect(bound(self, failed))
        self._pool.start(task)

    # ------------------------------------------------------------------ install
    def start(self, _checked: bool = False) -> None:
        if self.busy:
            return
        target, source = platform_compat.io_path(self.target), platform_compat.io_path(self.source)
        inputs = [source] + ([self.pack.path] if self.pack is not None else [])
        if any(platform_compat.paths_alias(target, path) for path in inputs):
            self._problem("The new disc needs its own file name. Choose another one beside New disc.")
            return
        replacing = target.stat() if target.exists() else None     # exactly this file; another one that comes meanwhile stays
        overwrite = replacing is not None
        if overwrite and not self._confirm("Replace the file?", f"{self.target}\n\nalready exists. Replace it with the new disc?"):
            return
        # Asked again now, before the download: a drive or a file can have changed since the page was drawn.
        problem = self.folder_problem() or self.space_problem()
        if overwrite and not problem:
            from mod_editor.core.image_use import replace_problem
            problem = replace_problem(target)
            if problem:
                problem += " You can also choose another name with Change… beside New disc."
        if problem:
            self._problem(problem)
            return
        self._problem("")
        edition, own, release, page = self.edition, self.pack, self.release, self.page
        page.set_step(1 if own is not None else 0)
        page.bar.setValue(0)
        page.progress_text.setText("Starting…")
        page.cancel_note.setVisible(own is None)
        page.show_face("working")

        def operation(cancelled, progress):
            from mod_editor.core import nfl2k5_marks_store
            path, checked = (own.path, None) if own is not None else sp.obtain(
                edition, self.folder, release=release, find=self._find, cancelled=cancelled, progress=progress)
            progress("Reading the download", 0, 0)
            pack = modpack.load(path)
            if pack.manifest.raw.get("format") != 3 or edition_of(pack) != edition:
                raise modpack.ModpackError(f"{path.name} is not the {sp.EDITIONS[edition].label} edition.")
            progress(MAKING, 0, 0)
            receipt = modpack.apply(pack, source, target, overwrite=overwrite, replacing=replacing, progress=lambda stage, done,
                                    total: progress(MAKING + stage, done, total))
            receipt = nfl2k5_marks_store.after_install(pack, receipt)
            receipt["pack_checked_online"] = checked
            receipt["pack_path"] = str(path)
            return receipt
        self._run(operation, "The new disc", self._installed, self._install_failed, self._install_progress)

    def _install_progress(self, stage: str, done: int, total: int) -> None:
        making = stage.startswith(MAKING)
        self.page.set_step(2 if making else 0 if stage in ("Downloading", "Asking the release page", "Waiting for the connection")
                           else 1)
        self.page.bar.setRange(0, 1000 if total else 0)
        if total:
            self.page.bar.setValue(min(1000, done * 1000 // total))
        self.page.progress_text.setText(self._pace.words(stage.removeprefix(MAKING) or "Making the new disc", done, total))
        self.page.cancel_note.setVisible(not making and self.pack is None)

    def _installed(self, receipt: object) -> None:
        self.receipt = receipt
        disc = platform_compat.absolute_path(receipt["target"]["path"])     # without Windows' prefix for long paths
        self.page.set_ready(disc, self.edition, "\n".join(self._receipt_lines(receipt)))
        if receipt.get("wanted_path"):          # the disc has another name than the person chose: not only under Details
            self.page.ready_path.setText(f"{self.page.ready_path.text()}\n{self._receipt_lines(receipt)[0]}")
        self._target_by_hand = False
        self.disc_ready.emit(receipt)

    @staticmethod
    def _receipt_lines(receipt: dict) -> list[str]:
        target = receipt["target"]
        lines = [f"{Path(receipt['wanted_path']).name} was not replaced, because another program has it open or the file changed "
                 f"meanwhile. Your new disc is complete and has the name {Path(target['path']).name}."
                 ] if receipt.get("wanted_path") else []
        lines += ["Every game file on the new disc was checked." if target.get("matches_author_result") is not True else
                 "The new disc is byte for byte the published SOFTDRINK 2K28 disc."]
        if receipt.get("pack_checked_online") is False:
            lines.append("There was no connection, so the download was not compared with the release page. "
                         "Every file inside it was checked while the disc was made.")
        if receipt.get("source_metadata_changed"):
            lines.append("Your game file's dates changed while this ran. A synced folder or a virus scanner often does that. "
                         "The new disc is not affected.")
        if receipt.get("official_marks"):
            lines.append("The SOFTDRINK logos are saved for discs you build yourself.")
        if receipt.get("official_marks_error"):
            lines.append(receipt["official_marks_error"])
        if receipt.get("pack_path"):
            lines.append(f"You may delete the download now: {receipt['pack_path']}")
        return lines

    def _install_failed(self, message: str) -> None:
        cancelled = self._was_cancelled and message.startswith("Cancelled")      # an error in the last moment keeps its own words
        self._show_choices()
        self._problem("Cancelled. No disc was made." + ("" if self.pack is not None else " What was downloaded is kept, so the next "
                      "try goes on from there.") if cancelled else message)

    # ------------------------------------------------------------------ customize
    def sources_ready(self) -> Path | None:
        """The editable files already on this computer, or None."""
        found = sp.existing_files(sp.SOURCES, [self.folder])
        return found[0] if found else None

    def customize(self, _checked: bool = False) -> None:
        """The Build page's first starting point: SOFTDRINK 2K28 with every option as released."""
        if self.busy:
            return
        have = self.sources_ready()
        box = QMessageBox(QMessageBox.Question, "Start from SOFTDRINK 2K28", "", QMessageBox.NoButton, self.page.window())
        if have:
            box.setText("Open SOFTDRINK 2K28 on the Build page?")
            box.setInformativeText(f"Every option starts as in SOFTDRINK 2K28. Change what you like, then make your disc.\n\n"
                                   f"Already downloaded: {have.name}")
            go = box.addButton("Open", QMessageBox.AcceptRole)
        else:
            box.setText(f"Download the editable files of SOFTDRINK 2K28 ({sp.about(sp.SOURCES)})?")
            box.setInformativeText("Every option starts as in SOFTDRINK 2K28. Change what you like, then make your disc.\n\n"
                                   f"From: {sp.RELEASE_PAGE}\nSaved in: {self.folder}")
            go = box.addButton("Download", QMessageBox.AcceptRole)
        mine = box.addButton("I already have the file…", QMessageBox.ActionRole)
        box.setEscapeButton(box.addButton(QMessageBox.Cancel))
        box.setDefaultButton(go)
        box.exec_()
        clicked = box.clickedButton()
        if clicked is mine:
            path, _ = QFileDialog.getOpenFileName(self.page.window(), f"Choose {sp.SOURCES_FILE.file_name}", str(self.folder),
                                                  SOURCES_FILTER)
            if path:
                self.start_customize(Path(path))
        elif clicked is go:
            self.start_customize()

    def start_customize(self, own: Path | None = None) -> None:
        release = self.release

        def operation(cancelled, progress):
            from mod_editor.core import modpack_sources, nfl2k5_marks_store
            path = own or sp.obtain(sp.SOURCES, self.folder, release=release, find=self._find, cancelled=cancelled,
                                    progress=progress)[0]
            # The file was compared with the release page above (or is the person's own); every file inside is checked
            # against its own list while it is unpacked.
            expected = {"size": path.stat().st_size, "sha256": modpack.hash_file(
                path, progress=lambda _stage, done, total: progress("Checking the download", done, total))}
            stem = path.stem.split(" (")[0].removesuffix("-optional")
            for number in range(1, 30):
                folder = self.folder / (stem if number == 1 else f"{stem}-{number}")
                problem = "" if folder.is_dir() else sp.space_problem(self.folder, 2 * expected["size"])
                if problem:
                    raise sp.PackError(problem)
                progress("Unpacking", 0, 0)
                try:
                    recipe = modpack_sources.extract_bundle(path, folder, expected, resume=True, progress=progress)
                    ready = modpack_sources.materialize(recipe, folder, resume=True, console_target=console_memory.of(recipe))
                    break
                except modpack.ModpackError as exc:
                    if "folder" not in str(exc) or cancelled.is_set():
                        raise
                    # That folder holds files the person changed. They stay; a fresh set goes beside them.
            else:
                raise sp.PackError(f"There are too many folders named {stem} in {self.folder}.")
            for pack in sp.existing_files(sp.FULL, [self.folder])[:1]:
                nfl2k5_marks_store.try_register(pack)
            return ready

        def done(recipe: object) -> None:
            self.customization_progress.emit("", 1000)
            self.customization_ready.emit(recipe)

        def failed(message: str) -> None:
            self.customization_progress.emit("", 0)
            self.customization_failed.emit("Cancelled. What was downloaded is kept."
                                           if self._was_cancelled and message.startswith("Cancelled") else message)
        self._run(operation, "The editable SOFTDRINK files", done, failed, lambda stage, count, total:
                  self.customization_progress.emit(self._pace.words(stage, count, total),
                                                   count * 1000 // total if total else 0))

    # ------------------------------------------------------------------ background work
    def _run(self, operation, label: str, done, failed, progress) -> None:
        self.busy, self._was_cancelled, self._pace = True, False, Pace()
        # The worker can be running before start() returns, so it gets its cancel flag from here, where task exists already.
        task = _Task(writing(self, label, lambda progress: operation(task.cancelled, progress), self._pool))

        def end(call):
            def deliver(value) -> None:
                self._was_cancelled = task.cancelled.is_set()
                self.busy, self._task = False, None
                self.page.bar.setRange(0, 1000)
                self.busy_changed.emit(False)
                call(value)
            return deliver
        task.signals.progress.connect(bound(self, lambda *row: progress(*row) if not task.cancelled.is_set() else None))
        task.signals.finished.connect(bound(self, end(done)))
        task.signals.failed.connect(bound(self, end(failed)))
        self._task = task
        self.busy_changed.emit(True)
        self._pool.start(task)

    def cancel(self, _checked: bool = False) -> None:
        if self._task is not None:
            self._task.cancelled.set()
            self.page.progress_text.setText("Stopping…")


MAKING = "Making the new disc\n"        # marks the installer's own stages in the progress

__all__ = ["SoftdrinkSetup", "downloads_folder"]
