"""Highmark Stadium model (st): geometry, the boards' feed crop, markers, cameras, the field, the s03 row, the pins and
the composition with the 2026 venue art."""
import json
import math
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from official_marks_fixture import requires_real_pack

from mod_editor.core import nfl2k5_highmark_model as hm  # noqa: E402
from mod_editor.core import nfl2k5_highmark_venue as hv  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = hm.build()

    def test_budget(self):
        total = sum(m.count() for m in self.model.meshes.values())
        self.assertLess(total, 30000)
        for m in self.model.meshes.values():
            self.assertLess(m.count(), 0xFFFF, m.name)

    def _points(self, *names):
        return np.array([p for k in names for line in self.model.decks[k]["lines"] for p in line.P], float)

    def test_field_wall_clears_the_sideline_props_and_the_broadcast_eye(self):
        """The wall stays outside the sideline props, and the stands under the broadcast camera's eye (x 56.5 m,
        y 16.5 m, the +x side) stay at least 3 m below it."""
        wall = sorted((z, abs(x)) for x, z in hm.WALL_SIDE)
        # how far out the retail sideline objects reach (s03dd.iff): the props and tarps by the benches, the folding chairs past them
        for z, reach in ((-33.0, 37.98), (-21.6, 39.02), (0.0, 39.41), (12.4, 39.41), (24.0, 39.16), (27.8, 39.40), (33.8, 37.91)):
            self.assertGreater(float(np.interp(z, *zip(*wall))), reach + 0.1, z)       # each pair is the farthest x with the farthest z of its prop
        for line in self.model.decks["low_w_club"]["lines"]:
            y = float(np.interp(56.5, line.P[:, 0], line.P[:, 1]))
            self.assertLess(y, 16.5 - 3.0)

    def test_the_stacks_fit_inside_the_facade(self):
        """Every row of every deck, and the canopy's edge, stand inside the drum's outline."""
        from mod_editor.core import nfl2k5_sofi_model as sm
        ring = hm.outline()
        for name in self.model.decks:
            for x, _y, z in self._points(name):
                self.assertTrue(sm._point_in_poly(x, z, ring), (name, round(x, 1), round(z, 1)))
        for x, _y, z in hm.CANOPY_RING:
            self.assertTrue(sm._point_in_poly(x, z, ring), (x, z))

    def test_the_section_counts_are_the_buildings(self):
        """Sections between aisles, counted on the 2026 photos: the hung end stand, the west lower bowl, the upper ring."""
        c = self.model.counts
        self.assertEqual(c["n300"], 11)
        self.assertEqual(c["low_w"], 12)
        self.assertEqual(sum(c[f"up{i}"] for i in range(9)), 50)

    def test_the_drum(self):
        """The outside of the September 2026 flight: some ninety bays between fins, and a sign on each of the four sides."""
        self.assertTrue(80 <= len(self.model.fin_arcs) <= 100, len(self.model.fin_arcs))
        signs = self.model.meshes["hm_signs"]
        sides = set()
        for mat in ("hm_letters_out", "hm_letters_white"):
            for strip in signs.groups[mat]:
                x, _y, z = np.mean([signs.P[i] for i in strip], axis=0)
                sides.add(("W" if x > 0 else "E") if abs(x) > abs(z) else ("N" if z > 0 else "S"))
        self.assertEqual(sides, set("NESW"))

    def test_the_canopy_rises_toward_the_field(self):
        """Its inner edge is higher than the drum's wall on every side, and lower at the ends than on the sidelines."""
        edge = np.array(self.model.canopy_edge)
        side = edge[np.abs(edge[:, 2]) < 20]
        end = edge[np.abs(edge[:, 0]) < 20]
        self.assertGreater(side[:, 1].min(), end[:, 1].max() + 5.0)
        self.assertGreater(side[:, 1].min(), hm.WALL_TOP[1][-1])
        self.assertGreater(end[:, 1].min(), hm.WALL_TOP[1][0])

    def test_crowd_uv_convention(self):
        for m in self.model.meshes.values():
            for strip in m.groups.get("crowd", ()):
                us = [m.UV[i][0] for i in strip]
                self.assertGreaterEqual(min(us), 0.0)
                self.assertLessEqual(max(us), 1.0)
                self.assertLess(max(us) - min(us), 0.25)

    def test_seats_fade_by_tier(self):
        """Every tier lays the red front rows, the mixed middle and the royal back rows."""
        mats = {mat for m in self.model.meshes.values() for mat in m.groups}
        self.assertTrue({"hm_seat_front", "hm_seat_mid", "hm_seat_back"} <= mats)

    def test_the_boards_show_the_feed_at_their_own_aspect(self):
        """Each board maps a crop of the 640 x 448 feed picture (u 0 to 0.625, v 0 to 0.875 of the render target) at
        the board's own aspect: never stretched."""
        for q in (hm.PARAMS["boards"]["north"], hm.PARAMS["boards"]["south"]):
            (u0, u1), (v0, v1) = self.model.board_crop(q["width"] / q["height"])
            self.assertGreaterEqual(u0, 0.0); self.assertLessEqual(u1, 0.625 + 1e-9)
            self.assertGreaterEqual(v0, 0.0); self.assertLessEqual(v1, 0.875 + 1e-9)
            self.assertAlmostEqual((u1 - u0) * 1024 / ((v1 - v0) * 512), q["width"] / q["height"], places=3)
        feeds = [strip for m in self.model.meshes.values() for strip in m.groups.get("jumbo_tron", ())]
        self.assertEqual(len(feeds), 2)

    def test_the_boards_sit_where_the_building_has_them(self):
        """b81 (2026 photos): the north board fills the upper ring's gap; the south board hangs under an unbroken upper ring."""
        frames = self.model.board_frames
        self.assertEqual(sorted(np.sign(f["centre"][2]) for f in frames), [-1.0, 1.0])
        up = self._points(*[k for k in self.model.decks if k.startswith("up")])
        for f in frames:
            self.assertAlmostEqual(float(f["centre"][0]), 0.0, places=6)
            self.assertLess(float(f["centre"][1]) + f["height"], 48.0)
            over = up[(np.abs(up[:, 0]) < 12) & (up[:, 2] * f["centre"][2] > 0)]
            if f["centre"][2] > 0:
                self.assertEqual(len(over), 0)
            else:
                self.assertGreater(len(over), 0)
                self.assertGreater(over[:, 1].min(), float(f["centre"][1]) + f["height"])

    def test_the_south_clocks_hang_in_front_of_the_club_rows_ceiling(self):
        """The ceiling's edge crossed the digits in the running game (12/24)."""
        for name in ("game_s", "play_s"):
            (x, y, z), w, h = hm.CLOCKS[name]
            for shape, mesh in self.model.meshes.items():
                for material, strips in mesh.groups.items():
                    for strip in strips:
                        for t in zip(strip, strip[1:], strip[2:]):
                            p = [mesh.P[i] for i in t]
                            if len(set(t)) == 3 and max(q[2] for q in p) > z + .01 and min(q[2] for q in p) > z - 3 and max(q[2] for q in p) < z + 6 \
                                    and min(q[0] for q in p) < x + w and max(q[0] for q in p) > x - w:
                                self.assertFalse(min(q[1] for q in p) < y + h and max(q[1] for q in p) > y - h, (name, shape, material, p))

    def test_markers_positions(self):
        self.assertEqual(len(self.model.markers["jumbo"]), 2)
        self.assertGreaterEqual(len(self.model.light_points), 16)
        pts = hm.flare_points(self.model)
        self.assertEqual(len(pts), 4)
        self.assertEqual(len({(round(p[0]), round(p[2])) for p in pts}), 4)


class Cameras(unittest.TestCase):
    def test_every_shot_wants_what_its_camera_can_carry(self):
        from mod_editor.core import nfl2k5_sofi_model as sm
        for shot, present in zip(hm.highmark_shots(), hm.CAMERA_COMPONENTS_PRESENT):
            self.assertEqual(sm.effective_shot(shot, present)["eye"], shot["eye"])
            if "pitch" not in present:
                self.assertEqual(shot["pitch"], 0.0)
            for comp in shot.get("rates", {}):
                self.assertIn(comp, present)

    def test_no_flare_marker_is_in_any_flyover_shot(self):
        """xemu draws a flare marker's lens flare through the canopy (u6's labs 2 and 3), so no shot may have one in its
        frustum along its 8 s path (a vertical field of view on a 16:9 picture, 3 degrees of margin)."""
        model = hm.build()
        flares = [np.array(p, float) for p in hm.flare_points(model)]
        for p in flares:
            self.assertGreater(p[1], 250.0)
        for k, shot in enumerate(hm.highmark_shots()):
            r = shot.get("rates", {})
            for t in range(0, 9):
                eye = np.array(shot["eye"], float) + np.array([r.get("x", 0), r.get("y", 0), r.get("z", 0)]) * t
                yaw = math.radians(shot["yaw"] + r.get("yaw", 0) * t)
                pitch = math.radians(shot["pitch"] + r.get("pitch", 0) * t)
                f = np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
                right = np.cross(f, (0.0, 1.0, 0.0))
                right /= np.linalg.norm(right)
                up = np.cross(right, f)
                vf = math.radians(shot["fov"])
                hf = 2 * math.atan(math.tan(vf / 2) * 16 / 9)
                for p in flares:
                    d = (p - eye) / np.linalg.norm(p - eye)
                    x, y, z = d @ right, d @ up, d @ f
                    inside = z > 0 and abs(math.atan2(x, z)) <= hf / 2 + 0.05 and abs(math.atan2(y, z)) <= vf / 2 + 0.05
                    self.assertFalse(inside, (k + 1, t, tuple(np.round(p))))

    def test_two_exterior_shots(self):
        outside = [s for s in hm.highmark_shots() if max(abs(s["eye"][0]), abs(s["eye"][2])) > 150]
        self.assertGreaterEqual(len(outside), 2)

    def test_eyes_stay_in_the_open(self):
        model = hm.build()
        P = np.concatenate([np.array(m.P) for m in model.meshes.values() if m.P])
        for k, s in enumerate(hm.highmark_shots()):
            r = s.get("rates", {})
            for t in np.linspace(0, 8, 9):
                eye = np.array(s["eye"]) + np.array([r.get("x", 0), r.get("y", 0), r.get("z", 0)]) * t
                self.assertGreater(np.min(np.linalg.norm(P - eye, axis=1)), 3.0, (k, t))

    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    def test_the_camera_table_matches_the_retail_scenes(self):
        from mod_editor.core import nfl2k5_metlife_model as mm
        from mod_editor.core import nfl2k5_sofi_model as sm
        retail = hm.read_retail(EXTRACTED)
        for name in ("s03dd.iff", "s03ns.iff"):
            _c, dec = mm._cameras_chunk(retail[name])
            self.assertEqual(tuple(sm.camera_components(dec)), hm.CAMERA_COMPONENTS_PRESENT, name)


class SceneMarkers(unittest.TestCase):
    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    @requires_real_pack("modern_highmark")
    def test_no_marker_registers_a_glow(self):
        """0x7F210 registers a glow at every marker whose name holds "light"; the sprites draw through the canopy (lab 1:
        a ring of them over the roof in the exterior shots), so no marker of the Highmark scene may carry the word."""
        retail = hm.read_retail(EXTRACTED)
        for name in ("s03dd.iff", "s03nd.iff"):
            sc = hm.build_scene(retail[name], name, hm.build())
            self.assertFalse([m.name for m in sc.markers if "light" in m.name], name)
            self.assertTrue([m.name for m in sc.markers if m.name.startswith("marker_lamp")], name)


class LeagueBanner(unittest.TestCase):
    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    def test_the_kept_banners_carry_the_2026_league_cloths(self):
        """u4's reviewed league sheet goes over banner_corp's eight defunct cloths (lab 1: a SEGA cloth at Highmark by
        night): exact on the dry bundles, carried to rain and snow from the dry bundle; nothing without the dry one."""
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        retail = hm.read_retail(EXTRACTED)
        entry = next(e for e in mv.LEAGUE_ART if e["key"] == hm.LEAGUE_BANNER)
        art = hm._rgba(mv.DATA_DIR / entry["art"])
        _i, dry = hm.league_banner(retail["s03dd.iff"], "s03dd.iff")
        for x0, y0, x1, y1 in entry["rects"]:
            self.assertTrue(np.array_equal(dry[y0:y1, x0:x1], art[y0:y1, x0:x1]))
        self.assertIsNone(hm.league_banner(retail["s03ns.iff"], "s03ns.iff"))
        _i, snow = hm.league_banner(retail["s03ns.iff"], "s03ns.iff", retail["s03nd.iff"])
        x0, y0, x1, y1 = entry["rects"][0]
        self.assertFalse(np.array_equal(snow[y0:y1, x0:x1], art[y0:y1, x0:x1]))


class VenueRow(unittest.TestCase):
    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    def test_the_row_names_highmark_and_keeps_the_weather(self):
        from mod_editor.core import nfl2k5_modern_metlife as ml
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(EXTRACTED)
        with ml._outer_image()(str(EXTRACTED)) as archive:
            e = archive.entries[hv.ROST_OUTER_INDEX]
            data = archive.read(e.virtual_offset, e.size)
        self.assertEqual(hv.rost_state(data), "retail")
        after, receipt = hv.rost_highmark(data)
        self.assertEqual(len(after), len(data))
        self.assertEqual(hv.rost_state(after), "applied")
        again, receipt2 = hv.rost_highmark(after)
        self.assertEqual(again, after)
        from mod_editor.core import nfl2k5_roster_records as rr
        H = rr.RESOURCE_HEADER_SIZE
        changed = [i - H for i, (a, b) in enumerate(zip(data, after)) if a != b]
        rec_off = receipt["records"][0]["record_offset"]
        block = receipt["records"][0]["block"]
        for i in changed:
            self.assertTrue(block[0] <= i < block[1] or rec_off <= i < rec_off + 0x80, i)
        # the indoor and surface words stay 0 (rain and snow still fall; turf kept), the climate untouched
        body = after[H:]
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x18)[0], 0)
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x1C)[0], 0)
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x04)[0], hv.CAPACITY)
        self.assertEqual(body[rec_off + 0x28:rec_off + 0x7C], data[H:][rec_off + 0x28:rec_off + 0x7C])
        # composes with the 2026 venue renames in either order
        a, _ = mv.rost_rename(after)
        b, _ = hv.rost_highmark(mv.rost_rename(data)[0])
        self.assertEqual(a, b)


class Composition(unittest.TestCase):
    def test_the_venue_art_leaves_s03_to_highmark(self):
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        art = dict(venues={p: None for p in ("s03", "s23", "s22")}, league={"nfl_shield": {}}, skipped=[])
        with_hm = [p for p, _t in mv.venues_to_write(art, highmark=True)]
        without = [p for p, _t in mv.venues_to_write(art)]
        self.assertIn("s03", without)
        self.assertNotIn("s03", with_hm)
        self.assertEqual(set(without) - set(with_hm), {"s03"})
        both = [p for p, _t in mv.venues_to_write(art, highmark=True, sofi=True)]
        self.assertEqual(set(without) - set(both), {"s03", "s23", "s24"})

    def test_option_is_off_in_every_preset(self):
        from mod_editor.core import mod_build
        for name, values in mod_build.PRESETS.items():
            self.assertIs(values.get("modern_highmark"), False, name)
        self.assertIn("modern_highmark", mod_build.availability())
        from mod_editor.core import nfl2k5_build_settings as bs
        self.assertIn("modern_highmark", bs.FEATURE_KEYS)


@unittest.skipUnless(EXTRACTED.is_dir() and hm.PINS_PATH.is_file(), "needs the hydrated retail archive and pins")
class Pins(unittest.TestCase):
    @requires_real_pack("modern_highmark")
    def test_compiled_stretches_equal_their_pins(self):
        retail = hm.read_retail(EXTRACTED)
        for name in ("s03dd.iff", "s03as.iff"):
            model, info = hm.model_bundle(retail[name], name, hm.build(), cameras=hm.highmark_shots(),
                                          dry_bundle=retail[hm.dry_of(name)])
            self.assertEqual(len(model), len(retail[name]))
            start, end = hm.stretch(retail[name])
            pin = hm._pin(name)
            self.assertEqual((pin["offset"], pin["length"]), (start, end - start))
            self.assertEqual(hm.sha(model[start:end]), pin["model_sha256"], name)
            self.assertEqual(hm.sha(retail[name][start:end]), pin["retail_sha256"])
            # b81: rebuilt from photographs, up to 233,984 decoded bytes over the 2004 scene. Measured in a running game (12/22, 128 MB, Buffalo
            # with 399,488 bytes over): 15.6 MB of main memory free. At 64 MB test_nfl2k5_memory_budget checks the whole sum with this row.
            self.assertLessEqual(info["system"] + info["video"],
                                 info["retail_system"] + info["retail_video"] + 232 * 1024)

    def test_every_bundle_is_pinned_and_under_retail(self):
        pins = hm.model_pins()
        self.assertEqual(sorted(p["name"] for p in pins["bundles"]), sorted(hm.VARIANTS))
        for p in pins["bundles"]:
            self.assertLess(p["vertices"], 30000)

    def test_the_field_fits_with_the_stripes_and_the_bills_art(self):
        from mod_editor.core import nfl2k5_sofi_model as sm
        ml = sm._ml()
        retail = hm.read_retail(EXTRACTED)
        name = "s03dd.iff"
        chunk = ml.bundle_scenes(retail[name])["field"]
        team = {"endzone_N_M": np.full((128, 256, 4), (198, 12, 48, 235), np.uint8)}
        span, info = hm.field_span(retail[name], name, team=team)
        self.assertEqual(len(span), 32 + chunk.stored_size)
        out = bytes(retail[name][:chunk.offset]) + span + bytes(retail[name][chunk.offset + len(span):])
        rec, dec = ml._scene(out, ml.bundle_scenes(out)["field"])
        g = sm._field_shape(rec, "A_grass_color")
        st0, st1 = sm._stream(g, 0), sm._stream(g, 1)
        su, sv, ou, ov = struct.unpack_from("<4f", dec, g["record_offset"] + 0x30)
        for i in sm._submesh_vertices(rec, dec, g, hm.GRASS_MATERIAL):
            _x, _y, z = struct.unpack_from("<3f", dec, st0["offset"] + st0["stride"] * i)
            qu = struct.unpack_from("<h", dec, st1["offset"] + st1["stride"] * i + 4)[0]
            self.assertAlmostEqual(qu / 32767.0 * su + ou, (45.72 - z / 100.0) / 91.44, places=3)


    def test_each_end_zone_takes_its_own_art(self):
        """With a south set in the art root, the panels at +z show the north art in their textures' bottom halves and
        the panels at -z the south art in the top halves (each panel's V squeezed into its half); without one, both ends
        keep the north art over the whole texture and the retail V."""
        from mod_editor.core import nfl2k5_sofi_model as sm
        ml = sm._ml()
        retail = hm.read_retail(EXTRACTED)
        name = "s03dd.iff"
        chunk = ml.bundle_scenes(retail[name])["field"]
        rec, dec = ml._scene(retail[name], chunk)
        north = {f"endzone_N_{p}": np.full((128, 256, 4), (200, 10, 40, 255), np.uint8) for p in "LMR"}
        south = {f"endzone_S_{p}": np.full((128, 256, 4), (10, 40, 200, 255), np.uint8) for p in "LMR"}
        g = sm._field_shape(rec, "A_grass_color")
        st0, st1 = sm._stream(g, 0), sm._stream(g, 1)

        def ends(out):
            _su, sv, _ou, ov = struct.unpack_from("<4f", out, g["record_offset"] + 0x30)
            got = {}
            for end in "NS":
                for p in "LMR":
                    for i in sm._submesh_vertices(rec, out, g, f"endzone_{end}_{p}"):
                        z = struct.unpack_from("<3f", out, st0["offset"] + st0["stride"] * i)[2]
                        v = struct.unpack_from("<h", out, st1["offset"] + st1["stride"] * i + 6)[0] / 32767.0 * sv + ov
                        got.setdefault("north" if z > 0 else "south", []).append(v)
            return got
        painted = hm.paint_field(dec, rec, chunk.system_bytes, "d", team=dict(north, **south))
        v = ends(painted)
        self.assertTrue(all(0.5 <= x <= 1.0 for x in v["north"]) and all(0.0 <= x <= 0.5 for x in v["south"]))
        rows = ml.texture_rows(rec)
        for p in "LMR":
            rgba, _pal = ml.read_p8(painted, chunk.system_bytes, rows[f"endzone_N_{p}"])
            top, bottom = rgba[:64, :, :3].reshape(-1, 3).mean(0), rgba[64:, :, :3].reshape(-1, 3).mean(0)
            self.assertGreater(top[2], top[0])          # the south (blue) art on the top half, for the panels at -z
            self.assertGreater(bottom[0], bottom[2])    # the north (red) art on the bottom half, for the panels at +z
        plain = hm.paint_field(dec, rec, chunk.system_bytes, "d", team=north)
        self.assertEqual(ends(plain), ends(dec))


class ReleaseCatalog(unittest.TestCase):
    def test_the_reviewed_release_catalog_carries_the_art(self):
        """Every authored PNG ships as an exact reviewed catalog entry, and the release checker pins the catalog."""
        import hashlib
        from PIL import Image
        catalog_path = ROOT / "packaging" / "nfl2k5_scorebug_template_pngs.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))["files"]
        allow = set((ROOT / "packaging" / "release-allowlist.txt").read_text(encoding="utf-8").split())
        pngs = sorted((hm.DATA_DIR / "art").rglob("*.png"))
        manifest = json.loads((hm.DATA_DIR / "art" / "art.json").read_text(encoding="utf-8"))["art"]
        from mod_editor.core import nfl2k5_official_marks as official
        external = [p for p in official.CATALOG if p.startswith("data/nfl2k5_highmark_model/art/")]
        self.assertEqual(len(pngs) + len(external), len(manifest))
        for png in pngs:
            rel = png.relative_to(ROOT).as_posix()
            row = catalog[rel]
            self.assertEqual((row["sha256"], row["size"]), (hashlib.sha256(png.read_bytes()).hexdigest(), png.stat().st_size), rel)
            self.assertEqual((row["width"], row["height"]), Image.open(png).size, rel)
            self.assertIn(rel, allow)
        checker = (ROOT / "packaging" / "check_2k5_mod_studio_release.py").read_text(encoding="utf-8")
        digest = hashlib.sha256(catalog_path.read_bytes()).hexdigest()
        self.assertIn(f'SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256 = "{digest}"', checker)


if __name__ == "__main__":
    unittest.main()
