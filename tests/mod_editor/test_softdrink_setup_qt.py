"""The first page: one button installs SOFTDRINK 2K28, Customize opens everything else.

The release page is a small server on 127.0.0.1 with made-up files; the installer, the exporter and the pages are the real ones.
"""
from __future__ import annotations

from html import escape
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(Path(__file__).parent)]

from PyQt5.QtWidgets import QApplication, QFileDialog, QScrollArea  # noqa: E402

from mod_editor.core import modpack, softdrink_pack as sp  # noqa: E402
from mod_editor.gui import home_qt, softdrink_setup_qt as setup_qt  # noqa: E402
from test_b81_player_pack_split import SplitFixture  # noqa: E402
from test_softdrink_pack import REPAIR_DISC as REPAIR, V010_DISC, V010_LITE_DISC, FakeRelease, pack_making  # noqa: E402

APP = QApplication.instance() or QApplication([])


def wait(done, seconds=60):
    until = time.monotonic() + seconds
    while not done() and time.monotonic() < until:
        APP.processEvents()
        time.sleep(.005)
    APP.processEvents()
    assert done(), "timed out"


class SetupCase(SplitFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.release = FakeRelease()
        self.addCleanup(self.release.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.downloads = Path(folder.name) / "Downloads"
        self.downloads.mkdir()
        self.base = self.pack.parent / "base.iso"
        self.page = home_qt.HomePage()
        self.setup = setup_qt.SoftdrinkSetup(self.page, folder=self.downloads, find=self.release.find)
        # the fixture's packs all make built.iso: it stands for the four v0.10.1 records here
        made = modpack.load(self.player).manifest.raw["result"]["sha256"]
        current = mock.patch.object(sp, "current_disc_sums", return_value={key: made for key in sp.CURRENT_DISC_NAMES})
        current.start()
        self.addCleanup(current.stop)
        self.addCleanup(APP.processEvents)
        self.addCleanup(self.page.deleteLater)
        # the made-up base image is no NFL 2K5 disc; what the check of a chosen file says is tested with the Share page
        problem = mock.patch.object(setup_qt.SharePanel, "game_file_problem", return_value=None)
        problem.start()
        self.addCleanup(problem.stop)

    def publish(self, body=None):
        self.release.add(sp.RELEASE, sp.EDITIONS[sp.FULL].file_name, body or self.player.read_bytes())

    def begin(self):
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.base), "")):
            self.page.install_button.click()

    def face(self):
        return next(name for name in ("start", "choose", "working", "ready")
                    if self.page.faces.currentWidget() is getattr(self.page, name + "_face"))


class Install(SetupCase):
    def test_nothing_is_asked_of_the_network_before_the_button(self):
        self.publish()
        APP.processEvents()
        self.assertEqual(self.face(), "start")
        self.assertEqual(self.release.requests, [])

    def test_one_button_to_a_finished_disc(self):
        self.publish()
        before = self.base.read_bytes()
        self.begin()
        self.assertEqual(self.face(), "choose")
        wait(lambda: self.setup.release)
        self.assertEqual(self.release.downloads(), [], "the size is shown before anything is downloaded")
        self.assertIn(sp.REPOSITORY, self.page.download_value.text())
        self.assertIn(escape(str(self.downloads)), self.page.download_value.text())
        done = []
        self.setup.disc_ready.connect(done.append)
        self.page.start_button.click()
        self.assertEqual(self.face(), "working")
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        disc = Path(done[0]["target"]["path"])
        self.assertEqual(disc.parent, self.base.parent)
        self.assertEqual(disc.read_bytes(), (self.pack.parent / "built.iso").read_bytes())
        self.assertEqual(self.base.read_bytes(), before)
        self.assertIn(disc.name, self.page.ready_path.text())
        self.assertEqual([label.text() for label in self.page.setting_values],
                         [value for _name, value, _where in sp.XEMU_SETTINGS[sp.FULL]])
        # a second install uses the file that is there, and does not replace the first disc
        self.release.requests.clear()
        self.page.again_button.click()
        self.assertEqual(self.page.start_button.text(), "Install")
        self.assertNotEqual(Path(self.setup.target), disc)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready")
        self.assertEqual(self.release.downloads(), [])

    def test_a_worker_that_starts_at_once_finds_its_cancel_flag(self):
        # on a busy computer the worker ran before start() returned and the install failed
        self.publish()
        self.begin()
        wait(lambda: self.setup.release)
        with mock.patch.object(self.setup._pool, "start", side_effect=lambda task: task.run()):
            self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())

    def test_lite_is_grayed_out_until_it_is_published(self):
        self.publish()
        self.release.add("v0.9", "SOFTDRINK-2K28-v0.9-64MB.2k5patch")
        self.begin()
        wait(lambda: self.setup.release)
        self.assertFalse(self.page.edition_buttons[sp.LITE].isEnabled())
        self.assertIn("Not available yet", self.page.edition_notes[sp.LITE].text())
        self.assertTrue(self.page.edition_buttons[sp.FULL].isEnabled())

    def test_an_unpublished_release_says_so(self):
        self.begin()
        wait(lambda: self.setup.release)
        self.assertFalse(self.page.start_button.isEnabled())
        self.assertIn("not on the release page yet", self.page.choose_problem.text())

    def test_no_connection_is_said_on_the_page(self):
        def offline(**_options):
            raise sp.PackError("No connection to GitHub. Check your internet connection.")
        self.setup._find = offline
        self.begin()
        wait(lambda: not self.setup._asking)
        self.assertIn("No connection", self.page.choose_problem.text())

    def test_without_a_connection_an_older_pack_is_not_offered(self):
        """hf811 (Astra review of the pack floor, note 3): the page's "Already downloaded" follows the install's own floor. With
        only the v0.10 pack in the folder it offers nothing and shows the lookup error; since the delta fixes a file is judged by
        what is inside it, so bytes under the v0.10.1 name that are no pack of this release are not offered either (a real
        v0.10.1 pack is: test_the_variant_counts_in_already_downloaded)."""
        self.assertNotEqual(sp.PACK_RELEASE, sp.RELEASE, "this case needs PACK_RELEASE to be a repair")

        def offline(**_options):
            raise sp.PackError("No connection to GitHub. Check your internet connection.")
        self.setup._find = offline
        (self.downloads / f"SOFTDRINK-2K28-{sp.RELEASE}.2k5patch").write_bytes(b"an older pack")
        self.begin()
        wait(lambda: not self.setup._asking)
        self.assertIsNone(self.setup._on_disk())
        self.assertIn("No connection", self.page.choose_problem.text())
        (self.downloads / sp.EDITIONS[sp.FULL].file_name).write_bytes(b"no pack")
        self.assertIsNone(self.setup._on_disk())

    def test_a_damaged_download_makes_no_disc_and_can_be_tried_again(self):
        self.publish()
        key = f"{sp.RELEASE}/{sp.EDITIONS[sp.FULL].file_name}"
        good = self.release.files[key]
        self.release.files[key] = good[:-1] + bytes([good[-1] ^ 1])
        self.begin()
        wait(lambda: self.setup.release)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "choose")
        self.assertIn("arrived damaged", self.page.choose_problem.text())
        self.assertFalse(Path(self.setup.target).exists())
        self.release.files[key] = good
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready")

    def test_cancel_comes_back_to_the_questions(self):
        self.publish(self.player.read_bytes())
        self.begin()
        wait(lambda: self.setup.release)
        self.page.start_button.click()
        self.page.cancel_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "choose")
        self.assertIn("Cancelled", self.page.choose_problem.text())
        self.assertFalse(Path(self.setup.target).exists())

    def test_a_file_the_person_has_is_used_without_the_network(self):
        with mock.patch.object(QFileDialog, "getOpenFileName", side_effect=[(str(self.player), ""), (str(self.base), "")]):
            self.page.have_file_button.click()
        self.assertEqual(self.face(), "choose")
        self.assertIn(self.player.name, self.page.download_value.text())
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertEqual(self.release.requests, [])

    def test_too_little_space_stops_before_the_start(self):
        self.publish()
        with mock.patch.object(sp, "free_bytes", return_value=1_000_000_000):
            self.begin()
            wait(lambda: self.setup.release)
            self.assertFalse(self.page.start_button.isEnabled())
            self.assertIn("Not enough free space", self.page.space_value.text())

    def test_a_folder_that_may_not_be_written_is_said_before_the_download(self):
        self.publish()
        words = "The Studio may not write in this folder: X."
        with mock.patch.object(setup_qt.platform_compat, "large_output_problem",
                               side_effect=lambda folder, _size: words if Path(folder) == self.base.parent else ""):
            self.begin()
            wait(lambda: self.setup.release)
            # beside the game file is impossible, so the suggestion is a folder of the person's own
            self.assertEqual(Path(self.setup.target).parent, self.downloads)
            self.assertTrue(self.page.start_button.isEnabled())
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.base.parent / "x.iso"), "")):
                self.page.change_target_button.click()
            self.assertFalse(self.page.start_button.isEnabled())
            self.assertIn(words, self.page.space_value.text())
            self.assertIn("Change…", self.page.space_value.text())
        self.assertEqual(self.release.downloads(), [])

    def test_a_drive_that_turned_read_only_stops_before_the_download(self):
        self.publish()
        self.begin()
        wait(lambda: self.setup.release)
        with mock.patch.object(setup_qt.platform_compat, "output_folder_problem", return_value="may not write"):
            self.page.start_button.click()
        self.assertFalse(self.setup.busy)
        self.assertIn("may not write", self.page.choose_problem.text())
        self.assertEqual(self.release.downloads(), [])

    def test_a_file_in_use_is_said_before_the_download(self):
        self.publish()
        self.begin()
        wait(lambda: self.setup.release)
        old = self.downloads / "old.iso"
        old.write_bytes(b"old")
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(old), "")):
            self.page.change_target_button.click()
        with mock.patch("mod_editor.core.image_use.replace_problem", return_value="old.iso is open in xemu."), \
                mock.patch.object(self.setup, "_confirm", return_value=True):
            self.page.start_button.click()
        self.assertFalse(self.setup.busy)
        self.assertIn("open in xemu", self.page.choose_problem.text())
        self.assertEqual(self.release.downloads(), [])
        self.assertEqual(old.read_bytes(), b"old")

    def test_a_disc_kept_under_another_name_is_shown(self):
        self.setup._installed({"target": {"path": str(self.root / "a (finished).iso")}, "wanted_path": str(self.root / "a.iso")})
        shown = self.page.ready_path.text()
        self.assertIn("a.iso was not replaced", shown)
        self.assertIn("a (finished).iso", shown)

    def test_the_new_disc_can_not_be_the_game_file(self):
        self.publish()
        self.begin()
        wait(lambda: self.setup.release)
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.base), "")):
            self.page.change_target_button.click()
        self.page.start_button.click()
        self.assertFalse(self.setup.busy)
        self.assertIn("its own file name", self.page.choose_problem.text())



def player_with(case, name, **overrides):
    """The fixture's player pack made again with other options in its recipe (console_memory=64 for LITE,
    keep_washington_redskins=True for the Redskins): a real pack the installer applies."""
    from mod_editor.core import modpack_files as files
    folder = case.pack.parent
    out = folder / name
    files.export(folder / "base.iso", folder / "built.iso", out, name="SOFTDRINK 2K28", source_assets=case.kept,
                 recipe={**case.recipe, "overrides": {**(case.recipe.get("overrides") or {}), **overrides}},
                 require_retail=False)
    return out


class LocalPackAgrees(SetupCase):
    """hf811 (Astra delta review, findings 1 and 2): what the page says is already downloaded is what the install takes; a
    renamed older pack is never offered, and an edition the list lacks is offered when its correct file is here."""
    OLD_LITE = f"SOFTDRINK-2K28-{sp.RELEASE}-LITE-64MB.2k5patch"
    LITE_NAME = sp.EDITIONS[sp.LITE].file_name

    def list_only_the_old_lite(self):
        self.publish()
        self.release.add(sp.RELEASE, self.OLD_LITE, pack_making(V010_LITE_DISC, memory=64))

    def test_lite_missing_from_the_list_installs_from_the_correct_local_file(self):
        self.list_only_the_old_lite()
        (self.downloads / self.LITE_NAME).write_bytes(player_with(self, "lite.2k5patch", console_memory=64).read_bytes())
        self.setup.edition = sp.LITE            # chosen while the list was still being read
        self.begin()
        wait(lambda: self.setup.release)
        self.assertFalse(self.setup.release.available(sp.LITE))
        self.assertTrue(self.page.edition_buttons[sp.LITE].isEnabled())
        self.assertIn("Already downloaded", self.page.edition_notes[sp.LITE].text())
        self.assertIn(f"Already downloaded: {self.LITE_NAME}", self.page.download_value.text())
        self.assertEqual(self.page.start_button.text(), "Install")
        self.assertTrue(self.page.start_button.isEnabled())
        done = []
        self.setup.disc_ready.connect(done.append)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertEqual(done[0]["pack_path"], str(self.downloads / self.LITE_NAME))
        self.assertEqual(self.release.downloads(), [])

    def test_a_renamed_old_lite_is_not_offered(self):
        self.list_only_the_old_lite()
        (self.downloads / self.LITE_NAME).write_bytes(pack_making(V010_LITE_DISC, memory=64))
        self.setup.edition = sp.LITE
        self.begin()
        wait(lambda: self.setup.release)
        self.assertNotIn("Already downloaded", self.page.download_value.text())
        self.assertFalse(self.page.edition_buttons[sp.LITE].isEnabled())
        self.assertIn("Not available yet", self.page.edition_notes[sp.LITE].text())
        self.assertFalse(self.page.start_button.isEnabled())
        self.assertIn("not on the release page yet", self.page.choose_problem.text())

    def test_offline_a_renamed_old_full_is_not_offered(self):
        def offline(**_options):
            raise sp.PackError("No connection to GitHub. Check your internet connection.")
        self.setup._find = offline
        (self.downloads / sp.EDITIONS[sp.FULL].file_name).write_bytes(pack_making(V010_DISC))
        self.begin()
        wait(lambda: not self.setup._asking)
        self.assertIsNone(self.setup._on_disk())
        self.assertNotIn("Already downloaded", self.page.download_value.text())
        self.assertEqual(self.page.start_button.text(), "Download and install")



class RedskinsBox(SetupCase):
    """hf811 (12/31): with Keep Washington Redskins ticked, the main button makes the Redskins disc. The box under the editions picks the Redskins pack of the edition; off, nothing changes."""
    FULL_R = sp.file_of(sp.FULL_REDSKINS).file_name
    LITE_R = sp.file_of(sp.LITE_REDSKINS).file_name

    def setUp(self):
        super().setUp()
        self.redskins_player = player_with(self, "redskins-pack.2k5patch", keep_washington_redskins=True)

    def publish_all(self):
        self.publish()                                          # the normal Full, as the other tests
        self.release.add(sp.RELEASE, self.FULL_R, self.redskins_player.read_bytes())
        self.release.add(sp.RELEASE, sp.EDITIONS[sp.LITE].file_name, pack_making(REPAIR, b"normal lite", memory=64))
        self.release.add(sp.RELEASE, self.LITE_R, pack_making(REPAIR, b"redskins lite", redskins=True, memory=64))

    def test_the_box_is_off_and_sits_under_the_editions(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        box = self.page.redskins_box
        self.assertFalse(box.isChecked())
        self.assertTrue(box.isEnabled())
        self.assertIs(box.parentWidget(), self.page.edition_buttons[sp.LITE].parentWidget())
        self.assertIn("Redskins name and logo", self.page.redskins_help.text())
        self.assertEqual(self.setup._asset().name, sp.EDITIONS[sp.FULL].file_name)       # off: the normal pack, as before
        self.assertNotIn("Redskins", self.page.download_value.text())

    def test_the_box_picks_the_redskins_pack_of_each_edition(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        self.page.redskins_box.setChecked(True)
        self.assertEqual(self.setup._asset().name, self.FULL_R)
        self.page.edition_buttons[sp.LITE].setChecked(True)
        self.assertEqual(self.setup._asset().name, self.LITE_R)
        self.assertIn("original game", self.page.redskins_help.text())
        self.page.redskins_box.setChecked(False)
        self.assertEqual(self.setup._asset().name, sp.EDITIONS[sp.LITE].file_name)
        self.page.edition_buttons[sp.FULL].setChecked(True)
        self.assertEqual(self.setup._asset().name, sp.EDITIONS[sp.FULL].file_name)

    def test_the_main_button_makes_the_redskins_and_the_page_says_so(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        self.page.redskins_box.setChecked(True)
        done = []
        self.setup.disc_ready.connect(done.append)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertEqual(Path(done[0]["pack_path"]).name, self.FULL_R)
        self.assertTrue(done[0]["pack_redskins"])
        self.assertIn("With the Washington Redskins", self.page.ready_path.text())
        self.assertIn(f"Made from {self.FULL_R}: SOFTDRINK 2K28 Full with the Washington Redskins.",
                      self.page.ready_details_text.text())
        self.assertEqual([row[0] for row in self.release.downloads()], [f"/dl/{sp.RELEASE}/{self.FULL_R}"])

    def test_unticked_the_main_button_makes_the_normal_disc(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        done = []
        self.setup.disc_ready.connect(done.append)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertEqual(Path(done[0]["pack_path"]).name, sp.EDITIONS[sp.FULL].file_name)
        self.assertFalse(done[0]["pack_redskins"])
        self.assertNotIn("Redskins", self.page.ready_path.text())
        self.assertIn("with today's Washington Commanders", self.page.ready_details_text.text())

    def test_the_variant_counts_in_already_downloaded(self):
        self.publish_all()
        (self.downloads / sp.EDITIONS[sp.FULL].file_name).write_bytes(self.player.read_bytes())
        self.begin()
        wait(lambda: self.setup.release)
        self.assertIn("Already downloaded", self.page.download_value.text())
        self.page.redskins_box.setChecked(True)
        self.assertNotIn("Already downloaded", self.page.download_value.text())       # the normal file is not the Redskins one
        self.assertEqual(self.page.start_button.text(), "Download and install")
        (self.downloads / self.FULL_R).write_bytes(self.redskins_player.read_bytes())
        self.setup._refresh()
        self.assertIn(f"Already downloaded: {self.FULL_R}", self.page.download_value.text())
        self.page.redskins_box.setChecked(False)
        self.assertIn(f"Already downloaded: {sp.EDITIONS[sp.FULL].file_name}", self.page.download_value.text())

    def test_a_normal_pack_saved_under_the_redskins_name_is_not_offered(self):
        def offline(**_options):          # no list, so no size to compare: only the manifest tells the variant
            raise sp.PackError("No connection to GitHub. Check your internet connection.")
        self.setup._find = offline
        (self.downloads / self.FULL_R).write_bytes(self.player.read_bytes())
        (self.downloads / sp.EDITIONS[sp.FULL].file_name).write_bytes(self.redskins_player.read_bytes())
        self.begin()
        wait(lambda: not self.setup._asking)
        self.page.redskins_box.setChecked(True)
        self.assertNotIn("Already downloaded", self.page.download_value.text())
        self.page.redskins_box.setChecked(False)
        self.assertNotIn("Already downloaded", self.page.download_value.text())
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertIn("No connection", self.page.choose_problem.text())         # the lookup's own error, no disc

    def test_the_install_refuses_a_file_of_the_other_variant_whatever_hands_it_over(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        self.page.redskins_box.setChecked(True)
        with mock.patch.object(setup_qt.sp, "obtain", return_value=(self.player, True)):
            self.page.start_button.click()
            wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "choose")
        self.assertIn("is not SOFTDRINK 2K28 Full with the Washington Redskins", self.page.choose_problem.text())
        self.assertFalse(Path(self.setup.target).exists())

    def test_a_copy_of_the_listed_size_asks_no_room_for_a_download(self):
        """Astra (third review): without the records the copy is not offered as downloaded, but it is checked against the
        release page before any download, so the page does not ask room for one."""
        self.publish_all()
        (self.downloads / sp.EDITIONS[sp.FULL].file_name).write_bytes(self.player.read_bytes())
        with mock.patch.object(setup_qt.sp, "current_disc_sums", return_value={}), \
                mock.patch.object(sp, "free_bytes", return_value=self.setup._disc_bytes() + 300_000_000):
            self.begin()
            wait(lambda: self.setup.release)
            self.assertIsNone(self.setup._on_disk())
            self.assertEqual(self.setup._download_bytes(), 0)
            self.assertTrue(self.page.start_button.isEnabled(), self.page.space_value.text())
            done = []
            self.setup.disc_ready.connect(done.append)
            self.page.start_button.click()
            wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertEqual(self.release.downloads(), [])          # the copy was the published file

    def test_the_install_refuses_a_pack_whose_disc_is_an_older_release(self):
        self.publish()
        self.begin()
        wait(lambda: self.setup.release)
        made = modpack.load(self.player).manifest.raw["result"]["sha256"]
        with mock.patch.object(setup_qt.sp, "obtain", return_value=(self.player, True)), \
                mock.patch.object(setup_qt.sp, "older_disc_sums", return_value={made: "SOFTDRINK 2K28 v0.10"}):
            self.page.start_button.click()
            wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "choose")
        self.assertIn("makes the disc of SOFTDRINK 2K28 v0.10", self.page.choose_problem.text())

    def test_while_busy_the_box_and_the_editions_can_not_change(self):
        self.publish_all()
        self.begin()
        wait(lambda: self.setup.release)
        self.setup.busy = True
        self.setup.busy_changed.emit(True)              # as when the editable files download for Customize
        self.assertFalse(self.page.redskins_box.isEnabled())
        self.assertFalse(self.page.edition_buttons[sp.LITE].isEnabled())
        self.assertFalse(self.page.start_button.isEnabled())
        self.page.redskins_box.setChecked(True)         # what a click could still do: it is put back
        self.assertFalse(self.page.redskins_box.isChecked())
        self.assertFalse(self.setup.redskins)
        self.setup._refresh()                           # Astra: a refresh while busy (another output folder) keeps the lock
        self.assertFalse(self.page.edition_buttons[sp.LITE].isEnabled())
        self.assertFalse(self.page.start_button.isEnabled())
        self.page.edition_buttons[sp.LITE].setChecked(True)     # what a click could still do: it is put back
        self.assertTrue(self.page.edition_buttons[sp.FULL].isChecked())
        self.assertEqual(self.setup.edition, sp.FULL)
        self.setup.busy = False
        self.setup.busy_changed.emit(False)
        self.assertTrue(self.page.redskins_box.isEnabled())
        self.assertTrue(self.page.start_button.isEnabled())

    def test_the_not_listed_warning_goes_when_the_other_choice_is_listed(self):
        self.publish()                                  # the normal Full only
        self.begin()
        wait(lambda: self.setup.release)
        self.page.redskins_box.setChecked(True)
        self.assertIn("with the Washington Redskins is not on the release page yet", self.page.choose_problem.text())
        self.assertFalse(self.page.start_button.isEnabled())
        self.page.redskins_box.setChecked(False)
        self.assertFalse(self.page.choose_problem.isVisible() and self.page.choose_problem.text())
        self.assertTrue(self.page.start_button.isEnabled())

    def test_a_redskins_pack_chosen_by_hand_sets_the_box_and_is_named(self):
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               side_effect=[(str(self.redskins_player), ""), (str(self.base), "")]):
            self.page.have_file_button.click()
        self.assertTrue(self.page.redskins_box.isChecked())
        self.assertFalse(self.page.redskins_box.isEnabled())
        done = []
        self.setup.disc_ready.connect(done.append)
        self.page.start_button.click()
        wait(lambda: not self.setup.busy)
        self.assertEqual(self.face(), "ready", self.page.choose_problem.text())
        self.assertTrue(done[0]["pack_redskins"])
        self.assertIn("With the Washington Redskins", self.page.ready_path.text())
        self.assertEqual(self.release.requests, [])
        self.page.again_button.click()                  # the next install starts from the person's own choice again
        self.assertFalse(self.page.redskins_box.isChecked())
        self.assertTrue(self.page.redskins_box.isEnabled())
        self.assertFalse(self.setup.redskins)


class WrongGameFile(unittest.TestCase):
    """Said when the file is chosen: a disc SOFTDRINK 2K28 can't be made from was refused after the 2 GB download (beta 81)."""

    def words(self, kind, files=None, original=True):
        from mod_editor.core import nfl2k5_disc_identity as identity
        files = {name: {"retail_size_ok": True} for name, _offset, _size in identity.RETAIL_LAYOUT} if files is None else files
        found = identity.DiscIdentity(kind=kind, headline="h", detail="d", image_size=1, partition_base=0, files=files)
        from mod_editor.core import sources
        facts = sources._DiscFacts(size=10, needed=10, listed=True)      # a whole disc; what the file list says: test_hf812_refused_disc
        with mock.patch.object(identity, "identify", return_value=found), mock.patch.object(sources, "_disc_facts", return_value=facts):
            problem = setup_qt.SharePanel.game_file_problem(__file__, original=original)
        return problem and problem[0]

    def test_every_kind(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        for kind in (identity.KIND_RETAIL_XISO, identity.KIND_RETAIL_RAW, identity.KIND_REPACK):
            self.assertIsNone(self.words(kind))
        self.assertIn("already made with the 2K5 Mod Studio", self.words(identity.KIND_STUDIO_BUILT))
        self.assertIn("another mod or roster", self.words(identity.KIND_MODIFIED))
        self.assertIn("another game", self.words(identity.KIND_UNKNOWN, files={}))
        whole = {name: {"retail_size_ok": True} for name, _offset, _size in identity.RETAIL_LAYOUT}
        whole.pop("dashupdate.xbe")
        self.assertIn("not the whole disc. Missing, or not in the original size: dashupdate.xbe.", self.words(identity.KIND_REPACK, files=whole))
        self.assertIsNone(self.words(identity.KIND_MODIFIED, original=False), "the other pages keep their own check")


class Customize(SetupCase):
    def load(self, **options):
        got, failed = [], []
        self.setup.customization_ready.connect(got.append)
        self.setup.customization_failed.connect(failed.append)
        self.setup.start_customize(**options)
        wait(lambda: not self.setup.busy)
        self.setup.customization_ready.disconnect()
        self.setup.customization_failed.disconnect()
        return got, failed

    def test_the_editable_files_are_fetched_and_opened(self):
        self.release.add(sp.RELEASE, sp.SOURCES_FILE.file_name, self.bundle.read_bytes())
        got, failed = self.load()
        self.assertEqual(failed, [])
        project = Path(got[0]["project"])
        self.assertTrue(project.is_file())
        self.assertTrue(Path(got[0]["overrides"]["official_marks_pack"]).is_dir())
        self.assertIn(self.downloads, project.parents)
        # again: no new download; after a change by the person a fresh folder, his stays
        self.release.requests.clear()
        again, _failed = self.load()
        self.assertEqual(again[0]["project"], got[0]["project"])
        self.assertEqual(self.release.downloads(), [])
        project.write_text(project.read_text() + "\n")
        third, failed = self.load()
        self.assertEqual(failed, [])
        self.assertNotEqual(Path(third[0]["project"]).parent, project.parent)
        self.assertTrue(project.read_text().endswith("\n\n") or project.is_file())

    def test_v010s_editable_files_under_the_new_name_are_never_taken_by_themselves(self):
        """Astra (fourth review): offline, a renamed copy of v0.10's editable files; Customize refuses it, a hand choice not."""
        import hashlib as _h
        (self.downloads / sp.SOURCES_FILE.file_name).write_bytes(self.bundle.read_bytes())
        made = _h.sha256(self.bundle.read_bytes()).hexdigest()

        def offline(**_options):
            raise sp.PackError("No connection to GitHub.")
        self.setup._find = offline
        with mock.patch.dict(sp.OLDER_SOURCES, {made: "v0.10"}):
            got, failed = self.load()
            self.assertEqual(got, [])
            self.assertIn("holds the editable files of SOFTDRINK 2K28 v0.10, not of v0.10.1", failed[0])
            got, failed = self.load(own=self.downloads / sp.SOURCES_FILE.file_name)       # chosen by hand: as it is
            self.assertEqual(failed, [])
            self.assertTrue(got)

    def test_the_same_recipe_as_the_share_page(self):
        from mod_editor.core import modpack_sources
        self.release.add(sp.RELEASE, sp.SOURCES_FILE.file_name, self.bundle.read_bytes())
        got, _failed = self.load()
        folder = Path(got[0]["project"]).parent
        wanted = modpack.load(self.player).manifest.recipe["sources_bundle"]
        share = modpack_sources.materialize(modpack_sources.extract_bundle(self.bundle, folder, wanted, resume=True), folder,
                                            resume=True, console_target=128)
        self.assertEqual(got[0], share)

    def test_a_missing_file_says_so(self):
        self.publish()
        got, failed = self.load()
        self.assertEqual(got, [])
        self.assertIn("not available yet", failed[0])


class Words(unittest.TestCase):
    def test_progress_has_megabytes_and_time_left(self):
        pace = setup_qt.Pace()
        self.assertEqual(pace.words("Downloading", 400_000_000, 1_900_000_000, 0), "400 MB of 1,900 MB")
        self.assertEqual(pace.words("Downloading", 700_000_000, 1_900_000_000, 60), "700 MB of 1,900 MB, about 4 minutes left")
        self.assertEqual(pace.words("Verifying installed files", 50, 100, 61), "Verifying installed files: 50%")

    def unpack(self, pace, done, now):
        """One call as modpack_files.extract_assets makes it: every file has a name of its own."""
        return pace.words(f"Extracting or verifying assets/files/{done:064x}.png", done, 1000, now)

    def test_unpacking_is_one_step_with_one_clock_and_no_file_names(self):
        pace = setup_qt.Pace()
        self.assertEqual(pace.words("Unpacking", 0, 0, 0), "Unpacking…")
        lines = [self.unpack(pace, 5 * second, second) for second in range(1, 101)]
        self.assertEqual(lines[4], "Unpacking: 2%")
        self.assertEqual(lines[39], "Unpacking: 20%, about 3 minutes left")
        self.assertEqual(lines[99], "Unpacking: 50%, about 2 minutes left")
        self.assertFalse([line for line in lines if "assets" in line or len(line) > 60])

    def test_unpacking_names_no_time_while_the_pace_changes(self):
        """Files that are there already are only checked, which is fast; the time would be far too short."""
        pace = setup_qt.Pace()
        for second in range(0, 11):
            self.unpack(pace, 50 * second, second)
        self.assertEqual([self.unpack(pace, 500 + second, 10 + second) for second in range(1, 21)][-1], "Unpacking: 52%")

    def test_checking_has_one_word(self):
        pace = setup_qt.Pace()
        self.assertEqual(pace.words("Checking the download", 43, 100, 0), "Checking: 43%")
        self.assertEqual(pace.words("Hashing", 10, 100, 1), "Checking: 10%")
        self.assertEqual(pace.words("Verifying recipe.json", 100, 100, 2), "Checking: 100%")


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.gui.studio_qt import StudioMainWindow
        cls.window = StudioMainWindow(offer_recovery=False)
        cls.window.resize(1280, 720)
        cls.window.show()
        APP.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.window._allow_close = True
        cls.window.close()
        cls.window.deleteLater()
        APP.processEvents()

    def test_the_first_page_has_one_thing_to_do_and_a_way_to_every_page(self):
        window = self.window
        window._show_all_pages(False)
        window.navigation.setCurrentRow(0)
        APP.processEvents()
        self.assertTrue(window.home_page.install_button.isVisible())
        self.assertFalse(window._header.isVisible())
        self.assertFalse(window._footer.isVisible())
        self.assertTrue(all(window.navigation.isRowHidden(row) for row in range(1, window.navigation.count())))
        window.home_page.customize_button.click()
        APP.processEvents()
        self.assertFalse(any(window.navigation.isRowHidden(row) for row in range(window.navigation.count())))
        self.assertEqual(window._navigation_key(window.navigation.currentRow()), "build_share")
        self.assertTrue(window._header.isVisible())

    def test_the_picture_is_16_by_9_and_leaves_no_sideways_scroll(self):
        window = self.window
        window.navigation.setCurrentRow(0)
        for width, height in ((1280, 720), (1920, 1080), (1040, 600)):
            window.resize(width, height)
            for _ in range(5):
                APP.processEvents()
            picture = window.home_page.picture
            if picture.isVisible():
                self.assertAlmostEqual(picture.width() / picture.height(), 16 / 9, delta=.02)
            host = window.pages.widget(0)
            if isinstance(host, QScrollArea):
                self.assertEqual(host.horizontalScrollBar().maximum(), 0, (width, height))
        self.assertLess(home_qt.PICTURE.stat().st_size, 1_000_000)         # full colour: 256 colours looked coarse
        window.resize(1280, 720)

    def test_the_ready_page_offers_play_or_the_way_to_it(self):
        window, page = self.window, self.window.home_page
        window.navigation.setCurrentRow(0)
        page.set_ready("/games/SOFTDRINK 2K28.iso")
        page.set_can_play(False)
        self.assertTrue(page.setup_xemu_button.isVisible() and page.folder_button.isVisible())
        self.assertFalse(page.play_button.isVisible())
        with mock.patch.object(type(window.facade), "can_launch_xemu", new=True), \
             mock.patch.object(window, "_configure_xemu") as asked:
            page.setup_xemu_button.click()
        asked.assert_called_once()
        self.assertTrue(page.play_button.isVisible())
        self.assertFalse(page.setup_xemu_button.isVisible())
        self.assertIn("checks the memory and the BIOS", page.settings_note.text())
        page.show_face("start")

    def test_the_questions_open_inside_the_studio(self):
        window = self.window
        with mock.patch("mod_editor.gui.studio_qt._show_help_document") as shown, \
             mock.patch("mod_editor.gui.home_qt.QDesktopServices.openUrl") as browser:
            window.home_page.help_note.linkActivated.emit("faq")
            window.home_page.help_note.linkActivated.emit("https://github.com/cruuz/2k-football-mod-tools/issues")
        shown.assert_called_once()
        browser.assert_called_once()

    def test_build_starts_from_softdrink_first(self):
        window = self.window
        window.open_workspace("build_share")
        panel = window._build_panel
        buttons = [panel.softdrink_start_button, panel.preset_basic_button, panel.preset_advanced_button,
                   panel.preset_experimental_button]
        tops = [button.mapTo(panel, button.rect().topLeft()).y() for button in buttons]
        self.assertEqual(tops, sorted(tops))
        self.assertIn("SOFTDRINK 2K28 (recommended)", buttons[0].text())
        with mock.patch.object(window.softdrink_setup, "busy", True):   # a click arrives; the running job is not disturbed
            buttons[0].click()

    def test_an_option_another_one_needs_says_so(self):
        window = self.window
        window.open_workspace("build_share")
        panel = window._build_panel
        for box, key in ((panel.scorebug_runtime_check, "scorebug"), (panel.depth_chart_rows_check, "depth_roles")):
            before = box.isChecked()
            box.setChecked(True)
            panel._refresh()
            self.assertIn("Uncheck that one first", panel._helpers[key].text())
            box.setChecked(False)
            panel._refresh()
            self.assertNotIn("Uncheck that one first", panel._helpers[key].text())
            box.setChecked(before)

    def test_install_and_share_uses_the_same_installer(self):
        window = self.window
        window.open_workspace("build_share")
        with mock.patch.object(window.softdrink_setup, "begin") as begin:
            window._share_panel.install_softdrink_button.click()
        begin.assert_called_once()
        self.assertEqual(window.navigation.currentRow(), 0)


if __name__ == "__main__":
    unittest.main()
