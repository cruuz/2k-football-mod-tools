"""Classic teams in Quick Game (job ct1, Noah 2026-10-17). EXPERIMENTAL / UNWITNESSED: offline evidence only.

Data, helper code and Quick Game variant tests run anywhere. The native Team Select tests need the private retail
extraction (NFL2K5_RETAIL_EXTRACTION) and skip without it.
"""
from __future__ import annotations

import csv
import io
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "tests", ROOT / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from mod_editor.core import nfl2k5_classic_teams as ct  # noqa: E402
from mod_editor.core import nfl2k5_espn25_more_moments as mm  # noqa: E402
from mod_editor.core import nfl2k5_historic_teams_quick_game as h1  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402

NOAH = {"titans_2019", "giants_2016", "giants_2022", "browns_2020", "buccaneers_2020", "colts_2014", "chargers_2006",
        "eagles_2017", "lions_2008", "browns_2017"}


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ct.Data.load()

    def test_twenty_five_team_seasons_within_the_identity_and_list_ceilings(self):
        self.assertEqual(len(self.data.teams), 25)
        self.assertLessEqual(len(self.data.teams), len(ct.IDENTITIES))
        self.assertLessEqual(len(self.data.teams), ct.MAX_ROWS)
        self.assertTrue(NOAH <= set(self.data.teams), "Noah's 10/17 picks")
        seasons = [self.data.teams[k]["season"] for k in self.data.order()]
        self.assertEqual(seasons, sorted(seasons))
        self.assertTrue(all(2005 <= s <= 2025 for s in seasons))

    def test_seamen_2006_matches_the_video_roster(self):
        key = "seamen_2006"
        self.assertIn(key, self.data.teams)
        self.assertEqual((self.data.teams[key]["city"], self.data.teams[key]["nickname"]), ("Sarasota", "Seamen"))
        rows = self.data.rosters[key]
        by_name = {f"{r['first']} {r['last']}": r for r in rows}
        bus = by_name["Bus Jibber"]
        self.assertEqual((bus["position"], bus["jersey"], bus["weight"]), ("QB", "1", "405"))  # 2K5's byte limit
        self.assertEqual((bus["speed"], bus["strength"], bus["agility"], bus["pass_arm_strength"]), ("97", "99", "98", "97"))
        self.assertEqual((bus["pass_accuracy"], bus["consistency"]), ("66", "50"))  # Finale 60:00-60:17
        peter = by_name["John Mike Peter"]
        self.assertEqual((peter["position"], peter["catch"], peter["speed"]), ("TE", "77", "61"))
        # the latest 2006 roster (Finale 0:59:51-1:02:00), not the week-one 53
        finals = {"Rohan Davey": ("QB", 76), "Aveion Cason": ("HB", 72), "J.D. Runnels": ("FB", 85),
                  "Az-Zahir Hakim": ("WR", 76), "Antonio Brown": ("WR", 65), "Ron Dixon": ("WR", 72),
                  "Patrick Johnson": ("WR", 70), "Boo Williams": ("TE", 76), "Ryan Young": ("T", 85),
                  "Matt Stinchcomb": ("G", 83), "Ron Stone": ("G", 85), "Tom Nutten": ("C", 82),
                  "Jason Fisk": ("DT", 86), "Edward Jasper": ("DT", 83), "Rocky Calmus": ("OLB", 82),
                  "James Anderson": ("OLB", 68), "Ronald McKinnon": ("ILB", 84), "DeMario Minter": ("CB", 76),
                  "Jason Bell": ("CB", 68), "Kevin House": ("CB", 68), "Garnell Wilds": ("CB", 67),
                  "Pat Watkins": ("FS", 79), "Eric Smith": ("FS", 63), "Greg Blue": ("SS", 77),
                  "Joseph Jefferson": ("SS", 76), "Stephen Gostkowski": ("K", 75), "Rodney Williams": ("P", 77)}
        manifest = json.loads((ct.DATA_DIR / "manifest.json").read_text())["teams"][key]
        shown = {p["name"]: (p["position"], p["video_overall"]) for p in manifest["players"]}
        for name, value in finals.items():
            self.assertEqual(shown[name], value, name)
            self.assertEqual(by_name[name]["position"], value[0], name)
        self.assertEqual(len({r["jersey"] for r in rows}), 53)
        self.assertNotIn("G. Wilson", by_name)     # the two 2K5 53-man omissions
        self.assertNotIn("J. Spielman", by_name)

    def test_the_seamen_cards_are_authored(self):
        from mod_editor.core import nfl2k5_classic_art as art
        from mod_editor.core import nfl2k5_historic_styles as hs
        if _main_roster() is None:
            self.skipTest("private retail roster archive is absent")
        from tests.nfl2k5_supersim_draft_fixture import XBE
        kit = ct.authored_kits()["kits"][0]
        self.assertEqual(set(kit["card_art"]), {"logo", "logo_s", "helm_h", "helm_a", "unif_h", "unif_a",
                                                "mini_h", "mini_a", "flipchip"})
        with hs.Source(XBE.parent) as src:
            rec = src.get(identity=hs.AGGREGATES[0]["record"])
            cdf = src.get(identity=hs.AGGREGATES[0]["cdf"])
            slot = hs.member_slot(rec, cdf, "logo_14_0")
        authored, receipt = art.authored_slot(slot, "logo", "logo.png", "logo_14_14")
        self.assertEqual(receipt["size"], [256, 256])
        self.assertEqual(hs.slot_name(authored), "logo_14_14")
        self.assertEqual(len(authored), len(slot))
        self.assertNotEqual(authored, slot)

    def test_the_seamen_field_art_fits_the_retail_venue(self):
        from mod_editor.core import nfl2k5_classic_field as field
        from mod_editor.core import nfl2k5_historic_styles as hs
        if _main_roster() is None:
            self.skipTest("private retail roster archive is absent")
        from tests.nfl2k5_supersim_draft_fixture import XBE
        with hs.Source(XBE.parent) as src:
            retail = src.get("s48dd.iff")
        authored, receipt = field.authored(retail)
        self.assertEqual(receipt["cap"], 256)
        self.assertEqual(len(authored), len(retail))
        self.assertNotEqual(authored, retail)
        self.assertEqual(field.BUNDLES, tuple(f"s48{tod}{weather}.iff" for tod in "dan" for weather in "drs"))

    def test_the_bus_face_patch_ships_the_authored_four_spans(self):
        import json
        from pathlib import Path
        doc = json.loads((ct.DATA_DIR / "face/patch.json").read_text())
        self.assertEqual(doc["schema"], "nfl2k5_classic_face_patch/v1")
        self.assertEqual(doc["face_id"], 304)
        self.assertEqual({(t["kind"], t.get("family")) for t in doc["targets"]},
                         {("live_face", "f"), ("live_face", "h"), ("live_face", "n"), ("player_portrait", None)})
        for row in doc["targets"]:
            span = (ct.DATA_DIR / "face" / row["span_file"]).read_bytes()
            self.assertEqual(len(span), row["size"])
            self.assertEqual(len(row["replacement_sha256"]), 64)

    def test_the_seamen_authored_kit_is_the_video_look(self):
        doc = ct.authored_kits()
        self.assertEqual([k["id"] for k in doc["kits"]], ["K14"])
        kit = doc["kits"][0]
        self.assertEqual((kit["team"], kit["code"], kit["style"]), ("MIA", "14", 14))
        self.assertEqual(set(kit["sides"]), {"H", "A"})
        self.assertEqual(kit["cards"]["H"], "14H0")
        self.assertEqual(kit["sides"]["H"]["base"], "14H0")
        self.assertEqual(kit["sides"]["A"]["base"], "14A0")
        self.assertEqual(kit["sides"]["H"]["chunks"]["2"], "14A0")     # green pants at home
        self.assertEqual(kit["sides"]["A"]["chunks"]["2"], "14H0")     # white pants away
        # b778 ss2: the helmets are the donor's own white shells (no Browns shell); every colour is the video's
        self.assertNotIn("11", kit["sides"]["H"]["chunks"])
        self.assertNotIn("12", kit["sides"]["A"]["chunks"])
        colours = {m["to"] for s in "HA" for row in kit["sides"][s]["art"] if row["kind"] == "palette_map"
                   for m in row["map"]}
        self.assertIn("#009284", colours)           # the Information screen's primary colour swatch
        self.assertNotIn("#10B984", colours)        # ss1's mint, not in the video
        self.assertEqual(kit["sides"]["H"]["unif_colours"][0], "#009284")      # teal facemask
        for s in "HA":
            self.assertFalse([r for r in kit["sides"][s]["art"] if r["kind"] == "palette"],
                             "the ss1 helmet-digit palette rows do not apply to the released-disc donors")

    def test_the_seamen_kit_is_what_the_authoring_tool_writes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ss2_kit", ct.ROOT / "tools/b77/ss2_kit.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.assertEqual(tool.main(["--check"]), 0, "kits.json differs from tools/b77/ss2_kit.py output")

    def test_the_seamen_helmets_carry_the_anchor_on_both_decal_islands(self):
        kit = ct.authored_kits()["kits"][0]
        for s in "HA":
            for row in kit["sides"][s]["art"]:
                if row["kind"] == "txtr" and row["texture"] in ("helmet00", "helmet02"):
                    polys = [op for op in row["ops"] if op["op"] == "multipoly" and op["color"] == "#02A081"]
                    self.assertEqual(len(polys), 2, "one anchor body per side of the shell")
                    centres = sorted((sum(p[1] for p in op["polys"][0]) / len(op["polys"][0])) for op in polys)
                    self.assertLess(centres[0], 128)      # upper island (the player's right side)
                    self.assertGreater(centres[1], 128)   # lower island
        words = ct.authored_kits()["kits"][0]["sides"]["H"]["unif_colours"]
        from mod_editor.core import nfl2k5_classic_kit_art as art
        self.assertEqual(art.unif_words(words), bytes((0x84, 0x92, 0x00, 255, 0x84, 0x92, 0x00, 255)))
        self.assertEqual(ct.authored_kits()["kits"][0]["sides"]["H"]["atlas"]["ops"][0]["op"], "remap")

    def test_the_seamen_helmet_anchor_fills_the_side_logo_place(self):
        """b81-seamen: the same anchor art, scaled
        to the height of the logo the donor shell carries on each side (the 2026 Dolphins mark, 51 texels: 38..108 x
        48..98 and 38..108 x 157..207 on helmet02 of the v0.10 14H0) and centred where it sits, (73, 73) and (73, 182);
        it was 33 texels at (72, 72) and (72, 182). Every anchor texel stays inside the painted-out decal island."""
        import importlib.util
        import numpy as np
        spec = importlib.util.spec_from_file_location("ss2_art", ct.ROOT / "tools/b77/ss2_art.py")
        art = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(art)
        unit = np.asarray(art.anchor_polys(0, 0, 1.0)["ink"][0])
        kit = ct.authored_kits()["kits"][0]
        for s in "HA":
            for row in kit["sides"][s]["art"]:
                if row["kind"] != "txtr" or row["texture"] not in ("helmet00", "helmet02"):
                    continue
                ops = row["ops"]
                inks = [ops[i] for i in range(len(ops) - 1) if ops[i]["op"] == "multipoly"
                        and ops[i]["color"] == "#04201C" and ops[i + 1]["color"] == "#02A081"]
                self.assertEqual(len(inks), 2, (s, row["texture"]))
                islands = sorted(op["points"] for op in ops if op.get("note", "").startswith("donor dolphin"))
                for ink, centre, flip in zip(sorted(inks, key=lambda op: op["polys"][0][0][1]), ((73, 73), (73, 182)),
                                             (-1, 1)):
                    pts = np.asarray(ink["polys"][0])
                    lo, hi = pts.min(0), pts.max(0)
                    self.assertAlmostEqual(hi[1] - lo[1], 51, delta=0.05)
                    self.assertTrue(np.allclose((lo + hi) / 2, centre, atol=0.05), ((lo + hi) / 2, centre))
                    # the same art: the old silhouette scaled (and turned for the upper island)
                    self.assertTrue(np.allclose((pts - centre) / 51 * flip, unit, atol=0.01))
                    box = next(b for b in islands if b[0][1] <= lo[1] and hi[1] <= b[2][1])
                    self.assertTrue(box[0][0] <= lo[0] and hi[0] <= box[1][0])

    def test_the_seamen_far_sheet_is_drawn_whatever_the_donor_holds(self):
        """b81-seamen: the 11/20 build kept the 2026 Dolphins far-player sheet on both Seamen kits (its 14H0/14A0 sheet,
        repaired by the sideline step, was not a pinned stock piece), so every player past the near cameras wore the
        Dolphins' aqua, orange stripe and helmet and sleeve dolphins. The Seamen far sheet is the kit's own look
        (own_look, with every art row): it draws on whatever pieces the donor holds, and no stock hash is looked up."""
        from mod_editor.core import nfl2k5_moment_kits as mk
        kit = ct.authored_kits()["kits"][0]
        for s in "HA":
            self.assertIs(kit["sides"][s].get("own_look"), True)
            self.assertTrue(mk.own_look(kit["sides"][s]))
        self.assertEqual(mk.stock_needs(ct.authored_kits()), {})        # no stock piece is looked up for them
        judged = [r for r in mk.judged_rows(ct.authored_kits()) if r["kind"] in ("tset", "txtr", "atlas")]
        self.assertTrue(judged and all(r["runs_on_user_art"] for r in judged))
        self.assertFalse(any(mk.own_look(side) for k in mk.document()["kits"] for side in k["sides"].values()))

    def test_the_seamen_logo_art_is_the_video_card(self):
        from PIL import Image
        import numpy as np
        logo = np.asarray(Image.open(ct.DATA_DIR / "cards/logo.png").convert("RGBA"))
        self.assertEqual(logo.shape, (256, 256, 4))
        self.assertTrue((logo[..., 3] == 255).all())          # the card is opaque, as in the episodes
        fill = np.all(np.abs(logo[..., :3].astype(int) - (2, 160, 129)) <= 6, axis=2).mean()
        self.assertGreater(fill, 0.08)                         # the anchor's teal body
        self.assertGreater(logo[..., 1].astype(int).mean(), logo[..., 0].astype(int).mean() + 40)
        centre = np.asarray(Image.open(ct.DATA_DIR / "field/center_logo.png").convert("RGBA"))
        self.assertEqual(centre[0, 0, 3], 0)                   # transparent turf around the midfield anchor
        self.assertGreater(centre[..., 3].mean(), 40)
        for name, size in (("cards/logo_s.png", 64), ("cards/mini_h.png", 64), ("cards/mini_a.png", 64),
                           ("cards/helm_h.png", 256), ("cards/unif_a.png", 256), ("field/endzone_N.png", (768, 128))):
            want = (size, size) if isinstance(size, int) else size
            with Image.open(ct.DATA_DIR / name) as image:
                self.assertEqual(image.size, want, name)

    def test_no_classic_team_duplicates_an_anniversary_team_season(self):
        moments = mm.Data.load()
        # The one deliberate exception: Noah asked for the 2017 Eagles with Wentz AND Foles (the season roster, week
        # 13); the Anniversary team is the Super Bowl LII game roster (Wentz on injured reserve). Distinct files.
        self.assertEqual(set(self.data.teams) & set(moments.teams), {"eagles_2017"})
        self.assertNotEqual(self.data.filename("eagles_2017"), mm.table_entries(moments)[
            [k for k, *_r in mm.table_entries(moments)].index("eagles_2017")][1])
        retail = {(d["selector"], d["year"]) for d in ct._descriptors(_main_roster())} if _main_roster() else set()
        self.assertFalse({(t["selector"], t["season"]) for t in self.data.teams.values()} & retail)

    def test_every_roster_is_53_with_starters_and_the_m1_contract_minimums(self):
        minimums = {"QB": 2, "K": 1, "P": 1, "WR": 4, "HB": 2, "FB": 1, "TE": 2, "T": 2, "G": 2, "C": 1, "DE": 2,
                    "DT": 2, "CB": 3, "FS": 1, "SS": 1}
        for key in self.data.order():
            rows = self.data.rosters[key]
            counts = {}
            for row in rows:
                counts[row["position"]] = counts.get(row["position"], 0) + 1
                self.assertTrue(1 <= int(row["jersey"]) <= 99)
                self.assertTrue(150 <= int(row["weight"]) <= 405)
            for position, need in minimums.items():
                self.assertGreaterEqual(counts.get(position, 0), need, f"{key} {position}")
            self.assertGreaterEqual(counts.get("OLB", 0) + counts.get("ILB", 0), 3, key)
            for position in counts:
                self.assertEqual(sorted(int(r["depth"]) for r in rows if r["position"] == position),
                                 list(range(1, counts[position] + 1)), f"{key} {position} depth")

    def test_noah_named_players_start(self):
        def starter(key, last, position):
            return any(r["last"] == last and r["position"] == position and int(r["depth"]) <= 3
                       for r in self.data.rosters[key])
        self.assertTrue(starter("titans_2019", "Tannehill", "QB") and starter("titans_2019", "Henry", "HB")
                        and starter("titans_2019", "Brown", "WR"))
        self.assertTrue(starter("browns_2020", "Mayfield", "QB") and starter("browns_2020", "Landry", "WR")
                        and starter("browns_2020", "Beckham Jr.", "WR"))
        self.assertTrue(starter("buccaneers_2020", "Brady", "QB"))
        self.assertTrue(starter("colts_2014", "Luck", "QB"))
        self.assertTrue(starter("chargers_2006", "Rivers", "QB"))
        qbs = [r["last"] for r in self.data.rosters["eagles_2017"] if r["position"] == "QB"]
        self.assertIn("Wentz", qbs)
        self.assertIn("Foles", qbs)

    def test_every_player_has_a_sourced_appearance_row(self):
        allowed = ("headshot_review", "headshot_2026", "retail_2004", "photo_review", "public_record",
                   "retail_historic_same_season", "v0.4 main roster", "none")
        for key in self.data.order():
            for look in self.data.appearance[key]:
                self.assertTrue(look["source"].startswith(allowed), look)
                if look["source"].startswith("none"):
                    self.assertIsNone(look["tone"])
                else:
                    self.assertIn(look["tone"], range(6))

    def test_the_seamen_named_stars_are_authored(self):
        """b81-seamen: Bus Jibber carries the star, the top tier and every stored right-stick move; John Mike Peter the
        star only. Their ratings stay the videos' (the star does not come from the 90-overall rule)."""
        tags = {t["name"]: t for t in self.data.presentation["seamen_2006"]["players"]}
        self.assertEqual(set(tags), {"Bus Jibber", "John Mike Peter"})
        bus, peter = tags["Bus Jibber"], tags["John Mike Peter"]
        self.assertIs(bus["star"], True)
        from mod_editor.core import nfl2k5_roster_records as rr
        self.assertEqual(rr.ABILITY_TIERS[bus["ability_tier"]], "X-Factor")
        self.assertEqual(bus["ability_tier"], len(rr.ABILITY_TIERS) - 1)       # the highest tier
        self.assertEqual(set(bus["abilities"]), set(ct.RIGHT_STICK_ABILITIES))
        self.assertEqual(set(ct.RIGHT_STICK_ABILITIES), {"right_stick_moves", "juke", "spin", "truck", "hurdle",
                                                          "stiff_arm"})
        self.assertEqual({k for k in peter if k != "why"}, {"name", "star"})
        self.assertIs(peter["star"], True)
        for key, row in self.data.presentation.items():
            if key != "seamen_2006":
                self.assertNotIn("players", row, key)

    def test_player_tags_refuse_what_the_record_cannot_hold(self):
        import copy
        bad = [({"name": "Nobody Here", "star": True}, "names no player"),
               ({"name": "Bus Jibber", "abilities": ["right_stick_moves"]}, "capacity"),
               ({"name": "Bus Jibber", "ability_tier": 2, "abilities": list(ct.RIGHT_STICK_ABILITIES)}, "capacity"),
               ({"name": "Bus Jibber", "ability_tier": 3, "abilities": ["moonwalk"]}, "unknown ability"),
               ({"name": "Bus Jibber", "ability_tier": 4}, "tier"),
               ({"name": "Bus Jibber", "star": 1}, "star"),
               ({"name": "Bus Jibber", "colour": "teal"}, "fields")]
        for tag, words in bad:
            data = copy.deepcopy(self.data)
            data.presentation["seamen_2006"]["players"] = [tag]
            with self.subTest(tag=tag), self.assertRaisesRegex(ct.ClassicTeamsError, words):
                data.validate()

    def test_kits_reuse_existing_styles_and_stadiums_are_franchise_rows(self):
        for key, row in self.data.presentation.items():
            self.assertIn(row["kit_quality"], ("match", "close", "stand-in"))
            if isinstance(row["kit"], dict):
                self.assertIn(row["kit"]["fallback"], ("retail", "modern"))
            self.assertEqual(row["stadium"], "franchise")


class HelperCodeTests(unittest.TestCase):
    def test_layout_and_list_length(self):
        code = ct.helper_code(0x1509E70, moment_table=0x14DE450, moment_count=50,
                              rows=[(2019, 8, 68), (2016, 8, 40)], default_fmt=ct.FMT_FILE)
        self.assertEqual(len(code), ct.RO_SIZE)
        self.assertEqual(code[0], 0xB8)                                    # total: mov eax, the list length
        self.assertEqual(struct.unpack_from("<I", code, 1)[0], 75 + 50 + 2)
        self.assertEqual(code[ct.ROWS_OFFSET:ct.ROWS_OFFSET + 8], struct.pack("<HBBHBB", 2019, 8, 68, 2016, 8, 40))
        self.assertEqual(code[ct.ROWS_OFFSET + 8:], bytes(ct.RO_SIZE - ct.ROWS_OFFSET - 8))
        # every entry point the Quick Game variant calls holds code, at the offsets the variant uses
        self.assertEqual(h1.CLASSIC_ENTRIES, dict(total=ct.OFF_TOTAL, cmp_total=ct.OFF_CMP_TOTAL, entry=ct.OFF_SORTED,
                                                  fmt=ct.OFF_FMT))
        for entry in h1.CLASSIC_ENTRIES.values():
            self.assertNotEqual(code[entry], 0xCC)

    def test_helper_block_fits_the_all_owner_union(self):
        # sm1: the union's read-only pages are nearly full: the classic block may grow 16 bytes at most (a synthetic
        # 16-byte constant is kept in the scale-out tests).
        self.assertEqual(ct.RO_SIZE, 288)
        self.assertEqual(ct.ROWS_OFFSET + 4 * ct.MAX_ROWS, 280)
        self.assertLessEqual(ct.ROWS_OFFSET + 4 * ct.MAX_ROWS, ct.RO_SIZE)
        self.assertEqual(ct.MAX_ROWS, len(ct.IDENTITIES))
        self.assertEqual(ct.IDENTITIES, tuple([*range(226, 250), 252]))
        self.assertFalse({250, 251} & set(ct.IDENTITIES), "the two created teams keep their identities")
        self.assertEqual(len(ct.Data.load().teams), ct.MAX_ROWS)
        rows = [a for a in space._scale_allocations(space.dormant_union()) if a["owner"] == ct.OWNER]
        self.assertEqual([(r["kind"], r["size"]) for r in rows], [("read_only", ct.RO_SIZE)])
        rest = [r for r in space.dormant_union() if r[0] != ct.OWNER]
        space._scale_allocations(sorted(rest + [(ct.OWNER, "read_only", ct.RO_SIZE + 16, 16)]))
        # b778-xs1: one more byte than the v3 read-only run holds puts the whole block in the v4 pool instead
        bigger = [a for a in space._scale_allocations(sorted(rest + [(ct.OWNER, "read_only", ct.RO_SIZE + 32, 16)]))
                  if a["owner"] == ct.OWNER]
        self.assertEqual([(a["size"], a["va"] >= space.POOL_VA) for a in bigger], [(ct.RO_SIZE + 32, True)])
        # the budget fixture the other owners' tests read
        fixture = json.loads((ROOT / "tests/fixtures/nfl2k5_allocator_beta62_requests.json").read_text())
        self.assertIn([ct.OWNER, "read_only", ct.RO_SIZE, 16], fixture)

    def test_sorted_entry_layout_is_contiguous_and_the_body_is_unchanged(self):
        self.assertEqual(ct.OFF_TOTAL + 6, ct.OFF_CMP_TOTAL)
        self.assertEqual(ct.OFF_CMP_TOTAL + 6, ct.OFF_FMT)
        self.assertEqual(ct.OFF_FMT + 27, ct.OFF_KEY)
        self.assertEqual(ct.OFF_KEY + 23, ct.OFF_SORTED)
        self.assertEqual(len(ct._SORT_CODE), ct.OFF_BODY - ct.OFF_KEY)
        self.assertEqual(ct.OFF_BODY + 64, ct.ROWS_OFFSET)
        code = ct.helper_code(0x1509E70, moment_table=0x14DE450, moment_count=50, rows=[(2019, 8, 68)],
                              default_fmt=ct.FMT_FILE)
        self.assertEqual(code[ct.OFF_BODY:ct.OFF_BODY + 9], bytes.fromhex("8b0d1829b7003b4158"))   # mov ecx,[root]; cmp eax,[ecx+58h]
        # the key function calls the body, and the ranking loop ends by falling into it
        key = ct.OFF_KEY
        self.assertEqual(code[key], 0xE8)
        self.assertEqual(key + 5 + struct.unpack_from("<i", code, key + 1)[0], ct.OFF_BODY)
        self.assertEqual(code[ct.OFF_BODY - 2:ct.OFF_BODY], bytes.fromhex("5b90"))        # pop ebx; nop; then the body
        # the list length: the two constants and the ranking loop's bound
        total = 75 + 50 + 1
        self.assertEqual(code[ct.OFF_TOTAL:ct.OFF_CMP_TOTAL], b"\xb8" + struct.pack("<I", total) + b"\xc3")
        self.assertEqual(code[ct.OFF_CMP_TOTAL:ct.OFF_FMT], b"\x3d" + struct.pack("<I", total) + b"\xc3")
        at = code.index(bytes.fromhex("80fa"), ct.OFF_SORTED)
        self.assertEqual(code[at + 2], total)

    def test_quick_game_variant_changes_only_its_patterns(self):
        for seasons in (False, True):
            base = h1.code_for(0x14E0000, 0x14F0000, seasons=seasons)
            classic = h1.code_for(0x14E0000, 0x14F0000, seasons=seasons, classic_va=0x1509E70)
            self.assertEqual(len(base), len(classic))
            changed = [i for i in range(len(base)) if base[i] != classic[i]]
            self.assertTrue(changed)
            calls = [i for i in range(len(classic) - 5) if classic[i] == 0xE8 and base[i] != 0xE8]
            targets = {0x14E0000 + i + 5 + struct.unpack_from("<i", classic, i + 1)[0] for i in calls}
            self.assertEqual(targets, {0x1509E70 + v for v in h1.CLASSIC_ENTRIES.values()})
            self.assertLessEqual(len(changed), 70)

    def test_owner_is_a_late_read_only_owner_of_the_union(self):
        self.assertIn(ct.OWNER, space.LATE_OWNERS)
        # b775-int1: the last read-only late owner; only code owners (no read-only bytes) follow it: hs1's hair styles,
        # b776-ai2's two CPU AI owners, b776-pa2's play art routes and b776-ns1's jersey number sizes (int2 order), then
        # b777-ol1's run blocking and b777-qb3's QB accuracy (int7 order)
        # merge round 3: + stream-franchise I18's Front Office delegation owner right after force-out
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-28:-5], (ct.OWNER, "nfl2k5_hair_styles", "nfl2k5_cpu_qb_reads", "nfl2k5_db_ball_play", "nfl2k5_play_art_routes", "nfl2k5_team_number_scale", "nfl2k5_run_blocking", "nfl2k5_qb_accuracy", "nfl2k5_formation_art_spacing", "nfl2k5_force_out", "nfl2k5_front_office_delegation", "nfl2k5_practice_injuries", "nfl2k5_ball_carrier_ai", "nfl2k5_star_retention", "nfl2k5_star_career", "nfl2k5_cpu_money_downs_late", "nfl2k5_cpu_money_downs_late_state", "nfl2k5_draft_clock", "nfl2k5_weekly_progression", "nfl2k5_player_progress_screen", "nfl2k5_contract_college_guard", "nfl2k5_sim_cb_tackles", "nfl2k5_clock_led"))  # b778-fo1 last
        self.assertIn(ct.REQUESTS[0], space.dormant_union())
        rows = [a for a in space._scale_allocations(space.dormant_union()) if a["owner"] == ct.OWNER]
        self.assertEqual(len(rows), 1)
        region = next(r for r in space._scale_regions(space.dormant_union())
                      if r["va"] <= rows[0]["va"] < r["va"] + r["size"])
        self.assertTrue(region["flags"] & 4, "the helper page must be executable")


class SortedEntryEmulationTests(unittest.TestCase):
    """The chronological entry helper, executed (Unicorn) on synthetic memory: no retail bytes. The roster's 75 entries,
    a moment table and the classic rows are made up with repeated seasons and codes; for every list position the helper
    must return the entry the documented sort puts there, with EBX kept."""

    ROOT_PTR = 0xB72918
    RO_VA, ROOT_VA, RETAIL_VA, MOMENT_VA, STACK_VA, STOP = 0x1509000, 0x2000000, 0x2001000, 0x2003000, 0x3000000, 0x4000000

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn
            from unicorn import x86_const as x86
        except ImportError as exc:
            raise unittest.SkipTest(f"Unicorn unavailable: {exc}")
        cls.uc_mod, cls.x86 = unicorn, x86

    def _machine(self, moment, rows):
        import random
        uc, x86 = self.uc_mod, self.x86
        rng = random.Random(7)
        codes = [f"{c:02d}" for c in range(31)]

        def entry(year, code, digit=0, text=0):
            return struct.pack("<HBB", year, digit, 0) + code.encode("utf-16le").ljust(8, b"\0") + struct.pack("<I", text)
        retail = [(rng.choice(range(1953, 2005)), rng.choice(codes)) for _ in range(75)]
        retail[3] = retail[4] = (1985, "05")                 # exact season and code ties
        moments = [(rng.choice(range(1998, 2026)), rng.choice(codes)) for _ in range(moment)]
        if moment >= 2:
            moments[0], moments[1] = (1985, "05"), retail[10]
        classic = [(rng.choice(range(2005, 2026)), rng.randrange(75)) for _ in range(rows)]
        mu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        for base, size in ((self.RO_VA, 0x1000), (self.ROOT_VA, 0x1000), (self.RETAIL_VA, 0x2000), (self.MOMENT_VA, 0x1000),
                           (self.STACK_VA, 0x10000), (self.STOP, 0x1000), (self.ROOT_PTR & ~0xFFF, 0x1000)):
            mu.mem_map(base, size)
        code = ct.helper_code(self.RO_VA, moment_table=self.MOMENT_VA, moment_count=moment,
                              rows=[(season, 8, index) for season, index in classic], default_fmt=ct.FMT_FILE)
        mu.mem_write(self.RO_VA, code)
        mu.mem_write(self.ROOT_PTR, struct.pack("<I", self.ROOT_VA))
        mu.mem_write(self.ROOT_VA + 0x58, struct.pack("<II", 75, self.RETAIL_VA))
        for i, (year, code_) in enumerate(retail):
            mu.mem_write(self.RETAIL_VA + 16 * i, entry(year, code_, 1))
        for i, (year, code_) in enumerate(moments):
            mu.mem_write(self.MOMENT_VA + 16 * i, entry(year, code_, 9))
        mu.mem_write(self.STOP, b"\xf4")
        # storage order: (season, code, retail entry the team borrows or its own entry)
        storage = [(y, c) for y, c in retail] + [(y, c) for y, c in moments] + [(y, retail[i][1]) for y, i in classic]
        return mu, storage

    def _run(self, mu, k):
        x86 = self.x86
        mu.reg_write(x86.UC_X86_REG_ESP, self.STACK_VA + 0x8000)
        mu.mem_write(self.STACK_VA + 0x8000, struct.pack("<I", self.STOP))
        for reg, value in ((x86.UC_X86_REG_EAX, k), (x86.UC_X86_REG_EBX, 0xB0B0B0B0), (x86.UC_X86_REG_ECX, 1),
                           (x86.UC_X86_REG_EDX, 2), (x86.UC_X86_REG_ESI, 3), (x86.UC_X86_REG_EDI, 4), (x86.UC_X86_REG_EBP, 5)):
            mu.reg_write(reg, value)
        mu.emu_start(self.RO_VA + ct.OFF_SORTED, self.STOP, count=2_000_000)
        return (mu.reg_read(x86.UC_X86_REG_EAX), mu.reg_read(x86.UC_X86_REG_EDI), mu.reg_read(x86.UC_X86_REG_EBX),
                mu.reg_read(x86.UC_X86_REG_ESP))

    def _check(self, moment, rows):
        mu, storage = self._machine(moment, rows)
        total = 75 + moment + rows
        expected = sorted(range(total), key=lambda i: (storage[i][0], storage[i][1], i))
        seen = []
        for k in range(total):
            eax, edi, ebx, esp = self._run(mu, k)
            j = expected[k]
            self.assertEqual(ebx, 0xB0B0B0B0, "EBX must be kept")
            self.assertEqual(esp, self.STACK_VA + 0x8004, "stack must be balanced")
            if j < 75:
                want = (self.RETAIL_VA + 16 * j, self.RETAIL_VA + 16 * j)
            elif j < 75 + moment:
                want = (self.MOMENT_VA + 16 * (j - 75), self.MOMENT_VA + 16 * (j - 75))
            else:
                row = j - 75 - moment
                index = struct.unpack_from("<B", mu.mem_read(self.RO_VA + ct.ROWS_OFFSET + 4 * row + 3, 1))[0]
                want = (self.RETAIL_VA + 16 * index, self.RO_VA + ct.ROWS_OFFSET + 4 * row)
            self.assertEqual((eax, edi), want, f"position {k}")
            seen.append(j)
        self.assertEqual(sorted(seen), list(range(total)))
        keys = [storage[j][:2] for j in seen]
        self.assertEqual(keys, sorted(keys))

    def test_full_list_150_entries(self):
        self._check(50, 25)

    def test_shorter_lists(self):
        self._check(0, 0)
        self._check(7, 3)
        self._check(50, 0)


def _main_roster():
    try:
        from tests.nfl2k5_supersim_draft_fixture import XBE
        from mod_editor.core import nfl2k5_roster_records as rr
        if not (XBE.parent / "vc_53450030/0").is_file():
            return None
        with rr._outer_image()(XBE.parent) as archive:
            return archive.read(archive.entries[5].virtual_offset, archive.entries[5].size)
    except Exception:  # noqa: BLE001
        return None


class NativeTests(unittest.TestCase):
    """The real Team Select handlers, the option's classic variant and the importer, on the retail extraction."""

    @classmethod
    def setUpClass(cls):
        if _main_roster() is None:
            raise unittest.SkipTest("private retail roster archive is absent")
        try:
            from nfl2k5_classic_teams_native import build
        except ImportError as exc:
            raise unittest.SkipTest(f"Unicorn unavailable: {exc}")
        from tests.nfl2k5_supersim_draft_fixture import XBE
        cls.retail_dir = XBE.parent
        cls.build = staticmethod(build)
        make, cls.data, cls.moment_files, cls.files, cls.receipt, cls.receipts = build(XBE.parent)
        cls.make = staticmethod(make)

    @property
    def cpu(self):
        if not hasattr(self, "_cpu"):
            self._cpu = self.make()
        return self._cpu

    def test_receipt(self):
        self.assertEqual(self.receipt["status"], "applied")
        self.assertEqual((self.receipt["moment_teams"], self.receipt["classic_rows"], self.receipt["list_length"]),
                         (50, 25, 150))

    def _storage_names(self):
        """File names in STORAGE order: the retail 75, the moments, the classic rows."""
        retail = [d["filename"] for d in ct._descriptors(_main_roster())]
        moments = [name for _key, name, *_rest in mm.table_entries(mm.Data.load())]
        return retail + moments + [name for name, _raw in self.files]

    @staticmethod
    def _key(name):
        # h-<code>-<season>-<nickname>-<digit>.iff -> (season, asset code)
        parts = name.split("-")
        return int(parts[2]), parts[1]

    def test_one_forward_lap_loads_every_team_season_in_chronological_order_and_wraps(self):
        cpu = self.cpu
        user1, _user2 = cpu.spare_slots()[:2]
        start = cpu.pool()["used"]
        cpu.team_select(cpu.last_resident(), cpu.team(15))
        steps = [cpu.press("home", +1) for _ in range(151)]
        loaded = [s["loaded"][0] for s in steps[:150]]
        storage = self._storage_names()
        self.assertEqual(len(storage), 150)
        self.assertEqual(sorted(loaded), sorted(storage))                  # the same 150 team-seasons, none twice
        self.assertEqual(len(set(loaded)), 150)
        seasons = [self._key(name)[0] for name in loaded]
        self.assertEqual(seasons, sorted(seasons), "Team Select must run oldest to newest")
        self.assertEqual((seasons[0], seasons[-1]), (1953, 2025))
        # the whole order is the documented key: season, franchise asset code, storage index
        expected = sorted(range(150), key=lambda i: (*self._key(storage[i]), i))
        self.assertEqual(loaded, [storage[i] for i in expected])
        for step in steps[:150]:
            self.assertEqual(step["home"]["index"], cpu.index(user1))
            self.assertEqual((step["home"]["category"], step["home"]["players"]), (4, 53))
            self.assertEqual(step["pool"]["used"], start + 53)
        self.assertEqual((steps[150]["home"]["index"], steps[150]["loaded"]), (0, []))   # wraps to the 49ers
        self.assertEqual(steps[150]["pool"]["used"], start)

    def test_one_backward_lap_is_the_forward_lap_reversed(self):
        cpu = self.cpu
        cpu.team_select(cpu.team(0), cpu.team(15))
        back = [cpu.press("home", -1)["loaded"][0] for _ in range(150)]
        other = self.make()            # a fresh machine: the harness caps archive events per run
        other.team_select(other.last_resident(), other.team(15))
        forward = [other.press("home", +1)["loaded"][0] for _ in range(150)]
        self.assertEqual(back, list(reversed(forward)))

    def test_each_classic_team_imports_with_its_identity_home_row_and_kit(self):
        cpu = self.cpu
        user1, _ = cpu.spare_slots()[:2]
        cpu.team_select(cpu.team(0), cpu.team(15))
        by_file = {r["file"]: r for r in self.receipts.values()}
        seen = set()
        for _ in range(150):
            step = cpu.press("home", -1)
            receipt = by_file.get(step["loaded"][0])
            if receipt is None:
                continue
            seen.add(receipt["file"])
            self.assertEqual(step["home"]["identity"], receipt["identity"])
            self.assertEqual(cpu.stadium_id(user1), receipt["stadium_id"])
            self.assertEqual(cpu.style(user1), receipt["style"])
        self.assertEqual(seen, set(by_file))

    def test_the_seamen_label_says_seamen_on_both_sides(self):
        # b780 modes2: Quick Game revision 2's own-name pair (SEAMEN, and SEA from the classic page), no holder rows
        from tests.nfl2k5_classic_teams_native import build as _build  # noqa: F401
        name = [n for n, _raw in self.files if n.endswith("-2006-dolphins-8.iff")]
        self.assertEqual(len(name), 1)
        cpu = self.make()
        cpu.team_select(cpu.team(0), cpu.team(15))
        seen = []
        for _ in range(151):
            step = cpu.press("home", -1)
            if step["loaded"] and step["loaded"][0] == name[0]:
                seen.append(step["home"]["label"])
        self.assertEqual(seen, [["SEAMEN", "SEA"]])
        away = self.make()
        away.team_select(away.team(0), away.team(0))
        seen = []
        for _ in range(151):
            step = away.press("away", -1)
            if step["loaded"] and step["loaded"][0] == name[0]:
                seen.append(step["away"]["label"])
        self.assertEqual(seen, [["SEAMEN", "SEA"]])

    def test_both_sides_hold_classic_teams_and_never_the_same_slot(self):
        cpu = self.cpu
        user1, user2 = cpu.spare_slots()[:2]
        cpu.team_select(cpu.team(0), cpu.team(0))
        home = cpu.press("home", -1)
        away = cpu.press("away", -1)
        self.assertEqual(home["home"]["index"], cpu.index(user1))
        self.assertEqual(away["away"]["index"], cpu.index(user2))
        self.assertEqual(home["loaded"], away["loaded"])                       # the same team-season, two copies
        self.assertEqual(cpu.pool()["used"], 106)                               # mo1's import floor is what it needs

    def test_new_files_never_reuse_a_disc_name_and_templates_stay_unchanged(self):
        from mod_editor.core import nfl2k5_roster_records as rr
        with rr._outer_image()(self.retail_dir) as archive:
            ids = {e.name_id for e in archive.entries}
            by_id = {e.name_id: e for e in archive.entries}
            before = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                      by_id[mm.name_id(self.data.teams[k]["template"])].size) for k in self.data.order()}
        for name, raw in self.files:
            self.assertNotIn(mm.name_id(name), ids)
            self.assertEqual(raw[:4], b"ROST")
        templates = dict(before)
        ct.compile_files(_main_roster(), templates, self.data, spares={}, has_kit=lambda c, s: True)
        self.assertEqual(templates, before)

    def test_a_college_the_built_roster_relabelled_keeps_the_template_college(self):
        # b775 disc build: the SOFTDRINK 2026 roster reuses retail college slot 223 (Tennessee-Martin) for Indiana
        # State, so Montori Hughes (colts_2014) has no main-table college. The build keeps the template's own and
        # records the name instead of stopping.
        from mod_editor.core import nfl2k5_roster_records as rr
        main = _main_roster()
        doc = rr.RosterDocument(main[32:])
        slot = doc.colleges.index("Tennessee-Martin")
        other = doc.colleges.index("Sega U.")  # a label no classic player uses
        doc.set_rel(doc.college_offsets[slot], doc.rel(doc.college_offsets[other]))
        body = doc.to_body()
        relabelled = main[:32] + body
        self.assertNotIn("Tennessee-Martin", rr.RosterDocument(body).colleges)
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {e.name_id: e for e in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(self.data.teams[k]["template"])].size)
                         for k in self.data.order()}
        files, receipts = ct.compile_files(relabelled, templates, self.data, spares={}, has_kit=lambda c, s: True)
        self.assertEqual(len(files), 25)
        self.assertEqual(receipts["colts_2014"]["template_colleges"], ["Tennessee-Martin"])
        self.assertEqual({k for k, r in receipts.items() if r["template_colleges"]}, {"colts_2014"})
        with self.assertRaisesRegex(ValueError, "resolve exactly once"):
            mm.compile_team(templates["colts_2014"], self.data.teams["colts_2014"], self.data.rosters["colts_2014"],
                            rr.RosterDocument(body).colleges, ct.FIRST_ID)

    def test_executable_changes_stay_in_owned_spans(self):
        """Only the Quick Game code, the classic allocation, the allocator's own directory page and the section header
        digests change; every other byte of the executable stays."""
        from mod_editor.core import nfl2k5_espn25_rosters as e
        from mod_editor.core import nfl2k5_throw_tuning as tt
        payload, _ = tt._apply_all(e.read_xbe(self.retail_dir), None, False, scheme_labels=True, practice_squad=True,
                                   franchise_practice=True, depth_locks=True, xbe_space=True, zone_drop_cap=True,
                                   espn25_more_moments=True, historic_teams_quick_game=True)
        payload, _ = space.extend_scaleout(payload, (space.DIRECTORY_CODE_REQUEST,))
        after, _ = ct.apply_xbe(payload, ct.rows_for(_main_roster(), self.data))
        again, receipt = ct.apply_xbe(after, ct.rows_for(_main_roster(), self.data))
        self.assertEqual((again, receipt["status"]), (after, "already_applied"))
        code, _data = h1.allocations(after)
        owned = ct.allocation(after)
        directory = next(r for r in space.layout(after)["regions"] if r["kind"] == "read_only")
        spans = [(0, 0x1000), (code["raw"], code["raw"] + h1.CODE_SIZE), (owned["raw"], owned["raw"] + ct.RO_SIZE),
                 (directory["raw"], directory["raw"] + space.PAGE)]
        self.assertEqual(len(after), len(payload))
        for i in range(len(after)):
            if after[i] != payload[i]:
                self.assertTrue(any(lo <= i < hi for lo, hi in spans), hex(i))
        self.assertEqual(ct.xbe_status(after), "applied")
        self.assertEqual(h1.status(after), "applied")
        self.assertEqual(ct.xbe_status(payload), "retail")

    def test_the_seamen_far_sheet_edit_runs_on_a_donor_sheet_that_is_the_users_own(self):
        """b81-seamen: with every donor piece counted as the user's own art (as the v0.10 far sheets were), the Seamen
        look is still drawn: nothing kept, the helmet box repainted (the anchor in place of the dolphin)
        and the donors' orange gone from the home sheet (the retail away sheet keeps one 8-texel-wide stripe column)."""
        import copy
        import numpy as np
        from nfl_txtr import decode_chunk, parse_chunks
        from mod_editor.core import nfl2k5_classic_kit_art as art
        from mod_editor.core import nfl2k5_moment_kits as mk
        from mod_editor.core import nfl2k5_roster_records as rr
        doc = ct.authored_kits()
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            packages = {s: archive.read(by_id[mm.name_id(mk.selector_name(s))].virtual_offset,
                                        by_id[mm.name_id(mk.selector_name(s))].size) for s in mk.donors(doc)}
        mine = {(selector, chunk) for selector in ("14H0", "14A0") for chunk in range(1, 53)}   # every piece the user's
        kept = []
        made = mk.compose(doc, packages, retail=dict(packages), unchanged=[], kept=kept, user_pieces=mine)
        self.assertEqual(kept, [])                       # nothing of the Seamen look is kept off a donor piece
        bare = copy.deepcopy(doc)
        for side in bare["kits"][0]["sides"].values():
            side["atlas"]["ops"] = []                     # the donor sheet with the pants overlay only
        plain = mk.compose(bare, packages, retail=dict(packages), unchanged=[], kept=[], user_pieces=mine)

        def sheet(package):
            c51 = parse_chunks(package)[51]
            span = package[c51.offset:c51.end_offset]
            c = parse_chunks(span)[0]
            return art._read(decode_chunk(span, c)[0], c.system_bytes, art._levels(256, 128, 5))[0][..., :3].astype(int)

        def orange(rgb):
            return int(((rgb[..., 0] > 180) & (rgb[..., 1] < 150) & (rgb[..., 2] < 110)).sum())

        for name in ("14h14.iff", "14a14.iff"):
            after, before = sheet(made[name]), sheet(plain[name])
            helmet = (slice(103, 123), slice(100, 121))
            self.assertGreaterEqual(int(np.any(after[helmet] != before[helmet], axis=2).sum()), 400, name)
            self.assertGreater(orange(before), 200, name)
            self.assertLessEqual(orange(after), 0 if name == "14h14.iff" else 32, name)

    # b81-seamen: Bus Jibber's star, X-Factor tier and right-stick moves; John Mike Peter's star.
    BUS_WORD = 0x0100 | (3 << 14) | 0x40 | 0x80 | 0x200 | 0x400 | 0x800 | 0x1000    # star, X-Factor, six move flags

    def _seamen_file(self, data):
        """The Seamen file of a full compile (the identity follows the list position)."""
        from mod_editor.core import nfl2k5_roster_records as rr
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(data.teams[k]["template"])].size) for k in data.order()}
        files, receipts = ct.compile_files(_main_roster(), templates, data, spares={}, has_kit=lambda c, s: True)
        return dict(files)[receipts["seamen_2006"]["file"]]

    def test_the_seamen_booth_uses_the_games_generic_announcer_id(self):
        # b81-seamen: the Dolphins' 1984 template carries play-by-play id 14 (the booth
        # said Miami / the Dolphins); "announcer": "generic" writes 99, the id the match handler 0x138200 falls back to.
        # Nothing else of any file changes, and every other classic team keeps its franchise's id.
        import copy
        from mod_editor.core import nfl2k5_roster_records as rr
        self.assertEqual(self.data.presentation["seamen_2006"]["announcer"], "generic")
        self.assertEqual([k for k in self.data.order() if "announcer" in self.data.presentation[k]], ["seamen_2006"])
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(self.data.teams[k]["template"])].size)
                         for k in self.data.order()}
        plain_data = copy.deepcopy(self.data)
        del plain_data.presentation["seamen_2006"]["announcer"]
        files, receipts = ct.compile_files(_main_roster(), templates, self.data, spares={}, has_kit=lambda c, s: True)
        plain, _ = ct.compile_files(_main_roster(), templates, plain_data, spares={}, has_kit=lambda c, s: True)
        sea = receipts["seamen_2006"]["file"]
        for (name, raw), (name2, raw2) in zip(files, plain):
            self.assertEqual(name, name2)
            if name != sea:
                self.assertEqual(raw, raw2, name)
                continue
            t = ct._team_offset(raw)
            self.assertEqual(struct.unpack_from("<H", raw2, t + 0x154)[0], 14)          # the Dolphins' template id
            self.assertEqual(struct.unpack_from("<H", raw, t + 0x154)[0], ct.GENERIC_ANNOUNCER)
            self.assertEqual(ct.GENERIC_ANNOUNCER, 99)
            self.assertEqual([i for i in range(len(raw)) if raw[i] != raw2[i]], [t + 0x154])
        bad = copy.deepcopy(self.data)
        bad.presentation["seamen_2006"]["announcer"] = 14
        with self.assertRaises(ValueError):
            bad.validate()

    def test_the_seamen_head_coach_is_the_games_created_team_coach(self):
        # b81 art2 (SM2): the Dolphins' template carries the 2004 Dolphins' coach (Dave
        # Wannstedt: name, biography, 81-79 career, model c14, photo 7014). "coach": {"created": true, "first", "last"}
        # makes him the game's own created-team coach from the user's roster (model c50, no photo, generic-announcer
        # flag, career zeroed) named "Head Coach"; only the coach record and the old coach's own string span change
        # (11/30: the strings are rewritten in place, no generic flag; see finish_coach), and every other classic
        # team's file is byte for byte as before.
        import copy
        from mod_editor.core import nfl2k5_coach_staff as staff
        from mod_editor.core import nfl2k5_roster_records as rr
        # 11/30 (project rule): the shipped data carries NO coach entry until the game reads a classic file's own coach
        # (classic-coach lane; the neutral coach waits on job/b81-art2-sm2c); the mechanism is tested on a copy
        self.assertEqual([k for k in self.data.order() if "coach" in self.data.presentation[k]], [])
        coach_data = copy.deepcopy(self.data)
        coach_data.presentation["seamen_2006"]["coach"] = {"created": True, "first": "Head", "last": "Coach"}
        coach_data.validate()
        spec = coach_data.presentation["seamen_2006"]["coach"]
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(self.data.teams[k]["template"])].size)
                         for k in self.data.order()}
        plain_data = self.data
        files, receipts = ct.compile_files(_main_roster(), templates, coach_data, spares={}, has_kit=lambda c, s: True)
        plain, _ = ct.compile_files(_main_roster(), templates, plain_data, spares={}, has_kit=lambda c, s: True)
        sea = receipts["seamen_2006"]["file"]
        for (name, raw), (name2, raw2) in zip(files, plain):
            self.assertEqual(name, name2)
            if name != sea:
                self.assertEqual(raw, raw2, name)
                continue
            new, old = bytearray(raw[32:]), bytearray(raw2[32:])
            at = rr.RosterDocument(bytes(new)).teams[0].coach_offset
            self.assertEqual(rr.RosterDocument(bytes(old)).teams[0].coach_offset, at)
            self.assertEqual(staff._strings(old, at)[:2], ["Dave", "Wannstedt"])      # the template's coach, before
            self.assertEqual(struct.unpack_from("<H", old, at + staff.BODY)[0], 14)
            self.assertEqual(staff._strings(new, at), ["Head", "Coach", "", "", ""])
            self.assertEqual(struct.unpack_from("<H", new, at + staff.BODY)[0], staff.CREATED_BODY)
            self.assertEqual(struct.unpack_from("<H", new, at + staff.PHOTO)[0], staff.NO_PHOTO)
            # 11/30 (in-game witness): the flag byte stays the template coach's (no generic bit: with it the game showed
            # the spare record's asterisk name), and the strings stay inside the old coach's span (same file size)
            self.assertEqual(new[at + staff.FLAGS], old[at + staff.FLAGS] & ~staff.FLAG_FREE & 0xFF)
            self.assertEqual(len(new), len(old))
            spans = [at + f + struct.unpack_from("<i", old, at + f)[0] - 1 for f in staff.STRING_FIELDS]
            news = [at + f + struct.unpack_from("<i", new, at + f)[0] - 1 for f in staff.STRING_FIELDS]
            self.assertTrue(min(spans) <= min(news) and max(news) <= max(spans) + 2, (spans, news))
            for field, where in staff._CAREER_FIELDS.items():
                self.assertEqual(struct.unpack_from("<H", new, at + where)[0], 0, field)
            template = ct.created_coach_template(_main_roster())
            self.assertEqual(bytes(new[at + staff.RATINGS:at + staff.RECORD_SIZE]),
                             template[staff.RATINGS:staff.RECORD_SIZE])     # the created coach's ratings, tendencies
            changed = {i for i in range(len(old)) if new[i] != old[i]}
            span_end = max(spans)
            while bytes(old[span_end:span_end + 2]) != b"\0\0":
                span_end += 2
            allowed = set(range(at, at + staff.RECORD_SIZE)) | set(range(min(spans), span_end + 2))
            self.assertTrue(changed <= allowed, sorted(changed - allowed)[:8])
            self.assertEqual(rr.RosterDocument(bytes(new)).teams[0].player_count, 53)
        for bad_spec in ({"first": "Head", "last": "Coach"}, {"created": True, "first": "", "last": "Coach"},
                         {"created": True, "first": "Head", "last": "Coach", "photo": 7014}):
            bad = copy.deepcopy(self.data)
            bad.presentation["seamen_2006"]["coach"] = bad_spec
            with self.assertRaises(ValueError):
                bad.validate()

    def test_every_classic_file_coach_maps_to_a_club_record(self):
        # b81 art2 (11/30, in-game witness + control on the preview): Coach Matchup does not show a classic file's own
        # coach; the game maps the file's coach to a main-roster CLUB record through its club-keyed fields (photo
        # 7000 + club or body model = club; Wannstedt 7014/14 -> the Dolphins' record). A coach whose photo and body are
        # both outside those ranges maps to no club and the game falls to the spare record 34 (asterisk names, 0 %
        # tendencies). Every shipped classic file's coach must map to a club until the game reads the file's coach.
        from mod_editor.core import nfl2k5_coach_staff as staff
        from mod_editor.core import nfl2k5_roster_records as rr
        main = _main_roster()
        if main is None:
            self.skipTest("the retail extraction is not on this machine")
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(self.data.teams[k]["template"])].size)
                         for k in self.data.order()}
        files, receipts = ct.compile_files(main, templates, self.data, spares={}, has_kit=lambda c, s: True)
        clubs = range(staff.CLUB_COUNT)
        for key in self.data.order():
            body = bytes(dict(files)[receipts[key]["file"]][32:])
            at = rr.RosterDocument(body).teams[0].coach_offset
            photo = struct.unpack_from("<H", body, at + staff.PHOTO)[0]
            model = struct.unpack_from("<H", body, at + staff.BODY)[0]
            self.assertTrue(photo - 7000 in clubs or model in clubs, f"{key}: coach photo {photo}, body {model}")

    def test_the_seamen_coach_strings_stay_in_the_old_coach_span(self):
        # b81 art2 (SM2 in-game witness 11/30): with the strings appended after the file's text the game showed the main
        # roster's spare coach (asterisk names). The rule: every coach string pointer lands inside the old coach's own
        # string span (first name .. the last biography line's terminator) and the file keeps its size.
        import copy
        from mod_editor.core import nfl2k5_coach_staff as staff
        from mod_editor.core import nfl2k5_roster_records as rr
        main = _main_roster()
        if main is None:
            self.skipTest("the retail extraction is not on this machine")
        with rr._outer_image()(self.retail_dir) as archive:
            by_id = {x.name_id: x for x in archive.entries}
            templates = {k: archive.read(by_id[mm.name_id(self.data.teams[k]["template"])].virtual_offset,
                                         by_id[mm.name_id(self.data.teams[k]["template"])].size)
                         for k in self.data.order()}
        plain_data = self.data
        coach_data = copy.deepcopy(self.data)
        coach_data.presentation["seamen_2006"]["coach"] = {"created": True, "first": "Head", "last": "Coach"}
        files, receipts = ct.compile_files(main, templates, coach_data, spares={}, has_kit=lambda c, s: True)
        plain, _ = ct.compile_files(main, templates, plain_data, spares={}, has_kit=lambda c, s: True)
        name = receipts["seamen_2006"]["file"]
        new, old = bytes(dict(files)[name][32:]), bytes(dict(plain)[name][32:])
        at = rr.RosterDocument(new).teams[0].coach_offset
        olds = [at + f + struct.unpack_from("<i", old, at + f)[0] - 1 for f in staff.STRING_FIELDS]
        end = max(olds)
        while old[end:end + 2] != b"\0\0":
            end += 2
        news = [at + f + struct.unpack_from("<i", new, at + f)[0] - 1 for f in staff.STRING_FIELDS]
        self.assertEqual(len(new), len(old))
        for target in news:
            self.assertTrue(min(olds) <= target < end + 2, (hex(target), hex(min(olds)), hex(end)))
        self.assertEqual(staff._strings(bytearray(new), at), ["Head", "Coach", "", "", ""])

    def test_the_created_coach_template_reads_a_grown_roster(self):
        # b81 art2 (SM2 witness, 11/30): the classic step reads the build's FINAL main roster, grown by the capacity
        # arena; the template read used the retail-size parser and stopped there ("main ROST body size changed"). A
        # roster grown here as the arena does (extra bytes at the end, the coach table in place) gives the same
        # record content as the retail roster.
        from mod_editor.core import nfl2k5_coach_staff as staff
        main = _main_roster()
        if main is None:
            self.skipTest("the retail extraction is not on this machine")
        grown = bytearray(main) + bytes(233_696)                 # a built disc's main body is 827,456 bytes
        struct.pack_into("<II", grown, 4, len(grown) - 32, len(grown) - 32)
        template = ct.created_coach_template(bytes(grown))
        self.assertEqual(template[staff.CONTENT_START:], ct.created_coach_template(main)[staff.CONTENT_START:])

    def test_the_seamen_tags_change_only_the_two_named_records_footer(self):
        import copy
        from mod_editor.core import nfl2k5_roster_records as rr
        self.assertEqual(self.receipts["seamen_2006"]["player_tags"], ["Bus Jibber", "John Mike Peter"])
        tagged = self._seamen_file(self.data)
        plain_data = copy.deepcopy(self.data)
        del plain_data.presentation["seamen_2006"]["players"]
        plain = self._seamen_file(plain_data)
        self.assertEqual(len(tagged), len(plain))
        doc = rr.RosterDocument(tagged[32:])
        offsets = {f"{p.first} {p.last}": 32 + p.offset for p in doc.players}
        bus, peter = offsets["Bus Jibber"], offsets["John Mike Peter"]
        diff = [i for i in range(len(tagged)) if tagged[i] != plain[i]]
        self.assertTrue(diff and all(i in (bus + 0x52, bus + 0x53, peter + 0x53) for i in diff), [hex(i) for i in diff])
        self.assertEqual(struct.unpack_from("<H", plain, bus + 0x52)[0], 0)      # before: no star, tier or move
        self.assertEqual(struct.unpack_from("<H", tagged, bus + 0x52)[0], self.BUS_WORD)
        self.assertEqual(struct.unpack_from("<H", tagged, peter + 0x52)[0],
                         struct.unpack_from("<H", plain, peter + 0x52)[0] | 0x0100)
        record = rr.PlayerRecord.decode(tagged[bus:bus + rr.PLAYER_SIZE])
        self.assertEqual((record.values["star_tag"], record.ability_tier), (1, 3))
        self.assertEqual({k for k, on in record.abilities.items() if on}, set(ct.RIGHT_STICK_ABILITIES))
        from mod_editor.core import nfl2k5_my_career_prospects as prospects
        for p in doc.players:                       # every other player keeps the 90-overall rule
            if f"{p.first} {p.last}" not in ("Bus Jibber", "John Mike Peter"):
                self.assertEqual(p.record.values["star_tag"], int(prospects.native_overall(p.record) >= mm.STAR_MIN_OVERALL),
                                 f"{p.first} {p.last}")

    def test_the_seamen_stars_reach_the_imported_records(self):
        """The import (C1030 with the moments' +0x52 word copy) gives the Quick Game records the file's star, tier and
        move flags: Bus Jibber's star under him in play (nfl2k5_player_star reads +0x53 bit 0), John Mike Peter's star."""
        cpu = self.make()
        name = self.receipts["seamen_2006"]["file"]
        cpu.team_select(cpu.team(0), cpu.team(15))
        for _ in range(151):
            step = cpu.press("home", -1)
            if step["loaded"] and step["loaded"][0] == name:
                break
        else:
            self.fail("the Seamen never loaded")
        team = cpu.spare_slots()[0]                 # USER1, the home side's spare slot
        words = {}
        for k in range(cpu.read(team + 0x11C, 1)[0]):
            person = cpu.person(cpu.r(team + 4 * k))
            words[f"{person['first']} {person['last']}"] = struct.unpack("<H", cpu.read(person["pointer"] + 0x52, 2))[0]
        self.assertEqual(len(words), 53)
        self.assertEqual(words["Bus Jibber"], self.BUS_WORD)
        self.assertEqual(words["John Mike Peter"] & 0x0100, 0x0100)
        self.assertEqual(sorted(n for n, w in words.items() if w & 0x0100), ["Bus Jibber", "John Mike Peter"])


V09_RC_XBE = Path("/media/noah/Storage/2K5-project/b780-rev2-tmp/evidence/v09_rc_default.xbe")


def _club_labels(cpu):
    """{asset code: label pair} of the 32 clubs (rows 0..31) in the machine's roster."""
    return {cpu.text(cpu.r(cpu.team(i) + 0x10C)): cpu.label(cpu.team(i)) for i in range(32)}


def _code_of(name):
    return name.split("-")[2] if name.startswith("HTS-") else name.split("-")[1]


class B780Modes2LabelTests(unittest.TestCase):
    """b780 modes2 (Q23/Q24): every imported team takes its club's label, the Seamen their own name, whatever the other
    side holds; the b778 holder roster with the revision-1 code reproduces the SEAMEN Dolphins; Create a Team."""

    @classmethod
    def setUpClass(cls):
        if _main_roster() is None:
            raise unittest.SkipTest("private retail roster archive is absent")
        try:
            from nfl2k5_classic_teams_native import build
        except ImportError as exc:
            raise unittest.SkipTest(f"Unicorn unavailable: {exc}")
        from tests.nfl2k5_supersim_draft_fixture import XBE
        cls.retail_dir = XBE.parent
        make, cls.data, _moments, cls.files, cls.receipt, cls.receipts = build(XBE.parent)
        cls.make = staticmethod(make)
        cls.seamen = next(n for n, _raw in cls.files if n.endswith("-2006-dolphins-8.iff"))

    def _load_on(self, cpu, side, name, direction=-1):
        for _ in range(151):
            step = cpu.press(side, direction)
            if step["loaded"] and step["loaded"][0] == name:
                return step
        self.fail(f"{name} never loaded on the {side} side")

    def _sweep(self, cpu, labels, *, other):
        """Home steps once through the whole list; returns {file: label}."""
        seen = {}
        for _ in range(150):
            step = cpu.press("home", -1)
            name = step["loaded"][0]
            seen[name] = step["home"]["label"]
            self.assertEqual(cpu.label(cpu.spare_slots()[1]), other, name)       # the other side keeps its name
        return seen

    def test_own_name_identity_is_the_seamen(self):
        self.assertEqual(ct.own_name_identity(self.data), 230)
        self.assertEqual(self.receipts["seamen_2006"]["identity"], 230)

    def test_with_the_seamen_on_the_other_side_every_team_takes_its_club_label(self):
        cpu = self.make()
        cpu.team_select(cpu.team(0), cpu.team(0))
        self.assertEqual(self._load_on(cpu, "away", self.seamen)["away"]["label"], ["SEAMEN", "SEA"])
        clubs = _club_labels(cpu)
        seen = self._sweep(cpu, clubs, other=["SEAMEN", "SEA"])
        self.assertEqual(len(seen), 150)
        for name, label in seen.items():
            expected = ["SEAMEN", "SEA"] if name == self.seamen else clubs[_code_of(name)]
            self.assertEqual(label, expected, name)
        miami = sorted(n for n in seen if _code_of(n) == "14" and n != self.seamen)
        self.assertEqual([n.split("-")[2] for n in miami], ["1972", "1984"])   # the '72 and '84 Dolphins
        self.assertTrue(all(seen[n] == ["Dolphins", "MIA"] for n in miami))

    def _miami(self):
        return next(d["filename"] for d in ct._descriptors(_main_roster()) if d["code"] == "14")

    def test_with_a_miami_team_on_the_other_side_the_seamen_keep_their_name(self):
        cpu = self.make()
        cpu.team_select(cpu.team(0), cpu.last_resident())
        self.assertEqual(self._load_on(cpu, "away", self._miami(), +1)["away"]["label"], ["Dolphins", "MIA"])
        self.assertEqual(self._load_on(cpu, "home", self.seamen)["home"]["label"], ["SEAMEN", "SEA"])
        self.assertEqual(cpu.label(cpu.spare_slots()[1]), ["Dolphins", "MIA"])

    def test_the_previous_configuration_names_the_dolphins_seamen_and_the_upgrade_fixes_it(self):
        from nfl2k5_classic_teams_native import build
        make, *_rest = build(self.retail_dir, previous=True)
        self.assertEqual((h1.status(make.payload), ct.xbe_status(make.payload)), ("previous", "previous"))
        before = make()
        before.team_select(before.last_resident(), before.team(15))
        self.assertEqual(self._load_on(before, "home", self._miami(), +1)["home"]["label"], ["SEAMEN", "SEA"])  # Q23
        self.assertEqual(self._load_on(before, "home", self.seamen)["home"]["label"], ["SEAMEN", "SEA"])
        upgraded, receipt = ct.upgrade_xbe(make.payload)
        self.assertEqual((receipt["status"], h1.status(upgraded), ct.xbe_status(upgraded)),
                         ("upgraded", "applied", "applied"))
        after = make(upgraded)              # the b778 holder roster is still in memory: the code alone fixes it
        after.team_select(after.last_resident(), after.team(15))
        self.assertEqual(self._load_on(after, "home", self._miami(), +1)["home"]["label"], ["Dolphins", "MIA"])
        self.assertEqual(self._load_on(after, "home", self.seamen)["home"]["label"], ["SEAMEN", "SEA"])

    def test_create_a_team_without_a_logo(self):
        """Q24 settled: the new-team path 319E30 writes logo 0 (code 51) and TEAM1/XXX over the row, holder or not."""
        from unicorn import UC_HOOK_CODE
        ui = (0xF31B0, 0x170510, 0x14E520, 0x14E4B0, 0x69E60, 0x6E390)

        def create(cpu):
            for at in ui:
                if at not in cpu.BOUNDARIES:
                    cpu.uc.hook_add(UC_HOOK_CODE, cpu._hook, begin=at, end=at)
            cpu.BOUNDARIES = cpu.BOUNDARIES | set(ui)
            cpu.stubs.update({0xF31B0: lambda: cpu.ret(0x2390000), 0x170510: lambda: cpu.ret(0)})
            cpu.stubs.update({at: (lambda: cpu.ret(0)) for at in ui[2:]})
            cpu.w(0xC8F7EC, 0)
            cpu.run(0x319E30, ecx=0x2310000)
            team = cpu.r(0xC8F7EC)
            v = cpu.view(team)
            return (v["index"], v["name"], v["abbr"], cpu.text(cpu.r(team + 0x10C)), v["label"])
        self.assertEqual(create(self.make()), (32, "TEAM1", "XXX", "51", ["49ers", "SF"]))

    def test_restore_gives_back_the_retail_rows_and_compiles_match(self):
        main = _main_roster()
        holder = ct.label_holder(main)
        self.assertTrue(ct.holder_present(holder))
        self.assertFalse(ct.holder_present(main))
        self.assertEqual(ct.restore_spare_rows(holder, main), main)
        files_main, _ = ct.compile_files(main, {k: self._template(k) for k in self.data.order()}, self.data,
                                         spares={}, has_kit=lambda c, s: True)
        files_holder, _ = ct.compile_files(holder, {k: self._template(k) for k in self.data.order()}, self.data,
                                           spares={}, has_kit=lambda c, s: True)
        self.assertEqual(files_main, files_holder)

    def _template(self, key):
        from mod_editor.core import nfl2k5_roster_records as rr
        if not hasattr(type(self), "_templates"):
            with rr._outer_image()(self.retail_dir) as archive:
                by_id = {x.name_id: x for x in archive.entries}
                type(self)._templates = {
                    k: archive.read(by_id[mm.name_id(t["template"])].virtual_offset,
                                    by_id[mm.name_id(t["template"])].size)
                    for k, t in self.data.teams.items()}
        return self._templates[key]


class B780Modes2ShippedTests(unittest.TestCase):
    """The v0.9 RC executable (beta-78 .. RC revision) reads previous and upgrades in place."""

    def test_the_rc_reads_previous_and_upgrades(self):
        if not V09_RC_XBE.is_file():
            self.skipTest("the v0.9 RC executable evidence is absent")
        rc = V09_RC_XBE.read_bytes()
        self.assertEqual(h1.status(rc), "previous")
        self.assertEqual(h1.classic_status(rc), "previous")
        self.assertEqual(ct.xbe_status(rc), "previous")
        seasons = h1.season_routing_status(rc)
        up, receipt = ct.upgrade_xbe(rc)
        self.assertEqual(receipt["status"], "upgraded")
        self.assertEqual((h1.status(up), h1.classic_status(up), ct.xbe_status(up)), ("applied", "applied", "applied"))
        page = ct.allocation(up)
        self.assertEqual(h1.classic_own_name(up), (230, "SEAMEN", page["va"] + ct.ABBR_OFFSET))
        self.assertEqual(h1.season_routing_status(up), seasons)
        code, _state = h1.allocations(up)
        page = ct.allocation(up)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        fmt = struct.unpack_from("<I", XbeImage(up).read(page["va"] + ct.OFF_FMT + 1, 4))[0]
        self.assertEqual(fmt, code["va"] + len(h1.assembly.CODE) if seasons else 0xE9F984)
        # only the Quick Game body, the classic page and the seals change
        changed = [i for i in range(len(rc)) if rc[i] != up[i]]
        spans = [(code["raw"], code["raw"] + h1.CODE_SIZE), (page["raw"], page["raw"] + ct.RO_SIZE), (0, 0x1000)]
        directory = next(r for r in space.layout(up)["regions"] if r["kind"] == "read_only")
        spans.append((directory["raw"], directory["raw"] + space.PAGE))
        self.assertTrue(all(any(lo <= i < hi for lo, hi in spans) for i in changed))
        again, receipt2 = h1.apply(up)
        self.assertEqual((again, receipt2["status"]), (up, "already_applied"))
        via_h1, _ = h1.apply(rc)
        self.assertEqual(via_h1, up)


class HonoursTests(unittest.TestCase):
    """Coordinator 10/17: every rating override follows a sourced season honour and a short list of floor rules."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "data/nfl2k5_classic_teams/honours.json").read_text(encoding="utf-8"))
        cls.data = ct.Data.load()
        cls.manifest = json.loads((ROOT / "data/nfl2k5_classic_teams/manifest.json").read_text(encoding="utf-8"))

    def test_rules_are_the_documented_floors(self):
        self.assertEqual(self.doc["rules"], {"MVP": 95, "OPOY": 93, "DPOY": 93, "AP1": 90, "LEADER": 90, "AP2": 87,
                                             "PB": 84})

    def test_every_honour_names_its_source_and_the_source_line_says_so(self):
        import re
        teams = json.loads((ROOT / "data/nfl2k5_classic_teams/teams.json").read_text(encoding="utf-8"))["teams"]
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_classic_teams_honours as hb
        for key, src in self.doc["sources"].items():
            self.assertRegex(src["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(src["url"].startswith(("https://en.wikipedia.org/w/index.php?title=",
                                                   "https://github.com/nflverse/")), key)
            if "wikipedia" in src["url"]:
                self.assertIn("oldid=", src["url"])          # a fixed revision
        for p in self.doc["players"]:
            team = teams[p["team"]]
            rows = [r for r in self.data.rosters[p["team"]] if f"{r['first']} {r['last']}" == p["name"]]
            self.assertEqual(len(rows), 1, p["name"])
            best = max(self.doc["rules"][h["honour"]] for h in p["honours"])
            self.assertEqual(p["floor"], best)
            for h in p["honours"]:
                self.assertIn(h["source"], self.doc["sources"])
                line = h["line"]
                if h["honour"] == "LEADER":
                    self.assertTrue(line.startswith("led the NFL in"), line)
                    self.assertEqual(h["source"], f"nflverse_stats_{team['season']}")
                    continue
                last = hb.fold(p["name"]).split()[-1] if not p["name"].endswith((" Jr.", " III", " II")) else \
                    hb.fold(p["name"]).split()[-2]
                self.assertIn(last.rstrip(".").lower(), hb.plain(line).lower(), (p["name"], line))
                if h["honour"] in ("AP1", "AP2", "PB"):
                    self.assertIn(hb.FULL_NAMES[team["selector"]].lower(), line.lower(), line)
                    self.assertTrue(h["source"].startswith("allpro_" if h["honour"] != "PB" else "probowl_"))
                    self.assertTrue(h["source"].endswith(str(team["season"])))
                if h["honour"] == "AP2":
                    self.assertIn("AP-2", line)
                if h["honour"] == "AP1":
                    self.assertRegex(hb.plain(line), r"\bAP\b(?!-)")
                if h["honour"] in ("MVP", "OPOY", "DPOY"):
                    self.assertEqual(h["source"], h["honour"].lower())

    def test_the_named_stars_carry_their_season_honours(self):
        named = {("titans_2019", "Derrick Henry"): {"LEADER", "PB"}, ("ravens_2019", "Lamar Jackson"): {"MVP"},
                 ("chiefs_2022", "Patrick Mahomes"): {"MVP"}, ("panthers_2015", "Cam Newton"): {"MVP"},
                 ("packers_2011", "Aaron Rodgers"): {"MVP"}, ("chargers_2006", "LaDainian Tomlinson"): {"MVP"},
                 ("bears_2006", "Devin Hester"): {"AP1"}, ("seahawks_2013", "Richard Sherman"): {"AP1"},
                 ("seahawks_2013", "Earl Thomas"): {"AP1"}, ("eagles_2017", "Carson Wentz"): {"AP2"},
                 ("colts_2014", "Andrew Luck"): {"PB"}, ("browns_2020", "Nick Chubb"): {"PB"},
                 ("eagles_2024", "Saquon Barkley"): {"OPOY"}}
        found = {(p["team"], p["name"]): {h["honour"] for h in p["honours"]} for p in self.doc["players"]}
        for key, want in named.items():
            self.assertTrue(want <= found.get(key, set()), key)

    def test_overrides_reach_their_floor_and_the_rows_meet_every_floor(self):
        for o in self.manifest["overrides"]:
            self.assertGreaterEqual(o["native_overall_after"], o["floor"], o["name"])
            self.assertIn(o["rule"], self.doc["rules"])
        if _main_roster() is None:
            self.skipTest("private retail roster archive is absent (native overall template)")
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_classic_teams_build as cb
        from tests.nfl2k5_supersim_draft_fixture import XBE
        template = cb.template_record(XBE.parent)
        for p in self.doc["players"]:
            row = next(r for r in self.data.rosters[p["team"]] if f"{r['first']} {r['last']}" == p["name"])
            self.assertGreaterEqual(cb.native_ovr(row, template), p["floor"], p["name"])

    def test_the_honours_rebuild_from_the_pinned_pages(self):
        cache = Path("/home/noah/2k-worktrees/.b77-scratch/f5/sources")
        inputs = Path("/home/noah/2k-worktrees/.b77-scratch/ct1/nflverse")
        if not (cache / "provenance.json").is_file() or not inputs.is_dir():
            self.skipTest("private source cache absent")
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_classic_teams_honours as hb
        self.assertEqual(hb.build(cache, inputs), self.doc)


class SeasonStarterTests(unittest.TestCase):
    """2027-01-02: 34 men with four or more starts were missing on 17 of these teams (tools/nfl2k5_classic_teams_starts.py)."""

    # the source's name -> the name in our rows (shortened to fit, or written with its suffix)
    WRITTEN = {"J.C. Tretter": "JC Tretter", "Odell Beckham": "Odell Beckham Jr.", "Marquez Valdes-Scantling": "Marquez Valdes-S.",
               "Dominique Rodgers-Cromartie": "Dominique Rodgers-C.", "Byron Murphy": "Byron Murphy II", "Kenneth Walker": "Kenneth Walker III"}

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ct.ROOT / "tools"))
        import nfl2k5_classic_teams_starts as starts
        cls.tool, cls.data = starts, ct.Data.load()
        cls.teams = json.loads(starts.EVIDENCE.read_text(encoding="utf-8"))["teams"]
        cls.people = {k: v["players"] for k, v in json.loads((ct.DATA_DIR / "manifest.json").read_text(encoding="utf-8"))["teams"].items()}

    def test_nobody_with_four_starts_is_missing(self):
        self.assertEqual(set(self.teams) | {"seamen_2006"}, set(self.data.teams))
        for key, team in self.teams.items():
            rows = self.data.rosters[key]
            here = {(r["jersey"], r["last"].split()[-1].lower()) for r in rows} | {(r["first"] + " " + r["last"]).lower() for r in rows}
            for name, number, _position, _games, count in team["regulars"]:
                written = {name.lower(), self.WRITTEN.get(name, name).lower()}
                self.assertTrue(here & (written | {(str(number), w.split()[-1]) for w in written}), f"{key}: {name}, {count} starts")

    def test_who_left_and_who_stands_first(self):
        joined = 0
        for key, team in self.teams.items():
            rows, people = self.data.rosters[key], self.people[key]
            self.assertEqual(len(team["in"]), len(team["out"]), key)
            self.assertTrue(all(o["starts"] < self.tool.LEAST for o in team["out"]), key)
            names = {p["source_name"] for p in people}
            self.assertFalse(names & {o["source_name"] for o in team["out"]}, key)
            count = {id(r): team["starts"].get(p["source_name"], [0, 0])[1] for r, p in zip(rows, people)}
            for new in team["in"]:
                joined += 1
                self.assertIn(new["source_name"], names, key)
                group = sorted((r for r in rows if r["position"] == new["row"]["position"]), key=lambda r: int(r["depth"]))
                first = self.tool.FIRST.get(new["row"]["position"], 1)
                self.assertGreaterEqual(min(count[id(r)] for r in group[:first]), max([count[id(r)] for r in group[first:]] or [0]), key)
        self.assertEqual(joined, 34)

    def test_a_second_run_changes_nothing(self):
        files = {p.name: p.read_bytes() for p in ct.DATA_DIR.iterdir() if p.suffix in (".csv", ".json")}
        self.assertEqual(self.tool.apply(files), {})


if __name__ == "__main__":
    unittest.main()
