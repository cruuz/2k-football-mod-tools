"""b81 UN1, helper K (owner 11/29: the remaining uniform gap list is in scope): kit colour and line fixes shipped as
build-time rules in data/nfl2k5_kit_fixes_2026_b81u.json (recolour / clear rules on the texture the build holds; no
texel picture ships), each judged on a v0.9 | new | real 2026 frame sheet from the Design Lab model.

- Cardinals black alternate 00H6/00A6: the sleeve band near-white -> the road kit's band silver.
- Bills Nickel City 03H8/03A8: the grey of jersey, sleeve and pants lighter and neutral (it was cool and dark).
- Colts Anvil 11H3/11A3: the pants the jersey charcoal (they were a lighter green-grey).
- Titans Music City 28H7/28A7: the shoulder-cap swooshes white (they were light blue).
- Broncos Summit White 08A5: the swoosh on the orange shoulder panel navy (it was white).
- Broncos road 08A0 and Falcons road 01A0: the waistband belt-loop outlines dark (they were light blue-grey / cyan).
- Bengals orange alternate 06H6/06A6: the stray dark specks on the orange sleeve cleared.
- Colts 11H0/11A0: the pants stripes blue 7 / white 7 / blue 7 (they were 8 / 5 / 8).
- Packers Rivalries 10H5/10A5: the shoulder-cap swooshes gold (they were cream) and the sleeve band edges clean.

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
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf  # noqa: E402

DISC = Path(os.environ.get("B81_UNIFORM_DISC", "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
DOC = ROOT / "data/nfl2k5_kit_fixes_2026_b81u.json"

#: (selector, chunk) -> the defect id this pass adds to the texture's row
ROWS = {
    **{(s, 3): "b81un1k-ARI-black-sleeve-band-silver" for s in ("00H6", "00A6")},
    **{(s, c): "b81un1k-BUF-nickel-grey-neutral" for s in ("03H8", "03A8") for c in (1, 2, 3)},
    **{(s, 2): "b81un1k-IND-anvil-pants-charcoal" for s in ("11H3", "11A3")},
    **{(s, 1): "b81un1k-TEN-music-city-swoosh-white" for s in ("28H7", "28A7")},
    ("08A5", 3): "b81un1k-DEN-08A5-sleeve-swoosh-navy",
    **{(s, 2): "b81un1k-belt-loop-outline-dark" for s in ("08A0", "01A0")},
    **{(s, 3): "b81un1k-CIN-orange-sleeve-specks" for s in ("06H6", "06A6")},
    **{(s, 2): "b81un1k-IND-pants-stripes-7-7-7" for s in ("11H0", "11A0")},
    **{(s, 1): "b81un1k-GB-rivalries-swoosh-gold" for s in ("10H5", "10A5")},
    **{(s, 3): "b81un1k-GB-rivalries-sleeve-band-clean" for s in ("10H5", "10A5")},
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def document():
    import json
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

    def test_the_new_ops_are_rules_not_texels(self):
        """This pass adds no drawn texels: every op after the texture's earlier fixes is a recolour rule or a clear."""
        doc = document()
        for (selector, chunk), defect in ROWS.items():
            row = row_for(doc, selector, chunk)
            ours = [op for op in row["ops"] if op["op"] not in ("want",)]
            kinds = {(op["op"], op.get("module")) for op in ours}
            self.assertTrue(kinds & {("rule", "recolour"), ("clear", None)}, (selector, chunk))
            runs = [op for op in row["ops"] if op["op"] == "runs"]
            if not any(d.startswith(("b81u-", "b81m-", "b81un1-")) for d in row["defects"]):
                self.assertEqual(runs, [], (selector, chunk))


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
            new, _ = kf.compile_texture(span, row)
            self.assertEqual(sha(new), row["after_sha256"], key)
            self.cache[key] = (kf.texture_rgba(new).astype(np.int64), kf.texture_rgba(span).astype(np.int64))
        return self.cache[key]

    def near(self, rgba, colour, tol=3):
        return np.abs(rgba[..., :3] - hexc(colour)).max(-1) <= tol

    def test_every_row_compiles_to_its_pin(self):
        for selector, chunk in ROWS:
            self.compiled(selector, chunk)

    def test_cardinals_black_sleeve_band_is_silver(self):
        for selector in ("00H6", "00A6"):
            new, old = self.compiled(selector, 3)
            for y0 in (21, 85):
                band = new[y0:y0 + 9, 0:40]
                self.assertTrue(self.near(old[y0:y0 + 9, 0:40], "#E6E7E8").mean() > 0.9, selector + ": the bug was there")
                self.assertTrue(self.near(band, "#A9AEB3").mean() > 0.9, selector)
            self.assertTrue(self.near(new[2:17], "#E6E7E8").any(), selector + ": the swoosh keeps its colour")

    def test_nickel_city_grey_is_lighter_and_neutral(self):
        for selector in ("03H8", "03A8"):
            for chunk in (1, 2, 3):
                new, old = self.compiled(selector, chunk)
                colours, counts = np.unique(new[..., :3].reshape(-1, 3), axis=0, return_counts=True)
                base = colours[np.argmax(counts)] if chunk != 2 else None
                if base is not None:
                    self.assertEqual(tuple(int(v) for v in base), (0xA7, 0xA3, 0xA7), (selector, chunk))
                grey = self.near(new, "#A7A3A7", 6)
                self.assertGreater(grey.mean(), 0.3, (selector, chunk))
                self.assertFalse(self.near(new, "#8D9096", 0).any(), (selector, chunk))

    def test_anvil_pants_are_the_jersey_charcoal(self):
        for selector in ("11H3", "11A3"):
            new, old = self.compiled(selector, 2)
            self.assertGreater(self.near(old, "#47484C", 0).mean(), 0.3, selector + ": the bug was there")
            self.assertFalse(self.near(new, "#47484C", 0).any(), selector)
            self.assertGreater(self.near(new, "#3A3D40", 0).mean(), 0.6, selector)

    def test_music_city_swooshes_are_white(self):
        for selector in ("28H7", "28A7"):
            new, old = self.compiled(selector, 1)
            self.assertGreater(int(self.near(old, "#4495D2", 0).sum()), 50, selector + ": the bug was there")
            self.assertFalse(self.near(new, "#4495D2", 20).any(), selector)
            self.assertGreater(int(self.near(new[10:40, 50:75], "#FFFFFF", 0).sum()), 10, selector)

    def test_summit_white_shoulder_swoosh_is_navy(self):
        new, old = self.compiled("08A5", 3)
        for x0, y0, x1, y1 in ((60, 1, 81, 13), (46, 66, 67, 78)):
            self.assertGreater(int(self.near(old[y0:y1, x0:x1], "#FFFFFF", 8).sum()), 10, "the bug was there")
            self.assertFalse(self.near(new[y0:y1, x0:x1], "#FFFFFF", 40).any())
            self.assertGreater(int(self.near(new[y0:y1, x0:x1], "#0A2343", 8).sum()), 10)

    def test_belt_loop_outlines_are_dark(self):
        for selector, limit in (("08A0", 0x60), ("01A0", 0x60)):
            new, old = self.compiled(selector, 2)
            boxes = ((14, 131), (153, 358), (380, 498))
            self.assertGreater(sum(int((old[0:17, x0:x1, :3].max(-1) > 0x80).sum()) for x0, x1 in boxes), 100,
                               selector + ": the bug was there")
            for x0, x1 in boxes:
                light = new[0:17, x0:x1, :3].max(-1) > limit
                fill = self.near(new[0:17, x0:x1], "#002E66", 16)
                self.assertFalse((light & ~fill).any(), (selector, x0))

    def test_bengals_orange_sleeve_has_no_specks(self):
        for selector in ("06H6", "06A6"):
            new, old = self.compiled(selector, 3)
            for x0, y0, x1, y1 in ((0, 34, 128, 66), (0, 98, 128, 128)):
                self.assertTrue((old[y0:y1, x0:x1, :3].max(-1) < 0x40).any(), selector + ": the bug was there")
                self.assertFalse((new[y0:y1, x0:x1, :3].max(-1) < 0x40).any(), selector)

    def test_colts_pants_stripes_are_seven_seven_seven(self):
        for selector in ("11H0", "11A0"):
            new, old = self.compiled(selector, 2)
            for y in (40, 100, 180):
                for x0 in (132, 359):
                    seg = new[y, x0:x0 + 21, :3]
                    blue = self.near(seg[None], "#0C3A9C", 0)[0]
                    self.assertEqual(blue.tolist(), [True] * 7 + [False] * 7 + [True] * 7, (selector, y, x0))

    def test_packers_rivalries_swoosh_gold_and_clean_band(self):
        for selector in ("10H5", "10A5"):
            new, old = self.compiled(selector, 1)
            self.assertGreater(int(self.near(old[13:20, 60:69], "#E8E2D1", 6).sum()), 10, selector + ": the bug was there")
            self.assertFalse(self.near(new[13:20, 60:69], "#E8E2D1", 30).any(), selector)
            self.assertGreater(int(self.near(new[13:20, 60:69], "#FFB612", 6).sum()), 5, selector)
            new, old = self.compiled(selector, 3)
            for dy in (0, 64):
                for y in range(16 + dy, 38 + dy):
                    self.assertEqual(len(np.unique(new[y, :, :3], axis=0)), 1, (selector, y))
                self.assertGreater(len(np.unique(old[22 + dy, :, :3], axis=0)), 1, selector + ": the bug was there")


if __name__ == "__main__":
    unittest.main()
