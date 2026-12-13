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


class SeahawksLogoTouchUpTests(unittest.TestCase):
    """Noah 12/5: "seahawks helmet, perhaps use my custom software to paint it, the top of the seahawk logo above the eye
    has a stray line". Painted out in the Design Lab; the touch-up writes the painted regions over the exact art."""

    #: one texel of the stray stroke per target (bright before, shell after)
    STRAY = {("logos", "helm_h26_0"): (170, 53), ("logos", "helm_a26_0"): (85, 52), ("logos", "helm_h26_4"): (170, 53),
             ("logos", "helm_a26_4"): (85, 52), ("logos128", "helm_h26_0"): (84, 26), ("logos128", "helm_a26_0"): (42, 26),
             ("logos128", "helm_h26_4"): (84, 26), ("logos128", "helm_a26_4"): (42, 26)}

    def test_the_pictures_are_their_pins(self):
        self.assertEqual(len(hf.SEAHAWKS_TOUCHUPS), 12)
        for row in hf.SEAHAWKS_TOUCHUPS:
            picture = hf.touchup_picture(row)          # raises when the picture is not its pin
            self.assertEqual(picture.shape[2], 4)
            self.assertNotEqual(row["before"], row["after"])

    def test_the_build_runs_the_kit_side_after_the_helmet_cleanup(self):
        from mod_editor.core import build_steps, mod_build
        self.assertIn("kit_fixes_2026_b81s", mod_build.OPTIONAL_STEPS)
        self.assertIn("kit_fixes_2026_b81s", build_steps.STEP_LABELS)
        source = (Path(mod_build.__file__)).read_text(encoding="utf-8")
        self.assertLess(source.index("apply_helmets_b81(target"), source.index("apply_helmet_touchups(target)"))

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_cards_lose_the_stray_line_and_nothing_else(self):
        with OuterImage(PREVIEW_ISO) as arch:
            for (agg, member), (sx, sy) in self.STRAY.items():
                _, raw = hw.locate(arch, agg, member)
                base = hf.clean_slot("26", raw)[0] if member.endswith("_0") else raw
                idx0, pal0, _ = hw.read_slot(base)
                before = pal0[idx0].astype(np.uint8)
                self.assertGreater(before[sy, sx, :3].mean(), 110, f"{agg}/{member}: no stray to remove")
                after_span, records = hf.touch_up_card(agg, member, base)
                self.assertEqual([r["state"] for r in records], ["applied"], f"{agg}/{member}")
                self.assertEqual(len(after_span), len(base))
                idx1, pal1, _ = hw.read_slot(after_span)
                after = pal1[idx1].astype(np.uint8)
                np.testing.assert_array_equal(pal0, pal1)
                self.assertLess(after[sy, sx, :3].mean(), 90, f"{agg}/{member}: stray still there")
                row = next(r for r in hf.SEAHAWKS_TOUCHUPS if r.get("member") == member and r.get("aggregate") == agg)
                h, w = hf.touchup_picture(row).shape[:2]
                x0, y0 = row["box"]
                outside = (before != after).any(axis=2)
                outside[y0:y0 + h, x0:x0 + w] = False
                self.assertEqual(int(outside.sum()), 0, f"{agg}/{member}: texels changed outside the painted box")
                self.assertEqual(int((before != after).any(axis=2).sum()), row["texels"])
                again, records2 = hf.touch_up_card(agg, member, after_span)
                self.assertEqual(again, after_span)
                self.assertEqual([r["state"] for r in records2], ["already_applied"])
                if member.endswith("_0"):
                    self.assertFalse(hf.clean_slot("26", after_span)[1], f"{agg}/{member}: the cleanup moves it again")
                if member.endswith("_0"):              # any other art (here the card before the cleanup) is left alone
                    other, records3 = hf.touch_up_card(agg, member, raw)
                    self.assertEqual(other, raw)
                    self.assertEqual([r["state"] for r in records3], ["other_art"])

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_helmets_lose_the_stray_line_on_both_logos(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        from tools import nfl_txtr as tx

        def planes(span):
            chunk, decoded, textures = kf.native_textures(span, "txtr")
            return kf.read_planes(decoded, chunk, textures[0]), kf.read_palette(decoded, chunk, textures[0])

        with OuterImage(PREVIEW_ISO) as arch:
            entries = {e.name_id: e for e in arch.entries}
            for sel in ("26H0", "26A0", "26H4", "26A4"):
                e = entries[hs.name_id(f"{sel}.IFF")]
                raw = arch.read(e.virtual_offset, e.size)
                chunk = tx.parse_chunks(raw, allow_trailing=True)[12]
                span = raw[chunk.offset:chunk.end_offset]
                rows = [r for r in hf.SEAHAWKS_TOUCHUPS if r["kind"] == "kit" and sel in r["kits"]]
                self.assertEqual(len(rows), 2)
                (p0, pal0) = planes(span)
                new, states = hf.touch_up_kit_span(span, rows)
                self.assertEqual(states, ["applied", "applied"])
                self.assertEqual(len(new), len(span))
                (p1, pal1) = planes(new)
                np.testing.assert_array_equal(pal0, pal1)
                l0, l1 = pal0[p0[0]], pal1[p1[0]]
                for x, y in ((92, 159), (92, 96)):           # the stroke on the right-side and the left-side logo
                    self.assertGreater(l0[y, x, :3].mean(), 150, f"{sel} ({x},{y})")
                    self.assertLess(l1[y, x, :3].mean(), 60, f"{sel} ({x},{y})")
                moved = (l0 != l1).any(axis=2)
                inside = np.zeros_like(moved)
                for row in rows:
                    h, w = hf.touchup_picture(row).shape[:2]
                    x0, y0 = row["box"]
                    inside[y0:y0 + h, x0:x0 + w] = True
                self.assertEqual(int((moved & ~inside).sum()), 0, f"{sel}: level 0 changed outside the painted boxes")
                self.assertEqual(int(moved.sum()), sum(r["texels"] for r in rows))
                for level in range(1, len(p0)):
                    step = 1 << level
                    foot = inside.reshape(p0[level].shape[0], step, p0[level].shape[1], step).any(axis=(1, 3))
                    self.assertEqual(int(((p0[level] != p1[level]) & ~foot).sum()), 0, f"{sel} mip {level}")
                again, states2 = hf.touch_up_kit_span(new, rows)
                self.assertEqual(again, new)
                self.assertEqual(states2, ["already", "already"])



class ReceiptsClaimOnlyWrittenWork(unittest.TestCase):
    """CI fixer 12/10 (test_b77_q1_qb_throw_power on every OS): the Seahawks touch-up, the menu card cleanup and the
    Falcons/Ravens uniform fixes returned state "applied" whenever pack 0 opened, so a disc without those kits (or with
    a user's own art) got a build step saying the touch-up was applied while nothing was written. Failing first at
    d916e8a11: all three read "applied" with written 0 on a disc that carries none of their art."""

    @classmethod
    def setUpClass(cls):
        import sys
        import tempfile
        root = Path(__file__).resolve().parents[2]
        sys.path[:0] = [str(root / "tests"), str(root / "tests/mod_editor")]
        from test_mod_build_performance import synthetic_disc
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.disc = Path(cls.temp.name) / "no-kits.iso"
        synthetic_disc(cls.disc)            # default.xbe, a pack 0 archive table with no entries, no kits

    def test_nothing_written_is_never_called_applied(self):
        from mod_editor.core import nfl2k5_menu_helmet_fixes as fixes, nfl2k5_uniform_fixes_b81s as b81s
        before = self.disc.read_bytes()
        touch = fixes.apply_helmet_touchups(self.disc)
        self.assertEqual((touch["state"], touch["written"]), ("absent", 0))
        self.assertTrue(touch["kits"] and all(k["state"] == "absent" for k in touch["kits"]))
        cards = fixes.apply_to_image(self.disc)
        self.assertEqual((cards["state"], cards["written"]), ("unchanged", 0))
        uniforms = b81s.apply_to_image(self.disc)
        self.assertNotEqual(uniforms["state"], "applied")
        self.assertEqual(uniforms["written"], 0)
        self.assertEqual(self.disc.read_bytes(), before)

if __name__ == "__main__":
    unittest.main()
