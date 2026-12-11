"""A symlinked disc image is identified like the image it points to (coordinator, 12/10).

nfl2k5_disc_identity.identify used os.lstat for the image size, so a link to the retail dump read "unknown image ... not
an Xbox disc image" (seen on the repo-root retail link, which also made the relief note's cause check misread). It uses
os.stat now; a dangling link gives a plain "file not found". Failing first at d916e8a11: the link read unknown.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_disc_identity as identity  # noqa: E402

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO") or ROOT / "ESPN NFL 2K5 (USA).xiso.iso").resolve()


@unittest.skipIf(os.name == "nt", "file symlinks need privileges on Windows")
class SymlinkedImage(unittest.TestCase):
    @unittest.skipUnless(RETAIL_XISO.is_file(), "the user's retail disc image is absent (NFL2K5_RETAIL_XISO)")
    def test_a_link_reads_like_the_image(self):
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "retail-link.iso"
            link.symlink_to(RETAIL_XISO)
            real, linked = identity.identify(RETAIL_XISO), identity.identify(link)
        self.assertTrue(real.is_retail_image)
        self.assertEqual(linked.is_retail_image, real.is_retail_image)
        self.assertEqual(linked.line(), real.line())

    def test_a_dangling_link_says_file_not_found(self):
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "gone.iso"
            link.symlink_to(Path(folder) / "nowhere.iso")
            with self.assertRaises(identity.DiscIdentityError) as caught:
                identity.identify(link)
            self.assertIn("file not found", str(caught.exception))
            self.assertIn("file not found", identity.describe(link))


if __name__ == "__main__":
    unittest.main()
