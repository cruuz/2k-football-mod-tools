"""b81 UN1 (owner 11/29: the remaining uniform gap list is in scope): name-strip and arm-number fixes shipped as
build-time derive operations on the glyph the build holds (names_derived / digit_derived rows, no picture ships).

- Texans Battle Red 37H2/37A2: the name letters were the jersey red on the red jersey (unreadable); now the Texans
  road navy, and the strip's X cell, which held a second Y, carries an X.
- The X cell held a second Y on five more strips (37H0, 21H4, 21A4, 25H2 and the two Battle Red ones): an X of our
  own drawing, at the Y's ink columns and cap rows (the stored advance stays right).
- Browns Alpha Dawg 30H3/30A3: name letters orange (white before).
- Seahawks home 26H0: shoulder numbers in the wolf grey of the chest numbers (dark grey before); 26H4 (the same jersey
  in a combination slot) carries its own digit_png copies of them, recoloured the same way.
- Cardinals black alternate 00H6/00A6: no shoulder or sleeve numbers (the 2026 jersey has none).
- Cardinals 00H0/00A0/00H6/00A6 name letters at the real plate weight; Dolphins 14H0/14A0 name letters with open counters
  and a thin orange outline (names_png pictures, smoothed by the nameplate route).

With the released v0.9 disc on this machine (B81_UNIFORM_DISC) every row compiles to its output pin and the compiled
level 0 shows the fix."""
import hashlib
import os
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_glyph_fixes_2026 as gf  # noqa: E402
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf  # noqa: E402

DISC = Path(os.environ.get("B81_UNIFORM_DISC", "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
X_CELL, Y_CELL = 832, 864
BATTLE_RED, X_ONLY = ("37H2", "37A2"), ("37H0", "21H4", "21A4", "25H2")
ALPHA_DAWG, SEA_HOME, ARI_BLACK = ("30H3", "30A3"), ("26H0",), ("00H6", "00A6")
SEA_COMBO = ("26H4",)                                  # the 26H0 jersey in a combination slot: its own digit_png copies
ARM_CHUNKS = tuple(range(33, 43))
CARDINALS, DOLPHINS = ("00H0", "00A0", "00H6", "00A6"), ("14H0", "14A0")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rows_for(selector, chunk):
    return [r for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) == chunk]


def overlap(a, b):
    """Best intersection over union of two glyph masks within a 6-texel shift."""
    best = 0.0
    for dx in range(-6, 7):
        r = np.roll(b, dx, axis=1)
        union = (a | r).sum()
        best = max(best, (a & r).sum() / union if union else 0.0)
    return best


class Document(unittest.TestCase):
    def test_name_rows_exist_and_are_rules(self):
        for selector in BATTLE_RED + X_ONLY + ALPHA_DAWG:
            found = rows_for(selector, 43)
            self.assertEqual(len(found), 1, selector)
            row = found[0]
            self.assertEqual(row["kind"], "names_derived", selector)
            self.assertNotIn("png", row, selector)

    def test_x_rows_paint_only_the_x_cell(self):
        for selector in BATTLE_RED + X_ONLY:
            ops = rows_for(selector, 43)[0]["derive"]
            paints = [op for op in ops if op["op"] == "paint"]
            self.assertEqual(len(paints), 1, selector)
            for y, x0, values in paints[0]["runs"]:
                self.assertTrue(X_CELL <= x0 and x0 + len(values) // 8 <= X_CELL + 32, selector)
            remap = [op for op in ops if op["op"] == "remap"][0]
            cleared = [c for c, v in enumerate(remap["cols"]) if v < 0]
            self.assertEqual(cleared, list(range(X_CELL, X_CELL + 32)), selector)

    def test_name_pictures_of_the_cardinals_and_dolphins(self):
        for selector in CARDINALS + DOLPHINS:
            kinds = sorted(r["kind"] for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) in (43, 44))
            self.assertEqual(kinds, ["name_widths", "names_png"], selector)
            self.assertTrue(any(d.startswith("b81un1-") for r in rows_for(selector, 43) for d in r["defects"]), selector)

    def test_arm_rows(self):
        for selector in SEA_HOME + ARI_BLACK:
            for chunk in ARM_CHUNKS:
                found = rows_for(selector, chunk)
                self.assertEqual([r["kind"] for r in found], ["digit_derived"], (selector, chunk))


@unittest.skipUnless(DISC.is_file(), "the released v0.9 disc")
class RealDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import b81_uniform_pass as up
        cls.kits = up.read_kits(DISC, sorted(set(BATTLE_RED + X_ONLY + ALPHA_DAWG + SEA_HOME + ARI_BLACK + CARDINALS + DOLPHINS + SEA_COMBO)))

    def compiled(self, selector, chunk):
        raw = self.kits[selector]
        c = kf._chunk_for(raw, chunk)
        span = raw[c.offset:c.end_offset]
        row = rows_for(selector, chunk)[0]
        self.assertEqual(sha(span), row["before_sha256"], (selector, chunk))
        if row["kind"] == "names_png":
            new, _ = gf.compile_names_png(span, (gf.art_folder(gf.digits_b81()) / row["png"]).read_bytes())
        elif row["kind"] == "digit_png":
            new, _ = gf.compile_digit(span, (gf.art_folder(gf.digits_b81()) / row["png"]).read_bytes())
        else:
            compile_ = gf.compile_derived_names if row["kind"] == "names_derived" else gf.compile_derived_digit
            new, _ = compile_(span, row)
        self.assertEqual(sha(new), row["after_sha256"], (selector, chunk))
        level0 = gf.names_level0(new) if row["kind"] in ("names_derived", "names_png") else gf.digit_level0(new)
        return np.asarray(level0), np.asarray(gf.names_level0(span) if chunk == 43 else gf.digit_level0(span))

    def test_x_cell_holds_an_x(self):
        for selector in BATTLE_RED + X_ONLY:
            new, old = self.compiled(selector, 43)
            x, y = new[:, X_CELL:X_CELL + 32, 3] > 127, new[:, Y_CELL:Y_CELL + 32, 3] > 127
            self.assertGreater(overlap(old[:, X_CELL:X_CELL + 32, 3] > 127, y), 0.95, selector + ": the bug was there")
            self.assertLess(overlap(x, y), 0.8, selector)
            outside = np.ones(new.shape[1], bool)
            outside[X_CELL:X_CELL + 32] = False
            self.assertTrue((new[:, outside, 3] == old[:, outside, 3]).all(), selector + ": every other letter keeps its shape")
            if selector in X_ONLY:
                self.assertTrue((new[:, outside] == old[:, outside]).all(), selector)
            ink = np.flatnonzero(x.any(0))
            yink = np.flatnonzero((old[:, Y_CELL:Y_CELL + 32, 3] > 0).any(0))
            self.assertEqual((ink[0], ink[-1]), (yink[0], yink[-1]), selector + ": the stored advance must stay right")

    def test_battle_red_letters_are_navy(self):
        for selector in BATTLE_RED:
            new, _ = self.compiled(selector, 43)
            seen = new[new[..., 3] >= 128][:, :3]
            self.assertTrue((np.abs(seen.astype(int) - (0x1C, 0x24, 0x33)).max(-1) <= 6).all(), selector)

    def test_alpha_dawg_letters_are_orange(self):
        for selector in ALPHA_DAWG:
            new, old = self.compiled(selector, 43)
            seen = new[new[..., 3] >= 128][:, :3]
            self.assertTrue((np.abs(seen.astype(int) - (0xFF, 0x3C, 0x00)).max(-1) <= 6).all(), selector)
            self.assertTrue(((new[..., 3] >= 128) == (old[..., 3] >= 128)).all(), selector + ": shapes untouched")

    def test_seahawks_shoulder_numbers_are_wolf_grey(self):
        for chunk in ARM_CHUNKS:
            new, old = self.compiled("26H0", chunk)
            seen = new[new[..., 3] >= 128][:, :3]
            self.assertTrue((np.abs(seen.astype(int) - (0xA5, 0xAC, 0xAF)).max(-1) <= 6).all(), chunk)
            self.assertTrue(((new[..., 3] >= 128) == (old[..., 3] >= 128)).all(), chunk)

    def test_seahawks_combination_shoulder_numbers_are_wolf_grey(self):
        for selector in SEA_COMBO:
            for chunk in ARM_CHUNKS:
                new, old = self.compiled(selector, chunk)
                seen = new[new[..., 3] >= 128][:, :3]
                self.assertTrue((np.abs(seen.astype(int) - (0xA5, 0xAC, 0xAF)).max(-1) <= 6).all(), (selector, chunk))

    def test_cardinals_black_alternate_has_no_arm_numbers(self):
        for selector in ARI_BLACK:
            for chunk in ARM_CHUNKS:
                new, old = self.compiled(selector, chunk)
                self.assertTrue((old[..., 3] > 0).any(), (selector, chunk))
                self.assertFalse((new[..., 3] > 0).any(), (selector, chunk))

    def test_cardinals_letters_at_the_real_weight(self):
        """UN1 (owner: "Cardinals letters lighter than real"): the I stem covers 0.17 to 0.19 of the 24-row cap (the
        real WINGARD plate 0.175; the 3-texel drawing was 0.125)."""
        for selector in CARDINALS:
            new, _old = self.compiled(selector, 43)
            alpha = new[..., 3].astype(float) / 255
            cell = alpha[:, 352:384]                       # the I cell (atlas offset 32 * 11)
            rows = np.flatnonzero((cell > 0.5).any(1))
            stem = cell[rows[0] + 6:rows[-1] - 5].sum(1).mean()
            self.assertTrue(0.17 * 24 <= stem <= 0.19 * 24, (selector, stem))

    def test_dolphins_letters_have_open_counters_and_an_orange_edge(self):
        for selector in DOLPHINS:
            new, old = self.compiled(selector, 43)
            o = new[:, 32 * 17:32 * 18]                    # the O cell (atlas offset 32 * 17)
            ink = o[..., 3] >= 128
            rows, cols = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
            mid = o[(rows[0] + rows[-1]) // 2, cols[0]:cols[-1] + 1, 3]
            self.assertGreaterEqual(int((mid < 64).sum()), 3, selector + ": the O counter is open")
            orange = (np.abs(new[..., :3].astype(int) - (0xF4, 0x58, 0x1F)).max(-1) <= 24) & (new[..., 3] >= 128)
            self.assertGreater(int(orange.sum()), 500, selector + ": the orange outline")


if __name__ == "__main__":
    unittest.main()
