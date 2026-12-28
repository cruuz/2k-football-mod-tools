"""Dark hair, not green hair, on the players at the bench (gamedata.iff, sideline_skin_00 to 05)."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_bench_hair as bench

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))


class RuleTests(unittest.TestCase):
    def test_green_and_blue_hair_turns_neutral_at_the_same_brightness(self):
        for old in ((24, 39, 28), (8, 25, 25), (0, 20, 30), (37, 51, 39)):
            r, g, b = bench.hair_colour(*old)
            self.assertTrue(r >= g >= b, (old, (r, g, b)))
            light = [299 * c[0] + 587 * c[1] + 114 * c[2] for c in (old, (r, g, b))]
            self.assertLess(abs(light[0] - light[1]), 2000)

    def test_skin_and_bright_colours_stay(self):
        for old in ((206, 161, 135), (90, 60, 40), (54, 34, 26), (150, 150, 150), (235, 230, 190), (0, 0, 0)):
            self.assertEqual(bench.hair_colour(*old), old)

    def test_every_colour_gives_a_byte(self):
        for r in range(0, 256, 15):
            for g in range(0, 256, 15):
                for b in range(0, 256, 15):
                    self.assertTrue(all(0 <= v <= 255 for v in bench.hair_colour(r, g, b)))

    def test_the_build_knows_the_step(self):
        self.assertIn("bench_hair", mod_build.OPTIONAL_STEPS)
        self.assertIn("bench_hair", build_steps.STEP_LABELS)
        self.assertTrue(build_steps.KEPT["bench_hair"].startswith("Your "))


@unittest.skipUnless(RETAIL.is_file(), "needs NFL2K5_RETAIL_XISO")
class DiscTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with bench.officials._outer_image()(RETAIL, writable=False) as archive:
            cls.span = bench._find(archive)[1]

    def test_the_repair_comes_out_as_pinned_and_changes_palettes_only(self):
        self.assertEqual(bench._state(self.span), "retail")
        new, detail = bench.compile_span(self.span)
        self.assertEqual((bench._state(new), len(new)), ("applied", len(self.span)))
        chunk, before = bench.officials._decode(self.span)
        after = bench.officials._decode(new)[1]
        refs = {row["name"]: row for row in bench.officials.tset_refs(before)}
        first = chunk.system_bytes + min(row["palette_offset"] for row in refs.values())
        self.assertEqual(before[:first], after[:first])
        self.assertEqual(before[first + 3::4], after[first + 3::4])
        self.assertGreater(detail["palette_entries"]["sideline_skin_00"], 40)

    def test_no_dark_entry_is_green_or_blue_afterwards(self):
        chunk, after = bench.officials._decode(bench.compile_span(self.span)[0])
        for row in bench.officials.tset_refs(after):
            at = chunk.system_bytes + row["palette_offset"]
            for k in range(at, at + 1024, 4):
                b, g, r = after[k:k + 3]
                if max(r, g, b) < bench.DARK:
                    self.assertLessEqual(max(g, b) - r, 3, (row["name"], (r, g, b)))

    def test_a_file_with_the_repair_is_left_alone_and_foreign_art_is_kept(self):
        new = bench.compile_span(self.span)[0]
        self.assertEqual(bench._state(new), "applied")
        self.assertEqual(bench._state(new[:-1] + bytes([new[-1] ^ 1])), "foreign")


if __name__ == "__main__":
    unittest.main()
