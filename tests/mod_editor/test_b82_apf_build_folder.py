"""APF Studio: a build never deletes other files of its folder, and a finished build is never thrown away (beta 82)."""

from contextlib import ExitStack
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.apf_studio import build, gui, unfinished_builds
from mod_editor.apf_studio.source import EXPECTED_0A_SHA256
from tests.mod_editor.test_apf_studio_safety import BuildBoundaryTests, _source

Q = gui.QMessageBox


class FolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.game = self.root / "game"
        self.game.mkdir()
        self.tree = BuildBoundaryTests._tiny_game(self.game)

    def build(self, output, *, before_publish=None, **options):
        def verified(*_args, **_kwargs):
            if before_publish:
                before_publish()
            return "9" * 64
        with ExitStack() as stack:
            for target, value in (("EXPECTED_TREE", self.tree),):
                stack.enter_context(patch.object(build, target, value))
            for target, value in (("disc_book_identity_report", {}), ("sha256_file", EXPECTED_0A_SHA256)):
                stack.enter_context(patch.object(build, target, return_value=value))
            stack.enter_context(patch.object(build.apf_outer, "parse_archive", return_value=NS(entries=[])))
            stack.enter_context(patch.object(build.ApfBuildService, "_verify_composed", side_effect=verified))
            stack.enter_context(patch.object(build, "_HELD_SECONDS", 0))
            return build.ApfBuildService(_source(self.game)).build((), output, **options)

    def leftovers(self):
        return sorted(path.name for path in self.root.iterdir() if ".building-" in path.name or path.name.endswith("replacing"))

    def test_a_folder_with_other_files_is_never_replaced(self):
        documents = self.root / "Documents"
        (documents / "Photos").mkdir(parents=True)
        (documents / "Photos" / "a.jpg").write_bytes(b"photo")
        with self.assertRaisesRegex(build.BuildError, "Photos"):
            self.build(documents, replace_existing=True)
        self.assertEqual((documents / "Photos" / "a.jpg").read_bytes(), b"photo")
        # the folder that holds the original game itself
        with self.assertRaisesRegex(build.BuildError, "game"):
            self.build(self.root, replace_existing=True)
        self.assertTrue((self.game / "0A").is_file())

    @unittest.skipUnless(hasattr(os, "fork"), "needs a process that can be ended in the middle")
    def test_a_build_killed_in_the_middle_leaves_the_persons_files_alone(self):
        documents = self.root / "Documents"
        (documents / "Photos").mkdir(parents=True)
        (documents / "Photos" / "a.jpg").write_bytes(b"photo")
        (documents / "letter.txt").write_text("mine")
        output = self.choose(documents)[0]
        child = os.fork()
        if not child:
            try:
                self.build(output, before_publish=lambda: os._exit(9))
            finally:
                os._exit(1)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        left = [path.name for path in documents.iterdir() if path.name.startswith(".APF 2K8 modded.building-")]
        self.assertEqual(len(left), 1)
        self.assertFalse(output.exists())
        # The next build takes the same folder, works, and removes what the killed one left.
        self.assertEqual(self.choose(documents)[0], output)
        self.assertTrue(self.build(output).output_0a.is_file())
        self.assertEqual(sorted(path.name for path in documents.iterdir()), ["APF 2K8 modded", "Photos", "letter.txt"])
        self.assertFalse((output / unfinished_builds.MARK).exists())
        self.assertEqual((documents / "Photos" / "a.jpg").read_bytes(), b"photo")
        self.assertEqual((documents / "letter.txt").read_text(), "mine")

    def test_only_a_marked_folder_nobody_works_on_is_removed(self):
        def folder(name, marked=True):
            path = self.root / name
            path.mkdir()
            (path / "0A").write_bytes(b"half a copy")
            if marked:
                held = unfinished_builds.UnfinishedMark(path)
                os.close(held._descriptor)          # as after a kill: the mark stays, nobody holds it
            return path
        gone = folder(".out.building-abc12345")
        books = folder(".apf-team-books-abc12345")
        (books / "0A").unlink()
        (books / "clones").mkdir()
        (books / "clones" / "0A").write_bytes(b"half a copy")
        unmarked = folder(".out.building-old", marked=False)
        mine = folder(".out.building-mine")
        (mine / "holiday.jpg").write_bytes(b"photo")
        other_name = folder("My copy of a build")
        renamed = folder(".out.building-first")
        renamed = renamed.rename(self.root / ".out.building-second")
        running = folder(".out.building-running", marked=False)
        held = unfinished_builds.UnfinishedMark(running)
        self.addCleanup(held.remove)
        self.build(self.root / "out")
        self.assertFalse(gone.exists() or books.exists())
        for path in (unmarked, mine, other_name, renamed, running):
            self.assertEqual((path / "0A").read_bytes(), b"half a copy", path.name)
        self.assertEqual((mine / "holiday.jpg").read_bytes(), b"photo")

    def test_the_folder_set_aside_during_a_replacement_is_only_deleted_when_it_is_a_build(self):
        output = self.root / "out"
        self.build(output)
        aside = self.root / "out.apf-replacing"
        aside.mkdir()
        (aside / "letter.txt").write_text("mine")
        receipt = self.build(output, replace_existing=True)
        self.assertEqual((aside / "letter.txt").read_text(), "mine")
        self.assertEqual((receipt.output_game, receipt.files_left_in), (output, None))
        self.assertEqual([path.name for path in aside.iterdir()], ["letter.txt"])

    def test_an_earlier_build_is_replaced_as_before(self):
        output = self.root / "out"
        self.build(output)
        for name in ("desktop.ini", "Thumbs.db", "book-content-receipt.json", "54540807-charge-abilities-base.patch.toml",
                     "54540807-situations-tu_1_1.patch.toml", "situation-masks.bin", "situation-mask-receipt.json"):
            (output / name).write_text("x")
        receipt = self.build(output, replace_existing=True)
        self.assertEqual((receipt.output_game, receipt.kept_instead_of), (output, None))
        self.assertEqual((output / "desktop.ini").read_text(), "x")
        self.assertFalse((output / "situation-masks.bin").exists())
        self.assertEqual(self.leftovers(), [])

    def test_every_file_a_build_writes_is_known_as_its_own(self):
        output = self.root / "out"
        self.build(output, options=build.ApfBuildOptions(charge_abilities=True))
        self.assertTrue(list(output.glob("*.receipt.json")))
        self.assertEqual(build.files_a_build_would_delete(output), ())
        self.assertEqual(self.build(output, replace_existing=True).output_game, output)

    def test_other_files_that_appear_during_the_build_survive_and_so_does_the_build(self):
        output = self.root / "out"
        self.build(output)
        receipt = self.build(output, replace_existing=True, before_publish=lambda: (output / "notes.txt").write_text("mine"))
        self.assertEqual((output / "notes.txt").read_text(), "mine")
        self.assertEqual((receipt.output_game, receipt.kept_instead_of, receipt.files_left_in), (output, None, None))
        self.assertTrue(receipt.output_0a.is_file() and receipt.manifest.is_file())
        self.assertEqual(self.leftovers(), [])

    # What alpha.111 (and every version before it) wrote into a build folder with all its options on, read from its source,
    # and what other programs and people put beside it.
    ALPHA_111 = (".apf2k8-mod-studio-build.json", "book-content-receipt.json", "book-unlock-receipt.json",
                 "situation-mask-receipt.json", "situation-masks.bin", "54540807-situations-base.patch.toml",
                 "54540807-situations-tu_1_1.patch.toml", "54540807-charge-abilities-base.patch.toml",
                 "54540807-charge-abilities-base.patch.toml.receipt.json", "54540807-charge-abilities-tu_1_1.patch.toml",
                 "54540807-charge-abilities-tu_1_1.patch.toml.receipt.json")
    FOREIGN = ("desktop.ini", "Thumbs.db", ".DS_Store", "my-notes.txt", "xenia.config.toml", "patches/54540807 - mine.patch.toml",
               "content/0000000000000000/54540807/season.sav", "TU_11LK1V7_0000004000000.tu", "$SystemUpdate/other-update",
               "$SystemUpdate/more/readme.txt", "0A.bak")

    def test_a_folder_of_alpha_111_with_everything_beside_it_is_rebuilt_and_loses_nothing(self):
        output = self.root / "out"
        for name in (*self.tree, *self.ALPHA_111):
            (output / name).parent.mkdir(parents=True, exist_ok=True)
            (output / name).write_text("old")
            (output / name).chmod(0o444)
        self.assertEqual(build.files_a_build_would_delete(output), ())
        for name in self.FOREIGN:
            (output / name).parent.mkdir(parents=True, exist_ok=True)
            (output / name).write_text(name)
        self.assertEqual(self.choose(output), (output, []))
        note = gui.ApfStudioMainWindow._kept_files_note(output)
        self.assertIn("my-notes.txt", note)
        self.assertNotIn("situation", note)
        receipt = self.build(output, replace_existing=True)
        self.assertEqual((receipt.output_game, receipt.kept_instead_of, receipt.files_left_in), (output, None, None))
        for name in self.FOREIGN:
            self.assertEqual((output / name).read_text(), name)
        for name in self.tree:
            self.assertEqual((output / name).read_bytes(), (self.game / name).read_bytes())
        self.assertEqual([name for name in self.ALPHA_111[1:] if (output / name).exists()], [])
        self.assertEqual(self.leftovers(), [])

    def test_a_personal_file_that_cannot_move_stays_and_is_named(self):
        output = self.root / "out"
        self.build(output)
        (output / "notes.txt").write_text("mine")
        real = build.platform_compat.publish_no_replace

        def refused(source, target, **rest):
            if Path(source).name == "notes.txt":
                raise PermissionError(13, "in use")
            return real(source, target, **rest)
        with patch.object(build.platform_compat, "publish_no_replace", refused):
            receipt = self.build(output, replace_existing=True)
        self.assertEqual(receipt.output_game, output)
        self.assertEqual([path.name for path in receipt.files_left_in.iterdir()], ["notes.txt"])

    def test_nothing_that_could_not_move_is_deleted_whatever_its_name(self):
        output = self.root / "out"
        self.build(output)
        mine = ("desktop.ini", ".apf-charge-personal.txt", "54540807-situations-custom.patch.toml")
        for name in mine:
            (output / name).write_text("mine")
        with patch.object(build.platform_compat, "publish_no_replace", side_effect=PermissionError(13, "in use")), patch.object(
                build, "_publish_directory_noreplace", os.rename):
            receipt = self.build(output, replace_existing=True)
        self.assertEqual(sorted(path.name for path in receipt.files_left_in.iterdir()), sorted(mine))
        # and when they can move, they are in the new build
        for name in mine:
            (output / name).write_text("mine")
        receipt = self.build(output, replace_existing=True)
        self.assertEqual([(output / name).read_text() for name in mine], ["mine"] * 3)
        self.assertIsNone(receipt.files_left_in)

    @unittest.skipIf(os.name == "nt", "links need rights on Windows")
    def test_a_folder_that_became_a_link_to_the_game_is_not_emptied(self):
        output = self.root / "out"
        self.build(output)
        before = sorted((path.name, path.read_bytes()) for path in self.game.iterdir() if path.is_file())

        def swap():
            if not output.is_symlink():
                output.rename(self.root / "moved away")
                output.symlink_to(self.game, target_is_directory=True)
        receipt = self.build(output, replace_existing=True, before_publish=swap)
        self.assertEqual(sorted((path.name, path.read_bytes()) for path in self.game.iterdir() if path.is_file()), before)
        self.assertEqual(receipt.output_game.name, "out (finished)")

    def test_a_mark_that_can_not_be_deleted_marks_nothing_any_more(self):
        folder = self.root / ".out.building-finished"
        folder.mkdir()
        (folder / "0A").write_bytes(b"a finished build")
        held = unfinished_builds.UnfinishedMark(folder)
        with patch.object(Path, "unlink", side_effect=PermissionError(13, "in use")):
            held.remove()
        self.assertTrue((folder / unfinished_builds.MARK).is_file())
        self.build(self.root / "out")
        self.assertEqual((folder / "0A").read_bytes(), b"a finished build")

    def test_a_folder_another_program_makes_at_the_wrong_moment_is_not_deleted(self):
        output = self.root / "out"
        self.build(output)
        (output / "0A").write_bytes(b"old build")
        real = build._publish_directory_noreplace

        def raced(source, target):
            if target == output and ".building-" in source.name:
                output.mkdir()
                (output / "theirs.txt").write_text("theirs")
            return real(source, target)
        with patch.object(build, "_publish_directory_noreplace", raced):
            receipt = self.build(output, replace_existing=True)
        self.assertEqual((output / "theirs.txt").read_text(), "theirs")
        self.assertEqual((receipt.files_left_in / "0A").read_bytes(), b"old build")
        self.assertEqual(receipt.output_game.name, "out (finished)")
        self.assertTrue(receipt.output_0a.is_file())

    def test_a_finished_build_survives_when_no_name_can_be_given(self):
        real = build._publish_directory_noreplace

        def refused(source, target):
            if ".building-" in source.name:
                raise PermissionError(13, "Access is denied")
            return real(source, target)
        with patch.object(build, "_publish_directory_noreplace", refused):
            receipt = self.build(self.root / "out")
        self.assertIn(".building-", receipt.output_game.name)
        self.assertTrue(receipt.output_0a.is_file() and receipt.manifest.is_file())

    def test_a_folder_with_the_original_game_in_it_is_refused(self):
        for name in self.tree:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(b"x")
        with self.assertRaisesRegex(build.BuildError, "original game"):
            self.build(self.root, replace_existing=True)

    def test_a_folder_xenia_has_open_does_not_cost_the_finished_build(self):
        output = self.root / "out"
        self.build(output)
        (output / "0A").write_bytes(b"old build")
        real = build._publish_directory_noreplace

        def refused(source, target):
            if source == output:
                raise PermissionError(13, "Access is denied", str(source))
            return real(source, target)
        with patch.object(build, "_publish_directory_noreplace", refused):
            first = self.build(output, replace_existing=True)
            second = self.build(output, replace_existing=True)
        self.assertEqual([first.output_game.name, second.output_game.name], ["out (finished)", "out (finished 2)"])
        self.assertEqual((output / "0A").read_bytes(), b"old build")
        self.assertEqual(first.output_0a.read_bytes(), (self.game / "0A").read_bytes())

    def test_read_only_game_files_give_a_build_that_takes_edits(self):
        for name in self.tree:
            (self.game / name).chmod(0o444)
        receipt = self.build(self.root / "out")
        for name in self.tree:
            self.assertTrue((receipt.output_game / name).stat().st_mode & stat.S_IWUSR, name)
            self.assertFalse((self.game / name).stat().st_mode & stat.S_IWUSR, name)
        self.build(self.root / "out", replace_existing=True)
        self.assertEqual(self.leftovers(), [])

    def choose(self, folder, answer=Q.Yes):
        asked = []
        window = NS(_show_error=lambda text: asked.append(text))
        with patch.object(build, "EXPECTED_TREE", self.tree), patch.object(
                Q, "question", staticmethod(lambda _parent, title, text, *rest: asked.append(text) or answer)):
            return gui.ApfStudioMainWindow._own_build_folder(window, folder), asked

    def test_the_window_offers_a_folder_of_its_own(self):
        documents = self.root / "Documents"
        documents.mkdir()
        self.assertEqual(self.choose(documents), (documents, []))
        (documents / "letter.txt").write_text("x")
        own, asked = self.choose(documents)
        self.assertEqual(own, documents / "APF 2K8 modded")
        self.assertIn("letter.txt", asked[0])
        own.mkdir()
        self.assertEqual(self.choose(documents)[0], documents / "APF 2K8 modded 2")
        self.assertIsNone(self.choose(documents, Q.Cancel)[0])
        self.assertEqual(self.choose(self.game), (self.game, []))
        with patch("mod_editor.apf_studio.gui.os.path.ismount", return_value=True):
            self.assertEqual(self.choose(self.game)[0], self.game / "APF 2K8 modded")


if __name__ == "__main__":
    unittest.main()
