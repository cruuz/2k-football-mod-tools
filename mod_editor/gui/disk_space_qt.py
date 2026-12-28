"""The Build page's last line: how much the Studio keeps on the drive, and the button that removes it."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget

from mod_editor.core import studio_storage
from mod_editor.gui.session_folders import another_studio_is_open
from mod_editor.gui.task_delivery import bound, roomy_pool, writing
from mod_editor.gui.ux_text import WrappedLabel

WORTH_SAYING = 50 * 1024 ** 2      # less than this is "nothing worth removing"


def size_words(size: int) -> str:
    return f"{size / 1000 ** 3:.1f} GB" if size >= 1000 ** 3 else f"{max(1, round(size / 1000 ** 2))} MB"


class _Signals(QObject):
    done = pyqtSignal(object)


class _Work(QRunnable):
    def __init__(self, call: Callable[[], object]) -> None:
        super().__init__()
        self.signals, self._call = _Signals(), call
        self.setAutoDelete(False)          # the box keeps it until its result has arrived

    def run(self) -> None:
        try:
            result = self._call()
        except Exception as error:         # noqa: BLE001 - told in the box, never a page that hangs on "Counting"
            result = error
        self.signals.done.emit(result)


class OldDiscOffer(QObject):
    """After another disc was opened: asks once whether the files kept from the earlier one can go."""

    def __init__(self, window: QWidget, *, busy: Callable[[], bool] = lambda: False, root: Path | None = None) -> None:
        super().__init__(window)
        self._window, self._busy, self._root = window, busy, root
        self._pool = roomy_pool(QThreadPool(self))
        self._pool.setMaxThreadCount(1)
        self._task: _Work | None = None

    @property
    def working(self) -> bool:
        return self._task is not None

    def look(self, opened: str | None) -> None:
        if opened and not self.working:
            self._start(lambda: studio_storage.old_discs(opened, self._root), self._ask)

    def _start(self, call, done) -> None:
        work = self._task = _Work(call)

        def deliver(result) -> None:
            self._task = None
            done(result)
        work.signals.done.connect(bound(self, deliver))
        self._pool.start(work)

    def _ask(self, old) -> None:
        # Not now is not an answer: the question then comes with the next disc that is opened.
        if isinstance(old, Exception) or old.size < WORTH_SAYING or self._busy() or another_studio_is_open():
            return
        box = QMessageBox(QMessageBox.Question, "Files of another disc", f"The Studio still keeps {size_words(old.size)} of files from "
                          "a disc you opened before. Remove them?\n\nYour disc images and projects stay. If you open that disc "
                          "again, the Studio reads it again.", parent=self._window)
        remove = box.addButton("Remove them", QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton("Keep them", QMessageBox.RejectRole))
        box.exec_()
        if box.clickedButton() is remove:
            self._start(writing(self, "Removing kept files", lambda: studio_storage.remove(old), self._pool), lambda _failed: None)
        else:
            studio_storage.keep_old_discs(old)


class DiskSpaceBox(QWidget):
    """Counts when it comes into view; counts nothing before that; removes only after a question, and never the files of the open disc."""

    removing_changed = pyqtSignal(bool)

    def __init__(self, *, busy: Callable[[], str] = lambda: "", open_files: Callable[[], Path | None] = lambda: None,
                 build_folders: Callable[[], tuple[Path, ...]] = lambda: (), root: Path | None = None) -> None:
        super().__init__()
        self.busy, self.open_files, self.build_folders, self._root = busy, open_files, build_folders, root
        self._pool = roomy_pool(QThreadPool(self))
        self._pool.setMaxThreadCount(1)
        self.working = self.removing = False
        self._task: _Work | None = None
        self.kept = self.left = studio_storage.Kept((), 0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.kept_note, self.remove_button = self._line(layout, "Remove these files…", self._remove_kept)
        self.left_note, self.left_button = self._line(layout, "Remove what is left…", self._remove_left)
        self.left_note.hide()
        self.left_button.hide()
        self.remove_button.setEnabled(False)
        self.kept_note.setText("Counting…")

    @staticmethod
    def _line(layout: QVBoxLayout, caption: str, clicked) -> tuple[WrappedLabel, QPushButton]:
        note = WrappedLabel("")
        note.setWordWrap(True)
        layout.addWidget(note)
        button = QPushButton(caption)
        button.clicked.connect(clicked)
        row = QHBoxLayout()
        row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        return note, button

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.count()

    def count(self) -> None:
        if self.working:
            return
        leave, folders, root = self.open_files(), tuple(self.build_folders()), self._root
        self._start(lambda: (studio_storage.kept_files(root, leave=leave), studio_storage.cut_off_builds(folders), leave),
                    self._show)

    def _start(self, call, done) -> None:
        self.working = True
        work = self._task = _Work(call)

        def deliver(result) -> None:
            self.working, self._task = False, None
            done(result)
        work.signals.done.connect(bound(self, deliver))
        self._pool.start(work)

    def _show(self, result) -> None:
        if isinstance(result, Exception):
            self.kept_note.setText(f"The size could not be read: {result}")
            return
        self.kept, self.left, leave = result
        some = self.kept.size >= WORTH_SAYING
        words = (f"The Studio keeps {size_words(self.kept.size)} of files made from your game disc. The next build uses them "
                 "again and is much faster." if some else "The Studio keeps no files worth removing.")
        if leave is not None:
            words += " The files of the disc that is open now are not counted. Start the Studio without opening a disc to remove them too."
        self.kept_note.setText(words)
        self.remove_button.setEnabled(some)
        found = bool(self.left.paths)
        self.left_note.setVisible(found)
        self.left_button.setVisible(found)
        if found:
            folders = ", ".join(dict.fromkeys(str(path.parent) for path in self.left.paths))
            self.left_note.setText(f"A build that was cut off left {size_words(self.left.size)} in {folders}.")

    def _allowed(self, question: str) -> bool:
        if self.working:
            return False
        reason = self.busy() or ("Another Studio window is open. Close it first." if another_studio_is_open() else "")
        if reason:
            QMessageBox.information(self, "Not now", reason)
            return False
        return QMessageBox.question(self, "Remove files?", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def _remove_kept(self, _checked: bool = False) -> None:
        # Counted again for the disc that is open at this moment, not at the time of the count.
        leave, root = self.open_files(), self._root
        if self._allowed(f"Remove {size_words(self.kept.size)} of kept files?\n\nYour projects, your discs and your downloads stay. "
                         "The next build takes as long as the first one."):
            self._remove(lambda: studio_storage.remove(studio_storage.kept_files(root, leave=leave)), self.remove_button)

    def _remove_left(self, _checked: bool = False) -> None:
        left = self.left
        if self._allowed(f"Remove {size_words(left.size)} that a cut-off build left?\n\n" + "\n".join(map(str, left.paths))
                         + "\n\nFinished discs in that folder stay. Say No if another program is making a disc there now."):
            self._remove(lambda: studio_storage.remove(left), self.left_button)

    def _remove(self, call, button: QPushButton) -> None:
        button.setEnabled(False)
        self.kept_note.setText("Removing…")
        self.removing = True
        self.removing_changed.emit(True)         # no build and no other disc until it is done

        def done(failed) -> None:
            self.left_button.setEnabled(True)
            self.removing = False
            self.removing_changed.emit(False)
            if failed:
                QMessageBox.information(self, "Some files stay", "Some files could not be removed. Close other programs that "
                                        "use them and try again.")
            self.count()
        # Counted as a write: closing the Studio waits for it as for every other one.
        self._start(writing(self, "Removing kept files", call, self._pool), done)
