"""b82 numbers: the straight number decals of the two player bodies (nfl2k5_number_kerning.straight_decals) and the gap by club.

The table and the constants need no game file. With the USA game's pack 0 (NFL2K5_GAME_DIR) both body scenes are read, straightened and measured:
seen from straight ahead a texture is as wide as it is high on chest and back, the same on the near and the far body; taken off, the
scene is the game's again byte for byte, and ``player_parts`` takes the decals off with the pieces."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_REPO_ROOT / "tools"), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from mod_editor.core import nfl2k5_player_parts as parts  # noqa: E402
from tests.mod_editor import test_nfl2k5_hair_styles as base  # noqa: E402

CHEST = ((22.87, 49.08), (25.65, 49.93))             # front, back: cm of a texture, y of the digits' first row
#: first points of NUMBER_L, M, R and their numbers of points
CHEST_BLOCKS = {nk.LO_BODY: ((4765, 17), (4782, 18), (4800, 17)), nk.HI_BODY: ((7150, 21), (7171, 24), (7195, 21))}


class Table(unittest.TestCase):
    def test_every_number_decal_of_both_bodies_is_there(self):
        rows = nk._decal_rows()
        self.assertEqual(set(rows), {nk.LO_BODY, nk.HI_BODY})
        for key, blocks in rows.items():
            self.assertEqual(len(blocks), 24)                     # chest 3, with the big neck roll 3, shoulders 3 x 6; the sleeves stay the game's
            spans = [(first, first + len(old)) for first, old, _new in blocks]
            self.assertTrue(all(a[1] <= b[0] for a, b in zip(sorted(spans), sorted(spans)[1:])))
            self.assertTrue(all(old.shape == new.shape and (old != new).any() for _f, old, new in blocks))
            self.assertTrue(set(CHEST_BLOCKS[key]) <= {(f, len(o)) for f, o, _n in blocks})

    def test_the_gap_is_a_clubs_own(self):
        self.assertEqual((nk.gap_of("28H0"), nk.gap_of("28A0"), nk.gap_of("13H0"), nk.gap_of("13H1")), (0.071, 0.071, 0.07, nk.number_gaps()[0]))

    def test_other_scenes_are_left_alone(self):
        self.assertEqual((nk.decal_state("o3c115", b"x"), nk.straight_decals("o3c115", b"x")), ("none", b"x"))

    def test_soft_edges_count_by_their_alpha(self):
        a = np.zeros((64, 64, 4), np.uint8); a[1:63, 13:51, 3] = 255; a[1:63, 12, 3] = 77; a[1:63, 51, 3] = 26
        left, right, top, bottom = nk.ink(a); self.assertAlmostEqual(left, 13 - 77 / 255); self.assertAlmostEqual(right, 51 + 26 / 255); self.assertEqual((top, bottom), (1, 63))


@unittest.skipUnless(base.PACK0.is_file() and base.INVENTORY.is_file(), "private USA pack 0 required")
class Bodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenes = {k: parts.scene(base.retail_outer3(), k) for k in (nk.LO_BODY, nk.HI_BODY)}

    def points(self, key, decoded):
        """(positions in cm, texture coordinates as the game binds them) of the chest decals' points"""
        lay = hair.layout(key, decoded); su, sv, ou, ov = struct.unpack_from("<4f", decoded, lay.shape + models.UV_CONSTANT_OFFSET)
        source = models.ModelSpanSource({key: hair._chunk_span(base.retail_outer3(), hair._chunks(base.retail_outer3())[parts._index(key)])})
        _r, _d, scene = source.parse(key); shape = scene["shapes"][0]; xyz = np.array(models.read_positions(decoded, shape, models._shape_lanes(scene, shape, decoded)))
        lane = np.ndarray((lay.vertex_count, 2), "<i2", decoded, lay.streams[1][0], (lay.streams[1][1], 2)).astype(float)
        norm = np.where(lane >= 0, lane / 32767, lane / 32768)
        return xyz, np.c_[(norm[:, 0] * su + ou) * 4, (norm[:, 1] * sv + ov) * 2]

    def test_off_again_byte_for_byte(self):
        for key, game in self.scenes.items():
            straight = nk.straight_decals(key, game)
            self.assertEqual((nk.decal_state(key, game), nk.decal_state(key, straight)), ("game", "straight"))
            self.assertEqual(len(straight), len(game)); self.assertNotEqual(straight, game)
            self.assertEqual(nk.straight_decals(key, straight), straight); self.assertEqual(nk.game_decals(key, straight), game)
            self.assertEqual(parts.strip_pieces(key, straight), game)

    def test_a_texture_is_as_wide_as_high_on_chest_and_back_of_both_bodies(self):
        centre = {"L": 0.5 + nk.GEOMETRY["jersey"]["D"], "M": 0.5, "R": 0.5 - nk.GEOMETRY["jersey"]["D"]}
        for key, game in self.scenes.items():
            xyz, uv = self.points(key, nk.straight_decals(key, game))
            for cell, (first, count) in zip("LMR", CHEST_BLOCKS[key]):
                p, q = xyz[first:first + count], uv[first:first + count]
                for front, (cm, top) in zip((True, False), CHEST):
                    side = (p[:, 2] > 0) == front; x = p[side, 0] * (1 if front else -1)
                    np.testing.assert_allclose(q[side, 0], centre[cell] + x / cm, atol=3e-4)
                    np.testing.assert_allclose(q[side, 1], 1 / 64 + (top - p[side, 1]) / cm, atol=3e-4)

    def test_somebody_elses_coordinates_stay(self):
        game = self.scenes[nk.LO_BODY]; lay = hair.layout(nk.LO_BODY, game); other = bytearray(game); at, stride = lay.streams[1]
        struct.pack_into("<h", other, at + stride * 4765, 1); other = bytes(other)
        self.assertEqual(nk.decal_state(nk.LO_BODY, other), "foreign"); self.assertEqual(nk.straight_decals(nk.LO_BODY, other), other)
        points, step = lay.streams[0]; other = bytearray(nk.straight_decals(nk.LO_BODY, game)); struct.pack_into("<h", other, points + step * 4779, 1)
        self.assertEqual(nk.decal_state(nk.LO_BODY, bytes(other)), "foreign")                     # straight coordinates, but a moved point is not ours


if __name__ == "__main__":
    unittest.main()
