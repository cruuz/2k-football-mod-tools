"""Majestic 13 (b82): the nine venue bundles composed byte for byte from the retail s44 bundles and the repo's decoded
deltas. The build-from-retail test compares against the nine SHA-256 values of the bundles verified in the game (the
after_sha256 values of the "SOFTDRINK 2K28 beta 81 a94518f3e + MAJESTIC 13" apply receipt, copied here)."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mod_editor.core import nfl2k5_majestic13_model as m13  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
#: the author's finished bundles by variant: look 2 of 12/23 with the clock colon and the neutral mirror picture, the benches' gear of 12/24, checked in offline renders; the game visit is still to come
#: (the version seen in the game on 12/10 was r18)
VERIFIED_SHA256 = {
    "dd": "dc92cb672cfe08b92585a373787b1a07d28c15b97c7383bb46078f42f8e0664f",
    "dr": "e7cdd7ab3e301f0edca75e8f21b59ee904bb61c2e075c1a0cf2dbd94332e6681",
    "ds": "b29673af93454caf02f7364bf2b7e7b16ae70e6e02440e119e09c320b5b86ccd",
    "ad": "72867a7e6f97ce5c923f1c8c8e36e55e524bb8f455ed70729a1fc85b508130cf",
    "ar": "86944f89d1b6bef2d9d3d9632697084bbd3b8990241e0e8b137968207f5b1813",
    "as": "aedc6dce2fbcb936cc98e8d2ab4df6ffc25865421cd992d0ba2acd2676eb8294",
    "nd": "1942721a6ba346ad036288a1ef3442d99f5205b062ef991e3e8ca70dfa76aea4",
    "nr": "d11c79335cbeca304865e25eeca968af5b78466dcdace782c4552d616ca5ea3a",
    "ns": "01c875312631d71a5f61cd1c9393da873b93abf15041183834de64697c113f20",
}
#: the retail file sizes of the nine s44 bundles (the venue keeps them)
RETAIL_SIZES = {"dd": 1423456, "dr": 1414464, "ds": 1403088, "ad": 1386192, "ar": 1394864, "as": 1385744,
                "nd": 1371616, "nr": 1387008, "ns": 1380160}
HEX64 = re.compile(r"[0-9a-f]{64}")


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


class Data(unittest.TestCase):
    def test_pins_are_well_formed(self):
        pins = m13.pins()
        self.assertEqual(pins["schema"], m13.PINS_SCHEMA)
        self.assertEqual((pins["owner"], pins["name"], pins["template_code"]), (m13.OWNER, m13.NAME, "s44"))
        self.assertEqual(pins["generator"]["revision"], "look 2 (2026-12-23): station hull, boards, stands, painted lines; "
                         "clock colon as two dots, neutral day picture on helmets; "
                         "the benches' drinks and towels with today's marks (2026-12-24); "
                         "the goal post pads with the stadium's own emblem (2026-12-25)")
        self.assertEqual(set(pins["variants"]), set(m13.VARIANTS))
        self.assertEqual(m13.VARIANTS, ("dd", "dr", "ds", "ad", "ar", "as", "nd", "nr", "ns"))
        for v, pin in pins["variants"].items():
            with self.subTest(variant=v):
                for key in ("retail_sha256", "output_sha256", "delta_sha256"):
                    self.assertRegex(pin[key], HEX64)
                self.assertEqual(pin["output_sha256"], VERIFIED_SHA256[v])
                self.assertEqual(pin["template_name"], f"s44{v}.iff")
                self.assertEqual(pin["retail_size"], RETAIL_SIZES[v])
                self.assertEqual(pin["output_size"], pin["retail_size"])
                self.assertNotEqual(pin["retail_sha256"], pin["output_sha256"])
        self.assertEqual(len({p["retail_sha256"] for p in pins["variants"].values()}), 9)

    def test_every_delta_decodes(self):
        st = m13.store()
        for v in m13.VARIANTS:
            delta = st.delta(v)
            with self.subTest(variant=v):
                self.assertEqual([e["index"] for e in delta["chunks"]], list(range(len(delta["chunks"]))))
                for e in delta["chunks"]:
                    if "copy" in e:
                        self.assertLess(e["copy"], delta["retail_chunks"])
                        continue
                    self.assertIn(e["encoder"], m13.ENCODERS)
                    ops = m13.decode_ops(st.stream(e["ops"]))
                    literal = st.stream(e["literals"]) if e["literals"] else b""
                    self.assertEqual(sum(n for _k, _a, n in ops), e["decoded_size"])
                    self.assertEqual(sum(n for k, _a, n in ops if k < 0), len(literal))
                    self.assertTrue(all(-1 <= k < delta["retail_chunks"] for k, _a, _n in ops))
                    self.assertEqual(m13.encode_ops(ops), st.stream(e["ops"]))

    def test_op_streams_round_trip(self):
        ops = [(-1, 0, 5), (3, 1 << 20, 300), (0, 0, 16), (-1, 5, 1)]
        self.assertEqual(m13.decode_ops(m13.encode_ops(ops)), ops)
        self.assertEqual(m13.apply_ops([(-1, 0, 2), (0, 1, 3), (-1, 2, 1)], b"abc", lambda k: b"wxyz"), b"abxyzc")

    def test_bundle_names(self):
        self.assertEqual(m13.bundle_names("s44"), ("s44dd.iff", "s44dr.iff", "s44ds.iff", "s44ad.iff", "s44ar.iff",
                                                   "s44as.iff", "s44nd.iff", "s44nr.iff", "s44ns.iff"))
        self.assertEqual(m13.bundle_names("s49"), tuple(f"s49{v}.iff" for v in m13.VARIANTS))
        for bad in ("s4", "x44", "s449", 44):
            with self.assertRaises(m13.Majestic13Error):
                m13.bundle_names(bad)
        self.assertEqual(m13.variant_of("s49nr.iff"), "nr")

    def test_status_of_an_unknown_bundle(self):
        self.assertEqual(m13.status_of(b"not a bundle"), "foreign")

    def test_sources_credit_every_picture(self):
        import json
        doc = json.loads((m13.DATA_DIR / "SOURCES.json").read_text(encoding="utf-8"))
        files = {s.get("file") for s in doc["sources"]}
        for name in ("Land_ocean_ice_2048.jpg", "The_earth_at_night.jpg", "Solarsystemscope_texture_2k_moon.jpg",
                     "Orion_Nebula_-_Hubble_2006_mosaic_18000.jpg", "Messier51_sRGB.jpg",
                     "M104_ngc4594_sombrero_galaxy_hi-res.jpg", "textures/center_logo.png", "textures/logo.png"):
            self.assertIn(name, files)
        for s in doc["sources"]:
            self.assertIn("majestic13_use", s)
            if s["majestic13_use"].startswith("in the bundles") and s.get("origin") != "the mod's own work":
                self.assertTrue(s.get("url") or s.get("source_url"), s)
                self.assertTrue(s.get("licence") or s.get("licence_or_trademark"), s)
        self.assertEqual(sum(1 for s in doc["sources"] if s.get("origin") == "the mod's own work"), 1)


@unittest.skipUnless(RETAIL.is_file(), "needs the retail disc image: set NFL2K5_RETAIL_XISO")
class FromRetail(unittest.TestCase):
    _retail = _built = None

    @classmethod
    def retail(cls):
        if cls._retail is None:
            cls._retail = m13.read_retail_bundles(RETAIL)
        return cls._retail

    @classmethod
    def built(cls):
        if cls._built is None:
            cls._built = m13.compose_all(cls.retail(), workers=2)
        return cls._built

    def test_build_from_retail_equals_the_verified_disc(self):
        built = self.built()
        self.assertEqual({v: sha(b) for v, b in built.items()}, VERIFIED_SHA256)
        for v in m13.VARIANTS:
            self.assertEqual(len(built[v]), RETAIL_SIZES[v])
            self.assertEqual(len(built[v]), len(self.retail()[v]))

    def test_helmets_mirror_no_day_sky_and_the_clock_has_a_colon(self):
        """b81: this hall mirrors its picture at full strength and is written after the build's own mirror step, so its files
        bring the neutral picture themselves; the clock shows two dots, not one lit block."""
        from mod_editor.core import nfl2k5_helmet_mirror as mirror
        from tests.mod_editor.test_b778_sd3_digits import shown_colon
        for v in m13.VARIANTS:
            self.assertEqual(mirror.mirror_bundle(self.built()[v])[1], "dark", v)
            part = shown_colon(self.built()[v])
            light = part[..., :3].mean(axis=2) * (part[..., 3] / 255.0)
            self.assertTrue(light.min() <= 110 < light.max(), v)

    def test_the_goal_post_pads_do_not_name_a_super_bowl(self):
        """The pads came unchanged from the building the venue is made from and read SUPER BOWL XLIII (seen in the game, 12/25)."""
        from mod_editor.core import nfl2k5_modern_metlife as mm
        tx = mm._tools()[0]
        old = {"4a8edb6bae", "9e3c3f8150", "24d3b60ce4", "e7c96b8b18", "bb92af3e92", "5d996438e1"}      # dry, rain, snow
        for v, bundle in self.built().items():
            pads = {}
            for chunk in tx.parse_chunks(bundle, allow_trailing=True):
                if chunk.kind == "TXTR":
                    decoded = bytes(tx.decode_chunk(bundle, chunk)[0])
                    info = tx.parse_texture(decoded, chunk)
                    if info.name.startswith("pad_"):
                        pads[info.name] = (sha(decoded)[:10], sha(bytes(tx.texture_to_rgba(decoded, chunk, info))))
            self.assertEqual(set(pads), {"pad_north", "pad_south"}, v)
            self.assertFalse({known for known, _p in pads.values()} & old, v)
            self.assertEqual(len({picture for _k, picture in pads.values()}), 1, v)              # both ends alike, none mirrored

    def test_the_benches_carry_todays_gear(self):
        """These files come onto the disc after the step that paints it, so it is in them (gear check of a disc, 12/24)."""
        from mod_editor.core import nfl2k5_historic_styles as styles, nfl2k5_shield_everywhere as everywhere
        document = everywhere.table()
        for v, bundle in self.built().items():
            rows = document["files"][str(styles.name_id(f"s49{v}.iff"))]
            states = {k: x for _s, _e, seen in everywhere._look(bundle, [(int(c), k) for c, k in rows.items()], document)
                      for k, x in seen.items()}
            self.assertEqual({k.split("_")[1] for k in states}, {"cooler", "cups", "jug", "towels"}, v)
            self.assertEqual(set(states.values()), {"applied"}, v)

    def test_status_by_hash(self):
        for v in m13.VARIANTS:
            self.assertEqual(m13.status_of(self.retail()[v]), "retail")
            self.assertEqual(m13.status_of(self.built()[v]), "majestic13")

    def test_compose_is_deterministic(self):
        """Twice in this process and once in a fresh interpreter under another hash seed."""
        self.assertEqual(m13.compose("dd", self.retail()["dd"]), self.built()["dd"])
        code = ("import sys, hashlib; sys.path.insert(0, sys.argv[1]); "
                "from mod_editor.core import nfl2k5_majestic13_model as m; "
                "r = m.read_retail_bundles(sys.argv[2]); "
                "print(hashlib.sha256(m.compose('nr', r['nr'])).hexdigest())")
        for seed in ("0", "4242"):
            env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONDONTWRITEBYTECODE="1")
            out = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT), str(RETAIL)], env=env,
                                 capture_output=True, text=True, timeout=900)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            self.assertEqual(out.stdout.strip().splitlines()[-1], VERIFIED_SHA256["nr"])

    def test_a_bundle_with_one_flipped_byte_is_refused(self):
        data = bytearray(self.retail()["ad"])
        data[len(data) // 2] ^= 0x01
        with self.assertRaises(m13.Majestic13Error):
            m13.compose("ad", bytes(data))
        with self.assertRaises(m13.Majestic13Error):
            m13.compose("ad", self.retail()["dd"])

    def test_audit_no_retail_bytes_in_the_repo_data(self):
        report = m13.audit(self.retail())
        self.assertTrue(report["ok"], {k: v for k, v in report.items() if k != "rows"})
        self.assertLessEqual(report["max_run"], m13.AUDIT_BOUND)
        self.assertLess(report["data_bytes_on_disk"], 8 * 1024 * 1024)


class ReleaseContract(unittest.TestCase):
    """The packed data ships only as the reviewed bytes, and only with its picture credits in NOTICE.md."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "packaging"))
        try:
            import check_2k5_mod_studio_release as release
        finally:
            sys.path.remove(str(ROOT / "packaging"))
        cls.release = release

    def test_the_contract_lists_exactly_the_packed_files(self):
        folder = ROOT / "data/nfl2k5_majestic13/blobs"
        files = {p.relative_to(ROOT).as_posix(): (p.stat().st_size, sha(p.read_bytes())) for p in folder.glob("*.xz")}
        self.assertEqual(self.release.REVIEWED_MAJESTIC13_BLOBS, files)
        allowlist = (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").split()
        self.assertEqual(set(files) - set(allowlist), set())
        for relative in files:
            self.release._validate_majestic13_blob(ROOT / relative, relative, (ROOT / relative).stat())

    def test_changed_bytes_are_refused(self):
        relative, (size, _digest) = min(self.release.REVIEWED_MAJESTIC13_BLOBS.items(), key=lambda row: row[1][0])
        data = bytearray((ROOT / relative).read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "blob.xz"
            for changed in (bytes(data[:-1]), bytes([data[0] ^ 1]) + bytes(data[1:])):
                path.write_bytes(changed)
                with self.subTest(size=len(changed)), self.assertRaisesRegex(self.release.ReleaseCheckError, "changed"):
                    self.release._validate_majestic13_blob(path, relative, path.stat())
        self.assertNotIn(".xz", self.release.ALLOWED_SUFFIXES)

    def test_it_cannot_ship_without_its_picture_credits(self):
        shipped = set(self.release.REVIEWED_MAJESTIC13_BLOBS) | {"NOTICE.md"}
        self.release._check_majestic13_notices(ROOT, shipped)
        with tempfile.TemporaryDirectory() as folder:
            notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8")
            (Path(folder) / "NOTICE.md").write_text(notice.replace("Solar System Scope", ""), encoding="utf-8")
            with self.assertRaisesRegex(self.release.ReleaseCheckError, "Solar System Scope"):
                self.release._check_majestic13_notices(Path(folder), shipped)
            with self.assertRaisesRegex(self.release.ReleaseCheckError, "picture credits"):
                self.release._check_majestic13_notices(Path(folder), shipped - {"NOTICE.md"})
            self.release._check_majestic13_notices(Path(folder), {"NOTICE.md"})      # nothing of it ships: nothing owed


if __name__ == "__main__":
    unittest.main()
