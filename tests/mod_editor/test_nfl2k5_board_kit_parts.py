"""The board kit's parts (beta 81): wall pictures that read the right way round and fill a side, backwards signs turned
in place, pictures cleared only where nothing shows them, rounding that stays under a quarter of a pixel. All on small
made-up scenes; the stadiums themselves are tested with the board kit."""
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_board_kit as bk  # noqa: E402
from mod_editor.core import nfl2k5_board_kit_parts as parts  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402
from mod_editor.core import nfl2k5_sofi_model as sm  # noqa: E402
from mod_editor.core import nfl2k5_stadium_texture_writer as stw  # noqa: E402


def template():
    rec = bytearray(0x100)
    regs = [2] * 16
    regs[0], regs[1], regs[3], regs[6] = 0x32, 0x00080115, 0x140, 0x00040121
    struct.pack_into("<16I", rec, 0x84, *regs)
    struct.pack_into("<2H", rec, 0xC4, 12, 10)
    return sb.Shape(rec, "template", [sb.Transform(bytearray(0x70), None)], [sb.Submesh(bytearray(0x80), b"")], [None] * 8)


def texture(seed=1, side=64):
    rec = bytearray(0x20)
    struct.pack_into("<I", rec, 0x0C, 0x29)
    rgba = np.random.RandomState(seed).randint(0, 255, (side, side, 4)).astype(np.uint8)
    rgba[:, :, 3] = 255
    return sb.p8_texture(sb.Texture(rec, b"", b""), rgba)


def quad(name, corners, uv, material=0, colour=(100, 110, 120, 255)):
    words = sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices([[0, 1, 2], [0, 2, 3]]))
    return sb.static_shape(template(), name, [[v * 100.0 for v in p] for p in corners], [colour] * 4, uv, [(material, words)])


def scene(shapes, textures=1, materials=("wall",)):
    tex = [texture(k + 1) for k in range(textures)]
    mats = [sb.Material(bytearray(0x80), n, min(k, textures - 1), None) for k, n in enumerate(materials)]
    return sb.Scene("t", tex, mats, [], list(shapes), [])


def uvs(shape):
    su, sv, ou, ov = struct.unpack_from("<4f", shape.record, 0x30)
    raw = np.frombuffer(shape.streams[1], np.uint8).reshape(-1, 10)[:, 4:8].copy().view("<i2") / 32767.0
    return raw * [su, sv] + [ou, ov]


def kit(sc, **spec):
    k = parts.Kit(sc, spec, None, None)
    k.template = template()
    return k


class Walls(unittest.TestCase):
    def wall(self, side):
        """a 40 m wall, 2 m high, on one side of the field"""
        ends = {"n": ((-20, -60), (20, -60)), "s": ((-20, 60), (20, 60)), "e": ((40, -20), (40, 20)), "w": ((-40, -20), (-40, 20))}
        (x0, z0), (x1, z1) = ends[side]
        return quad("wall_" + side, [(x0, 0, z0), (x1, 0, z1), (x1, 2, z1), (x0, 2, z0)], [(0, 1), (1, 1), (1, 0), (0, 0)])

    def test_the_picture_reads_left_to_right_from_the_field_and_fills_the_side(self):
        # what is on the right hand of someone on the field who looks at that wall (x east, z south, y up)
        right = {"n": (1, 0), "s": (-1, 0), "e": (0, 1), "w": (0, -1)}
        for side, facing in (("n", [0, -1]), ("s", [0, 1]), ("e", [1, 0]), ("w", [-1, 0])):
            sc = scene([self.wall(side)], materials=("wall", "art"))
            e = {"name": "bk_wall", "from": ["wall"], "material": "art", "y": [0, 2], "facing": facing, "u_m": 22, "box": {}}
            shape, info = kit(sc).wrap(e, bk._in_box, bk._triangles, sm._vertices)
            P, T = np.array(sb.shape_positions(shape)) / 100.0, uvs(shape)
            along = P[:, 0] * right[side][0] + P[:, 2] * right[side][1]
            order = np.argsort(along)
            self.assertTrue((np.diff(T[order, 0]) > -1e-3).all(), side)
            self.assertAlmostEqual(float(np.ptp(T[:, 0])), 2.0, places=2)              # two whole pictures, no cut word
            self.assertTrue(np.allclose(T[P[:, 1] > 1, 1], 0.0, atol=1e-3), side)       # its top edge is at the top
            self.assertEqual(sc.shapes[0].submeshes, [])                                 # the old wall is not drawn too

    def test_a_word_stands_only_where_its_run_is_and_the_rest_is_plain(self):
        sc = scene([self.wall("n")], materials=("wall", "art", "plain"))
        e = {"name": "bk_wall", "from": ["wall"], "material": "art", "plain": "plain", "y": [0, 2], "v": [0.1, 0.4], "u_m": 40,
             "facing": [0, -1], "box": {}, "runs": [[5, 15, 0.0, 0.25], [20, 30, 0.5, 0.75]]}
        shape, _info = kit(sc).wrap(e, bk._in_box, bk._triangles, sm._vertices)
        P, T = np.array(sb.shape_positions(shape)) / 100.0, uvs(shape)
        area = {}
        for sub in shape.submeshes:
            name = sc.materials[sub.material].name
            for t in bk._triangles(sub.words):
                a, b, c = (P[i] for i in t)
                area[name] = area.get(name, 0.0) + np.linalg.norm(np.cross(b - a, c - a)) / 2
                m = [P[i][0] + 20 for i in t]                                            # metres from the left end
                run = [r for r in e["runs"] if r[0] - 1e-3 <= min(m) and max(m) <= r[1] + 1e-3]
                self.assertEqual(bool(run), name == "art")
                for i, x in zip(t, m):
                    if run:
                        r = run[0]
                        self.assertAlmostEqual(T[i][0], r[2] + (x - r[0]) / (r[1] - r[0]) * (r[3] - r[2]), places=2)
                        self.assertTrue(0.099 <= T[i][1] <= 0.401)
        self.assertAlmostEqual(area["art"], 40.0, places=2)                              # nothing lost, nothing drawn twice
        self.assertAlmostEqual(area["plain"], 40.0, places=2)

    def test_runs_without_a_plain_material_are_an_error(self):
        sc = scene([self.wall("n")], materials=("wall", "art"))
        with self.assertRaises(sb.ScneBuildError):
            kit(sc).wrap({"name": "bk_wall", "from": ["wall"], "material": "art", "y": [0, 2], "u_m": 40, "facing": [0, -1],
                          "box": {}, "runs": [[5, 15, 0, 1]]}, bk._in_box, bk._triangles, sm._vertices)

    def test_a_wall_that_is_not_there_is_an_error(self):
        sc = scene([self.wall("n")], materials=("wall", "art"))
        with self.assertRaises(sb.ScneBuildError):
            kit(sc).wrap({"name": "bk_wall", "from": ["wall"], "material": "art", "y": [0, 2], "facing": [0, 1], "u_m": 22,
                          "box": {"z": [50, 90]}}, bk._in_box, bk._triangles, sm._vertices)


class Turn(unittest.TestCase):
    def test_a_sign_turns_left_to_right_about_its_own_middle(self):
        q = quad("sign", [(0, 0, 0), (4, 0, 0), (4, 1, 0), (0, 1, 0)], [(0.2, 0.9), (0.6, 0.9), (0.6, 0.5), (0.2, 0.5)])
        before = uvs(q)
        sc = scene([q])
        kit(sc, turn=[{"shape": "sign", "materials": ["wall"]}]).turn(bk._in_box, bk._triangles)
        after = uvs(q)
        self.assertTrue(np.allclose(after[:, 0], 0.8 - before[:, 0], atol=1e-3))
        self.assertTrue(np.allclose(after[:, 1], before[:, 1], atol=1e-6))

    def test_it_names_a_shape_that_does_not_draw_the_sign(self):
        sc = scene([quad("sign", [(0, 0, 0), (4, 0, 0), (4, 1, 0), (0, 1, 0)], [(0, 1), (1, 1), (1, 0), (0, 0)])])
        with self.assertRaises(sb.ScneBuildError):
            kit(sc, turn=[{"shape": "sign", "materials": ["other"]}]).turn(bk._in_box, bk._triangles)


class Repaint(unittest.TestCase):
    def sheet(self, side=64):
        new = np.zeros((side, side, 4), np.uint8)
        new[8:24, 16:48] = (200, 30, 40, 255)
        return new

    def test_only_the_opaque_part_of_the_new_picture_lands_on_the_sheet(self):
        sc = scene([], materials=("LIGHT_ad01",))
        k = kit(sc, repaint=[{"material": "ad01", "png": "x.png"}])                      # some stadiums name it LIGHT_...
        k.art, before, size = (lambda name: self.sheet()), k._picture(0).astype(int), len(sc.textures[0].pixels)
        k.repaint()
        after = k._picture(0).astype(int)
        self.assertTrue((np.abs(after[8:24, 16:48, :3] - [200, 30, 40]) <= 12).all())
        rest = np.ones((64, 64), bool)
        rest[8:24, 16:48] = False
        self.assertLess(np.abs(after[rest] - before[rest]).mean(), 12)                   # one palette more, the same picture
        self.assertEqual(len(sc.textures[0].pixels), size)

    def test_a_picture_of_another_size_or_an_empty_one_is_an_error(self):
        for new in (self.sheet(32), np.zeros((64, 64, 4), np.uint8)):
            k = kit(scene([], materials=("ad01",)), repaint=[{"material": "ad01", "png": "x.png"}])
            k.art = lambda name, new=new: new
            with self.assertRaises(sb.ScneBuildError):
                k.repaint()


class Smaller(unittest.TestCase):
    def levels(self, t):
        out, at = [], 0
        for k in range(t.mips):
            w, h = max(t.width >> k, 1), max(t.height >> k, 1)
            out.append(np.frombuffer(stw.unswizzle_2d(t.pixels[at:at + w * h], w, h, 1), np.uint8).reshape(h, w))
            at += w * h
        return out

    def test_only_what_nothing_shows_is_cleared_at_every_size(self):
        q = quad("sign", [(0, 0, 0), (4, 0, 0), (4, 1, 0), (0, 1, 0)], [(0.0, 0.25), (0.5, 0.25), (0.5, 0.0), (0.0, 0.0)])
        sc = scene([q])
        old = sc.textures[0]
        self.assertEqual(kit(sc, reduce={"clear_unused": True}).reduce(), 1)
        new = sc.textures[0]
        self.assertEqual((new.palette, new.record, len(new.pixels)), (old.palette, old.record, len(old.pixels)))
        for k, (a, b) in enumerate(zip(self.levels(old), self.levels(new))):
            h, w = a.shape
            shown = np.zeros((h, w), bool)
            shown[:-(-h // 4), :-(-w // 2)] = True
            rim = np.zeros((h, w), bool)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    rim |= np.roll(np.roll(shown, dy, 0), dx, 1)
            self.assertTrue((a[rim] == b[rim]).all(), f"size {k}")
        self.assertEqual(len(np.unique(self.levels(new)[0][24:56, 40:56])), 1)          # the far part is one value

    def test_a_repeated_picture_keeps_every_part(self):
        q = quad("wall", [(0, 0, 0), (40, 0, 0), (40, 2, 0), (0, 2, 0)], [(0, 1), (10, 1), (10, 0), (0, 0)])
        sc = scene([q])
        old = sc.textures[0].pixels
        kit(sc, reduce={"clear_unused": True}).reduce()
        self.assertEqual(sc.textures[0].pixels, old)

    def test_pictures_the_game_changes_are_left_alone(self):
        q = quad("clock", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 0.1), (0.1, 0.1), (0.1, 0), (0, 0)])
        for name in ("digit_clock_M", "jumbo_tron", "crowd"):
            sc = scene([q], materials=(name,))
            self.assertIsNone(kit(sc).drawn_part(0))
            self.assertEqual(kit(sc, reduce={"clear_unused": True}).reduce(), 0)

    def test_rounding_stays_under_a_quarter_pixel_and_a_quarter_centimetre(self):
        q = quad("sign", [(0.00123, 0, 0), (4.4321, 0, 0), (4.4321, 1.2345, 0), (0.00123, 1.2345, 0)],
                 [(0, 1), (3, 1), (3, 0), (0, 0)], colour=(101, 99, 250, 255))
        P, T = np.array(sb.shape_positions(q)), uvs(q)
        sc = scene([q])
        self.assertEqual(kit(sc).compact({"grid_cm": 0.5, "colour": 8, "uv": 8}), 1)
        self.assertLessEqual(np.abs(np.array(sb.shape_positions(q)) - P).max(), 0.2501)
        self.assertLessEqual(np.abs(uvs(q) - T).max() * 64, 0.2501)
        c = np.frombuffer(q.streams[1], np.uint8).reshape(-1, 10)[:, :4]
        self.assertTrue((np.abs(c[:, :3].astype(int) - [[250, 99, 101]]) <= 5).all() and (c[:, 3] == 255).all())


if __name__ == "__main__":
    unittest.main()
