"""b81 I25: the Playoff Picture seed 6/7 gap; the two-byte scene move is withdrawn, and no scene cell may overlap.

The lane's first answer moved the static "7." label of FRANCHISE_SHOW's show_playoff_picture scene from y=-146.0 to
-109.0 (two bytes at IFF 0x262E6), reading the scene's records as a flat list: in that reading the seventh team's
cells sit at -109 and its "7." 37 units below.  Two things are wrong with it:

* the move put "7." on exactly the x/y of the retired "On The Bubble" sticker cell (-274.3, -109.0), so the scene the
  build wrote had two cells on one spot (independent review, 12/5);
* the 12/2 stream (0:43:56 AFC, 0:44:03 NFC, an in-place build with the retail scene) shows the flat reading is not what
  the game draws: "7." and the seventh team's row are drawn together BELOW a black divider band, and nothing is drawn
  at the band.  Rows 2-6 and 8 land where the flat y values say (1.61 px per unit), but the seventh team's cells,
  whose flat y is -109.0, land at the -146 level beside "7.".  So positions in this scene are not the flat record
  values for every cell, and moving "7." to -109 would lift the number into the divider band away from its row.

The scene is therefore left retail until a screen capture of a candidate proves where its rows are drawn (REVIEW_ME).
These tests keep the withdrawn edit out of the build and assert that no two cells of the picture scene the build ships
share an x/y; the same check run on the withdrawn bytes reports the "7." / sticker collision.
"""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_b81_text_fit as text_fit
from mod_editor.core import nfl2k5_playoff_picture as picture

IFF_PACK_OFFSET = 0xA57000
IFF_SIZE = 444000
SEVENTH_LABEL_Y = 0x262E4            # IFF offset of the "7." label's y float (-146.0)
WITHDRAWN_EDIT = (0x262E6, b"\x12\xc3", b"\xda\xc2")     # -146.0 -> -109.0, high half
SEVENTH_LABEL_KEY = 0x47BF1628
RETIRED_STICKER_KEY = 0x7362B270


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


def picture_cells(iff: bytes):
    """Text cells of the show_playoff_picture MRKS (the chunk holding the "7." label): key, x, y."""

    from b77.s7_sportscenter_probe import decode_mrks_widgets

    label = next(w for w in decode_mrks_widgets(iff) if w["key"] == SEVENTH_LABEL_KEY)
    starts = [i for i in range(0, len(iff), 4) if iff[i:i + 4] == b"MRKS"]
    lo = max(s for s in starts if s <= label["offset"])
    hi = min((s for s in starts if s > label["offset"]), default=len(iff))
    return [w for w in decode_mrks_widgets(iff) if lo <= w["offset"] < hi]


def collisions(cells):
    """Pairs of cells that share both x and y."""

    seen, out = {}, []
    for cell in cells:
        spot = (cell["x"], cell["y"])
        if spot in seen:
            out.append((seen[spot]["key"], cell["key"], spot))
        else:
            seen[spot] = cell
    return out


class WithdrawnEditTests(unittest.TestCase):
    def test_the_build_does_not_move_the_seventh_label(self):
        build = (ROOT / "mod_editor/core/mod_build.py").read_text()
        for token in ("apply_gap", "gap_status", "GAP_PACK_OFFSET", "picture_gap"):
            self.assertNotIn(token, build)
        for name in ("apply_gap", "gap_status", "GAP_PACK_OFFSET", "GAP_PATCHED"):
            self.assertFalse(hasattr(picture, name), name)

    def test_the_collision_check_sees_a_shared_spot(self):
        cells = [{"key": 1, "x": -274.3, "y": -109.0}, {"key": 2, "x": -204.3, "y": -109.0},
                 {"key": 3, "x": -274.3, "y": -109.0}]
        self.assertEqual(collisions(cells), [(1, 3, (-274.3, -109.0))])


@unittest.skipUnless(RETAIL_PACK0, "no retail pack 0 in the 2K5 source cache")
class ShippedSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pack = RETAIL_PACK0.read_bytes()
        cls.retail_iff = pack[IFF_PACK_OFFSET:IFF_PACK_OFFSET + IFF_SIZE]
        shipped, _receipt = text_fit.apply_scene(pack)            # the only FRANCHISE_SHOW edit the build makes
        if hasattr(picture, "apply_gap"):                          # the withdrawn owner, if a branch still has it
            shipped, _receipt = picture.apply_gap(shipped)
        cls.shipped_iff = shipped[IFF_PACK_OFFSET:IFF_PACK_OFFSET + IFF_SIZE]

    def test_no_two_picture_cells_share_an_x_and_y(self):
        cells = picture_cells(self.shipped_iff)
        self.assertGreaterEqual(len(cells), 55)
        self.assertEqual(collisions(cells), [])
        spots = {(c["x"], c["y"]) for c in cells}
        self.assertEqual(len(spots), len(cells))

    def test_the_withdrawn_bytes_would_collide(self):
        at, old, new = WITHDRAWN_EDIT
        self.assertEqual(self.retail_iff[at:at + 2], old)
        moved = bytearray(self.retail_iff)
        moved[at:at + 2] = new
        hits = collisions(picture_cells(bytes(moved)))
        self.assertEqual(len(hits), 1)
        self.assertEqual({hits[0][0], hits[0][1]}, {SEVENTH_LABEL_KEY, RETIRED_STICKER_KEY})
        self.assertEqual(hits[0][2], (-274.3, -109.0))

    def test_the_shipped_scene_keeps_the_seventh_label_where_retail_has_it(self):
        self.assertEqual(struct.unpack_from("<f", self.shipped_iff, SEVENTH_LABEL_Y)[0], -146.0)
        self.assertEqual(self.shipped_iff[0x24000:0x2D1E0], self.retail_iff[0x24000:0x2D1E0])


if __name__ == "__main__":
    unittest.main()
