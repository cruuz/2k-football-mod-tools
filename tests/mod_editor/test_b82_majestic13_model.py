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
#: the bundles verified in the game (the receipt's after_sha256), by variant
VERIFIED_SHA256 = {
    "dd": "26844a001fddef9772204bda490653dff6abd08de91e60bae67a1843cf82f777",
    "dr": "a4c119a44d148253fb790b975fe9d69c11d978839483c2e553e0f712fbbaf003",
    "ds": "1fd06bdc59e4a08256125e79bf8be3ef6026fe4f62185903daf08ac58818a665",
    "ad": "a72d2ba211049261d556eb613552bae9b2c67169c947650567a60fc71a911047",
    "ar": "322cd6077a57b128d8aa5479eb3563dfa6255ccf8f2c5e32a2f6124f396cca05",
    "as": "ca0ce9e8f52c7ef9f9279dc45be4c7da937cbff91a379d351ead11f8a0e9eaf4",
    "nd": "35abffc158dda15a140a4919e889f004858d79be1bf16dfaf770e8e4405808cc",
    "nr": "3f9889c8144bec4abaf1256db833e3ada947510b4b8b7be28a863d9db9534800",
    "ns": "fd5df42e4cdd3de770230d05feb30d2465b6c7cd302307184de5070de0f90ab8",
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
        self.assertEqual(pins["generator"]["revision"], "r18 day, r17 dusk and night")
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
