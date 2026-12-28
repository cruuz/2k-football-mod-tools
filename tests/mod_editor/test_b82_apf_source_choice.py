"""APF Studio: a wrong game file is named at once and in plain words, before gigabytes are read or written (beta 82)."""

import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from mod_editor.apf_studio import source as apf
from tests.mod_editor.test_xiso_layout_tolerance import build_xdvdfs

FILES = {"0A": b"a" * 5000, "0B": b"b" * 900, "1A": b"c" * 3000, "1B": b"d" * 700, "default.xex": b"XEX2" * 50}
SIZES = {name: len(data) for name, data in FILES.items()}
INTERNAL = ("XDVDFS", "sha", "hash", "Traceback", "Errno", "/media/", "Beta 44")


class SourceChoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "Zoë O'Brien"
        self.root.mkdir()
        for context in (patch.object(apf, "EXPECTED_GAME_FILES", SIZES),
                        patch.object(apf, "EXTRACTION_MARGIN", 0)):
            context.start()
            self.addCleanup(context.stop)
        self.manager = apf.SourceManager(cache_root=self.root / "cache")
        self.read = []

    def refusal(self, path):
        """What the person reads, with a check that the file was not read as a whole before."""
        real = apf.sha256_file

        def counted(target, *args, **kwargs):
            self.read.append(Path(target).name)
            return real(target, *args, **kwargs)
        with patch.object(apf, "sha256_file", counted), self.assertRaises(apf.SourceError) as caught:
            self.manager.resolve(path)
        text = str(caught.exception)
        for word in INTERNAL:
            self.assertNotIn(word, text.replace(str(self.root), ""))
        return text

    def image(self, name, files):
        path = self.root / name
        path.write_bytes(build_xdvdfs(files, base_offset=0))
        return path

    def test_another_game_is_refused_before_the_image_is_read_or_unpacked(self):
        text = self.refusal(self.image("other.iso", {"default.xbe": b"XBEH" * 50, "gamedata.iff": b"x" * 900}))
        self.assertIn("0A is missing", text)
        self.assertEqual(self.read, [])
        self.assertFalse((self.root / "cache" / "sources").exists())

    def test_a_modded_or_foreign_image_is_named_by_its_file(self):
        self.assertIn("1B has the wrong size, 701 bytes instead of the 700", self.refusal(self.image("mod.iso", {**FILES, "1B": b"d" * 701})))
        self.assertEqual(self.read, [])

    def test_an_image_that_was_not_copied_to_its_end(self):
        path = self.image("half.iso", FILES)
        wanted, _none = self.manager._look_into(path)
        with path.open("r+b") as stream:
            stream.truncate(max(offset + size for _name, offset, size in wanted) - 1)
        self.assertIn("This disc image is not complete", self.refusal(path))
        with path.open("r+b") as stream:
            stream.truncate(4096)                           # hardly begun
        self.assertIn("the copy is not complete", self.refusal(path))
        foreign = self.root / "extract-xiso"                # a Mac: the bundled unpacker is for another system
        foreign.write_bytes(b"\x7fELF" + bytes(60))
        foreign.chmod(0o755)
        self.manager.extract_xiso = foreign
        self.assertIn("the copy is not complete", self.refusal(path))
        self.assertFalse(list((self.root / "cache").glob("sources/*/extracting-*")))

    def test_no_room_is_said_before_the_image_is_read(self):
        with patch.object(apf.shutil, "disk_usage", return_value=NS(free=100)):
            text = self.refusal(self.image("game.iso", FILES))
        self.assertIn("not enough room", text)
        self.assertEqual(self.read, [])

    def test_a_drive_that_gets_full_while_unpacking(self):
        path, real = self.image("game.iso", FILES), open

        class Full:
            def __enter__(self): return self
            def __exit__(self, *_a): return False
            def write(self, _data): raise OSError(28, "No space left on device")
        with patch("builtins.open", side_effect=lambda name, *a, **k: Full() if "extracting-" in str(name) else real(name, *a, **k)):
            self.assertIn("not enough room", self.refusal(path))
        self.assertFalse(list((self.root / "cache").glob("sources/*/extracting-*")))

    def test_packed_files_are_named(self):
        for ending, word in ((".zip", "ZIP"), (".7z", "7-Zip"), (".zar", "ZAR")):
            path = self.root / f"game{ending}"
            path.write_bytes(b"x")
            text = self.refusal(path)
            self.assertIn(word, text)
            self.assertIn("Unpack it first", text)

    def test_folders(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.assertIn("0A is missing", self.refusal(empty))
        game = self.root / "Games" / "All-Pro Football 2K8 (USA)"
        game.mkdir(parents=True)
        for name, data in FILES.items():
            (game / name).write_bytes(data)
        # the folder above the game is understood; these small files are then refused for their contents
        self.assertIn("not the original game", self.refusal(self.root / "Games"))
        (game / "1B").write_bytes(b"longer" * 500)
        self.assertIn("1B has the wrong size, 3,000 bytes", self.refusal(game))
        (game / apf.STUDIO_BUILD_SIDECAR_NAME).write_text("{}")
        self.assertIn("made by APF 2K8 Mod Studio", self.refusal(game))

    def test_a_disc_unpacked_without_its_system_folder(self):
        with patch.object(apf, "EXPECTED_GAME_FILES", {**SIZES, "$SystemUpdate/su20076000_00000000": 9}):
            game = self.root / "game"
            game.mkdir()
            for name, data in FILES.items():
                (game / name).write_bytes(data)
            self.assertIn("without its folder $SystemUpdate", self.refusal(game))

    def test_a_locked_image_is_not_answered_with_advice_about_the_output(self):
        path = self.image("game.iso", FILES)
        with patch.object(apf.os, "open", side_effect=PermissionError(13, "Permission denied")):
            text = self.refusal(path)
        self.assertIn("Another program may be using it", text)
        self.assertNotIn("Permission denied", text)

    def test_half_finished_copies_of_a_crash_are_removed_but_not_a_running_one(self):
        old, running = (self.root / "cache" / "sources" / ("a" * 64) / f"extracting-{name}" for name in ("old", "running"))
        for folder in (old, running):
            folder.mkdir(parents=True)
            (folder / "0A").write_bytes(b"x")
        yesterday = time.time() - 86400
        os.utime(old / "0A", (yesterday, yesterday))
        os.utime(old, (yesterday, yesterday))
        path = self.image("game.iso", FILES)
        full = NS(free=0)
        with patch.object(apf.shutil, "disk_usage", return_value=full), self.assertRaises(apf.SourceError):
            self.manager._require_room()                # the room is counted after the old copy is gone
        self.assertEqual((old.exists(), running.exists()), (False, True))
        self.manager._extract_iso(path, "b" * 64, lambda *_args: None)
        self.assertEqual((old.exists(), running.exists()), (False, True))
        self.assertEqual((self.root / "cache" / "sources" / ("b" * 64) / "game" / "0A").read_bytes(), FILES["0A"])


if __name__ == "__main__":
    unittest.main()
