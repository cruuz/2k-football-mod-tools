"""b81 (12/22): the stadium light's shipped form (a grey PNG and a JSON list per stadium, calculated light only) and the chain
that lets a rebuilt stadium recognise its own scene on the finished disc. No disc is needed."""
import importlib.util
import json
import re
import struct
import os
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mod_editor.core import mod_build, nfl2k5_model_fan_art as fans, nfl2k5_modern_venues_2026 as mv, nfl2k5_stadium_light as sl  # noqa: E402
from tests.mod_editor.official_marks_fixture import requires_real_pack

needs_numba = unittest.skipUnless(importlib.util.find_spec("numba"), "needs numba")


@needs_numba
class NightSigns(unittest.TestCase):
    def test_what_glows_in_the_games_own_night_file_keeps_its_light(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        names = [("concrete", 100, 20), ("tower_sign", 240, 60), ("people", 240, 20), ("rail01", 240, 20), ("low_sign", 240, 2),
                 ("ml_louvre", 240, 40), ("bk_ledart", 240, 20), ("half_lit", 150, 30)] + [("beam", 110, 30)] * 12
        points = np.array([[i, y + k, 0.] for i, (_n, _l, y) in enumerate(names) for k in range(3)])
        colours = np.array([[light] * 4 for _n, light, _y in names for _k in range(3)], np.uint8)
        parts = [types.SimpleNamespace(material=n, shape="g", tris=[[3 * i, 3 * i + 1, 3 * i + 2]]) for i, (n, _l, _y) in enumerate(names)]
        with mock.patch.object(bake.sl, "read_colours", return_value=colours):
            kept = bake.glows((None, None, points, None, parts))
        self.assertEqual({p.material for p in parts if kept[p.tris[0]].any()}, {"tower_sign", "bk_ledart"})

    def test_letters_of_another_colour_at_night(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        points = np.array([[0, 40, 0], [1, 41, 0], [2, 42, 0]], float)
        part = types.SimpleNamespace(material="ne_letters", shape="bk_letters", tris=np.array([[0, 1, 2]]))
        scene = (None, None, points, None, [part])
        with mock.patch.object(bake.sl, "read_colours", return_value=np.array([[232, 219, 219, 255]] * 3, np.uint8)):
            lit = {who: bake.lit_letters(scene, np.zeros((3, 3)), who)[0].round().tolist() for who in ("s16", "s10", None)}
        self.assertEqual(lit, {"s16": [116, 160, 248], "s10": [219, 219, 232], None: [219, 219, 232]})

    def test_signs_lit_only_at_night(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        points = np.array([[0, 40, 0], [1, 41, 0], [2, 42, 0]], float)
        for venue, name, night in (("s15", "usb_header", [150, 153, 166]), ("s01", "mb_sign", [232, 232, 232])):
            part = types.SimpleNamespace(material=name, shape="signs", tris=np.array([[0, 1, 2]]))
            with mock.patch.object(bake.sl, "read_colours", return_value=np.full((3, 4), 90, np.uint8)):
                lit = {who: bake.lit_letters((None, None, points, None, [part]), np.full((3, 3), 40.), who)[0].tolist() for who in (venue, None)}
            self.assertEqual(lit, {venue: night, None: [40, 40, 40]})

    def test_lamps_light_the_field_evenly_and_the_sun_keeps_its_shade(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        rows, columns = sl.TURF_ROWS, sl.TURF_COLUMNS
        lamps = np.repeat(1 - .6 * np.abs(np.linspace(-1, 1, rows))[:, None], columns, 1)[:, :, None] * np.ones(3)      # dark ends
        even = (lamps[:, :, 0] * bake.even_lamps(lamps))[7:-7]                         # goal line to goal line and the end zones
        self.assertGreater((even / np.percentile(even, 92)).min() ** (1 / 2.2), .94)
        self.assertLessEqual(bake.even_lamps(lamps).min(), 1.001)
        sun = np.zeros_like(lamps)
        sun[:, :40] = 3.0                                                               # half the field in the sun
        light = (lamps + sun)[:, :, 0] * bake.even_lamps(lamps + sun, sun)
        self.assertLess(light[82, 60] / light[82, 20], .3)
        gap = lamps.copy()
        gap[80:83] *= .3                                                                # a truss: gone under white film only
        soft, hard = (gap[:, :, 0] * bake.even_lamps(gap, None, s) for s in (True, False))
        self.assertGreater(soft[81, 40], 1.5 * hard[81, 40])
        points = np.array([[0, 0, -200.], [0, 0, 0], [-200., 0, 0]])
        factor = np.arange(rows * columns, dtype=float).reshape(rows, columns)
        self.assertEqual(bake.on_field(factor, points).tolist(), [factor[0, 40], factor[82, 40], factor[82, 0]])

    def test_a_white_roof_does_not_turn_green(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        lit = bake.colours(np.array([[.05, .12, .05]]), np.array([True]), np.array([0]), "nd", "stadium", None, False, 1., False, False)
        self.assertLessEqual(lit[0, 1], 1.031 * max(lit[0, 0], lit[0, 2]))


@needs_numba
class DoubleWalls(unittest.TestCase):
    """A wall without thickness, front and back in one plane: the game draws both, so they need one light."""

    def lit(self, front, back, bend=False):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        # two panels of 8 by 4 m north of the field; the front looks at it, the back is cut along the other diagonal
        x, z = (-8., 0., 8.), (60., 60., 72. if bend else 60.)
        wall = [(a, y, b) for y in (6., 10.) for a, b in zip(x, z)]
        points = np.array(wall + wall + [(0, 0, 0), (0, 0, 4), (4, 0, 0), (30, 6, 60), (30, 10, 60), (34, 6, 60)], float)
        faces = np.array([[0, 3, 4], [0, 4, 1], [1, 4, 5], [1, 5, 2]])
        other = np.array([[6, 7, 9], [7, 10, 9], [7, 8, 10], [8, 11, 10]])
        parts = [types.SimpleNamespace(material=m, shape="g", tris=np.array(t)) for m, t in
                 (("seat_mid", [[12, 13, 14]]), ("hm_pale", faces), ("hm_pale", other), ("hm_pale", [[15, 16, 17]]))]
        light = np.repeat(np.array([*front, *back, 9, 9, 9, 50, 60, 70], float)[:, None], 3, 1)
        out, took = bake.one_wall((None, None, points, None, parts), light)
        self.assertTrue((out[12:] == light[12:]).all() and not took[12:].any())          # a floor and a single wall stay
        return bake, out[:, 0]

    def inside(self, light):
        """Largest difference of front and back in the middle of the two panels, where their diagonals cross."""
        return max(abs((light[a] + light[b] - light[c] - light[d]) / 2) for a, b, c, d in ((0, 4, 7, 9), (1, 5, 8, 10)))

    def test_the_back_takes_the_light_of_the_side_the_field_sees(self):
        front = [100, 110, 120, 104, 114, 124]
        for bend in (False, True):
            _bake, light = self.lit(front, [30] * 6, bend)
            self.assertEqual(light[:6].tolist(), front)
            np.testing.assert_allclose(light[6:12], front, atol=1e-6)

    def test_a_shadow_across_a_panel_leaves_no_step_inside(self):
        front = [200, 100, 100, 100, 100, 100]
        bake, light = self.lit(front, [30] * 6)
        np.testing.assert_allclose(light[6:12], light[:6], atol=1e-6)
        self.assertLessEqual(self.inside(light), bake.DIAGONALS / 2 + .5)
        self.assertLessEqual(np.abs(light[:6] - front).max(), 100 / 3)                   # a quarter a panel, and two share a corner
        self.assertAlmostEqual(light[:6].sum(), sum(front), places=6)                     # no lighter, no darker as a whole

    def test_only_the_walls_get_another_colour_of_the_same_table(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_stadium_light_bake as bake
        table, took = np.array([[0] * 3, [10] * 3, [100] * 3, [200] * 3]), np.array([True, True, False, True])
        got = bake.nearest(np.array([[95.] * 3, [190.] * 3, [190.] * 3, [190.] * 3]), took, table, np.array([1, 1, 1, sl.KEEP], np.uint8), 1)
        self.assertEqual(got.tolist(), [2, 3, 1, sl.KEEP])


class Tables(unittest.TestCase):
    def test_a_stored_light_reads_back(self):
        for unit, top in ((1, 255), (sl.UNIT, 65535)):
            table = np.array([[0, 0, 0], [1, 2, 3], [top, 9, 0]])
            head, body = sl.pack([0, 2, 1, 2], table, "k", dict(unit=unit))
            back, palette, indices = sl.unpack(json.loads(json.dumps(head)), body)
            self.assertEqual((palette.tolist(), indices.tolist(), back["key"]), (table.tolist(), [0, 2, 1, 2], "k"))
            with self.assertRaises(sl.StadiumLightError):
                sl.unpack(head, body[:-1])
            with self.assertRaises(sl.StadiumLightError):
                sl.unpack(head, b"\x07" * 4)

    def test_fewer_colours_keeps_hue_and_order(self):
        rng = np.random.default_rng(1)
        ramp = rng.integers(30, 220, 4000)
        red = rng.random(4000) < .1                                          # red light among neutral light of equal brightness
        rgb = np.stack([np.where(red, np.minimum(ramp + 60, 255), ramp), ramp - 20 * red, ramp - 20 * red], 1).astype(np.uint8)
        use = np.ones(4000, bool)
        use[:5] = False
        out = sl.fewer(rgb, use, 96)
        self.assertLessEqual(len(np.unique(out[use], axis=0)), 96)
        self.assertTrue((out[:5] == rgb[:5]).all())
        self.assertLessEqual(np.abs(out.astype(int) - rgb).max(), 6)
        self.assertTrue((sl.fewer(out, use, 96) == out).all())
        few = np.array([[1, 2, 3], [4, 5, 6]] * 3, np.uint8)
        self.assertTrue((sl.fewer(few, np.ones(6, bool), 2) == few).all())

    def test_sheets_are_checked(self):
        from PIL import Image
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            table = dict(venues=dict(s01={}, s02=dict(light=False)))
            with mock.patch.object(sl, "venues", lambda: table):
                self.assertEqual(sl.missing(folder), ["s01.json"])
            head, body = sl.pack([1, 1, 0], [[0, 0, 0], [9, 8, 7]], "key", dict(times="marks"))
            sheet = body.ljust(sl.SHEET_WIDTH, b"\0")
            Image.frombytes("L", (sl.SHEET_WIDTH, 1), sheet).save(folder / "s01.png")
            doc = dict(schema=sl.SCHEMA, stadium="s01", sheet_sha256=hashlib.sha256((folder / "s01.png").read_bytes()).hexdigest(),
                       layers={"s01dd.stadium": dict(head, at=0, size=3)})
            (folder / "s01.json").write_text(json.dumps(doc), encoding="utf-8")
            with mock.patch.object(sl, "venues", lambda: table):
                self.assertTrue(sl.available(folder))
            with mock.patch.object(sl, "venues", lambda: dict(venues=dict(s01=dict(full=True)))):
                self.assertEqual(sl.missing(folder), ["s01_full.json"])
            lights = sl.Lights(folder)
            self.assertEqual(lights.bundles(), ["s01dd.iff"])
            self.assertEqual(lights.get("s01dd.iff", "stadium")[2].tolist(), [1, 1, 0])
            self.assertIsNone(lights.get("s01dd.iff", "field"))
            Image.frombytes("L", (sl.SHEET_WIDTH, 1), sheet[::-1]).save(folder / "s01.png")
            with mock.patch.object(sl, "venues", lambda: table):
                self.assertEqual(sl.missing(folder), ["s01.png"])
            with self.assertRaises(sl.StadiumLightError):
                sl.Lights(folder).get("s01dd.iff", "stadium")

    def test_the_shipped_files_say_what_they_still_take_from_the_users_disc(self):
        """Every ground layer, and every stadium layer of a building that is not ours, is multiplied in the build."""
        lights = sl.Lights()
        for name in sorted(lights.names):
            head, body = lights.layer(name)
            if name.endswith(".turf"):
                self.assertEqual(len(body), sl.TURF_ROWS * sl.TURF_COLUMNS, name)
                continue
            self.assertIn(head.get("times"), ("colour",) if name.endswith(".field") else (None, "marks"), name)
            sl.unpack(head, body)
            self.assertLess(max(len(v) for v in head.values() if isinstance(v, str)), 4096, name)


def field_scene(logos, border=0.0):
    """(record, bytes) of a small field scene: grass, painted graphics with ``logos`` points behind the border's eight, ground."""
    shapes, data = [], b""
    for name, points in (("A_grass_color", [(1., 0, 1.)] * 4), ("D_graphic_overlays", [(border + k, 0, 9.) for k in range(8)] + logos),
                         ("Outside_grass", [(50. + k, 0, 50.) for k in range(6)])):
        place = len(data)
        data += b"".join(struct.pack("<3f", *q) for q in points)
        shapes.append(dict(name=name, vertex_count=len(points), attribute_descriptors=[dict(format_name="D3DCOLOR", stream_index=1, byte_offset=0)],
                           vertex_streams=[dict(offset=place, stride=12), dict(offset=len(data), stride=4)]))
        data += b"\xc8\xc8\xc8\xff" * len(points)
    return dict(name="field", shapes=shapes), data


class FieldArt(unittest.TestCase):
    """The field art step comes first and may add, move or drop logos (Minnesota's midfield logo, 12/22): the ground keeps its light."""

    def test_moved_and_added_logos_keep_the_grounds_light(self):
        old, new = field_scene([(1., 0, 2.)] * 4), field_scene([(3., 0, 4.)] * 12)
        mask, key = sl.field_points(*old)
        self.assertEqual(mask.tolist(), [False] * 4 + [True] * 8 + [False] * 4 + [True] * 6)
        light = sl.unpack(*sl.pack(np.arange(1, 15), [[k * 4] * 3 for k in range(15)], key, dict(times="colour")))
        for scene in (old, new):
            _head, _palette, index = sl.on_scene(light, *scene, "field")
            here = sl.field_points(*scene)[0]
            self.assertEqual((index[here].tolist(), set(index[~here].tolist())), (list(range(1, 15)), {sl.KEEP}))
        self.assertIsNone(sl.on_scene(light, *field_scene([], border=5.0), "field"))                  # another field: left alone
        # what the disc had on the border still counts behind moved logos
        values = np.full((len(mask), 3), .5)
        got = sl.originals(*new, *old, values)[:, 0]
        self.assertEqual(got[4:24].tolist(), [.5] * 8 + [1.0] * 12)


class KeptLight(unittest.TestCase):
    """A stadium without a new light keeps the old one by decision: named with its reason, and never a reason to stop."""

    def test_every_decision_has_its_reason_and_no_stadium_is_undecided(self):
        for venue, row in sl.venues()["venues"].items():
            if row.get("light", True) is False:
                self.assertGreater(len(row.get("why", "")), 10, venue)
            else:
                self.assertNotIn("why", row, venue)
                self.assertTrue((sl.DATA_DIR / f"{venue}.json").is_file(), venue)

    def test_the_decision_beats_files_left_behind(self):
        table = json.loads(json.dumps(sl.venues()))
        table["venues"]["s15"].update(light=False, why="switched off in this test")
        with mock.patch.object(sl, "venues", lambda: table):
            self.assertFalse([n for n in sl.Lights().bundles() if n.startswith("s15")])
            self.assertEqual(sl.kept()["s15"], "switched off in this test")
            self.assertEqual(sl.missing(), [])
        self.assertTrue([n for n in sl.Lights().bundles() if n.startswith("s15")])

    def test_a_release_build_names_them_and_goes_on(self):
        said = []
        with mock.patch.object(mod_build.build_steps, "strict", lambda: True):
            mod_build._light_fits(dict(left=[], kept={"s05": "a reason", "s28": "a reason"}), {}, lambda text, *_: said.append(text))
            with self.assertRaisesRegex(ValueError, "s07dd.iff"):
                mod_build._light_fits(dict(left=[dict(bundle="s07dd.iff", reason="other_geometry")], kept={}), {}, lambda *_: None)
        self.assertEqual(said, ["Stadium light: kept as it was at s05, s28"])


class LateSigns(unittest.TestCase):
    """A sign put up after the light was made: a shape of its own behind the others."""

    def test_shapes_behind_the_known_ones_keep_their_own_colours(self):
        (rec, decoded), sign = field_scene([(1., 0, 2.)] * 4), dict(field_scene([])[0]["shapes"][-1], name="late_sign_north")
        n = sum(v for _s, v, _p, _c in sl.colour_slots(rec))
        light = sl.unpack(*sl.pack(np.arange(n) % 9 + 1, [[k * 9] * 3 for k in range(10)], sl.geometry_key(rec, decoded), {}))
        late = {**rec, "shapes": rec["shapes"] + [sign]}
        self.assertIs(sl.on_scene(light, rec, decoded, "stadium"), light)
        index = sl.on_scene(light, late, decoded, "stadium")[2]
        self.assertEqual((index[:n].tolist(), set(index[n:].tolist())), (light[2].tolist(), {sl.KEEP}))
        self.assertEqual(len(index), n + sign["vertex_count"])
        # a newer building: the old shapes untouched, a new one behind them that is no late sign
        self.assertIsNone(sl.on_scene(light, {**rec, "shapes": rec["shapes"] + [dict(sign, name="sf_wing")]}, decoded, "stadium"))
        for other in ([sign] + rec["shapes"], rec["shapes"][:-1], rec["shapes"][:-1] + [sign]):      # in front, gone, swapped
            self.assertIsNone(sl.on_scene(light, {**rec, "shapes": other}, decoded, "stadium"))


EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"


@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class BoardHomes(unittest.TestCase):
    def test_baltimores_boards_take_their_stored_light(self):
        """Four strips more behind the boards (12/24) and the light made for the building before them no longer fitted: the
        step would have left the stadium unlit. Whoever changes a shape has to renew the light data."""
        from mod_editor.core import nfl2k5_board_kit as kit, nfl2k5_modern_metlife as ml
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(EXTRACTED)
        lights = sl.Lights()
        with ml._outer_image()(str(EXTRACTED)) as archive:
            pins = {p["name"]: p for p in mv.venues()["s02"]["bundles"]}
            for name in ("s02dd.iff", "s02nd.iff"):
                e = mv._entry(archive, pins[name])
                built, _info = kit.model_bundle(archive.read(e.virtual_offset, e.size), name)
                scene = ml._scene(built, ml.bundle_scenes(built)["stadium"])
                self.assertIsNotNone(sl.on_scene(lights.get(name, "stadium"), *scene, "stadium"), name)


@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class Covers(unittest.TestCase):
    @requires_real_pack("modern_levis")
    def test_a_cover_has_the_light_of_the_floor_it_belongs_to(self):
        """12/25: the plaza's missing corner in Santa Clara. The piece is flat, faces up, keeps the stored light valid and has
        the colour of the plaza beside it, by day and by night."""
        from mod_editor.core import nfl2k5_levis_model as levis, nfl2k5_modern_metlife as ml, nfl2k5_scne_builder as sb
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(EXTRACTED)
        lights, model = sl.Lights(), levis.build()
        cover = model.meshes[sl.COVER]
        self.assertEqual((list(model.meshes)[-1], set(cover.groups), {p[1] for p in cover.P}), (sl.COVER, {"lv_plaza"}, {levis.GRADE - 0.04}))
        with ml._outer_image()(str(EXTRACTED)) as archive:
            pins = {p["name"]: p for p in mv.venues()["s25"]["bundles"]}
            for name in ("s25dd.iff", "s25nd.iff"):
                e = mv._entry(archive, pins[name])
                retail = archive.read(e.virtual_offset, e.size)
                lit, receipt = sl.light_bundle(levis.model_bundle(retail, name, model)[0], name, lights, retail)
                self.assertEqual({r["scene"]: r["state"] for r in receipt["scenes"]}["stadium"], "applied")
                chunk = ml.bundle_scenes(lit)["stadium"]
                rec, decoded = ml._scene(lit, chunk)
                parsed, colours, k, plaza = sb.parse(decoded, chunk.system_bytes, secondary=True), sl.read_colours(rec, decoded), 0, {}
                names = {n for n, *_rest in sl.colour_slots(rec)}
                for shape in (x for x in parsed.shapes if x.name in names):
                    for sub in shape.submeshes:
                        if parsed.materials[sub.material].name == "lv_plaza":
                            v = sl._drawn(sub.words, struct.unpack_from("<H", sub.record, 0x7C)[0])
                            plaza.setdefault(shape.name == sl.COVER, set()).update(map(tuple, colours[np.array(v) + k, :3].tolist()))
                    k += shape.vertex_count
                self.assertTrue(plaza[True] and plaza[True] <= plaza[False], name)


class ShadowDepth(unittest.TestCase):
    def test_the_bands_measured_in_the_running_game(self):
        for alpha, left in ((40, .766), (80, .561), (106, .444), (140, .305), (170, .21)):
            self.assertAlmostEqual(sl.shadow_left(alpha), left, delta=.025)
        for alpha in (0, 17, 90, 204):
            self.assertAlmostEqual(float(sl.shadow_alpha(sl.shadow_left(alpha))), alpha, places=6)


class FakeDisc:
    """Two bundles of a rebuilt stadium, in a file: enough archive for the model options' questions."""
    SIZE, AT, LONG = 64, 16, 32

    def __init__(self, path):
        self.path = Path(path)
        self.entries = [types.SimpleNamespace(virtual_offset=k * self.SIZE, size=self.SIZE, name_id=k) for k in range(2)]

    def read(self, at, size):
        return self.path.read_bytes()[at:at + size]


def poke(path, bundle, text, at=0):
    data = bytearray(Path(path).read_bytes())
    at += bundle * FakeDisc.SIZE + FakeDisc.AT
    data[at:at + len(text)] = text
    Path(path).write_bytes(bytes(data))


class Chain(unittest.TestCase):
    """The chain on a disc of two bundles; ``fake`` answers like the twelve nfl2k5_*_model modules."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.disc = Path(self.folder.name) / "copy.iso"
        self.disc.write_bytes(bytes(range(128)))
        model = [mv.sha(self.disc.read_bytes()[k * 64 + 16:k * 64 + 48]) for k in range(2)]
        names = ("s99dd.iff", "s99nd.iff")
        fake = types.ModuleType("mod_editor.core.nfl2k5_fake_model")
        fake.VARIANTS = names
        fake.read_receipt = lambda source: None
        fake._venue_pins = lambda: {n: k for k, n in enumerate(names)}
        fake._entry = lambda archive, pin: archive.entries[pin]
        fake._pin = lambda name: dict(name=name, size=64, offset=16, length=32, model_sha256=model[names.index(name)])

        def bundle_state(archive, name, *, fan_receipt=None):
            pin, e = fake._pin(name), archive.entries[names.index(name)]
            have = mv.sha(archive.read(e.virtual_offset + 16, 32))
            return "applied" if fans.applied(have, pin, fan_receipt) or have == pin["model_sha256"] else "foreign"
        fake.bundle_state = bundle_state
        self.fake, self.receipt = fake, dict(schema="x")

        @contextmanager
        def image(path, **_k):
            yield FakeDisc(path)

        def save(_target, doc):
            self.receipt = json.loads(json.dumps(doc))
        for patch in (mock.patch.dict(sys.modules, {fake.__name__: fake}), mock.patch.object(fans, "MODELS", ("fake",)),
                      mock.patch.object(mv, "_outer_image", lambda: image), mock.patch.object(mv, "_save_receipt", save),
                      mock.patch.object(mv, "read_receipt", lambda source: json.loads(json.dumps(self.receipt)))):
            patch.start()
            self.addCleanup(patch.stop)

    def states(self):
        rows = fans.receipt_rows(self.disc, None)
        archive = FakeDisc(self.disc)
        return [self.fake.bundle_state(archive, n, fan_receipt=(rows.get(n) or {}).get("fan_art")) for n in self.fake.VARIANTS]

    def build(self, strict=True):
        chain = fans.Descent(self.disc, strict=strict)
        for step, text in (("stadium_light", b"light"), ("broadcast_greens", b"green")):
            chain.before(step)
            poke(self.disc, 0, text, at=8 * (step == "stadium_light"))
            chain.after(step)
        return chain

    def test_named_steps_keep_the_stadium_recognised(self):
        chain = self.build()
        self.assertEqual(self.states(), ["foreign", "applied"])              # what every finished disc said before this
        self.assertEqual(chain.finish(), {"s99dd.iff": ["stadium_light", "broadcast_greens"], "s99nd.iff": []})
        self.assertEqual(self.states(), ["applied", "applied"])

    def test_light_off_is_recognised_too(self):
        fans.Descent(self.disc, strict=True).finish()
        self.assertEqual(self.states(), ["applied", "applied"])

    def test_a_second_build_on_the_finished_disc(self):
        self.build().finish()
        disc, receipt = self.disc.read_bytes(), self.receipt["model_finished"]
        chain = self.build()                                                 # the same steps write the same bytes
        self.assertEqual(chain.finish(), {"s99dd.iff": [], "s99nd.iff": []})
        self.assertEqual(self.disc.read_bytes(), disc)
        self.assertEqual(self.states(), ["applied", "applied"])
        for name, row in self.receipt["model_finished"].items():             # still measured from the pinned model
            self.assertEqual({k: v for k, v in row.items() if k != "steps"}, {k: v for k, v in receipt[name].items() if k != "steps"})

    def test_a_later_change_is_foreign(self):
        self.build().finish()
        poke(self.disc, 1, b"damage")
        self.assertEqual(self.states(), ["applied", "foreign"])
        self.assertNotIn("s99nd.iff", fans.Descent(self.disc).found)

    def test_a_step_without_a_name_stops_a_release_build(self):
        clean = self.disc.read_bytes()
        for late in (False, True):
            self.disc.write_bytes(clean)
            chain = self.build()
            poke(self.disc, 1, b"stray%d" % late)
            with self.assertRaisesRegex(ValueError, "release build: .*s99nd.iff"):
                chain.finish() if late else chain.before("real_surfaces")
        self.disc.write_bytes(clean)
        said = []
        chain = fans.Descent(self.disc, strict=False, say=said.append)
        poke(self.disc, 1, b"stray")
        chain.finish()
        self.assertEqual(len(said), 1)
        self.assertNotIn("s99nd.iff", self.receipt["model_finished"])
        with self.assertRaises(ValueError):
            chain.after("some_other_step")


class StopMessages(Chain):
    """The two messages of a release build, through the functions and the optional-step wrapper the build uses."""

    def setUp(self):
        super().setUp()
        self.fake.__name__ = f"{fans.__package__}.nfl2k5_fake_model"
        patch = mock.patch.object(mod_build.tt, "is_disc_image", lambda path: True)
        patch.start()
        self.addCleanup(patch.stop)
        self.said = []

    def follow(self, strict, state="applied"):
        with mock.patch.dict(os.environ, {mod_build.build_steps.STRICT_ENV: "1" if strict else "0"}):
            receipt = dict(result={"modern_fake": state})
            token = mod_build._FOLLOWED.set(None)
            try:
                mod_build._follow_stadiums(self.disc, lambda text, *_n: self.said.append(text), receipt)
            finally:
                mod_build._FOLLOWED.reset(token)
            return receipt.get("user_notes", [])

    def test_a_rebuilt_stadium_that_is_not_recognised(self):
        self.assertEqual(self.follow(True), [])                              # as its option wrote it
        poke(self.disc, 1, b"damage")
        with self.assertRaisesRegex(ValueError, r"release build: .*do not recognise their own scene: fake \(s99nd.iff\)"):
            self.follow(True)
        self.assertEqual((self.said, self.follow(True, state="off")), ([], []))    # its option was not chosen
        self.assertEqual(self.follow(False), self.said)                      # any other build goes on and says it
        self.assertEqual(len(self.said), 1)

    def test_a_light_that_does_not_fit(self):
        rows = [dict(bundle="s98dd.iff", reason="not on this disc")]
        receipt = dict(steps=[], result={})
        for strict in ("1", "0"):
            with mock.patch.dict(os.environ, {mod_build.build_steps.STRICT_ENV: strict}):
                mod_build._light_fits(dict(left=rows), receipt, lambda *_a: self.fail("said something"))
        rows += [dict(bundle=f"s{k:02d}dd.iff", reason="another geometry") for k in range(8)]
        with mock.patch.dict(os.environ, {mod_build.build_steps.STRICT_ENV: "1"}):
            with self.assertRaisesRegex(ValueError, r"release build: .*does not fit .*s00dd.iff \(another geometry\).* and 2 more"):
                with mod_build._optional(receipt, self.disc, lambda *_a: None, "stadium_light"):
                    mod_build._light_fits(dict(left=rows), receipt, lambda *_a: None)      # the wrapper lets it through
        with mock.patch.dict(os.environ, {mod_build.build_steps.STRICT_ENV: "0"}):
            mod_build._light_fits(dict(left=rows), receipt, lambda text, *_n: self.said.append(text))
        self.assertEqual((len(self.said), receipt["user_notes"]), (1, self.said))


class BuildOrder(unittest.TestCase):
    def test_the_chain_stands_round_every_step_that_writes_a_stadium(self):
        text = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        start, end = text.index("model_descent = _follow_stadiums("), text.index("model_descent.finish()")
        for step in fans.FOLLOWED_STEPS:
            if step != "playoff_field_art":
                at = text.index(f'_optional(receipt, target, progress, "{step}")')
                self.assertTrue(start < at < end, step)
                self.assertEqual(text.count(f'_optional(receipt, target, progress, "{step}")'), 1, step)
        self.assertTrue(start < text.index("\n    _apply_playoff_field_art(plan, target, receipt, progress)\n") < end)
        for step in ("super_bowl_hosts", "majestic13", "stadium_welcome", "modern_fans", "crowd_colours"):
            self.assertLess(text.index(f'_optional(receipt, target, progress, "{step}")'), end, step)
        self.assertLess(text.index("_compact_build_disc(target, _retail_source or source, receipt, progress)"), end)
        order = [text.index(f'_optional(receipt, target, progress, "{s}")') for s in
                 ("full_size_stadiums", "stadium_light", "broadcast_greens", "real_surfaces", "super_bowl_hosts",
                  "shield_everywhere")]
        self.assertEqual(order, sorted(order))

    def test_a_step_that_repaints_rebuilt_stadiums_is_on_the_list(self):
        """Today's shield repaints sideline gear in the rebuilt stadiums: a full build stopped on it at its very end."""
        import importlib
        from mod_editor.core import nfl2k5_shield_everywhere as shield
        from mod_editor.core.nfl2k5_historic_styles import name_id
        named = {int(n) for n in shield.table()["files"]}
        ours = [n for s in fans.MODELS for n in importlib.import_module(f"mod_editor.core.nfl2k5_{s}_model").VARIANTS]
        self.assertGreater(len(ours), 100)
        self.assertGreater(sum(name_id(n) in named for n in ours), 100)
        self.assertIn("shield_everywhere", fans.FOLLOWED_STEPS)
        from mod_editor.core import nfl2k5_super_bowl_hosts as hosts               # the goal post pads of Super Bowl LXI at SoFi
        self.assertTrue([n for n in ours if n.startswith(hosts.FIRST[0])])
        self.assertIn("super_bowl_hosts", fans.FOLLOWED_STEPS)


if __name__ == "__main__":
    unittest.main()
