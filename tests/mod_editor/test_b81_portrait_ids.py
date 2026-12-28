"""b81 #64: one portrait id shows one person, across the roster, the classic teams and the rookie bank.

The roster refresh hands out ids in the same 30000..31999 window as the real portraits; the Seamen photographs first took
31342..31346, five numbers the refresh had already given to other players (Laremy Tunsil would have shown AJ McCarron).
The last test reads a roster edits file (NFL2K5_B81_ROSTER_EDITS names it) and skips without one. Offline evidence only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

from mod_editor.core import nfl2k5_moment_scans as scans
from mod_editor.core import nfl2k5_real_portraits as rp
from mod_editor.core import nfl2k5_rookie_faces as rookies

ROOT = Path(__file__).resolve().parents[2]
APPEARANCE = ("data/nfl2k5_classic_teams/appearance.json", "data/nfl2k5_espn25_more_moments_appearance.json")
ALIEN = 1947


def name(first, last):
    return "".join(c for c in f"{first}{last}".lower() if c.isalnum())


def records(node):
    """Every {first, last, fields: {photo_id}} of a roster edits file, wherever it sits."""
    if isinstance(node, dict):
        values = node.get("fields")
        if isinstance(values, dict) and "photo_id" in values and "last" in node:
            yield node.get("first") or "", node["last"] or "", int(values["photo_id"])
        for child in node.values():
            yield from records(child)
    elif isinstance(node, list):
        for child in node:
            yield from records(child)


def two_people(pairs, table):
    """{id: names} for every real-portrait id that two different people hold, the portrait's own person included."""
    held = {i: {who} for i, who in table.items()}
    for first, last, photo in pairs:
        if rp.ID_BASE <= photo < rp.ID_LIMIT and name(first, last):
            held.setdefault(photo, set()).add(name(first, last))
    return {i: sorted(names) for i, names in held.items() if len(names) > 1}


class PortraitIds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = {r["id"]: name(r["first"], r["last"]) for r in rp.load_manifest()["portraits"]}

    def test_the_real_portraits_the_rookie_bank_and_the_copied_scans_share_no_id(self):
        bank = rookies.portrait_ids(rookies.load_bank())
        self.assertEqual(len(bank), len(set(bank)))
        copied = {r["slot"] for r in scans.load()}
        self.assertEqual(set(self.table) & set(bank), set())
        self.assertEqual((set(self.table) | set(bank)) & (copied | {ALIEN}), set())
        self.assertNotIn(ALIEN, copied)

    def test_an_appearance_row_that_names_a_real_portrait_names_his_own(self):
        named = 0
        for file in APPEARANCE:
            for team, looks in json.loads((ROOT / file).read_text(encoding="utf-8"))["teams"].items():
                for look in looks:
                    photo = look.get("photo_id")
                    if photo is not None and photo >= rp.ID_BASE:
                        self.assertEqual(self.table.get(photo), name(look["name"], ""), (team, photo))
                        named += 1
        self.assertGreaterEqual(named, 4)

    def test_the_check_finds_the_clash_it_was_written_for(self):
        self.assertEqual(two_people([("Laremy", "Tunsil", 31500)], self.table), {31500: ["ajmccarron", "laremytunsil"]})
        self.assertEqual(two_people([("AJ", "McCarron", 31500), ("", "", 31501), ("Laremy", "Tunsil", 7100)], self.table), {})

    def test_the_roster_gives_no_portrait_to_a_second_person(self):
        file = os.environ.get("NFL2K5_B81_ROSTER_EDITS")
        if not file:
            self.skipTest("NFL2K5_B81_ROSTER_EDITS not set (the league's roster edits file)")
        pairs = list(records(json.loads(Path(file).read_text(encoding="utf-8"))))
        self.assertGreater(len(pairs), 1000)
        self.assertEqual(two_people(pairs, self.table), {})


if __name__ == "__main__":
    unittest.main()
