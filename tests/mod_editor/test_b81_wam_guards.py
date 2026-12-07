"""b81 wam-guards: THE1WAM's 22 guard overalls and Mike Onwenu in the beta 81 roster sources.

Owner ruling 12/6: "ours should be a mix of wam and our own, so wams for the players he lists, ours for the rest".
The overall pinned here is the number the game itself shows (FUN_00246d90 of the retail executable under Unicorn,
tools/ratings_v2/ovr.py), read from the roster the BUILD writes from the staged document (release_contracts.written_body),
not from the document's own fields. 100 is not possible (ratings stop at 99), so WAM's 100s are 99.

The staged sources live outside the repository (the integrator copies them into v10-sources); a checkout without them, or
without the retail executable and disc, skips instead of failing. B81_WAM_RELEASE names the staged ``release`` folder.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
RELEASE = Path(os.environ.get("B81_WAM_RELEASE") or _ROOT / "B81" / "wam-guards" / "release")
SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
SHA_128 = "9a9366865e8e939b2cda4beaefe98965bcd983ecc440c2a184e4e44acaa3fb80"
SHA_64 = "05389b777eb9fa26f90c75f177fe732d28abd05a1c29b46c6666b3bb90b8b65e"
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
XBE = Path(os.environ.get("B81_STREAM_XBE", "")) if os.environ.get("B81_STREAM_XBE") else None

WAM = {"Quinn Meinerz": 99, "Quenton Nelson": 99, "Joe Thuney": 99, "Chris Lindstrom": 99, "Tyler Smith": 96,
       "Trey Smith": 94, "Kevin Dotson": 93, "Landon Dickerson": 91, "Sam Cosmi": 91, "Kevin Zeitler": 90,
       "Mike Onwenu": 90, "Robert Hunt": 89, "Damien Lewis": 89, "Peter Skoronski": 87, "Isaac Seumalo": 86,
       "Matthew Bergeron": 85, "Dominick Puni": 85, "Steve Avila": 85, "Alijah Vera-Tucker": 84, "Joe Tippmann": 83,
       "Ezra Cleveland": 82, "John Simpson": 81}
ONWENU = "00-0036198"
HAVE = SRC_128.is_file() and RETAIL.is_file()


def _xbe() -> Path | None:
    if XBE is not None and XBE.is_file():
        return XBE
    extracted = _ROOT / "extracted" / "ESPN NFL 2K5 (USA)" / "default.xbe"
    return extracted if extracted.is_file() else None


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@unittest.skipUnless(HAVE and _xbe() is not None, "staged b81 roster sources, retail disc or executable not present")
class WamGuardsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(_ROOT / "tools" / "ratings_v2"))
        from mod_editor.core import nfl2k5_roster_records as rr
        from tools.franchise_economy import release_contracts as rc
        from ovr import OvrEmu
        cls.rr = rr
        cls.doc = load(SRC_128)
        body = rc.written_body(cls.doc, 128)
        cls.built = rr.RosterDocument(body, scheme="one_pool", reference_year=2026)
        cls.players = {p.index: p for p in cls.built.players if p.pool == "primary"}
        cls.emu = OvrEmu(str(_xbe()))
        cls.rows = {int(r["index"]): r for r in cls.doc["roster_refresh"]["players"]}

    def guard(self, name: str):
        first, _, last = name.partition(" ")
        hits = [p for p in self.players.values() if p.first == first and p.last == last
                and p.record.values["position"] == 13]
        self.assertEqual(len(hits), 1, name)
        return hits[0]

    def test_the_staged_128_is_pinned(self):
        self.assertEqual(hashlib.sha256(SRC_128.read_bytes()).hexdigest(), SHA_128)

    def test_every_listed_guard_shows_the_wam_overall_in_the_built_roster(self):
        wrong = {}
        for name, want in WAM.items():
            shown = self.emu.display(self.guard(name).record.encode(), 0)
            if shown != want:
                wrong[name] = (shown, want)
        self.assertEqual(wrong, {})

    def test_only_the_four_blocking_ratings_moved_and_weights_are_untouched(self):
        moving = {"run_blocking", "pass_blocking", "strength", "agility"}
        layers = [e for e in self.doc["edits"] if "wam-guards" in (e.get("reason") or "")]
        self.assertGreaterEqual(len(layers), 12)
        for layer in layers:
            self.assertTrue(set(layer["fields"]) <= moving, layer["fields"])
        for name in WAM:
            for key in ("weight", "weight_raw", "speed", "consistency"):
                for layer in layers:
                    self.assertNotIn(key, layer["fields"])

    def test_the_other_guards_keep_their_ratings(self):
        listed = set(WAM)
        others = [p for p in self.players.values() if p.record.values["position"] == 13 and p.teams
                  and f"{p.first} {p.last}" not in listed]
        self.assertGreater(len(others), 40)
        touched = {int(e["index"]) for e in self.doc["edits"] if "wam-guards" in (e.get("reason") or "")}
        self.assertTrue(touched.isdisjoint({p.index for p in others}))

    def test_mike_onwenu_is_a_new_england_guard_on_injured_reserve_with_a_contract(self):
        row = next(r for r in self.doc["roster_refresh"]["players"] if r.get("gsis_id") == ONWENU)
        self.assertEqual((row["team"], row["status"], row["first"], row["last"], row["college"]),
                         ("NE", "RES", "Mike", "Onwenu", "Michigan"))
        self.assertEqual((row["fields"]["position"], row["fields"]["jersey"], row["birth_date"]), (13, 71, "1997-12-10"))
        self.assertEqual(row["depth_source"]["pos_abb"], "RG")
        self.assertEqual(row["depth_source"]["team"], "NE")
        self.assertNotIn(ONWENU, {u.get("gsis_id") for u in self.doc["roster_refresh"]["unrepresented"]})
        inits = [c for c in self.doc["roster_refresh"]["contract_initializations"] if c["index"] == row["index"]]
        self.assertEqual(len(inits), 1)
        self.assertIn("overthecap.com", inits[0]["source"])
        player = self.players[int(row["index"])]
        self.assertEqual(len(player.teams), 1, "Onwenu is not on a club in the written roster")
        self.assertGreater(player.record.get("contract_value"), 0)
        self.assertGreater(player.record.get("contract_length"), 0)
        self.assertEqual(player.record.get("depth_rank"), self.rr_overflow())
        self.assertEqual(self.emu.display(player.record.encode(), 0), 90)

    def rr_overflow(self) -> int:
        from mod_editor.core import nfl2k5_roster_refresh as refresh
        return refresh.OVERFLOW_DEPTH_ROW

    def test_onwenu_is_on_the_new_england_club_list(self):
        row = next(r for r in self.doc["roster_refresh"]["players"] if r.get("gsis_id") == ONWENU)
        club = self.players[int(row["index"])].teams[0]
        mates = [p for p in self.players.values() if p.teams and p.teams[0] == club]
        self.assertTrue(any(p.first == "Alijah" and p.last == "Vera-Tucker" for p in mates),
                        "Onwenu's club is not the one Vera-Tucker plays for (NE)")


@unittest.skipUnless(SRC_64.is_file() and RETAIL.is_file() and _xbe() is not None, "staged 64 MB source not present")
class WamGuards64Tests(unittest.TestCase):
    def test_the_64_is_pinned_and_its_guards_show_the_wam_overall(self):
        sys.path.insert(0, str(_ROOT / "tools" / "ratings_v2"))
        from mod_editor.core import nfl2k5_roster_records as rr
        from tools.franchise_economy import release_contracts as rc
        from ovr import OvrEmu
        self.assertEqual(hashlib.sha256(SRC_64.read_bytes()).hexdigest(), SHA_64)
        doc = load(SRC_64)
        built = rr.RosterDocument(rc.written_body(doc, 64), scheme="one_pool", reference_year=2026)
        emu = OvrEmu(str(_xbe()))
        seen, wrong = 0, {}
        for p in built.players:
            name = f"{p.first} {p.last}"
            if p.pool == "primary" and name in WAM and p.record.values["position"] == 13 and p.teams:
                seen += 1
                shown = emu.display(p.record.encode(), 0)
                if shown != WAM[name]:
                    wrong[name] = (shown, WAM[name])
        self.assertEqual(wrong, {})
        self.assertGreaterEqual(seen, 20)


if __name__ == "__main__":
    unittest.main()
