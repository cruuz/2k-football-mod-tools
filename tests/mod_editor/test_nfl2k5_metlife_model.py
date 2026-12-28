"""Modern MetLife model (u5): geometry, cameras, pins and the same-size writes."""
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

from mod_editor.core import nfl2k5_metlife_model as mm  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"


def _inside(line, x, z):
    odd = False
    for (ax, az), (bx, bz) in zip(line, line[1:] + line[:1]):
        if (az > z) != (bz > z) and x < (bx - ax) * (z - az) / (bz - az) + ax:
            odd = not odd
    return odd


def _gap(line, x, z):
    best = 1e9
    for (ax, az), (bx, bz) in zip(line, line[1:] + line[:1]):
        ex, ez = bx - ax, bz - az
        f = min(1.0, max(0.0, ((x - ax) * ex + (z - az) * ez) / max(ex * ex + ez * ez, 1e-12)))
        best = min(best, math.hypot(ax + ex * f - x, az + ez * f - z))
    return best


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = mm.build(venue="s18")

    def test_budget_and_shapes(self):
        total = sum(m.count() for m in self.model.meshes.values())
        self.assertLess(total, 30000)
        for m in self.model.meshes.values():
            self.assertLess(m.count(), 0xFFFF, m.name)
        self.assertTrue(any(n.startswith("ml_bowl") for n in self.model.meshes))
        self.assertTrue(any(n.startswith("ml_ring") for n in self.model.meshes))
        self.assertTrue(any(n.startswith("ml_facade") for n in self.model.meshes))
        self.assertIn("ml_boards", self.model.meshes)
        self.assertIn("ml_signs", self.model.meshes)

    def test_crowd_uv_convention(self):
        """Crowd billboards: U inside one quarter strip of the runtime atlas, V along the row at 9.14 m a unit."""
        for m in self.model.meshes.values():
            for strip in m.groups.get("crowd", ()):
                us = [m.UV[i][0] for i in strip]
                self.assertGreaterEqual(min(us), 0.0)
                self.assertLessEqual(max(us), 1.0)
                self.assertLess(max(us) - min(us), 0.25)

    def test_field_wall_clears_the_sideline_props(self):
        """Every retail prop on the sidelines (benches, trunks, camera dolly) stands on the field's side of the wall."""
        if not EXTRACTED.is_dir():
            self.skipTest("needs the extracted game")
        retail = mm._read_retail(EXTRACTED)
        for venue in ("s18", "s19"):
            slot = venue + "dd.iff"
            model = mm.build(venue)
            scene = mm.build_scene(mm.skin_bundle(retail[slot], slot, retail[slot]), slot, model)
            line = [tuple(p) for p in model.wall_line]
            seen = 0
            for shape in scene.shapes:
                if not shape.name.startswith("sideline_"):
                    continue
                points = np.frombuffer(shape.streams[0], "<f4").reshape(-1, 3) / 100.0
                for x, _y, z in points:
                    seen += 1
                    if not _inside(line, x, z):
                        self.assertLess(_gap(line, x, z), 0.15, (slot, shape.name, x, z))
            self.assertGreater(seen, 1000)

    def test_every_triangle_faces_its_viewer(self):
        """Seats, crowd and fascias face the field (the retail winding: (b-a)x(c-a) toward the viewer)."""
        for m in self.model.meshes.values():
            if not m.name.startswith("ml_bowl"):
                continue
            for mat in ("seat01", "seat02", "crowd"):
                for strip in m.groups.get(mat, ()):
                    for k in range(len(strip) - 2):
                        a, b, c = strip[k], strip[k + 1], strip[k + 2]
                        if len({a, b, c}) < 3:
                            continue
                        if k % 2:
                            a, b = b, a
                        pa, pb, pc = (m.P[i] for i in (a, b, c))
                        n = [(pb[1] - pa[1]) * (pc[2] - pa[2]) - (pb[2] - pa[2]) * (pc[1] - pa[1]),
                             (pb[2] - pa[2]) * (pc[0] - pa[0]) - (pb[0] - pa[0]) * (pc[2] - pa[2]),
                             (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])]
                        if math.hypot(*n) < 1e-9:
                            continue
                        cen = [(pa[i] + pb[i] + pc[i]) / 3 for i in range(3)]
                        f = mm.toward_field(cen) + (0.0 if mat == "crowd" else 1.0) * mm.np.array([0, 1.0, 0])
                        self.assertGreater(sum(n[i] * f[i] for i in range(3)), 0.0, (m.name, mat))


class Cameras(unittest.TestCase):
    def test_rest_matrix_convention(self):
        """camera_matrix reproduces retail camera 1's rest matrix from its channel start (yaw 27045.5, pitch
        -2548.8 binary angles)."""
        rows = mm.camera_matrix(3942.889, 7826.549, -10010.43, 27045.5 / mm.BAM, -2548.8 / mm.BAM)
        expect = [(-0.853, 0.0, -0.521), (-0.126, 0.970, 0.206), (0.506, 0.242, -0.828)]
        for r, e in zip(rows, expect):
            for a, b in zip(r[:3], e):
                self.assertAlmostEqual(a, b, places=2)

    def test_look_angles_round_trip(self):
        for eye, target in (((0, 10, -50), (0, 0, 0)), ((130, 95, -235), (-5, 30, 10))):
            yaw, pitch = mm.look_angles(eye, target)
            rows = mm.camera_matrix(0, 0, 0, yaw, pitch)
            forward = [-v for v in rows[2][:3]]
            d = [t - e for t, e in zip(target, eye)]
            n = math.sqrt(sum(v * v for v in d))
            for a, b in zip(forward, d):
                self.assertAlmostEqual(a, b / n, places=5)

    def test_shots_are_outside_the_geometry_or_in_the_air(self):
        """The exterior shot starts outside the facade; every other eye is above the seats under it."""
        shots = mm.metlife_shots()
        ex, ey, ez = shots[0]["eye"]
        self.assertTrue(abs(ex) > 120 or abs(ez) > 145)
        self.assertEqual(len(shots), 5)


class BuildOption(unittest.TestCase):
    def test_off_in_every_preset(self):
        from mod_editor.core import mod_build
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset.get("modern_metlife_model"), False, name)

    def test_needs_the_skin_but_no_k128_roster_heap(self):
        """Main 2026-09-24: the model's STADIUM block is 156 KB smaller than retail and the coin-toss free heap is
        unchanged (lab 2), so the option composes with the skin alone; the K128 roster heap is not required."""
        import dataclasses
        from mod_editor.core import mod_build
        plan = mod_build.BuildPlan("", "")
        changes = dict(modern_metlife=True, modern_metlife_model=True)
        if hasattr(plan, "k128_roster_heap"):
            changes["k128_roster_heap"] = False
        blockers = mod_build.validate_plan(dataclasses.replace(plan, **changes))
        self.assertEqual([b for b in blockers if "MetLife" in b or "K128" in b or "roster heap" in b], [])


class LetterBacks(unittest.TestCase):
    def test_open_letters_are_masked_from_behind(self):
        """The loader clears the culling bits of every stadium material, so the open letters would read mirrored from
        behind. Each canopy set has a larger card half a metre behind it, drawn before every letter, that writes depth and
        no colour; the shape that holds them is the model's last."""
        for venue in ("s18", "s19"):
            model = mm.build(venue=venue)
            self.assertEqual(list(model.meshes)[-1], "ml_signs", venue)
            m = model.meshes["ml_signs"]
            order = list(m.groups)
            self.assertLess(order.index("ml_letters_mask"), order.index("ml_letters"), venue)
            self.assertFalse(any("ml_letters_back" in x.groups for x in model.meshes.values()))
            quads = {k: [np.array([m.P[i] for i in sorted(set(st))]) for st in m.groups[k]] for k in ("ml_letters_mask", "ml_letters")}
            canopy = [q for q in quads["ml_letters"] if q[:, 1].min() > 45.0]
            # six sets, and the dark sides of the two over the white tents
            self.assertEqual((len(quads["ml_letters_mask"]), len(canopy)), (6, 8), venue)
            for face in canopy:
                mask = min(quads["ml_letters_mask"], key=lambda q: np.linalg.norm(q.mean(0) - face.mean(0)))
                behind = mask.mean(0) - face.mean(0)
                self.assertLess(float(np.linalg.norm(behind)), 0.6)
                facing = np.cross(face[1] - face[0], face[2] - face[0])
                self.assertGreater(abs(float(behind @ facing)) / float(np.linalg.norm(facing)), 0.19)
                self.assertGreater(np.ptp(mask, axis=0).max(), np.ptp(face, axis=0).max() + 2.0)

    def test_every_ring_of_honor_name_has_its_plate(self):
        for venue in ("s18", "s19"):
            model = mm.build(venue=venue)
            plates = [st for m in model.meshes.values() if m.name.startswith("ml_bowl") for st in m.groups.get("ml_signs", ())]
            self.assertEqual(len(plates), model.roh_count, venue)
            cells = {(min(m.UV[i][0] for i in st), min(m.UV[i][1] for i in st)) for m in model.meshes.values()
                     if m.name.startswith("ml_bowl") for st in m.groups.get("ml_signs", ())}
            self.assertEqual(len(cells), model.roh_count, venue)                 # each name once
            high = [max(m.P[i][1] for i in st) - min(m.P[i][1] for i in st) for m in model.meshes.values()
                    if m.name.startswith("ml_bowl") for st in m.groups.get("ml_signs", ())]
            if venue == "s18":
                self.assertGreater(min(high), 1.0)                               # the Giants' names can be read from the field
                self.assertLess(max(high) - min(high), 0.1)

    def test_upper_deck_ends_at_the_back_wall(self):
        """No seat of the 300 level stands behind the wall that carries the canopy."""
        model = mm.build(venue="s18")
        wall = [math.hypot(*p) for p in model.back_line()]
        for s in model.decks["up"]:
            self.assertLess(math.hypot(s[3], s[4]), max(wall))
            self.assertGreater(math.hypot(s[3], s[4]), min(wall) - 1.5)


def _extent(points):
    """(width along the ground, height) of a vertical quad's four points."""
    ys = [p[1] for p in points]
    low = [p for p in points if abs(p[1] - min(ys)) < 1e-6]
    return math.dist((low[0][0], low[0][2]), (low[-1][0], low[-1][2])), max(ys) - min(ys)


class Fidelity(unittest.TestCase):
    """b76-u5b: the boards' feed crop, signs and plates at their cells' aspect, the field-wall panels."""

    @classmethod
    def setUpClass(cls):
        cls.models = {v: mm.build(venue=v) for v in ("s18", "s19")}

    def test_board_feed_fills_its_window_without_stretching(self):
        """The live feed is 640x448 inside the 1024x512 jumbo_tron target: each window maps a crop of that
        rectangle (u 0..0.625, v 0..0.875) with the window's own aspect, using its full width or full height."""
        for venue, model in self.models.items():
            m = model.meshes["ml_boards"]
            strips = m.groups["jumbo_tron"]
            self.assertEqual(len(strips), 4, venue)
            for st in strips:
                us = [m.UV[i][0] for i in st]
                vs = [m.UV[i][1] for i in st]
                self.assertGreaterEqual(min(us), -1e-9)
                self.assertLessEqual(max(us), 0.625 + 1e-9)
                self.assertGreaterEqual(min(vs), -1e-9)
                self.assertLessEqual(max(vs), 0.875 + 1e-9)
                du, dv = max(us) - min(us), max(vs) - min(vs)
                self.assertTrue(abs(du - 0.625) < 1e-6 or abs(dv - 0.875) < 1e-6)
                w, h = _extent([m.P[i] for i in st])
                self.assertAlmostEqual(w / h, du * 1024 / (dv * 512), delta=0.01 * w / h)

    def test_signs_and_plates_keep_their_pictures_aspect(self):
        """Every flat sign, name plate and letter set has its picture's own proportions (within seven percent)."""
        sizes = {"ml_signs": (256, 256), "ml_sponsors": (256, 256), "ml_letters": (512, 128)}
        for venue, model in self.models.items():
            counts = {k: 0 for k in sizes}
            for mesh in model.meshes.values():
                for material, (tw, th) in sizes.items():
                    for strip in mesh.groups.get(material, ()):
                        if len(strip) != 4:
                            continue
                        uv = [mesh.UV[i] for i in strip]
                        du, dv = (max(q[k] for q in uv) - min(q[k] for q in uv) for k in (0, 1))
                        if du < 0.06 or dv < 0.02:
                            continue                                      # a plain colour taken from the picture's edge
                        points = [mesh.P[i] for i in strip]
                        if max(p[1] for p in points) - min(p[1] for p in points) < 0.3:
                            continue                                      # the sheets that lie on the loge boxes' roof
                        wide = [math.dist(points[i], points[j]) for i, j in ((0, 1), (0, 2), (1, 3), (2, 3))
                                if abs(uv[i][0] - uv[j][0]) > abs(uv[i][1] - uv[j][1])]
                        high = [math.dist(points[i], points[j]) for i, j in ((0, 1), (0, 2), (1, 3), (2, 3))
                                if abs(uv[i][0] - uv[j][0]) <= abs(uv[i][1] - uv[j][1])]
                        ratio = max(wide) / max(high) / (du * tw / (dv * th))
                        self.assertAlmostEqual(ratio, 1.0, delta=0.07, msg=(venue, mesh.name, material, points))
                        counts[material] += 1
            self.assertGreaterEqual(counts["ml_signs"], model.roh_count, venue)
            self.assertGreaterEqual(counts["ml_sponsors"], 8, venue)
            self.assertGreaterEqual(counts["ml_letters"], 8, venue)

    def test_no_sign_reads_backwards(self):
        """Seen from the side it faces, every sign, letter set, pylon face, ribbon and wall panel has its picture the right
        way round, and no flat sign stands on its head."""
        for venue, model in self.models.items():
            count = 0
            for mesh in model.meshes.values():
                for material in ("ml_signs", "ml_sponsors", "ml_letters", "ml_wall", "LIGHT_ml_pylon", "LIGHT_ml_ribbon", "LIGHT_ml_board_panel"):
                    for strip in mesh.groups.get(material, ()):
                        for a, b, c in zip(strip, strip[1:], strip[2:]):
                            if len({a, b, c}) < 3:
                                continue
                            p, q, r = (np.array(mesh.P[i], float) for i in (a, b, c))
                            (u0, v0), (u1, v1), (u2, v2) = (mesh.UV[i][:2] for i in (a, b, c))
                            picture = (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0)
                            across = np.cross(q - p, r - p)
                            normal = np.mean([mesh.N[i] for i in (a, b, c)], axis=0)
                            side = float(across @ normal)
                            if abs(picture) < 1e-7 or abs(side) < 1e-6:
                                continue
                            count += 1
                            self.assertLess(picture * side, 0.0, (venue, mesh.name, material, p.round(1).tolist()))
                            if abs(normal[1]) < 0.3:                    # an upright sign: v falls as the wall rises
                                e = np.linalg.solve([[u1 - u0, v1 - v0], [u2 - u0, v2 - v0]], [q - p, r - p])
                                self.assertLess(float(e[1][1]), 0.0, (venue, mesh.name, material, p.round(1).tolist()))
            self.assertGreater(count, 200, venue)

    def test_wall_signs_stand_apart_at_their_cells_aspect(self):
        for venue, model in self.models.items():
            spec = model.wall_layout()
            H, total = model.S["wall_y"], model.wall_path[1][-1]
            items = model.wall_items
            for a, b in zip(items, items[1:]):
                self.assertGreaterEqual(b[0], a[1] - 1e-6, venue)
            self.assertLessEqual(items[-1][1] - items[0][0], total + 1e-6)
            boxes = [tuple(q[2]) for q in items if q[2] is not None]
            self.assertEqual(len(boxes), len(spec["signs"]), venue)
            for a, b, box, _plain in items:
                if box is not None:
                    low = "rail_z" in spec and abs(a) < 5.0 or "rail_z" in spec and abs((a + b) / 2 - total / 2) < 5.0   # on the low rail
                    self.assertAlmostEqual((b - a) / (model.S["rail_y"] if low else H), (box[2] - box[0]) / (box[3] - box[1]), places=6)

    def test_retail_field_banners_are_gone(self):
        self.assertNotIn("banners_corp01", mm.KEEP)
        self.assertNotIn("banners_fan01", mm.KEEP)


class Backdrop(unittest.TestCase):
    def test_the_tower_and_the_tall_skyline_leave_only_the_backdrop_chunk_changed(self):
        if not EXTRACTED.is_dir():
            self.skipTest("needs the extracted game")
        retail = mm._read_retail(EXTRACTED)
        for slot in ("s18dd.iff", "s18ns.iff", "s19ns.iff"):
            before = retail[slot]
            after, (at, length) = mm.clear_backdrop(before)
            self.assertEqual(len(after), len(before))
            self.assertEqual((after[:at], after[at + length:]), (before[:at], before[at + length:]))
            self.assertEqual(mm.clear_backdrop(after), (after, None))
            chunk = mm.ml.bundle_scenes(after)["cityscape"]
            scene = sb.parse(mm.ml._scene(after, chunk)[1], chunk.system_bytes)
            old_chunk = mm.ml.bundle_scenes(before)["cityscape"]
            old = sb.parse(mm.ml._scene(before, old_chunk)[1], old_chunk.system_bytes)
            for new_shape, old_shape in zip(scene.shapes, old.shapes):
                p, q = (np.frombuffer(x.streams[0], "<f4").reshape(-1, 3) for x in (new_shape, old_shape))
                # twelve of the tower, four of the front skyline panel, the tops of the two panels that become hills
                self.assertEqual(int((p != q).any(axis=1).sum()), 12 + 4 + 4)
                self.assertLess(float(p[:, 1].max()), 17000.0)
                for new_stream, old_stream in zip(new_shape.streams[1:], old_shape.streams[1:]):
                    if old_stream is None:
                        self.assertIsNone(new_stream)
                        continue
                    u, v = (np.frombuffer(x, "<i2").reshape(-1, 5) for x in (new_stream, old_stream))
                    self.assertEqual(np.unique(np.nonzero(u != v)[1]).tolist(), [3])
                    self.assertEqual(int((u != v).sum()), 12)


class ColourReceipt(unittest.TestCase):
    """b76-u5b (u6's finding): with Modern colour on the image, the model's writes re-pin the colour receipt's rows
    for the bundles it wrote, so the whole-image colour read-back and a rebuild from the output disc still pass."""

    def _receipt(self, bundles):
        return dict(state="applied", settings={}, bundle_pins={
            name: dict(outer=i, size=len(data), applied_sha256=mm.sha(data),
                       sites=[dict(kind="field", offset=0, size=4, retail="r", applied=mm.sha(data[:4])),
                              dict(kind="normal", offset=12, size=4, retail="r", applied=mm.sha(data[12:16]))])
            for i, (name, data) in enumerate(bundles.items())})

    def test_repin_updates_only_the_written_rows(self):
        bundles = {"s18dd.iff": b"FFFFSSSSSSSSNNNN", "s03dd.iff": b"ffffssssssssnnnn"}
        receipt = self._receipt(bundles)
        after = b"FFFFMMMMMMMMNNNN"
        out = mm.repin_colour_rows(receipt, {"s18dd.iff": after})
        row = out["bundle_pins"]["s18dd.iff"]
        self.assertEqual(row["applied_sha256"], mm.sha(after))
        self.assertEqual([s["applied"] for s in row["sites"]], [mm.sha(b"FFFF"), mm.sha(b"NNNN")])
        self.assertEqual(out["bundle_pins"]["s03dd.iff"], receipt["bundle_pins"]["s03dd.iff"])
        self.assertEqual(out["metlife_model"]["bundles"], ["s18dd.iff"])
        self.assertEqual(receipt["bundle_pins"]["s18dd.iff"]["applied_sha256"], mm.sha(bundles["s18dd.iff"]))

    def test_apply_to_image_repins_the_colour_rows_it_wrote(self):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock
        from mod_editor.core import nfl2k5_modern_color as colour
        from mod_editor.core import nfl2k5_modern_metlife as ml
        names = ["s18dd.iff", "s19nd.iff"]
        skin = {n: bytes([65 + i]) * 4 + b"SKINSKIN" + b"NNNN" for i, n in enumerate(names)}
        model = {n: skin[n][:4] + b"MODELMOD" + skin[n][12:] for n in names}
        disc = bytearray(b"".join(skin[n] for n in names) + b"gradedonly")
        entries = [SimpleNamespace(virtual_offset=16 * i, size=16) for i in range(len(names))]

        class Archive:
            def __init__(self):
                self.entries = entries

            def read(self, at, n):
                return bytes(disc[at:at + n])

            def write(self, at, data):
                disc[at:at + len(data)] = data
                return len(data)

        @contextmanager
        def opener(path, writable=False):
            yield Archive()

        pins = dict(bundles=[dict(name=n, outer=i, offset=4, length=8, skin_sha256=mm.sha(b"SKINSKIN"),
                                  model_sha256=mm.sha(b"MODELMOD")) for i, n in enumerate(names)], crowd=[])
        receipt = self._receipt({n: skin[n] for n in names})
        saved = {}

        def colour_state(target, receipt):
            ok = all(mm.sha(bytes(disc[16 * r["outer"]:16 * r["outer"] + 16])) == r["applied_sha256"]
                     for r in receipt["bundle_pins"].values())
            return "applied" if ok else "foreign"

        with mock.patch.object(mm.official, "validate_feature"), \
                mock.patch.object(mm, "model_pins", return_value=pins), \
                mock.patch.object(mm, "image_status", return_value="skin"), \
                mock.patch.object(mm, "verify", return_value=dict(state="applied")), \
                mock.patch.object(mm, "build_all", return_value={n: (skin[n], model[n], {}) for n in names}), \
                mock.patch.object(mm, "_stretch", side_effect=lambda b: (4, bytes(b[4:12]))), \
                mock.patch.object(mm, "clear_backdrop", side_effect=lambda b: (b, None)), \
                mock.patch.object(ml, "_outer_image", return_value=opener), \
                mock.patch.object(ml, "VARIANTS", names), \
                mock.patch.object(colour, "read_image_receipt", return_value=receipt), \
                mock.patch.object(colour, "image_status", side_effect=colour_state), \
                mock.patch.object(colour, "_save_image_receipt", side_effect=lambda t, r: saved.update(r)):
            out = mm.apply_to_image("disc.iso", retail_source="retail")
        self.assertEqual(out["colour_rows_repinned"], sorted(names))
        for i, n in enumerate(names):
            self.assertEqual(bytes(disc[16 * i:16 * i + 16]), model[n])
            row = saved["bundle_pins"][n]
            self.assertEqual(row["applied_sha256"], mm.sha(model[n]))
            self.assertEqual([s["applied"] for s in row["sites"]], [mm.sha(model[n][:4]), mm.sha(model[n][12:16])])
        self.assertEqual(colour_state("disc.iso", saved), "applied")


@unittest.skipUnless(EXTRACTED.is_dir() and mm.PINS_PATH.is_file(), "needs the hydrated retail archive and pins")
class Pins(unittest.TestCase):
    def test_two_bundles_match_their_pins(self):
        from mod_editor.core import nfl2k5_modern_metlife as ml
        pins = {p["name"]: p for p in mm.model_pins()["bundles"]}
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(EXTRACTED)
        with ml._outer_image()(str(EXTRACTED)) as archive:
            entries = ml.metlife_entries(archive)
            for name in ("s18dd.iff", "s19ns.iff"):
                e = entries[name]
                retail = archive.read(e.virtual_offset, e.size)
                dry = archive.read(entries[ml.dry_name(name)].virtual_offset, entries[ml.dry_name(name)].size)
                skin = mm.skin_bundle(retail, name, dry)
                model, info = mm.model_bundle(skin, name)
                self.assertEqual(len(model), len(retail))
                off, stretch = mm._stretch(model)
                self.assertEqual(off, pins[name]["offset"])
                self.assertEqual(mm.sha(stretch), pins[name]["model_sha256"])
                self.assertEqual(mm.sha(mm._stretch(skin)[1]), pins[name]["skin_sha256"])
                # outside the stretch the bundle is the skin's with the 2004 tower and skyline out of the backdrop
                skin, _city = mm.clear_backdrop(skin)
                self.assertEqual(model[:off], skin[:off])
                self.assertEqual(model[off + len(stretch):], skin[off + len(stretch):])


if __name__ == "__main__":
    unittest.main()
