"""b82 numbers: the Titans' 2026 0 1 2 4 6 7 8 9 (tools/b82_numbers/titans_digits.py): the measured shapes on one grid, their border, the
game's textures, and that the finished kits 28H0 and 28A0 hold exactly these drawings (checksums only, no game file needed)."""
from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_REPO_ROOT / "tools"), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as U  # noqa: E402

_spec = importlib.util.spec_from_file_location("b82_titans_digits", _REPO_ROOT / "tools/b82_numbers/titans_digits.py")
S = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S)
TL, TR, KINK_R, JOINT_R, FOOT_TR, FOOT_BR, FOOT_BL, FOOT_TL, JOINT_L, KINK_L, NOTCH_R, NOTCH_L, FLAG_BR, FLAG_BL = range(14)
REDRAWN = (0, 1, 2, 4, 6, 7, 8, 9)          # no flat picture of a 3 or a 5 was found
WIDTH = {0: 0.597, 1: 0.421, 2: 0.597, 4: 0.620, 6: 0.597, 7: 0.623, 8: 0.597, 9: 0.597}


class TitansDigits(unittest.TestCase):
    def test_the_digits_and_their_widths(self):
        self.assertEqual(tuple(S.SHAPES), REDRAWN)
        for digit, want in WIDTH.items():
            outer = S.outline(digit)[0][0]
            self.assertAlmostEqual(outer[:, 0].max(), want, delta=0.001, msg=str(digit))
            self.assertAlmostEqual(outer[:, 1].max(), 1.0, 9); self.assertAlmostEqual(outer.min(), 0.0, 9)
        self.assertEqual({d: len(S.SHAPES[d]) - 1 for d in REDRAWN}, {0: 1, 1: 0, 2: 0, 4: 1, 6: 1, 7: 0, 8: 2, 9: 1})      # the holes

    def test_proportions_of_the_real_seven(self):
        o = S.outline(7)[0][0]
        for name, value, want in (
                ("width", o[TR, 0], 0.623), ("bar", o[NOTCH_R, 1], 0.224), ("flag width", o[FLAG_BR, 0], 0.224), ("flag bottom", o[FLAG_BL, 1], 0.303),
                ("right edge upright to", o[KINK_R, 1], 0.304), ("foot width", o[FOOT_TR, 0] - o[FOOT_TL, 0], 0.404), ("foot height", 1 - o[FOOT_TL, 1], 0.224),
                ("foot in from the flag", o[FOOT_BL, 0], 0.035), ("the foot's ledge right of the stem", o[FOOT_TR, 0] - o[JOINT_R, 0], 0.073),
                ("the ledge left of it", o[JOINT_L, 0] - o[FOOT_TL, 0], 0.0875), ("the notch's short upright", o[KINK_L, 1] - o[NOTCH_R, 1], 0.046)):
            self.assertAlmostEqual(value, want, delta=0.0015, msg=name)

    def test_one_stroke_and_parallel_stem(self):
        f = np.array(S.SHAPES[7][0]); stroke = S.STROKE
        self.assertAlmostEqual(f[NOTCH_R, 1], stroke); self.assertAlmostEqual(f[FLAG_BR, 0], stroke)
        self.assertAlmostEqual(f[TR, 0] - f[NOTCH_R, 0], stroke); self.assertAlmostEqual(f[FOOT_BR, 1] - f[FOOT_TR, 1], stroke)
        slope = lambda a, b: (f[a, 0] - f[b, 0]) / (f[b, 1] - f[a, 1])
        self.assertAlmostEqual(slope(KINK_R, JOINT_R), slope(KINK_L, JOINT_L), delta=0.01)
        for digit in (0, 6, 8, 9):                  # the round digits: one stroke left, right, above and below every hole
            outer = np.array(S.SHAPES[digit][0])
            for hole in S.SHAPES[digit][1:]:
                h = np.array(hole); self.assertAlmostEqual(h[:, 0].min(), stroke); self.assertAlmostEqual(outer[:, 0].max() - h[:, 0].max(), stroke)
        eight = [np.array(h)[:, 1] for h in S.SHAPES[8][1:]]
        self.assertAlmostEqual(eight[1].min() - eight[0].max(), stroke); self.assertAlmostEqual(eight[0].min(), stroke); self.assertAlmostEqual(S.HEIGHT - eight[1].max(), stroke)

    def test_six_is_nine_turned_round_and_eight_and_zero_are_symmetric(self):
        for digit, other in ((6, 9), (0, 0), (8, 8)):
            a, b = (S.draw(d, 64, 1, 63, (0, 0, 0), (255, 0, 0))[..., 3].astype(int) for d in (digit, other))
            self.assertLessEqual(np.abs(a[1:63] - b[1:63][::-1, ::-1]).max(), 1, digit)

    def test_border_has_one_thickness_and_sharp_corners(self):
        for digit in REDRAWN:
            outer, inner = S.outline(digit); self.assertEqual([len(c) for c in outer], [len(c) for c in inner])
            for out, ins in zip(outer, inner):
                for i in range(len(out)):
                    a, b = out[i - 1], out[i]; d = (b - a) / np.linalg.norm(b - a); n = np.array([-d[1], d[0]])
                    for p in (ins[i - 1], ins[i]):
                        self.assertAlmostEqual(float((p - a) @ n), S.BORDER, 9, f"{digit}")

    def test_textures_keep_the_kits_rows_and_the_real_width(self):
        for size, rows in ((64, (1, 62)), (32, (2, 29))):
            for digit in REDRAWN:
                a = S.draw(digit, size, rows[0], rows[1] + 1, (68, 149, 210), (213, 10, 10)); ink = a[..., 3] >= 128; what = f"{digit} {size}"
                self.assertEqual(tuple(np.flatnonzero(ink.any(1))[[0, -1]]), rows, what)
                self.assertAlmostEqual(a[..., 3].max(0).sum() / 255, WIDTH[digit] * (rows[1] + 1 - rows[0]), delta=0.1, msg=what)      # not narrowed
                self.assertFalse(a[:rows[0], :, 3].any() or a[rows[1] + 1:, :, 3].any(), what)
                self.assertTrue((a[a[..., 3] == 0][:, :3] == (213, 10, 10)).all(), what)
            a = S.draw(7, size, rows[0], rows[1] + 1, (68, 149, 210), (213, 10, 10))
            row = a[rows[0] + int(0.13 * (rows[1] - rows[0]))]; red = (row[..., 3] / 255.0) * (1 - (row[:, 2] - 10.0) / 200)
            self.assertAlmostEqual(red[:size // 2].sum(), S.KIT_BORDER[size], delta=0.03); self.assertAlmostEqual(red[size // 2:].sum(), S.KIT_BORDER[size], delta=0.03)

    def test_the_finished_kits_hold_these_digits(self):
        rows = U.document()["kits"]
        for kit, name in (("28H0", "home"), ("28A0", "road")):
            fill, border = S.COLOURS[name]
            for digit in REDRAWN:
                for part, size, top, bottom in (("digit_jersey", 64, 1, 63), ("digit_arm", 32, 2, 30)):
                    self.assertEqual(rows[kit][f"{part}_{digit}"]["after"], U.sha_rgba(S.draw(digit, size, top, bottom, fill, border)), f"{kit} {part} {digit}")

    def test_every_pair_stands_centred_with_the_gap_of_the_field(self):
        """chest, back and shoulders, with the real digits: 7.1 % of the height in every pair."""
        for family, size, top, bottom in (("jersey", 64, 1, 63), ("arm", 32, 2, 30)):
            pics = {d: S.draw(d, size, top, bottom, (68, 149, 210), (213, 10, 10)) for d in REDRAWN}
            fields = nk.record_fields({**pics, 3: pics[8], 5: pics[8]}, family, nk.gap_of("28H0")); geo = nk.GEOMETRY[family]; height = (bottom - top) / size * geo["vu"]
            middle = {"L": 0.5 + geo["D"], "M": geo["aM"], "R": 0.5 - geo["D"]}
            for number in (t * 10 + o for t in REDRAWN[1:] for o in REDRAWN):
                at = []
                for digit, cells in zip(divmod(number, 10), nk.layout(fields, number)):
                    places = [[v / size - off - middle[cell] for v in nk.ink(pics[digit])[:2]] for cell, off in cells.items()]
                    np.testing.assert_allclose(places, [places[0]] * len(places), atol=1e-6, err_msg=f"{family} {number}"); at.append(places[0])
                self.assertAlmostEqual((at[1][0] - at[0][1]) / height, 0.071, delta=0.002, msg=f"{family} {number}")
                self.assertAlmostEqual((at[0][0] + at[1][1]) / 2 / height, 0.0, delta=0.002, msg=f"{family} {number}")

    def test_svg_holds_the_outline(self):
        for digit in REDRAWN:
            paths = re.findall(r' d="(.*?)"', S.svg(digit, *S.COLOURS["home"], "home jersey")); self.assertEqual(len(paths), 2)
            for path, want in zip(paths, S.outline(digit)):
                parts = re.findall(r"M(.*?) Z", path); self.assertEqual(len(parts), len(want))
                for part, contour in zip(parts, want):
                    np.testing.assert_allclose([[float(v) for v in p.split()] for p in part.split(" L")], contour * 1000, atol=0.006)


if __name__ == "__main__":
    unittest.main()
