"""b81 ir-players: the injured-reserve starters the 11/03 creation pass never gave a record.

nflverse (11/25) lists 177 players on injured reserve (RES) with no record in the game; when their injured-reserve time
ends in a franchise nobody comes back. The 128 MB document now carries as many as the capacity allows (the native
importer's floor of 106 vacant records plus the pipeline's margin of 10 leaves 24), starters first. The checks read the
roster the BUILD writes from the staged document (release_contracts.written_body and the writer's receipt).

The staged sources live outside the repository (the integrator copies them into v10-sources); a checkout without them, or
without the retail disc, skips. B81_IR_RELEASE names the staged ``release`` folder.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
RELEASE = Path(os.environ.get("B81_IR_RELEASE") or _ROOT / "B81" / "ir-players" / "release")
SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
SHA_128 = "3e3048e0ebe6562844986ef0d285c0ec128feecc32267d997dba31b6b2fdaf94"
SHA_64 = "a9eaf22d639ea997e5b61c82d8556a62d9afd04ad998d2be0d1dc7b86fca40f7"
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
HAVE = SRC_128.is_file() and RETAIL.is_file()

# the starters the coordinator named, as selected by tools/b81/b81_ir_players.py
STARTERS = (("Taylor Moton", "CAR"), ("Ikem Ekwonu", "CAR"), ("Laremy Tunsil", "WAS"), ("Tyler Biadasz", "LAC"),
            ("Patrick Mekari", "JAX"), ("Chase Bisontis", "ARI"), ("Danny Pinter", "BAL"))
ADDED = 24


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@unittest.skipUnless(HAVE, "staged b81 roster sources or the retail disc are not present")
class IrPlayersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_roster_arena as arena
        from mod_editor.core import nfl2k5_roster_records as rr
        from mod_editor.core import nfl2k5_roster_refresh as refresh
        from mod_editor.core import nfl2k5_spare_capacity as capacity
        from tools.franchise_economy import release_contracts as rc
        cls.rr, cls.capacity = rr, capacity
        cls.doc = load(SRC_128)
        base = rc.users_dump_base(cls.doc)
        grown, _ = arena.migrate(base, reserves_16=False, capacity_records=cls.doc["free_agent_capacity"]["records"])
        body, receipt = refresh.apply_body(grown, cls.doc["roster_refresh"])
        cls.receipt = receipt["injured_reserve"]
        cls.body = rc.written_body(cls.doc, 128)
        cls.built = rr.RosterDocument(cls.body, scheme="one_pool", reference_year=2026)
        cls.players = {p.index: p for p in cls.built.players if p.pool == "primary"}
        cls.rows = {int(r["index"]): r for r in cls.doc["roster_refresh"]["players"]}

    def new_rows(self):
        return [r for r in self.doc["roster_refresh"]["players"]
                if r.get("status") == "RES" and r.get("new") and r.get("club_new") and r["index"] >= 3436]

    def test_the_staged_128_is_pinned(self):
        self.assertEqual(hashlib.sha256(SRC_128.read_bytes()).hexdigest(), SHA_128)

    def test_the_named_starters_exist_on_their_clubs_on_injured_reserve(self):
        by_name = {(r["first"] + " " + r["last"]): r for r in self.doc["roster_refresh"]["players"]}
        for name, club in STARTERS:
            row = by_name.get(name)
            self.assertIsNotNone(row, f"{name} has no record")
            self.assertEqual((row["team"], row["status"], bool(row.get("new"))), (club, "RES", True), name)
            self.assertIn("overthecap.com", next(c for c in self.doc["roster_refresh"]["contract_initializations"]
                                                 if c["index"] == row["index"])["source"], name)

    def test_the_capacity_limit_is_the_floor_plus_the_margin(self):
        self.assertEqual(len(self.new_rows()), ADDED)
        vacancies = self.capacity.import_vacancies(self.body)
        self.assertGreaterEqual(vacancies, self.capacity.IMPORT_FLOOR + 10)
        self.assertEqual(vacancies, self.capacity.IMPORT_FLOOR + 10, "the generator takes every record the margin allows")

    def test_every_added_player_is_written_on_his_club_with_a_contract_and_nobody_is_freed(self):
        self.assertEqual(self.receipt["to_free_agents"], 0)
        self.assertEqual(self.receipt["rejoined"], 163 + ADDED)
        self.assertEqual(self.receipt["released_for_room"], 14, "8 before this change, 6 for the 6 starters a full club took "
                         "(CAR 3, ARI 2, BAL 1)")
        # b81 RC review 3 (M15): all 14 come off the practice squads (lowest rated first); no healthy 53-man is released
        self.assertEqual(self.receipt["released_from_practice_squad"], self.receipt["released_players"])
        for row in self.new_rows():
            player = self.players[int(row["index"])]
            self.assertEqual(len(player.teams), 1, row["last"])
            self.assertGreater(player.record.get("contract_value"), 0, row["last"])
            self.assertGreater(player.record.get("contract_length"), 0, row["last"])
            self.assertEqual(player.record.get("depth_rank"), 7, row["last"])
        for row in self.new_rows():
            self.assertNotIn(row["gsis_id"], {u["gsis_id"] for u in self.doc["roster_refresh"]["unrepresented"]})

    def test_every_added_player_has_a_real_birth_date_height_and_age(self):
        # review (fizz) LOW: seven source rows have no birth date or height; none is added and the generator skips them
        for row in self.new_rows():
            record = self.players[int(row["index"])].record
            self.assertTrue(row["birth_date"], row["last"])
            self.assertTrue(60 <= record.values["height"] <= 84, (row["last"], record.values["height"]))
            self.assertTrue(1985 <= record.birth_date.year <= 2006, (row["last"], record.birth_date))
            self.assertTrue(1 <= record.values["years_pro"] <= 20, (row["last"], record.values["years_pro"]))
        missing = {"Jacob Roberts", "Dominic Richardson", "Chase Roberts", "Malik Spencer", "Sincere Brown",
                   "Connor Hulstein", "Xavier Williams"}
        self.assertFalse(missing & {r["first"] + " " + r["last"] for r in self.doc["roster_refresh"]["players"]})

    def test_the_unrepresented_list_keeps_the_rest(self):
        left = [u for u in self.doc["roster_refresh"]["unrepresented"] if u["status"] == "RES"]
        self.assertEqual(len(left), 177 - ADDED)
        self.assertTrue(all(u["reason"] == "no native disc IR seed" for u in left))

    def test_the_22_guard_overalls_still_hold(self):
        sys.path.insert(0, str(_ROOT / "tools" / "ratings_v2"))
        from ovr import OvrEmu
        from tests.mod_editor.test_b81_wam_guards import WAM, _xbe
        if _xbe() is None:
            self.skipTest("retail executable absent")
        emu = OvrEmu(str(_xbe()))
        wrong = {}
        for name, want in WAM.items():
            first, _, last = name.partition(" ")
            hits = [p for p in self.players.values() if p.first == first and p.last == last
                    and p.record.values["position"] == 13]
            self.assertEqual(len(hits), 1, name)
            if emu.display(hits[0].record.encode(), 0) != want:
                wrong[name] = want
        self.assertEqual(wrong, {})


@unittest.skipUnless(SRC_64.is_file(), "staged 64 MB source not present")
class IrPlayers64Tests(unittest.TestCase):
    def test_the_64_follows_its_own_retail_capacity_rule(self):
        self.assertEqual(hashlib.sha256(SRC_64.read_bytes()).hexdigest(), SHA_64)
        doc = load(SRC_64)
        self.assertEqual(len(doc["roster_refresh"]["players"]), 2053)
        names = {r["first"] + " " + r["last"] for r in doc["roster_refresh"]["players"]}
        # retail capacity holds no appended record: none of the injured-reserve additions fits the 64 MB edition
        self.assertFalse({n for n, _club in STARTERS} & names)


if __name__ == "__main__":
    unittest.main()
