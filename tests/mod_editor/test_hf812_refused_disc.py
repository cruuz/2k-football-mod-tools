"""Hotfix 81.2, item 5: a file the Studio can't use is named for what it is.

Five people got "could not be read as a game file", "another game" or "does not contain the USA retail NFL 2K5 Xbox game" and
fetched one wrong file after the other. Everything here is synthetic: small discs in the retail layout, no game data.
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "tools"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import nfl2k5_disc_identity as identity  # noqa: E402
from mod_editor.core import sources  # noqa: E402
from mod_editor.core.errors import ValidationError  # noqa: E402

SECTOR, HEADER = 2048, 0x10000
MAGIC = b"MICROSOFT*XBOX*MEDIA"


def xbe(size, title_id=0x53450030, name="ESPN NFL 2K5", region=1):
    """The first page of an Xbox program: its certificate says which game and which part of the world."""
    head = bytearray(0x1000)
    head[:4] = b"XBEH"
    struct.pack_into("<I", head, 0x104, 0x10000)
    struct.pack_into("<I", head, 0x118, 0x10184)
    struct.pack_into("<I", head, 0x184 + 8, title_id)
    text = name.encode("utf-16-le")
    head[0x184 + 12:0x184 + 12 + len(text)] = text
    struct.pack_into("<I", head, 0x184 + 0xA0, region)
    return bytes(head), size


def directory(entries, folder_of=None):
    """One XDVDFS directory: (name, sector, size, is folder), a chain to the right."""
    out, starts = bytearray(), []
    for name, sector, size, folder in sorted(entries, key=lambda row: row[0].upper()):
        starts.append(len(out))
        out += struct.pack("<HHIIBB", 0, 0, sector, size, 0x10 if folder else 0x20, len(name)) + name.encode("ascii")
        out += b"\xff" * (-len(out) % 4)
    for at, following in zip(starts, starts[1:]):
        struct.pack_into("<H", out, at + 2, following // 4)
    return bytes(out)


class Discs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="refused-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def disc(self, name="ESPN NFL 2K5.iso", layout=identity.RETAIL_LAYOUT, program=None, cut=None, drop=(), base=0, whole=False):
        """A sparse disc in the retail layout (6.3 GB long, a few KB on the drive)."""
        files = [(path, at, size) for path, at, size in layout if path not in drop]
        end = max(at + size for _path, at, size in files)
        target = self.folder / name
        packs = [(path.split("/")[1], at // SECTOR, size, False) for path, at, size in files if "/" in path]
        root = [(path, at // SECTOR, size, False) for path, at, size in files if "/" not in path]
        inner = directory(packs) if packs else b""
        folder_name = next((path.split("/")[0] for path, _at, _size in files if "/" in path), "")
        if packs:
            root.append((folder_name, (HEADER + 2 * SECTOR) // SECTOR, len(inner), True))
        outer = directory(root)
        header = bytearray(SECTOR)
        header[:20], header[-20:] = MAGIC, MAGIC
        struct.pack_into("<II", header, 20, (HEADER + SECTOR) // SECTOR, len(outer))
        with open(target, "wb") as stream:
            for at, data in ((HEADER, header), (HEADER + SECTOR, outer), (HEADER + 2 * SECTOR, inner)):
                stream.seek(base + at)
                stream.write(data)
            for path, at, _size in files:
                if path.startswith("default.") and program:
                    stream.seek(base + at)
                    stream.write(program[0])
            stream.truncate(base + (end if cut is None else cut))
        return target

    def words(self, path, original=True):
        found = sources.refused_disc(path, original=original)
        self.assertIsNotNone(found, "accepted")
        text, details = found
        self.assertTrue(details)
        for bad in ("XDVDFS", "SHA", "0x", "short read", "fingerprint", "retail"):
            self.assertNotIn(bad, text)
        self.assertLess(len(text), 420, text)
        return text

    def test_a_copy_that_stopped_early_says_how_much_is_missing(self):
        """This was called "an Xbox disc of another game": the reader gave up on the cut file and found no game files at all."""
        path = self.disc(program=xbe(0), cut=3_100_000_000)
        for original in (True, False):
            text = self.words(path, original)
            self.assertIn('"ESPN NFL 2K5.iso" is not complete. It is 3.1 GB, and the game in it needs 6.3 GB.', text)

    def test_a_copy_cut_in_its_file_list_is_not_called_another_game(self):
        path = self.disc(program=xbe(0), cut=HEADER + SECTOR + 30)
        text = self.words(path)
        self.assertNotIn("another game", text)
        self.assertRegex(text, "not complete|damaged or cut off")

    def test_the_raw_copy_of_a_disc_is_measured_from_where_the_game_starts(self):
        path = self.disc(program=xbe(0), base=0x18300000, cut=5_000_000_000)
        self.assertIn("needs 6.7 GB", self.words(path))

    def test_another_game_is_named(self):
        other = (("default.xbe", 0x249000, 4_000_000), ("data/0", 0x800000, 9_000_000))
        text = self.words(self.disc("game.iso", layout=other, program=xbe(0, 0x45410062, "Madden NFL 2005")))
        self.assertIn('"game.iso" is an Xbox disc of another game: Madden NFL 2005.', text)
        self.assertIn("ESPN NFL 2K5 (USA)", text)

    def test_the_version_for_another_part_of_the_world(self):
        """The same game name on another title number, or the American number without America in its region."""
        other = (("default.xbe", 0x249000, 4_000_000), ("vc_53450031/0", 0x800000, 9_000_000))
        for layout, program in ((other, xbe(0, 0x53450031, region=4)), (identity.RETAIL_LAYOUT, xbe(0, region=4))):
            self.assertIn("is NFL 2K5, but the version for another part of the world", self.words(self.disc(layout=layout, program=program)))

    def test_a_changed_disc_says_what_is_changed(self):
        text = self.words(self.disc(program=xbe(0)))       # right size and place, other bytes
        self.assertIn("is NFL 2K5, but another mod or roster is already on it.", text)
        self.assertIn("the game program (default.xbe) and the rosters (vc_53450030/0)", text)

    def test_a_disc_without_its_game_data(self):
        only = tuple(row for row in identity.RETAIL_LAYOUT if "/" not in row[0])
        self.assertIn("the game data is missing (folder vc_53450030)", self.words(self.disc(layout=only, program=xbe(0))))

    def test_an_xbox_360_disc(self):
        other = (("default.xex", 0x249000, 4_000_000), ("0A", 0x800000, 9_000_000))
        self.assertIn("is an Xbox 360 game.", self.words(self.disc("apf.iso", layout=other)))

    def test_files_that_are_no_xbox_disc(self):
        def write(name, *parts, size=0):
            path = self.folder / name
            with open(path, "wb") as stream:
                for at, data in parts:
                    stream.seek(at)
                    stream.write(data)
                if size:
                    stream.truncate(size)
            return path
        ps2 = write("NFL 2K5.iso", (0x8000, b"\x01CD001"), (0x8028, b"ESPN_NFL_2K5"), (0x9000, b"SYSTEM.CNF;1"), size=4_000_000)
        self.assertIn('"NFL 2K5.iso" is a PlayStation 2 game. The Studio needs ESPN NFL 2K5 for the first Xbox.', self.words(ps2))
        self.assertIn("is really a ZIP file", self.words(write("a.iso", (0, b"PK\x03\x04"), size=4096)))
        self.assertIn("is a shrunken game file (CSO)", self.words(write("b.iso", (0, b"CISO"), size=4096)))
        self.assertIn("is a shrunken game file (CHD)", self.words(write("c.chd", (0, b"MComprHD"), size=4096)))
        self.assertIn("has not finished downloading", self.words(write("NFL.iso.crdownload", (0, b"x"))))
        self.assertIn("is not an NFL 2K5 game file", self.words(write("notes.iso", (0, b"hello"))))
        self.assertIn("is a folder", self.words(self.folder))
        self.assertIn("can't be opened right now", self.words(self.folder / "gone.iso"))

    def test_the_right_disc_is_taken(self):
        files = {path: {"retail_size_ok": True} for path, _at, _size in identity.RETAIL_LAYOUT}
        path = self.disc(program=xbe(0))
        for kind in (identity.KIND_RETAIL_XISO, identity.KIND_RETAIL_RAW, identity.KIND_REPACK):
            found = identity.DiscIdentity(kind=kind, headline="h", detail="d", partition_base=0, files=files)
            with mock.patch.object(identity, "identify", return_value=found):
                self.assertIsNone(sources.refused_disc(path, original=True))

    def test_open_game_disc_says_the_same(self):
        """The Studio's own "open game disc" said only that the file does not contain the USA retail game."""
        from mod_editor.core.nfl2k5_source_cache import Nfl2k5SourceCache
        from mod_editor.studio.facade import Nfl2k5StudioFacade
        other = (("default.xbe", 0x10000 + 4 * SECTOR, 0x1000), ("data/0", 0x10000 + 8 * SECTOR, 64))
        path = self.disc("game.iso", layout=other, program=xbe(0, 0x45410062, "Madden NFL 2005"))
        with self.assertRaises(ValidationError) as caught:
            Nfl2k5StudioFacade.load_source(SimpleNamespace(source_cache=Nfl2k5SourceCache(self.folder / "cache")), path, lambda *_: None)
        self.assertIn("another game: Madden NFL 2005", str(caught.exception))
        self.assertIn("Nothing was changed.", str(caught.exception))


class DamagedModFile(unittest.TestCase):
    """"File run expected-after SHA-256 differs": nobody could know that the download was meant, or what to do."""

    def setUp(self):
        from tests.mod_editor import test_modpack_files as packs
        self.case = packs.FilePackTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.member = next(r["payload"]["member"] for r in self.case.receipt["files"] if r["mode"] == "runs" and r["path"] == "a")

    def said(self, pack):
        from mod_editor.core import modpack
        checked = modpack.check(pack, self.case.base)
        self.assertEqual(checked["state"], "mismatch")
        with self.assertRaises(modpack.ModpackError) as caught:
            modpack.apply(pack, self.case.base, self.case.root / "no.iso")
        self.assertFalse((self.case.root / "no.iso").exists())
        for text in (checked["explanation"], str(caught.exception)):
            self.assertIn("a damaged mod file", text)
            self.assertIn("download it again", text)
            self.assertIn("Your game file is fine.", text)

    def test_wrong_bytes_in_the_file(self):
        import zipfile
        bad = self.case.root / "bad.2k5patch"
        with zipfile.ZipFile(self.case.pack) as src, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as dst:
            for name in src.namelist():
                data = src.read(name)
                dst.writestr(name, data[:-1] + bytes([data[-1] ^ 1]) if name == self.member else data)
        self.said(bad)

    def test_bytes_lost_on_the_way(self):
        """A download with a hole of zeros: the ZIP reader stops first, with words of its own."""
        import zipfile
        with zipfile.ZipFile(self.case.pack) as src:
            info = src.getinfo(self.member)
        data = bytearray(self.case.pack.read_bytes())
        at = info.header_offset + 30 + len(info.filename) + len(info.extra) + info.compress_size // 2
        data[at:at + 16] = bytes(16)
        bad = self.case.root / "hole.2k5patch"
        bad.write_bytes(data)
        self.said(bad)


if __name__ == "__main__":
    unittest.main()
