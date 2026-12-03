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

RELEASE = Path(os.environ.get(
    "B81_STREAM_RELEASE",
    "/home/noah/2k-worktrees/.b77-scratch/b81/stream-roster-logic/release",
))
BASE_128 = Path(os.environ.get(
    "B81_STREAM_BASE_128",
    "/home/noah/2k-worktrees/.b77-scratch/b81/roster-portraits/release/"
    "roster-edits-b81-refresh-20261125.json",
))
SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
SHA_128 = "0255bee751fbf4d5c5851cc4af5812bf9211422f95ee16cf5a3bd1fde86d90cf"
SHA_64 = "f52a0d1ddc0e95ab97ad30dbbe226043dfcd8427c94ce071ec26fccc652d2f4e"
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

    def test_64mb_omissions(self):
        self.assertNotIn(2765, self.rows64)
        report = load(RELEASE / "generator-report-64.json")
        self.assertEqual(report["retail_capacity_omits"],
                         ["Cam Newton", "Zander Horvath", "Clint Ratkovich"])


if __name__ == "__main__":
    unittest.main()
