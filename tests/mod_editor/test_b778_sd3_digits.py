"""b778 sd3: the modern LED digit cell and the EverBank boards' modern stat-panel art.

The cell is shared by every model stadium (one function in nfl2k5_sofi_model); the panel is the EverBank model's one
128 x 128 texture. The tests here are offline: pixels, the art manifest, the pins/registry identity. The retail-scene
build check runs only when the hydrated archive is present, like the existing EverBank suite.
"""
import json
import os
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mod_editor.core import nfl2k5_everbank_model as jx  # noqa: E402
from mod_editor.core import nfl2k5_sofi_model as sm  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"
FINISHED_DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", "") or "missing-NFL2K5_B81_CANDIDATE_DISC")


def luma(rgb):
    return np.asarray(rgb, float) @ np.array([0.299, 0.587, 0.114])


class LedCellTests(unittest.TestCase):
    def test_shape_and_warm_white(self):
        cell = sm.led_segment()
        self.assertEqual(cell.shape, (32, 32, 4))
        self.assertTrue((cell[..., 3] == 255).all())
        rgb = cell[..., :3].reshape(-1, 3)
        self.assertGreater(rgb.min(), 200, "the cell must be lit to its edges; no black bulb gaps or frame")
        self.assertGreater(rgb[:, 0].mean(), rgb[:, 2].mean(), "the cell is warm white, not blue")

    def test_the_cell_has_no_dark_border(self):
        cell = sm.led_segment()
        border = np.concatenate([cell[0], cell[-1], cell[:, 0], cell[:, -1]])[:, :3]
        self.assertGreaterEqual(int(border.min()), 200)

    def test_tiling_the_cell_has_no_seam(self):
        """Neighbouring cells must merge: the old texture's 6-level black frame failed exactly here."""
        cell = sm.led_segment()
        seam = np.concatenate([cell[:, -1], cell[:, 0], cell[-1, :], cell[0, :]])[:, :3]
        self.assertGreaterEqual(int(seam.min()), 200)
        # the 4-texel LED grid is periodic across the edge (32 is a multiple of 4): the first and last columns have
        # the same pattern after one cell
        np.testing.assert_array_equal(cell[:, 0], cell[:, 32 - 32])

    def test_modern_grid_not_four_bulbs(self):
        """A fine dot grid brightens most of the cell; there is no 2 x 2 black-hole lamp pattern."""
        cell = sm.led_segment()[..., :3]
        lum = luma(cell)
        self.assertGreater(float(lum.mean()), 220.0)
        self.assertLess(float(lum.max() - lum.min()), 60.0, "the LED dots are a subtle fine-pitch grid")
        # every 4 x 4 block stays bright (the retail 32 x 32 had 4 bulbs in a 16 x 16 quadrant and black elsewhere)
        blocks = lum.reshape(8, 4, 8, 4).mean(axis=(1, 3))
        self.assertGreater(float(blocks.min()), 200.0)

    def test_the_models_share_the_cell(self):
        """Every model stadium's scene repaint calls this one function for its digit_* textures."""
        for name in ("everbank", "sofi", "gillette", "att", "levis", "allegiant", "mercedes_benz", "usbank",
                     "lucas_oil", "state_farm", "hard_rock", "lambeau", "highmark", "practice_field"):
            module = __import__(f"mod_editor.core.nfl2k5_{name}_model", fromlist=["x"])
            self.assertRegex(Path(module.__file__).read_text(encoding="utf-8"), r"led_segment|colon_cell", name)


class ColonCellTests(unittest.TestCase):
    """The clock's colon (b81): the game puts its number font on the ten digits only, so ``digit_colen`` shows the scene's
    own digit picture. A solid lit cell there made a white block of it in the running game (Lucas Oil Stadium)."""

    #: the parts the 2004 scenes show: Indianapolis, Atlanta, Rams; Dallas; Buffalo, Arizona; Las Vegas; the others
    PARTS = ((0.599, 0.252, 0.887, 0.844), (0.5, 0.116, 0.667, 0.5), (0.5, 0.593, 0.673, 1.0), (0.446, 0.121, 0.864, 0.996),
             (0.5, 0.0, 0.846, 1.0))

    def test_two_dots_in_the_part_the_colon_shows(self):
        for part in self.PARTS:
            with self.subTest(part=part):
                cell = sm.colon_cell(part)
                self.assertEqual(cell.shape, (32, 32, 4))
                lit = cell[..., :3].min(axis=2) > 150
                np.testing.assert_array_equal(lit, cell[..., 3] == 255)
                self.assertFalse(cell[~lit].any(), "clear and black round the dots")
                u0, v0, u1, v1 = (int(round(x * 32)) for x in part)
                shown = lit[v0:v1, u0:u1]
                self.assertEqual(int(shown.sum()), int(lit.sum()), "nothing outside the part the colon shows")
                rows = shown.any(axis=1).astype(int)
                self.assertEqual(int((np.diff(np.concatenate([[0], rows, [0]])) == 1).sum()), 2, "an upper and a lower dot")
                self.assertFalse(shown[:, [0, -1]].any(), "the digits beside the colon stay clear")

    def test_a_stadium_without_a_colon_keeps_the_lit_cell(self):
        np.testing.assert_array_equal(sm.colon_cell(None), sm.led_segment())

    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated archive")
    def test_the_part_is_read_from_the_stadium_file(self):
        from mod_editor.core import nfl2k5_modern_metlife as ml
        with ml._outer_image()(str(EXTRACTED)) as archive:
            rows = {e.name_id: e for e in archive.entries}
            for name, part in (("s11dd.iff", self.PARTS[0]), ("s07dd.iff", self.PARTS[1]), ("s12dd.iff", self.PARTS[4])):
                row = rows[ml.name_id(name)]
                np.testing.assert_allclose(sm.colon_part(archive.read(row.virtual_offset, row.size)), part, atol=0.002)

    def test_the_models_use_it(self):
        for name in ("sofi", "allegiant", "mercedes_benz", "att", "everbank", "gillette", "hard_rock", "highmark", "lambeau", "levis", "lucas_oil", "state_farm"):
            module = __import__(f"mod_editor.core.nfl2k5_{name}_model", fromlist=["x"])
            self.assertIn("colon_part(retail_bundle)", Path(module.__file__).read_text(encoding="utf-8"), name)


def shown_colon(bundle):
    """The part of the scene's digit picture that the clock's colon shows, (h, w, 4), or None in a stadium without a colon."""
    from mod_editor.core import nfl2k5_modern_metlife as ml, nfl2k5_scne_builder as sb
    chunk = ml.bundle_scenes(bundle)["stadium"]
    tx = ml._tools()[0]
    decoded = bytearray(tx.decode_chunk(bundle, chunk)[0])
    # Majestic 13 has moving parts, which the reader refuses; the clock does not hang on them, so read it without them
    descriptor = 0x14 + struct.unpack_from("<i", decoded, 0x14)[0] - 1
    for count_at in (0x0C, 0x3C):
        struct.pack_into("<I", decoded, descriptor + count_at, 0)
    scene = sb.parse(bytes(decoded), chunk.system_bytes)
    texture = next((scene.textures[m.texture] for m in scene.materials
                    if m.name == "digit_colen" and m.texture is not None), None)
    if texture is None:
        return None
    w, h = texture.width, texture.height
    index = np.frombuffer(tx.unswizzle_2d(bytes(texture.pixels[:w * h]), w, h, 1), dtype=np.uint8).reshape(h, w)
    picture = np.frombuffer(texture.palette, dtype=np.uint8).reshape(256, 4)[index]
    for shape in scene.shapes:
        for sub in shape.submeshes:
            if scene.materials[sub.material].name != "digit_colen":
                continue
            raw = np.frombuffer(bytes(shape.streams[1]), dtype=np.dtype([("c", "u1", 4), ("uv", "<i2", 2), ("s", "<i2")]))
            used = sorted({k for _mode, indices in sb.decode_words(sub.words) for k in indices})
            su, sv, ou, ov = struct.unpack_from("<4f", shape.record, 0x30)
            uv = raw["uv"][used] / 32767.0 * np.array([su, sv]) + np.array([ou, ov])
            (u0, v0), (u1, v1) = uv.min(axis=0), uv.max(axis=0)
            return picture[int(v0 * h):int(np.ceil(v1 * h)), int(u0 * w):int(np.ceil(u1 * w))]
    return None


@unittest.skipUnless(FINISHED_DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC (a finished beta 81 disc) is not set")
class FinishedDiscColonTests(unittest.TestCase):
    def test_no_stadium_shows_a_solid_block_for_the_colon(self):
        """Every stadium file of the disc, all venues, times of day and weathers: the part of the picture that the colon shows
        has lit and clear pixels, so the clock reads 12:34 and not 12 block 34."""
        from mod_editor.core import nfl2k5_modern_metlife as ml
        solid, seen = [], 0
        with ml._outer_image()(str(FINISHED_DISC)) as archive:
            rows = {e.name_id: e for e in archive.entries}
            for name in (f"s{k:02d}{t}{w}.iff" for k in range(100) for t in "dan" for w in "drs"):
                row = rows.get(ml.name_id(name))
                part = None if row is None else shown_colon(archive.read(row.virtual_offset, row.size))
                if part is None:
                    continue
                seen += 1
                light = part[..., :3].mean(axis=2) * (part[..., 3] / 255.0)
                if light.min() > 110 or light.max() <= 110:
                    solid.append(name)
        self.assertGreater(seen, 200, "the disc's stadium files were not found")
        self.assertEqual(solid, [])


class PanelArtTests(unittest.TestCase):
    """The 2026 south board's panel sheet (b81): two club panels with the dark window for the live digits on the left, the
    sponsors' official files on the right."""

    @classmethod
    def setUpClass(cls):
        from PIL import Image
        from mod_editor.core import nfl2k5_espn_marks, nfl2k5_official_marks as official
        if not nfl2k5_espn_marks.available():
            raise unittest.SkipTest("needs the official marks pack")
        cls.path = official.resolve_path(jx.ART_DIR / "LIGHT_jx_board_panel.png")
        if not cls.path.is_file():
            raise unittest.SkipTest("needs the official marks pack")
        cls.image = Image.open(cls.path).convert("RGB")
        cls.a = np.asarray(cls.image)
        cls.manifest = json.loads((jx.ART_DIR / "art.json").read_text(encoding="utf-8"))["art"]

    def test_size_and_manifest(self):
        import hashlib
        self.assertEqual(self.image.size, (256, 256))
        self.assertEqual(self.manifest["LIGHT_jx_board_panel"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_the_live_windows_are_dark_and_empty(self):
        """adjust_digits puts the score and clock into these windows: nothing may be printed under them."""
        for top in (0, 128):
            win = self.a[top + 27:top + 59, 9:119]
            self.assertLess(float(luma(win).max()), 30.0, top)

    def test_the_digits_stay_inside_their_window(self):
        """The digits' centre and half height, as parts of the panel's height, lie in the window's rows (27 to 59 of 128)."""
        frame = jx.build().board_frames[0]
        middle = 0.5 - jx.DIGIT_Y / 1.0 if jx.DIGIT_Y < 0.5 else 1.0 - jx.DIGIT_Y
        half = jx.DIGIT_HH / frame["height"]
        self.assertGreater(middle - half, 0.20)
        self.assertLess(middle + half, 0.47)

    def test_sponsors_and_club_are_there(self):
        right = self.a[:, 128:]
        coke = right[44:126]
        self.assertGreater(float(((coke[..., 0] > 200) & (coke[..., 1] < 60)).mean()), 0.5, "the red panel")
        self.assertGreater(float((right[0:42] > 230).all(-1).mean()), 0.6, "the white EverBank panel")
        teal = right[130:190]
        self.assertGreater(float(((teal[..., 1] > 120) & (teal[..., 0] < 60)).mean()), 0.3, "the teal club panel")


class IdentityTests(unittest.TestCase):
    def test_registry_quotes_the_regenerated_pins(self):
        pins = {row["name"]: row for row in json.loads(
            (ROOT / "data/nfl2k5_everbank_model/pins.json").read_text(encoding="utf-8"))["bundles"]}
        registry = (ROOT / "mod_editor/capabilities/registry.v1.json").read_text(encoding="utf-8")
        for name in ("s12dd.iff", "s12ns.iff"):
            for key in ("model_sha256", "classic_sha256"):
                self.assertIn(pins[name][key], registry, f"{name} {key} is not in the registry")



@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class BuiltSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = jx.read_retail(EXTRACTED)
        cls.model = jx.build()
        cls.scene = jx.build_scene(cls.retail["s12dd.iff"], "s12dd.iff", cls.model)

    def test_the_digit_cells_are_the_led_cell(self):
        indices = sorted({m.texture for m in self.scene.materials
                          if m.name.startswith("digit_") and m.texture is not None})
        self.assertTrue(indices)
        for index in indices:
            rec = self.scene.textures[index]
            palette = np.frombuffer(bytes(rec.palette), np.uint8).reshape(-1, 4)
            used = palette[palette[:, 3] == 255]
            self.assertGreaterEqual(len(used), 2, "the LED cell needs its base and its bright dots")
            # BGRA: every used colour is warm white; the old cell's 6-level black frame is gone
            self.assertGreater(int(used[:, :3].max(axis=1).min()), 200)
            self.assertGreater(int(used[:, 2].mean()), int(used[:, 0].mean()), "warm white, not blue")

    def test_the_panel_texture_is_the_authored_art(self):
        mat = self.scene.materials[self.scene.material_index("LIGHT_jx_board_panel")]
        self.assertIsNotNone(mat.texture)
        # the texture record is P8; its used palette must hold the panel's gold rule and bright type
        rec = self.scene.textures[mat.texture]
        palette = np.frombuffer(bytes(rec.palette), np.uint8).reshape(-1, 4)
        used = palette[palette[:, 3] == 255]
        self.assertGreaterEqual(len(used), 8)
        gold = (used[:, 2] > 180) & (used[:, 1] > 120) & (used[:, 1] < 195) & (used[:, 0] < 95)
        white = (used[:, 2] > 230) & (used[:, 1] > 230) & (used[:, 0] > 230)
        dark = (used[:, :3].max(axis=1) < 30)
        self.assertTrue(gold.any(), "the panel texture has no gold rule")
        self.assertTrue(white.any(), "the panel texture has no bright type")
        self.assertTrue(dark.any(), "the panel texture has no dark screen")


if __name__ == "__main__":
    unittest.main()
