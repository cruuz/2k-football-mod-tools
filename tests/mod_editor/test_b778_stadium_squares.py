"""b778 sd1: the stadium bugs from a game of 2026-10-21.

* The black squares in the crowd (EverBank, Gillette, AT&T, MetLife ...) were the stadium models' vomitory portals: a
  2.4 x 2.2 m flat dark quad standing in the seating every 24 to 26 m. No model draws them now; the only portal-material
  quad left is Highmark's players' tunnel mouth at field level.
* The Raymond James clock floating mid-facade was one of the four 2004 suite-fascia game clocks (retail shape
  group208, each on a small dark housing quad) that the 2016 stadium does not have; the board kit removes the clocks
  and their housings, and the game clock stays on the two end-zone boards.
"""
import importlib
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mod_editor.core import nfl2k5_board_kit as bk  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"
MODELS = ("allegiant", "att", "everbank", "gillette", "hard_rock", "highmark", "lambeau", "levis", "lucas_oil",
          "mercedes_benz", "metlife", "sofi", "state_farm", "usbank")
#: a portal-material quad below this height (metres) is a field-level tunnel mouth, not an opening in the seating
FIELD_LEVEL = 4.0


def portal_points(model):
    """Every vertex (metres) a ``*_portal`` material draws in a built model."""
    out = []
    for mesh in model.meshes.values():
        for material, strips in mesh.groups.items():
            if material.endswith("_portal"):
                out += [mesh.P[i] for strip in strips for i in strip]
    return np.array(out, dtype=float).reshape(-1, 3)


class NoPortalsInTheSeating(unittest.TestCase):
    def test_no_model_draws_a_portal_in_the_stands(self):
        for name in MODELS:
            with self.subTest(model=name):
                module = importlib.import_module(f"mod_editor.core.nfl2k5_{name}_model")
                pts = portal_points(module.build())
                high = pts[pts[:, 1] > FIELD_LEVEL] if len(pts) else pts
                if name == "usbank":                 # b81: its openings are measured stairways that lie in the aisles; checked below
                    continue
                self.assertEqual(len(high), 0, f"{name}: {len(high)} portal vertices up in the stands")

    def test_the_usbank_stair_openings_lie_in_the_aisles(self):
        """b81: the 2026 photographs show stairways going down in the aisles. Each lies on the rows' own slope under a concrete head;
        none is an upright dark square standing in the crowd."""
        from mod_editor.core import nfl2k5_usbank_model as um
        seen = 0
        for mesh in um.build().meshes.values():
            for strip in mesh.groups.get("usb_portal", ()):
                P = np.array([mesh.P[i] for i in strip])
                if P[:, 1].max() <= FIELD_LEVEL + 1.5 and P[:, 1].min() <= 0.01:
                    continue                             # a tunnel at the field
                seen += 1
                plan = np.linalg.norm(np.ptp(P[:, [0, 2]], axis=0))
                self.assertLess(np.ptp(P[:, 1]), 0.75 * plan)
        self.assertGreater(seen, 40)

    def test_the_levis_entrances_are_lit_stair_wells(self):
        """b81: Levi's draws its real entrances as built stair wells. Their back wall shows a lit concourse, no black square."""
        from PIL import Image
        from mod_editor.core import nfl2k5_levis_model as lv
        groups = [mesh.groups for mesh in lv.build().meshes.values() if "lv_entry" in mesh.groups]
        self.assertTrue(groups)
        for group in groups:
            self.assertTrue({"lv_white", "lv_soffit"} <= set(group), "an entrance without its cheeks and landing")
        art = np.asarray(Image.open(lv.ART_DIR / "lv_portal.png").convert("RGB"), dtype=float)
        self.assertGreater(float(art.mean(axis=2).min()), 60.0)  # the picture that read as black squares had 22

    def test_highmark_keeps_its_field_level_tunnel_mouth(self):
        from mod_editor.core import nfl2k5_highmark_model as hm
        pts = portal_points(hm.build())
        self.assertGreater(len(pts), 0)
        # the 2026 building: the tunnel in the north wall (3.7 m) and the two doors beside the first rows (3.85 m), nothing higher
        self.assertLessEqual(float(pts[:, 1].max()), 3.85 + 1e-6)

    def test_the_old_portal_comes_back_only_on_request(self):
        """The opening is still there for a later, better portal: ``draw`` True puts the quads back."""
        from mod_editor.core import nfl2k5_everbank_model as jx
        self.assertGreater(len(portal_points(jx.build(params={"portals": {"draw": True}}))), 0)


def _retail_stadium(name):
    from mod_editor.core import nfl2k5_modern_metlife as ml
    retail = bk.read_retail(EXTRACTED, name[:3])[name]
    chunk = ml.bundle_scenes(retail)["stadium"]
    _rec, dec = ml._scene(retail, chunk)
    return sb.parse(dec, chunk.system_bytes)


def _material_points(sc, wanted):
    """{shape name: [(material, vertex positions in metres)]} for the submeshes whose material passes ``wanted``."""
    out = {}
    for s in sc.shapes:
        if struct_kind(s) != 0x32:
            continue
        P = np.array(sb.shape_positions(s), dtype=float) / 100.0
        for sub in s.submeshes:
            name = sc.materials[sub.material].name
            if wanted(name):
                ix = sorted({i for _mode, idx in sb.decode_words(sub.words) for i in idx})
                out.setdefault(s.name, []).append((name, P[ix]))
    return out


def struct_kind(shape):
    import struct
    return struct.unpack_from("<I", shape.record, 0x84)[0]


@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class RaymondJamesFasciaClocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail_stadium("s27nd.iff")
        cls.kit = _retail_stadium("s27nd.iff")
        cls.info = bk.renovate(cls.kit, "s27")

    def test_retail_has_the_four_fascia_clocks(self):
        got = _material_points(self.retail, lambda n: n.startswith("digit_"))
        self.assertIn("group208", got)
        xs = np.concatenate([p for _n, p in got["group208"]])[:, 0]
        self.assertTrue(np.allclose(np.abs(xs), 88.08, atol=0.05))

    def test_every_digit_is_on_an_end_zone_board(self):
        got = _material_points(self.kit, lambda n: n.startswith("digit_"))
        self.assertNotIn("group208", got)
        # beta 81: the 2004 digits stood in the middle of what is now one full picture; the live ones are on the dark
        # plate at the foot of each end-zone board, in the late sign shape
        self.assertEqual(set(got), {"late_sign_name"})
        for shape, rows in got.items():
            for material, pts in rows:
                self.assertTrue(np.all(np.abs(pts[:, 2]) > 110.0), (shape, material))
        for end in (1.0, -1.0):
            there = {m for rows in got.values() for m, pts in rows if np.any(pts[:, 2] * end > 0)}
            self.assertEqual(there, {"digit_home_score_L", "digit_home_score_R", "digit_away_score_L", "digit_away_score_R",
                                     "digit_clock_1", "digit_clock_2", "digit_colen", "digit_clock_3", "digit_clock_4",
                                     "digit_playclock_L", "digit_playclock_R"})

    def test_the_clock_housings_are_gone_and_the_rest_of_the_texture_stays(self):
        def in_housing(p):
            return 87.5 <= abs(p[0]) <= 88.6 and 19.4 <= p[1] <= 21.5 and 30.0 <= abs(p[2]) <= 35.4
        before = _material_points(self.retail, lambda n: n == "stadium_lambert11ss")
        after = _material_points(self.kit, lambda n: n == "stadium_lambert11ss")
        count = lambda got: sum(int(np.sum([in_housing(p) for p in pts])) for rows in got.values() for _n, pts in rows)
        self.assertEqual(count(before), 16)    # four housing quads
        self.assertEqual(count(after), 0)
        self.assertEqual(self.info["cut"][1:], [4, 4, 44])    # four housings, then the 22 digit quads of 2004
        self.assertIn("group208", self.info["replaced"])


if __name__ == "__main__":
    unittest.main()
