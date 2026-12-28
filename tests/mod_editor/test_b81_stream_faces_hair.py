"""b81 stream-faces: Zion Bowman / style 11 (locs_light) light ends consistency tests."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]

from mod_editor.core import nfl2k5_hair_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402

EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ""))
PACK0 = EXTRACTION / "ESPN NFL 2K5 (USA)" / "vc_53450030" / "0" if os.environ.get("NFL2K5_RETAIL_EXTRACTION") else Path("/nonexistent")


class LocsLightConsistencyTests(unittest.TestCase):
    """Style 11 (long_locs_light): dark roots and crown, light ends, and the same hair with the helmet on and off."""

    def test_locs_light_is_dark_at_the_roots_and_light_at_the_ends(self):
        art = Image.open(hs.ART_DIR / "locs_light.png").convert("RGBA")
        arr = np.asarray(art, np.float32)
        self.assertEqual(arr.shape, (64, 64, 4))

        def light(first, last):
            part = arr[first:last]
            return float(part[part[..., 3] > 128][:, :3].mean())
        self.assertLess(light(0, 27), 45.0)                       # the crown and the first part below the helmet
        self.assertLess(light(16, 27), 55.0)                      # v 0.25 to 0.42 hangs out of the helmet: dark too
        self.assertGreater(light(48, 62), 90.0)
        self.assertGreater(light(48, 62), 3 * light(0, 27))
        top = arr[4:28, 18:28, 3]                                 # what the scalp top is drawn with
        self.assertTrue((top == 255).all())

    def test_locs_light_pins_agree(self):
        self.assertTrue(hs.available())

    @unittest.skipUnless(PACK0.is_file(), "private USA pack 0 required")
    def test_legacy_locs_light_collection_upgrades_cleanly(self):
        import nfl_outer as oa
        arc = oa.parse_archive(PACK0)
        outer3 = oa.read_entry_bytes(arc, arc.entries[hs.OUTER])
        applied, _ = hs.compile_collection(outer3)
        self.assertEqual(hs.collection_status(applied), "applied")
        # Simulate a preview/v0.9 disc whose hair_locs_light carries the pre-b81 dark-root span
        legacy_sha = "0fd45c47c07c74dd0815c496d11f60e4ce4b7db65913a05f47f8b416bbb2b1a7"
        self.assertIn(legacy_sha, getattr(hs, "LEGACY_TEXTURE_PINS", {}).get("locs_light", ()))
        # Build an outer3 containing the old dark-root locs_light texture
        from tools import nfl2k5_hair_styles_generate as hg
        old_rgba = hg.ropes(kind="locs", seed=12, tip=(0.80, 0.60, 0.32)).convert("RGBA").tobytes()
        chunks = hs._chunks(outer3)
        template = hs._chunk_span(outer3, chunks[hs.DREAD_CHUNK])
        old_span = hs.compile_texture("locs_light", template, rgba=old_rgba)
        self.assertEqual(hs.sha(old_span), legacy_sha)
        spans = hs._texture_spans(applied)
        idx, cur_span = spans["locs_light"]
        self.assertEqual(len(old_span), len(cur_span))
        c_applied = hs._chunks(applied)[idx]
        legacy_outer3 = applied[:c_applied.offset] + old_span + applied[c_applied.offset + len(cur_span):]
        self.assertEqual(hs.collection_status(legacy_outer3), "previous")
        upgraded, rec = hs.compile_collection(legacy_outer3)
        self.assertEqual(hs.collection_status(upgraded), "applied")
        self.assertEqual(upgraded, applied)
        self.assertEqual(rec["status"], "upgraded")


if __name__ == "__main__":
    unittest.main()
