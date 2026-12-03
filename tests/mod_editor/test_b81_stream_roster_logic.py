"""b81 stream-roster-logic: the staged roster sources carry the lane's fixes.

These tests are the fail-first target: the 11/25 base fails the row/college
assertions; the staged documents pass.  They read the staged sources directly,
so a build that copies the old JSON back fails here before the emulator proof.

The staged sources live outside the repository (the integrator copies them into
v10-sources later), so a checkout without them skips instead of failing.  Point
``B81_STREAM_RELEASE`` at the lane's ``release`` directory to run them.
"""
from __future__ import annotations

import hashlib
import json
import os
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
# No host path in a shipped test: the staged sources live outside the repository,
# so B81_STREAM_RELEASE names them (the worktree's git-ignored B81/ folder is the
# default), and the test skips when they are absent.
RELEASE = Path(os.environ.get("B81_STREAM_RELEASE")
               or _ROOT / "B81" / "stream-roster-logic" / "release")
BASE_128 = Path(os.environ.get("B81_STREAM_BASE_128")
                or _ROOT / "B81" / "stream-roster-logic" / "base" / "roster-edits-b81-refresh-20261125.json")
SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
SHA_128 = "6100a6ccd87e72630f8dd658ad3fce6475876732cec3cb712f4c448644361fc6"
SHA_64 = "1dec18e7ff7ca1175ef7333eb2e072bf41607b63d901ac43988ba6c54efb40a1"
HAVE = SRC_128.is_file() and SRC_64.is_file()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def final(path: Path) -> dict[int, dict]:
    """The document's row fields with every edit layer applied in file order."""
    data = load(path)
    rows = {int(r["index"]): dict(r.get("fields") or {}) for r in data["roster_refresh"]["players"]}
    for edit in data["edits"]:
        idx = int(edit["index"])
        if idx in rows:
            rows[idx].update(edit["fields"])
    return rows


@unittest.skipUnless(HAVE, "staged b81 roster sources are not present")
class StreamRosterLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d128 = load(SRC_128)
        cls.d64 = load(SRC_64)
        cls.rows128 = {int(r["index"]): r for r in cls.d128["roster_refresh"]["players"]}
        cls.rows64 = {int(r["index"]): r for r in cls.d64["roster_refresh"]["players"]}
        cls.final128 = final(SRC_128)

    def fields(self, idx: int) -> dict:
        return self.final128.get(idx, {})

    def test_sources_are_pinned(self):
        self.assertEqual(hashlib.sha256(SRC_128.read_bytes()).hexdigest(), SHA_128)
        self.assertEqual(hashlib.sha256(SRC_64.read_bytes()).hexdigest(), SHA_64)
        self.assertEqual(len(self.d128["roster_refresh"]["players"]), 2916)
        # retail capacity: the fit places 18 of the refresh's signed depth rows, so the newest (MIN's Jordan Mason,
        # the 128's index 3164) is left out and the 64 carries one player fewer than the 11/25 fit did (fix round F5)
        self.assertEqual(len(self.d64["roster_refresh"]["players"]), 2053)

    def test_college_updates_never_fall_back_to_none(self):
        updates = self.d128["college_updates"]
        self.assertGreaterEqual(len(updates), 180)
        self.assertTrue(all(u.get("college") for u in updates))
        report = load(RELEASE / "generator-report.json")["colleges"]
        self.assertEqual(report["free_slots"], 0)
        self.assertTrue(all(f.get("to") for f in report["fallbacks"]))

    def test_qb_calibration_and_young_growth(self):
        # F9: the two audited starters whose retail growth nibble read too generous (Caleb Williams 299, Jaxson Dart
        # 987) are set to 2; Carson Beck 37 (0), Drake Maye 881 (1) and Jayden Daniels 1567 (11) keep the base nibble
        # and are pinned by the checker, not by an edit.
        expected = {615: 5, 35: 5, 88: 2, 1519: 2, 1625: 2, 1094: 2, 1907: 1, 299: 2, 987: 2}
        for idx, growth in expected.items():
            self.assertEqual(self.fields(idx).get("unknown_24_high"), growth, idx)
        self.assertGreaterEqual(self.fields(1094)["pass_accuracy"], 80)

    def test_mendoza_is_the_fair_skin_1782_key(self):
        # stream-faces 09:21 cross-lane request: tone 0 (skin_high 8, skin_low 0), the same skin key as Nix/Burrow/
        # Allen/Purdy/Stafford/Herbert, matching the f1782/h1782/n1782 face scan built for tone 0. Portrait stays 1782.
        self.assertEqual(self.fields(1094).get("skin_low"), 0)
        self.assertEqual(self.fields(1094).get("photo_id"), 1782)
        # skin_high stays 8 in the record (the checker reads it with the base record merged)

    def test_hb_and_fullback_rows(self):
        self.assertEqual(self.fields(862).get("consistency"), 62)
        self.assertEqual(self.fields(445).get("consistency"), 58)
        for idx in (2765, 2914, 3077, 3417, 3433, 3434):
            self.assertEqual(self.fields(idx).get("position"), 8, idx)
        self.assertEqual(self.d128["free_agent_capacity"]["records"], 957)
        self.assertEqual(self.d128["free_agent_capacity"]["final_primary"], 3576)

    def test_cam_newton_and_travis_hunter(self):
        cam = self.rows128[3432]
        self.assertEqual(cam["gsis_id"], "00-0027939")
        self.assertEqual(cam["status"], "UFA")
        self.assertEqual(cam["birth_date"], "1989-05-11")
        self.assertNotIn(3432, self.rows64)
        # W7 reverted: Hunter is the 11/25 refresh WR again; no CB package hook shipped.
        self.assertEqual(self.fields(680).get("position"), 3)
        self.assertEqual(self.fields(680).get("coverage"), 10)
        self.assertEqual(self.fields(680).get("catch"), 86)

    def test_bowman_is_base_state_again(self):
        # I35 was the wrong player (idx 71 Billy Bowman, not Zion Bowman).  The
        # lane must not add a hair edit on top of the 11/25 refresh.
        added = [e for e in self.d128["edits"]
                 if int(e["index"]) == 71 and "hair_style" in e["fields"]]
        self.assertEqual(added, [])
        self.assertIsNone(self.fields(71).get("hair_style"))
        self.assertEqual(self.fields(71).get("dreads"), 1)
        if BASE_128.is_file():
            base = final(BASE_128)
            self.assertEqual(self.fields(71), base[71])

    def test_fullbacks_need_no_appended_record(self):
        # F6/F5: the depth table's FB row is -1 (retail native minimum 1, cut_min 0, the fill loop vacuums one), and
        # the four recodes ride their fa3 rows instead of an edit layer, so the retail fit need not append records.
        from mod_editor.core.nfl2k5_position_pools import RETAIL_TARGETS
        from tools import nfl2k5_roster_retail_fit as retail_fit
        runtime = (_ROOT / "tools/franchise_economy/runtime.c").read_text(encoding="utf-8")
        self.assertIn("{0, 0, 0, 0, 0, 1, 1, 1, -1, 1,", runtime)
        from mod_editor.core import nfl2k5_franchise_economy_code as economy_code
        step_row = bytes([0, 0, 0, 0, 0, 1, 1, 1, 0xFF, 1] + [0] * 7)
        self.assertTrue(any(step_row in bytes(blob) for blob in economy_code.WINDOWS.values()))
        self.assertEqual(RETAIL_TARGETS[8], 1)
        for idx in (2765, 2914, 3077, 3417):
            row = self.rows128[idx]
            self.assertTrue(row.get("new"), idx)
            self.assertIsNotNone(row.get("fa3_priority"), idx)
            self.assertEqual((row["fields"]).get("position"), 8, idx)
        self.assertEqual([e for e in self.d128["edits"] if int(e["index"]) in (2765, 2914, 3077, 3417)], [])
        for doc in (self.d128, self.d64):
            self.assertIsInstance(retail_fit.pinned_depth(doc), list)

    def test_rookie_consistency_not_collapsed(self):
        # F10: the old top-40 z-rescale gave a rookie band of 55-58 consistency a rating of 2; the rank map spends the
        # retail spread on the order, so the low band keeps a retail-plausible spread and stays inside 1..99.
        from mod_editor.core.nfl2k5_ratings_model import reviewed_hb_consistency_map
        values = [55] * 20 + [62] * 20
        mapped = reviewed_hb_consistency_map(values)
        self.assertEqual(len(mapped), 40)
        self.assertTrue(all(1 <= v <= 99 for v in mapped))
        self.assertGreaterEqual(min(mapped), 15)
        self.assertLess(mapped[0], mapped[-1])
        self.assertEqual(mapped, sorted(mapped))   # the inputs are in order, so are the outputs
        self.assertEqual(len(set(reviewed_hb_consistency_map([55, 55, 55]))), 1)

    def test_64mb_omissions(self):
        self.assertNotIn(2765, self.rows64)
        report = load(RELEASE / "generator-report-64.json")
        self.assertEqual(report["retail_capacity_omits"],
                         ["Cam Newton", "Zander Horvath", "Clint Ratkovich"])


if __name__ == "__main__":
    unittest.main()
