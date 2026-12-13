"""Modern helmets reads its own output beside the captain patch (reviewer 1, 12/10).

The captain patch (b81 W2) grows lo_body (o3c113) by one CAPTAIN_patch material after hair styles. Modern helmets
judged that scene through hair styles' retail_shaped only, which refuses the extra material, so every release disc
read modern_helmets "foreign" though the recipe has it on. It now undoes the captain growth first (byte for byte, as
hair styles' own collection status does). Failing first at d916e8a11: the candidate disc and the grown scene read
foreign.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_captain_patch as captain  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_modern_helmets as helmets  # noqa: E402

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO") or ROOT / "ESPN NFL 2K5 (USA).xiso.iso")
# a beta 81 release-recipe disc (Modern helmets revolution, hair styles, captains on); the integrator's candidate
RELEASE_DISC = os.environ.get("NFL2K5_B81_CANDIDATE_DISC")


def _scene(path, key):
    with helmets._outer_image()(str(path)) as archive:
        payload = helmets._read_entry(archive, helmets.OUTER)
    _outer, index = models.parse_model_key(key)
    return helmets.decode_span_bytes(helmets._chunk_span(payload, helmets._chunks(payload)[index]), b"")


@unittest.skipUnless(RETAIL_XISO.is_file(), "the user's retail ESPN NFL 2K5 disc image is absent (NFL2K5_RETAIL_XISO)")
class GrownSceneRoundTrip(unittest.TestCase):
    def test_lo_body_with_hair_set_e_and_the_captain_patch_reads_like_hair_alone(self):
        key = hair.LO
        retail = _scene(RETAIL_XISO, key)
        pins = helmets.load_pins(mode="revolution")
        grown, _ = hair.grow_scene(key, retail, numbers=True, top_map=hair.TOP_OF_MESH)
        with_captain, _ = captain.grow_scene(key, grown)
        self.assertTrue(captain.has_patch_material(key, with_captain))
        self.assertEqual(helmets.classify(key, with_captain, pins), helmets.classify(key, grown, pins))
        self.assertNotEqual(helmets.classify(key, with_captain, pins)[0], "foreign")


    def test_a_damaged_captain_patch_reads_foreign(self):
        # Gemini review 12/10: the captain growth is undone only when regrowing gives the exact bytes back
        key = hair.LO
        retail = _scene(RETAIL_XISO, key)
        pins = helmets.load_pins(mode="revolution")
        grown, _ = hair.grow_scene(key, retail, numbers=True, top_map=hair.TOP_OF_MESH)
        import base64
        import copy
        geom = copy.deepcopy(captain.load_geometry())
        records = bytearray(base64.b64decode(geom["scenes"][key]["records_b64"]))
        records[0] ^= 0x01                              # the patch's own first vertex moved: not the owner's growth
        geom["scenes"][key]["records_b64"] = base64.b64encode(bytes(records)).decode()
        damaged = captain.grow_scene(key, grown, geom)[0]
        self.assertTrue(captain.has_patch_material(key, damaged))
        self.assertEqual(captain.strip_scene(key, damaged), grown)      # the strip alone cannot tell
        self.assertEqual(helmets.classify(key, damaged, pins), ("foreign", "foreign"))

@unittest.skipUnless(RELEASE_DISC and Path(RELEASE_DISC).is_file(),
                     "NFL2K5_B81_CANDIDATE_DISC (a beta 81 release-recipe disc) is not set")
class ReleaseDisc(unittest.TestCase):
    def test_the_release_disc_reads_its_helmet_mode(self):
        self.assertEqual(helmets.image_status(RELEASE_DISC, "revolution"), "applied")
        self.assertEqual(helmets.image_mode(RELEASE_DISC), "revolution")


if __name__ == "__main__":
    unittest.main()
