"""beta 81: the indoor practice hall (nfl2k5_practice_hall). Offline only: nothing here is an in-game result."""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mod_editor.core import mod_build, nfl2k5_practice_field_model as pf, nfl2k5_practice_hall as hall

EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION") or ROOT / "extracted") / "ESPN NFL 2K5 (USA)"


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = hall.build()

    def points(self):
        return np.concatenate([np.asarray(m.P, float).reshape(-1, 3) for k, m in self.model.meshes.items() if len(m.P) and k != "ph_outside"])

    def test_everything_is_inside_the_walls_and_nothing_stands_on_the_field(self):
        p, h = self.points(), hall.PARAMS
        self.assertLessEqual(abs(p[:, 0]).max(), h["x"] + 0.2)
        self.assertLessEqual(abs(p[:, 2]).max(), h["z"] + 0.4)      # half of a corner column stands behind the end wall
        self.assertLessEqual(p[:, 1].max(), h["ridge"] + 0.1)
        on_field = p[(abs(p[:, 0]) < 24.4) & (abs(p[:, 2]) < 54.9)]
        self.assertGreater(on_field[:, 1].min(), 15.0)              # only the roof, its lights and its fans

    def test_the_roof_and_the_walls_show_only_their_inner_side(self):
        """Every face of the roof and the walls looks into the hall, every face of the dark shell away from it (its wide box
        looks back), and the order of the corners agrees with that: that order is what the console goes by."""
        middle = np.array([0.0, 8.0, 0.0])
        for name, way in (("ph_roof", 1), ("ph_outside", 0)):
            mesh = self.model.meshes[name]
            P, N = np.asarray(mesh.P, float), np.asarray(mesh.N, float)
            for mat, strips in mesh.groups.items():
                for strip in strips:
                    for k in range(len(strip) - 2):
                        a, b, c = strip[k:k + 3] if k % 2 == 0 else (strip[k + 1], strip[k], strip[k + 2])
                        n = np.cross(P[b] - P[a], P[c] - P[a])
                        if np.linalg.norm(n) < 1e-6:
                            continue
                        self.assertGreater(n @ N[a], 0, (name, mat))
                        if mat in ("hall_deck", "hall_night"):
                            far = abs(P[a]).max() > 100
                            self.assertGreater((middle - P[a]) @ N[a] * (1 if way or far else -1), 0, (name, mat))

    def test_every_material_has_its_own_picture_and_none_comes_from_outside(self):
        used = {mat for m in self.model.meshes.values() for mat in m.groups}
        self.assertLessEqual(used - {"jumbo_tron"}, set(hall.MATERIALS))
        self.assertFalse([k for k, _c in hall.MATERIALS.values() if k.startswith("city:")])
        for key, rgba in hall.textures().items():
            self.assertEqual(rgba.shape[2], 4, key)

    def test_the_light_is_even_and_has_no_side(self):
        n = 41
        x = np.linspace(-40, 40, n)
        floor = np.stack([x, np.zeros(n), np.zeros(n)], 1)
        up = np.tile([0.0, 1.0, 0.0], (n, 1))
        c = hall.light("hall_track", floor, up, "d", "d")[:, :3].astype(int)
        self.assertLessEqual(c.max() - c.min(), 4)
        wall = np.array([[50.0, 6, 0], [-50.0, 6, 0]]), np.array([[-1.0, 0, 0], [1.0, 0, 0]])
        a, b = hall.light("hall_panel", *wall, "d", "d")
        self.assertEqual(a.tolist(), b.tolist())

    def test_the_option(self):
        on = {k: v[hall.BUILD_KEY] for k, v in mod_build.PRESETS.items()}
        self.assertEqual([k for k, v in on.items() if v], ["softdrink_experimental"])
        self.assertIn("Outdoor practice sometimes has rain, which affects play like in a game", hall.HELP_TEXT)
        self.assertLessEqual(len(hall.BUILD_CAPTION), 60)


@unittest.skipUnless(EXTRACTION.is_dir(), "needs the retail extraction (NFL2K5_RETAIL_EXTRACTION)")
class Bundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_sofi_model as sofi
        cls.sofi, cls.interior = sofi, sofi.read_interior(EXTRACTION)
        cls.retail = pf.read_retail(EXTRACTION)[hall.SOURCE_BUNDLE]
        cls.bundle, cls.info = hall.compose(cls.retail, cls.interior)

    def test_it_loads_like_the_games_own_practice_bundle(self):
        ml = pf.sm._ml()
        tx = ml._tools()[0]
        a, b = (tx.parse_chunks(d, allow_trailing=True) for d in (self.retail, self.bundle))
        self.assertEqual(len(self.bundle), len(self.retail))
        self.assertEqual([c.kind for c in a], [c.kind for c in b])
        self.assertLessEqual(sum(self.info["model"][k] for k in ("system", "video")), sum(self.info["retail"]))
        self.assertLessEqual(sum(c.system_bytes + c.video_bytes for c in b), sum(c.system_bytes + c.video_bytes for c in a))

    def test_what_closes_the_hall_stands_in_the_one_sided_scene(self):
        ml, sb = pf.sm._ml(), pf.sb
        found = {}
        for name in ("stadium", "cityscape"):
            chunk = ml.bundle_scenes(self.bundle)[name]
            found[name] = sb.parse(ml._scene(self.bundle, chunk)[1], chunk.system_bytes)
        names = {k: [n.name for n in sc.nodes] for k, sc in found.items()}
        self.assertEqual(names["cityscape"], list(hall.APART))
        self.assertFalse(set(names["stadium"]) & set(hall.APART))
        for m in found["cityscape"].materials:
            self.assertTrue(struct.unpack_from("<I", m.record, 0x60)[0] & ~0xF0FFFFFF, m.name)      # the bits the game clears in the stadium scene only

    def test_the_field_carries_no_mark(self):
        ml = pf.sm._ml()
        chunk = ml.bundle_scenes(self.bundle)["field"]
        rec, dec = ml._scene(self.bundle, chunk)
        self.assertTrue(pf.field_midfield_is_empty(rec, dec))
        rows = ml.texture_rows(rec)
        for name in (*pf.CLEARED, pf.MIDFIELD):
            self.assertEqual(int(ml.read_p8(dec, chunk.system_bytes, rows[name])[0][..., 3].max()), 0, name)
        for name in pf.ENDZONE_TEXTURES:
            picture = ml.read_p8(dec, chunk.system_bytes, rows[name])[0][..., :3].astype(float)
            self.assertLess(picture.std(axis=(0, 1)).max(), 16, name)

    def test_the_benches_carry_todays_gear(self):
        """The step that paints it is over when this file comes onto the disc (old gear seen by the gear check, 12/24)."""
        from mod_editor.core import nfl2k5_historic_styles as styles, nfl2k5_shield_everywhere as everywhere
        document = everywhere.table()
        places = [(int(c), [k for k in keys if k.startswith("gear_")])
                  for c, keys in document["files"][str(styles.name_id(hall.SOURCE_BUNDLE))].items()]
        states = {k: v for _s, _e, seen in everywhere._look(self.bundle, places, document) for k, v in seen.items()}
        self.assertEqual(sorted(states), self.info["gear"])
        self.assertEqual({k.split("_")[1] for k in states}, {"cooler", "cups", "jug", "towels"})
        self.assertEqual(set(states.values()), {"applied"})

    def test_the_helmets_reflect_an_interior(self):
        tx = pf.sm._ml()._tools()[0]
        chunk, decoded, _texture = self.sofi.reflection_chunk(self.bundle)
        self.assertEqual(decoded, self.interior)


if __name__ == "__main__":
    unittest.main()
