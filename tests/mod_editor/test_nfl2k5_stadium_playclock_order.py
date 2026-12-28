"""The native tens material must appear left of ones at both end walls."""
import importlib
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_scne_builder as sb


MODELS = ('sofi', 'att', 'highmark', 'levis', 'allegiant', 'mercedes_benz',
          'usbank', 'lucas_oil', 'state_farm', 'hard_rock', 'gillette', 'lambeau', 'everbank')


#: b81: rebuilt from photographs, with each clock at the size and place of the building's own (digits 0.6 to 0.7 as wide as tall)
REBUILT = ('att', 'highmark', 'levis', 'lucas_oil', 'state_farm', 'hard_rock', 'everbank')
#: its clocks stand on the end walls of its own model (height and depth are read from it), at the game's old size
OWN_WALLS = ('mercedes_benz',)


def fixture(pairs=2):
    record = bytearray(0x100)
    struct.pack_into('<4f', record, 0x30, 1., 1., 0., 0.)
    struct.pack_into('<I', record, 0x44, 2)
    struct.pack_into('<H', record, 0x4c, pairs * 8)
    struct.pack_into('<HH', record, 0xc4, 12, 10)
    for index, value in ((0, 0x32), (1, 0x80115), (3, 0x140), (6, 0x40121)):
        struct.pack_into('<I', record, 0x84 + index * 4, value)
    subs = []
    for material in range(2):
        sub = bytearray(0x80)
        struct.pack_into('<H', sub, 0, material)
        subs.append(sb.Submesh(sub, sb.encode_words(sb.QUADS, range(material * pairs * 4, (material + 1) * pairs * 4))))
    uv = b''.join(struct.pack('<4B3h', 255, 255, 255, 255, u, v, 0)
                  for _ in range(pairs * 2) for u, v in ((0, 256), (0, 0), (256, 256), (256, 0)))
    shape = sb.Shape(record, 'digits', [], subs, [bytes(pairs * 8 * 12), uv] + [None] * 6)
    materials = [SimpleNamespace(name='digit_playclock_' + side) for side in ('L', 'R')]
    sc = SimpleNamespace(materials=materials, shapes=[shape], shape=lambda name: shape)
    zero = np.zeros(3)
    frame = dict(centre=zero, right=np.array([1., 0., 0.]), face=np.array([0., 0., 1.]),
                 width=20., height=10., panels=[zero, zero], wing=(10., 8.), feed=False, angle=0.,
                 panel_top_left=zero, t=np.array([1., 0., 0.]), n=np.array([0., 0., 1.]))
    model = SimpleNamespace(p=dict(loop=dict(L=70., zn=70., zs=70., ze=70., zw=70.),
                                   screen=dict(outer=10.), board=dict(bottom=10., end_h=10., side_w=20.),
                                   boards=dict(panel_w=4.), halo=dict(h=10.)),
                            board_frames=[frame, frame], halo_frames=[frame, frame],
                            screen_point=lambda *args: (zero, frame['face'], frame['right']))
    return shape, sc, model


class PlayClockOrderTests(unittest.TestCase):
    def check_walls(self, shape, sc, measured=False):
        positions = np.frombuffer(shape.streams[0], dtype='<f4').reshape(-1, 3)
        centres, widths = {}, {}
        for sub in shape.submeshes:
            name = sc.materials[sub.material].name
            ids = sorted({i for _, indices in sb.decode_words(sub.words) for i in indices})
            for start in range(0, len(ids), 4):
                points = positions[ids[start:start + 4]]
                centre = points.mean(axis=0)
                if abs(centre[2]) < 5000:
                    continue
                zs = 1 if centre[2] > 0 else -1
                centres[name, zs] = float(centre @ np.array([-zs, 0., 0.]))
                wide, tall = float(np.ptp(points[:, 0])), float(np.ptp(points[:, 1]))
                if measured:
                    self.assertGreater(wide / tall, 0.55)
                    self.assertLess(wide / tall, 0.75)
                    self.assertGreater(tall, 75.)
                    widths[name, zs] = wide
                else:
                    self.assertAlmostEqual(wide, 150., places=3)
                    self.assertAlmostEqual(tall, 220., places=3)
                u = np.array([struct.unpack_from('<h', shape.streams[1], i * 10 + 4)[0]
                              for i in ids[start:start + 4]])
                glyph_right = points[u > u.mean()].mean(0) - points[u < u.mean()].mean(0)
                self.assertGreater(float(glyph_right @ np.array([-zs, 0., 0.])), 0.,
                                   'each glyph must remain unmirrored')
        for zs in (1, -1):
            if measured:                # tens left of ones, side by side, not on top of each other
                gap = centres['digit_playclock_R', zs] - centres['digit_playclock_L', zs]
                self.assertGreaterEqual(gap, widths['digit_playclock_L', zs])
                self.assertLess(gap, 1.6 * widths['digit_playclock_L', zs])
                continue
            self.assertAlmostEqual(centres['digit_playclock_L', zs], -90., places=3)
            self.assertAlmostEqual(centres['digit_playclock_R', zs], 90., places=3)

    def test_every_stadium_compiler_uses_tens_then_ones(self):
        for name in MODELS:
            with self.subTest(model=name):
                module = importlib.import_module('mod_editor.core.nfl2k5_' + name + '_model')
                shape, scene, model = fixture()
                before_uv = shape.streams[1]
                module.adjust_digits(shape, scene, module.build() if name in REBUILT + OWN_WALLS else model)
                self.check_walls(shape, scene, name in REBUILT)
                self.assertEqual(shape.streams[1], before_uv)

    def test_metlife_board_clocks_and_endwall_clocks(self):
        """MetLife's play clocks stand in their boxes on the end walls: tens left of ones as the field sees them,
        and no digit mirrored."""
        from mod_editor.core import nfl2k5_metlife_model as module
        _, scene, _model = fixture()
        for venue in ('s18', 's19'):
            model = module.build(venue)
            _, scene, _model = fixture()
            scene.materials += [SimpleNamespace(name=n) for n in (
                'digit_home_score_L', 'digit_home_score_R', 'digit_away_score_L', 'digit_away_score_R', 'digit_colen',
                'digit_clock_1', 'digit_clock_2', 'digit_clock_3', 'digit_clock_4')]
            scene.material_index = lambda name, scene=scene: [q.name for q in scene.materials].index(name)
            module.adjust_kept(scene, model, {})
            shape = scene.shapes[0]
            positions = np.frombuffer(shape.streams[0], dtype='<f4').reshape(-1, 3) / 100.
            self.assertEqual(len(model.play_clocks), 2)
            for centre, right, normal in model.play_clocks:
                self.assertLess(float(normal @ centre), 0., 'the box faces the field')
                seen = {}
                for sub in shape.submeshes:
                    ids = sorted({i for _, q in sb.decode_words(sub.words) for i in q})
                    for start in range(0, len(ids), 4):
                        quad = ids[start:start + 4]
                        points = positions[quad]
                        if np.linalg.norm(points.mean(0) - centre) > 2.:
                            continue
                        name = scene.materials[sub.material].name
                        seen[name] = float((points.mean(0) - centre) @ right)
                        width = [struct.unpack_from('<h', shape.streams[1], i * 10 + 4)[0] for i in quad]
                        glyph = points[np.array(width) > np.mean(width)].mean(0) - points[np.array(width) < np.mean(width)].mean(0)
                        self.assertGreater(float(glyph @ right), 0., 'no digit is mirrored')
                self.assertLess(seen['digit_playclock_L'], seen['digit_playclock_R'])
                # read from the field, the viewer's right is up x (toward the viewer)
                self.assertGreater(float(np.cross((0., 1., 0.), normal) @ right), 0.99)

    def test_donors_with_three_or_four_pairs_keep_every_clock_in_order(self):
        for name, pairs in (('lucas_oil', 3), ('everbank', 3), ('hard_rock', 4)):
            with self.subTest(model=name):
                module = importlib.import_module('mod_editor.core.nfl2k5_' + name + '_model')
                shape, scene, model = fixture(pairs)
                module.adjust_digits(shape, scene, module.build() if name in REBUILT else model)
                self.check_walls(shape, scene, name in REBUILT)
                self.assertEqual(shape.vertex_count, pairs * 8)


if __name__ == '__main__':
    unittest.main()
