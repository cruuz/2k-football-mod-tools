"""Stock ages, season-specific numbering and the final main roster's active membership."""
import importlib.util
import os
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_roster_ages as ages, nfl2k5_roster_records as rr
from tests.nfl2k5_supersim_draft_fixture import XBE, retail_bytes, retail_roster


class NumberTests(unittest.TestCase):
    def test_season_rules_and_merged_edge_eligibility(self):
        self.assertEqual(rr.jersey_ranges(0, 2004), ((1, 19),))
        self.assertEqual(rr.jersey_ranges(1, 2021), ((1, 19),))
        self.assertEqual(rr.jersey_ranges(0, 2026), ((0, 19),))
        self.assertEqual(rr.jersey_ranges(9, 2026), ((0, 49), (80, 89)))
        self.assertEqual(rr.jersey_ranges(16, 2026, "one_pool"), ((0, 79), (90, 99)))


@unittest.skipUnless(XBE.is_file(), "retail fixtures unavailable")
class StockAgesTests(unittest.TestCase):
    def test_checked_identity_list_and_selective_idempotent_shift(self):
        body = retail_roster()
        self.assertEqual(ages._stock_fingerprints(body), ages._stock_fingerprints(None))
        doc = rr.load_body(body)
        player = doc.team_players(0)[0]
        before = player.record.values["birth_day"]
        player.record.set("birth_day", 1 if before != 1 else 2)
        edited = doc.to_body()
        shifted, receipt = ages.preserve_stock_ages(edited)
        self.assertGreater(receipt["changed"], 1600)
        self.assertEqual(edited[player.offset:player.offset+84], shifted[player.offset:player.offset+84])
        again, receipt = ages.preserve_stock_ages(shifted)
        self.assertEqual((again, receipt["changed"]), (shifted, 0))

    def test_people_off_the_clubs_and_free_agency_keep_their_real_birthdays(self):
        # The retail roster also holds ESPN personalities and celebrities with real birthdays
        # (Chris Berman 1955, Mel Kiper 1960). No franchise ever ages them, so the 2026 shift must not
        # make them 22 years younger. A modern roster also keeps stock legends only on the all-star
        # and celebrity squads; those are not clubs either.
        body = retail_roster()
        doc = rr.load_body(body, reference_year=2004)
        outside = [p for p in doc.by_pool("primary")
                   if doc.club_of(p) is None and not doc.is_free_agent(p) and p.first and p.last]
        names = {f"{p.first} {p.last}" for p in outside}
        self.assertTrue({"Chris Berman", "Mel Kiper"} <= names)
        shifted, receipt = ages.preserve_stock_ages(body)
        for p in outside:
            self.assertEqual(shifted[p.offset:p.offset + 84], body[p.offset:p.offset + 84], f"{p.first} {p.last}")
        self.assertEqual(receipt["matched"], receipt["changed"])
        moved = rr.load_body(shifted, reference_year=2004)
        clubs = [p for p in moved.by_pool("primary") if moved.club_of(p) is not None or moved.is_free_agent(p)]
        self.assertGreater(sum(1 for p in clubs if shifted[p.offset:p.offset + 84] != body[p.offset:p.offset + 84]), 1900)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "unicorn unavailable")
    def test_native_retirement_pass_matches_the_same_2004_players(self):
        from mod_editor.core import nfl2k5_progression as progression
        from tests.mod_editor.test_b780_b4_economy import _franchise
        body = retail_roster()
        shifted, _ = ages.preserve_stock_ages(body)
        payload = progression.apply(retail_bytes())[0]

        def retired(year, roster):
            machine = _franchise(payload, roster)
            machine.put(0x247AC7, year)
            machine.seed(4242)
            players = [machine.get(machine.team_base + i * 500 + 4 * j) for i in range(32)
                       for j in range(machine.uc.mem_read(machine.team_base + i * 500 + 0x11c, 1)[0])]
            machine.call(0x2BDB00, budget=350_000_000)
            base = machine.get(machine.root + 4)
            return {(p - base) // 84 for p in players if machine.uc.mem_read(p + 8, 1)[0] & 8}

        original = retired(2004, body)
        self.assertGreater(len(retired(2026, body)), 3 * len(original))
        self.assertEqual(retired(2026, shifted), original)


STANDARD_SOURCES = Path(os.environ.get("NFL2K5_B81_STANDARD_SOURCES", "") or "missing")
# b81 roster-1125 + roster-portraits (RO7, RO2, RO8, RO3): the release sources load the 11/25 refresh, 128 MB and the
# 64 MB retail-capacity fit of it, rebuilt with: RO7 (8 injured club joiners initialized and kept on IR instead of freed),
# RO2 (numeric 90xx pbp_id synced to jersey on pass 1 so replay is byte-identical), RO8 (all 180 remaining long-tail free
# agents hand-checked, 38 confirmed retired/coaching dropped -> 170 surviving), RO3 (142 real portraits in 31200..31341),
# and #48 OverTheCap contract re-fit (in-season movers charged full 2026 figure, Quenton Nelson kept as named exception).
# b81 stream-roster-logic (12/03) adds I21 college repair, I42 ratings/donors, I43 fullbacks/depth_step, I44 RB numbers,
# W6 Cam Newton (owner-named), W9 Mendoza, and re-runs the #48 contract import on the edited documents (F4); staged in
# b81/stream-roster-logic/release/ for the merge to copy into v10-sources-{128,64} at merge, after which the two
# hashes above are the lane generation's. W7 (Hunter as a CB primary) and I35 (Bowman hair, the wrong player) were
# REVERTED and are NOT in these documents: Hunter is the 11/25 WR again and idx 71 is the 11/25 row field for field.
# Fix round 12/03 (F2): the lane regenerated both documents, so these are the fix round's staged shas; the documents
# themselves are the 11/25 roster plus the lane's edits, the F4 contract re-import, Mendoza's tone byte and the F9
# young-QB growth values. Round 2 (12/03 N3 + the college audit) regenerated them once more: the reviewed halfback
# consistency map is now applied to the 40 best club halfbacks, and eight college labels wider than the 20-character
# retail ceiling take their short form (University of British Columbia -> British Columbia, ...).
RELEASE_ROSTERS = {128: ("roster-edits-b81-refresh-20261226.json",
                         "392f8bb873a387c9f1d60a3846afa515f982d4fb560577f09d01cc8365aaeced"),
                   64: ("roster-edits-b81-refresh-20261224-retail-capacity-64mb.json",
                        "226130102d0a9863cc0ea5d0d8613839a43ec882882cdc88eb824cbc5187d5d9")}
# The Lite version has the rosters of December 24. Its document is made from this 128 MB document and from no later one.
LITE_FULL = ("roster-edits-b81-refresh-20261224.json",
             "e681f6eeff6cab1095ab3e61f0a82f2e9a08ab07c97e99007bbdf553e1f08b8a")
# (club, name) of every man who joined a club of the 128 MB version after that day: Lite does not have him.
ONLY_IN_FULL = (
    ("ARI", "Trey Benson"),
    ("BAL", "David Olajiga"),
    ("BAL", "Kaimon Rucker"),
    ("BAL", "Michael Jordan"),
    ("BUF", "Shaq Thompson"),
    ("BUF", "Tre'Davious White"),
    ("CAR", "Brady Christensen"),
    ("CAR", "Chris Brazzell"),
    ("CLE", "KT Leveston"),
    ("CLE", "Kalia Davis"),
    ("DET", "Avonte Maddox"),
    ("GB", "Luke Musgrave"),
    ("GB", "Mazi Smith"),
    ("HOU", "Dylan Horton"),
    ("HOU", "Jayden Higgins"),
    ("IND", "Micheal Clemons"),
    ("IND", "Zion Logue"),
    ("JAX", "Geron Christian"),
    ("LV", "Keyron Crawford"),
    ("MIA", "Alan Herron"),
    ("MIA", "Ronnie Harrison"),
    ("MIN", "Jamal Adams"),
    ("NE", "Jack Westover"),
    ("NE", "Julian Hill"),
    ("NO", "Dillon Radunz"),
    ("NO", "Mason Tipton"),
    ("NYG", "Calvin Austin"),
    ("NYG", "Korie Black"),
    ("NYJ", "Sterling Shepard"),
    ("PHI", "Keyshawn James-Newby"),
    ("PHI", "Zion Wilson"),
    ("SEA", "Bud Clark"),
    ("SEA", "Nick Mullens"),
    ("SEA", "Terrion Arnold"),
    ("SF", "De'Zhaun Stribling"),
    ("SF", "Jake Tonges"),
    ("SF", "Ricky Pearsall"),
    ("SF", "Sam Okuayinonu"),
    ("TB", "Craig Reynolds"),
    ("TEN", "Jaylen Harrell"),
)


@unittest.skipUnless((STANDARD_SOURCES / "recipe.json").is_file(), "private release sources absent: NFL2K5_B81_STANDARD_SOURCES")
class ReleaseSourcesRosterTests(unittest.TestCase):
    def test_both_editions_load_the_december_22_roster(self):
        import hashlib, json, re
        for memory, (name, digest) in RELEASE_ROSTERS.items():
            root = STANDARD_SOURCES.parent / f"v10-sources-{memory}"
            if not (root / "recipe.json").is_file():
                continue
            with self.subTest(memory=memory):
                for document in ("recipe.json", "assets/documents/frozen-recipe.json"):
                    overrides = json.loads((root / document).read_text(encoding="utf-8"))["overrides"]
                    self.assertTrue(overrides["roster_edits"].endswith("_" + name), document)
                    self.assertIn({128: "Roster frozen December 26, 2026.", 64: "Roster frozen December 24, 2026."}[memory], overrides["notes"])
                built = json.loads((root / "SOFTDRINK-build-recipe.json").read_text(encoding="utf-8"))["overrides"]
                path = Path(built["roster_edits"])
                self.assertEqual(path.parent, root / "assets/files")
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
                plan = json.loads(path.read_text(encoding="utf-8"))["roster_refresh"]
                self.assertEqual(plan["as_of"], {128: "2026-12-26", 64: "2026-12-24"}[memory])
                cousins = next(r for r in plan["players"] if r.get("gsis_id") == "00-0029604")
                self.assertEqual((cousins["team"], cousins["status"]), ("MIN", "ACT"))
                minnesota = next(t for t in plan["teams"] if t["team"] == "MIN")
                self.assertIn(cousins["index"], minnesota["active"])
                rows = {r["index"]: r for r in plan["players"]}
                # project rule 11/25: no two men on a club share a number across the 53, the practice squad and IR. The plan
                # lists the 53 and the practice squad; which injured men stay on IR the writer decides (the 65-man list),
                # so IR is checked on the written roster: test_b780_roster1_depth_lint jersey_clashes / lint(shared_numbers=True)
                for team in plan["teams"]:
                    numbers = [rows[i]["fields"]["jersey"] for i in set(team["active"]) | set(team["reserves"])]
                    self.assertEqual(len(numbers), len(set(numbers)), team["team"])
                # Joe Mixon: Durability from
                # his real availability (2025 all season on a reserve list): 85 -> 66
                if memory == 128:   # the 64 MB fit leaves the free agents in capacity records out, Mixon and the named ones too
                    mixon = next(r for r in plan["players"] if r.get("gsis_id") == "00-0033897")
                    # 12/22: Seattle holds him on its practice squad; the Durability ruling stays
                    self.assertEqual((mixon["team"], mixon["status"], mixon["fields"]["durability"]), ("SEA", "DEV", 66))
                    # 11/25: the free agents named for the pool
                    # b81 stream-roster-logic F3 adds Cam Newton to the men named on 11/25 (W6) and gives the two H-backs
                    # their own evidence kind (I43), so the long-tail count and its snaps rule stay untouched.
                    named = {r["source_name"] for r in plan["players"] if (r.get("evidence") or {}).get("kind")
                             == "owner_named_default_free_agent"}
                    self.assertEqual(named, {"Johnny Manziel", "Robert Griffin III", "Derek Carr", "Teddy Bridgewater",
                                             "Blake Bortles", "Tim Tebow", "Allen Hurns", "PJ Walker", "Hakeem Butler",
                                             "Cam Newton"})
                    self.assertTrue(all(r["index"] in plan["free_agents"] for r in plan["players"]
                                        if r.get("source_name") in named))
                    fullbacks = {r["source_name"] for r in plan["players"] if (r.get("evidence") or {}).get("kind")
                                 == "b81_i43_fullback"}
                    self.assertEqual(fullbacks, {"Zander Horvath", "Clint Ratkovich"})
                    # project rule 11/25 (option A, tightened after review + RO8 hand-check of all 180 remaining men):
                    # 38 confirmed retirees / coaches dropped -> 170 surviving real unsigned veterans with NFL snaps >= 2023
                    tail = [r for r in plan["players"] if (r.get("evidence") or {}).get("kind") == "long_tail_unsigned_veteran"]
                    self.assertEqual(len(tail), 170)
                    # 12/22: a few of them have signed since; only the unsigned ones stay in the free-agent pool
                    for r in tail:
                        self.assertEqual(r["index"] in plan["free_agents"], r["status"] in ("UFA", "CUT"), r["source_name"])
                    self.assertTrue(all(r["evidence"]["last_nfl_snaps_season"] >= 2023 for r in tail))
                    all_gsis = {r.get("gsis_id") for r in plan["players"]}
                    for dropped in ("00-0032165", "00-0032144", "00-0026625", "00-0031288",
                                    "00-0034785", "00-0031260", "00-0032197", "00-0033052"):
                        self.assertNotIn(dropped, all_gsis)
                    # RO7: all 8 injured joiners carry contract initializers so the writer keeps them on club IR
                    init_indices = {c["index"] for c in plan["contract_initializations"]}
                    ro7_expected = {
                        "00-0034613": "CIN",  # Tanner Hudson
                        "00-0036356": "CAR",  # Isaiah Simmons
                        "00-0040212": "LAC",  # Branson Taylor
                        "00-0038440": "CHI",  # Zavier Scott
                        "00-0037297": "DET",  # Cade Mays
                        "00-0034775": "SF",   # Christian Kirk
                        "00-0033955": "WAS",  # Jeremy McNichols
                    }
                    by_gsis_row = {r["gsis_id"]: r for r in plan["players"] if r.get("gsis_id")}
                    for gid, club in ro7_expected.items():
                        self.assertIn(gid, by_gsis_row, gid)
                        self.assertEqual((by_gsis_row[gid]["team"], by_gsis_row[gid]["status"]), (club, "RES"), gid)
                        self.assertIn(by_gsis_row[gid]["index"], init_indices, gid)
                    self.assertEqual(by_gsis_row["00-0041415"]["status"], "CUT")   # Dean Connors, released since 11/25
                    # review S4: no row's evidence names the owner (the added rows point to neutral top-level notes; the
                    # 10/22 depth row for Colin Kaepernick was neutralized too)
                    self.assertNotIn("No" "ah", json.dumps([r.get("evidence") for r in plan["players"]]))
                # project rule 11/25: Daniel Carlson is Miami's kicker on the 53; the released Zane Gonzalez is not
                miami = next(t for t in plan["teams"] if t["team"] == "MIA")
                carlson = next(r for r in plan["players"] if r.get("gsis_id") == "00-0034161")
                self.assertIn(carlson["index"], miami["active"])
                self.assertEqual(miami["specialists"]["k"], carlson["index"])
                gonzalez = next((r for r in plan["players"] if r.get("gsis_id") == "00-0033862"), None)
                self.assertTrue(gonzalez is None or gonzalez["index"] not in miami["active"] + miami["reserves"])
                # project rule 11/25: the ratings-2026 step names this edition's records and no personal name (the 64 MB fit
                # had carried the 128 MB list: two players it does not carry and Jordan Mason under his 128 MB index)
                document = json.loads(path.read_text(encoding="utf-8"))
                step = document["reviewed_ratings_2026_step"]
                self.assertNotIn("No" "ah", step["request"])
                # review round 2: the shipped document names nobody of the project; the name is fine as a player's name
                def strings(node):
                    if isinstance(node, dict):
                        for key, value in node.items():
                            yield key
                            yield from strings(value)
                    elif isinstance(node, list):
                        for value in node:
                            yield from strings(value)
                    elif isinstance(node, str):
                        yield node
                named = re.compile(r"No" r"ah( [A-Z][\w'.-]+( (Jr\.|Sr\.|II|III|IV))?)?")
                self.assertEqual([text for text in strings(document) if "No" "ah" in text and not named.fullmatch(text)], [])
                by_gsis = {r["gsis_id"]: r["index"] for r in plan["players"] if r.get("gsis_id")}
                for change in step["changes"]:
                    if change["gsis_id"] in by_gsis:
                        self.assertEqual(change["index"], by_gsis[change["gsis_id"]], change["player"])
                absent = sorted(item.split(" (")[0] for item in step["skipped_absent"])
                self.assertEqual(absent, [] if memory == 128 else
                                 ["Ja'Kobi Lane run_route", "Jordan Mason break_tackle", "Omar Cooper break_tackle",
                                  "Omar Cooper catch"])
                self.assertEqual(len(step["changes"]), step["changed"])
                self.assertEqual(step["changed"], 354 - len(absent))
                if memory == 64:
                    # the fit's re-address (its own gate) leaves the newest of the refresh's signed depth rows out of the
                    # retail-capacity edition: MIN's 2026 signing Jordan Mason (the 128's index 3164), so his break_tackle
                    # change is skipped there (fix round F5, recorded in the document's skipped_absent)
                    self.assertFalse({c["player"] for c in step["changes"]}
                                     & {"Omar Cooper", "Ja'Kobi Lane", "Jordan Mason"})


RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "") or "missing")
CLASS_SIZE = 450       # tools/franchise_economy/runtime.c CLASS_SIZE / MIN_CLASS: the free records a generated class takes


@unittest.skipUnless((STANDARD_SOURCES / "recipe.json").is_file() and RETAIL_XISO.is_file(),
                     "private release sources (NFL2K5_B81_STANDARD_SOURCES) or the retail XISO absent")
class ReleaseRosterCapacityTests(unittest.TestCase):
    """b81 roster-1125 (review S5): the free agents the 11/25 roster adds use capacity records, which come out of the
    records a draft class takes. Written the way a build writes it on a user's retail dump, the 128 MB roster still
    leaves a whole first class free (the disc's 380-record window plus the appended class records)."""

    def test_the_first_draft_class_keeps_its_450_records(self):
        import json
        from mod_editor.core import nfl2k5_roster_arena as arena, nfl2k5_roster_refresh as refresh
        from tests.mod_editor.test_b780_m64b_console_memory import users_dump_base
        name, _digest = RELEASE_ROSTERS[128]
        path = STANDARD_SOURCES.parent / "v10-sources-128" / "assets/files"
        document = json.loads(next(path.glob("*_" + name)).read_text(encoding="utf-8"))
        records = document["free_agent_capacity"]["records"]
        grown, _ = arena.migrate(users_dump_base(document), reserves_16=False, capacity_records=records)
        out, receipt = refresh.apply_body(grown, document["roster_refresh"])
        # RO7: every club IR player (including all 8 injured joiners) rejoins his club on IR (0 freed)
        self.assertEqual(receipt["injured_reserve"]["to_free_agents"], 0)
        # b81 wam-guards (12/06): 162 + Mike Onwenu (NE, IR since before the 11/03 pull; no record until then);
        # b81 ir-players (12/06): + the 24 injured-reserve starters the capacity allows
        self.assertEqual(receipt["injured_reserve"]["rejoined"], 245)   # the 12/24 injuries
        # RO2: replay is byte-for-byte idempotent (0 pbp_id or field drift on pass 2)
        self.assertEqual(refresh.apply_body(out, document["roster_refresh"])[0], out)
        # RO3: all 170 long-tail free agents and every listed real portrait resolve cleanly
        from mod_editor.core import nfl2k5_real_portraits as rp
        doc_view = rr.RosterDocument(out, scheme="one_pool", reference_year=2026)
        pplan = rp.plan_assignments(doc_view)
        self.assertEqual(pplan["missing"], ["Rondale Moore", "Dakoda Shepley", "Casey Toohill", "Khalil Davis", "Marshawn Kneeland",
                                            "Jon Feliciano", "Shaquil Barrett", "AJ McCarron"])   # only earlier rosters hold them
        self.assertEqual(pplan["ambiguous"], [])
        # permanent (12/22): no club man without a picture, so a later trade or signing leaves no gap
        from tools.b81 import b81_portrait_gate as gate
        self.assertEqual(gate.without_picture(doc_view), [])
        summary = doc_view.summary()
        free_for_a_class = summary["draft_slots"] + summary["draft_capacity"]
        self.assertEqual(summary["draft_slots"], 380)
        self.assertGreaterEqual(free_for_a_class, CLASS_SIZE)
        # the appended class records: the 4,096-record table less the records the capacity growth makes primary
        self.assertEqual(free_for_a_class, 380 + arena.CAPACITY_PRIMARY_LIMIT - document["free_agent_capacity"]["final_primary"])


MOD = Path(os.environ.get("NFL2K5_V09_XISO", ""))


@unittest.skipUnless(MOD.is_file(), "released v0.9 image unavailable")
class ShippedRosterTests(unittest.TestCase):
    def test_expected_ir_membership_draft_capacity_and_transaction_survive_reopen(self):
        doc = rr.load_image(MOD)
        self.assertTrue(doc.modern_ir)
        self.assertEqual(doc.base_year, 2026)
        self.assertEqual([doc.active_count(i) for i in range(32)], [53] * 32)
        self.assertEqual(sum(doc.projected_ir_count(i) for i in range(32)), 119)
        self.assertEqual({p.offset for p in doc.group_players("free_agent")}, set(doc.free_agents))
        self.assertEqual([doc.summary()[name] for name in ("draft_class", "draft_slots", "draft_capacity")],
                         [0, 380, 746])
        packers = next(t for t in doc.teams if t.abbreviation == "GB")
        player = next(p for p in doc.team_players(packers.index) if not p.record.values["unknown_20_high"] & 0x200)
        slot = packers.slots.index(player.offset)
        doc.release(player, packers.index)
        self.assertEqual(doc.active_count(packers.index), 52)
        doc.sign(player, packers.index, slot=slot)
        saved = rr.RosterDocument(doc.to_body(), base_year=2026, modern_ir=True)
        self.assertEqual((len(saved.teams[packers.index].slots), saved.active_count(packers.index)), (62, 53))
        findings = rr.validate_membership(saved)
        self.assertFalse(any(f["check"] in ("roster size", "duplicate jersey") for f in findings))
        active = [p for p in saved.team_players(packers.index) if p.offset not in saved.projected_ir_players(packers.index)]
        active[0].record.set("jersey", active[1].record.values["jersey"])
        self.assertTrue(any(f["check"] == "duplicate jersey" and f["player"] == packers.display
                            for f in rr.validate_membership(saved)))


if __name__ == "__main__":
    unittest.main()
