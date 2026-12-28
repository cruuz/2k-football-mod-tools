"""b81 RC review 3 (item 4): created players whose ratings are a no-data default far above their real play.

Erick Hallett (TEN practice-squad SS) read 97 overall on the candidate. His row (new=True, created by the 10/14 plan,
v0.8 and v0.9 alike) holds coverage 96, tackle 95, run coverage 94, consistency 82, leadership 75: nflverse has him on
0 defensive snaps in 2024, 146 in 2025 (three games) and 11 in 2026. Jammie Robinson (ATL SS, 11 defensive snaps
2024-26) carries the same values field for field but coverage (79), and Kohl Levao (NYJ practice-squad G, no offensive
snap 2024-26) the 79/79 blocking the 10/14 plan gave guards it had no data for: a shared default, not a rating.

The staged roster documents now give the three the median of their position's backups on the 2026 roster (SS: coverage
62, tackle 60, run coverage 56, consistency 46, leadership 47; G: pass and run blocking 67, consistency 41, leadership
40), and Earnest Brown (CHI practice squad) lost #2, which the 11/25 clash pass gave him and Coby Bryant (CHI, injured
reserve) wears; the December rosters give him the club's own number, so only the clash is checked. The checks read the staged document named by NFL2K5_B81_ROSTER_EDITS (skipped without it).

Resumed sweep (12/10, late): the 79/79 blocking, consistency 62, leadership 56 guard default sits on five created guards.
Two more are backups with almost no NFL sample, rated as starters: Garrett Dellinger (TEN RG2, 81 overall, 47 offensive
snaps 2024-26) and Torricelli Simpkins (CAR LG2, 78, 258). They take the same backup median as Levao. The two veterans
with a real sample keep it (Laken Tomlinson GB LG1 1,826 snaps, Matt Pryor NE 1,412): their 78 and 81 are in range.
"""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

ROSTER_EDITS = os.environ.get("NFL2K5_B81_ROSTER_EDITS", "")
NO_DATA_SS = {"tackle": 95, "run_coverage": 94, "consistency": 82, "leadership": 75}
SS_BACKUP = {"coverage": 62, "tackle": 60, "run_coverage": 56, "consistency": 46, "leadership": 47}
NO_DATA_G = {"pass_blocking": 79, "run_blocking": 79, "consistency": 62, "leadership": 56}
G_BACKUP = {"pass_blocking": 67, "run_blocking": 67, "consistency": 41, "leadership": 40}


@unittest.skipUnless(ROSTER_EDITS and Path(ROSTER_EDITS).is_file(), "NFL2K5_B81_ROSTER_EDITS (the staged 128 MB roster edits) absent")
class CreatedRatingOutliers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = json.loads(Path(ROSTER_EDITS).read_text(encoding="utf-8"))["roster_refresh"]
        cls.rows = {r["first"] + " " + r["last"]: r for r in plan["players"]}
        cls.plan = plan

    def fields(self, name, keys):
        row = self.rows[name]
        self.assertTrue(row.get("new"), name)
        return {k: row["fields"][k] for k in keys}

    def test_the_two_safeties_take_the_backup_median(self):
        for name in ("Erick Hallett", "Jammie Robinson"):
            with self.subTest(name=name):
                self.assertEqual(self.fields(name, SS_BACKUP), SS_BACKUP)

    def test_the_practice_squad_guard_takes_the_backup_median(self):
        self.assertEqual(self.fields("Kohl Levao", G_BACKUP), G_BACKUP)

    def test_the_backup_guards_without_a_sample_take_the_backup_median(self):
        for name in ("Garrett Dellinger", "Torricelli Simpkins"):
            with self.subTest(name=name):
                self.assertEqual(self.fields(name, G_BACKUP), G_BACKUP)

    def test_only_the_veteran_guards_keep_the_no_data_guard_default(self):
        kept = sorted(n for n, r in self.rows.items() if r.get("new") and r["fields"].get("position") == 13
                      and all(r["fields"].get(k) == v for k, v in NO_DATA_G.items()))
        self.assertEqual(kept, ["Laken Tomlinson", "Matt Pryor"])

    def test_no_created_safety_keeps_the_no_data_default(self):
        left = [n for n, r in self.rows.items() if r.get("new") and r["fields"].get("position") in (5, 6)
                and all(r["fields"].get(k) == v for k, v in NO_DATA_SS.items())]
        self.assertEqual(left, [])

    def test_no_number_is_worn_twice_on_the_bears_list_counting_injured_reserve(self):
        chi = next(t for t in self.plan["teams"] if t["team"] == "CHI")
        by_index = {r["index"]: r for r in self.plan["players"]}
        members = set(chi["active"]) | set(chi["reserves"]) | {
            r["index"] for r in self.plan["players"] if r.get("team") == "CHI" and r.get("status") == "RES"}
        numbers = [by_index[i]["fields"]["jersey"] for i in members if i in by_index and "jersey" in by_index[i]["fields"]]
        self.assertEqual(sorted(n for n in set(numbers) if numbers.count(n) > 1), [])
        self.assertNotEqual(self.rows["Earnest Brown"]["fields"]["jersey"], 2)
        self.assertEqual(numbers.count(2), 1)


if __name__ == "__main__":
    unittest.main()
