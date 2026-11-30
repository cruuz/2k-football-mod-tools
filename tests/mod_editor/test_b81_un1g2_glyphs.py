"""b81 UN1 helper G2 (owner 11/29: the remaining uniform gap list is in scope; never worse than v0.9): the name-letter
and digit items of the glyph document, as build-time rules on the glyph the build holds. Each change has a
v0.9 | new | real 2026 frame sheet from a private Design Lab.

- Cardinals black alternate 00H6/00A6: the 6, 8 and 9 stood at rows 3-59 (57 rows) where the set stands at 1-62; the
  desert 00H7/00A7 9's solid rows were 4-57 where its set's are 1-61. Restood by whole rows (a row of the longest run of
  identical rows repeated above and below the middle), before helper G's number-edge recolour.
- Broncos 08H0/08A0/08A5/08A6/08H6 name letters (lighter and narrower than this season's ALLEN and HARVEY II plates):
  the released letters one texel heavier across (the ``widen_letters`` rule: every vertical stroke 3-4 -> 4-5 texels),
  each counter's middle column repeated first (``remap``) so the counters keep their width; widths = released + 1 +
  the repeated columns.
- 49ers 25H0/25A0 (a thin condensed Roman against this season's heavy slab-serif KITTLE plate), Commanders 29H0/29A0 (a
  heavy block sans against the condensed serif McLAURIN plate) and Packers Rivalries 10H5/10A5 (a gold block sans
  against the gold Roman serif SORRELL plate): our own strips (names_png) drawn from URW base35 serif fonts with exact
  coverage edges, cap rows 4-27, widths ink + 1.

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
RESTAND = {"00H6": ((6, 8, 9), (1, 62)), "00A6": ((6, 8, 9), (1, 62)), "00H7": ((9,), (1, 61)), "00A7": ((9,), (1, 61))}
BRONCOS = ("08H0", "08A0", "08A5", "08A6", "08H6")
DEN_DEFECT = "b81un1g2-DEN-names-weight"
GLYPHS = "'-ABCDEFGHIJKLMNOPQRSTUVWXYZc"
COUNTERS = "ABDHNOPQRU"
FONT_STRIPS = {"25H0": ("SF_25H0_names.png", (0xFF, 0xFF, 0xFF)), "25A0": ("SF_25A0_names.png", (0xB0, 0x08, 0x0E)),
               "29H0": ("WAS_29H0_names.png", (0xFF, 0xFF, 0xFF)), "29A0": ("WAS_29A0_names.png", (0x5E, 0x15, 0x19)),
               "10H5": ("GB_10H5_names.png", (0xFF, 0xB6, 0x12)), "10A5": ("GB_10H5_names.png", (0xFF, 0xB6, 0x12))}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rows_for(selector, chunk):
    return [r for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) == chunk]


def cell(rgba, ch):
    x0 = 32 * (GLYPHS.index(ch) + 1)
    return np.asarray(rgba)[:, x0:x0 + 32]


def interior_clear(alpha):
    """Clear texels (alpha < 64) between the first and last solid texel (alpha >= 128) of each row: the counters."""
    n = 0
    for y in range(alpha.shape[0]):
        xs = np.flatnonzero(alpha[y] >= 128)
        if len(xs) >= 2:
            n += int((alpha[y, xs[0] + 1:xs[-1]] < 64).sum())
    return n


def stem(alpha):
    """The I's coverage across, averaged over the middle half of its rows."""
    rows = np.flatnonzero((alpha >= 128).any(1))
    band = slice(rows[0] + 6, rows[-1] - 5)
    return float((alpha[band].astype(float) / 255).sum(1).mean())


class Document(unittest.TestCase):
    def test_restands_are_whole_row_rules_before_the_edge_recolour(self):
        for selector, (digits, _rows) in RESTAND.items():
            for n in digits:
                found = rows_for(selector, 13 + n)
                self.assertEqual(len(found), 1, (selector, n))
                row = found[0]
                self.assertEqual(row["kind"], "digit_derived")
                ops = [op["op"] for op in row["derive"]]
                self.assertEqual(ops, ["remap", "recolour"], (selector, n))
                self.assertEqual(row["derive"][0]["cols"], list(range(64)), "columns kept")
                self.assertTrue(any(d.startswith("b81un1g2-") for d in row["defects"]), (selector, n))
                self.assertTrue(any(d.startswith("b81un1g-") for d in row["defects"]), "helper G's edge stays")

    def test_broncos_letters_are_a_rule_and_widths(self):
        for selector in BRONCOS:
            names, widths = rows_for(selector, 43), rows_for(selector, 44)
            self.assertEqual([r["kind"] for r in names + widths], ["names_derived", "name_widths"], selector)
            self.assertEqual([op["op"] for op in names[0]["derive"]], ["remap", "widen_letters"], selector)
            self.assertEqual(names[0]["derive"][0]["rows"], list(range(32)), "rows kept")
            self.assertEqual(names[0]["derive"][1]["by"], 1)
            self.assertNotIn("png", names[0])
            self.assertEqual(names[0]["defects"], [DEN_DEFECT])
            self.assertEqual(widths[0]["defects"], [DEN_DEFECT])
        cols = [rows_for(s, 43)[0]["derive"][0]["cols"] for s in BRONCOS]
        self.assertTrue(all(c == cols[0] for c in cols), "one column map for the five strips")


class FontStrips(unittest.TestCase):
    def test_our_own_strips_and_widths(self):
        from PIL import Image
        folder = gf.art_folder(gf.digits_b81())
        for selector, (png, colour) in FONT_STRIPS.items():
            names, widths = rows_for(selector, 43), rows_for(selector, 44)
            self.assertEqual([r["kind"] for r in names + widths], ["names_png", "name_widths"], selector)
            self.assertEqual(names[0]["png"], png)
            self.assertEqual(sha((folder / png).read_bytes()), names[0]["png_sha256"], selector)
            self.assertTrue(all(d.startswith("b81un1g2-") for d in names[0]["defects"] + widths[0]["defects"]))
            rgba = np.asarray(Image.open(folder / png).convert("RGBA"))
            alpha = rgba[..., 3]
            self.assertTrue((rgba[..., :3] == colour).all(), selector)             # one colour, under clear texels too
            for i, ch in enumerate(GLYPHS):
                c = cell(rgba, ch)[..., 3]
                ink = np.flatnonzero((c >= 64).any(0))
                self.assertEqual(ink[0], 0, (selector, ch))                           # on its cell's column 0
                self.assertLessEqual(ink[-1] + 1, widths[0]["widths"][i], (selector, ch))
                if ch not in "Q'-c":
                    r = np.flatnonzero((c == 255).any(1))
                    self.assertTrue(4 <= r[0] and r[-1] <= 27, (selector, ch))
            for ch in "ABDOPQR":
                self.assertGreater(interior_clear(cell(rgba, ch)[..., 3]), 0, (selector, ch))


class WidenLetters(unittest.TestCase):
    def strip(self):
        a = np.zeros((32, 1024, 4), np.uint8)
        x0 = 32 * (GLYPHS.index("H") + 1)
        a[4:28, x0:x0 + 3] = (255, 255, 255, 255)            # an H: stems 3, counter 4, bar 3 rows
        a[4:28, x0 + 7:x0 + 10] = (255, 255, 255, 255)
        a[14:17, x0:x0 + 10] = (255, 255, 255, 255)
        a[4:28, x0 + 10, 3] = 96                               # a soft right edge
        a[4:28, x0 + 10, :3] = 255
        return a, x0

    def test_every_vertical_stroke_one_texel_heavier_bars_keep_their_rows(self):
        a, x0 = self.strip()
        out = gf.derive_digit(a, [dict(op="widen_letters", by=1, fill="#FFFFFF", offsets=[32 * (i + 1) for i in range(29)])])
        alpha = out[:, x0:x0 + 32, 3]
        self.assertEqual(int((alpha[8] == 255).sum()), 8)       # two stems of 4
        self.assertEqual(list(alpha[8, :12]), [255] * 4 + [0] * 3 + [255] * 4 + [96])  # the soft edge moves out
        self.assertEqual(int((alpha[:, 1] > 0).sum()), 24)    # the cap: same rows
        self.assertEqual(int((alpha[:, 5] > 0).sum()), 3)     # the bar: 3 rows
        grown = (out[..., 3] > a[..., 3])
        self.assertTrue((out[grown][:, :3] == 255).all())       # grown texels take the letters' colour

    def test_a_glyph_at_the_cell_edge_is_refused(self):
        a, x0 = self.strip()
        a[4:28, x0 + 31, 3] = 255
        with self.assertRaises(ValueError):
            gf.widen_letters(a, dict(by=1, fill="#FFFFFF", offsets=[x0]))


@unittest.skipUnless(DISC.is_file(), "the released v0.9 disc")
class RealDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import b81_uniform_pass as up
        cls.kits = up.read_kits(DISC, sorted(set(RESTAND) | set(BRONCOS) | set(FONT_STRIPS)))
        cls.retail = up.retail_kits_for_nameplates(RETAIL) if RETAIL.is_file() else None
        cls.up = up

    def span(self, selector, chunk):
        raw = self.kits[selector]
        if chunk in (43, 44):
            if self.retail is None:
                self.skipTest("the retail disc (the nameplate pass the names rows are pinned after)")
            raw = self.up.after_nameplate_pass(selector, raw, self.retail)
        c = kf._chunk_for(raw, chunk)
        return raw[c.offset:c.end_offset]

    def test_restood_digits_stand_with_their_set(self):
        for selector, (digits, (top, bottom)) in RESTAND.items():
            for n in digits:
                row = rows_for(selector, 13 + n)[0]
                span = self.span(selector, 13 + n)
                self.assertEqual(sha(span), row["before_sha256"], (selector, n))
                new, _ = gf.compile_derived_digit(span, row)
                self.assertEqual(sha(new), row["after_sha256"], (selector, n))
                old = gf.digit_level0(span)
                got = gf.derive_digit(old, row["derive"])        # the rule's glyph (the digit route may then snap a
                rows = np.flatnonzero((got[..., 3] >= 128).any(1))  # faint edge texel of the last row to clear):
                self.assertEqual((rows[0], rows[-1]), (top, bottom), (selector, n))  # its solid rows as the set's
                orows = np.flatnonzero((old[..., 3] >= 128).any(1))
                self.assertLess(orows[-1] - orows[0], bottom - top, "short before")
                for m in range(10):                              # the rest of the set stands there too
                    c = kf._chunk_for(self.kits[selector], 13 + m)
                    other = gf.digit_level0(self.kits[selector][c.offset:c.end_offset])
                    if m not in digits and m != 4:
                        r = np.flatnonzero((other[..., 3] >= 128).any(1))
                        self.assertEqual((r[0], r[-1]), (top, bottom), (selector, m))
                old_ink = old[..., 3] >= 128                     # whole rows: every row is one of the glyph's own
                for y in range(64):
                    if (got[y, :, 3] > 0).any():
                        self.assertLessEqual(int((old_ink != (got[y, :, 3] >= 128)).sum(1).min()), 2, (selector, n, y))
                self.assertTrue(((got[..., 3] > 0).any(0) == (old[..., 3] > 0).any(0)).all(), "columns kept")

    def test_our_own_strips_compile_to_their_pins(self):
        folder = gf.art_folder(gf.digits_b81())
        for selector, (png, _colour) in FONT_STRIPS.items():
            row, wrow = rows_for(selector, 43)[0], rows_for(selector, 44)[0]
            span, wspan = self.span(selector, 43), self.span(selector, 44)
            self.assertEqual(sha(span), row["before_sha256"], selector)
            self.assertEqual(sha(wspan), wrow["before_sha256"], selector)
            new, _ = gf.compile_names_png(span, (folder / png).read_bytes())
            self.assertEqual(sha(new), row["after_sha256"], selector)
            wnew, _ = gf.compile_name_widths(wspan, wrow["widths"])
            self.assertEqual(sha(wnew), wrow["after_sha256"], selector)
            starts = kf.atlas_glyph_starts(new)
            self.assertTrue(kf.layout_fits(starts, kf.name_metrics(wnew)), selector)

    def test_broncos_letters_heavier_counters_open(self):
        for selector in BRONCOS:
            row, wrow = rows_for(selector, 43)[0], rows_for(selector, 44)[0]
            span, wspan = self.span(selector, 43), self.span(selector, 44)
            self.assertEqual(sha(span), row["before_sha256"], selector)
            self.assertEqual(sha(wspan), wrow["before_sha256"], selector)
            new, _ = gf.compile_derived_names(span, row)
            self.assertEqual(sha(new), row["after_sha256"], selector)
            wnew, _ = gf.compile_name_widths(wspan, wrow["widths"])
            self.assertEqual(sha(wnew), wrow["after_sha256"], selector)
            old, got = gf.names_level0(span), gf.names_level0(new)
            self.assertAlmostEqual(stem(cell(got, "I")[..., 3]), stem(cell(old, "I")[..., 3]) + 1, delta=0.05)
            for ch in COUNTERS:
                before, after = interior_clear(cell(old, ch)[..., 3]), interior_clear(cell(got, ch)[..., 3])
                self.assertGreater(after, 0, (selector, ch))
                self.assertGreaterEqual(after, 0.75 * before, (selector, ch))
            cols = row["derive"][0]["cols"]
            released = gf.name_widths(wspan)
            for i, ch in enumerate(GLYPHS):
                x0 = 32 * (i + 1)
                repeated = sum(1 for k in range(1, 32) if cols[x0 + k] == cols[x0 + k - 1] and cols[x0 + k] >= 0)
                self.assertEqual(wrow["widths"][i], released[i][1] + 1 + repeated, (selector, ch))
                ink = np.flatnonzero((cell(got, ch)[..., 3] > 0).any(0))
                if len(ink):
                    self.assertLessEqual(ink[-1] + 1, wrow["widths"][i], (selector, ch, "the copied width holds the ink"))


if __name__ == "__main__":
    unittest.main()
