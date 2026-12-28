"""The files the Studio keeps for the next build: counted, removed on request, and nothing else touched."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402

from mod_editor.core import mod_build, studio_storage as st  # noqa: E402
from mod_editor.gui import disk_space_qt as ds  # noqa: E402

OPEN, OTHER = "a" * 64, "b" * 64
MB = 1000 * 1000


def put(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as stream:
        stream.truncate(size)


class Base(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name).resolve() / "cache"
        self.discs = self.root.parent / "discs"
        put(self.root / OPEN / "extracted" / "0", 300 * MB)
        put(self.root / OTHER / "extracted" / "0", 200 * MB)
        put(self.root / ".aaaaaaaaaaaa.indexing-x1_y2z3w" / "0", 100 * MB)
        put(self.root / "late-steps" / "kits" / "one.bin", 40 * MB)
        put(self.root / "project-stage" / "two.bin", 10 * MB)
        put(self.root / "my own folder" / "note.txt", 5 * MB)
        put(self.root / "metadata" / "x.json", 1 * MB)
        put(self.discs / "mine.iso", 7 * MB)
        put(self.discs / (mod_build.STAGE_PREFIX + "ab12_x9z") / "stage.iso", 60 * MB)
        put(self.discs / ".2k5-ab12_x9z.part", 20 * MB)
        put(self.discs / ".studio-build-notes.txt", 1)

    def rest(self) -> set[str]:
        return {path.name for path in self.root.iterdir()} | {path.name for path in self.discs.iterdir()}


class Files(Base):
    def test_only_the_studio_s_own_files_are_counted_and_removed(self):
        self.assertEqual(st.kept_files(self.root).size, 650 * MB)
        kept = st.kept_files(self.root, leave=self.root / OPEN)
        self.assertEqual(kept.size, 350 * MB)
        self.assertEqual(st.remove(kept), 0)
        self.assertEqual(self.rest(), {OPEN, "my own folder", "metadata", "mine.iso", mod_build.STAGE_PREFIX + "ab12_x9z",
                                       ".2k5-ab12_x9z.part", ".studio-build-notes.txt"})

    def test_what_a_cut_off_build_left_beside_the_disc(self):
        left = st.cut_off_builds([self.discs, self.discs, self.root / "missing"])
        self.assertEqual((len(left.paths), left.size), (2, 80 * MB))
        self.assertEqual(st.remove(left), 0)
        self.assertTrue((self.discs / "mine.iso").exists() and (self.discs / ".studio-build-notes.txt").exists())

    def test_a_link_is_neither_counted_nor_followed(self):
        try:
            (self.root / ("c" * 64)).symlink_to(self.discs, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this system does not allow links here")
        self.assertEqual(st.kept_files(self.root).size, 650 * MB)
        st.remove(st.kept_files(self.root))
        self.assertTrue((self.discs / "mine.iso").exists())

    def test_a_half_removed_disc_is_found_again(self):
        with mock.patch.object(st.platform_compat, "remove_private_tree"):        # cut off right after the new name
            self.assertEqual(st.remove(st.Kept((self.root / OTHER,), 0)), 1)
        self.assertFalse((self.root / OTHER).exists())
        self.assertEqual(st.kept_files(self.root).size, 650 * MB)
        self.assertEqual(st.remove(st.kept_files(self.root)), 0)
        self.assertEqual(st.kept_files(self.root).paths, ())

    def test_nothing_there_is_no_error(self):
        self.assertEqual(st.kept_files(self.root / "none"), st.Kept((), 0))


class Box(Base):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, box):
        end = time.monotonic() + 30
        while box.working and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(box.working)

    def box(self, **more):
        box = ds.DiskSpaceBox(root=self.root, open_files=lambda: self.root / OPEN, build_folders=lambda: (self.discs,), **more)
        self.addCleanup(box.deleteLater)
        with mock.patch.object(ds, "another_studio_is_open", return_value=False):
            box.show()
            self.wait(box)
        return box

    def press(self, box, button, answer=QMessageBox.Yes, other=False):
        with mock.patch.object(QMessageBox, "question", return_value=answer) as question, \
                mock.patch.object(QMessageBox, "information") as told, \
                mock.patch.object(ds, "another_studio_is_open", return_value=other):
            button.click()
            self.wait(box)
            return question, told

    def test_size_is_shown_and_removed_after_yes_and_the_open_disc_stays(self):
        box = self.box()
        self.assertIn("350 MB", box.kept_note.text())
        self.assertIn("disc that is open now", box.kept_note.text())
        states = []
        box.removing_changed.connect(states.append)
        self.press(box, box.remove_button, QMessageBox.No)
        self.assertIn(OTHER, self.rest())
        question, _told = self.press(box, box.remove_button)
        self.assertIn("350 MB", question.call_args.args[2])
        self.assertEqual(states, [True, False])
        self.assertNotIn(OTHER, self.rest())
        self.assertIn(OPEN, self.rest())
        self.assertFalse(box.remove_button.isEnabled())

    def test_not_while_the_studio_works_or_another_one_is_open(self):
        busy = self.box(busy=lambda: "Wait for the current build to finish.")
        question, told = self.press(busy, busy.remove_button)
        question.assert_not_called()
        told.assert_called_once()
        box = self.box()
        question, told = self.press(box, box.remove_button, other=True)
        question.assert_not_called()
        told.assert_called_once()
        self.assertIn(OTHER, self.rest())

    def test_a_cut_off_build_is_named_with_its_folder_and_removed_after_yes(self):
        box = self.box()
        self.assertIn("80 MB", box.left_note.text())
        self.assertIn(str(self.discs), box.left_note.text())
        self.press(box, box.left_button)
        self.assertEqual({"mine.iso", ".studio-build-notes.txt"}, {path.name for path in self.discs.iterdir()})
        self.assertTrue(box.left_note.isHidden() and box.left_button.isHidden())
        self.assertIn(OTHER, self.rest())


class AnotherDisc(Base):
    """The one question after a different disc was opened."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def look(self, press: str, opened: str = OPEN, other: bool = False, busy: bool = False) -> list[str]:
        window, asked = QWidget(), []
        self.addCleanup(window.deleteLater)
        offer = ds.OldDiscOffer(window, busy=lambda: busy, root=self.root)

        def answer(box):
            asked.append(box.text())
            next(button for button in box.buttons() if button.text() == press).click()
            return 0
        with mock.patch.object(QMessageBox, "exec_", answer), \
                mock.patch.object(ds, "another_studio_is_open", return_value=other):
            offer.look(opened)
            end = time.monotonic() + 30
            while offer.working and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.005)
        self.assertFalse(offer.working)
        return asked

    def test_remove_takes_only_the_old_disc(self):
        asked = self.look("Remove them")
        self.assertEqual(len(asked), 1)
        self.assertIn("200 MB", asked[0])
        self.assertNotIn(OTHER, self.rest())
        self.assertTrue({OPEN, "late-steps", "project-stage", "my own folder", "mine.iso"} <= self.rest())
        self.assertEqual(self.look("Remove them"), [])

    def test_keep_is_remembered_for_that_disc_only(self):
        self.assertEqual(len(self.look("Keep them")), 1)
        self.assertIn(OTHER, self.rest())
        self.assertEqual(self.look("Remove them"), [])
        put(self.root / ("d" * 64) / "0", 90 * MB)
        self.assertIn("90 MB", self.look("Keep them")[0])

    def test_no_question_while_busy_or_with_a_second_studio_and_it_comes_later(self):
        self.assertEqual(self.look("Remove them", busy=True) + self.look("Remove them", other=True), [])
        self.assertEqual(len(self.look("Keep them")), 1)


class OnTheBuildPage(unittest.TestCase):
    def test_closed_at_first_and_a_removal_holds_the_build(self):
        app = QApplication.instance() or QApplication([])
        from mod_editor.gui.build_panel_qt import BuildPanel
        with mock.patch.object(st, "kept_files", side_effect=AssertionError("counted before it was opened")):
            panel = BuildPanel(None, available={})
            self.addCleanup(panel.deleteLater)
            panel.show()
            app.processEvents()
            self.assertFalse(panel.disk_space_details.is_expanded())
        panel.disk_space_box.removing = True
        self.assertIn("kept files", panel.blocker())

    def test_the_page_ends_after_its_last_option(self):
        from PyQt5.QtWidgets import QScrollArea
        from mod_editor.gui.build_panel_qt import BuildPanel
        app = QApplication.instance() or QApplication([])
        area, panel = QScrollArea(), BuildPanel(None, available={})
        self.addCleanup(area.deleteLater)
        area.setWidgetResizable(True)
        area.setWidget(panel)
        area.resize(1020, 600)
        area.show()
        for _ in range(20):
            app.processEvents()
        self.assertLessEqual(panel.height(), panel.heightForWidth(panel.width()) + 40)
        # a qualifier with room beside it is one line
        for badge in panel._badges.values():
            if badge.text() and not badge.isHidden() and badge.sizeHint().width() < 700:
                self.assertLess(badge.height(), 2 * badge.fontMetrics().height(), badge.text())


if __name__ == "__main__":
    unittest.main()
