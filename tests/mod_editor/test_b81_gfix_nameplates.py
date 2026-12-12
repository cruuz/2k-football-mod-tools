"""b81 gfix (owner 11/30: fix uniform name strips where G reads as 6): the 6 affected team nameplate families
(18 kit selectors) have an open G glyph that reads as G rather than 6 at both stored mip levels 0 and 1.

Affected families:
- ARI (00H0, 00A0, 00H6, 00A6): ARI_00H0_names.png, ARI_00A0_names.png (crossbar pulled back to open 3-col channel)
- ATL (01A9, 01H9): ATL_01A9_names.png (widened 2 texels with 3-col open channel and 5-row crossbar)
- DEN (08H0, 08A0, 08A5, 08A6, 08H6): names_derived (remap repeats clear col 4 twice instead of crossbar col 5)
- MIA (14H0, 14A0, 14H10, 14A10): MIA_14H0_names.png, MIA_14A0_names.png, MIA_14H10_names.png (widened 2 texels, 5-row crossbar)
- NYG (18A7, 18H7): NYG_18A7_names.png (widened 1 texel with 3-col open channel)
- TB  (27A0): TB_27A0_names.png (widened 1 texel with 3-col open channel)
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_glyph_fixes_2026 as gf  # noqa: E402
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf  # noqa: E402

DISC = Path(os.environ.get("B81_UNIFORM_DISC", "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
GL = "'-ABCDEFGHIJKLMNOPQRSTUVWXYZc"
G_IDX = GL.index("G")
GX = 32 * (G_IDX + 1)
DEFECT = "b81-gfix-G-reads-as-6"

PNG_SELECTORS = (
    "00A0", "00A6", "00H0", "00H6",
    "01A9", "01H9",
    "14A0", "14A10", "14H0", "14H10",
    "18A7", "18H7",
    "27A0",
)
DEN_SELECTORS = ("08A0", "08A5", "08A6", "08H0", "08H6")
ALL_SELECTORS = tuple(sorted(PNG_SELECTORS + DEN_SELECTORS))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows_for(selector: str, chunk: int):
    return [r for r in gf.digits_b81()["textures"] if r["selector"] == selector and int(r["chunk"]) == chunk]


def enclosed_holes(mask: np.ndarray, min_size: int = 2) -> list[int]:
    m = np.pad(mask, 1)
    lab, n = ndimage.label(~m)
    outside = lab[0, 0]
    return sorted(int((lab == i).sum()) for i in range(1, n + 1) if i != outside and (lab == i).sum() >= min_size)


def jersey_bg(up, raw: bytes) -> list[int]:
    c = kf._chunk_for(raw, 1)
    img, _t = up.level0(raw[c.offset:c.end_offset], "tset")
    px = img[..., :3].reshape(-1, 3)
    q = (px // 8).astype(np.int64)
    key = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    vals, counts = np.unique(key, return_counts=True)
    top = vals[np.argmax(counts)]
    return [int(v) for v in np.median(px[key == top], axis=0)]


def span_levels(span: bytes):
    chunk, decoded, _info, t = gf._one_txtr(span)
    at = chunk.system_bytes + t.palette_offset
    pal = np.frombuffer(decoded[at:at + 1024], np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]]
    st = chunk.system_bytes + t.pixel_offset
    l0 = pal[np.frombuffer(decoded[st:st + 1024 * 32], np.uint8)].reshape(32, 1024, 4)
    st += 1024 * 32
    l1 = pal[np.frombuffer(decoded[st:st + 512 * 16], np.uint8)].reshape(16, 512, 4)
    return l0, l1


class Document(unittest.TestCase):
    def test_all_fixed_rows_carry_gfix_defect(self):
        for sel in ALL_SELECTORS:
            for chunk in (43, 44):
                found = rows_for(sel, chunk)
                self.assertEqual(len(found), 1, (sel, chunk))
                self.assertIn(DEFECT, found[0]["defects"], (sel, chunk))

    def test_png_g_cells_have_no_enclosed_counter(self):
        doc = gf.digits_b81()
        folder = gf.art_folder(doc)
        seen = set()
        for sel in PNG_SELECTORS:
            row43 = rows_for(sel, 43)[0]
            row44 = rows_for(sel, 44)[0]
            png = row43["png"]
            if png in seen:
                continue
            seen.add(png)
            payload = (folder / png).read_bytes()
            self.assertEqual(sha(payload), row43["png_sha256"], png)
            rgba = gf.names_png_rgba(payload)
            g = rgba[:, GX:GX + 32, 3]
            self.assertEqual(enclosed_holes(g >= 128, min_size=2), [], f"{png}: G closed at alpha>=128")
            self.assertEqual(enclosed_holes(g >= 64, min_size=2), [], f"{png}: G closed at alpha>=64")
            ink = np.flatnonzero((g > 0).any(0))
            self.assertEqual(int(ink[0]), 0, f"{png}: G must start at col 0")
            self.assertLessEqual(int(ink[-1]) + 1, row44["widths"][G_IDX], f"{png}: G exceeds stored width")

    def test_den_remap_repeats_clear_aperture_column(self):
        for sel in DEN_SELECTORS:
            row43 = rows_for(sel, 43)[0]
            gcols = [c - GX for c in row43["derive"][0]["cols"][GX:GX + 32]]
            self.assertEqual(gcols[:7], [0, 1, 2, 3, 4, 4, 4], sel)


@unittest.skipUnless(DISC.is_file(), "the released v0.9 disc")
class RealDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import b81_uniform_pass as up
        cls.up = up
        cls.v09 = up.read_kits(DISC, list(ALL_SELECTORS))
        cls.retail = up.retail_kits_for_nameplates(RETAIL) if RETAIL.is_file() else None

    def test_all_18_selectors_compile_and_have_open_g_at_l0_and_l1(self):
        if self.retail is None:
            self.skipTest("the retail disc (nameplate pass)")
        doc = gf.digits_b81()
        folder = gf.art_folder(doc)
        for sel in ALL_SELECTORS:
            raw = self.up.after_nameplate_pass(sel, self.v09[sel], self.retail)
            bg = jersey_bg(self.up, self.v09[sel])
            c43, c44 = kf._chunk_for(raw, 43), kf._chunk_for(raw, 44)
            span43, span44 = raw[c43.offset:c43.end_offset], raw[c44.offset:c44.end_offset]
            row43, row44 = rows_for(sel, 43)[0], rows_for(sel, 44)[0]
            self.assertEqual(sha(span43), row43["before_sha256"], (sel, 43))
            self.assertEqual(sha(span44), row44["before_sha256"], (sel, 44))
            if row43["kind"] == "names_png":
                new43, _ = gf.compile_names_png(span43, (folder / row43["png"]).read_bytes())
            else:
                new43, _ = gf.compile_derived_names(span43, row43)
            new44, _ = gf.compile_name_widths(span44, row44["widths"])
            self.assertEqual(sha(new43), row43["after_sha256"], (sel, 43))
            self.assertEqual(sha(new44), row44["after_sha256"], (sel, 44))
            self.assertTrue(kf.layout_fits(kf.atlas_glyph_starts(new43), kf.name_metrics(new44)), sel)

            l0, l1 = span_levels(new43)
            gw = row44["widths"][G_IDX]
            for nm, a, sc in (("L0", l0, 1), ("L1", l1, 2)):
                c = a.astype(float)
                rgb = c[..., :3] * (c[..., 3:] / 255.0) + np.asarray(bg, float) * (1 - c[..., 3:] / 255.0)
                dist = np.sqrt(((rgb - np.asarray(bg, float)) ** 2).sum(-1))
                ref = float(np.percentile(dist[c[..., 3] > 0], 90))
                cut = a[:, GX // sc: -(-(GX + gw) // sc)].astype(float)
                crgb = cut[..., :3] * (cut[..., 3:] / 255.0) + np.asarray(bg, float) * (1 - cut[..., 3:] / 255.0)
                cdist = np.sqrt(((crgb - np.asarray(bg, float)) ** 2).sum(-1))
                self.assertEqual(enclosed_holes(cdist >= 0.5 * ref, 2 if sc == 1 else 1), [],
                                 f"{sel} {nm}: G still has a closed 6-form counter on jersey")
                if sc == 1:
                    self.assertEqual(enclosed_holes(cdist >= 0.3 * ref, 2), [],
                                     f"{sel} {nm} soft: G still has a closed 6-form counter on jersey")


if __name__ == "__main__":
    unittest.main()
