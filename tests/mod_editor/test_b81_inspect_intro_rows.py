"""The Build page's intro rows read the disc, not "requires image", on a disc image (reviewer 1, 12/10).

mod_build._inspect reused the name ``report`` for the board kit's image report (a dict without "container"), so the
Custom intro video and Trim intro videos rows read "requires image" on every disc image since beta 77 (442d947cf),
retail included: both boxes were greyed out and a Customize SOFTDRINK build from the Build tab dropped the intro
montage the release recipe carries. Failing first at d916e8a11 on the retail image: ('requires image', 'requires image').
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from mod_editor.core import mod_build  # noqa: E402

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO") or ROOT / "ESPN NFL 2K5 (USA).xiso.iso")
RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")


@unittest.skipUnless(RETAIL_XISO.is_file(), "the user's retail ESPN NFL 2K5 disc image is absent (NFL2K5_RETAIL_XISO)")
class RetailImageIntroRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = mod_build.inspect(RETAIL_XISO)

    def test_the_board_kit_was_read(self):
        # the defect needs the board kit's read to succeed; on retail it does
        self.assertNotIn(self.report.get("modern_board_kit"), (None, "unknown", "unavailable", "needs_image"))

    def test_both_intro_rows_read_the_disc(self):
        self.assertEqual(self.report["container"], "xiso")
        self.assertEqual((self.report["trim_intro_videos"], self.report["custom_intro"]), ("retail", "retail"))


@unittest.skipUnless(RETAIL_XBE.is_file(), "the user's retail default.xbe is absent (NFL2K5_RETAIL_XBE)")
class ExecutableIntroRows(unittest.TestCase):
    def test_an_executable_alone_still_says_requires_image(self):
        with tempfile.TemporaryDirectory() as folder:
            xbe = Path(folder) / "default.xbe"
            xbe.write_bytes(RETAIL_XBE.read_bytes())
            report = mod_build.inspect(xbe)
        self.assertEqual((report["trim_intro_videos"], report["custom_intro"]), ("requires image", "requires image"))


if __name__ == "__main__":
    unittest.main()
