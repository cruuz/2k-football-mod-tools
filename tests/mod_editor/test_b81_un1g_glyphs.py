"""b81 UN1 helper G (owner 11/29: the remaining uniform gap list is in scope): digit, name-strip and helmet-numeral fixes
of the glyph document, shipped as build-time rules on the glyph the build holds (digit_derived / names_derived rows), or
as a project picture where the letters are redrawn (names_png). Each change has a v0.9 | new | real 2026 frame sheet.

- Cardinals black alternate 00H6/00A6: the jersey numbers' outline white -> the Cardinals silver (real: red numbers
  with a thin silver outline, 10/11 vs DET).
- Cowboys Arctic 07H7/07A7: name letters royal -> the navy of the digits (real FERGUSON, 10/26 at PHI).
- Cardinals desert 00H7/00A7: the jersey numbers' outline dark orange-brown -> a lighter copper (9/20 vs SEA).
- Colts Anvil Strike 11H3: the 1's stem carries the white outline the other digits have (it was a semi-clear blue).
- Panthers blue alternate 04H2/04A2: helmet numerals a dark blue on the black shell (black before; 9/13 vs CHI).
- Dolphins 14H10/14A10: the condensed name letters with open counters of 14H0/14A0, in this kit's orange.
- Bills Nickel City 03H8/03A8 1 5 7, Cowboys Arctic 07H7/07A7 1 7, Jaguars Bold City 12H6/12A6 0 5 7: restood to
  rows 1-62 like the rest of the set (whole rows repeated, no resampling).

With the released v0.9 disc on this machine (B81_UNIFORM_DISC) every row compiles to its output pin."""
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
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
JERSEY, HELMET = tuple(range(13, 23)), tuple(range(23, 33))
ARI_BLACK, ARI_SILVER = ("00H6", "00A6"), (0xA9, 0xAE, 0xB3)
DAL_ARCTIC, DAL_NAVY = ("07H7", "07A7"), (0x00, 0x22, 0x44)
ARI_DESERT, DESERT_COPPER = ("00H7", "00A7"), (0xE0, 0x7A, 0x5F)
IND_ANVIL = ("11H3",)
CAR_BLUE, PANTHERS_BLUE = ("04H2", "04A2"), (0x1B, 0x44, 0x68)
MIA_ALT, MIA_ORANGE = ("14H10", "14A10"), (0xFC, 0x4C, 0x02)
RESTAND = {"03H8": (1, 5, 7), "03A8": (1, 5, 7), "07H7": (1, 7), "07A7": (1, 7), "12H6": (0, 5, 7), "12A6": (0, 5, 7)}
#: UN1 helper G2 restood these short digits (whole rows) before the edge recolour: their shapes are tested in
#: test_b81_un1g2_glyphs.py, so the "shape untouched" check here leaves them out
G2_RESTOOD = {(s, 13 + n) for s in ("00H6", "00A6") for n in (6, 8, 9)} | {(s, 22) for s in ("00H7", "00A7")}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rows_for(selector, chunk):
    return [r for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) == chunk]


def near(pixels, colour, tol=6):
    return (np.abs(pixels[..., :3].astype(int) - colour).max(-1) <= tol)


def same_shape(new, old, share=0.03):
    """The digit route (palette fit to the stored span) may snap soft edge texels; the ink (alpha >= 128) stays the
    glyph's own but for at most ``share`` of it."""
    ink = old[..., 3] >= 128
    return int(((new[..., 3] >= 128) != ink).sum()) <= share * int(ink.sum())


class Document(unittest.TestCase):
    def test_rule_rows_exist(self):
        wanted = [(s, c) for s in ARI_BLACK + ARI_DESERT for c in JERSEY] + [(s, c) for s in CAR_BLUE for c in HELMET]
        wanted += [(s, 43) for s in DAL_ARCTIC] + [("11H3", 14)]
        wanted += [(s, 13 + n) for s, digits in RESTAND.items() for n in digits]
        for selector, chunk in wanted:
            found = rows_for(selector, chunk)
            self.assertEqual(len(found), 1, (selector, chunk))
            self.assertIn(found[0]["kind"], ("digit_derived", "names_derived"), (selector, chunk))
            self.assertNotIn("png", found[0], (selector, chunk))
            self.assertTrue(any(d.startswith("b81un1g-") for d in found[0]["defects"]), (selector, chunk))

    def test_restands_and_recolours_are_rules(self):
        for selector, digits in RESTAND.items():
            for n in digits:
                ops = [op["op"] for op in rows_for(selector, 13 + n)[0]["derive"]]
                self.assertEqual(ops[0], "remap", (selector, n))
                self.assertNotIn("paint", ops, (selector, n))
        for selector in ARI_BLACK + ARI_DESERT + CAR_BLUE + DAL_ARCTIC:
            for row in [r for r in gf.digits_b81()["textures"] if r["selector"] == selector and "b81un1g-" in str(r["defects"])]:
                self.assertNotIn("paint", [op["op"] for op in row["derive"]], selector)

    def test_dolphins_alternate_name_pictures(self):
        for selector in MIA_ALT:
            kinds = sorted(r["kind"] for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) in (43, 44))
            self.assertEqual(kinds, ["name_widths", "names_png"], selector)


@unittest.skipUnless(DISC.is_file(), "the released v0.9 disc")
class RealDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import b81_uniform_pass as up
        sels = sorted(set(ARI_BLACK + DAL_ARCTIC + ARI_DESERT + IND_ANVIL + CAR_BLUE + MIA_ALT + tuple(RESTAND)))
        cls.kits = up.read_kits(DISC, sels)

    def compiled(self, selector, chunk):
        raw = self.kits[selector]
        c = kf._chunk_for(raw, chunk)
        span = raw[c.offset:c.end_offset]
        found = rows_for(selector, chunk)
        self.assertEqual(len(found), 1, (selector, chunk))
        row = found[0]
        self.assertEqual(sha(span), row["before_sha256"], (selector, chunk))
        if row["kind"] == "names_png":
            new, _ = gf.compile_names_png(span, (gf.art_folder(gf.digits_b81()) / row["png"]).read_bytes())
        elif row["kind"] == "name_widths":
            new, _ = gf.compile_name_widths(span, row["widths"])
            self.assertEqual(sha(new), row["after_sha256"], (selector, chunk))
            return None, None
        else:
            compile_ = gf.compile_derived_names if row["kind"] == "names_derived" else gf.compile_derived_digit
            new, _ = compile_(span, row)
        self.assertEqual(sha(new), row["after_sha256"], (selector, chunk))
        level0 = gf.names_level0 if chunk == 43 else gf.digit_level0
        return np.asarray(level0(new)), np.asarray(level0(span))

    def test_cardinals_black_numbers_have_a_silver_outline(self):
        for selector in ARI_BLACK:
            for chunk in JERSEY:
                new, old = self.compiled(selector, chunk)
                seen = new[..., 3] > 0
                self.assertTrue(near(old[old[..., 3] > 0], (0xF2, 0xF2, 0xF2), 0).any(), "the white edge was there")
                self.assertFalse(near(new[seen], (0xF2, 0xF2, 0xF2), 0).any(), (selector, chunk))
                self.assertTrue(near(new[seen], ARI_SILVER, 0).any(), (selector, chunk))
                self.assertTrue((selector, chunk) in G2_RESTOOD or same_shape(new, old), (selector, chunk))

    def test_arctic_letters_are_navy(self):
        for selector in DAL_ARCTIC:
            new, old = self.compiled(selector, 43)
            self.assertTrue(near(old[old[..., 3] >= 128], (0x00, 0x35, 0x94), 0).all(), "royal before")
            self.assertTrue(near(new[new[..., 3] >= 128], DAL_NAVY, 0).all(), selector)
            self.assertTrue((new[..., 3] == old[..., 3]).all(), selector + ": shapes untouched")

    def test_desert_numbers_have_the_lighter_copper_edge(self):
        for selector in ARI_DESERT:
            for chunk in JERSEY:
                new, old = self.compiled(selector, chunk)
                seen = new[..., 3] > 0
                self.assertFalse(near(new[seen], (0xB8, 0x73, 0x33), 0).any(), (selector, chunk))
                self.assertTrue(near(new[seen], DESERT_COPPER, 0).any(), (selector, chunk))
                self.assertTrue((selector, chunk) in G2_RESTOOD or same_shape(new, old), (selector, chunk))

    def test_anvil_one_carries_the_white_outline(self):
        new, old = self.compiled("11H3", 14)
        blue = near(new, (0x16, 0x50, 0xC8), 0) & (new[..., 3] == 255)
        for y in (25, 35, 45):
            cols = np.flatnonzero(blue[y])
            for x in (cols[0] - 1, cols[-1] + 1):
                self.assertEqual(tuple(int(v) for v in new[y, x]), (255, 255, 255, 255), (y, x))
                self.assertLess(int(old[y, x, 3]), 255, "the edge was semi-clear blue")
        self.assertTrue(((new[..., 3] > 0) == (old[..., 3] > 0)).all(), "the silhouette is kept")

    def test_panthers_alternate_helmet_numerals_are_blue(self):
        for selector in CAR_BLUE:
            for chunk in HELMET:
                new, old = self.compiled(selector, chunk)
                ink = new[..., 3] >= 128
                self.assertTrue(near(old[old[..., 3] >= 128], (0, 0, 0), 48).mean() > 0.8, "black before")
                self.assertTrue(near(new[ink], PANTHERS_BLUE, 0).all(), (selector, chunk))
                self.assertTrue(same_shape(new, old), (selector, chunk))

    def test_dolphins_alternate_letters_have_open_counters(self):
        for selector in MIA_ALT:
            new, old = self.compiled(selector, 43)
            self.compiled(selector, 44)
            o = new[:, 32 * 17:32 * 18]
            ink = o[..., 3] >= 128
            rows, cols = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
            mid = o[(rows[0] + rows[-1]) // 2, cols[0]:cols[-1] + 1, 3]
            self.assertGreaterEqual(int((mid < 64).sum()), 3, selector + ": the O counter is open")
            old_o = old[:, 32 * 17:32 * 18, 3]
            old_mid = old_o[(rows[0] + rows[-1]) // 2]
            self.assertLess(int((old_mid[old_mid.nonzero()[0][0]:old_mid.nonzero()[0][-1]] < 64).sum()), 3, "closed before")
            self.assertTrue(near(new[new[..., 3] >= 128], MIA_ORANGE, 0).all(), selector)

    def test_restood_digits_stand_rows_1_to_62(self):
        for selector, digits in RESTAND.items():
            for n in digits:
                new, old = self.compiled(selector, 13 + n)
                rows = np.flatnonzero((new[..., 3] > 0).any(1))
                self.assertEqual((rows[0], rows[-1]), (1, 62), (selector, n))
                orows = np.flatnonzero((old[..., 3] > 0).any(1))
                self.assertLess(orows[-1] - orows[0], 61, "short before")
                self.assertTrue(((new[..., 3] > 0).any(0) == (old[..., 3] > 0).any(0)).all(), "columns kept")
                # whole rows only: every row of the new digit is a row of the old one (or clear); the digit route may
                # snap a soft texel, so the rows are compared by their ink (alpha >= 128), two texels' grace
                old_ink = old[..., 3] >= 128
                for y in range(new.shape[0]):
                    if (new[y, :, 3] > 0).any():
                        nearest = int((old_ink != (new[y, :, 3] >= 128)).sum(1).min())
                        self.assertLessEqual(nearest, 2, (selector, n, y))


if __name__ == "__main__":
    unittest.main()
