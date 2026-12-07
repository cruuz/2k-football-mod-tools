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
SHA_128 = "3e3048e0ebe6562844986ef0d285c0ec128feecc32267d997dba31b6b2fdaf94"
SHA_64 = "a9eaf22d639ea997e5b61c82d8556a62d9afd04ad998d2be0d1dc7b86fca40f7"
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
        self.assertEqual(len(self.d128["roster_refresh"]["players"]), 2941)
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

    def test_hb_consistency_map_is_in_the_shipped_roster(self):
        # N3: reviewed_hb_consistency_map used to reach the roster only through tools/ratings_v2/build.py, so the
        # shipped 11/25 halfbacks kept the old map's values (Henderson 2). The generator now applies the map to the
        # 40 best club halfbacks and records every member in generator-report.json.
        from mod_editor.core.nfl2k5_ratings_model import reviewed_hb_consistency_map
        tagged = [e for e in self.d128["edits"] if str(e.get("reason", "")).startswith("b81 review N3")]
        self.assertGreater(len(tagged), 20, "the document carries no halfback consistency map layers")
        report = load(RELEASE / "generator-report.json")["hb_consistency"]
        members = report["members"]
        self.assertEqual(report["band"], 40)
        self.assertEqual(len(members), 40)
        self.assertEqual([m["after"] for m in members],
                         reviewed_hb_consistency_map([m["before"] for m in members]))
        self.assertGreaterEqual(min(m["after"] for m in members), 10)
        in_rows = [m for m in members if m.get("route") == "row fields (appended record)"]
        self.assertEqual(len(tagged) + len(in_rows), report["moved"])
        self.assertGreater(report["moved"], 20)
        named_override = {862}           # RB_FIX: Henderson's scouting value is applied after the map
        for m in members:
            idx = m["index"]
            self.assertEqual(self.rows128[idx]["team"], m["team"], idx)
            if idx in named_override:
                continue
            self.assertEqual(self.fields(idx)["consistency"], m["after"], (idx, m["name"]))
        henderson = next(m for m in members if m["index"] == 862)
        self.assertEqual((henderson["before"], henderson["after"]), (2, 13))
        self.assertEqual(self.fields(862)["consistency"], 62)
        # appended records carry the new value in their row (an edit layer would pin them for the retail fit)
        for m in in_rows:
            self.assertEqual(self.rows128[m["index"]]["fields"]["consistency"], m["after"], m["index"])
            self.assertEqual([e for e in self.d128["edits"] if int(e["index"]) == m["index"]], [], m["index"])

    def test_college_labels_fit_the_screen(self):
        # The widest label retail ships is 20 characters; "University of British Columbia" was cut to "University of
        # British" in SportsCenter Top Picks. Every label the document adds or points a player at is within 20.
        for doc in (self.d128, self.d64):
            texts = [a["name"] for a in doc["college_aliases"]] + [u["college"] for u in doc["college_updates"]] \
                + [r.get("college") or "" for r in doc["roster_refresh"]["players"]]
            self.assertEqual([t for t in texts if len(t.strip()) > 20], [])
            self.assertNotIn("University of British Columbia", texts)
            self.assertIn("British Columbia", [a["name"] for a in doc["college_aliases"]])
        report = load(RELEASE / "generator-report.json")["colleges"]
        self.assertEqual(report["over_width"], [])
        self.assertEqual(report["max_label"], 20)
        shortened = {"University of British Columbia": "British Columbia", "Virginia Commonwealth Univ.": "Va. Commonwealth",
                     "Cal Poly (San Luis Obispo)": "Cal Poly", "Sacred Heart University": "Sacred Heart",
                     "Delta State University": "Delta State", "Minot State University": "Minot State",
                     "Texas State-San Marcos": "Texas State", "Florida International": "FIU"}
        self.assertTrue(set(report["shortened"]) <= set(shortened))
        labels = {a["name"] for a in self.d128["college_aliases"]}
        for short in shortened.values():
            self.assertIn(short, labels)
        # the two refresh players from that school (Benedet 286, Shepley 2592) point at the short label; a drafted
        # rookie such as Denzel Miller reads it from the same table slot (190), so he is fixed by the alias alone
        for idx in (286, 2592):
            self.assertEqual(self.rows128[idx]["college"], "British Columbia", idx)
        slot = [a for a in self.d128["college_aliases"] if a["index"] == 190]
        self.assertEqual([(a["expected"], a["name"]) for a in slot], [("North Dakota", "British Columbia")])

    def test_64mb_omissions(self):
        self.assertNotIn(2765, self.rows64)
        report = load(RELEASE / "generator-report-64.json")
        self.assertEqual(report["retail_capacity_omits"],
                         ["Cam Newton", "Zander Horvath", "Clint Ratkovich"])


# The 40 best club halfbacks' consistency as the 11/25 document carries it (generator-report hb_consistency, "before",
# in index order): mean 60.1, sd 20.9, and TreVeyon Henderson at 2. The earlier linear map is idempotent on a band that
# already has the retail spread, so it leaves him at 1; the rank map lifts the bottom of the band to the retail tail.
HB_BAND_1125 = [52, 80, 95, 52, 86, 55, 63, 55, 15, 61, 77, 77, 55, 92, 43, 30, 52, 67, 77, 2, 61, 58, 52, 55, 51,
                49, 92, 77, 55, 92, 49, 55, 52, 39, 52, 83, 24, 82, 70, 70]


def assert_band_not_collapsed(test, map_fn):
    mapped = map_fn(HB_BAND_1125)
    test.assertEqual(len(mapped), 40)
    test.assertTrue(all(1 <= v <= 99 for v in mapped))
    test.assertGreaterEqual(min(mapped), 10, "the lowest halfback collapsed (the old map gave 1)")
    # order and ties are kept
    for (a, x), (b, y) in ((p, q) for p in zip(HB_BAND_1125, mapped) for q in zip(HB_BAND_1125, mapped)):
        if a < b:
            test.assertLessEqual(x, y)
        if a == b:
            test.assertEqual(x, y)
    mean = sum(mapped) / 40
    sd = (sum((v - mean) ** 2 for v in mapped) / 39) ** 0.5
    test.assertAlmostEqual(mean, 59.2, delta=2.0)
    test.assertAlmostEqual(sd, 20.8, delta=2.5)


class HbConsistencyMapTests(unittest.TestCase):
    def test_rookie_consistency_not_collapsed_on_the_real_top_40_band(self):
        # F10 / N3: fail-first on the real band (the old module gives min 1 here; the rank map gives 13).
        from mod_editor.core.nfl2k5_ratings_model import reviewed_hb_consistency_map
        assert_band_not_collapsed(self, reviewed_hb_consistency_map)
        self.assertEqual(len(set(reviewed_hb_consistency_map([55, 55, 55]))), 1)


if __name__ == "__main__":
    unittest.main()
