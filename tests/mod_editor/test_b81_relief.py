"""b81-uniforms: the 2026 jersey relief at level B on every 2026 kit package (2026-11-19: the middle of three strengths).

data/nfl2k5_relief_2026_b81u.json and its art folder, mod_editor/core/nfl2k5_relief_2026.py and the optional build step
relief_2026_b81u. b81-retail-free-art (schema v2): the retail-derived base of every map (the 2004 folds softened, the
2004 construction lifted out) is derived at build time from the user's own disc; only the authored differences ship.

The document's shape and pins; that no shipped relief file is a retail-derived map (the guard the catalog generator
applies, and the measured old masters it refuses); the numpy base port against scipy (where scipy is installed); the
composer and its mip chain against the bump writer's; the build hook; and, with the retail disc and the released v0.9
disc on this machine (B81_RETAIL_DISC, B81_UNIFORM_DISC), every slot waiting at its pinned input and a sample of kits
derived from the retail disc and compiled to their output pins."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tools/b77")]
from mod_editor.core import build_steps, mod_build, nfl2k5_relief_2026 as rl  # noqa: E402
from mod_editor.core import nfl2k5_bump_texture_writer as bump  # noqa: E402
import modern_art_png_catalog as catalog  # noqa: E402

DISC = Path(os.environ.get("B81_UNIFORM_DISC", "/media/user/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
RETAIL = Path(os.environ.get("B81_RETAIL_DISC", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
V09_DISC = Path(os.environ.get("NFL2K5_V09_XISO", "") or str(DISC))
CANDIDATE_DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", "") or "missing-NFL2K5_B81_CANDIDATE_DISC")
PREVIEW_DISC = Path(os.environ.get("NFL2K5_B81_PREVIEW_DISC", "") or "missing-NFL2K5_B81_PREVIEW_DISC")
SIZES = {"bump_jersey": (512, 256), "bump_sleeve": (128, 128), "bump_pants": (512, 256)}
#: three kits with different collar openings, shields and maker's marks (Cowboys throwback: the small shield, the pants
#: shield at its own place, swooshes on the torso caps with wrap-over slivers)
SAMPLE = ("18H0", "01A0", "07H9")
ART = "data/%s/" % rl.relief_b81u()["art"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tilt(rgba):
    n = rgba[..., :2].astype(float) / 127.5 - 1.0
    return np.hypot(n[..., 0], n[..., 1]) * 127


def normal_map(rng, h, w):
    """A plausible absolute tangent-space normal map (what the withdrawn v1 masters were)."""
    xy = rng.normal(0, 0.15, (h, w, 2))
    z = np.sqrt(np.clip(1 - (xy ** 2).sum(-1), 0, 1))
    n = np.dstack([xy, z])
    return np.dstack([np.clip(np.round(n * 127.5 + 127.5), 0, 255).astype(np.uint8), np.full((h, w), 255, np.uint8)])


def png(rgba):
    from io import BytesIO
    from PIL import Image
    out = BytesIO()
    Image.fromarray(rgba, "RGBA").save(out, "PNG")
    return out.getvalue()


class OpeningOverride(unittest.TestCase):
    """b81-uniform-pass2 (11/24): a jersey row's collar opening comes from the kit's torso, or for a ``retail_base`` row
    from the retail base sculpt's own torso (retail_maps' ``opening``); the row's pin checks either."""

    def test_a_retail_base_row_takes_the_retail_opening_and_its_pin_still_checks(self):
        torso = np.zeros((256, 512, 4), np.uint8)
        torso[..., :3] = (10, 42, 78)                  # the neck opening painted in the body's colour: the finder floods
        torso[..., 3] = 255
        flooded = rl.collar_opening(torso)
        base = np.zeros((256, 512), bool)
        base[0:70, 140:180] = True
        retail = {"opening": base}
        row = {"selector": "XXH0", "slot": "bump_jersey", "opening": "retail_base", "opening_sha256": rl.opening_sha256(base)}
        self.assertTrue(np.array_equal(rl.kit_opening(row, torso, retail), base))
        self.assertFalse(np.array_equal(flooded, base))
        with self.assertRaises(ValueError):
            rl.kit_opening(dict(row, opening_sha256=rl.opening_sha256(flooded)), torso, retail)
        with self.assertRaises(ValueError):
            rl.kit_opening(row, torso, None)          # without the retail maps there is no base opening
        plain = {"selector": "XXH0", "slot": "bump_jersey", "opening_sha256": rl.opening_sha256(flooded)}
        self.assertTrue(np.array_equal(rl.kit_opening(plain, torso, retail), flooded))   # the default reads the torso

    def test_an_unknown_opening_source_is_refused(self):
        import tempfile
        doc = json.loads(rl.DATA_B81U.read_text(encoding="utf-8"))
        row = next(r for r in doc["slots"] if r["slot"] == "bump_jersey")
        for bad in ({"opening": "mask"}, ):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as d:
                changed = json.loads(json.dumps(doc))
                next(r for r in changed["slots"] if r is not None and r["selector"] == row["selector"] and r["slot"] == "bump_jersey").update(bad)
                path = Path(d) / "doc.json"
                path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    rl.spec(path)
        sleeve = json.loads(json.dumps(doc))
        next(r for r in sleeve["slots"] if r["slot"] == "bump_sleeve")["opening"] = "retail_base"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "doc.json"
            path.write_text(json.dumps(sleeve), encoding="utf-8")
            with self.assertRaises(ValueError):
                rl.spec(path)


class Document(unittest.TestCase):
    def setUp(self):
        self.doc = rl.relief_b81u()

    # b81-uniform-pass2 fold-in (11/24): the approved Seahawks torsos (art_v4: 26H0/26A0 and the combination slots 26H4/26A4
    # that wear them) paint the neck opening in the body's colour, within the 14 levels collar_opening separates by, so the
    # opening it derives floods the chest (20,969 texels, tip at row 157). Project ruling: a per-kit override, no
    # other pin moving: their jersey rows take the retail base sculpt's own opening ("retail_base").
    RETAIL_BASE_OPENING = ("26A0", "26A4", "26H0", "26H4")

    def test_every_kit_has_its_three_slots_pinned(self):
        slots = self.doc["slots"]
        kits = {r["selector"] for r in slots}
        self.assertEqual(len(kits), 178)
        self.assertEqual(len(slots), 3 * 178)
        self.assertEqual(sorted(r["selector"] for r in slots if "opening" in r), list(self.RETAIL_BASE_OPENING))
        self.assertTrue(all(r["opening"] == "retail_base" and r["slot"] == "bump_jersey" for r in slots if "opening" in r))
        for row in slots:
            for key in ("before_sha256", "after_sha256", "composed_sha256"):
                self.assertEqual(len(row[key]), 64, row)
            self.assertNotEqual(row["before_sha256"], row["after_sha256"], row)
            self.assertEqual(row["base"], "before" if row["slot"] == "bump_pants" else "retail")
            self.assertEqual(row["chunk"], {"bump_jersey": 45, "bump_sleeve": 46, "bump_pants": 47}[row["slot"]])
            self.assertEqual(row["offset"] + row["length"] <= row["resource_size"], True)
            if row["slot"] == "bump_pants":
                self.assertEqual([tuple(b) for b in row["worked"][:2]], list(rl.OLD_PANTS))

    def test_the_bases_are_pinned_retail_maps_and_the_kernels_are_stored(self):
        self.assertEqual(set(self.doc["bases"]), {"bump_jersey", "bump_sleeve"})
        jersey = self.doc["bases"]["bump_jersey"]                 # review F1: the islands come from the disc's mesh
        self.assertEqual(len(jersey["mesh_span_sha256"]), 64)
        self.assertEqual(len(jersey["islands_sha256"]), 64)
        self.assertNotIn("islands", jersey)
        self.assertNotIn("openings", jersey)
        for row in self.doc["slots"]:                            # review F2: each opening from the kit's torso
            if row["slot"] == "bump_jersey":
                self.assertEqual(len(row["opening_sha256"]), 64)
        for slot, entry in self.doc["bases"].items():
            self.assertEqual((entry["selector"], entry["chunk"]), ("18H0", {"bump_jersey": 45, "bump_sleeve": 46}[slot]))
            self.assertEqual(len(entry["span_sha256"]), 64)
        kernels = rl.Kernels(self.doc["gauss_kernels"])
        self.assertEqual(sorted(kernels.table), sorted(float(s) for s in rl.SIGMAS))
        for sigma, weights in kernels.table.items():        # stored, so no platform exp() is used at build time
            self.assertLess(abs(float(weights.sum()) - 1.0), 1e-12, sigma)
            self.assertEqual(int(np.argmax(weights)), len(weights) // 2, sigma)

    def test_the_art_is_two_difference_masters_and_small_patches_each_stored_once(self):
        folder = rl.art_folder(self.doc)
        self.assertEqual(folder, rl.LEVEL_DATA[rl.RELIEF_LEVEL].with_suffix(""))
        self.assertEqual(set(self.doc["masters"]), {"bump_jersey", "bump_sleeve"})     # pants: patches only
        for name, entry in self.doc["masters"].items():
            self.assertEqual((entry["width"], entry["height"]), SIZES[name])
        files = sorted(p.name for p in folder.glob("*.png"))
        named = sorted([m["png"] for m in self.doc["masters"].values()] + [p["png"] for p in self.doc["patches"].values()])
        self.assertEqual(files, named)                           # no layout mask ships (review F1, F2)
        self.assertEqual(len(set(p["sha256"] for p in self.doc["patches"].values())), len(self.doc["patches"]))
        self.assertLess(sum((folder / f).stat().st_size for f in files), 1024 * 1024)
        used = {r["patch"] for r in self.doc["slots"] if r["patch"]}
        # the Packers' home and road jerseys are another cut (open mesh): their patch covers the whole body
        own_cut = {r["patch"] for r in self.doc["slots"] if r["slot"] == "bump_jersey" and r["selector"] in ("10H0", "10A0")}
        self.assertEqual(used, set(self.doc["patches"]))
        for key, entry in self.doc["patches"].items():
            patch = rl.read_art(folder, entry)
            w, h = SIZES[entry["slot"]]
            self.assertLessEqual(entry["x"] + entry["width"], w)
            self.assertLessEqual(entry["y"] + entry["height"], h)
            self.assertTrue(set(np.unique(patch[..., 3])) <= {0, 255}, key)
            if key not in own_cut:                                                    # a patch, not a map
                self.assertLess(int((patch[..., 3] == 255).sum()), 6000, key)

    def test_a_pinned_png_that_changed_is_refused(self):
        entry = dict(next(iter(self.doc["masters"].values())))
        entry["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            rl.read_art(rl.art_folder(self.doc), entry)

    def test_the_art_folder_must_be_a_plain_relief_folder_name(self):
        for name in ("../nfl2k5_relief_2026_b81u", "nfl2k5_kit_fixes_2026", None):
            with self.assertRaises(ValueError):
                rl.art_folder(dict(self.doc, art=name))

    def test_a_v1_document_with_absolute_masters_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v1.json"
            path.write_text(json.dumps(dict(self.doc, schema="nfl2k5_relief_2026/v1")), encoding="utf-8")
            with self.assertRaises(ValueError):
                rl.spec(path)
            rows = [dict(r, base="master") if r["slot"] == "bump_jersey" else r for r in self.doc["slots"]]
            path.write_text(json.dumps(dict(self.doc, slots=rows)), encoding="utf-8")
            with self.assertRaises(ValueError):
                rl.spec(path)


class RetailFree(unittest.TestCase):
    """b81-retail-free-art: a relief file that carries a retail-derived map must never reach the package again."""

    def test_no_shipped_relief_file_decodes_as_an_absolute_normal_map(self):
        allow = (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").splitlines()
        shipped = sorted(line.strip() for line in allow if line.strip().startswith(ART) and line.strip().endswith(".png"))
        on_disk = sorted(ART + p.name for p in rl.art_folder(rl.relief_b81u()).glob("*.png"))
        self.assertEqual(shipped, on_disk)
        for relative in shipped:
            self.assertIsNone(catalog.relief_problem(relative, (ROOT / relative).read_bytes()), relative)

    def test_the_guard_refuses_an_absolute_map_a_patch_of_one_and_a_grey_island_mask(self):
        rng = np.random.default_rng(81)
        self.assertIsNotNone(catalog.relief_problem(ART + "master_jersey.png", png(normal_map(rng, 256, 512))))
        patch = np.zeros((40, 60, 4), np.uint8)
        patch[5:35, 5:55] = normal_map(rng, 30, 50)
        self.assertIsNotNone(catalog.relief_problem(ART + "pants_0123456789abcdef.png", png(patch)))
        mask = np.zeros((16, 16, 4), np.uint8)                   # review F1, F2: no layout mask may ship, by any name
        mask[..., 3] = 255
        mask[4:12, 2:9, :3] = 255
        self.assertIsNotNone(catalog.relief_problem(ART + "islands_jersey.png", png(mask)))
        self.assertIsNotNone(catalog.relief_problem(ART + "jersey_0123456789abcdef.png", png(mask)))
        diff = np.zeros((256, 512, 4), np.uint8)
        diff[..., 3] = 255
        diff[100:110, 100:110, :3] = (3, 251, 254)
        self.assertIsNone(catalog.relief_problem(ART + "difference_jersey.png", png(diff)))

    def test_the_catalog_lists_every_relief_file_and_refuses_a_retail_shaped_one(self):
        document = json.loads((ROOT / catalog.CATALOG).read_text(encoding="utf-8"))
        listed = sorted(p for p in document["files"] if p.startswith(ART))
        self.assertEqual(listed, sorted(ART + p.name for p in rl.art_folder(rl.relief_b81u()).glob("*.png")))
        self.assertIn(ART, catalog.FOLDERS)
        self.assertIn("refuses any relief file", document["classification"])

    def test_the_difference_masters_are_mostly_zero(self):
        doc = rl.relief_b81u()
        for name, entry in doc["masters"].items():
            d = rl.read_art(rl.art_folder(doc), entry)[..., :3]
            # level B's drawing touches less than half of the map; level E's folds run over more of the body
            self.assertGreater(float((d == 0).all(-1).mean()), 0.5 if doc["level"] == "B" else 0.4, name)


try:
    from scipy import ndimage as ndi
except ImportError:      # the Studio runtime has no scipy; the port is checked where the authoring tools run
    ndi = None
import platform  # noqa: E402

#: the port reproduces the scipy and Pillow builds the art was authored with (x86-64 Linux, scipy 1.11.4, Pillow
#: 10.2.0). Other builds of those libraries (an arm64 scipy may fuse multiply-adds) are not what the Studio runs, so
#: the parity checks run only on x86-64; test_b81_retail_free_platforms pins the port's own output on every platform.
AUTHORING_LIKE = platform.machine().lower() in ("x86_64", "amd64")


def exact_gaussian_kernel(sigma, radius):
    """scipy's _gaussian_kernel1d (order 0) with a correctly rounded exp: each tap's exp is taken to 40 digits and
    rounded once to the nearest double, then divided by the taps' numpy sum as scipy does."""
    import decimal
    sd = float(sigma)
    x = np.arange(-radius, radius + 1)
    with decimal.localcontext() as context:
        context.prec = 40
        phi = np.array([float(decimal.Decimal(float(t)).exp()) for t in -0.5 / (sd * sd) * x ** 2])
    return phi / phi.sum()


@unittest.skipIf(ndi is None or not AUTHORING_LIKE, "scipy parity: x86-64 with scipy installed (authoring machines)")
class BasePortEqualsScipy(unittest.TestCase):
    """The build-time base is bump_true's scipy arithmetic to the bit."""

    def setUp(self):
        self.rng = np.random.default_rng(2026)
        self.gauss = rl.Kernels(rl.relief_b81u()["gauss_kernels"])

    def test_gaussian_filter(self):
        """scipy.ndimage.gaussian_filter is _gaussian_kernel1d's weights (np.exp of the taps, divided by their sum) and
        then correlate1d along each axis (mode reflect). The document stores the authoring run's weights so that no
        platform's exp() is involved at build time; scipy computes them again with this machine's np.exp, which is not
        the same function everywhere: on an x86-64 runner with AVX-512, numpy's float64 exp is its own SIMD routine
        and can differ from the authoring glibc exp in the last bit (hosted run 44923189204: sigma 3.0 differed on two
        Ubuntu jobs and on no AVX2 machine). So the weights are checked to the bit against the same recipe with a
        correctly rounded exp, and the filter to the bit against scipy's own correlation with those weights. Where this
        machine's exp gives the stored weights, scipy's gaussian_filter itself must match to the bit as well."""
        for sigma in rl.SIGMAS:
            a = self.rng.standard_normal((96, 160))
            weights = self.gauss.table[float(sigma)]
            radius = len(weights) // 2
            self.assertTrue(np.array_equal(weights, exact_gaussian_kernel(sigma, radius)), sigma)
            ours = self.gauss(a, sigma)
            theirs = a
            for axis in range(a.ndim):
                theirs = ndi.correlate1d(theirs, weights[::-1], axis, mode="reflect")
            self.assertTrue(np.array_equal(ours, theirs), sigma)
            impulse = np.zeros(2 * radius + 1)
            impulse[radius] = 1.0
            here = ndi.gaussian_filter1d(impulse, sigma, mode="constant")     # this machine's scipy weights, exactly
            if np.array_equal(here, weights):
                self.assertTrue(np.array_equal(ours, ndi.gaussian_filter(a, sigma)), sigma)
            else:
                np.testing.assert_array_max_ulp(here, weights, maxulp=4)
                np.testing.assert_allclose(ours, ndi.gaussian_filter(a, sigma), rtol=1e-13, atol=1e-14)

    def test_morphology_components_and_holes(self):
        m = self.rng.random((120, 200)) > 0.55
        for n in (1, 4, 6):
            self.assertTrue(np.array_equal(rl.dilate(m, n), ndi.binary_dilation(m, iterations=n)))
            self.assertTrue(np.array_equal(rl.erode(m, n), ndi.binary_erosion(m, iterations=n)))
            self.assertTrue(np.array_equal(rl.dilate(rl.erode(m, n), n), ndi.binary_opening(m, iterations=n)))
            self.assertTrue(np.array_equal(rl.erode(rl.dilate(m, n), n), ndi.binary_closing(m, iterations=n)))
        labels, sizes = rl.components(m)
        theirs, count = ndi.label(m)
        self.assertEqual(len(sizes) - 1, count)
        self.assertEqual(sorted(sizes[1:].tolist()), sorted(ndi.sum(m, theirs, np.arange(1, count + 1)).astype(int).tolist()))
        self.assertTrue(np.array_equal(rl.fill_holes(m), ndi.binary_fill_holes(m)))

    def test_distance_below_the_cap(self):
        feature = self.rng.random((90, 130)) > 0.995
        mine = rl.distance_within(feature, 28)
        theirs = ndi.distance_transform_edt(~feature)
        near = theirs < 28
        self.assertTrue(np.array_equal(mine[near], theirs[near]))
        self.assertTrue((mine[~near] >= 28).all())

    def test_bilinear_enlargement(self):
        import PIL
        from PIL import Image
        if PIL.__version__ != "10.2.0":
            self.skipTest("Pillow parity is checked against the authoring Pillow 10.2.0, not " + PIL.__version__)
        rgb = self.rng.integers(0, 256, (32, 48, 3), dtype=np.uint8)
        theirs = np.asarray(Image.fromarray(rgb).resize((96, 64), Image.BILINEAR)).astype(np.float64) / 127.5 - 1.0
        self.assertTrue(np.array_equal(rl.decode_map(np.dstack([rgb, rgb[..., :1]])), theirs))


class Composer(unittest.TestCase):
    def test_the_mip_chain_is_the_bump_writers_box_filter(self):
        rng = np.random.default_rng(81)
        for w, h, levels in ((512, 256, 6), (128, 128, 5)):
            rgba = rng.integers(0, 256, (h, w, 4), dtype=np.uint8)
            mine = rl.mip_levels(rgba, levels)
            theirs = bump.generate_mips(rgba.tobytes(), w, h, levels)
            self.assertEqual([m.tobytes() for m in mine], [t.rgba for t in theirs])

    def test_a_patch_replaces_only_its_opaque_texels_and_alpha_ends_opaque(self):
        base = np.zeros((8, 8, 4), np.uint8)
        base[..., 3] = 7
        patch = np.zeros((2, 3, 4), np.uint8)
        patch[0, 1] = (10, 20, 30, 255)
        out = rl.compose(base, patch, (4, 5))
        self.assertEqual(tuple(out[5, 5]), (10, 20, 30, 255))
        self.assertEqual(int((out[..., :3] != 0).any(-1).sum()), 1)
        self.assertTrue((out[..., 3] == 255).all())
        half = patch.copy()
        half[1, 1, 3] = 128
        with self.assertRaises(ValueError):
            rl.compose(base, half, (4, 5))
        with self.assertRaises(ValueError):
            rl.compose(base, patch, (6, 5))

    def test_a_difference_adds_back_to_the_authored_map_modulo_256(self):
        rng = np.random.default_rng(7)
        authored = rng.integers(0, 256, (16, 16, 4), dtype=np.uint8)
        base = rng.integers(0, 256, (16, 16, 4), dtype=np.uint8)
        difference = rl.difference_of(authored, base)
        back = rl.add_difference(base, difference)
        self.assertTrue(np.array_equal(back[..., :3], authored[..., :3]))
        self.assertTrue((back[..., 3] == 255).all())
        self.assertTrue((rl.difference_of(base, base)[..., :3] == 0).all())

    def test_the_body_is_the_system_buffer_then_the_swizzled_bgra_chain(self):
        rgba = np.zeros((4, 4, 4), np.uint8)
        rgba[..., 0] = 200
        rgba[..., 3] = 255
        out = rl.body(b"SYS", rgba, 3)
        self.assertTrue(out.startswith(b"SYS"))
        self.assertEqual(len(out), 3 + 4 * (16 + 4 + 1))
        self.assertEqual(out[3:7], bytes((0, 0, 200, 255)))                 # stored B, G, R, A


class BuildHook(unittest.TestCase):
    def test_an_optional_labelled_step_right_after_the_uniform_pass_numbers_reading_the_retail_disc(self):
        self.assertIn("relief_2026_b81u", mod_build.OPTIONAL_STEPS)
        self.assertEqual(build_steps.STEP_LABELS["relief_2026_b81u"], "the 2026 jersey relief")
        source = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        digits = source.index("apply_digits_b81(target")
        relief = source.index("apply_relief_b81u(target")
        self.assertLess(digits, relief)
        self.assertLess(relief, source.index('if loaded_weather_plan is not None:'))
        self.assertIn('"2026 jersey relief"), progress=progress,', source[relief:relief + 400])

    def test_the_module_document_and_art_are_shipped_and_pinned(self):
        from mod_editor.core.providers import Nfl2k5UnifiedVisualProvider
        provider = Nfl2k5UnifiedVisualProvider()
        allow = (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("mod_editor/core/nfl2k5_relief_2026.py", allow)
        self.assertIn("mod_editor/core/nfl2k5_relief_2026.py", provider.module_pins)
        paths = []
        for document in {rl.DATA_B81U, rl.LEVEL_DATA[rl.RELIEF_LEVEL]}:      # level B stays, for switching back
            folder = rl.art_folder(rl.spec(document))
            paths += [f"data/{document.name}"] + [f"data/{folder.name}/{p.name}" for p in sorted(folder.glob("*.png"))]
        for path in paths:
            self.assertIn(path, allow)
            self.assertEqual(provider.data_pins[path], sha((ROOT / path).read_bytes()), path)

    def test_the_chosen_level_covers_the_kits_of_level_b_and_leaves_their_pants(self):
        """b81-jersey-fabric: one value picks the level; every kit keeps its input pins, its pants map stays level B's."""
        chosen, before = rl.relief_b81u(), rl.spec(rl.DATA_B81U)
        rows = {(r["selector"], r["slot"]): r for r in chosen["slots"]}
        self.assertEqual(len(rows), len(before["slots"]))
        for old in before["slots"]:
            new = rows[old["selector"], old["slot"]]
            for key in ("chunk", "before_sha256", "opening_sha256", "base"):
                self.assertEqual(new.get(key), old.get(key), (old["selector"], old["slot"], key))
            if old["slot"] == "bump_pants":
                self.assertEqual(new["after_sha256"], old["after_sha256"])
            elif chosen["level"] != before["level"]:
                self.assertIn(old["after_sha256"], new["earlier_sha256"])

    def test_a_disc_that_wears_an_earlier_level_is_taken_on(self):
        row = {"before_sha256": sha(b"before"), "after_sha256": sha(b"after"), "earlier_sha256": [sha(b"level b")]}
        states = [rl.state_of_digest(row, sha(x)) for x in (b"before", b"level b", b"after", b"somebody's own")]
        self.assertEqual(states, ["before", "before", "after", "other"])

    def test_an_image_it_cannot_read_is_left_alone_unless_strict(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "not_a_disc.iso"
            path.write_bytes(b"\0" * 4096)
            self.assertEqual(rl.apply_relief_b81u(path)["state"], "other_image")
            with self.assertRaises((ValueError, OSError)):
                rl.apply_relief_b81u(path, strict=True)

    def test_a_disc_without_the_pinned_retail_maps_gives_no_base_and_says_why(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "not_a_disc.iso"
            path.write_bytes(b"\0" * 4096)
            problems = []
            self.assertIsNone(rl.retail_maps(rl.relief_b81u(), path, problems))
            self.assertEqual(len(problems), 1)
            self.assertIn("not_a_disc.iso", problems[0])

    def test_a_wrong_disc_leaves_the_relief_out_with_a_plain_sentence_never_silently(self):
        """Review F7: the build's optional-step wrapper turns this error into a left-out step with a user note."""
        source = (ROOT / "mod_editor/core/nfl2k5_relief_2026.py").read_text(encoding="utf-8")
        at = source.index("maps = retail_maps(document, source, problems)")
        block = source[at:at + 800]
        self.assertIn("raise ValueError(\"2026 jersey relief left out", block)
        self.assertNotIn("return dict(state=\"no_retail_base\"", source)


@unittest.skipUnless(DISC.is_file() and RETAIL.is_file(), "the released v0.9 disc or the retail disc is not on this machine")
class ReleasedDisc(unittest.TestCase):
    """The bump spans of a v0.10 build at this step are the released v0.9 ones (this job's two other passes change
    colour textures and digits only), so every slot waits at its pinned input on the released disc."""

    @classmethod
    def setUpClass(cls):
        cls.doc = rl.relief_b81u()
        cls.kits = {}
        with bump._Image.open(DISC, writable=False) as image:
            index = bump._parsed_index(image)
            for entry in index.entries:
                name = bump.logical_name_for(entry.name_id)
                if name and name[:-4] in {r["selector"] for r in cls.doc["slots"]}:
                    cls.kits[name[:-4]] = image.read_segments(index.sub_extents(entry, 0, entry.size))
        cls.retail = rl.retail_maps(cls.doc, RETAIL)

    def test_every_slot_waits_at_its_pinned_input(self):
        states = {}
        for row in self.doc["slots"]:
            state, _chunk, _span = rl.state_of(row, self.kits[row["selector"]])
            states.setdefault(state, []).append((row["selector"], row["slot"]))
        self.assertEqual(sorted(states), ["before"], {k: v[:5] for k, v in states.items()})

    def as_built(self, selector):
        """The kit package as a build holds it at this step: the released one with the b81 helmet and uniform passes
        (they change colour textures, so the torso the collar opening is read from)."""
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        raw = self.kits[selector]
        for document in (kf.helmets_b81(), kf.uniforms_b81()):
            if not any(r["selector"] == selector for r in document["textures"]):
                continue
            replacements, _receipt = kf.compile_resource(selector, raw, strict=False, document=document)
            out = bytearray(raw)
            for offset, data in replacements:
                out[offset:offset + len(data)] = data
            raw = bytes(out)
        return raw

    def test_the_retail_disc_holds_the_pinned_base_maps(self):
        self.assertIsNotNone(self.retail)
        self.assertEqual(self.retail["bump_jersey"].shape, (256, 512, 4))
        self.assertEqual(self.retail["bump_sleeve"].shape, (128, 128, 4))
        self.assertEqual(self.retail["islands"].shape, (512, 1024))      # derived from the disc's hi_body mesh

    def test_a_sample_compiles_from_the_retail_base_to_its_pins_and_decodes_to_the_composed_map(self):
        from nfl_txtr import decode_chunk, parse_chunks, parse_texture, texture_to_rgba
        rows = [r for r in self.doc["slots"] if r["selector"] in SAMPLE]
        spans, torsos = {}, {}
        for row in rows:
            spans[(row["selector"], row["slot"])] = rl.state_of(row, self.kits[row["selector"]])[2]
            torsos[row["selector"]] = rl.torso_rgba(self.as_built(row["selector"]))
        results = rl.compile_slots(rows, spans, self.doc, retail=self.retail, torsos=torsos, count=1)
        for row in rows:
            new, detail = results[(row["selector"], row["slot"])]
            self.assertEqual(sha(new), row["after_sha256"], row["selector"] + " " + row["slot"])
            self.assertLessEqual(detail["packed_bytes"], detail["stored_size"])
            chunk = parse_chunks(new)[0]
            decoded, _ = decode_chunk(new, chunk)
            texture = parse_texture(decoded, chunk)
            rgba = np.frombuffer(texture_to_rgba(decoded, chunk, texture), np.uint8).reshape(texture.height, texture.width, 4)
            self.assertEqual(sha(rgba.tobytes()), row["composed_sha256"])
            if row["slot"] == "bump_jersey" and row["selector"] not in ("10H0", "10A0"):
                t = tilt(rgba)                                      # the approved prototype, within 10 percent
                middle, steep = {"B": (9.9, 25.6), "E": (12.7, 40.6)}[self.doc["level"]]
                self.assertLess(abs(float(np.median(t[t > 0.5])) - middle), 0.1 * middle, row["selector"])
                self.assertLess(abs(float(np.percentile(t, 90)) - steep), 0.1 * steep, row["selector"])

    def test_the_shipped_differences_hold_no_retail_texel(self):
        """The difference master is not the retail map, nor the base derived from it: almost no texel of it equals
        either (the zero difference is no texel value of any map)."""
        gauss = rl.Kernels(self.doc["gauss_kernels"])
        folder = rl.art_folder(self.doc)
        for slot in ("bump_jersey", "bump_sleeve"):
            difference = rl.read_art(folder, self.doc["masters"][slot])[..., :3]
            if slot == "bump_sleeve":
                base = rl.sleeve_base(gauss, self.retail[slot])
            else:
                row = next(r for r in self.doc["slots"] if r["selector"] == "18H0" and r["slot"] == "bump_jersey")
                row = next(r for r in self.doc["slots"] if r["selector"] == "18H0" and r["slot"] == "bump_jersey")
                opening = rl.kit_opening(row, rl.torso_rgba(self.as_built("18H0")))
                base = rl.jersey_base(gauss, self.retail[slot], opening, self.retail["islands"])
            for reference in (self.retail[slot][..., :3], base[..., :3]):
                same = (difference == reference).all(-1)
                self.assertLess(float(same.mean()), 0.001, slot)

    def test_a_slot_holding_other_art_is_left_alone_and_refused_when_strict(self):
        row = next(r for r in self.doc["slots"] if r["selector"] == "18H0" and r["slot"] == "bump_sleeve")
        raw = bytearray(self.kits["18H0"])
        raw[row["offset"] + 100] ^= 0xFF
        self.assertEqual(rl.state_of(row, bytes(raw))[0], "other")


class UserTorsoArtMovesTheCollar(unittest.TestCase):
    """b81 Edwards rehearsal + b81 relief ruling (12/10): a kit whose torso is not the Studio's 2026 art keeps the
    WHOLE of its own relief (jersey, sleeve and pants), not only its jersey. Offline: the image, its index and the
    compile are stand-ins; the collar check is the shipped kit_opening."""

    def run_step(self, strict):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock
        stock = np.zeros((8, 8), bool)
        stock[2:4, 3:5] = True
        moved = np.zeros((8, 8), bool)
        moved[2:5, 2:6] = True                               # the user's torso art: a wider collar
        torso = {b"AAH0": stock, b"BBH0": moved}
        rows = []
        for selector in ("AAH0", "BBH0"):
            for slot in ("bump_jersey", "bump_sleeve", "bump_pants"):
                new = (selector + slot).encode().ljust(48, b"\x01")
                row = dict(selector=selector, slot=slot, chunk=0, base="authored", new=new, after_sha256=sha(new))
                if slot == "bump_jersey":
                    row["opening_sha256"] = rl.opening_sha256(stock)
                rows.append(row)
        document = {"slots": rows}
        disc = self.disc = {}

        class Image:
            def read_segments(self, segments):
                return disc[segments] if segments in disc else segments[0].encode()

            def write_segments(self, segments, data):
                disc[segments] = bytes(data)

        @contextmanager
        def open_image(path, writable=False):
            yield Image()

        index = SimpleNamespace(entries=[SimpleNamespace(name_id=s, size=4096) for s in ("AAH0", "BBH0")],
                                sub_extents=lambda entry, offset, size: (entry.name_id, offset, size))
        offsets = {"bump_jersey": 0, "bump_sleeve": 1024, "bump_pants": 2048}

        def state_of(row, raw):
            span = row["new"][:rl.HEADER.size] + bytes(len(row["new"]) - rl.HEADER.size)
            return "before", SimpleNamespace(offset=offsets[row["slot"]]), span

        def compile_slots(todo, spans, document, *, retail=None, torsos=None, count=None, progress=None):
            # the shipped contract of compose_maps: every jersey's collar opening is checked against its pin
            for row in todo:
                if row["slot"] == "bump_jersey":
                    rl.kit_opening(row, torsos[row["selector"]])
            return {(r["selector"], r["slot"]): (r["new"], {}) for r in todo}

        with mock.patch.object(rl.bump, "_Image", SimpleNamespace(open=open_image)), \
                mock.patch.object(rl.bump, "_parsed_index", lambda image: index), \
                mock.patch.object(rl.bump, "logical_name_for", lambda name_id: name_id + ".IFF"), \
                mock.patch.object(rl, "state_of", state_of), \
                mock.patch.object(rl, "torso_rgba", lambda raw: torso[raw]), \
                mock.patch.object(rl, "collar_opening", lambda rgba: rgba), \
                mock.patch.object(rl, "compile_slots", compile_slots):
            notes = []
            result = rl.apply_to_image("disc.iso", None, strict=strict, document=document,
                                       progress=lambda message, done, total: notes.append(message))
        return result, {segments[0] + ":" + data.decode().strip("\x01")[4:] for segments, data in disc.items()}, notes

    def test_the_moved_collar_kit_keeps_all_of_its_own_relief(self):
        result, written, notes = self.run_step(strict=False)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["skipped_slots"], ["BBH0:bump_jersey", "BBH0:bump_sleeve", "BBH0:bump_pants"])
        self.assertEqual(written, {"AAH0:bump_jersey", "AAH0:bump_sleeve", "AAH0:bump_pants"})
        self.assertEqual(result["written_spans"], 3)
        self.assertEqual(result["retail_kits_kept"], [])
        self.assertEqual(result["changed_kits_kept"], ["BBH0"])
        self.assertEqual(result["user_notes"], [
            "2026 jersey relief: 3 of 6 maps are on the disc (2 kits).",
            "2026 jersey relief: 1 kit whose art you changed, left as it is: BBH0."])
        self.assertEqual(notes, result["user_notes"])

    def test_strict_still_refuses_and_writes_nothing(self):
        with self.assertRaisesRegex(ValueError, "collar opening is not the one its relief was drawn for"):
            self.run_step(strict=True)
        self.assertEqual(self.disc, {})


class TorsoIdentityAndNotes(unittest.TestCase):
    """Offline tests for the 12/10 relief ruling across the real 178-kit b81u document:
    1. Seahawks ('opening': 'retail_base') honour the row's opening source in the pre-check when their torso is the
       Studio's 2026 Seahawks art, and stay untouched when retail or foreign.
    2. Retail kits and foreign torsos keep all three bump slots (jersey, sleeve, pants).
    3. Receipt counts and user notes report retail uniforms and user-changed kits separately and truthfully."""

    def _run_full_doc(self, torso_bytes_by_sel, opening_by_sel, retail_digests, retail_opening, *, strict=False,
                      came_in=None, unknown_maps=(), finished=(), no_retail=False, compile_error=None, call=None):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock
        doc = rl.relief_b81u()
        sels = rl.selectors(doc)
        disc = {}
        fake_after = {}
        for row in doc["slots"]:
            # Build a fake output span whose header matches the fake before span and whose sha equals row["after_sha256"]
            fake_after[(row["selector"], row["slot"])] = (row["selector"] + ":" + row["slot"]).encode().ljust(48, b"\x02")

        class Image:
            def read_segments(self, segments):
                return disc[segments] if segments in disc else torso_bytes_by_sel[segments[0]]

            def write_segments(self, segments, data):
                disc[segments] = bytes(data)

        @contextmanager
        def open_image(path, writable=False):
            yield Image()

        index = SimpleNamespace(entries=[SimpleNamespace(name_id=s, size=4096) for s in sels],
                                sub_extents=lambda entry, offset, size: (entry.name_id, offset, size))
        offsets = {"bump_jersey": 100, "bump_sleeve": 200, "bump_pants": 300}

        def state_of(row, raw):
            new = fake_after[(row["selector"], row["slot"])]
            span = new[:rl.HEADER.size] + bytes(len(new) - rl.HEADER.size)
            state = ("other" if (row["selector"], row["slot"]) in unknown_maps else
                     "after" if row["selector"] in finished else "before")
            return state, SimpleNamespace(offset=offsets[row["slot"]]), span

        def compile_slots(todo, spans, document, *, retail=None, torsos=None, count=None, progress=None):
            if compile_error is not None:
                raise compile_error
            for row in todo:
                if row["slot"] == "bump_jersey":
                    rl.kit_opening(row, (torsos or {}).get(row["selector"]), retail)
            return {(r["selector"], r["slot"]): (fake_after[(r["selector"], r["slot"])], {}) for r in todo}

        real_sha = rl.sha
        after_pin_by_payload = {v: r["after_sha256"] for r in doc["slots"]
                                for v in (fake_after[(r["selector"], r["slot"])],)}

        def fake_sha(data):
            if data in after_pin_by_payload:
                return after_pin_by_payload[data]
            return real_sha(data)

        maps = {"bump_jersey": np.zeros((256, 512, 4), np.uint8),
                "bump_sleeve": np.zeros((128, 128, 4), np.uint8),
                "islands": np.zeros((512, 1024), bool),
                "opening": retail_opening}

        with mock.patch.object(rl.bump, "_Image", SimpleNamespace(open=open_image)), \
                mock.patch.object(rl.bump, "_parsed_index", lambda image: index), \
                mock.patch.object(rl.bump, "logical_name_for", lambda name_id: name_id + ".IFF"), \
                mock.patch.object(rl, "state_of", state_of), \
                mock.patch.object(rl, "torso_span", lambda raw: raw, create=True), \
                mock.patch.object(rl, "torso_rgba", lambda raw: raw), \
                mock.patch.object(rl, "collar_opening", lambda rgba: opening_by_sel[rgba]), \
                mock.patch.object(rl, "opening_sha256", lambda op: op), \
                mock.patch.object(rl, "retail_maps", lambda d, src, probs=None: None if no_retail else maps), \
                mock.patch.object(rl, "retail_torso_digests", lambda src, wanted, maps=None: dict(retail_digests), create=True), \
                mock.patch.object(rl, "compile_slots", compile_slots), \
                mock.patch.object(rl, "sha", fake_sha):
            notes = []
            self.disc = disc

            def step():
                return rl.apply_to_image("disc.iso", "retail.iso", strict=strict, document=doc, came_in=came_in,
                                         progress=lambda message, done, total: notes.append(message))
            result = call(step) if call is not None else step()
        written_keys = {(seg[0], {100: "bump_jersey", 200: "bump_sleeve", 300: "bump_pants"}[seg[1]])
                        for seg in disc}
        return result, written_keys, notes

    def _studio_2026_state(self):
        doc = rl.relief_b81u()
        sels = rl.selectors(doc)
        jrows = {r["selector"]: r for r in doc["slots"] if r["slot"] == "bump_jersey"}
        return doc, sels, jrows

    def test_release_recipe_all_178_jerseys_and_534_spans_written_zero_skipped(self):
        from unittest import mock
        doc, sels, jrows = self._studio_2026_state()
        torso_bytes = {s: f"studio-2026-{s}".encode() for s in sels}
        retail_digests = {s: sha(f"retail-2004-{s}".encode()) for s in sels}
        studio_digests = {s: frozenset([sha(torso_bytes[s])]) for s in sels if s not in ("25A7", "25H7")}
        # Seahawks' torso collar_opening floods the chest (does NOT match opening_sha256); retail_base opening DOES match.
        opening_by_sel = {}
        for s in sels:
            if jrows[s].get("opening") == "retail_base":
                opening_by_sel[torso_bytes[s]] = "f" * 64
            else:
                opening_by_sel[torso_bytes[s]] = jrows[s]["opening_sha256"]
        sea_pin = jrows["26H0"]["opening_sha256"]
        with mock.patch.object(rl, "studio_torso_digests", lambda d=None: studio_digests, create=True):
            result, written, notes = self._run_full_doc(torso_bytes, opening_by_sel, retail_digests, sea_pin)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], 534)
        self.assertEqual(sum(1 for _s, slot in written if slot == "bump_jersey"), 178)
        for sea in ("26A0", "26A4", "26H0", "26H4"):
            for slot in rl.SLOTS:
                self.assertIn((sea, slot), written)
        self.assertEqual(result["skipped_slots"], [])
        self.assertEqual(result["retail_kits_kept"], [])
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(result["user_notes"], ["2026 jersey relief: 534 of 534 maps are on the disc (178 kits)."])
        self.assertEqual(notes, result["user_notes"])

    def test_retail_and_foreign_notes_are_separate_and_retail_never_says_changed(self):
        from unittest import mock
        doc, sels, jrows = self._studio_2026_state()
        sea_pin = jrows["26H0"]["opening_sha256"]
        studio_bytes = {s: f"studio-2026-{s}".encode() for s in sels}
        retail_bytes = {s: f"retail-2004-{s}".encode() for s in sels}
        retail_digests = {s: sha(retail_bytes[s]) for s in sels}
        studio_digests = {s: frozenset([sha(studio_bytes[s])]) for s in sels if s not in ("25A7", "25H7")}

        # Case 1: Basic-like (176 retail incl. all 4 Seahawks, only 07A9/07H9 studio 2026)
        torso_basic = dict(retail_bytes)
        torso_basic["07A9"] = studio_bytes["07A9"]
        torso_basic["07H9"] = studio_bytes["07H9"]
        opening_basic = {torso_basic[s]: (jrows[s]["opening_sha256"] if s in ("07A9", "07H9") else "0" * 64)
                         for s in sels}
        with mock.patch.object(rl, "studio_torso_digests", lambda d=None: studio_digests, create=True):
            result, written, notes = self._run_full_doc(torso_basic, opening_basic, retail_digests, sea_pin)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], 6)
        self.assertEqual(written, {(s, slot) for s in ("07A9", "07H9") for slot in rl.SLOTS})
        self.assertEqual(len(result["retail_kits_kept"]), 176)
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(len(result["skipped_slots"]), 176 * 3)
        self.assertEqual(len(result["user_notes"]), 2)
        self.assertIn("6 of 534 maps are on the disc", result["user_notes"][0])
        self.assertIn("176 of the game's own uniforms, left as they are", result["user_notes"][1])
        self.assertNotIn("changed", " ".join(result["user_notes"]).lower())
        self.assertEqual(notes[-len(result["user_notes"]):], result["user_notes"])

        # Case 2: Mixed (173 retail, 2 Studio 2026, 3 foreign: 26H0 Seahawks retail_base, 18H0 same-collar foreign, 01A0 moved-collar foreign)
        torso_mixed = dict(torso_basic)
        torso_mixed["26H0"] = b"foreign-seahawks-torso"
        torso_mixed["18H0"] = b"foreign-18H0-same-collar"
        torso_mixed["01A0"] = b"foreign-01A0-moved-collar"
        opening_mixed = dict(opening_basic)
        opening_mixed[b"foreign-seahawks-torso"] = "f" * 64
        opening_mixed[b"foreign-18H0-same-collar"] = jrows["18H0"]["opening_sha256"]   # same collar, foreign chest
        opening_mixed[b"foreign-01A0-moved-collar"] = "e" * 64
        with mock.patch.object(rl, "studio_torso_digests", lambda d=None: studio_digests, create=True):
            result, written, notes = self._run_full_doc(torso_mixed, opening_mixed, retail_digests, sea_pin)
        self.assertEqual(result["written_spans"], 6)
        self.assertEqual(written, {(s, slot) for s in ("07A9", "07H9") for slot in rl.SLOTS})
        self.assertEqual(len(result["retail_kits_kept"]), 173)
        self.assertEqual(result["changed_kits_kept"], ["01A0", "18H0", "26H0"])
        self.assertEqual(len(result["user_notes"]), 3)
        self.assertIn("173 of the game's own uniforms, left as they are", result["user_notes"][1])
        self.assertNotIn("changed", result["user_notes"][1].lower())
        self.assertIn("3 kits whose art you changed, left as they are: 01A0, 18H0, 26H0.", result["user_notes"][2])
        self.assertEqual(notes, result["user_notes"])

        # Case 3: Pure retail (all 178 retail, even with 07A9/07H9 matching opening_sha256!)
        opening_retail = {retail_bytes[s]: (jrows[s]["opening_sha256"] if s in ("07A9", "07H9") else "0" * 64)
                          for s in sels}
        with mock.patch.object(rl, "studio_torso_digests", lambda d=None: studio_digests, create=True):
            result, written, notes = self._run_full_doc(retail_bytes, opening_retail, retail_digests, sea_pin)
        self.assertEqual(result["state"], "other_uniform")
        self.assertEqual(result["written_spans"], 0)
        self.assertEqual(written, set())
        self.assertEqual(len(result["retail_kits_kept"]), 178)
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(len(result["user_notes"]), 2)
        self.assertIn("0 of 534 maps are on the disc", result["user_notes"][0])
        self.assertIn("178 of the game's own uniforms, left as they are", result["user_notes"][1])
        self.assertNotIn("changed", " ".join(result["user_notes"]).lower())


class NoMapIsSkippedWithoutAWord(TorsoIdentityAndNotes):
    """12/23: every map is counted in the Build summary; the build stops when a map of the Studio's own 2026 kits would
    stay without the new fabric; a user's own art may stay and is named."""

    # only the cases below, not the parent's again
    test_release_recipe_all_178_jerseys_and_534_spans_written_zero_skipped = None
    test_retail_and_foreign_notes_are_separate_and_retail_never_says_changed = None

    def _build(self, *, torsos=None, came_torsos=None, came_maps=None, **kw):
        """One release-like build, every kit in 2026 art. ``torsos`` {kit: bytes on the disc now}; ``came_torsos`` and
        ``came_maps`` say what was there before the first uniform step (else the game's own)."""
        from unittest import mock
        doc, sels, jrows = self._studio_2026_state()
        studio = {s: f"studio-2026-{s}".encode() for s in sels}
        now = dict(studio, **(torsos or {}))
        retail_digests = {s: sha(f"retail-2004-{s}".encode()) for s in sels}
        studio_digests = {s: frozenset([sha(studio[s])]) for s in sels if s not in ("25A7", "25H7")}
        openings = {now[s]: jrows[s]["opening_sha256"] if now[s] == studio[s] and jrows[s].get("opening") != "retail_base"
                    else "f" * 64 for s in sels}
        came_in = {(s, rl.TORSO_CHUNK): sha((came_torsos or {})[s]) if s in (came_torsos or {}) else retail_digests[s]
                   for s in sels}
        for row in doc["slots"]:
            came_in[row["selector"], row["chunk"]] = (came_maps or {}).get((row["selector"], row["slot"]),
                                                                           row["before_sha256"])
        with mock.patch.object(rl, "studio_torso_digests", lambda d=None: studio_digests):
            return self._run_full_doc(now, openings, retail_digests, jrows["26H0"]["opening_sha256"],
                                      came_in=came_in, **kw)

    def test_every_map_is_counted(self):
        result, _written, notes = self._build()
        self.assertEqual((result["maps_on_disc"], result["maps_total"]), (534, 534))
        self.assertEqual(notes, ["2026 jersey relief: 534 of 534 maps are on the disc (178 kits)."])

    def test_an_own_kit_with_an_unknown_map_stops_the_build(self):
        with self.assertRaisesRegex(build_steps.OwnArtMissing, r"1 map of the Studio's own .* fabric: 18H0 jersey\."):
            self._build(unknown_maps={("18H0", "bump_jersey")})
        self.assertEqual(self.disc, {})                            # nothing was written before the stop

    def test_an_own_kit_whose_torso_an_earlier_step_left_unknown_stops_the_build(self):
        with self.assertRaisesRegex(build_steps.OwnArtMissing, "3 maps .*: 01A0 jersey, 01A0 sleeves, 01A0 pants"):
            self._build(torsos={"01A0": b"a torso no pin knows"})
        self.assertEqual(self.disc, {})

    def test_the_pants_of_the_studios_own_pants_step_are_never_the_users(self):
        own = sorted(rl.studio_pants_digests())[0]
        with self.assertRaisesRegex(build_steps.OwnArtMissing, "18H0 pants"):
            self._build(unknown_maps={("18H0", "bump_pants")}, came_maps={("18H0", "bump_pants"): own})

    def test_a_users_jersey_art_stays_and_is_named(self):
        mine = b"my own Giants jersey"
        result, written, _notes = self._build(torsos={"18H0": mine}, came_torsos={"18H0": mine})
        self.assertEqual(result["state"], "applied")
        self.assertEqual((result["written_spans"], result["maps_on_disc"], result["maps_total"]), (531, 531, 534))
        self.assertFalse([key for key in written if key[0] == "18H0"])
        self.assertEqual(result["user_notes"], [
            "2026 jersey relief: 531 of 534 maps are on the disc (178 kits).",
            "2026 jersey relief: 1 kit whose art you changed, left as it is: 18H0."])

    def test_a_users_jersey_art_a_later_step_touched_is_still_the_users(self):
        result, _written, _notes = self._build(torsos={"18H0": b"my own jersey, touched by a step"},
                                               came_torsos={"18H0": b"my own jersey"})
        self.assertEqual(result["changed_kits_kept"], ["18H0"])

    def test_a_users_own_bump_map_stays_and_is_named(self):
        result, written, _notes = self._build(unknown_maps={("18H0", "bump_jersey"), ("01A0", "bump_sleeve")},
                                              came_maps={("18H0", "bump_jersey"): "a" * 64,
                                                         ("01A0", "bump_sleeve"): "b" * 64})
        self.assertEqual(result["written_spans"], 532)
        self.assertIn(("18H0", "bump_sleeve"), written)
        self.assertEqual(result["user_notes"][1:], [
            "2026 jersey relief: 2 kits with a bump map that is not this version's (your own or an older "
            "beta's), which stays: 01A0 (sleeves), 18H0 (jersey)."])

    def test_a_map_of_ours_that_cannot_be_made_stops_the_build(self):
        with self.assertRaisesRegex(build_steps.OwnArtMissing, r"534 maps .* could not be made \(18H0: too large\)"):
            self._build(compile_error=ValueError("18H0: too large"))

    def _through_the_build_wrapper(self, **kw):
        """The step inside the build's own optional-step wrapper, as mod_build runs it."""
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "copy.iso"
            target.write_bytes(b"disc")
            receipt = {"steps": []}

            def call(step):
                with build_steps.optional(receipt, target, None, "relief_2026_b81u"):
                    receipt["steps"].append({"step": "relief_2026_b81u", **step()})
                return receipt["steps"][-1]
            try:
                self._build(call=call, **kw)
            except build_steps.OwnArtMissing as exc:
                return receipt, exc
            return receipt, None

    def test_the_builds_optional_wrapper_does_not_turn_the_stop_into_a_note(self):
        receipt, stop = self._through_the_build_wrapper(unknown_maps={("18H0", "bump_jersey")})
        self.assertIsInstance(stop, build_steps.OwnArtMissing)
        self.assertNotIn("left_out", receipt)

    def test_the_build_summary_shows_the_number_and_the_users_kit(self):
        from mod_editor.core.build_feedback import completion
        mine = b"my own Giants jersey"
        receipt, stop = self._through_the_build_wrapper(torsos={"18H0": mine}, came_torsos={"18H0": mine})
        self.assertIsNone(stop)
        _title, text = completion(receipt)
        self.assertIn("531 of 534 maps are on the disc", text)
        self.assertIn("1 kit whose art you changed, left as it is: 18H0.", text)

    def test_a_disc_from_an_older_beta_leaves_the_fabric_out_and_says_so_without_a_stop(self):
        """The base comes from the original disc; a build on top of an older beta disc has none."""
        receipt, stop = self._through_the_build_wrapper(no_retail=True)
        self.assertIsNone(stop)
        self.assertEqual(receipt["left_out"][0]["step"], "relief_2026_b81u")
        note = receipt["steps"][-1]["user_notes"][0]
        self.assertIn("0 of 534 maps are on the disc", note)
        self.assertIn("All 178 kits keep the relief they had", note)
        others = set(rl.selectors()) - {"19A7", "19H7"}
        receipt, stop = self._through_the_build_wrapper(no_retail=True, finished=others)
        self.assertIsNone(stop)
        self.assertIn("528 of 534 maps are on the disc", receipt["steps"][-1]["user_notes"][0])
        self.assertIn("These kits keep the relief they had: 19A7, 19H7", receipt["steps"][-1]["user_notes"][0])

    def test_a_finished_disc_built_again_counts_its_fabric_and_changes_nothing(self):
        for no_retail in (False, True):                             # the original disc is not needed for it
            result, written, notes = self._build(finished=set(rl.selectors()), no_retail=no_retail)
            self.assertEqual((result["state"], result["written_spans"], written), ("applied", 0, set()))
            self.assertEqual(notes, ["2026 jersey relief: 534 of 534 maps are on the disc (178 kits)."])

    def test_a_file_without_uniforms_has_nothing_to_report_unless_the_build_lost_them(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "copy.iso"
            path.write_bytes(b"no disc")
            self.assertEqual(rl.art_digests(path), {})
            result = rl.apply_relief_b81u(path, came_in={})
            self.assertEqual((result["maps_total"], result.get("user_notes")), (0, None))
            with self.assertRaises(build_steps.OwnArtMissing):
                rl.apply_relief_b81u(path, came_in={("18H0", rl.TORSO_CHUNK): "0" * 64})

    def test_a_disc_the_step_cannot_dress_says_so(self):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock

        @contextmanager
        def open_image(path, writable=False):
            yield None
        index = SimpleNamespace(entries=[SimpleNamespace(name_id="18H0")])
        with mock.patch.object(rl.bump, "_Image", SimpleNamespace(open=open_image)), \
                mock.patch.object(rl.bump, "_parsed_index", lambda image: index), \
                mock.patch.object(rl.bump, "logical_name_for", lambda name_id: name_id + ".IFF"):
            result = rl.apply_relief_b81u("disc.iso", came_in={})
        self.assertEqual(result["state"], "other_uniform")
        self.assertIn("0 of 534 maps are on the disc (178 kits). Every kit keeps the relief it had: this disc has no "
                      "uniform package for 177 of the kits (", result["user_notes"][0])

    def test_the_build_takes_the_art_before_its_first_uniform_step_and_always_records_the_step(self):
        source = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        taken = source.index("art_came_in = relief.art_digests(target")
        for step in ("era_kits", "kit_fixes_2026", "pants_hem_2026"):
            self.assertLess(taken, source.index('_optional(receipt, target, progress, "%s")' % step))
        block = source[source.index("relief.apply_relief_b81u("):source.index("relief.apply_relief_classic(")]
        self.assertIn("came_in=art_came_in", block)
        self.assertNotIn('if relief_receipt["state"]', block)


@unittest.skipUnless(DISC.is_file() and RETAIL.is_file(), "the released v0.9 disc or the retail disc is not on this machine")
class RealDiscKitStates(unittest.TestCase):
    """Real kit packages from the retail and released v0.9 discs, run through the real apply_to_image and
    compile_slots (no mock of relief compilation or opening logic)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = rl.relief_b81u()
        cls.sels = rl.selectors(cls.doc)
        cls.v09_kits = cls._read_kits(DISC, cls.sels)
        cls.retail_kits = cls._read_kits(RETAIL, cls.sels)

    @staticmethod
    def _read_kits(disc_path, selectors):
        wanted = {s + ".IFF": s for s in selectors}
        out = {}
        with bump._Image.open(disc_path, writable=False) as image:
            index = bump._parsed_index(image)
            for entry in index.entries:
                name = bump.logical_name_for(entry.name_id)
                if name in wanted:
                    out[wanted[name]] = image.read_segments(index.sub_extents(entry, 0, entry.size))
        return out

    @staticmethod
    def _run_on_memory_kits(kit_bytes, document, retail_path, *, strict=False):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock
        bufs = {s: bytearray(raw) for s, raw in kit_bytes.items()}

        class MemImage:
            def read_segments(self, segments):
                sel, offset, size = segments
                return bytes(bufs[sel][offset:offset + size])

            def write_segments(self, segments, data):
                sel, offset, size = segments
                assert len(data) == size
                bufs[sel][offset:offset + size] = data

        @contextmanager
        def open_image(path, writable=False):
            if str(path) == "mem-target.iso":
                yield MemImage()
            else:
                with real_open(path, writable=writable) as real_img:
                    yield real_img

        real_open = bump._Image.open
        real_parsed_index = bump._parsed_index
        real_logical_name = bump.logical_name_for
        mem_index = SimpleNamespace(
            entries=[SimpleNamespace(name_id=("MEM", s), size=len(bufs[s])) for s in sorted(bufs)],
            sub_extents=lambda entry, offset, size: (entry.name_id[1], offset, size),
        )

        def parsed_index(image):
            return mem_index if isinstance(image, MemImage) else real_parsed_index(image)

        def logical_name(name_id):
            if isinstance(name_id, tuple) and len(name_id) == 2 and name_id[0] == "MEM":
                return name_id[1] + ".IFF"
            return real_logical_name(name_id)

        notes = []
        with mock.patch.object(rl.bump, "_Image", SimpleNamespace(open=open_image)), \
                mock.patch.object(rl.bump, "_parsed_index", parsed_index), \
                mock.patch.object(rl.bump, "logical_name_for", logical_name):
            result = rl.apply_to_image("mem-target.iso", retail_path, strict=strict, document=document, count=2,
                                       progress=lambda message, done, total: notes.append(message))
        return result, {s: bytes(b) for s, b in bufs.items()}, notes

    def _apply_kit_fix(self, selector, raw, document):
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        replacements, _ = kf.compile_resource(selector, raw, strict=False, document=document)
        out = bytearray(raw)
        for offset, data in replacements:
            out[offset:offset + len(data)] = data
        return bytes(out)

    def test_release_recipe_seahawks_and_representative_kits_compile_to_existing_pins(self):
        """All four Seahawks ('opening': 'retail_base') plus representative Studio 2026 kits (b81u, sw1, v09-only)
        compile via non-strict apply_to_image to their exact existing after_sha256 pins with 0 skipped."""
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        subset = ("26A0", "26A4", "26H0", "26H4", "18H0", "01A0", "07H9", "11H4", "25A7")
        b81u_ch1 = dict(kf.uniforms_b81(),
                        textures=[r for r in kf.uniforms_b81()["textures"] if r["chunk"] == 1 and r["selector"] in subset])
        kits = {}
        for s in subset:
            raw = self.v09_kits[s]
            if any(r["selector"] == s for r in b81u_ch1["textures"]):
                raw = self._apply_kit_fix(s, raw, b81u_ch1)
            kits[s] = raw
        sub_doc = dict(self.doc, slots=[r for r in self.doc["slots"] if r["selector"] in subset])
        result, after_kits, notes = self._run_on_memory_kits(kits, sub_doc, RETAIL)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], len(subset) * 3)
        self.assertEqual(result["skipped_slots"], [])
        self.assertEqual(result["retail_kits_kept"], [])
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(len(result["user_notes"]), 1)
        self.assertIn("%d of %d maps are on the disc" % (len(sub_doc["slots"]), len(sub_doc["slots"])), result["user_notes"][0])
        for row in sub_doc["slots"]:
            state, _chunk, span = rl.state_of(row, after_kits[row["selector"]])
            self.assertEqual(state, "after", (row["selector"], row["slot"]))
            self.assertEqual(sha(span), row["after_sha256"], (row["selector"], row["slot"]))

    def test_the_jets_packages_with_their_field_pictures_are_dressed_and_recognised(self):
        """A finished disc carries the alternate field pictures behind the chunks of 19A7/19H7 (88,544 bytes): the maps
        sit in their old place, so they are dressed, and a second build finds them there and changes nothing."""
        from PIL import Image
        from mod_editor.core import nfl2k5_alt_fields as fields, nfl2k5_kit_fixes_2026 as kf
        jets = ("19A7", "19H7")
        rule = next(r for r in fields.rules() if "19H7" in r["kits"])
        pictures = {}
        for name, relative in rule["textures"].items():
            with Image.open(fields.DATA_DIR / relative) as image:
                pictures[name] = np.asarray(image.convert("RGBA"), dtype=np.uint8)
        art = dict(kf.uniforms_b81(), textures=[r for r in kf.uniforms_b81()["textures"]
                                                if r["chunk"] == 1 and r["selector"] in jets])
        kits, plain = {}, {}
        for s in jets:
            plain[s] = self._apply_kit_fix(s, self.v09_kits[s], art)
            kits[s] = fields.apply_kit(plain[s], pictures)
            self.assertGreater(len(kits[s]), len(plain[s]))
            self.assertEqual(kits[s][:len(plain[s])], plain[s])
        sub_doc = dict(self.doc, slots=[r for r in self.doc["slots"] if r["selector"] in jets])
        first, dressed, _notes = self._run_on_memory_kits(kits, sub_doc, RETAIL)
        self.assertEqual((first["written_spans"], first["maps_on_disc"], first["skipped_slots"]), (6, 6, []))
        for s in jets:
            self.assertEqual(dressed[s][len(plain[s]):], kits[s][len(plain[s]):])        # the field pictures stay
        again, after, notes = self._run_on_memory_kits(dressed, sub_doc, None)
        self.assertEqual((again["written_spans"], again["maps_on_disc"], after), (0, 6, dressed))
        self.assertEqual(notes, ["2026 jersey relief: 6 of 6 maps are on the disc (2 kits)."])

    def test_basic_kit_state_writes_only_cowboys_alternates_and_leaves_176_retail_kits_untouched(self):
        """On Basic, 176 of 178 kits hold retail 2004 torsos (even with all 3 bump spans matching 'before') and only
        07A9/07H9 have Studio-repainted torsos. Only 07A9/07H9 get 2026 relief; all 176 retail kits stay byte-identical."""
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        alts = json.loads(kf.DATA_ALTS.read_text(encoding="utf-8"))
        alts_cowboys = dict(alts, textures=[r for r in alts["textures"]
                                            if r["selector"] in ("07A9", "07H9") and r["chunk"] == 1])
        pants_rows = {r["selector"]: r for r in self.doc["slots"] if r["slot"] == "bump_pants"}
        kits = {}
        for s in self.sels:
            buf = bytearray(self.retail_kits[s])
            # Match Basic's post-pants_hem state where bump_pants sits at its 'before' pin on every kit.
            prow = pants_rows[s]
            v09_pants = self.v09_kits[s][prow["offset"]:prow["offset"] + prow["length"]]
            buf[prow["offset"]:prow["offset"] + prow["length"]] = v09_pants
            raw = bytes(buf)
            if s in ("07A9", "07H9"):
                raw = self._apply_kit_fix(s, raw, alts_cowboys)
            kits[s] = raw
        before = dict(kits)
        result, after_kits, notes = self._run_on_memory_kits(kits, self.doc, RETAIL)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], 6)
        self.assertEqual(len(result["retail_kits_kept"]), 176)
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(len(result["skipped_slots"]), 176 * 3)
        changed_sels = sorted(s for s in self.sels if after_kits[s] != before[s])
        self.assertEqual(changed_sels, ["07A9", "07H9"])
        for s in ("07A9", "07H9"):
            for row in [r for r in self.doc["slots"] if r["selector"] == s]:
                state, _chunk, span = rl.state_of(row, after_kits[s])
                self.assertEqual(state, "after", (s, row["slot"]))
                self.assertEqual(sha(span), row["after_sha256"], (s, row["slot"]))
        for s in self.sels:
            if s not in ("07A9", "07H9"):
                self.assertEqual(after_kits[s], before[s], s)
        self.assertEqual(len(result["user_notes"]), 2)
        self.assertIn("6 of 534 maps are on the disc", result["user_notes"][0])
        self.assertIn("176 of the game's own uniforms, left as they are", result["user_notes"][1])
        self.assertNotIn("changed", " ".join(result["user_notes"]).lower())
        self.assertEqual(notes[-len(result["user_notes"]):], result["user_notes"])

    def test_foreign_torso_over_retail_bump_maps_is_untouched(self):
        """A user's foreign torso over retail/'before' bump maps (normal kit, Cowboys alternate, and Seahawks
        retail_base kit) keeps all three of its own bump maps untouched."""
        subset = ("18H0", "07H9", "26H0", "00A0")
        pants_rows = {r["selector"]: r for r in self.doc["slots"] if r["slot"] == "bump_pants"}
        kits = {}
        for s in subset:
            buf = bytearray(self.retail_kits[s])
            prow = pants_rows[s]
            buf[prow["offset"]:prow["offset"] + prow["length"]] = self.v09_kits[s][prow["offset"]:prow["offset"] + prow["length"]]
            if s != "00A0":
                # Put a genuinely foreign user torso into chunk 1 by modifying chest texels (leaving the collar opening
                # intact) and repacking into the exact same TSET span length so it is neither retail nor any shipped
                # Studio 2026 pass.
                from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
                import nfl_vc_lz_fill as fill
                c1 = rl._chunk_for(bytes(buf), rl.TORSO_CHUNK)
                span0 = bytes(buf[c1.offset:c1.end_offset])
                tchunk, decoded, textures = kf.native_textures(span0, "tset")
                tex0 = textures[0]
                planes = list(kf.read_planes(decoded, tchunk, tex0))
                planes[0] = planes[0].copy()
                planes[0][180:196, 240:256] ^= 1
                edited = kf.write_texture(decoded, tchunk, tex0, planes, palette=None)
                repacked, _ = fill.rebuild_fixed_span_filled(span0, edited, encoder="auto")
                self.assertEqual(len(repacked), len(span0))
                buf[c1.offset:c1.end_offset] = repacked
            kits[s] = bytes(buf)
        before = dict(kits)
        sub_doc = dict(self.doc, slots=[r for r in self.doc["slots"] if r["selector"] in subset])
        result, after_kits, notes = self._run_on_memory_kits(kits, sub_doc, RETAIL)
        self.assertEqual(result["state"], "other_uniform")
        self.assertEqual(result["written_spans"], 0)
        for s in subset:
            self.assertEqual(after_kits[s], before[s], s)
        self.assertEqual(result["retail_kits_kept"], ["00A0"])
        self.assertEqual(result["changed_kits_kept"], ["07H9", "18H0", "26H0"])
        self.assertEqual(len(result["user_notes"]), 3)
        self.assertIn("1 of the game's own uniforms, left as it is: 00A0.", result["user_notes"][1])
        self.assertIn("3 kits whose art you changed, left as they are: 07H9, 18H0, 26H0.", result["user_notes"][2])
        self.assertEqual(notes, result["user_notes"])

    def test_falcons_uniform_fixes_b81s_torsos_classify_as_studio_2026(self):
        """Falcons 01A0, 01H0 and 01H9 torsos written by nfl2k5_uniform_fixes_b81s (which runs after relief_2026_b81u
        in mod_build.py) must classify as Studio 2026 and compile cleanly in strict mode."""
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        from mod_editor.core import nfl2k5_uniform_fixes_b81s as ufb

        b81u = kf.uniforms_b81()
        raw10 = self.v09_kits["10H0"]
        ch10 = rl._chunk_for(raw10, 3)
        donor_10h0 = kf.texture_rgba(raw10[ch10.offset:ch10.end_offset])

        kits = {}
        for sel, sw_hex, fd_hex, mode in ufb.FALCONS_KITS:
            sel_doc = dict(b81u, textures=[r for r in b81u["textures"] if r["selector"] == sel])
            raw = self._apply_kit_fix(sel, self.v09_kits[sel], sel_doc)
            j_ch = rl._chunk_for(raw, rl.TORSO_CHUNK)
            s_ch = rl._chunk_for(raw, 3)
            j_span = raw[j_ch.offset:j_ch.end_offset]
            s_span = raw[s_ch.offset:s_ch.end_offset]
            nj, ns = ufb.apply_falcons_swoosh_rgba(
                kf.texture_rgba(j_span), kf.texture_rgba(s_span), donor_10h0,
                swoosh_hex=sw_hex, field_hex=fd_hex, clear_mode=mode,
            )
            buf = bytearray(raw)
            buf[j_ch.offset:j_ch.end_offset] = ufb._rebuild_tset_with_rgba(j_span, nj)
            buf[s_ch.offset:s_ch.end_offset] = ufb._rebuild_tset_with_rgba(s_span, ns)
            kits[sel] = bytes(buf)

        sub_doc = dict(self.doc, slots=[r for r in self.doc["slots"] if r["selector"] in kits])
        result, after_kits, notes = self._run_on_memory_kits(kits, sub_doc, RETAIL, strict=True)
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], 9)
        self.assertEqual(result["skipped_slots"], [])
        self.assertEqual(result["retail_kits_kept"], [])
        self.assertEqual(result["changed_kits_kept"], [])
        self.assertEqual(len(result["user_notes"]), 1)
        self.assertIn("%d of %d maps are on the disc" % (len(sub_doc["slots"]), len(sub_doc["slots"])), result["user_notes"][0])
        for row in sub_doc["slots"]:
            state, _chunk, span = rl.state_of(row, after_kits[row["selector"]])
            self.assertEqual(state, "after", (row["selector"], row["slot"]))
            self.assertEqual(sha(span), row["after_sha256"], (row["selector"], row["slot"]))


class StudioTorsoDigestAndCallbackFixes(unittest.TestCase):
    """Offline tests for review findings 2 and 3 on 66f548f9e."""

    def test_studio_torso_digests_unions_all_shipped_passes_and_never_overwrites_earlier_pins(self):
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf

        digests = rl.studio_torso_digests(rl.relief_b81u())
        # Every shipped kit-fix pass's chunk-1 outputs (and inputs where a later pass builds on an earlier Studio pass)
        # must be unioned, never overwritten by b81u.
        for path in (kf.DATA, kf.DATA_ALTS, kf.DATA_UF3, kf.DATA_SEA1, kf.DATA_OV1, kf.DATA_KU1, kf.DATA_SW1,
                     kf.DATA_NAMES, kf.DATA_B81, kf.DATA_B81U):
            doc = json.loads(path.read_text(encoding="utf-8"))
            for row in doc.get("textures", []):
                if row.get("chunk") != rl.TORSO_CHUNK:
                    continue
                sel = row["selector"]
                self.assertIn(sel, digests, (path.name, sel))
                if row.get("after_sha256"):
                    self.assertIn(row["after_sha256"], digests[sel], (path.name, sel, "after"))
                if row.get("before_sha256") and not (path == kf.DATA_ALTS and sel in ("07A9", "07H9")):
                    self.assertIn(row["before_sha256"], digests[sel], (path.name, sel, "before"))
        # Retail Cowboys throwback torso (DATA_ALTS before_sha256 for 07A9/07H9) must NOT be accepted as Studio 2026.
        alts = json.loads(kf.DATA_ALTS.read_text(encoding="utf-8"))
        for sel in ("07A9", "07H9"):
            before_retail = next(r["before_sha256"] for r in alts["textures"]
                                 if r["selector"] == sel and r["chunk"] == rl.TORSO_CHUNK)
            self.assertNotIn(before_retail, digests[sel], sel)
        # Falcons post-b81u outputs of nfl2k5_uniform_fixes_b81s must be included.
        self.assertIn("074310779b260aa6977755d9814bf2bb5625d1e5fcb70ca6fb030abc3063f3a9", digests["01A0"])
        self.assertIn("6ceffb2f9eacf0891aff7e0e928ce953000e16c4566d01239d976993b17c83b2", digests["01H0"])
        self.assertIn("d3735d30c68615f7744e3e76b55c1b4f39c478f8309dc10ff30c202e977c583b", digests["01H9"])

    def _run_lazy_retail_case(self, *, with_bases, pending_base, retail_exc):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock

        new = b"AAH0:bump_pants".ljust(48, b"\x03")
        row = dict(selector="AAH0", slot="bump_pants", chunk=47, base=pending_base, after_sha256=sha(new))
        document = {"slots": [row]}
        if with_bases:
            document["bases"] = {"bump_jersey": {"selector": "18H0", "chunk": 45, "span_sha256": "0" * 64}}
        disc = {}

        class Image:
            def read_segments(self, segments):
                return disc[segments] if segments in disc else b"studio-torso"

            def write_segments(self, segments, data):
                disc[segments] = bytes(data)

        @contextmanager
        def open_image(path, writable=False):
            yield Image()

        index = SimpleNamespace(entries=[SimpleNamespace(name_id="AAH0", size=4096)],
                                sub_extents=lambda entry, offset, size: (entry.name_id, offset, size))

        def state_of(r, raw):
            span = new[:rl.HEADER.size] + bytes(len(new) - rl.HEADER.size)
            return "before", SimpleNamespace(offset=2048), span

        def compile_slots(todo, spans, doc, *, retail=None, torsos=None, count=None, progress=None):
            return {(r["selector"], r["slot"]): (new, {}) for r in todo}

        calls = []

        def missing_retail():
            calls.append(1)
            raise retail_exc

        with mock.patch.object(rl.bump, "_Image", SimpleNamespace(open=open_image)), \
                mock.patch.object(rl.bump, "_parsed_index", lambda image: index), \
                mock.patch.object(rl.bump, "logical_name_for", lambda name_id: name_id + ".IFF"), \
                mock.patch.object(rl, "state_of", state_of), \
                mock.patch.object(rl, "torso_span", lambda raw: raw), \
                mock.patch.object(rl, "studio_torso_digests", lambda d=None: {}), \
                mock.patch.object(rl, "compile_slots", compile_slots):
            result = rl.apply_to_image("disc.iso", missing_retail, strict=False, document=document)
        return result, calls, disc

    def test_pants_only_and_custom_doc_tolerate_raising_retail_callback(self):
        # Case 1: custom document (no bases), pending slot has base="before": succeeds without calling retail().
        result, calls, disc = self._run_lazy_retail_case(with_bases=False, pending_base="before",
                                                         retail_exc=ValueError("missing"))
        self.assertEqual(result["state"], "applied")
        self.assertEqual(result["written_spans"], 1)
        self.assertEqual(calls, [])
        self.assertEqual(len(disc), 1)

        # Case 2: real-style document with bases, pending slot has base="before": tolerates ValueError and OSError.
        for exc in (ValueError("missing"), OSError("missing")):
            with self.subTest(exc=type(exc).__name__):
                result, _calls, disc = self._run_lazy_retail_case(with_bases=True, pending_base="before",
                                                                  retail_exc=exc)
                self.assertEqual(result["state"], "applied")
                self.assertEqual(result["written_spans"], 1)
                self.assertEqual(len(disc), 1)

        # Case 3: when a pending slot actually needs retail ("base": "retail"), the error still propagates.
        with self.assertRaisesRegex(ValueError, "missing"):
            self._run_lazy_retail_case(with_bases=True, pending_base="retail", retail_exc=ValueError("missing"))


class ShippedDiscTorsoClassification(unittest.TestCase):
    """Read-only torso identity checks across shipped discs (candidate, released v0.9, beta 81 preview)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = rl.relief_b81u()
        cls.sels = rl.selectors(cls.doc)
        cls.jrows = {r["selector"]: r for r in cls.doc["slots"] if r["slot"] == "bump_jersey"}
        cls.studio_torsos = rl.studio_torso_digests(cls.doc)
        cls.retail_torsos = {}
        cls.maps = None
        if RETAIL.is_file():
            cls.retail_torsos = rl.retail_torso_digests(RETAIL, cls.sels)
            with bump._Image.open(RETAIL, writable=False) as rimg:
                ridx = bump._parsed_index(rimg)
                e18 = next(e for e in ridx.entries if bump.logical_name_for(e.name_id) == "18H0.IFF")
                retail_opening = rl.collar_opening(rl.torso_rgba(rimg.read_segments(ridx.sub_extents(e18, 0, e18.size))))
            cls.maps = {"opening": retail_opening}

    def _classify_disc(self, disc_path):
        classified = {}
        digest_misses = []
        with bump._Image.open(disc_path, writable=False) as img:
            idx = bump._parsed_index(img)
            entries = {bump.logical_name_for(e.name_id): e for e in idx.entries}
            for s in self.sels:
                e = entries[s + ".IFF"]
                raw = img.read_segments(idx.sub_extents(e, 0, e.size))
                sp_sha = rl.sha(rl.torso_span(raw))
                if s in self.studio_torsos and sp_sha not in self.studio_torsos[s]:
                    digest_misses.append((s, sp_sha))
                ident, _torso = rl._kit_torso_identity(s, self.jrows[s], raw, self.retail_torsos,
                                                       self.studio_torsos, self.maps, False)
                classified[s] = ident
        return classified, digest_misses

    @unittest.skipUnless(CANDIDATE_DISC.is_file() and RETAIL.is_file(),
                         "needs candidate disc (NFL2K5_B81_CANDIDATE_DISC) and retail disc")
    def test_candidate_disc_falcons_and_all_178_kits_classify_as_studio_2026(self):
        from mod_editor.core import nfl2k5_uniform_art_2026 as art
        classified, digest_misses = self._classify_disc(CANDIDATE_DISC)
        # The finished uniform art comes after the fabric. It draws many torsos anew, and it packs every kit it touches
        # again (16 of them on 12/23 with the same torso picture, point for point), so their pins are no longer the known
        # ones. Every other kit still has the known one, and no kit may be the game's own again.
        redrawn = set(art.document()["kits"]) if digest_misses else set()
        self.assertEqual([row for row in digest_misses if row[0] not in redrawn], [])
        for sel in {"01A0", "01H0", "01H9"} - redrawn:
            self.assertEqual(classified[sel], "studio_2026", sel)
        self.assertEqual(sorted(k for k, v in classified.items() if v == "retail"), [])
        self.assertEqual(sorted(k for k, v in classified.items() if v == "other" and k not in redrawn), [])

    @unittest.skipUnless(V09_DISC.is_file() and RETAIL.is_file(),
                         "needs released v0.9 disc (NFL2K5_V09_XISO) and retail disc")
    def test_v09_disc_all_178_match_studio_digests_and_124_classify_as_studio_2026(self):
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        classified, digest_misses = self._classify_disc(V09_DISC)
        self.assertEqual(digest_misses, [])
        counts = {k: sum(1 for v in classified.values() if v == k) for k in ("retail", "studio_2026", "other")}
        self.assertEqual(counts, {"retail": 0, "studio_2026": 124, "other": 54})
        # Every 'other' kit on raw v0.9 is a kit whose collar opening was later changed by kit_fixes_2026_b81u.
        b81u_ch1 = {r["selector"] for r in kf.uniforms_b81()["textures"] if r.get("chunk") == rl.TORSO_CHUNK}
        others = [s for s, ident in classified.items() if ident == "other"]
        self.assertTrue(set(others) <= b81u_ch1, sorted(set(others) - b81u_ch1))

    @unittest.skipUnless(PREVIEW_DISC.is_file() and RETAIL.is_file(),
                         "needs preview disc (NFL2K5_B81_PREVIEW_DISC) and retail disc")
    def test_preview_disc_all_178_kits_classify_as_studio_2026(self):
        classified, digest_misses = self._classify_disc(PREVIEW_DISC)
        self.assertEqual(digest_misses, [])
        counts = {k: sum(1 for v in classified.values() if v == k) for k in ("retail", "studio_2026", "other")}
        self.assertEqual(counts, {"retail": 0, "studio_2026": 178, "other": 0})


if __name__ == "__main__":
    unittest.main()
