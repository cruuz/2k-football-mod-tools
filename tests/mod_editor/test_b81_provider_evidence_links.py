"""The provider bundle's evidence mirror never follows a link and stays bounded (CI fixer 12/10).

Under Wine a self-referential directory link inside the workspace's ``extracted`` evidence root was followed and
mirrored 91 GB into the temporary folder (Wine shows Unix links as plain directories). On Windows a junction is not
S_ISLNK in Python. _materialize_readonly_tree now refuses any symlink, junction or reparse point at every level and
refuses an evidence tree over EVIDENCE_TREE_LIMIT_BYTES. Only the developer workbench and the release gates stage
bundles; the shipped Qt Studio never does. Failing first at d916e8a11: the stubbed junction was followed (no
error) and the oversized tree was mirrored.
"""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import providers  # noqa: E402


class EvidenceMirror(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "reports"
        (self.source / "assets").mkdir(parents=True)
        (self.source / "assets" / "a.json").write_bytes(b"{}" * 100)
        (self.source / "b.txt").write_bytes(b"evidence")

    def mirror(self, destination):
        providers._materialize_readonly_tree(self.source, destination, "test")
        return sorted(p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file())

    def test_same_volume_uses_hard_links(self):
        files = self.mirror(self.root / "bundle")
        self.assertEqual(files, ["assets/a.json", "b.txt"])
        self.assertEqual(os.stat(self.root / "bundle" / "b.txt").st_ino, os.stat(self.source / "b.txt").st_ino)

    def test_cross_volume_copies(self):
        with mock.patch.object(providers.os, "link", side_effect=OSError(18, "Invalid cross-device link")):
            files = self.mirror(self.root / "bundle")
        self.assertEqual(files, ["assets/a.json", "b.txt"])
        self.assertNotEqual(os.stat(self.root / "bundle" / "b.txt").st_ino, os.stat(self.source / "b.txt").st_ino)
        self.assertEqual((self.root / "bundle" / "b.txt").read_bytes(), b"evidence")

    @unittest.skipIf(os.name == "nt", "directory symlinks need privileges on Windows")
    def test_a_self_referential_link_is_refused_not_followed(self):
        os.symlink(self.source, self.source / "loop", target_is_directory=True)
        with self.assertRaises(providers.ProviderError) as caught:
            self.mirror(self.root / "bundle")
        self.assertIn("symlink or junction", str(caught.exception))

    def test_a_junction_is_refused(self):
        real_lstat = Path.lstat
        junction = self.source / "assets"

        def lstat(path):
            info = real_lstat(path)
            if Path(path) == junction:   # a reparse point that is not S_ISLNK, as Python reports a junction
                fields = list(info)
                result = mock.Mock(wraps=info)
                result.st_mode, result.st_size = fields[0], fields[6]
                result.st_file_attributes = 0x10 | 0x400
                return result
            return info
        with mock.patch.object(Path, "lstat", lstat):
            with self.assertRaises(providers.ProviderError) as caught:
                self.mirror(self.root / "bundle")
        self.assertIn("junction", str(caught.exception))

    def test_an_oversized_tree_is_refused_in_plain_words(self):
        with mock.patch.object(providers, "EVIDENCE_TREE_LIMIT_BYTES", 100):
            with self.assertRaises(providers.ProviderError) as caught:
                self.mirror(self.root / "bundle")
        self.assertIn("larger than", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
