"""Guardian caps reads "retail" (not installed) beside Helmet side numbers, never "foreign" (reviewer 1, 12/10).

The overlay's guard pins the 194-byte retail block 0x8EFA0..0x8F062 by SHA-256. Helmet side numbers rewrites the 4-byte
route-table address at 0x8F044 inside it, so every beta 81 disc with helmet side numbers read the overlay "foreign"
although its hooks are retail. The guard now normalizes that one instruction only when the Helmet side numbers owner's
own full status reads applied. Failing first at d916e8a11: "foreign".
(The two options are never built together: the engine refuses Helmet side numbers without Hair styles and Hair styles
with Guardian caps.)
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_guardian_overlay as overlay  # noqa: E402
from mod_editor.core import nfl2k5_helmet_side_numbers as sides  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")


@unittest.skipUnless(RETAIL_XBE.is_file(), "the user's retail default.xbe is absent (NFL2K5_RETAIL_XBE)")
class GuardianBesideHelmetSides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL_XBE.read_bytes()
        cls.with_sides = sides.apply(cls.retail)[0]

    def test_helmet_side_numbers_leave_the_overlay_reading_not_installed(self):
        self.assertEqual(sides.status(self.with_sides), "applied")
        self.assertEqual(overlay.status(self.retail), "retail")
        self.assertEqual(overlay.status(self.with_sides), "retail")

    def test_any_other_change_to_that_instruction_still_reads_foreign(self):
        image = XbeImage(self.retail)
        changed = bytearray(self.retail)
        at = image.offset(sides.ROUTE_SITE + 3)               # the table address, retail 0x4EF874
        changed[at:at + 4] = (0x4EF878).to_bytes(4, "little")
        self.assertEqual(overlay.status(bytes(changed)), "foreign")
        # the helmet sides table address with the owner's own page missing is foreign too
        forged = bytearray(self.retail)
        forged[at:at + 4] = XbeImage(self.with_sides).read(sides.ROUTE_SITE + 3, 4)
        self.assertEqual(overlay.status(bytes(forged)), "foreign")


if __name__ == "__main__":
    unittest.main()
