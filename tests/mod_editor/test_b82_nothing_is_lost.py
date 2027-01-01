"""beta 82 review: neither somebody else's file nor a finished disc is lost at the end of an install or a download."""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import image_use, modpack_files, softdrink_pack as sp    # noqa: E402
from test_softdrink_pack import BODY, FULL_NAME, PackCase, Usage               # noqa: E402


def held():
    error = PermissionError(13, "Access is denied")
    error.winerror = 5
    return error


class Discs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.target = self.root / "disc.xiso.iso"
        self.kept = self.root / "disc (finished).xiso.iso"

    def install(self, *, replacing=None, overwrite=True, meanwhile=lambda: None):
        found = []
        with modpack_files._transaction(self.target, (), overwrite, keep=found, replacing=replacing) as part:
            part.write_bytes(b"new disc")
            meanwhile()
        return found

    def another(self):
        self.target.unlink()
        (self.root / "holds the old number").write_bytes(b"")
        self.target.write_bytes(b"somebody else's file")

    def test_the_file_the_person_agreed_to_is_replaced(self):
        self.target.write_bytes(b"old disc")
        self.assertEqual(self.install(replacing=self.target.stat()), [])
        self.assertEqual(self.target.read_bytes(), b"new disc")

    def test_a_file_that_came_during_the_install_stays(self):
        self.target.write_bytes(b"old disc")
        self.assertEqual(self.install(meanwhile=self.another), [self.kept])
        self.assertEqual((self.target.read_bytes(), self.kept.read_bytes()), (b"somebody else's file", b"new disc"))

    def test_a_file_that_came_during_the_download_stays(self):
        self.target.write_bytes(b"old disc")
        agreed = self.target.stat()
        self.another()
        self.assertEqual(self.install(replacing=agreed), [self.kept])
        self.assertEqual(self.target.read_bytes(), b"somebody else's file")

    def test_a_file_that_came_while_windows_held_the_name_stays(self):
        self.target.write_bytes(b"old disc")
        real = os.replace

        def replace(old, new):
            if str(new).endswith(self.target.name) and self.target.read_bytes() == b"old disc":
                self.another()
                raise held()
            return real(old, new)
        with mock.patch.object(image_use.os, "replace", side_effect=replace), mock.patch.object(image_use.time, "sleep"):
            self.assertEqual(self.install(), [self.kept])
        self.assertEqual(self.target.read_bytes(), b"somebody else's file")

    def test_an_old_disc_deleted_meanwhile_leaves_its_name(self):
        self.target.write_bytes(b"old disc")
        self.assertEqual(self.install(meanwhile=self.target.unlink), [])
        self.assertEqual(self.target.read_bytes(), b"new disc")

    @unittest.skipIf(os.name == "nt", "needs the right to make links")
    def test_a_link_that_came_meanwhile_does_not_cost_the_disc(self):
        original = self.root / "original.iso"
        original.write_bytes(b"original")
        self.assertEqual(self.install(overwrite=False, meanwhile=lambda: self.target.symlink_to(original)), [self.kept])
        self.assertEqual((original.read_bytes(), self.kept.read_bytes()), (b"original", b"new disc"))

    def test_receipts_of_another_disc_are_not_overwritten(self):
        stage = self.root / "stage"
        stage.mkdir()
        staged = stage / self.target.name
        staged.write_bytes(b"new disc")
        Path(f"{staged}.greens.json").write_bytes(b"new receipt")
        other = Path(f"{self.kept}.greens.json")
        other.write_bytes(b"somebody else's receipt")
        with mock.patch.object(image_use, "_publish_image", side_effect=held()):
            with self.assertRaises(image_use.FinishedElsewhere) as caught:
                image_use.publish_image_with_receipts(staged, self.target, None, {".greens.json": None})
        second = self.root / "disc (finished 2).xiso.iso"
        self.assertEqual(caught.exception.path, second)
        self.assertEqual((other.read_bytes(), Path(f"{second}.greens.json").read_bytes()),
                         (b"somebody else's receipt", b"new receipt"))

    def test_a_scanner_that_holds_everything_is_waited_for(self):
        """exFAT with little room: no second name, no copy. The build's work folder goes afterwards, so the disc must wait."""
        staged, tries = self.root / "stage.iso", []
        staged.write_bytes(b"new disc")
        real = image_use.publish_new

        def busy(old, new):
            tries.append(new)
            if len(tries) < 260:
                raise held()
            return real(old, new)
        with mock.patch.object(image_use, "publish_new", side_effect=busy), mock.patch.object(image_use.time, "sleep"), \
                mock.patch.object(image_use, "_link", side_effect=OSError(errno.EINVAL, "no links here")), \
                mock.patch.object(image_use.shutil, "disk_usage", return_value=Usage(10, 9, 1)):
            with self.assertRaises(image_use.FinishedElsewhere):
                image_use.publish_image(staged, self.target, None)
        self.assertEqual(self.kept.read_bytes(), b"new disc")
        self.assertEqual(list(self.root.iterdir()), [self.kept])

    def test_a_copy_has_its_name_only_when_it_is_whole(self):
        staged, seen = self.root / "stage.iso", []
        staged.write_bytes(b"new disc")

        def stops(_source, output, _size):
            output.write(b"new")
            seen.append(self.kept.exists())
            raise OSError(errno.EIO, "gone")
        with mock.patch.object(image_use.shutil, "copyfileobj", side_effect=stops), self.assertRaises(OSError):
            image_use._copy_beside(staged, self.kept)
        self.assertEqual((seen, list(self.root.iterdir())), ([False], [staged]))
        image_use._copy_beside(staged, self.kept)
        self.assertEqual(self.kept.read_bytes(), b"new disc")

    def test_the_person_sees_that_it_waits_and_can_cancel(self):
        said = []

        def waiting(stage, _done, _total):
            said.append(stage)
            if len(said) == 3:
                raise modpack_files.m.ModpackError("Cancelled. ")
        for progress, outcome in ((lambda *row: said.append(row[0]), None), (waiting, "Cancelled")):
            said.clear()
            tries = [held()] * 5
            real = image_use.publish_new
            with self.subTest(cancel=bool(outcome)), mock.patch.object(image_use.time, "sleep"), mock.patch.object(
                    image_use, "publish_new", side_effect=lambda *names: self.once(tries, real, *names)):
                try:
                    with modpack_files._transaction(self.target, keep=[], progress=progress) as part:
                        part.write_bytes(b"new disc")
                except modpack_files.m.ModpackError as exc:
                    self.assertTrue(str(exc).startswith(outcome))
                self.assertIn("Waiting for another program", said[0])
                self.assertEqual([item.name for item in self.root.iterdir()], [] if outcome else [self.target.name])
            if not outcome:
                self.target.unlink()

    def test_a_build_says_it_too(self):
        """mod_build passes nothing: the line goes to the progress of the running build."""
        from mod_editor.core import build_steps
        said, tries, real = [], [held()], image_use.publish_new
        staged = self.root / "stage.iso"
        staged.write_bytes(b"new disc")
        with build_steps.track(lambda message, *_row: said.append(message)), mock.patch.object(image_use.time, "sleep"), \
                mock.patch.object(image_use, "publish_new", side_effect=lambda *names: self.once(tries, real, *names)):
            image_use.publish_image(staged, self.target, None)
        self.assertIn(image_use.WAITING, said)

    @staticmethod
    def once(tries, real, *names):
        if tries:
            raise tries.pop()
        return real(*names)

    @unittest.skipIf(os.name == "nt", "Windows renames without links")
    def test_a_drive_without_links_still_gets_its_disc(self):
        staged = self.root / "stage.iso"
        staged.write_bytes(b"new disc")
        with mock.patch.object(image_use, "publish_no_replace", side_effect=OSError(errno.ENOTSUP, "no links")):
            image_use.publish_new(staged, self.target)
            self.assertEqual((self.target.read_bytes(), staged.exists()), (b"new disc", False))
            staged.write_bytes(b"another")
            with self.assertRaises(FileExistsError):
                image_use.publish_new(staged, self.target)
        self.assertEqual(self.target.read_bytes(), b"new disc")


class Downloads(PackCase):
    def setUp(self):
        super().setUp()
        self.page.add(sp.PACK_RELEASE, FULL_NAME)      # hf811: the Full pack lives on the page of the release that names it

    def test_files_of_a_browser_stay(self):
        theirs = [self.folder / (FULL_NAME + ending) for ending in (".part", ".part.json", ".part.lock", ".crdownload")]
        for path in theirs:
            path.write_bytes(b"the browser's")
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual([item.read_bytes() for item in theirs], [b"the browser's"] * 4)

    def test_a_file_the_browser_finished_meanwhile_stays(self):
        target = self.folder / FULL_NAME
        path, _checked = self.get(progress=lambda _s, done, _t: done and not target.exists() and target.write_bytes(b"browser"))
        self.assertEqual((path.read_bytes(), target.read_bytes()), (BODY, b"browser"))
        self.assertEqual(path.name, FULL_NAME.replace(".2k5patch", " (2).2k5patch"))

    def test_a_whole_part_is_not_loaded_again_without_the_list(self):
        self.part.write_bytes(BODY)
        Path(f"{self.part}.json").write_text(json.dumps({"sha256": sp.published_sha256(self.page.find().assets[sp.FULL])}))
        unlisted = sp.expected_release(self.page.base + "dl/")
        self.page.requests.clear()
        path, _checked = self.get(release=unlisted)
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual(self.page.downloads(), [])

    def test_a_full_drive_does_not_empty_the_note_of_the_part(self):
        cancelled = threading.Event()
        with self.assertRaises(sp.PackCancelled):
            self.get(cancelled=cancelled, progress=lambda _s, done, _t: done and cancelled.set())
        note = Path(f"{self.part}.json")
        before = note.stat().st_mtime_ns, note.read_bytes()
        cancelled.clear()
        with self.assertRaises(sp.PackCancelled):
            self.get(cancelled=cancelled, progress=lambda s, done, _t: s == "Downloading" and cancelled.set())
        self.assertEqual((note.stat().st_mtime_ns, note.read_bytes()), before)

    def test_a_download_folder_without_locks_has_one_writer_too(self):
        """The lock lies in the Studio's own folder: nothing beside the part but its note."""
        seen = set()
        self.get(progress=lambda _s, done, _t: done and seen.update(item.name for item in self.folder.iterdir()))
        self.assertLessEqual(seen, {self.part.name, self.part.name + ".json", FULL_NAME})


class Words(unittest.TestCase):
    def test_a_disc_with_another_name_is_not_called_a_failure(self):
        from PyQt5.QtWidgets import QApplication
        from mod_editor.core import build_steps
        from mod_editor.gui import ux_text
        app = QApplication.instance() or QApplication([])
        finished = image_use.FinishedElsewhere(Path("disc (finished).iso").absolute(), Path("disc.iso").absolute())
        for message in (str(finished), str(build_steps.contextualize(finished, None))):
            self.assertEqual(ux_text.finished_elsewhere(message), str(finished))
            with mock.patch.object(ux_text.QMessageBox, "information") as shown:
                ux_text.show_build_failure(None, {"message": message})
            self.assertEqual(shown.call_args.args[1:], ("Your disc is finished", str(finished)))
        self.assertEqual(ux_text.finished_elsewhere("No space left on device"), "")
        del app

    def test_an_error_after_cancel_keeps_its_own_words(self):
        from mod_editor.gui.softdrink_setup_qt import SoftdrinkSetup
        said = []
        page = mock.Mock(_was_cancelled=True, pack=None, _problem=said.append)
        SoftdrinkSetup._install_failed(page, "Your disc is finished, but the drive refused to give it its name.")
        SoftdrinkSetup._install_failed(page, "Cancelled. The part already downloaded is kept.")
        self.assertIn("is finished", said[0])
        self.assertIn("No disc was made", said[1])


if __name__ == "__main__":
    unittest.main()
