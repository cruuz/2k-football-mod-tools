"""The anchor's studio of the weekly show: same length, only the set's own pictures and two surfaces change.  No game, no sound."""
from __future__ import annotations

import hashlib
import importlib
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from mod_editor.core import nfl2k5_presentation_scenes as scenes
from mod_editor.core import nfl2k5_sportscenter_look as look
from mod_editor.core import nfl2k5_sportscenter_studio as studio

DISC = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION") or ROOT / "extracted") / "ESPN NFL 2K5 (USA)" / "vc_53450030" / "0"
MAN = range(12, 17)                                          # coat, hands, face, hair: the anchor's own pictures


def original(outer=studio.OUTER, at=0, size=studio.SIZE):
    from nfl_outer import parse_archive, read_entry_range
    archive = parse_archive(DISC)
    return read_entry_range(archive, archive.entries[outer], at, size)


class Studio(unittest.TestCase):
    def test_the_folder_holds_the_drawn_parts_only(self):
        """Everything that starts from a picture of the game is computed from the user's disc; the release must not carry it."""
        drawn = {f"{k:02d}_{name}.png" for names in (studio.PICTURES, studio.DRAWN_PARTS) for k, name in names.items()}
        self.assertEqual({path.name for path in studio.FOLDER.glob("*.png")}, drawn | {"trophy1_stand_top.png", "trophy1_stand_keep.png"})
        self.assertFalse((set(studio.PICTURES) | set(studio.RECOLOURED)) & set(MAN))
        self.assertFalse(set(studio.PICTURES) & set(studio.RECOLOURED))

    @unittest.skipUnless(DISC.is_file(), "needs the extracted disc (NFL2K5_RETAIL_EXTRACTION)")
    def test_the_scene_keeps_its_length_the_man_and_the_movements(self):
        old = original()
        self.assertEqual(hashlib.sha256(old).hexdigest(), studio.PINS[0])
        new = studio.compile_studio(old)
        self.assertEqual(hashlib.sha256(new).hexdigest(), studio.PINS[1])
        self.assertEqual(len(new), len(old))
        before, after = (scenes.open_resource(span, outer_index=studio.OUTER, chunk_index=0) for span in (old, new))
        for index in MAN:
            self.assertEqual(scenes.texture_rgba(before, index), scenes.texture_rgba(after, index))
        # outside the pictures: two picture constants, one colour, and corners of the three surfaces
        allowed = set()
        for index in (*studio.PICTURES, *studio.RECOLOURED):
            a, b, c, d = scenes.allocation(scenes.texture_contract(before, index))
            allowed.update(range(a, b)); allowed.update(range(c, d))
        lanes = importlib.import_module("mod_editor.core.nfl2k5_models")
        for shape in before.scene["shapes"]:
            if shape["name"] in studio.SURFACES:
                lane = lanes._shape_lanes(before.scene, shape, bytes(before.decoded))
                allowed.update(range(lane.record_offset + 0x30, lane.record_offset + 0x40))
                start = lanes._stream_base(before.scene, shape, lane.texcoord[0]) + lane.texcoord[1]
                for corner in range(lane.vertex_count):
                    allowed.update(range(start + corner * lane.texcoord[2], start + corner * lane.texcoord[2] + 4))
        for material in before.scene["materials"]:
            if material["name"] == "monitorbg":
                allowed.update(range(material["record_offset"] + 24, material["record_offset"] + 28))
        a, b = bytes(before.decoded), bytes(after.decoded)
        self.assertEqual([k for k in range(len(a)) if a[k] != b[k] and k not in allowed], [])

    @unittest.skipUnless(DISC.is_file(), "needs the extracted disc (NFL2K5_RETAIL_EXTRACTION)")
    def test_the_rushing_titles_trophy_stands(self):
        """A lying one touches the right edge of its picture from top to bottom; a standing one is empty in its corners above."""
        from nfl_txtr import unswizzle_2d
        old = original(studio.TROPHY_OUTER, studio.TROPHY_AT, studio.TROPHY_SIZE)
        stand, men = original(studio.TROPHY_OUTER, studio.STAND_AT, studio.TROPHY_SIZE), original(studio.MEN_OUTER, studio.MEN_AT, studio.MEN_SIZE)
        self.assertEqual([hashlib.sha256(span).hexdigest() for span in (stand, men)], [studio.STAND_PIN, studio.MEN_PIN])
        new = studio.compile_trophy(old, stand, men)
        self.assertEqual([hashlib.sha256(span).hexdigest() for span in (old, new)], list(studio.TROPHY_PINS))
        self.assertEqual((len(new), new[:studio.TROPHY_HEAD]), (len(old), old[:studio.TROPHY_HEAD]))
        used = {}
        for name, span in (("old", old), ("new", new)):
            body = span[studio.TROPHY_HEAD:]
            strength = [body[32768 + 4 * k + 3] for k in range(256)]
            pixels = unswizzle_2d(body[:32768], 128, 256, 1)
            used[name] = [sum(strength[k] > 128 for k in pixels[128 * y:128 * y + 128]) for y in range(256)]
        self.assertLess(max(used["old"][240:]), 40)
        self.assertGreater(max(used["old"][:30]), 0)
        self.assertEqual(max(used["new"][:30]), 0)
        self.assertGreater(max(used["new"][190:215]), 110)                                      # the pedestal's foot

    @unittest.skipUnless(DISC.is_file(), "needs the extracted disc (NFL2K5_RETAIL_EXTRACTION)")
    def test_the_opening_changes_its_colours_and_nothing_else(self):
        old = original(studio.OUTER, studio.OPENING_AT, studio.OPENING_SIZE)
        self.assertEqual(hashlib.sha256(old).hexdigest(), studio.OPENING_PINS[0])
        new = studio.compile_opening(old)
        self.assertEqual(hashlib.sha256(new).hexdigest(), studio.OPENING_PINS[1])
        before, after = (scenes.open_resource(span, outer_index=studio.OUTER, chunk_index=2) for span in (old, new))
        named = {material["name"]: material["record_offset"] + 24 for material in before.scene["materials"]}
        self.assertLessEqual(set(studio.OPENING_COLOURS), set(named))
        allowed = {at + k for name, at in named.items() if name in studio.OPENING_COLOURS or name.startswith("ring") for k in range(3)}
        for number in studio.OPENING_LIGHTS:                                                    # colours of the reflections, not their strength
            at = before.system_bytes + before.scene["embedded_textures"][number]["palette_offset"]
            allowed |= {k for k in range(at, at + 1024) if (k - at) % 4 < 3}
            for entry in range(at, at + 1024, 4):                                               # nothing blue and nothing orange is left
                blue, green, red, _alpha = after.decoded[entry:entry + 4]
                self.assertLess(blue - red, 20)
                self.assertLess(abs(green - blue), 24)
        a, b = bytes(before.decoded), bytes(after.decoded)
        self.assertEqual([k for k in range(len(a)) if a[k] != b[k] and k not in allowed], [])

    @unittest.skipUnless(DISC.is_file(), "needs the extracted disc (NFL2K5_RETAIL_EXTRACTION)")
    def test_the_words_on_the_wall_stay_readable(self):
        """White words over the middle of the wall screen: a quiet, dark ground."""
        after = scenes.open_resource(studio.compile_studio(original()), outer_index=studio.OUTER, chunk_index=0)
        wide, high, rgba = scenes.texture_rgba(after, 1)
        light = [max(rgba[4 * (y * wide + x):4 * (y * wide + x) + 3]) for y in range(high // 5, high * 4 // 5) for x in range(wide // 5, wide * 4 // 5)]
        self.assertLess(max(light), 72)
        self.assertLess(max(light) - min(light), 32)

    @unittest.skipUnless(DISC.is_file(), "needs the extracted disc (NFL2K5_RETAIL_EXTRACTION)")
    def test_the_cards_that_are_built_are_the_ones_the_build_accepts(self):
        """A changed measure without new check sums would make every build refuse."""
        outer, at, size, _digest = look.TOSS
        region, toss = original(look.OUTER, 0, look.REGION), original(outer, at, size)
        for wide, want in ((True, look.PINS[1]), (False, look.PINS[2])):
            self.assertEqual(look.sha(look.compile_region(region, toss, wide)), want, "16:9" if wide else "4:3")


if __name__ == "__main__":
    unittest.main()
