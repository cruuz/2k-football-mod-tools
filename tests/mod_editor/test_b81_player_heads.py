"""Beta 81: a head of his own for every 2026 player (nfl2k5_player_heads). No disc is needed."""
from __future__ import annotations

import io
import hashlib
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_player_heads as ph


#: the finished bank is not part of the repository, it comes with the pack
BANK = Path(os.environ.get("NFL2K5_B81_HEAD_BANK") or ph.DATA_DIR)
#: Hair painted new from the photo matches no retail scalp, so nothing but a look at the render says whether it fits under a
#: hair piece. These two were looked at from five sides with the piece on (12/22/2026): short, even, dark hair that ends
#: under the piece; the fade at Mahomes' sides and neck is his own and belongs in sight. Another piece needs a new look.
OWN_UNDER_A_PIECE = {214: ("Patrick Mahomes", "high_curls"), 368: ("Jordan Love", "afro_short")}
HAIR_LIST = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_hair_styles_2026_league.json"


def picture(seed: int) -> np.ndarray:
    y, x = np.mgrid[:256, :256]
    return np.stack([(x + seed) % 256, (y * 2 + seed) % 256, (x // 2 + y // 2) % 256], -1).astype(np.uint8)


def blocks(rgb: np.ndarray) -> np.ndarray:
    return np.frombuffer(ph.dxt1_encode(rgb), np.uint8).reshape(-1, 8)


class PlayerHeadsTest(unittest.TestCase):
    def make_bank(self, folder: Path, photo: int = 4321, **extra) -> dict:
        sheet, own, maps = np.zeros((2048, 2048, 3), np.uint8), np.zeros((2048, 2048), bool), np.zeros((512, 256, 3), np.uint8)
        sheet[:256, :256], sheet[:256, 256:512] = (200, 40, 40), (40, 200, 40)
        own[40:120, 60:200] = True                      # h cell: a player's own patch
        own[40:80, 256 + 100:256 + 160] = True          # n cell
        maps[:32, 0:32] = maps[:32, 64:96] = 32         # half the base head
        maps[:32, 32:64] = maps[:32, 96:128] = 133      # plus 10
        files = {}
        for name, array in (("heads_00.jpg", sheet), ("heads_00_own.png", np.packbits(own, axis=1)), ("heads_00_map.png", maps)):
            Image.fromarray(array).save(folder / name, quality=95, subsampling=0)
            files[name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        doc = {"schema": ph.SCHEMA, "files": files, "bases": {"9001": "a", "9002": "a"},
               "players": [{"photo": photo, "name": "Test Player", "base": "9001", "iris": "9002", "file": "heads_00.jpg",
                            "cell": 0, "weights": {"GL_FACE_WIDTH": .25, "GL_HAIRLINE_HIGH": .5}, **extra}]}
        (folder / "index.json").write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def resources(self, folder: Path, **more) -> dict:
        art = {"h9001": picture(40), "n9001": picture(50), "h9002": picture(80), "n9002": picture(90)}
        with mock.patch.object(ph, "disc_texture", side_effect=lambda _raw, name: art[name]), \
                mock.patch.object(ph, "helmet_shade", return_value=np.full((256, 256), 128, np.uint8)), \
                mock.patch.object(ph, "disc_blocks", side_effect=lambda _raw, name: blocks(art[name])), \
                mock.patch.object(ph, "base_digest", return_value="a"), mock.patch.dict("os.environ", {"NFL2K5_DISABLE_COMPILE_CACHE": "1"}):
            return dict(ph.bank_resources(lambda _name: b"x", folder, workers=1, **more))

    def test_step_is_registered(self):
        self.assertIn("player_heads", mod_build.OPTIONAL_STEPS)
        self.assertIn("player_heads", build_steps.STEP_LABELS)
        self.assertTrue(callable(mod_build._apply_player_heads))

    def test_the_plan_carries_both_banks_and_no_preset_names_one(self):
        from mod_editor.core import nfl2k5_build_settings as settings
        for key in ("player_heads_bank", "prospect_heads_bank"):
            self.assertEqual(getattr(mod_build.BuildPlan("", ""), key), "")
            self.assertIn(key, settings.FEATURE_KEYS)
            self.assertTrue(all(preset.get(key) == "" for preset in mod_build.PRESETS.values()))

    def run_step(self, problems: dict, tone_problem: str = "", **plan):
        from contextlib import nullcontext
        from types import SimpleNamespace
        inputs = SimpleNamespace(head_bank_problem=lambda kind, folder, strict: problems.get(kind, ""))
        heads = SimpleNamespace(LABEL="heads", apply_to_image=mock.Mock(return_value={"state": "applied"}),
                                tone_problem=mock.Mock(return_value=(3, tone_problem)))
        tones = SimpleNamespace(apply_to_image=mock.Mock(return_value={}))
        modules = {"nfl2k5_player_heads": heads, "nfl2k5_pack_inputs": inputs, "nfl2k5_skin_tones": tones}
        receipt = {"steps": [], "result": {}}
        plan = SimpleNamespace(**{"season_2026": True, "console_memory": 128, "player_heads_bank": "", "prospect_heads_bank": "", **plan})
        with mock.patch.object(mod_build, "_core_module", modules.get), mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), \
                mock.patch.object(mod_build, "_optional", lambda *_a: nullcontext()), mock.patch.object(mod_build, "require_step_source", lambda s, _n: s):
            mod_build._apply_player_heads(plan, Path("copy.iso"), receipt, lambda *_a: None, "own.iso")
        return heads.apply_to_image, tones.apply_to_image, receipt

    def test_the_build_reads_only_a_listed_bank(self):
        heads, tones, receipt = self.run_step({})
        self.assertFalse(heads.called or receipt["steps"])
        heads, tones, receipt = self.run_step({"league": "not the listed one"}, player_heads_bank="a")
        self.assertFalse(heads.called or tones.called)
        self.assertEqual(receipt["result"], {"player_heads": "left alone"})
        heads, tones, receipt = self.run_step({}, player_heads_bank="a", prospect_heads_bank="b")
        self.assertEqual((heads.call_args.kwargs["data_dir"], heads.call_args.kwargs["more"]), (Path("a"), [Path("b")]))
        self.assertEqual(heads.call_args.kwargs["art_source"], "own.iso")
        self.assertTrue(tones.called)
        heads, tones, receipt = self.run_step({}, player_heads_bank="a", prospect_heads_bank="b", console_memory=64)
        self.assertEqual(heads.call_args.kwargs["more"], [])
        heads, tones, receipt = self.run_step({"league": "x"}, player_heads_bank="a", prospect_heads_bank="b")
        self.assertEqual((heads.call_args.kwargs["data_dir"], tones.called), (Path("b"), False))
        self.assertEqual(receipt["steps"][0]["problems"], {"league": "x"})
        self.assertEqual(receipt["steps"][0]["tones_compared"], 0)          # the prospects are in no roster

    def test_the_build_compares_the_skin_tones(self):
        heads, _tones, receipt = self.run_step({}, player_heads_bank="a")
        self.assertEqual((heads.called, receipt["steps"][0]["tones_compared"], "tone_problem" in receipt["steps"][0]), (True, 3, False))
        heads, _tones, receipt = self.run_step({}, tone_problem="1 player", player_heads_bank="a")
        self.assertEqual((heads.called, receipt["steps"][0]["tone_problem"]), (True, "1 player"))      # a player's own build goes on and says so

    def test_a_wrong_skin_tone_is_named(self):
        from types import SimpleNamespace
        from mod_editor.core import nfl2k5_roster_records as records

        def man(first, last, photo, skin):
            return SimpleNamespace(first=first, last=last, record=SimpleNamespace(values={"photo_id": photo}, skin=skin))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder, tone=3)
            other = man("Somebody", "Else", 77, 0)
            for skin in (3, 11, 19):                    # the bits above the tone are no colour
                self.assertEqual(ph.tone_differences([man("Test", "Player", 4321, skin), other], folder), (1, []))
            self.assertEqual(ph.tone_differences([man("Test", "Player", 4321, 5), man("Another", "Man", 4321, 0), other], folder),
                             (2, ["Test Player (roster 5, head 3)", "Another Man (roster 0, wears the head of Test Player, 3)"]))
            for men, want, said in (([man("Test", "Player", 4321, 5)], "Test Player", 1), ([other], "no player on this disc", 0)):
                with mock.patch.object(records, "load_image", return_value=SimpleNamespace(players=men)):
                    self.assertEqual(ph.tone_problem("disc", folder)[0], said)
                    self.assertEqual("Test Player" in ph.tone_problem("disc", folder)[1], bool(said))
                    with self.assertRaisesRegex(ph.PlayerHeadsError, want):
                        ph.tone_problem("disc", folder, strict=True)
            self.make_bank(folder)                      # an index from before the tones were written down
            self.assertEqual(ph.tone_problem("disc", folder), (0, ""))
            with self.assertRaisesRegex(ph.PlayerHeadsError, "does not say"):
                ph.tone_problem("disc", folder, strict=True)

    def test_dxt1_round_trip_is_close_and_stable(self):
        rgb = picture(0)
        blocks = ph.dxt1_encode(rgb)
        self.assertEqual(len(blocks), 32768)
        self.assertEqual(blocks, ph.dxt1_encode(rgb))
        c0, c1 = np.frombuffer(blocks, "<u2").reshape(-1, 4)[:, :2].T
        self.assertTrue((c0 >= c1).all())      # c0 < c1 would switch a block to the transparent mode
        flat = np.full((256, 256, 3), 90, np.uint8)
        self.assertLessEqual(np.abs(ph.dxt1_decode(ph.dxt1_encode(flat), 256).astype(int) - 90).max(), 4)

    def test_shape_and_texture_resources_read_back(self):
        shape = ph.shape_resource("4321", {"GL_FACE_WIDTH": .25})
        self.assertLessEqual(len(shape), ph.SHAPE_SLOT)
        self.assertEqual(ph.object_name(shape), "s4321")
        self.assertIn((ph.slider_hash("GL_FACE_WIDTH"), .25), ph.shape_entries(shape))
        tex = ph.texture_resource("h4321", ph.dxt1_encode(picture(1)), 1)
        self.assertEqual(ph.object_name(tex), "h4321")
        self.assertEqual(struct.unpack_from("<I", tex, 4)[0], len(tex) - 32)

    def test_a_headband_has_no_scalp_pushing_through(self):
        worn = {"GL_HAIRLINE_HIGH": 1.25, "GL_HAIRLINE_LOW": -0.3, "GL_FACE_FLATTOP": 0.2, "GL_HAIRLINE_LEFT": 0.03, "GL_JAW_WIDE": 0.7}
        self.assertEqual(ph.band_shape(worn), {**worn, "GL_HAIRLINE_HIGH": 0.0, "GL_FACE_FLATTOP": 0.0})

    def test_who_gets_a_flat_scalp(self):
        for row, flat in (({"style": "none", "band": 2}, True), ({"style": "medium_locs", "band": 1}, True), ({"style": "afro"}, True), ({"style": "afro_short"}, True),
                          ({"style": "twists"}, True), ({"style": "high_curls"}, True), ({"style": "high_curls_black"}, True), ({"style": "wavy_dirty_blond"}, True),
                          ({"style": "medium_locs"}, False), ({"style": "long_locs", "band": None}, False), ({"style": "durag"}, False),
                          ({"style": "no_model"}, False), ({"style": "none"}, False)):
            with self.subTest(row):
                self.assertIs(ph.flat_scalp(row), flat)

    @unittest.skipUnless((BANK / "index.json").is_file() and HAIR_LIST.is_file(), "set NFL2K5_B81_HEAD_BANK to the finished bank; the hair list comes with the merge")
    def test_every_packed_band_or_hair_wearer_is_flat(self):
        wearers = {int(row["photo"]) for row in json.loads(HAIR_LIST.read_text(encoding="utf-8"))["rows"] if ph.flat_scalp(row)}
        packed = [man for man in ph.load_index(BANK)["players"] if man["photo"] in wearers]
        self.assertTrue(packed)
        for man in packed:
            with self.subTest(man["name"]):
                self.assertFalse([name for name in ph.BAND_FLAT if man["weights"].get(name, 0) > 0])

    @unittest.skipUnless((BANK / "index.json").is_file() and HAIR_LIST.is_file(), "set NFL2K5_B81_HEAD_BANK to the finished bank; the hair list comes with the merge")
    def test_painted_scalps_fit_the_hair_pieces(self):
        """``scalp`` is what the bank builder read back from the finished pixels; nobody may be packed without that check."""
        allowed = {"afro": {"plain"}, "afro_short": {"plain"}, "high_curls": {"plain", "fur"}, "high_curls_black": {"plain", "fur"}, "twists": {"plain", "twist"}, "medium_locs": {"plain", "twist"}, "long_locs": {"plain", "twist"}, "shoulder_locs": {"plain", "twist"}}
        styles = {int(row["photo"]): row["style"] for row in json.loads(HAIR_LIST.read_text(encoding="utf-8"))["rows"]}
        for man in ph.load_index(BANK)["players"]:
            with self.subTest(man["name"]):
                self.assertIn(man.get("scalp"), {"plain", "braid", "fur", "twist", "own"})   # own: hair painted new from the photo
                style = styles.get(man["photo"])
                if man["scalp"] == "own" and OWN_UNDER_A_PIECE.get(man["photo"]) == (man["name"], style):
                    continue
                self.assertIn(man["scalp"], allowed.get(style, {man["scalp"]}))

    def test_corner_covers_only_the_eye_and_teeth_blocks(self):
        eye, rest = set(ph._corner(True)), set(ph._corner(False))
        self.assertFalse(eye & rest)
        self.assertEqual(len(eye), 7 * 8)
        self.assertTrue(all(i // 64 >= 49 and i % 64 <= 31 for i in eye | rest))

    def test_own_texels_disc_texels_and_corner(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder)
            self.assertTrue(ph.available(folder))
            out = self.resources(folder)
            self.assertEqual(list(out), ["4321"])
            made = out["4321"]["pf"][160:160 + 32768]
            rgb = ph.dxt1_decode(made, 256).astype(int)
            self.assertLessEqual(np.abs(rgb[60:100, 80:180] - (200, 40, 40)).max(), 8)      # his own patch
            half = picture(40).astype(int) // 2 + 10
            self.assertLess(np.abs(rgb[160:190, 140:250] - half[160:190, 140:250]).mean(), 6)      # the disc's art, recoloured
            got = np.frombuffer(made, np.uint8).reshape(-1, 8)
            for seed, eye in ((80, True), (40, False)):
                at = np.array(ph._corner(eye))
                want = np.frombuffer(ph.dxt1_encode(picture(seed)), np.uint8).reshape(-1, 8).copy()
                ph.calm_lower_teeth(want)      # the only blocks of the corner, next to the eye, that are not the disc's own
                self.assertTrue((got[at] == (ph.calm_eyes(want[at]) if eye else want[at])).all())
            self.assertLessEqual(len(out["4321"]["s"]), ph.SHAPE_SLOT)

    def test_small_cells_give_the_same_place_and_colour(self):
        base, mine = np.full((256, 256, 3), 100, np.uint8), np.zeros((128, 128), bool)
        mine[40:60, 30:70] = True
        one, zero = np.full((16, 16, 3), 64, np.uint8), np.full((16, 16, 3), 128, np.uint8)
        texels = np.full((128, 128, 3), (200, 160, 120), np.uint8)
        rgb = ph.dxt1_decode(ph.compose(blocks(base), mine, texels, one, zero).tobytes(), 256).astype(int)
        self.assertLessEqual(np.abs(rgb[84:116, 64:136] - (200, 160, 120)).max(), 8)
        self.assertLessEqual(np.abs(rgb[130:, :] - 100).max(), 4)
        self.assertEqual(ph.layout(128)["_map.png"], (256, 512))

    def test_a_hair_model_takes_the_painted_volume_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder)
            high = ph.slider_hash("GL_HAIRLINE_HIGH")
            self.assertIn(high, dict(ph.shape_entries(self.resources(folder)["4321"]["s"])))
            self.assertNotIn(high, dict(ph.shape_entries(self.resources(folder, flat={4321})["4321"]["s"])))

    def test_a_head_made_for_new_hair_waits_for_the_hair(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder, hair=True)
            for ready in (False, True):
                with mock.patch.object(ph, "_hair_ready", return_value=ready):
                    self.assertEqual(len(ph.players(folder)), int(ready))
                    self.assertEqual(len(self.resources(folder)), int(ready))

    def test_art_comes_from_the_untouched_disc(self):
        """A head that this build replaces still lends its art, because that is read from the user's own disc."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder, photo=9001)
            asked = []
            self.assertEqual(list(self.resources(folder, art_read=lambda name: asked.append(name) or b"x")), ["9001"])
            self.assertEqual(asked, ["pf9001.iff", "pf9002.iff"])

    def test_a_replaced_head_cannot_lend_its_art(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = self.make_bank(folder)
            doc["bases"]["9001"] = "another head"
            (folder / "index.json").write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(ph.PlayerHeadsError):
                self.resources(folder)

    def test_sheets_in_one_pack_give_the_same_heads(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder)
            want = self.resources(folder)
            doc, data = ph.load_index(folder), b""
            doc["packs"] = {}
            for name in sorted(doc["files"]):
                raw = (folder / name).read_bytes()
                doc["packs"][name] = ["heads_a.bin", len(data), len(raw)]
                data += raw
                (folder / name).unlink()
            (folder / "heads_a.bin").write_bytes(data)
            (folder / "index.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue(ph.available(folder))
            self.assertEqual(self.resources(folder), want)
            (folder / "heads_a.bin").write_bytes(data[:-9])
            self.assertFalse(ph.available(folder))

    def test_a_damaged_bank_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_bank(folder)
            (folder / "heads_00_map.png").write_bytes(b"damaged")
            self.assertFalse(ph.available(folder))
            with self.assertRaises(ph.PlayerHeadsError):
                ph.apply_to_image(folder / "none.iso", data_dir=folder)

    def test_eye_whites_come_down_and_the_iris_stays(self):
        from mod_editor.core import nfl2k5_head_blocks as hb
        ends = hb.to565(np.array([[207, 196, 174], [40, 30, 24], [120, 90, 60], [207, 196, 174]], np.int32))
        blocks = hb.pack_blocks(ends[[0, 1]], ends[[3, 2]], np.array([0x1B1B1B1B, 0xE4E4E4E4], np.uint32))
        before = [hb.expand565(blocks.view("<u2").reshape(-1, 4)[:, k].astype(np.int32)) for k in (0, 1)]
        words = ph.calm_eyes(blocks).view("<u2").reshape(-1, 4)
        after = [hb.expand565(words[:, k].astype(np.int32)) for k in (0, 1)]
        white = max(int(after[k][0].max()) for k in (0, 1))
        self.assertTrue(140 <= white <= 165, white)
        darkest = lambda pair: min(tuple(pair[k][1]) for k in (0, 1))
        self.assertEqual(darkest(before), darkest(after))
        self.assertEqual(ph.calm_eyes(blocks).tobytes(), ph.calm_eyes(blocks).tobytes())

    def test_lower_side_teeth_go_dark_and_all_else_stays(self):
        from mod_editor.core import nfl2k5_head_blocks as hb
        light = hb.to565(np.array([[200, 170, 130]], np.int32)).repeat(4096)
        before = hb.pack_blocks(light, hb.to565(np.array([[180, 150, 110]], np.int32)).repeat(4096), np.zeros(4096, np.uint32))
        after = before.copy()
        ph.calm_lower_teeth(after)
        changed = {divmod(int(i), 64) for i in np.flatnonzero((after != before).any(1))}
        self.assertEqual(changed, {(y, x) for y in (60, 61) for x in [*range(8), *range(14, 22)]})
        value = lambda y, x: int(hb.expand565(after.view("<u2").reshape(-1, 4)[y * 64 + x:y * 64 + x + 1, 0].astype(np.int32)).max())
        self.assertTrue(all(value(y, x) < 50 for y in (60, 61) for x in (0, 3, 18, 21)))
        self.assertTrue(value(60, 3) < value(60, 5) < value(60, 6) < value(60, 7) < value(60, 8))

    def test_small_helmet_face(self):
        blocks = bytes(range(256)) * ((sum(max(256 >> k, 4) ** 2 // 2 for k in range(6)) + 255) // 256)
        blocks = blocks[:sum(max(256 >> k, 4) ** 2 // 2 for k in range(6))]
        big, small = ph.helmet_resource("f0344", blocks), ph.helmet_resource("f0344", blocks, 128)
        self.assertEqual(big, ph.texture_resource("f0344", blocks, 6))
        self.assertEqual(ph.object_name(small), "f0344")
        self.assertLess(len(small) * 3.5, len(big))
        self.assertEqual(small[32 + 128:][:len(blocks) - 32768], blocks[32768:])
        word = lambda r: next(w for w in (int.from_bytes(r[k:k + 4], "little") for k in range(32, 160)) if w & 0xFFFF == 0x0C29)
        self.assertEqual((word(big), word(small)), (0x08860C29, 0x07750C29))
        with self.assertRaises(ph.PlayerHeadsError):
            ph.texture_resource("f0344", blocks, 6, 64)

    def test_no_disc_no_new_heads(self):
        self.assertEqual(ph.new_heads(Path("there is no such disc.iso")), set())

    @unittest.skipUnless((BANK / "index.json").is_file(), "set NFL2K5_B81_HEAD_BANK to the finished bank")
    def test_shipped_bank(self):
        self.assertTrue(ph.available(BANK))
        doc = ph.load_index(BANK)
        ids = [p["photo"] for p in doc["players"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse([p["name"] for p in doc["players"] if p.get("tone") not in range(6)], "every head says its skin tone")
        self.assertFalse({p[k] for p in doc["players"] for k in ("base", "iris")} - set(doc["bases"]))
        self.assertEqual(len({(p["file"], p["cell"]) for p in doc["players"]}), len(ids))
        corner = np.zeros((256, 256), bool)
        for i in ph._corner(True) + ph._corner(False):
            y, x = divmod(i, 64)
            corner[4 * y:4 * y + 4, 4 * x:4 * x + 4] = True
        for name in sorted({p["file"] for p in doc["players"]}):
            mask = name[:-4] + "_own.png"
            own = np.unpackbits(np.asarray(Image.open(io.BytesIO(ph.sheet_bytes(BANK, mask, doc.get("packs", {}).get(mask))))), axis=1)
            for p in doc["players"]:
                if p["file"] == name:
                    y, x = divmod(p["cell"], 8)
                    self.assertFalse(own[y * 256:y * 256 + 256, x * 256:x * 256 + 256][corner].any(), "no retail eyes or teeth ship")


class SkinTones(unittest.TestCase):
    """nfl2k5_skin_tones: the shared arms and hands follow the faces."""

    def palette(self, rgb):
        import numpy as np
        ramp = np.linspace(.2, 1.4, 256)[:, None] * np.asarray(rgb, float)
        p = np.full((256, 4), 128, np.uint8)
        p[:, 2::-1] = np.clip(ramp, 0, 255)
        return p.tobytes()

    def test_color_round_trip(self):
        import numpy as np
        from mod_editor.core import nfl2k5_skin_tones as st
        rgb = np.random.RandomState(1).randint(0, 256, (4096, 3))
        self.assertLessEqual(int(np.abs(st._rgb(st._lab(rgb)).astype(int) - rgb).max()), 1)

    def test_lighter_and_even(self):
        import numpy as np
        from mod_editor.core import nfl2k5_skin_tones as st
        old = self.palette((62, 50, 46))
        new = st.shift(old, 22., *st.TONES[5][:2])
        a, b = (st._lab(np.frombuffer(x, np.uint8).reshape(-1, 4)[:, 2::-1]) for x in (old, new))
        self.assertGreater(float(b[128, 0] / a[128, 0]), 1.05)
        self.assertGreater(float(b[128, 1] - a[128, 1]), 2.)
        self.assertLess(float(np.abs(np.diff(b[:, 1])).max()), 3.)      # no islands of another color between neighbours
        self.assertEqual(old[3::4], new[3::4])

    def test_tone_zero_and_pins(self):
        from mod_editor.core import nfl2k5_skin_tones as st
        self.assertNotIn(0, st.TONES)
        self.assertEqual(set(st.PARTS), {"arm_00", "arm_01", "arm_02", "hand_01", "hand_03", "sf2", "sf3", "sf4", "sf5"})
        self.assertTrue(all(len(x) == 24 and a != b for a, b in st.PARTS.values() for x in (a, b)))


if __name__ == "__main__":
    unittest.main()
