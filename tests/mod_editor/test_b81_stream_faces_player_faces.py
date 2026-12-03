"""b81 stream-faces: fail-first tests for Fernando Mendoza (1782) and Patrick Mahomes (0214) face triplets."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]

EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ""))
PACK0 = EXTRACTION / "ESPN NFL 2K5 (USA)" / "vc_53450030" / "0" if os.environ.get("NFL2K5_RETAIL_EXTRACTION") else Path("/nonexistent")


class PlayerFacesB81DataTests(unittest.TestCase):
    """Runs everywhere: pins, retail-free transparent atlas boxes, and step wiring."""

    def test_module_and_pins_available(self):
        from mod_editor.core import nfl2k5_player_faces_b81 as pf
        self.assertTrue(pf.available())
        pins = pf.load_pins()
        self.assertEqual(set(pins["faces"]), {"1782", "0214"})
        for fid in ("1782", "0214"):
            for fam in ("f", "h"):
                arr = np.asarray(Image.open(pf.DATA_DIR / f"{fam}{fid}.png").convert("RGBA"))
                self.assertEqual(arr.shape, (256, 256, 4))
                # Retail eye/teeth/mouth atlas block must be transparent (no retail pixels shipped)
                self.assertTrue((arr[197:, :136, 3] == 0).all(), f"{fam}{fid}.png must leave atlas box transparent")
                self.assertTrue((arr[:197, :, 3] == 255).all(), f"{fam}{fid}.png face area must be opaque")

    def test_step_registered_in_build_steps_and_mod_build(self):
        from mod_editor.core import build_steps, mod_build
        self.assertIn("player_faces_b81", build_steps.STEP_LABELS)
        self.assertTrue(hasattr(mod_build, "_apply_player_faces_b81"))


@unittest.skipUnless(PACK0.is_file(), "private USA pack 0 required")
class PlayerFacesB81CodecTests(unittest.TestCase):
    """Offline proof against retail pack 0: Mendoza slot+pf package and Mahomes fixed-span in-place patch."""

    def test_mahomes_0214_fits_retail_pf_fixed_spans_and_roundtrips(self):
        import nfl_outer as oa
        import nfl_txtr as tx
        from mod_editor.core import nfl2k5_alien_prospect as ap
        from mod_editor.core import nfl2k5_player_faces_b81 as pf

        arc = oa.parse_archive(PACK0)
        by_nid = {e.name_id: e for e in arc.entries}
        pf0214 = oa.read_entry_bytes(arc, by_nid[ap.name_id("pf0214.iff")])
        pf1932 = oa.read_entry_bytes(arc, by_nid[ap.name_id("pf1932.iff")])

        h_atlas = pf._pf_texture_rgb(pf1932, "h1932")
        h_rgb = pf.compose_rgb("0214", "h", h_atlas)
        n_rgb = pf.compose_rgb("0214", "n")
        patched = pf.patch_pf_in_place(pf0214, "0214", h_rgb, n_rgb)
        self.assertEqual(len(patched), len(pf0214))
        old_chunks = tx.parse_chunks(pf0214, allow_trailing=True)
        new_chunks = tx.parse_chunks(patched, allow_trailing=True)
        self.assertEqual([(c.kind, c.offset, c.stored_size) for c in new_chunks],
                         [(c.kind, c.offset, c.stored_size) for c in old_chunks])
        # SHAP chunk untouched byte-for-byte
        s_old = pf0214[old_chunks[2].offset:old_chunks[2].offset + 32 + old_chunks[2].stored_size]
        s_new = patched[new_chunks[2].offset:new_chunks[2].offset + 32 + new_chunks[2].stored_size]
        self.assertEqual(s_new, s_old)
        # h0214 and n0214 decode cleanly with expected names
        for c, want_name in zip(new_chunks[:2], ("h0214", "n0214")):
            dec, _ = tx.decode_chunk(patched, c)
            self.assertEqual(tx.parse_texture(dec, c).name, want_name)

    def test_mendoza_1782_builds_valid_face_slot_and_pf_package(self):
        import nfl_outer as oa
        import nfl_txtr as tx
        from mod_editor.core import nfl2k5_alien_prospect as ap
        from mod_editor.core import nfl2k5_player_faces_b81 as pf

        arc = oa.parse_archive(PACK0)
        by_nid = {e.name_id: e for e in arc.entries}
        rec = oa.read_entry_bytes(arc, by_nid[ap.name_id("igfaces.iff")])
        cdf = oa.read_entry_bytes(arc, by_nid[ap.name_id("igfaces.cdf")])
        count, slot, hashes = ap.parse_record(rec)
        i2034 = hashes.index(ap.member_hash("f2034"))
        f2034_slot = cdf[i2034 * slot:(i2034 + 1) * slot]
        f_atlas = pf._slot_texture_rgb(f2034_slot, "f2034")
        f_rgb = pf.compose_rgb("1782", "f", f_atlas)
        f1782_slot = pf.build_face_slot(f2034_slot, "f2034", "f1782", f_rgb)
        self.assertEqual(len(f1782_slot), slot)
        ch = tx.parse_chunks(f1782_slot, allow_trailing=True)[0]
        dec, _ = tx.decode_chunk(f1782_slot, ch)
        t = tx.parse_texture(dec, ch)
        self.assertEqual((t.name, t.width, t.height, t.mip_levels, t.format_name), ("f1782", 256, 256, 6, "DXT1"))

        pf2034 = oa.read_entry_bytes(arc, by_nid[ap.name_id("pf2034.iff")])
        pf9001 = oa.read_entry_bytes(arc, by_nid[ap.name_id("pf9001.iff")])
        h_atlas = pf._pf_texture_rgb(pf2034, "h2034")
        h_rgb = pf.compose_rgb("1782", "h", h_atlas)
        n_rgb = pf.compose_rgb("1782", "n")
        pf1782 = pf.build_pf_package(pf9001, "9001", "1782", h_rgb, n_rgb)
        names = [ap._resource_name(pf1782, c) for c in tx.parse_chunks(pf1782, allow_trailing=True)]
        self.assertEqual(names, ["h1782", "n1782", "s1782"])

        # Grow igfaces record + cdf with f1782 and confirm hash order & size
        new_rec, new_cdf = pf.upsert_face_record(rec, cdf, {"f1782": f1782_slot}, "igface2.cdf")
        c2, s2, h2 = ap.parse_record(new_rec)
        self.assertEqual(c2, count + 1)
        self.assertEqual(len(new_cdf), c2 * s2)
        self.assertIn(ap.member_hash("f1782"), h2)
        # Re-upserting f1782 replaces in place without growing count
        new_rec2, new_cdf2 = pf.upsert_face_record(new_rec, new_cdf, {"f1782": f1782_slot}, "igface2.cdf")
        self.assertEqual((new_rec2, new_cdf2), (new_rec, new_cdf))


if __name__ == "__main__":
    unittest.main()
