"""tools/b81/b81_stadium_light_disc_check.py: what it judges, how it tells the light of a file, and what fails a disc."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "b81")]
import b81_stadium_light_disc_check as check  # noqa: E402
from mod_editor.core import nfl2k5_stadium_light as sl  # noqa: E402


class _Pool:
    def __init__(self, _n):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def map(self, _function, jobs, chunksize=1):
        return [(name, dict(_Pool.rows.get(name, dict(state="yes", light=source[:5] if source else None, why=[]))))
                for _disc, _retail, name, source, _lite in jobs]


class DiscCheck(unittest.TestCase):
    def run_main(self, *extra, rows=None, files=()):
        _Pool.rows, out = rows or {}, io.StringIO()
        archive = mock.MagicMock()
        archive.return_value.__enter__.return_value.entries = [mock.Mock(name_id=sl._ml().name_id(n)) for n in files]
        with mock.patch.object(check, "ProcessPoolExecutor", _Pool), mock.patch.object(sl._ml(), "_outer_image", lambda: archive), \
                contextlib.redirect_stdout(out):
            code = check.main(["disc.iso", "--retail", "retail.iso", *extra])
        return code, out.getvalue()

    def test_every_home_and_every_super_bowl_is_judged(self):
        homes = check.homes(sl)
        self.assertEqual(33, len(homes))                                  # 32 homes and the neutral SoFi
        self.assertFalse(set(homes) & set(sl.kept()))
        self.assertEqual(4, len(check.super_bowls(lite=True)))
        self.assertEqual(9, len(check.super_bowls()))
        self.assertLessEqual(set(check.super_bowls().values()), set(homes))

    def test_a_disc_passes_only_whole(self):
        code, text = self.run_main()
        self.assertEqual(0, code)
        self.assertIn("378 of 378 files yes, 0 not, 0 known exceptions: STADIUM LIGHT PASSED", text)
        code, text = self.run_main(rows={"s02dd.iff": dict(state="NO", light="s02dd", why=["stadium: other shape"])})
        self.assertEqual(1, code)
        self.assertIn("NOT PASSED: dd NO (stadium: other shape)", text)
        self.assertNotIn("LIGHT PASSED", text)

    def test_moments_without_the_light_are_named_and_no_others_pass(self):
        games = check.moments()
        self.assertEqual(set(check.KNOWN), {row for row, _title, _source in games.values()})
        self.assertLessEqual({source for _row, _title, source in games.values()}, set(check.homes(sl)))
        dark = {"a45nd.iff": dict(state="NO", light="s14nd", why=["stadium: 0.0% of its points have this light"])}
        code, text = self.run_main(rows=dark, files=["a45nd.iff", "a47nd.iff"])
        self.assertEqual(0, code)
        self.assertRegex(text, r"a45nd  Anniversary SUPER BOWL LIV.*copy of s14: KNOWN EXCEPTION, no light")
        self.assertIn("379 of 379 files yes, 0 not, 1 known exceptions: STADIUM LIGHT PASSED", text)
        self.assertIn("SUPER BOWL XLII: TYREE, copy of s00: not on this disc", text)
        with mock.patch.object(check, "KNOWN", ()):
            code, text = self.run_main(rows=dark, files=["a45nd.iff", "a47nd.iff"])
        self.assertEqual(1, code)
        self.assertIn("copy of s14: NOT PASSED: NO", text)
        self.assertNotIn("LIGHT PASSED", text)

    def test_a_missing_shadow_is_expected_at_64_mb_only(self):
        light = (dict(key="k"), np.zeros((2, 3), np.uint8), np.ones(1, np.uint8))
        lights = mock.Mock(ending=lambda *_a: "", get=lambda *_a: light, turf=lambda *_a, **_k: (dict(), b""))
        bright, use = np.zeros((1, 3), np.uint8), np.ones(1, bool)
        from mod_editor.core import nfl2k5_stadium_shadow as shadow

        def look(there, source="s03dd.iff", lite=True, had=False):
            with mock.patch.object(sl, "_ml", lambda: mock.Mock(bundle_scenes=lambda _d: dict(stadium=1, field=1), _scene=lambda *_a: (0, 0))), \
                    mock.patch.object(sl, "on_scene", lambda light, *_a: light), mock.patch.object(sl, "stands", lambda *_a: None), \
                    mock.patch.object(sl, "read_colours", lambda *_a: np.zeros((1, 4), np.uint8)), \
                    mock.patch.object(sl, "scene_colours", lambda *_a: (bright, use)), \
                    mock.patch.object(sl, "left_unshaded", lambda: frozenset({"s03dd"})), \
                    mock.patch.object(shadow, "shadow_chunk", lambda d: {b"disc": there, b"retail": had}[d] or None):
                return check.look(b"disc", source, source, lights, b"retail", lite)
        self.assertEqual(("yes", True), (look(False)["state"], look(False).get("unshaded")))
        self.assertIn("should not have at 64 MB", look(True)["why"][0])
        self.assertNotEqual("yes", look(True)["state"])
        for case in (dict(lite=False), dict(source="s02dd.iff"), dict(source="s03nd.iff"), dict(had=True)):      # the full edition, another home, a home that had one
            with self.subTest(case):
                self.assertEqual(["field: no shade"], look(False, **case)["why"])
                self.assertEqual("yes", look(True, **case)["state"])
        code, text = self.run_main("--lite", rows={"s03dd.iff": dict(state="yes", light="s03dd", why=[], unshaded=True)})
        self.assertEqual(0, code)
        self.assertRegex(text, r"s03 .*yes, 9 of 9 \(expected at 64 MB: no added field shadow in dd\)")

    def test_original_boards_mean_the_original_light_at_64_mb(self):
        old = np.array([[9, 9, 9], [80, 70, 60], [0, 0, 0]] * 40, np.uint8)
        ml = mock.Mock(bundle_scenes=lambda _d: dict(stadium=1, field=1), _scene=lambda d, _c: (d, d))
        lights = mock.Mock(ending=lambda *_a: "", get=lambda *_a: None, turf=lambda *_a, **_k: None)

        def look(disc, lite=True, source="s10dd.iff"):
            with mock.patch.object(sl, "_ml", lambda: ml), mock.patch.object(sl, "geometry_key", lambda d, _e: d[:4]), \
                    mock.patch.object(sl, "original_light", lambda: {"s10": "why"}), \
                    mock.patch.object(sl, "read_colours", lambda d, _e: np.pad(old[:, ::-1] + (60 if b"lit" in d else 0), ((0, 0), (0, 1)))):
                return check.look(disc, source, source, lights, b"old1", lite)
        self.assertEqual(("yes", True), (look(b"old1")["state"], look(b"old1")["original"]))
        self.assertIn("not the original shape", look(b"new1")["why"][0])                     # the modern boards are on after all
        self.assertIn("original light", look(b"old1lit")["why"][0])
        self.assertNotIn("original", look(b"old1", lite=False))                              # never on the full edition
        self.assertNotIn("original", look(b"old1", source="s02dd.iff"))
        rows = {f"s10{c}.iff": dict(state="yes", light="s10dd", why=[], original=True) for c in check.CODES}
        code, text = self.run_main("--lite", rows=rows)
        self.assertEqual(0, code)
        self.assertIn("s10  the original light, 9 of 9 (expected at 64 MB: the original boards)", text)

    def test_a_part_is_no_pass(self):
        code, text = self.run_main("--only", "s02")
        self.assertEqual(0, code)
        self.assertIn("PART ONLY, 9 of 9", text)
        self.assertNotIn("LIGHT PASSED", text)

    def test_a_note_in_the_receipt_fails_the_disc(self):
        good = dict(result=dict(stadium_light="applied"), user_notes=["something else"], left_out=[])
        self.assertEqual([], check.receipt_faults(good))
        # the very words of the build step
        from mod_editor.core import mod_build
        receipt = dict(good, user_notes=[])
        with mock.patch.dict(os.environ, {"NFL2K5_BUILD_STRICT": "0"}):
            mod_build._light_fits(dict(kept={}, left=[dict(bundle="s02dd.iff", reason="other_geometry")]), receipt, lambda *_a: None)
        self.assertEqual(1, len(check.receipt_faults(receipt)))
        self.assertTrue(check.receipt_faults(dict(good, left_out=[dict(step="stadium_light")])))
        self.assertTrue(check.receipt_faults(dict(good, result={})))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            path.write_text(json.dumps(receipt), encoding="utf-8")
            code, text = self.run_main("--receipt", str(path))
        self.assertEqual(1, code)
        self.assertIn("RECEIPT: ", text)
        self.assertNotIn("LIGHT PASSED", text)

    def test_the_share_counts_lit_points_only(self):
        light = np.full((4, 3), 100, np.uint8)
        now = light.copy()
        now[0] = 90
        now[1] = 102
        self.assertEqual(.75, check.share(light, now, np.ones(4, bool)))
        self.assertEqual(1.0, check.share(light, now, np.array([False, True, True, True])))


if __name__ == "__main__":
    unittest.main()
