"""APF Studio's window: display scale, progress above 2 GB, two windows at once (beta 82)."""

import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import QApplication, QProgressDialog, QWidget

from mod_editor.apf_studio import gui, ps3_texture_bundle_qt
from mod_editor.apf_studio.models import ApfCategory
from mod_editor.apf_studio.project import WorkspaceStateStore

GAME = 3_919_216_640


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_windows_display_scale_is_not_rounded(self):
        calls = []

        class Stop(Exception):
            pass

        class Application:
            instance = staticmethod(lambda: None)
            setAttribute = staticmethod(lambda *a: None)
            setHighDpiScaleFactorRoundingPolicy = staticmethod(calls.append)

            def __init__(self, *_args):
                raise Stop
        for windows, expected in ((True, [Qt.HighDpiScaleFactorRoundingPolicy.PassThrough]), (False, [])):
            calls.clear()
            with patch.object(gui, "QApplication", Application), patch.object(gui.platform_compat, "IS_WINDOWS", windows), patch(
                    "mod_editor.gui.locate_qt_plugins"), self.assertRaises(Stop):
                gui.launch_studio()
            self.assertEqual(calls, expected)

    def test_a_worker_reports_byte_counts_above_two_gigabytes(self):
        seen = []
        task = gui._BackgroundTask(lambda progress: progress("Copying", GAME // 2, GAME))
        task.signals.progress.connect(lambda *row: seen.append(row))
        task.run()
        self.assertEqual(seen, [("Copying", GAME // 2, GAME)])

    def test_the_build_window_shows_the_right_share(self):
        parent = QWidget()
        self.addCleanup(parent.close)
        shown = []

        def run_task(_label, operation, _done, _blocking):
            operation(lambda *_row: None)
            return True

        def watch(message, done, total):
            shown.append((parent.findChild(QProgressDialog).value(), parent.findChild(QProgressDialog).maximum()))

        def work(report):
            report("Copying", GAME // 2, GAME)
            watch(*("", 0, 0))
        ps3_texture_bundle_qt.run_crest_task(parent, run_task, "Building", work, lambda _result: None)
        self.assertEqual(shown, [(500, 1000)])

    def test_starting_opens_one_window_and_no_flashing_parts(self):
        seen = []

        class Loose(QObject):
            def eventFilter(self, watched, event):
                if event.type() == QEvent.Show and isinstance(watched, QWidget) and watched.isWindow():
                    seen.append(f"{type(watched).__name__} {getattr(watched, 'text', str)()[:40]!r}")
                return False
        watcher = Loose()
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"HOME": folder, "USERPROFILE": folder}):
            self.app.installEventFilter(watcher)
            try:
                window = gui.ApfStudioMainWindow()
            finally:
                self.app.removeEventFilter(watcher)
            self.addCleanup(window.deleteLater)
            self.assertEqual(seen, [])
            audio = window._pages[ApfCategory.AUDIO].inspector
            roster = window._pages[ApfCategory.ROSTERS].inspector
            self.assertFalse(audio.play_audio_button.isHidden())
            self.assertTrue(audio.apply_roster_name_button.isHidden())
            self.assertFalse(roster.apply_roster_name_button.isHidden())
            self.assertTrue(roster.play_audio_button.isHidden())

    def test_a_second_window_leaves_the_first_ones_autosave_alone(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)          # after the locks are closed: Windows deletes no open file
        root = Path(folder).resolve()
        game = root / "game"
        game.mkdir()
        first = WorkspaceStateStore(root / "state").for_this_window()
        self.addCleanup(os.close, first._window_lock)
        first.record_source(game, "a" * 64)
        first.recovery_path.write_bytes(b"unsaved work of the first window")
        first.register_recovery(source_path=game, source_sha256="a" * 64, project_path=first.recovery_path)
        second = WorkspaceStateStore(root / "state").for_this_window()
        self.assertNotEqual(second.root, first.root)
        self.assertIsNone(second.recovery_candidate())
        self.assertEqual(second.read().recent_sources, (str(game),))
        second.recovery_path.write_bytes(b"of the second")
        second.register_recovery(source_path=game, source_sha256="a" * 64, project_path=second.recovery_path)
        self.assertTrue(second.clear_recovery())
        self.assertEqual(first.recovery_candidate().project_path.read_bytes(), b"unsaved work of the first window")
        # a crash of the second window: the next second window finds its own edits
        second.recovery_path.write_bytes(b"left by a crash")
        second.register_recovery(source_path=game, source_sha256="a" * 64, project_path=second.recovery_path)
        os.close(second._window_lock)
        again = WorkspaceStateStore(root / "state").for_this_window()
        self.addCleanup(os.close, again._window_lock)
        self.assertEqual((again.root, again.recovery_candidate().project_path.read_bytes()), (second.root, b"left by a crash"))
        with patch.dict(os.environ, {"MOD_STUDIO_UPDATE_READY": "x"}), patch.object(WorkspaceStateStore, "_claim_when_free"):
            self.assertEqual(WorkspaceStateStore(root / "state").for_this_window().root, first.root)

    def test_after_an_update_the_new_window_takes_the_autosave_over(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        root = Path(folder).resolve() / "state"
        old = WorkspaceStateStore(root).for_this_window()
        with patch.dict(os.environ, {"MOD_STUDIO_UPDATE_READY": "x"}):
            new = WorkspaceStateStore(root).for_this_window()
        self.assertEqual((new.root, new._window_lock), (old.root, None))
        os.close(old._window_lock)
        until = time.monotonic() + 10
        while new._window_lock is None and time.monotonic() < until:
            time.sleep(0.05)
        self.addCleanup(os.close, new._window_lock)
        later = WorkspaceStateStore(root).for_this_window()
        self.addCleanup(os.close, later._window_lock)
        self.assertNotEqual(later.root, new.root)


if __name__ == "__main__":
    unittest.main()
