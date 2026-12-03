"""b81 I25: the Playoff Picture's seed 6/7 gap is a scene float in pack 0.

The picture's scene (pack 0's FRANCHISE_SHOW resource) gives every seed node
y = -109.0 except the seventh, which still carries the six-seed layout's
-146.0.  The two high bytes of that float are the whole fix: nothing moves and
the 444,000-byte resource keeps its size and layout.
"""
from __future__ import annotations

import hashlib
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_playoff_picture as picture

IFF_PACK_OFFSET = 0xA57000
IFF_SIZE = 444000


def _retail_pack0():
    named = os.environ.get("NFL2K5_RETAIL_PACK0")
    if named and Path(named).is_file():
        return Path(named)
    from mod_editor.core.nfl2k5_source_cache import PACK0_SIZE, PACK_FOLDER

    root = Path.home() / ".cache" / "2k5-mod-studio"
    for candidate in sorted(root.glob("*/" + PACK_FOLDER.as_posix() + "/0")) if root.is_dir() else ():
        if candidate.is_file() and candidate.stat().st_size == PACK0_SIZE:
            return candidate
    return None


RETAIL_PACK0 = _retail_pack0()


class GapSiteTests(unittest.TestCase):
    def _fake_pack(self):
        pack = bytearray(picture.GAP_NODE_OFFSET + 4)
        struct.pack_into("<f", pack, picture.GAP_NODE_OFFSET, -146.0)
        return pack

    def test_the_site_is_the_high_half_of_one_float(self):
        self.assertEqual(picture.GAP_PACK_OFFSET - picture.GAP_NODE_OFFSET, 2)
        self.assertEqual(picture.GAP_IFF_OFFSET, 0x262E6)
        self.assertEqual(picture.GAP_IFF_NODE_OFFSET, 0x262E4)
        self.assertEqual(picture.GAP_RETAIL, struct.pack("<f", -146.0)[2:])
        self.assertEqual(picture.GAP_PATCHED, struct.pack("<f", -109.0)[2:])

    def test_apply_reads_back_at_minus_one_hundred_and_nine(self):
        pack = self._fake_pack()
        self.assertEqual(picture.gap_status(pack), "retail")
        patched, receipt = picture.apply_gap(pack)
        self.assertEqual(receipt["status"], "retail")
        self.assertFalse(receipt["already_applied"])
        self.assertEqual(receipt["changed_bytes"], 2)
        self.assertEqual(len(patched), len(pack))
        self.assertEqual(struct.unpack_from("<f", patched, picture.GAP_NODE_OFFSET)[0], -109.0)
        self.assertEqual(picture.gap_status(patched), "applied")
        again, second = picture.apply_gap(patched)
        self.assertTrue(second["already_applied"])
        self.assertEqual(second["changed_bytes"], 0)
        self.assertEqual(again, patched)

    def test_foreign_bytes_are_refused(self):
        pack = bytearray(self._fake_pack())
        pack[picture.GAP_PACK_OFFSET] = 0x00
        self.assertEqual(picture.gap_status(pack), "foreign")
        with self.assertRaises(picture.PlayoffPictureError):
            picture.apply_gap(bytes(pack))
        zero = bytearray(self._fake_pack())
        struct.pack_into("<f", zero, picture.GAP_NODE_OFFSET, 0.0)
        with self.assertRaises(picture.PlayoffPictureError):
            picture.apply_gap(bytes(zero))

    def test_the_build_writes_the_scene_fix_only_with_the_seven_seed_picture(self):
        source = (Path(__file__).resolve().parents[2] / "mod_editor" / "core" / "mod_build.py").read_text()
        self.assertIn("picture.gap_status(pack)", source)
        self.assertIn("picture.apply_gap(pack)", source)
        self.assertIn("picture.GAP_PACK_OFFSET", source)
        # the fresh-build case applies the seven-seed picture in this step, so the gate must
        # be re-read from the written executable, not the pre-apply status.
        self.assertIn("pstate_xbe = picture.status(_xbe_bytes(target))", source)

    @unittest.skipUnless(RETAIL_PACK0, "no retail pack 0 in the 2K5 source cache")
    def test_the_retail_resource_has_one_outlier_and_the_fix_removes_it(self):
        pack = RETAIL_PACK0.read_bytes()
        iff = pack[IFF_PACK_OFFSET:IFF_PACK_OFFSET + IFF_SIZE]
        self.assertEqual(len(iff), IFF_SIZE)
        self.assertEqual(hashlib.sha256(iff).hexdigest(), picture.GAP_IFF_SHA256)
        minus_146 = struct.pack("<f", -146.0)
        minus_109 = struct.pack("<f", -109.0)
        self.assertEqual(iff.count(minus_146), 1, "one node kept the six-seed position")
        self.assertEqual(iff.count(minus_109), 6, "the other six seed nodes sit at -109.0")
        self.assertEqual(iff[picture.GAP_IFF_NODE_OFFSET:picture.GAP_IFF_NODE_OFFSET + 4], minus_146)

        patched, receipt = picture.apply_gap(pack)
        new_iff = patched[IFF_PACK_OFFSET:IFF_PACK_OFFSET + IFF_SIZE]
        self.assertEqual(receipt["changed_bytes"], 2)
        self.assertEqual(len(patched), len(pack))
        self.assertEqual(new_iff.count(minus_146), 0)
        self.assertEqual(new_iff.count(minus_109), 7)
        self.assertEqual(sum(a != b for a, b in zip(iff, new_iff)), 2)
        self.assertEqual(new_iff[:0x262E4], iff[:0x262E4])
        self.assertEqual(new_iff[0x262E8:], iff[0x262E8:])


if __name__ == "__main__":
    unittest.main()
