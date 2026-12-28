"""A folder the Studio may not write in, a file another program has open: said at once, and a finished disc is kept (beta 81).

Windows gives no answer from ``os.access`` for a folder, and Python's tempfile then tries 2,147,483,647 names. Runs on Linux and
under the Setup's own Python for Windows.
"""
from __future__ import annotations

import contextlib
import errno
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(Path(__file__).parent)]

from mod_editor.core import image_use, modpack, modpack_files, platform_compat as pc  # noqa: E402
from mod_editor.core.errors import ValidationError  # noqa: E402

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def refuse_new_files(folder: Path):
    """``os.open`` and ``os.mkdir`` as Windows answers in C:\\ or Program Files: no new entry, whatever ``os.access`` says."""
    real_open, real_mkdir = os.open, os.mkdir
    inside = lambda path: os.path.dirname(os.path.abspath(os.fspath(path)).removeprefix("\\\\?\\")) == str(folder)  # noqa: E731

    def opened(path, flags, *args, **options):
        if flags & os.O_CREAT and inside(path):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_open(path, flags, *args, **options)

    def made(path, *args, **options):
        if inside(path):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_mkdir(path, *args, **options)
    return mock.patch.multiple(os, open=opened, mkdir=made)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()


class RefusedFolder(Case):
    def test_every_helper_says_so_at_once(self):
        for name in ("temporary_file", "temporary_folder", "temporary_directory", "temporary_stream"):
            with self.subTest(name), refuse_new_files(self.root):
                began = time.monotonic()
                with self.assertRaises(pc.FolderNotWritable) as caught:
                    getattr(pc, name)(dir=self.root)
                self.assertLess(time.monotonic() - began, 5)
                self.assertIn(str(self.root), str(caught.exception))
                self.assertIn("Choose another folder", str(caught.exception).replace("another \nfolder", "another folder"))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_the_helpers_make_what_tempfile_makes(self):
        handle, name = pc.temporary_file(prefix="a-", suffix=".b", dir=self.root)
        os.close(handle)
        self.assertRegex(Path(name).name, r"^a-.*\.b$")
        self.assertTrue(Path(pc.temporary_folder(prefix="c-", dir=self.root)).is_dir())
        with pc.temporary_directory(dir=self.root) as folder:
            self.assertTrue(Path(folder).is_dir())
        with pc.temporary_stream("w", encoding="utf-8", dir=self.root) as stream:
            stream.write("x")

    def test_other_errors_keep_their_own_words(self):
        with self.assertRaises(FileNotFoundError):
            pc.temporary_file(dir=self.root / "missing")
        with mock.patch.object(pc.tempfile, "mkstemp", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaisesRegex(OSError, "full"):
                pc.temporary_file(dir=self.root)

    def test_windows_python_stops_after_a_few_names(self):
        code = ("import os,tempfile,sys; sys.path.insert(0, os.getcwd()); from mod_editor.core import platform_compat as p; "
                "print(tempfile.TMP_MAX if p.IS_WINDOWS else min(tempfile.TMP_MAX, p.TEMPORARY_NAME_TRIES))")
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertIn(int(done.stdout or 0), range(1, pc.TEMPORARY_NAME_TRIES + 1), done.stderr)     # newer Pythons try 20

    def test_the_output_check_covers_every_build_and_leaves_nothing(self):
        self.assertEqual(pc.large_output_problem(self.root, 6 * 1024**3), "")
        self.assertEqual(pc.output_folder_problem(self.root / "missing"), "")
        with refuse_new_files(self.root):
            self.assertIn("may not write in this folder", pc.large_output_problem(self.root, 6 * 1024**3))
        self.assertEqual(list(self.root.iterdir()), [])

    @unittest.skipIf(os.name == "nt" or IS_ROOT, "folder rights work differently here")
    def test_a_real_folder_without_the_right_to_write(self):
        self.root.chmod(0o555)
        self.addCleanup(self.root.chmod, 0o755)
        self.assertIn("may not write", pc.output_folder_problem(self.root))
        with self.assertRaises(pc.FolderNotWritable):
            pc.temporary_folder(dir=self.root)

    def test_the_installers_own_file(self):
        with refuse_new_files(self.root), self.assertRaisesRegex(modpack.ModpackError, "may not write in this folder"):
            with modpack_files._transaction(self.root / "disc.iso"):
                self.fail("nothing may start")

    def test_a_copy_is_suggested_where_it_can_be_written(self):
        from mod_editor.gui.ux_text import suggest_copy_name
        home, games = self.root / "home", self.root / "games"
        (home / "Downloads").mkdir(parents=True)
        games.mkdir()
        source = games / "game.iso"
        source.write_bytes(b"x")
        with mock.patch.object(Path, "home", return_value=home):
            self.assertEqual(Path(suggest_copy_name(source)).parent, games)
            with refuse_new_files(games):
                self.assertEqual(Path(suggest_copy_name(source)), home / "Downloads" / "game (modded).xiso.iso")


class ProgressOfADisc(unittest.TestCase):
    def test_a_disc_of_six_gb_shows_its_real_share(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication, QProgressBar
        from mod_editor.gui import throw_tuning_panel_qt as panel
        from mod_editor.gui.task_delivery import set_bar
        app = QApplication.instance() or QApplication([])
        bar, signals = QProgressBar(), panel._TaskSignals()
        signals.progress.connect(lambda _stage, done, total: set_bar(bar, done, total))
        signals.progress.emit("Copying disc image", 3_000_000_000, 6_000_000_000)
        self.assertEqual((bar.value(), bar.maximum()), (500, 1000))
        signals.progress.emit("Checking", 0, 0)
        self.assertEqual((bar.minimum(), bar.maximum()), (0, 0))
        del app


class OpenOrReadOnlyFile(Case):
    def held(self):
        error = PermissionError(13, "Access is denied")
        error.winerror = 5
        return error

    def test_a_free_file_can_be_replaced_and_is_not_changed(self):
        target = self.root / "disc.iso"
        self.assertEqual(image_use.replace_problem(target), "")
        target.write_bytes(b"old")
        before = target.stat().st_mtime_ns
        self.assertEqual(image_use.replace_problem(target), "")
        self.assertEqual((target.read_bytes(), target.stat().st_mtime_ns), (b"old", before))

    def test_an_open_file_is_named_before_the_work(self):
        target = self.root / "disc.iso"
        target.write_bytes(b"old")
        code = "import sys; f = open(sys.argv[1], 'rb'); print('open', flush=True); sys.stdin.read()"
        with subprocess.Popen([sys.executable, "-c", code, str(target)], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
            other.stdout.readline()
            if os.name == "nt" or sys.platform.startswith("linux"):
                self.assertIn(target.name, image_use.replace_problem(target))
            other.stdin.close()
        self.assertEqual(target.read_bytes(), b"old")

    @unittest.skipUnless(os.name == "nt", "a file marked read-only stops only Windows")
    def test_a_read_only_file_is_named_before_the_work(self):
        target = self.root / "disc.iso"
        target.write_bytes(b"old")
        target.chmod(stat.S_IREAD)
        self.addCleanup(target.chmod, stat.S_IWRITE | stat.S_IREAD)
        self.assertIn("read-only", image_use.replace_problem(target))

    def test_a_finished_disc_is_kept_with_its_receipts(self):
        target, stage = self.root / "disc.xiso.iso", self.root / "stage"
        stage.mkdir()
        staged = stage / target.name
        staged.write_bytes(b"new disc")
        Path(str(staged) + ".greens.json").write_bytes(b"{}")
        target.write_bytes(b"old disc")
        (self.root / "disc (finished).xiso.iso").write_bytes(b"an earlier one")
        states = image_use.receipt_states(target, (".greens.json",))
        with mock.patch.object(image_use.os, "replace", side_effect=self.held()), mock.patch.object(image_use.time, "sleep"):
            with self.assertRaises(image_use.FinishedElsewhere) as caught:
                image_use.publish_image(staged, target, target.stat())
        kept = self.root / "disc (finished 2).xiso.iso"
        self.assertEqual(caught.exception.path, kept)
        self.assertIsInstance(caught.exception, ValidationError)
        self.assertIn(kept.name, str(caught.exception))
        self.assertEqual((kept.read_bytes(), target.read_bytes()), (b"new disc", b"old disc"))
        self.assertEqual(states, image_use.receipt_states(target, (".greens.json",)))

    def test_a_finished_disc_a_scanner_holds_gets_a_second_name_or_a_copy(self):
        target, staged = self.root / "disc.iso", self.root / "stage.iso"
        full = OSError(errno.ENOSPC, "No space left on device")
        for number, blocked in enumerate((("publish_no_replace",), ("publish_no_replace", "_link")), 1):
            with self.subTest(blocked=blocked), contextlib.ExitStack() as patches:
                staged.write_bytes(b"new disc")
                patches.enter_context(mock.patch.object(image_use.time, "sleep"))
                for name, error in zip(blocked, (self.held(), full)):
                    def refuse(old, new, error=error, real=getattr(image_use, name)):
                        if Path(old) == staged:             # the copy is another file: nobody holds it
                            raise error
                        return real(old, new)
                    patches.enter_context(mock.patch.object(image_use, name, side_effect=refuse))
                with self.assertRaises(image_use.FinishedElsewhere) as caught:
                    image_use.publish_image(staged, target, None)
                kept = self.root / ("disc (finished).iso" if number == 1 else "disc (finished 2).iso")
                self.assertEqual((caught.exception.path, kept.read_bytes()), (kept, b"new disc"))
                staged.unlink()

    def test_a_disc_nobody_can_name_stays_and_is_named(self):
        target, seen = self.root / "disc.iso", []
        blocked = [mock.patch.object(image_use, name, side_effect=self.held())
                   for name in ("publish_no_replace", "_link", "_copy_beside")]
        with contextlib.ExitStack() as patches:
            for patch in (*blocked, mock.patch.object(image_use.time, "sleep")):
                patches.enter_context(patch)
            with self.assertRaisesRegex(modpack.ModpackError, "is finished") as caught:
                with modpack_files._transaction(target, keep=[]) as part:
                    part.write_bytes(b"new disc")
                    seen.append(part)
        self.assertEqual(seen[0].read_bytes(), b"new disc")
        self.assertIn(seen[0].name, str(caught.exception))

    def test_a_folder_that_refuses_for_a_moment_is_not_called_refused(self):
        real, refused = pc.tempfile.mkstemp, [PermissionError(errno.EACCES, "scanner")]

        def busy(*args, **options):
            if refused:
                raise refused.pop()
            return real(*args, **options)
        with mock.patch.object(pc.tempfile, "mkstemp", side_effect=busy):
            handle, name = pc.temporary_file(dir=self.root)
        os.close(handle)
        self.assertTrue(Path(name).is_file())


if __name__ == "__main__":
    unittest.main()
