"""A pack 0 whose archive table is shorter than the game's reads "foreign" in the Studio's inspection; it never raises.

Found by the CI fixer (12/10): with such a pack 0, mod_build._inspect -> nfl2k5_modern_naming.image_preview indexed
archive.entries[4248] and raised IndexError, which _inspect does not catch, so a build stopped "During the check of the
composed disc: list index out of range". The team names, venue and other pack readers on the same path indexed the same
table. The outer archive reader now raises OuterIndexError (a ValueError and an IndexError) for an index past its table,
and modern naming checks the bound itself. No game data: the disc is test_mod_build_performance's synthetic disc with its
pack 0 stand-in's archive table cut to two rows.
"""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_modern_naming as naming  # noqa: E402


def short_table_disc(path: Path, rows: int = 2) -> None:
    from test_mod_build_performance import synthetic_disc
    synthetic_disc(path)
    image = bytearray(path.read_bytes())
    pack0 = (64 + mod_build.tt.EXPECTED_XBE_SIZE // 2048) * 2048        # synthetic_disc puts pack 0 after default.xbe
    count, reserved, _populated = struct.unpack_from("<III", image, pack0)
    assert (count, reserved) == (4323, 0), "synthetic_disc's pack 0 layout moved"
    struct.pack_into("<I", image, pack0, rows)
    path.write_bytes(image)


class ShortArchiveTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.disc = Path(cls.temp.name) / "short-table.iso"
        short_table_disc(cls.disc)

    def test_the_outer_reader_refuses_a_missing_entry_as_a_value_error(self):
        sys.path.insert(0, str(ROOT / "tools"))
        from nfl2k5_playbook_position_recode import OuterImage, OuterIndexError
        with OuterImage(self.disc) as archive:
            self.assertEqual(len(archive.entries), 2)
            with self.assertRaises(OuterIndexError) as caught:
                archive.entries[4248]
            self.assertIsInstance(caught.exception, ValueError)
            self.assertIsInstance(caught.exception, IndexError)
            self.assertEqual(len(archive.entries[0:5]), 2)          # slices are unchanged

    def test_modern_naming_reads_foreign_and_its_preview_refuses_plainly(self):
        self.assertEqual(naming.image_status(self.disc), "foreign")
        with self.assertRaises(ValueError) as caught:
            naming.image_preview(self.disc)
        self.assertIn("no outer entry 4248", str(caught.exception))

    def test_the_inspection_completes_and_reads_foreign(self):
        # failing first at d916e8a11: IndexError out of nfl2k5_modern_naming._read_image
        report = mod_build.inspect(self.disc)
        self.assertEqual(report["modern_naming"], "foreign")
        self.assertIn("no outer entry", report["modern_naming_details"]["reason"])
        self.assertEqual(report["team_names_2026"], "foreign")


if __name__ == "__main__":
    unittest.main()
