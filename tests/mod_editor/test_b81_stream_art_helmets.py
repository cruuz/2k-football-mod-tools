"""Fail-first tests for I33 (SportsCenter & Team Select helmet card cleanup across all 32 teams)."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import numpy as np

from mod_editor.core import nfl2k5_menu_helmet_fixes as hf
from mod_editor.core import nfl2k5_menu_helmet_w2026 as hw
from tools.nfl2k5_playbook_position_recode import OuterImage

PREVIEW_ISO = Path(
    os.environ.get(
        "NFL2K5_PREVIEW_XISO",
        "/media/noah/12TB HDD1/2K5-staging/b81-preview/SOFTDRINK 2K28 beta 81 PREVIEW 9ae8a19c9 (2026-12-02).xiso.iso",
    )
)


class MenuHelmetFixesTests(unittest.TestCase):
    def test_synthetic_hard_edge_and_browns_blotch_fail_first_then_clean(self):
        # Synthetic 256x256 orange helmet with hard 1-bit edge + big black blotch + yellow/black bottom bar
        rgba = np.zeros((256, 256, 4), dtype=np.uint8)
        yy, xx = np.mgrid[0:256, 0:256]
        circle = ((xx - 128) ** 2 + (yy - 110) ** 2) <= 75 ** 2
        rgba[circle] = [215, 72, 22, 255]
        # Inject black blotch inside orange shell
        blotch = ((xx - 150) ** 2 + (yy - 120) ** 2) <= 12 ** 2
        rgba[blotch] = [5, 5, 5, 255]
        # ESPN bottom bar
        rgba[159:176, :] = [0, 0, 0, 255]
        rgba[170:176, :200] = [245, 190, 0, 255]

        # Fail-first: raw card triggers cleanup
        self.assertTrue(hf.needs_cleanup("30", rgba))
        self.assertGreater(hf.count_hard_crown_edges(rgba), 100)
        self.assertGreater(int(hf.browns_blotch_mask(rgba, 159).sum()), 200)

        cleaned = hf.clean_card_rgba("30", rgba)
        # After cleanup: hard edges gone, black blotch completely inpainted orange, bottom bar untouched
        self.assertFalse(hf.needs_cleanup("30", cleaned))
        self.assertLess(hf.count_hard_crown_edges(cleaned), 15)
        self.assertEqual(int(hf.browns_blotch_mask(cleaned, 159).sum()), 0)
        np.testing.assert_array_equal(cleaned[159:], rgba[159:])

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_seahawks_browns_rams_clean_and_idempotent(self):
        with OuterImage(PREVIEW_ISO) as arch:
            for agg in ("logos", "logos128"):
                for code in ("26", "30", "23"):
                    for side in ("h", "a"):
                        member = f"helm_{side}{code}_0"
                        _, before = hw.locate(arch, agg, member)
                        idx0, pal0, _ = hw.read_slot(before)
                        rgba0 = pal0[idx0].astype(np.uint8)
                        self.assertTrue(hf.needs_cleanup(code, rgba0), f"{agg}/{member} should need cleanup before fix")

                        after, changed = hf.clean_slot(code, before)
                        self.assertTrue(changed, f"{agg}/{member} did not change")
                        self.assertEqual(len(after), len(before))

                        idx1, pal1, _ = hw.read_slot(after)
                        rgba1 = pal1[idx1].astype(np.uint8)
                        bar_y = hf.find_bar_y(rgba1)
                        self.assertFalse(hf.needs_cleanup(code, rgba1), f"{agg}/{member} still needs cleanup after fix")
                        if code == "30":
                            self.assertEqual(int(hf.browns_blotch_mask(rgba1, bar_y).sum()), 0)
                        if code == "23":
                            self.assertEqual(int(hf.rams_blotch_mask(rgba1, bar_y).sum()), 0)
                        # Idempotency: second call is a no-op
                        after2, changed2 = hf.clean_slot(code, after)
                        self.assertFalse(changed2, f"{agg}/{member} is not idempotent")
                        self.assertEqual(after2, after)

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_all_32_teams_audit_and_idempotency(self):
        with OuterImage(PREVIEW_ISO) as arch:
            cleaned_codes = []
            for code in hf.TEAM_CODES:
                member = f"helm_h{code}_0"
                _, before = hw.locate(arch, "logos", member)
                after, changed = hf.clean_slot(code, before)
                self.assertEqual(len(after), len(before))
                if changed:
                    cleaned_codes.append(code)
                    _, changed2 = hf.clean_slot(code, after)
                    self.assertFalse(changed2, f"logos/{member} not idempotent")
            # Seahawks (26), Browns (30), and Rams (23) are the three defective cards on preview;
            # the other 29 clubs already have clean alpha and smooth shells and are untouched.
            self.assertEqual(set(cleaned_codes), {"23", "26", "30"})


if __name__ == "__main__":
    unittest.main()
