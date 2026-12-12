"""b81 UN1, helper K2 (owner 11/29: the remaining uniform gap list is in scope): drawn marks on kit textures, shipped in
data/nfl2k5_kit_fixes_2026_b81u.json in the drawn-mark form of the b81m rows (the old mark cleared by rule, the new one
as texel runs snapped to the mark colours, the field and a few blend levels, each family named in texel_rows.CLASS_III),
each judged on a v0.9 | new | real 2026 frame sheet from the Design Lab model.

- Cowboys Arctic 07H7/07A7: a white swoosh on the front of the navy sleeve top (it had none), drawn from the project
  swoosh master; the navy swoosh pieces sw1 left on the white torso cap cleared.
- Broncos navy 08H6/08A6: the orange hip wedge into the white pants stripe, as the road 08A0 pants draw it; the grey
  edge lines along the white stripe cleared to the navy.
- Packers Rivalries 10H5/10A5: the chest GB monogram at its real proportions (a tall B through a wide G).
- Cardinals desert 00H7/00A7: the Arizona flag patch on the left sleeve; the old square patch cleared on both sleeves.
- Bills 03H0/03A0: the charging buffalo at the top of the pants stripe, the stripe starting under it.

With the released v0.9 disc on this machine (B81_UNIFORM_DISC) every row compiles to its output pin, holds exactly its
authored art, and the compiled level 0 shows the fix."""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tools/b81_uniforms")]
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf  # noqa: E402

DISC = Path(os.environ.get("B81_UNIFORM_DISC", "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
DOC = ROOT / "data/nfl2k5_kit_fixes_2026_b81u.json"

#: (selector, chunk) -> the defect id this pass adds to the texture's row
ROWS = {
    **{(s, 3): "b81un1k2-DAL-arctic-sleeve-swoosh" for s in ("07H7", "07A7")},
    **{(s, 1): "b81un1k2-DAL-arctic-torso-cap-marks" for s in ("07H7", "07A7")},
    **{(s, 2): "b81un1k2-DEN-navy-pants-hip-wedge" for s in ("08H6", "08A6")},
    **{(s, 1): "b81un1k2-GB-rivalries-chest-monogram" for s in ("10H5", "10A5")},
    **{(s, 3): "b81un1k2-ARI-desert-flag-patch" for s in ("00H7", "00A7")},
    **{(s, 2): "b81un1k2-BUF-pants-hip-buffalo" for s in ("03H0", "03A0")},
}
#: the families whose rows carry drawn runs (each needs its class iii reason)
DRAWN = {"b81un1k2-DAL-arctic-sleeve-swoosh", "b81un1k2-DEN-navy-pants-hip-wedge",
         "b81un1k2-GB-rivalries-chest-monogram", "b81un1k2-ARI-desert-flag-patch", "b81un1k2-BUF-pants-hip-buffalo"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def document():
    return json.loads(DOC.read_text(encoding="utf-8"))


def row_for(doc, selector, chunk):
    found = [r for r in doc["textures"] if r["selector"] == selector and int(r["chunk"]) == chunk]
    return found[0] if len(found) == 1 else None


def hexc(text):
    return np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)], np.int64)


class Document(unittest.TestCase):
    def test_every_row_is_there_once_with_its_defect(self):
        doc = document()
        for (selector, chunk), defect in ROWS.items():
            row = row_for(doc, selector, chunk)
            self.assertIsNotNone(row, (selector, chunk))
            self.assertIn(defect, row["defects"], (selector, chunk))

    def test_drawn_marks_are_runs_over_a_region_cleared_by_rule_with_a_class_iii_reason(self):
        import texel_rows as tr
        doc = document()
        for (selector, chunk), defect in ROWS.items():
            row = row_for(doc, selector, chunk)
            kinds = [op["op"] for op in row["ops"]]
            if defect in DRAWN:
                self.assertIn("runs", kinds, (selector, chunk))
            # the old mark is cleared by rule (the Arctic sleeve: its star was already removed by a fill rule, and the
            # swoosh lands on plain navy)
            self.assertTrue({"clear", "rule"} & set(kinds), (selector, chunk))
            self.assertNotIn("stamp", kinds, (selector, chunk))           # no texture of another kit is read
            for family in row["defects"]:
                if any(op["op"] == "runs" for op in row["ops"]):
                    self.assertIn(family, tr.CLASS_III, (selector, chunk, family))

    def test_no_private_paths_in_the_new_rows(self):
        doc = document()
        for key in ROWS:
            text = json.dumps(row_for(doc, *key))
            for bad in ("/home/", "/media/", "/tmp/"):
                self.assertNotIn(bad, text, key)


@unittest.skipUnless(DISC.is_file(), "the released v0.9 disc")
class RealDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import b81_uniform_pass as up
        cls.doc = document()
        cls.kits = up.read_kits(DISC, sorted({s for s, _ in ROWS}))
        cls.cache = {}

    def compiled(self, selector, chunk):
        key = (selector, chunk)
        if key not in self.cache:
            raw = self.kits[selector]
            c = kf._chunk_for(raw, chunk)
            span = raw[c.offset:c.end_offset]
            row = row_for(self.doc, selector, chunk)
            self.assertEqual(sha(span), row["before_sha256"], key)
            self.assertFalse(row.get("donors"), key)
            new, _ = kf.compile_texture(span, row)
            self.assertEqual(sha(new), row["after_sha256"], key)
            new_rgba = kf.texture_rgba(new).astype(np.int64)
            old_rgba = kf.texture_rgba(span).astype(np.int64)
            # the compiled texture holds exactly the authored art, and nothing else moved
            native, decoded, textures = kf.native_textures(span, "tset")
            palette = kf.read_palette(decoded, native, textures[0])
            art, scope = kf.paint(palette[kf.read_planes(decoded, native, textures[0])[0]].astype(np.uint8), row["ops"])
            changed = (new_rgba[..., :3] != old_rgba[..., :3]).any(-1)
            self.assertFalse((changed & ~scope).any(), key)
            self.assertTrue((new_rgba[..., :3][scope] == art[..., :3][scope]).all(), key)
            self.assertEqual(int(changed.sum()), row["texels"], key)
            self.cache[key] = (new_rgba, old_rgba)
        return self.cache[key]

    def near(self, rgba, colour, tol=3):
        return np.abs(rgba[..., :3] - hexc(colour)).max(-1) <= tol

    def test_every_row_compiles_to_its_pin_and_holds_its_art(self):
        for selector, chunk in ROWS:
            self.compiled(selector, chunk)

    def test_arctic_sleeve_has_a_white_swoosh_and_the_torso_cap_is_clean(self):
        for selector in ("07H7", "07A7"):
            new, old = self.compiled(selector, 3)
            for x0, y0, x1, y1 in ((81, 3, 107, 18), (21, 67, 45, 82)):
                self.assertFalse(self.near(old[y0:y1, x0:x1], "#FFFFFF", 30).any(), selector + ": the bug was there")
                self.assertGreater(int(self.near(new[y0:y1, x0:x1], "#FFFFFF", 0).sum()), 8, selector)
            new, old = self.compiled(selector, 1)
            for x0, y0, x1, y1 in ((56, 13, 67, 19), (257, 12, 269, 19), (283, 17, 296, 38), (485, 17, 497, 37)):
                self.assertTrue((old[y0:y1, x0:x1, :3].max(-1) < 0x80).any(), selector + ": the bug was there")
                self.assertFalse((new[y0:y1, x0:x1, :3].min(-1) < 0xE0).any(), (selector, x0))

    def test_broncos_navy_pants_have_the_orange_hip_wedge_and_a_plain_white_stripe(self):
        for selector in ("08H6", "08A6"):
            new, old = self.compiled(selector, 2)
            for x0 in (130, 357):
                orange_old = int(self.near(old[0:72, x0:x0 + 26], "#FC4C02", 8).sum())
                orange_new = int(self.near(new[0:72, x0:x0 + 26], "#FC4C02", 8).sum())
                self.assertGreater(orange_new, 2 * orange_old, (selector, x0))
                self.assertGreater(int(self.near(new[30:45, x0:x0 + 26], "#FC4C02", 8).sum()), 4, (selector, x0))
            for x in (136, 147, 363, 374):
                self.assertTrue(self.near(old[100:200, x:x + 1], "#8794A3", 8).all(), (selector, x, "the bug was there"))
                self.assertTrue(self.near(new[100:200, x:x + 1], "#0A2343", 0).all(), (selector, x))
            for x in (137, 146, 364, 373):
                self.assertTrue(self.near(new[80:200, x:x + 1], "#FFFFFF", 0).all(), (selector, x))

    def test_rivalries_gb_monogram_is_tall(self):
        for selector in ("10H5", "10A5"):
            new, old = self.compiled(selector, 1)
            def box(rgba):
                gold = self.near(rgba[56:112, 188:228], "#FFB612", 4)
                ys, xs = np.nonzero(gold)
                return xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
            w0, h0 = box(old)
            w1, h1 = box(new)
            self.assertLess(h0 / w0, 1.3, selector + ": the bug was there")
            self.assertGreater(h1 / w1, 1.5, selector)
            self.assertGreaterEqual(h1, 40, selector)

    def test_desert_flag_patch_on_the_left_sleeve_only(self):
        for selector in ("00H7", "00A7"):
            new, old = self.compiled(selector, 3)
            dark = lambda rgba: (rgba[..., :3].max(-1) < 0x40)
            self.assertTrue(dark(old[13:29, 62:81]).any(), selector + ": the bug was there (right sleeve patch)")
            self.assertFalse(dark(new[13:29, 62:81]).any(), selector)
            left = new[79:107, 45:67]
            self.assertGreater(int(self.near(left, "#B5202E", 6).sum()), 40, selector)
            self.assertGreater(int(self.near(left, "#4A1A22", 6).sum()), 60, selector)
            self.assertGreater(int(self.near(left, "#B87333", 6).sum()), 20, selector)

    def test_bills_buffalo_sits_on_top_of_the_stripe(self):
        for selector in ("03H0", "03A0"):
            new, old = self.compiled(selector, 2)
            for x0 in (128, 356):
                top, below = new[0:16, x0:x0 + 28], new[34:60, x0:x0 + 28]
                self.assertTrue(self.near(old[0:16, x0:x0 + 28], "#C8102E", 0).any(), selector + ": the bug was there")
                self.assertFalse(self.near(top, "#C8102E", 40).any(), (selector, x0))   # the stripe starts under it
                self.assertTrue(self.near(below, "#C8102E", 0).any(), (selector, x0))
                mark = new[16:33, x0:x0 + 28]
                self.assertGreater(int(self.near(mark, "#0B3A9E", 30).sum()), 40, (selector, x0))
                self.assertGreater(int(self.near(mark, "#C8102E", 40).sum()), 5, (selector, x0))


if __name__ == "__main__":
    unittest.main()
