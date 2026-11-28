"""b81 owner pass on the public discs (coordinator 11/28): what the Studio reads on a released SOFTDRINK 2K28 disc.

The released v0.9 disc (default.xbe d78088f9) carries the beta 80 Franchise History screen beside the beta 80 MyCareer.
The v0.9 Studio read the screen "applied"; this release read it "foreign" ("changed by another tool"), because its
dependency check accepted only this release's complete MyCareer before the screen's own revision was looked at. The
screen is the beta 80 revision this module already knows (``nfl2k5_history_screen_code_b780``): it must read
"previous" (rebuild from retail to update it), and anything mixed or damaged must still read foreign.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from mod_editor.core import mod_build, nfl2k5_history_screen as hist
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

V09_DISC = Path(os.environ.get("NFL2K5_V09_RELEASED_DISC",
                               "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
V09_XBE_SHA256 = "d78088f9"


@unittest.skipUnless(V09_DISC.is_file(), "the released SOFTDRINK 2K28 v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class ReleasedV09HistoryScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hashlib
        cls.xbe = mod_build._xbe_bytes(V09_DISC)
        if not hashlib.sha256(cls.xbe).hexdigest().startswith(V09_XBE_SHA256):
            raise unittest.SkipTest("NFL2K5_V09_RELEASED_DISC is not the released v0.9 disc")

    def test_the_released_screen_reads_previous_with_the_rebuild_sentence(self):
        self.assertEqual(hist.status(self.xbe), "previous")
        self.assertEqual(hist.refusal(self.xbe), hist.PREVIOUS_REFUSAL)

    def test_its_mycareer_is_the_earlier_release_too(self):
        from mod_editor.core import nfl2k5_my_career as career
        self.assertEqual(career.status(self.xbe), "previous")

    def test_a_damaged_screen_beside_the_earlier_mycareer_reads_foreign(self):
        code_va = hist.allocations(self.xbe)["code"]["va"]
        damaged = bytearray(self.xbe)
        damaged[XbeImage(self.xbe).offset(code_va) + 256] ^= 1
        self.assertEqual(hist.status(bytes(damaged)), "foreign")

    def test_this_release_screen_beside_the_earlier_mycareer_reads_foreign(self):
        """A current-revision screen never sits beside an earlier MyCareer (a build writes both from one release)."""
        found = hist.allocations(self.xbe)
        image = XbeImage(self.xbe)
        code_va, data_va, ro_va = (found[k]["va"] for k in ("code", "data", "read_only"))
        import struct
        xtnd = struct.unpack_from("<I", image.read(ro_va, hist.RO_SIZE), hist.RO_HEADER - 12)[0]
        mixed = bytearray(self.xbe)
        at = image.offset(code_va)
        current = hist.code_for(code_va, data_va, ro_va, xtnd)
        mixed[at:at + len(current)] = current
        self.assertEqual(hist.status(bytes(mixed)), "foreign")

    def test_the_install_still_refuses_with_the_rebuild_sentence(self):
        with self.assertRaisesRegex(ValueError, "beta 80"):
            hist.install(self.xbe)


if __name__ == "__main__":
    unittest.main()
