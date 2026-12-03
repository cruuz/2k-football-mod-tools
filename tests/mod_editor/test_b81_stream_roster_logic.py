"""b81 stream-roster-logic: the staged roster sources carry the lane's fixes.

These tests are the fail-first target: the 11/25 base fails the row/college
assertions; the staged documents pass.  They read the staged sources directly,
so a build that copies the old JSON back fails here before the emulator proof.
"""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

RELEASE = Path("/home/noah/2k-worktrees/.b77-scratch/b81/stream-roster-logic/release")
SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
SHA_128 = "5779d2b4794d2f8277839d894e98d844e9188dccc9e90658a1705d61ef31f9e4"
SHA_64 = "f3df9c3ba998b3b6d9cca08f5617b4529c0bba71f35fca888c49995836d9349a"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class StreamRosterLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d128 = load(SRC_128)
        cls.d64 = load(SRC_64)
        cls.rows128 = {int(r["index"]): r for r in cls.d128["roster_refresh"]["players"]}
        cls.rows64 = {int(r["index"]): r for r in cls.d64["roster_refresh"]["players"]}
        cls.edits128 = {}
        for edit in cls.d128["edits"]:
            cls.edits128.setdefault(int(edit["index"]), {}).update(edit["fields"])

    def fields(self, idx: int) -> dict:
        values = dict((self.rows128.get(idx) or {}).get("fields") or {})
        values.update(self.edits128.get(idx, {}))
        return values

    def test_sources_are_pinned(self):
        self.assertEqual(hashlib.sha256(SRC_128.read_bytes()).hexdigest(), SHA_128)
        self.assertEqual(hashlib.sha256(SRC_64.read_bytes()).hexdigest(), SHA_64)
        self.assertEqual(len(self.d128["roster_refresh"]["players"]), 2916)
        self.assertEqual(len(self.d64["roster_refresh"]["players"]), 2054)

    def test_college_updates_never_fall_back_to_none(self):
        updates = self.d128["college_updates"]
        self.assertGreaterEqual(len(updates), 180)
        self.assertTrue(all(u.get("college") for u in updates))
        report = load(RELEASE / "generator-report.json")["colleges"]
        self.assertEqual(report["free_slots"], 0)
        self.assertTrue(all(f.get("to") for f in report["fallbacks"]))

    def test_qb_calibration_and_young_growth(self):
        expected = {615: 5, 35: 5, 88: 2, 1519: 2, 1625: 2, 1094: 2, 1907: 1}
        for idx, growth in expected.items():
            self.assertEqual(self.fields(idx).get("unknown_24_high"), growth, idx)
        self.assertGreaterEqual(self.fields(1094)["pass_accuracy"], 80)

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
        self.assertEqual(self.fields(680).get("position"), 4)
        self.assertEqual(self.fields(680).get("coverage"), 82)

    def test_bowman_hair_and_64_omissions(self):
        self.assertEqual(self.fields(71).get("hair_style"), 1)
        self.assertEqual(self.fields(71).get("dreads"), 1)
        self.assertNotIn(2765, self.rows64)
        report = load(RELEASE / "generator-report-64.json")
        self.assertEqual(report["retail_capacity_omits"],
                         ["Cam Newton", "Zander Horvath", "Clint Ratkovich"])


if __name__ == "__main__":
    unittest.main()
