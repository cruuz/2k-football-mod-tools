"""The retail-image probe may hash a 4.7 GB file once per identity, not once per pick.

Every time a source or target is chosen the panel asks whether the file IS the
retail ISO, and the honest answer is a full SHA-256. Re-picking the same file
used to pay that hash again. The probe now memoizes its verdict behind the
file's identity (resolved path, size, mtime), so an unchanged file answers
from the cache and any rewrite re-hashes. The guard itself is unchanged: the
size gate still runs first, and a hash is still the only way to a True.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra in (_REPO_ROOT, _REPO_ROOT / "tools"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.gui import bump_panel_qt as bump_panel  # noqa: E402


class _CountingProgress:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, stage: str, completed: int, total: int) -> None:
        self.calls += 1


class RetailProbeCacheTests(unittest.TestCase):
    """Cache behavior, asserted through hash-call counts, never wall clocks."""

    RETAIL_SIZE = 4096

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.work = Path(self._temporary.name)
        self._original_size = bump_panel.RETAIL_XISO_SIZE
        self._original_sha = bump_panel.RETAIL_XISO_SHA256
        bump_panel.RETAIL_XISO_SIZE = self.RETAIL_SIZE
        self.retail_bytes = bytes(range(256)) * (self.RETAIL_SIZE // 256)
        bump_panel.RETAIL_XISO_SHA256 = hashlib.sha256(
            self.retail_bytes
        ).hexdigest()
        bump_panel.clear_retail_probe_cache()
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        bump_panel.RETAIL_XISO_SIZE = self._original_size
        bump_panel.RETAIL_XISO_SHA256 = self._original_sha
        bump_panel.clear_retail_probe_cache()

    def _write(self, name: str, payload: bytes) -> Path:
        path = self.work / name
        path.write_bytes(payload)
        return path

    def test_wrong_size_is_refused_without_hashing(self) -> None:
        path = self._write("small.bin", b"not the retail image")
        progress = _CountingProgress()
        self.assertFalse(bump_panel._retail_probe(path, progress))
        self.assertFalse(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 0)

    def test_the_retail_image_hashes_once_and_answers_from_cache(self) -> None:
        path = self._write("retail.iso", self.retail_bytes)
        progress = _CountingProgress()
        self.assertTrue(bump_panel._retail_probe(path, progress))
        hashes = progress.calls
        self.assertEqual(hashes, 1)
        self.assertTrue(bump_panel._retail_probe(path, progress))
        self.assertTrue(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, hashes)

    def test_a_same_size_non_retail_image_caches_its_false(self) -> None:
        other = bytes(reversed(self.retail_bytes))
        path = self._write("copy.iso", other)
        progress = _CountingProgress()
        self.assertFalse(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 1)
        self.assertFalse(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 1)

    def test_a_rewrite_invalidates_the_cached_verdict(self) -> None:
        path = self._write("image.iso", bytes(self.RETAIL_SIZE))
        progress = _CountingProgress()
        self.assertFalse(bump_panel._retail_probe(path, progress))
        path.write_bytes(self.retail_bytes)
        future = path.stat().st_mtime_ns + 10_000_000_000
        os.utime(path, ns=(future, future))
        self.assertTrue(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 2)

    def test_clearing_the_cache_forces_a_rehash(self) -> None:
        path = self._write("retail.iso", self.retail_bytes)
        progress = _CountingProgress()
        self.assertTrue(bump_panel._retail_probe(path, progress))
        bump_panel.clear_retail_probe_cache()
        self.assertTrue(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 2)

    def test_the_same_file_probed_through_two_paths_hashes_once(self) -> None:
        path = self._write("retail.iso", self.retail_bytes)
        link = self.work / "alias.iso"
        link.symlink_to(path)
        progress = _CountingProgress()
        self.assertTrue(bump_panel._retail_probe(path, progress))
        self.assertTrue(bump_panel._retail_probe(link, progress))
        self.assertEqual(progress.calls, 1)

    def test_a_same_size_same_mtime_replacement_is_hashed_again(self) -> None:
        # The key carries device and inode too: a file swapped in with the same size and mtime is a new file.
        path = self._write("retail.iso", self.retail_bytes)
        progress = _CountingProgress()
        self.assertTrue(bump_panel._retail_probe(path, progress))
        before = path.stat()
        other = self.work / "replacement.iso"
        other.write_bytes(bytes(reversed(self.retail_bytes)))
        os.utime(other, ns=(before.st_atime_ns, before.st_mtime_ns))
        os.replace(other, path)
        after = path.stat()
        self.assertEqual((after.st_size, after.st_mtime_ns), (before.st_size, before.st_mtime_ns))
        self.assertNotEqual(after.st_ino, before.st_ino)
        self.assertFalse(bump_panel._retail_probe(path, progress))
        self.assertEqual(progress.calls, 2)

    def test_threads_storing_and_looking_up_verdicts_do_not_raise(self) -> None:
        # The disc open stores verdicts on the GUI thread while the page's pool thread reads and stores them.
        paths = [self._write(f"image_{i}.iso", self.retail_bytes) for i in range(bump_panel._RETAIL_PROBE_CACHE_LIMIT + 8)]
        identities = [bump_panel.file_identity(path) for path in paths]
        errors: list[BaseException] = []
        start = threading.Barrier(5)

        def store(offset: int) -> None:
            try:
                start.wait()
                for round_ in range(300):
                    index = (offset + round_) % len(paths)
                    bump_panel.remember_whole_image_digest(paths[index], identities[index], bump_panel.RETAIL_XISO_SHA256)
            except BaseException as exc:   # noqa: BLE001 - collected for the assertion
                errors.append(exc)

        def look_up(offset: int) -> None:
            try:
                start.wait()
                for round_ in range(300):
                    bump_panel._retail_probe(paths[(offset + round_) % len(paths)], lambda *_a: None)
                    if round_ % 50 == 0:
                        bump_panel.clear_retail_probe_cache()
            except BaseException as exc:   # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=store, args=(i,)) for i in range(2)]
        threads += [threading.Thread(target=look_up, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        start.wait()
        for thread in threads:
            thread.join(120)
        self.assertEqual(errors, [])
        self.assertLessEqual(len(bump_panel._RETAIL_PROBE_CACHE), bump_panel._RETAIL_PROBE_CACHE_LIMIT)

    def test_many_images_stay_bounded(self) -> None:
        progress = _CountingProgress()
        paths = []
        for index in range(bump_panel._RETAIL_PROBE_CACHE_LIMIT + 4):
            payload = bytearray(self.retail_bytes)
            payload[0] = index
            paths.append(self._write(f"image_{index}.iso", bytes(payload)))
        for path in paths:
            bump_panel._retail_probe(path, progress)
        self.assertEqual(
            len(bump_panel._RETAIL_PROBE_CACHE),
            bump_panel._RETAIL_PROBE_CACHE_LIMIT,
        )
        # The evicted oldest entry re-hashes; a retained one does not.
        oldest = paths[0]
        before = progress.calls
        bump_panel._retail_probe(oldest, progress)
        self.assertEqual(progress.calls, before + 1)
        newest = paths[-1]
        before = progress.calls
        bump_panel._retail_probe(newest, progress)
        self.assertEqual(progress.calls, before)


class _GatedDigest:
    """sha256 stand-in: the first chunk blocks until the task is cancelled (or the test releases it)."""

    def __init__(self, release: threading.Event) -> None:
        self.release = release
        self.entered = threading.Event()
        self.chunks = 0
        self.task: object | None = None

    def __call__(self) -> "_GatedDigest":
        return self

    def update(self, chunk: bytes) -> None:
        self.chunks += 1
        if self.chunks > 1:
            return
        self.entered.set()
        deadline = time.monotonic() + 60   # a failure guard only; success never waits on it
        while not self.release.is_set() and time.monotonic() < deadline:
            cancelled = getattr(self.task, "cancelled", None)
            if cancelled is not None and cancelled.is_set():
                return
            self.release.wait(0.005)

    def hexdigest(self) -> str:
        return "0" * 64


class BumpTaskShutdownTests(unittest.TestCase):
    """b81 (B3batch 12/11, rc=139): the identity check outlived its window.

    The Bump page hashes a same-size image in full on a pool thread. Closing the
    Studio returned while that thread kept hashing, and at teardown it emitted
    progress on a signal object Python had already destroyed: "Fatal Python
    error: Segmentation fault" in _retail_probe. An accepted close (and a quit)
    now stops the read-only check at its next 16 MiB step and waits for it.
    Ordering is forced with events, never with sleeps that depend on load."""

    CHUNK = 16 * 1024 * 1024

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_a_task_that_outlives_its_signals_ends_quietly(self) -> None:
        """12/24: the program ended while the identity check was still reading; Qt had deleted the signal object and the
        exception on the pool thread ended the process with a crash. A read stops, a write goes on to its end."""
        from PyQt5 import sip

        for cancellable, expected in ((True, 1), (False, 3)):
            with self.subTest(cancellable=cancellable):
                steps = []

                def operation(progress) -> None:
                    for step in range(3):
                        steps.append(step)
                        progress("Checking image identity", step, 3)

                task = bump_panel._Task(operation, cancellable=cancellable)
                sip.delete(task.signals)
                task.run()
                self.assertEqual(len(steps), expected)

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.image = Path(temporary.name) / "same-size-copy.iso"
        with self.image.open("wb") as stream:   # sparse: four 16 MiB chunks, no real disk use
            stream.truncate(4 * self.CHUNK)
        patches = (
            patch.object(bump_panel, "RETAIL_XISO_SIZE", 4 * self.CHUNK),
            patch.object(bump_panel, "RETAIL_XISO_SHA256", "f" * 64),
        )
        for active in patches:
            active.start()
            self.addCleanup(active.stop)
        bump_panel.clear_retail_probe_cache()
        self.addCleanup(bump_panel.clear_retail_probe_cache)
        self.release = threading.Event()
        self.digest = _GatedDigest(self.release)
        # Only the panel module's view of hashlib: the real module stays untouched for everyone else.
        hashing = patch.object(bump_panel, "hashlib", SimpleNamespace(sha256=self.digest))
        hashing.start()
        self.addCleanup(hashing.stop)
        self.dialogs: list[object] = []
        dialog = patch.object(bump_panel.QMessageBox, "warning",
                              side_effect=lambda *args: self.dialogs.append(args))
        dialog.start()
        self.addCleanup(dialog.stop)
        packages = patch.object(bump_panel, "list_packages", return_value=[])
        packages.start()
        self.addCleanup(packages.stop)

    def _start_identity_check(self, panel: "bump_panel.BumpPanel") -> None:
        # Cleanups run last-in first-out: release the gate, then wait for the pool.
        self.addCleanup(lambda: panel._pool.waitForDone(60_000))
        self.addCleanup(self.release.set)
        panel._load_source(self.image)   # not the quiet open-disc hook: a failure would show a dialog
        self.assertEqual(len(panel._tasks), 1)
        self.digest.task = next(iter(panel._tasks))
        self.assertTrue(self.digest.entered.wait(60))
        self.assertTrue(panel.operation_in_progress)

    def test_shutdown_stops_the_identity_check_at_its_next_chunk_and_waits(self) -> None:
        panel = bump_panel.BumpPanel(None)
        self.addCleanup(panel.deleteLater)
        self._start_identity_check(panel)
        self.assertTrue(panel.shutdown(60_000))
        self.assertEqual(panel._pool.activeThreadCount(), 0)
        self.assertEqual(self.digest.chunks, 1)          # not hashed to the end
        self.assertEqual(bump_panel._RETAIL_PROBE_CACHE, {})   # a partial hash is never a verdict
        self.app.processEvents()
        self.assertFalse(panel.operation_in_progress)    # finished still reaches the panel
        self.assertEqual(self.dialogs, [])               # a stop is not reported as a failure
        self.assertEqual(panel.source_field.text(), "")  # and delivers no result

    def _drain(self, panel: "bump_panel.BumpPanel") -> None:
        # Each round lets a finished task's queued signals land, which may start the next task.
        for _ in range(4):
            self.assertTrue(panel._pool.waitForDone(60_000))
            self.app.processEvents()

    def test_a_disc_opened_during_the_check_replaces_it(self) -> None:
        # b81 follow-up: the open-disc hook used to be dropped while the page was busy, so the
        # page kept the previous disc. Now the running check is cancelled and the new disc is read.
        panel = bump_panel.BumpPanel(None)
        self.addCleanup(panel.deleteLater)
        other = self.image.with_name("other-disc.iso")
        other.write_bytes(b"\x00" * 4096)              # not the retail size: answers without hashing
        shown: list[str] = []
        panel.source_field.textChanged.connect(shown.append)
        self._start_identity_check(panel)
        panel.load_source(other)
        self.release.set()                              # unfixed code: the old check runs to its end
        self._drain(panel)
        self.assertEqual(panel.source_field.text(), str(other))
        self.assertNotIn(str(self.image), shown)        # the old disc never appeared
        self.assertEqual(self.digest.chunks, 1)         # its check stopped at the next chunk
        self.assertEqual(self.dialogs, [])
        self.assertFalse(panel.operation_in_progress)

    def test_an_answer_for_a_disc_no_longer_current_is_dropped(self) -> None:
        panel = bump_panel.BumpPanel(None)
        self.addCleanup(panel.deleteLater)
        self.addCleanup(lambda: panel._pool.waitForDone(60_000))
        other = self.image.with_name("other-disc.iso")
        other.write_bytes(b"\x00" * 4096)
        shown: list[str] = []
        panel.source_field.textChanged.connect(shown.append)
        self.release.set()                              # the first check runs straight through
        panel._load_source(self.image)
        self.assertTrue(panel._pool.waitForDone(60_000))
        self.assertTrue(panel.operation_in_progress)    # its answer is queued, not yet delivered
        panel.load_source(other)                        # a newer disc arrives first
        self._drain(panel)
        self.assertEqual(self.digest.chunks, 4)
        self.assertNotIn(str(self.image), shown)        # the stale answer was dropped
        self.assertEqual(panel.source_field.text(), str(other))

    def test_a_failure_for_a_disc_no_longer_current_is_not_reported(self) -> None:
        panel = bump_panel.BumpPanel(None)
        self.addCleanup(panel.deleteLater)
        self.addCleanup(lambda: panel._pool.waitForDone(60_000))
        other = self.image.with_name("other-disc.iso")
        other.write_bytes(b"\x00" * 4096)
        self.release.set()

        def packages(path):
            if path == self.image:
                raise ValueError("the first disc's entry table is unreadable")
            return []

        with patch.object(bump_panel, "list_packages", side_effect=packages):
            panel._load_source(self.image)               # not the quiet hook: a failure would show a dialog
            self.assertTrue(panel._pool.waitForDone(60_000))   # its error is queued, not yet delivered
            panel.load_source(other)
            self._drain(panel)
        self.assertEqual(self.dialogs, [])
        self.assertNotIn("unreadable", panel.status_label.text())
        self.assertEqual(panel.source_field.text(), str(other))

    def test_a_write_is_waited_for_never_cancelled(self) -> None:
        panel = bump_panel.BumpPanel(None)
        self.addCleanup(panel.deleteLater)
        steps: list[str] = []
        entered = threading.Event()
        self.addCleanup(lambda: panel._pool.waitForDone(60_000))
        self.addCleanup(self.release.set)

        def write(progress):
            progress("Writing bump span", 0, 0)
            steps.append("written")
            entered.set()
            self.release.wait(60)
            progress("Verifying written span", 0, 0)
            steps.append("verified")
            return "ok"

        delivered: list[object] = []
        panel._run(write, delivered.append)
        self.assertTrue(entered.wait(60))
        task = next(iter(panel._tasks))
        self.release.set()
        self.assertTrue(panel.shutdown(60_000))
        self.assertFalse(task.cancelled.is_set())
        self.assertEqual(steps, ["written", "verified"])
        self.app.processEvents()
        self.assertEqual(delivered, ["ok"])

    def test_an_accepted_studio_close_stops_and_waits_for_the_identity_check(self) -> None:
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        panel = bump_panel.BumpPanel(None, parent=window)   # the page the uniform tabs build on demand
        window._bump_panel = panel
        self._start_identity_check(panel)
        window._allow_close = True
        window._workspace_dirty = False
        event = QCloseEvent()
        window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertEqual(panel._pool.activeThreadCount(), 0)   # the close waited for the thread
        self.assertEqual(self.digest.chunks, 1)
        self.app.processEvents()
        self.assertFalse(panel.operation_in_progress)


def _main_thread_waits_for_a_pool(main_ident: int) -> bool:
    """True while the GUI thread is blocked in a QThreadPool.waitForDone call (read off its Python frame)."""
    import linecache

    frame = sys._current_frames().get(main_ident)
    return frame is not None and "waitForDone(" in linecache.getline(frame.f_code.co_filename, frame.f_lineno)


class StudioCloseDrainsPageTasksTests(unittest.TestCase):
    """b81 follow-up: an accepted close leaves no page or window task running.

    Each task below blocks until the GUI thread is seen waiting for a pool (or the test's
    failure guard releases it), so an unfixed close returns with the tasks still alive."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_close_waits_for_sounds_commentary_and_window_tasks(self) -> None:
        from PyQt5.QtCore import QRunnable
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.commentary_panel_qt import CommentaryPanel
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        sounds = SoundsPanel(None, parent=window)
        commentary = CommentaryPanel(None, parent=window)
        main_ident = threading.get_ident()
        release = threading.Event()
        entered = [threading.Event() for _ in range(3)]
        ended: list[int] = []
        # Cleanups run last-in first-out: release, then wait for every pool.
        self.addCleanup(lambda: window.thread_pool.waitForDone(60_000))
        self.addCleanup(lambda: commentary._pool.waitForDone(60_000))
        self.addCleanup(lambda: sounds._pool.waitForDone(60_000))
        self.addCleanup(release.set)

        def blocked(index: int):
            def operation() -> str:
                entered[index].set()
                deadline = time.monotonic() + 60   # a failure guard only
                while not release.is_set() and time.monotonic() < deadline:
                    if _main_thread_waits_for_a_pool(main_ident):
                        break
                    release.wait(0.005)
                ended.append(index)
                return "read"
            return operation

        class _WindowTask(QRunnable):
            def run(self) -> None:
                blocked(2)()

        delivered: list[object] = []
        sounds._run(blocked(0), delivered.append, delivered.append, writes=False)        # page reads
        commentary._run(blocked(1), delivered.append, delivered.append, writes=False)
        window_task = _WindowTask()
        window_task.setAutoDelete(False)
        window.thread_pool.start(window_task)
        for flag in entered:
            self.assertTrue(flag.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        event = QCloseEvent()
        window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertEqual(sorted(ended), [0, 1, 2])       # every task had ended when close returned
        self.assertEqual(sounds._pool.activeThreadCount(), 0)
        self.assertEqual(commentary._pool.activeThreadCount(), 0)
        self.app.processEvents()
        self.assertEqual(delivered, ["read", "read"])     # waited for, not cancelled

    def _held(self, main_ident, release, entered, value):
        def operation(*_progress) -> str:
            entered.set()
            deadline = time.monotonic() + 60   # a failure guard only
            while not release.is_set() and time.monotonic() < deadline:
                if _main_thread_waits_for_a_pool(main_ident):
                    break
                release.wait(0.005)
            return value
        return operation

    def test_close_during_a_write_is_refused_the_write_finishes_and_a_second_close_succeeds(self) -> None:
        # b81 follow-up: an accepted close used to wait for a running write with the window frozen
        # (and, before M, cut it off at exit). Now the close is refused with a plain message.
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        sounds = SoundsPanel(None, parent=window)
        bump = bump_panel.BumpPanel(None, parent=window)
        main_ident = threading.get_ident()
        release = threading.Event()
        entered = [threading.Event(), threading.Event()]
        self.addCleanup(lambda: bump._pool.waitForDone(60_000))
        self.addCleanup(lambda: sounds._pool.waitForDone(60_000))
        self.addCleanup(release.set)
        delivered: list[object] = []
        sounds._run(self._held(main_ident, release, entered[0], "sound written"), delivered.append, delivered.append)
        bump._run(self._held(main_ident, release, entered[1], "bump written"), delivered.append)
        for flag in entered:
            self.assertTrue(flag.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        with patch("mod_editor.gui.studio_qt.QMessageBox.information") as information:
            first = QCloseEvent()
            window.closeEvent(first)
        self.assertFalse(first.isAccepted())                 # refused, not frozen, not cut off
        self.assertEqual(sounds._pool.activeThreadCount() + bump._pool.activeThreadCount(), 2)
        message = information.call_args.args[2]
        self.assertIn("The sound file", message.replace("the sound file", "The sound file"))
        self.assertIn("bump map", message)
        self.assertTrue(message.endswith(" are still being written. Wait for them to finish, then close."), message)
        release.set()
        self.assertTrue(sounds._pool.waitForDone(60_000))
        self.assertTrue(bump._pool.waitForDone(60_000))
        self.app.processEvents()
        self.assertEqual(sorted(delivered), ["bump written", "sound written"])   # both writes completed
        second = QCloseEvent()
        window.closeEvent(second)
        self.assertTrue(second.isAccepted())

    def test_a_mycareer_write_refuses_the_close_until_it_finishes(self) -> None:
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtCore import QThreadPool
        from mod_editor.gui.my_career_panel_qt import MyCareerPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        career = MyCareerPanel(parent=window)
        release, entered = threading.Event(), threading.Event()
        self.addCleanup(lambda: QThreadPool.globalInstance().waitForDone(60_000))
        self.addCleanup(release.set)
        delivered: list[object] = []
        career._run(self._held(threading.get_ident(), release, entered, "saved"), delivered.append)
        self.assertTrue(entered.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        with patch("mod_editor.gui.studio_qt.QMessageBox.information") as information:
            first = QCloseEvent()
            window.closeEvent(first)
        self.assertFalse(first.isAccepted())
        self.assertEqual(information.call_args.args[2],
                         "The MyCareer save is still being written. Wait for it to finish, then close.")
        release.set()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(60_000))
        self.app.processEvents()
        self.assertEqual(delivered, ["saved"])
        second = QCloseEvent()
        window.closeEvent(second)
        self.assertTrue(second.isAccepted())

    def test_a_write_that_never_started_does_not_refuse_later_closes(self) -> None:
        # Review defect 3: the write is counted before the task starts; if starting fails, the count must not stick.
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        sounds = SoundsPanel(None, parent=window)
        with patch.object(sounds._pool, "start", side_effect=RuntimeError("the pool refused the task")):
            with self.assertRaises(RuntimeError):
                sounds._run(lambda: "never runs", lambda _r: None, lambda _m: None)
        from mod_editor.gui.task_delivery import writes_in_progress
        self.assertEqual(writes_in_progress(window), ())
        window._allow_close = True
        window._workspace_dirty = False
        with patch("mod_editor.gui.studio_qt.QMessageBox.information") as information:
            event = QCloseEvent()
            window.closeEvent(event)
        information.assert_not_called()
        self.assertTrue(event.isAccepted())

    def test_a_stadium_studio_derivation_refuses_the_close_until_it_finishes(self) -> None:
        # Review M3 item 1: the first Stadium Studio open derives and writes its cache for 10-30 minutes on the
        # window's pool; an accepted close used to wait for it with the window frozen.
        from PyQt5.QtCore import QThreadPool
        from PyQt5.QtGui import QCloseEvent
        from PyQt5.QtWidgets import QLabel, QLineEdit
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        release, entered = threading.Event(), threading.Event()
        self.addCleanup(lambda: QThreadPool.globalInstance().waitForDone(60_000))
        self.addCleanup(release.set)
        held = self._held(threading.get_ident(), release, entered, "derived")

        def stadium_scenes(search, progress):
            held()
            raise RuntimeError("test: stop before the scene list is drawn")

        errors: list[str] = []
        window._show_error = errors.append                    # the scripted failure must not open a modal box
        window.facade.source_ready = True
        window.facade.stadium_available = True
        window.facade.stadium_scenes = stadium_scenes
        window._stadium_browser = SimpleNamespace(scenes_loading=False, scenes_loaded=False, scenes=(),
                                                  scene_metadata=QLabel(), count_label=QLabel(), search=QLineEdit())
        window._load_stadium_scenes()
        self.assertTrue(entered.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        with patch("mod_editor.gui.studio_qt.QMessageBox.information") as information:
            first = QCloseEvent()
            window.closeEvent(first)
        self.assertFalse(first.isAccepted())
        self.assertEqual(information.call_args.args[2],
                         "The Stadium Studio cache is still being written. Wait for it to finish, then close.")
        release.set()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(60_000))
        self.app.processEvents()
        self.assertEqual(len(errors), 1)                      # the scripted stop arrived as the task's failure
        second = QCloseEvent()
        window.closeEvent(second)
        self.assertTrue(second.isAccepted())

    def test_a_slow_read_is_let_go_after_the_read_budget(self) -> None:
        # Review M3 item 3: reads are waited for up to a shared budget (15 s; 50 ms here), then the close proceeds.
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        window._read_wait_ms = 50
        sounds = SoundsPanel(None, parent=window)
        release, entered = threading.Event(), threading.Event()
        self.addCleanup(lambda: sounds._pool.waitForDone(60_000))
        self.addCleanup(release.set)

        def slow_read() -> str:
            entered.set()
            release.wait(60)              # only the test ends it
            return "read"

        sounds._run(slow_read, lambda _r: None, lambda _m: None, writes=False)
        self.assertTrue(entered.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        started = time.monotonic()
        event = QCloseEvent()
        window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertEqual(sounds._pool.activeThreadCount(), 1)     # the read was let go, not waited for
        self.assertLess(time.monotonic() - started, 30)           # a generous ceiling; the budget is 50 ms

    def test_quit_lets_a_slow_read_go_after_the_budget(self) -> None:
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        window._read_wait_ms = 50
        sounds = SoundsPanel(None, parent=window)
        release, entered = threading.Event(), threading.Event()
        self.addCleanup(lambda: sounds._pool.waitForDone(60_000))
        self.addCleanup(release.set)
        sounds._run(lambda: (entered.set(), release.wait(60))[1], lambda _r: None, lambda _m: None, writes=False)
        self.assertTrue(entered.wait(60))
        window._stop_page_tasks()                                  # what aboutToQuit runs
        self.assertEqual(sounds._pool.activeThreadCount(), 1)

    def test_one_write_reads_in_the_singular(self) -> None:
        from PyQt5.QtGui import QCloseEvent
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        bump = bump_panel.BumpPanel(None, parent=window)
        release, entered = threading.Event(), threading.Event()
        self.addCleanup(lambda: bump._pool.waitForDone(60_000))
        self.addCleanup(release.set)
        bump._run(self._held(threading.get_ident(), release, entered, "bump written"), lambda _result: None)
        self.assertTrue(entered.wait(60))
        window._allow_close = True
        window._workspace_dirty = False
        with patch("mod_editor.gui.studio_qt.QMessageBox.information") as information:
            event = QCloseEvent()
            window.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertEqual(information.call_args.args[2],
                         "The bump map is still being written. Wait for it to finish, then close.")

    def test_quit_waits_for_a_running_write(self) -> None:
        # The application quit cannot be refused, so it waits for the write instead of cutting it off.
        from mod_editor.gui.sounds_panel_qt import SoundsPanel
        from mod_editor.gui.studio_qt import StudioMainWindow

        window = StudioMainWindow(offer_recovery=False)
        self.addCleanup(window.deleteLater)
        sounds = SoundsPanel(None, parent=window)
        release, entered = threading.Event(), threading.Event()
        ended: list[str] = []
        self.addCleanup(lambda: sounds._pool.waitForDone(60_000))
        self.addCleanup(release.set)
        held = self._held(threading.get_ident(), release, entered, "written")
        sounds._run(lambda: ended.append(held()) or "written", lambda _r: None, lambda _m: None)
        self.assertTrue(entered.wait(60))
        self.app.aboutToQuit.emit()
        self.assertEqual(ended, ["written"])
        self.assertEqual(sounds._pool.activeThreadCount(), 0)


class WriteCountingTests(unittest.TestCase):
    """Review M3 item 2: writing() needs its pool, and a write dropped before it began is counted again once it runs."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_the_pool_is_required(self) -> None:
        from PyQt5.QtWidgets import QWidget
        from mod_editor.gui.task_delivery import writing

        owner = QWidget()
        self.addCleanup(owner.deleteLater)
        with self.assertRaises(TypeError):
            writing(owner, "The file", lambda: None)            # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            writing(owner, "The file", lambda: None, None)

    def test_a_dropped_entry_is_counted_again_while_it_runs(self) -> None:
        from PyQt5.QtCore import QThreadPool
        from PyQt5.QtWidgets import QWidget
        from mod_editor.gui.task_delivery import writes_in_progress, writing

        owner = QWidget()
        self.addCleanup(owner.deleteLater)
        idle = QThreadPool()
        release, entered = threading.Event(), threading.Event()
        run = writing(owner, "The file", lambda: (entered.set(), release.wait(60)), idle)
        self.assertEqual(writes_in_progress(owner), ())           # never started and its pool idle: dropped
        worker = threading.Thread(target=run)                    # a caller that starts it elsewhere anyway
        self.addCleanup(worker.join, 60)
        self.addCleanup(release.set)
        worker.start()
        self.assertTrue(entered.wait(60))
        self.assertEqual(writes_in_progress(owner), ("The file",))
        release.set()
        worker.join(60)
        self.assertEqual(writes_in_progress(owner), ())


class _CountingSha256:
    """Stands in for the panel module's hashlib.sha256 and counts whole-image hashes it starts."""

    def __init__(self) -> None:
        self.started = 0

    def __call__(self, *args):
        self.started += 1
        return hashlib.sha256(*args)


class OpenThenBumpHashesOnceTests(unittest.TestCase):
    """b81 follow-up: the disc open hashes the whole image; the Bump page reuses that verdict for the same, unchanged file."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.image = Path(temporary.name) / "retail-size.iso"
        self.payload = bytes(range(256)) * 4096          # 1 MiB stands in for the 6.3 GB image
        self.image.write_bytes(self.payload)
        for active in (patch.object(bump_panel, "RETAIL_XISO_SIZE", len(self.payload)),
                       patch.object(bump_panel, "RETAIL_XISO_SHA256", hashlib.sha256(self.payload).hexdigest()),
                       patch.object(bump_panel, "list_packages", return_value=[])):
            active.start()
            self.addCleanup(active.stop)
        bump_panel.clear_retail_probe_cache()
        self.addCleanup(bump_panel.clear_retail_probe_cache)
        self.bump_hashes = _CountingSha256()
        hashing = patch.object(bump_panel, "hashlib", SimpleNamespace(sha256=self.bump_hashes))
        hashing.start()
        self.addCleanup(hashing.stop)
        self.open_hashes: list[str] = []

    def _window(self, during_open=None):
        from mod_editor.gui.studio_qt import BrowseOnlyFacade, StudioMainWindow

        reads = self.open_hashes

        class HashingFacade(BrowseOnlyFacade):
            """The open's identity hash: one whole-file SHA-256 (what Nfl2k5SourceCache.index does)."""

            def load_source(self, source, progress):
                if during_open is not None:
                    during_open()
                reads.append(str(source))
                self.source_sha256 = hashlib.sha256(Path(source).read_bytes()).hexdigest()
                self.source_path = Path(source)
                return None

        window = StudioMainWindow(facade=HashingFacade(), offer_recovery=False)
        self.addCleanup(window.deleteLater)
        panel = bump_panel.BumpPanel(None, parent=window)
        self.addCleanup(lambda: panel._pool.waitForDone(60_000))
        return window, panel

    def _open(self, window) -> None:
        window._load_source_path(self.image)
        for _ in range(10):                       # event-ordered: the open task, then its queued result
            self.assertTrue(window.thread_pool.waitForDone(60_000))
            self.app.processEvents()
            if not window._blocking:
                break
        self.assertFalse(window._blocking)

    def _show_bump(self, panel) -> None:
        panel.load_source(self.image)
        for _ in range(4):
            self.assertTrue(panel._pool.waitForDone(60_000))
            self.app.processEvents()

    def test_open_then_bump_page_reads_the_whole_image_once(self) -> None:
        window, panel = self._window()
        self._open(window)
        self._show_bump(panel)
        self.assertEqual(len(self.open_hashes) + self.bump_hashes.started, 1)   # was 2
        self.assertTrue(panel.retail_warning.isVisibleTo(panel))                # the reused verdict is the right one
        self.assertEqual(panel.source_field.text(), str(self.image))

    def test_a_file_changed_after_the_open_is_hashed_again(self) -> None:
        window, panel = self._window()
        self._open(window)
        changed = bytearray(self.payload)
        changed[0] ^= 0xFF
        self.image.write_bytes(bytes(changed))
        later = self.image.stat().st_mtime_ns + 5_000_000_000
        os.utime(self.image, ns=(later, later))
        self._show_bump(panel)
        self.assertEqual(self.bump_hashes.started, 1)
        self.assertFalse(panel.retail_warning.isVisibleTo(panel))               # its own verdict, not the open's

    def test_a_file_changed_during_the_open_is_not_reused(self) -> None:
        def touch() -> None:
            later = self.image.stat().st_mtime_ns + 5_000_000_000
            os.utime(self.image, ns=(later, later))

        window, panel = self._window(during_open=touch)
        self._open(window)
        self._show_bump(panel)
        self.assertEqual(self.bump_hashes.started, 1)


if __name__ == "__main__":
    unittest.main()
