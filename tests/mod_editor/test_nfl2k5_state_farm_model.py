"""State Farm Stadium model (st3): geometry, the roof drawn open with its parked panels and Brunel trusses, the end
boards' feed crop, markers, cameras, the collapsed cityscape, and the field with the Cardinals' art on tf's palette."""
import math
import sys
import unittest
from official_marks_fixture import requires_real_pack
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mod_editor.core import nfl2k5_state_farm_model as sf  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sf.build()

    def test_budget(self):
        total = sum(m.count() for m in self.model.meshes.values())
        self.assertLess(total, 22000)
        for m in self.model.meshes.values():
            self.assertLess(m.count(), 0xFFFF, m.name)

    def test_field_wall_clears_the_sideline_props(self):
        """The wall stays outside the retail s00 sideline props (x -36.1 to 36.1; z -61.9 to 59.3)."""
        loop = self.model.loop
        side = [lp for lp in loop if abs(lp.z) < 40]
        self.assertGreaterEqual(min(lp.x for lp in side if lp.x > 0), 37.1)
        self.assertLessEqual(max(lp.x for lp in side if lp.x < 0), -37.1)
        end = [lp for lp in loop if abs(lp.x) < 12]
        self.assertGreaterEqual(min(lp.z for lp in end if lp.z > 0), 59.3 + 1.0)        # the tray end, measured on the solved photographs
        self.assertLessEqual(max(lp.z for lp in end if lp.z < 0), -62.9)

    def test_the_stands_fit_inside_the_drum(self):
        """Every seat and every fan stands inside the silver shells (the tray's end south of the bowl is a wall of its own)."""
        from mod_editor.core import nfl2k5_sofi_model as sm
        ring = [(float(q[0]), float(q[1])) for i in range(len(sf.DRUM)) for q in
                (self.model.drum_at(i, t)[0] for t in (0.0, 0.25, 0.5, 0.75))]
        seen = 0
        for m in self.model.meshes.values():
            for mat in ("crowd", "sf_seat_front", "sf_seat_mid", "sf_seat_back"):
                for i in {i for st in m.groups.get(mat, ()) for i in st}:
                    x, _y, z = m.P[i]
                    seen += 1
                    self.assertTrue(sm._point_in_poly(x, z, ring), (m.name, mat, round(x, 1), round(z, 1)))
        self.assertGreater(seen, 2000)

    def test_the_club_ribbon_has_no_bare_piece(self):
        """The LED line of 2024: every bare piece of the club level's edge carries its picture, 10 cm before it, at the place where
        the neighbours leave it; the shape stands behind all others, so their baked light stays valid."""
        m = self.model
        self.assertEqual(list(m.meshes)[-1], "late_sign_ribbon")
        late = m.meshes["late_sign_ribbon"]
        self.assertEqual(len(m.ribbon_gaps), 4)
        lit = {}
        for name, mesh in m.meshes.items():
            if name.startswith("sf_club"):
                for strip in mesh.groups.get("LIGHT_sf_ribbon", ()):
                    for i in strip:
                        lit.setdefault(tuple(round(c, 2) for c in mesh.P[i]), mesh.UV[i])
        for k, (a, b, y0, _y1, _per) in enumerate(m.ribbon_gaps):
            for j, lp in enumerate((a, b)):
                near = lit[tuple(round(c, 2) for c in (lp.x, y0, lp.z))]
                self.assertAlmostEqual(late.UV[4 * k + j][0], near[0], places=6)
                self.assertLess(np.hypot(late.P[4 * k + j][0], late.P[4 * k + j][2]), np.hypot(lp.x, lp.z))

    def test_the_roof_is_open_over_the_field_and_covers_the_stands(self):
        """The opening covers the whole field of play (the sidelines at 24.4 m, the end lines at 54.9 m); every rim lies
        under the fixed roof with 3 m or more over it; the crown is the rails' tangent point, 206 ft over the field (the solved
        photographs put the top chords 60 to 65 m over the field, so the published height counts from there, not the street)."""
        m = self.model
        for x in (-24.4, 24.4):
            for z in (-54.8, 54.8):
                self.assertTrue(m.in_opening(x, z))
        seen = 0
        for mesh in m.meshes.values():
            for mat in ("sf_seat_front", "sf_seat_mid", "sf_seat_back"):
                for i in {i for st in mesh.groups.get(mat, ()) for i in st}:
                    x, y, z = mesh.P[i]
                    if y < 20.0:                                  # the 400 level; the front rows of the lower bowl lie under the sky
                        continue
                    seen += 1
                    self.assertFalse(m.in_opening(x, z), (mesh.name, round(x, 1), round(z, 1)))
                    self.assertGreater(m.roof_under(x, z), y + 3.0, (mesh.name, round(x, 1), round(y, 1), round(z, 1)))
        self.assertGreater(seen, 100)
        self.assertAlmostEqual(sf.PARAMS["roof"]["crown"], 206 * 0.3048, delta=0.1)

    def test_the_panels_are_parked_open_over_the_ends(self):
        """Each retractable panel (78.6 x 83.8 m) sits over the fixed roof beyond the opening's end, above the fabric
        (main, 2026-09-27: the panels shown parked open so the opening reads as a roof that is open)."""
        m = self.model
        q = sf.PARAMS["roof"]
        mesh = m.meshes["sf_panels"]
        P = np.array([mesh.P[i] for st in mesh.groups["sf_panel_top"] for i in st])
        for sgn in (-1, 1):
            half = P[np.sign(P[:, 2]) == sgn]
            self.assertTrue(len(half))
            self.assertGreaterEqual(float(np.min(np.abs(half[:, 2]))), q["oz"] - 1e-6)
            top = {}
            for x, y, z in half:                    # the panels' sides hang from their top down to the fixed roof
                top[round(x, 2), round(z, 2)] = max(y, top.get((round(x, 2), round(z, 2)), -1e9))
            for (x, z), y in top.items():
                self.assertGreater(y, m.roof_top(x, z) + 0.5)
        for side in "ew":
            self.assertIn("sf_brunel", m.meshes[f"sf_truss_{side}"].groups)

    def test_the_boards_stand_at_the_ends_facing_the_field(self):
        """The north board 30 x 117 ft (Daktronics 2022) and the wider south board, each at its end facing the field, with a
        crop of the feed picture at its own aspect."""
        q = sf.PARAMS["boards"]
        self.assertAlmostEqual(q["north"]["w"], 117 * 0.3048, delta=0.1)
        self.assertAlmostEqual(q["north"]["h"], 30 * 0.3048, delta=0.1)
        self.assertGreater(q["south"]["w"], q["north"]["w"])
        north, south = self.model.board_frames
        for b, side in ((north, "north"), (south, "south")):
            w, h = q[side]["w"], q[side]["h"]
            self.assertEqual((b["width"], b["height"]), (w, h))
            (u0, u1), (v0, v1) = self.model.board_crop(w / h)
            self.assertLessEqual(u1, 0.625 + 1e-9)
            self.assertLessEqual(v1, 0.875 + 1e-9)
            self.assertAlmostEqual((u1 - u0) * 1024 / ((v1 - v0) * 512), w / h, places=3)
            self.assertLess(float(np.dot(b["face"], b["centre"])), 0.0)
        self.assertLess(float(north["centre"][2]), 0.0)
        self.assertGreater(float(south["centre"][2]), 0.0)

    def test_the_drum_wordmarks_stand_proud_of_one_shell(self):
        """The State Farm mark on both long sides: at its real shape, upright, readable from outside, in front of the silver
        everywhere and clear of the dark slots on either side of its shell."""
        m = self.model
        g = m.meshes["sf_facade_logo"]
        P, U = np.array(g.P, float), np.array(g.UV, float)
        slots = [np.array(d[:2], float) for d in sf.DRUM]
        faces = {n: x for n, x in m.meshes.items() if n.startswith("sf_facade") and n != "sf_facade_logo"}
        D = np.concatenate([np.array([x.P[i] for i in sorted({i for st in x.groups["sf_drum"] for i in st})]) for x in faces.values()])
        for side in (-1, 1):
            k = [i for i in range(len(P)) if P[i, 0] * side > 0]
            self.assertEqual(len(k), 4)
            corner = {tuple(np.round(U[i]).astype(int)): P[i] for i in k}
            right, rise = corner[1, 1] - corner[0, 1], corner[0, 0] - corner[0, 1]
            w, h = float(np.linalg.norm(right)), float(np.linalg.norm(rise))
            face = np.cross(right / w, rise / h)
            self.assertGreater(face[0] * side, 0.9)                     # reads from outside
            self.assertGreater(rise[1] / h, 0.9)
            c = (corner[1, 1] + corner[0, 0]) / 2
            near = (np.abs((D - c) @ (right / w)) <= w / 2) & (np.abs(D[:, 1] - c[1]) <= h / 2)
            if near.any():
                self.assertLess(float(((D - c) @ face)[near].max()), 0.0, side)
            for q in slots:
                along = float((np.array([q[0], c[1], q[1]]) - c) @ (right / w))
                if abs(float((np.array([q[0], c[1], q[1]]) - c) @ face)) < 25.0:
                    self.assertGreater(abs(along), w / 2, (side, tuple(q)))

    def test_materials(self):
        mats = {mat for m in self.model.meshes.values() for mat in m.groups}
        self.assertTrue({"sf_seat_front", "sf_seat_mid", "sf_seat_back", "crowd", "sf_fabric_under", "sf_fabric_top",
                         "sf_panel_top", "sf_truss", "sf_drum", "sf_logo", "LIGHT_sf_board_sign", "sf_redzone", "sf_north_wall", "env_band", "env_lot", "env_far"} <= mats)
        self.assertTrue(mats <= set(sf.MATERIALS) | {"crowd", "jumbo_tron"}, mats - set(sf.MATERIALS))
        self.assertFalse({mat for mat in mats if "usb" in mat})

    def test_markers(self):
        self.assertEqual(len(self.model.markers["jumbo"]), 2)
        self.assertGreaterEqual(len(self.model.light_points), 16)
        self.assertEqual(len(sf.flare_points(self.model)), 4)

    def test_crowd_uv_convention(self):
        for m in self.model.meshes.values():
            for strip in m.groups.get("crowd", ()):
                us = [m.UV[i][0] for i in strip]
                self.assertGreaterEqual(min(us), 0.0)
                self.assertLessEqual(max(us), 1.0)
                self.assertLess(max(us) - min(us), 0.25)


class Cameras(unittest.TestCase):
    def test_no_shot_lets_the_feed_screens_fill_the_view(self):
        """The feed screens show the game's own frame, so a shot the screens fill feeds back to solid white (st, PROVED IN
        GAME at AT&T Stadium, 2026-09-27): over every shot's 8 s path the screens cover at most 25 % of the frame."""
        from mod_editor.core import nfl2k5_usbank_model as usb
        model = sf.build()
        for k, shot in enumerate(sf.state_farm_shots()):
            worst, _trace = usb.feed_coverage(model, shot)
            self.assertLessEqual(worst, usb.FEED_COVERAGE_LIMIT, (k + 1, round(worst, 3)))

    def test_every_shot_wants_what_its_camera_can_carry(self):
        from mod_editor.core import nfl2k5_sofi_model as sm
        for shot, present in zip(sf.state_farm_shots(), sf.CAMERA_COMPONENTS_PRESENT):
            self.assertEqual(sm.effective_shot(shot, present)["eye"], shot["eye"])
            for comp in shot.get("rates", {}):
                self.assertIn(comp, present)

    def test_two_exterior_shots(self):
        outside = [s for s in sf.state_farm_shots() if max(abs(s["eye"][0]), abs(s["eye"][2])) > 150]
        self.assertGreaterEqual(len(outside), 2)

    def test_eyes_stay_in_the_open(self):
        model = sf.build()
        P = np.concatenate([np.array(m.P) for m in model.meshes.values() if m.P and m.name != "sf_hills"])
        for k, s in enumerate(sf.state_farm_shots()):
            r = s.get("rates", {})
            for t in np.linspace(0, 8, 9):
                eye = np.array(s["eye"]) + np.array([r.get("x", 0), r.get("y", 0), r.get("z", 0)]) * t
                self.assertGreater(np.min(np.linalg.norm(P - eye, axis=1)), 3.0, (k, t))

    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    def test_the_camera_table_matches_the_retail_scenes(self):
        from mod_editor.core import nfl2k5_metlife_model as mm
        from mod_editor.core import nfl2k5_sofi_model as sm
        retail = sf.read_retail(EXTRACTED)
        for name in ("s00dd.iff", "s00ns.iff"):
            _c, dec = mm._cameras_chunk(retail[name])
            self.assertEqual(tuple(sm.camera_components(dec)), sf.CAMERA_COMPONENTS_PRESENT, name)


class _Entry:
    def __init__(self, size):
        self.virtual_offset, self.size = 0, size


class _Archive:
    def __init__(self, data):
        self.data = bytes(data)

    def read(self, offset, size):
        return self.data[offset:offset + size]


@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class Field(unittest.TestCase):
    """The Cardinals' end zones and a new midfield quad, the grass and apron on tf's palette in the bundle's own light
    class (s00 is open air: the rain bundle takes tf's rain look); Modern surfaces keeps the field and reads it applied."""

    @classmethod
    @requires_real_pack("modern_state_farm")
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_modern_surfaces as ms
        from mod_editor.core import nfl2k5_sofi_model as sm
        ml = sm._ml()
        retail = sf.read_retail(EXTRACTED)
        cls.name = name = "s00dr.iff"
        cls.retail = retail[name]
        _n, model, cls.minfo = sf._compile((name, retail[name], retail[sf.dry_of(name)]))
        logo = np.zeros((256, 256, 4), np.uint8)
        logo[:128, :, :] = (151, 35, 63, 255)
        team = {"endzone_N_M": np.full((128, 256, 4), (151, 35, 63, 255), np.uint8),
                "endzone_S_M": np.full((128, 256, 4), (255, 255, 255, 255), np.uint8), "center_logo": logo}
        field, cls.info = sf.field_span(retail[name], name, team=team)
        chunk = ml.bundle_scenes(retail[name])["field"]
        cls.span_size = 32 + chunk.stored_size
        cls.field = field
        cls.ours = model[:chunk.offset] + field + model[chunk.offset + len(field):]
        cls.after, cls.rec = ms.surface_bundle(cls.ours, name, indoor=False)

    def test_the_bundle_keeps_its_size_and_decodes_under_retail(self):
        self.assertEqual(len(self.ours), len(self.retail))
        self.assertEqual(len(self.field), self.span_size)
        # b81: rebuilt from photographs, up to 50,176 decoded bytes over the 2004 scene (the last 1,152: the club ribbon without a
        # gap). Measured in a running game (12/22, 128 MB, Buffalo
        # with 399,488 bytes over): 15.6 MB of main memory free. At 64 MB test_nfl2k5_memory_budget checks the whole sum with this row.
        self.assertLessEqual(self.minfo["system"] + self.minfo["video"],
                             self.minfo["retail_system"] + self.minfo["retail_video"] + 50 * 1024)

    def test_the_field_is_on_tfs_palette_in_the_rain_light(self):
        from mod_editor.core import nfl2k5_modern_surfaces as ms
        surf = self.info["surface"]
        self.assertEqual((surf["look"], surf["light"]), (ms.venue_look("s00"), "rain"))
        self.assertIsNotNone(self.info["midfield"])

    def test_modern_surfaces_keeps_this_field_and_reads_it_applied(self):
        from mod_editor.core import nfl2k5_modern_surfaces as ms
        self.assertFalse(self.rec["field"]["refit"])
        at, size = ms.bundle_sites(self.ours)["field"]
        self.assertEqual(self.after[at:at + size], self.ours[at:at + size])
        row = ms.bundle_report(_Archive(self.after), self.name, _Entry(len(self.after)), None, deep=True)
        self.assertEqual(row["state"], "applied", row)



@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class VenueRow(unittest.TestCase):
    def test_the_row_names_state_farm_and_stays_open_air(self):
        import struct
        from mod_editor.core import nfl2k5_modern_metlife as ml
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        from mod_editor.core import nfl2k5_roster_records as rr
        from mod_editor.core import nfl2k5_state_farm_venue as sv
        from mod_editor.core import nfl2k5_lucas_oil_venue as lv_
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(EXTRACTED)
        with ml._outer_image()(str(EXTRACTED)) as archive:
            e = archive.entries[sv.ROST_OUTER_INDEX]
            data = archive.read(e.virtual_offset, e.size)
        self.assertEqual(sv.rost_state(data), "retail")
        after, receipt = sv.rost_state_farm(data)
        self.assertEqual(len(after), len(data))
        self.assertEqual(sv.rost_state(after), "applied")
        self.assertEqual(sv.rost_state_farm(after)[0], after)
        H = rr.RESOURCE_HEADER_SIZE
        rec_off = receipt["records"][0]["record_offset"]
        block = receipt["records"][0]["block"]
        for i in [i - H for i, (a, b) in enumerate(zip(data, after)) if a != b]:
            self.assertTrue(block[0] <= i < block[1] or rec_off <= i < rec_off + 0x80, i)
        body = after[H:]
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x18)[0], 0)
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x1C)[0], 1)
        self.assertEqual(struct.unpack_from("<I", body, rec_off + 0x04)[0], sv.CAPACITY)
        self.assertEqual(body[rec_off + 0x28:rec_off + 0x7C], data[H:][rec_off + 0x28:rec_off + 0x7C])
        # the header's section pointer (s00's name opens the pool) keeps pointing at the pool's start
        self.assertEqual(struct.unpack_from("<i", body, rec_off - 4)[0], struct.unpack_from("<i", data[H:], rec_off - 4)[0])
        self.assertEqual(rec_off - 4 + struct.unpack_from("<i", body, rec_off - 4)[0] - 1, block[0])
        a, _ = mv.rost_rename(after)
        b, _ = sv.rost_state_farm(mv.rost_rename(data)[0])
        self.assertEqual(a, b)
        c, _ = lv_.rost_lucas_oil(after)
        d_, _ = sv.rost_state_farm(lv_.rost_lucas_oil(data)[0])
        self.assertEqual(c, d_)


class Composition(unittest.TestCase):
    def test_the_venue_art_leaves_s00_to_state_farm(self):
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        art = dict(venues={p: None for p in ("s00", "s11", "s15", "s22")}, league={"nfl_shield": {}}, skipped=[])
        with_it = [p for p, _t in mv.venues_to_write(art, state_farm=True)]
        without = [p for p, _t in mv.venues_to_write(art)]
        self.assertEqual(set(without) - set(with_it), {"s00"})

    def test_option_is_off_in_every_preset_and_runs_before_modern_surfaces(self):
        import inspect
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_build_settings as bs
        for name, values in mod_build.PRESETS.items():
            self.assertIs(values.get("modern_state_farm"), False, name)
        self.assertIn("modern_state_farm", mod_build.availability())
        self.assertIn("modern_state_farm", bs.FEATURE_KEYS)
        src = inspect.getsource(mod_build)
        steps = [src.index(f'{{"step": "{k}"') for k in ("modern_venues_2026", "modern_lucas_oil", "modern_state_farm",
                                                         "modern_surfaces")]
        self.assertEqual(steps, sorted(steps))

    @requires_real_pack("modern_state_farm")
    def test_the_4x_pack_names_a_master_for_every_material(self):
        import nfl2k5_state_farm_model_pack as pack
        from mod_editor.core import nfl2k5_stadium_environment as env
        for material in sf.MATERIALS:
            rel = pack.master_for(material, None, "d")
            art = env.ART_DIR if material.startswith("env_") else sf.ART_DIR
            self.assertTrue(sf.official.resolve_path(art / rel).is_file(), (material, rel))


@unittest.skipUnless(EXTRACTED.is_dir() and sf.PINS_PATH.is_file(), "needs the hydrated retail archive and pins")
class Pins(unittest.TestCase):
    @requires_real_pack("modern_state_farm")
    def test_compiled_stretches_equal_their_pins(self):
        retail = sf.read_retail(EXTRACTED)
        for name in ("s00dd.iff", "s00ns.iff"):
            model, info = sf.model_bundle(retail[name], name, sf.build(), cameras=sf.state_farm_shots(),
                                          dry_bundle=retail[sf.dry_of(name)])
            start, end = sf.stretch(retail[name])
            pin = sf._pin(name)
            self.assertEqual((pin["offset"], pin["length"]), (start, end - start))
            self.assertEqual(sf.sha(model[start:end]), pin["model_sha256"], name)
            self.assertEqual(sf.sha(retail[name][start:end]), pin["retail_sha256"])
            # the environment kit spends most of pass 2's margin; 4 KB stays spare (8.6 KB at the kit's first pass)
            # b81: rebuilt from photographs, up to 50,176 decoded bytes over the 2004 scene (the last 1,152: the club ribbon without a
            # gap). Measured in a running game (12/22, 128 MB, Buffalo
            # with 399,488 bytes over): 15.6 MB of main memory free. At 64 MB test_nfl2k5_memory_budget checks the whole sum with this row.
            self.assertLessEqual(info["system"] + info["video"],
                                 info["retail_system"] + info["retail_video"] + 50 * 1024)

    def test_every_bundle_is_pinned_and_the_registry_pins_the_ends(self):
        import json
        pins = sf.model_pins()
        self.assertEqual(sorted(p["name"] for p in pins["bundles"]), sorted(sf.VARIANTS))
        text = sf.PINS_PATH.read_text(encoding="utf-8")
        self.assertEqual(text, json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n")
        registry = json.loads((ROOT / "mod_editor" / "capabilities" / "registry.v1.json").read_text(encoding="utf-8"))
        row = next(c for c in registry["capabilities"] if c["id"] == "nfl2k5.stadiums_fields.modern_state_farm")
        first, last = sf._pin("s00dd.iff"), sf._pin("s00ns.iff")
        self.assertEqual(row["source_container"]["hash_pins"], [first["retail_sha256"], first["model_sha256"],
                                                                 last["retail_sha256"], last["model_sha256"]])


class ReleaseCatalog(unittest.TestCase):
    def test_the_reviewed_release_catalog_carries_the_art(self):
        import hashlib
        import json
        from PIL import Image
        catalog_path = ROOT / "packaging" / "nfl2k5_scorebug_template_pngs.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))["files"]
        allow = set((ROOT / "packaging" / "release-allowlist.txt").read_text(encoding="utf-8").split())
        pngs = sorted(sf.ART_DIR.rglob("*.png"))
        manifest = json.loads((sf.ART_DIR / "art.json").read_text(encoding="utf-8"))["art"]
        from mod_editor.core import nfl2k5_official_marks as official
        external = [p for p in official.CATALOG if p.startswith("data/nfl2k5_state_farm_model/art/")]
        self.assertEqual(len(pngs) + len(external), len(manifest))
        for png in pngs:
            rel = png.relative_to(ROOT).as_posix()
            row = catalog[rel]
            self.assertEqual((row["sha256"], row["size"]), (hashlib.sha256(png.read_bytes()).hexdigest(), png.stat().st_size), rel)
            with Image.open(png) as image:
                self.assertEqual((row["width"], row["height"]), image.size, rel)
            self.assertIn(rel, allow)
        for rel in ("mod_editor/core/nfl2k5_state_farm_model.py", "mod_editor/core/nfl2k5_state_farm_venue.py",
                    "data/nfl2k5_state_farm_model/footprint.json", "data/nfl2k5_state_farm_model/pins.json",
                    "data/nfl2k5_state_farm_model/art/art.json"):
            self.assertIn(rel, allow)
        checker = (ROOT / "packaging" / "check_2k5_mod_studio_release.py").read_text(encoding="utf-8")
        digest = hashlib.sha256(catalog_path.read_bytes()).hexdigest()
        self.assertIn(f'SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256 = "{digest}"', checker)


if __name__ == "__main__":
    unittest.main()
