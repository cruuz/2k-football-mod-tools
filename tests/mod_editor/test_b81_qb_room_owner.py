"""b81 qb34: the quarterback room owner's fixed pages, byte authentication and Retail restore.

Allocator (DESIGN 5.1, test T14 in part): the owner takes 0x1529000..0x152BFFF in every request set, never advances the
pool cursor, and every other pool owner steps over the range whether or not the room is requested. Owner (T12 at
owner level, T15): Realistic then Retail is the source plus an empty reservation byte for byte; foreign bytes at any
hook site or in the page make status() read foreign and both levels refuse, with or without the page.
Real executables come from the private fixtures (b81 env.sh); those cases skip without them.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core import nfl2k5_memory_budget as budget  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

ROOM = ("nfl2k5_qb_room", "code", 0x3000, 0x1000)
HELMET_XBE_SHA = "98dd732945fb665a8d7fe771650d61c1098015cda4917ac83037059db477008e"
V09_XBE_SHA = "d78088f9ba47c6197e99ea540d0bc3d2c9255f7cd49152a77946be70dacab866"


def _room_row(rows):
    found = [r for r in rows if r["owner"] == ROOM[0]]
    return found[0] if len(found) == 1 else None


class AllocatorPlacementTests(unittest.TestCase):
    def test_constants_and_late_owner_order(self):
        self.assertEqual((space.QB_ROOM_OWNER, space.QB_ROOM_VA, space.QB_ROOM_SIZE), (ROOM[0], 0x1529000, 0x3000))
        self.assertEqual(space.QB_ROOM_REQUEST, ROOM)
        # C20: the trades page (fixed right after the room) follows the room; b81 helmet sides (review 11/22): the
        # side-numbers page, fixed right after the trades page; b81 CPU trades: its two pages after that; b81 integration
        # (#33, #35, #38): then the outcomes', classic crowd's and award vote's fixed pages (fixed pages never advance
        # the cursor, so their place among the late owners moves nobody)
        # b81 #45: and team building's pace page (seven fixed pages at 0x1535000) after the outcomes page
        # b81 sim-kickoff (SC3 + SC3b + R3-1..R3-3): CPU kicker range, CPU long field goals, and sim_outcomes_r3
        # appended before classic crowd/awards
        # merge round 3: + comp picks' two pages (W1) and stream-art's alternate-field and captain pages (W3, W2)
        # b81 sim-int-tail: + the interception roll's fixed page (s47int_tail); b81 MyNFL captains right before it
        # b81 ir-screen: + the Injured Reserve screen's pages and its 64 state bytes, the stadium sound page and its 160 bytes of state,
        # then the pool owners of 12/22 in this order: the practice places, CPU quarterbacks, the sprint limit, easier running, line play, the player pieces (128 MB),
        # the weather, and Majestic 13's light tables last (placed after every other owner, so they move nobody)
        pool = ("nfl2k5_practice_places", "nfl2k5_practice_places_state", "nfl2k5_practice_club_lock", "nfl2k5_two_minute_drill", "nfl2k5_two_minute_drill_state",
                "nfl2k5_cpu_passer_rules", "nfl2k5_carrier_burst", "nfl2k5_person_runs", "nfl2k5_line_play",
                "nfl2k5_guardian_cap_nxt", "nfl2k5_equipment_pieces", "nfl2k5_hair_pieces", "nfl2k5_helmet_types", "nfl2k5_super_bowl_patch",
                space.PLAY_CALLING_OWNER, space.PLAY_CALLING_STATE_OWNER, space.COACH_PICK_OWNER, space.COACH_PICK_STATE_OWNER,      # b81-playbooks: a fixed page and its state
                space.ROOKIE_CAPS_OWNER, "nfl2k5_super_bowl_sites",
                "nfl2k5_rain_snow", "nfl2k5_rain_snow_tables", "nfl2k5_rain_snow_state", "nfl2k5_snow_ground",      # b81 falling rain and snow, snow on the field
                "nfl2k5_majestic13_rig",
                "playcall_look", "nfl2k5_last_play_look", "pause_look", "nfl2k5_field_route_look", "nfl2k5_menu_look",      # the broadcast look, each piece a switch
                "nfl2k5_gamecast_live", "nfl2k5_roster_table", "nfl2k5_mynfl_pages", "nfl2k5_create_pages", "nfl2k5_player_card", "nfl2k5_moments_look",
                "nfl2k5_moments_look_state", "nfl2k5_game_ticker", "nfl2k5_loading_show", "nfl2k5_rest_pages", "nfl2k5_profile_pages", "nfl2k5_controller_assign", "nfl2k5_fantasy_leaders", "nfl2k5_team_select", "audible_look", "nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
                "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool")      # b82: the menus, area by area, the new league settings always last; hotfix 81.1: the overturn log, 81.2: the suggested call after all; b82: the menus, area by area, the new league settings always last; hotfix 81.1: the overturn log, 81.2: the career starter after all
        self.assertEqual(space.LATE_OWNERS[-len(pool):], pool)
        self.assertEqual(set(pool) & set(space.FIXED_PAGE_OWNERS), {space.PLAY_CALLING_OWNER})
        self.assertEqual(space.LATE_OWNERS[-len(pool) - 27:-len(pool)], (ROOM[0], space.QB_TRADES_OWNER, space.HELMET_SIDES_OWNER,
                                                   space.CPU_TRADES_OWNER, space.SIM_OUTCOMES_OWNER,
                                                   space.TEAM_BUILDING_PACE_OWNER, space.CPU_KICK_RANGE_OWNER,
                                                   space.CPU_LONG_FG_OWNER, space.SIM_OUTCOMES_R3_OWNER,
                                                   space.SIM_OUTCOMES_STATE_OWNER, space.CPU_TRADES_STATE_OWNER,
                                                   space.HELMET_SIDES_STATE_OWNER, space.GADGET_STATE_OWNER,
                                                   space.QB_ROOM_TAIL_OWNER,
                                                   space.CLASSIC_CROWD_OWNER, space.AWARDS_OWNER,
                                                   space.COMP_PICKS_OWNER, space.COMP_PICKS_STATE_OWNER,
                                                   space.ALT_FIELD_OWNER, space.CAPTAIN_PATCH_OWNER,
                                                   space.MYNFL_CAPTAINS_OWNER, space.SIM_INT_TAIL_OWNER,
                                                   space.IR_SCREEN_OWNER, space.PRACTICE_SQUAD_PAGE_OWNER,
                                                   space.IR_SCREEN_STATE_OWNER,
                                                   space.STADIUM_SOUND_OWNER, space.STADIUM_SOUND_STATE_OWNER))
        self.assertIn(ROOM, space.dormant_union())

    def test_the_room_alone_and_in_the_dormant_union_sits_at_its_fixed_pages(self):
        for name, requests in (("alone", [ROOM]), ("legacy flag", None), ("dormant union", list(space.dormant_union()))):
            with self.subTest(case=name):
                report = space.plan([ROOM], scaleout=False) if requests is None else space.plan(requests)
                row = _room_row(report["allocations"])
                self.assertEqual((row["va"], row["size"], row["align"]), (0x1529000, 0x3000, 0x1000))
                # C20: the dormant union also carries the trades page right after the room (0x152C000..0x152CFFF) and
                # (b81 helmet sides) the side-numbers page after it (0x152D000..0x152DFFF).
                # b81 CPU trades: + 0x152E000..0x152FFFF; b81 integration (#33, #37, #38): + the award vote, classic crowd
                # and SportsCenter news pages; b81 integration task 7: + the numbers page (0x1530000, which the mapping
                # already spanned) and the simulated outcomes' page, so the dormant union ends at 0x1534FFF
                # b81 #45: + the pace page's seven pages; b81 W^X: + five fixed pages (0x153D000..0x1541FFF)
                # merge round 3: + stream-art 0x1544000/0x1545000 and comp picks 0x1546000/0x1547000
                # b81 sim-int-tail: + the interception roll's page 0x1550000, so the union ends at 0x1551000
                # b81-playbooks: + its 256 state bytes and Majestic 13's tables behind them, the union ends at 0x1553000
                # b81 Coach's Pick: + two code pages and a page for its state in front of Majestic 13's page: 0x1556000
                # the 2-Minute Drill's words on a page without code (12/23): two pages more, 0x1558000
                # b81 broadcast look: + sixteen pages for the call screen, last play card, pause menu and field art: 0x1568000
                # b81 rain and snow, in front of the light rig: three pages more: 0x156B000
                # b82 menus: + thirty-two pages of code and three of state: 0x158E000
                # and the areas behind them with the new league settings: 0x1672000
                # Fantasy Leaders: + nine pages of code, one of state, the table of the real seasons: 0x1657000
                # Team Select: + nine pages: 0x166D000
                # b81 the open receiver's catch: + one page, behind the state of the new league: 0x1673000
                # b81 the quarterback's broken tackle: + one page for its state: 0x1674000
                # hotfix 81.1 the overturn log: + a page for its code and one for its state: 0x1676000
                # hotfix 81.2 the suggested call, the career starter and the fantasy draft: + one page of code, one of state: 0x1678000
                end = 0x1678000 if name == "dormant union" else 0x152C000
                self.assertEqual(report["file_size"] - space.SCALE3_FILE_SIZE, end - space.POOL_VA)

    def test_adding_the_room_moves_no_row_and_does_not_advance_the_cursor(self):
        union = [r for r in space.dormant_union() if r[0] not in (ROOM[0], space.QB_TRADES_OWNER)]
        before = space.plan(union)["allocations"]
        after = space.plan(union + [ROOM])["allocations"]
        self.assertEqual([r for r in before if r["owner"] != space.DIRECTORY_OWNER and r not in after], [])
        # A pool owner planned after the room still starts at the cursor below it, not above 0x152C000.
        later = ("zz_synthetic_after_room", "code", 0x100, 16)
        with_room = space.plan(union + [ROOM, later])["allocations"]
        without = space.plan(union + [later])["allocations"]
        self.assertEqual(next(r for r in with_room if r["owner"] == later[0])["va"],
                         next(r for r in without if r["owner"] == later[0])["va"])
        self.assertLess(next(r for r in with_room if r["owner"] == later[0])["va"], 0x1529000)

    def test_every_other_pool_owner_steps_over_the_range_even_without_the_room(self):
        # An owner that would straddle 0x1529000 is placed after the room's pages whether or not the room is requested,
        # so an owner installed first can never take the room's address. (On the old code it straddled the range.)
        # C20: the span stepped over is the room's three pages and the trades page, 0x1529000..0x152CFFF; b81 helmet sides
        # (review 11/22): it also holds the side-numbers page, so it ends at 0x152DFFF; b81 CPU trades: and its two pages,
        # so it ends at 0x152FFFF.
        filler = ("aa_synthetic_filler", "code", 0x1529000 - 0x80 - space.POOL_VA - space.PAGE, space.PAGE)
        # Both are larger than the v3 code run holds, so both go whole to the pool, in name order.
        straddle = ("ab_synthetic_straddle", "code", 0x20000, 16)
        for requests in ([filler, straddle], [filler, straddle, ROOM]):
            with self.subTest(room=ROOM in requests):
                rows = space.plan(requests)["allocations"]
                placed = next(r for r in rows if r["owner"] == straddle[0])
                # b81 integration (#32, #33, #35-#38): the span ends at 0x1530000 (CPU trades' two pages); from there the
                # 0x20000-byte owner would straddle the numbers page (0x1530000), the award vote (0x1531000), the classic
                # crowd (0x1532000), the SportsCenter news page (0x1533000) and the outcomes page (0x1534000), so it steps
                # past all five
                # b81 #45 + b81 W^X: past the pace page and the five W^X fixed pages (ending at 0x1542000); merge
                # round 3: the 0x20000-byte owner would then straddle the art and comp-picks pages, so it ends past them
                # b81 sim-int-tail: from 0x1548000 it would straddle the interception page (0x1550000), so it ends past it
                self.assertEqual(placed["va"], space.SIM_INT_TAIL_VA + space.SIM_INT_TAIL_SIZE)
                self.assertEqual(space.FIXED_SPAN_END, 0x1530000)
                for row in rows:
                    if row["owner"] != ROOM[0]:
                        self.assertFalse(row["va"] < 0x1530000 and row["va"] + row["size"] > 0x1529000, row)

    def test_an_owner_bumped_over_the_ownership_page_also_steps_over_the_room(self):
        ownership = (space.FRANCHISE_OWNERSHIP, "code", space.FRANCHISE_OWNERSHIP_SIZE, 16)
        filler = ("aa_synthetic_filler", "code", 0x1528000 - 0x80 - space.POOL_VA - space.PAGE, space.PAGE)
        bumped = ("ab_synthetic_bumped", "code", 0x20000, 16)
        rows = space.plan([filler, bumped, ownership])["allocations"]
        # past trades, side numbers and CPU trades, then (b81 integration) past the numbers, award vote, classic crowd,
        # SportsCenter news and outcomes pages it would otherwise straddle
        # b81 #45 + b81 W^X: past the pace page and the five W^X fixed pages (0x1542000); merge round 3: and past
        # the art (0x1544000, 0x1545000) and comp-picks (0x1546000, 0x1547000) pages, so it lands at 0x1548000
        # b81 sim-int-tail: a 0x20000-byte owner at 0x1548000 would straddle the interception page 0x1550000: 0x1551000
        self.assertEqual(next(r for r in rows if r["owner"] == bumped[0])["va"], 0x1551000)

    def test_a_foreign_room_request_is_refused(self):
        for request in (("nfl2k5_qb_room", "code", 0x2000, 0x1000), ("nfl2k5_qb_room", "data", 0x3000, 0x1000)):
            with self.subTest(request=request), self.assertRaisesRegex(ValueError, "quarterback room"):
                space.plan([request])

    def test_allocator_fixture_is_the_dormant_union(self):
        rows = json.loads((ROOT / "tests/fixtures/nfl2k5_allocator_beta62_requests.json").read_text(encoding="utf-8"))
        self.assertIn(list(ROOM), rows)
        self.assertEqual({tuple(r) for r in rows}, set(space.dormant_union()))


class MemoryBudgetTests(unittest.TestCase):
    def test_the_room_row_follows_the_quarterback_option_unless_named(self):
        # The floor rides with injuries above zero (project rule); piece 3 where its handed-over bits apply.
        from mod_editor.core import nfl2k5_qb_room as room
        piece3 = room.REALISTIC_STAGES & room.PIECE3_BITS
        needs = {"k128_memory": True, "depth_locks": True, "depth_chart_rows": True}
        cases = (({"sim_qb_injuries": "realistic", **needs}, True), ({"sim_qb_injuries": "custom", **needs}, True),
                 ({"sim_qb_injuries": "realistic", "k128_memory": True}, True),
                 ({"sim_qb_injuries": "custom", "sim_qb_injury_rate": 0.0, **needs}, bool(piece3)),
                 ({"sim_qb_injuries": "custom", "sim_qb_injury_rate": 0.0, "k128_memory": True}, False),
                 ({"sim_qb_injuries": "retail", **needs}, False), (needs, False),
                 ({"sim_qb_injuries": "realistic", "qb_room": "retail", **needs}, True),
                 ({"qb_room": "realistic"}, bool(piece3)))
        for opts, expected in cases:
            with self.subTest(opts=opts):
                self.assertEqual("qb_room" in budget.owners(opts, 128), expected)
        self.assertEqual(budget.BUILD_OWNER_BYTES["qb_room"], (0x3000, 0, 0, 0, 0))

    def test_the_resident_executable_reaches_the_end_of_the_room(self):
        base = {"k128_memory": True, "sim_qb_injuries": "realistic", "depth_locks": True, "depth_chart_rows": True}
        with_room = budget.xbe_resident(base, 128)
        # Custom 0 keeps slice 1's bank but needs no floor, and without depth locks piece 3 is left out: no room.
        without = budget.xbe_resident(dict(base, sim_qb_injuries="custom", sim_qb_injury_rate=0.0, depth_locks=False), 128)
        # The quarterback bank ends at 0x1528000; the room's pages end at 0x152C000.
        # merge round 3 (sim-int-tail note b): the room installs its W^X tail page too (nfl2k5_qb_room.REQUESTS,
        # stream-yards: 0x1541000), and the model now counts every fixed page an owner claims, so the resident
        # executable reaches the end of the tail page.
        self.assertEqual(with_room - without, space.QB_ROOM_TAIL_VA + space.QB_ROOM_TAIL_SIZE - 0x1528000)


def _private(variable, sha):
    path = Path(os.environ.get(variable, ""))
    if not path.is_file():
        raise unittest.SkipTest(f"private fixture {variable} is absent")
    from mod_editor.core import mod_build
    data = mod_build._xbe_bytes(path)
    if hashlib.sha256(data).hexdigest() != sha:
        raise unittest.SkipTest(f"{variable} is not the pinned executable")
    return data


class OwnerTests(unittest.TestCase):
    """Owner level on the reviewed v0.10 helmet test executable (98dd7329) with the injury option Realistic (slices 1 to 3
    since the merge of 5854e5144: 501b8412; with scoring and revision 4 at the integration merge: f3a22805; slice 1
    alone gave 9f435b38)."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_qb_room as room, nfl2k5_sim_qb_injuries as qb
        cls.room, cls.code = room, room._code()
        cls.source = _private("NFL2K5_B81_REVIEWED_TEST_DISC", HELMET_XBE_SHA)
        cls.slice1, _ = qb.apply(cls.source, "realistic")
        # Page mechanics on a D1 page through the calibration path (the Studio installs no piece 3 bit at the floor
        # handover, and its Realistic needs modern IR, which this executable lacks).
        cls.applied, cls.receipt = room.install_stages(cls.slice1, cls.code.STAGE_D1)

    def test_settings_and_status(self):
        room = self.room
        # b81 integration merge of qb34 (scoring + stability revision 4): f3a22805 (was 501b8412 at 5854e5144, 9f435b38
        # for slice 1 alone)
        # combined calibration levers (merge queue item 15: QB_CHANCE_SCALE 1.06, breakaway stop 68): 68c9db2e (was f3a22805)
        # b81 game outcomes (QB option revision 5: the kicker and punter rows, only while both specialists play):
        # 1acfdcae (was 68c9db2e)
        # b81 scoring2 (simulated scoring revision 3: unclassed-drive def TD credit + stop 48): 9e843819 (was 1acfdcae)
        # b81 round2-fixes (scoring2 rz_gate/catch_gate outcomes-installed guard on 0x106480): e63c9192 (was 9e843819)
        # stream-yards QBMEDv6 (4edaaab5 on its own base) on top of the round2 guard, merged at round 3: 5f1770d7
        # menu version, simulated seasons fitted on the 2026 ratings: ecc1ab9c (was 5f1770d7)
        # menu version, simulated tackles, completions and sacks credit the play's own yards: 6c73f866 (was ecc1ab9c)
        self.assertEqual(hashlib.sha256(self.slice1).hexdigest()[:8], "6c73f866")
        self.assertEqual(room.read_settings(self.slice1), {"status": "retail", "mode": "retail", "reserved": False,
                                                           "va": None})
        settings = room.read_settings(self.applied)
        self.assertEqual((settings["status"], settings["stages"], settings["shadow"], settings["va"]),
                         ("applied", self.code.STAGE_D1, False, 0x1529000))
        # E1/E2 hand-over (C21): D1, D2, D3 (256), D4 (4), E1 (8) and E2 (32) ship; the floor comes from the injury
        # level (bit 64 alone since the floor review), and E1/E2 only where the floor and piece 3 are both installed,
        # so Realistic installs 367 (327 at the D3/D4 hand-over, 67 at the floor hand-over).
        c = self.code
        self.assertEqual((room.REALISTIC_STAGES, room.SHADOW_DEFAULT),
                         (c.STAGE_D1 | c.STAGE_D2 | c.STAGE_D4 | c.STAGE_D3 | c.STAGE_SIGN | c.STAGE_E2, False))
        self.assertEqual((room.FLOOR_STUDIO_STAGES, room.realistic_stages()), (64, 367))
        self.assertEqual((room.studio_stages(True, False), room.studio_stages(False, True)), (64, 263))
        self.assertEqual(room.stage_names(367), ["D1 veteran or rookie", "D2 the kid's turn", "D3 benched for poor play",
                                                 "D4 returning starter", "E1 emergency backup signing",
                                                 "E2 better quarterback while the starter is out", "floor"])
        self.assertFalse(room.REALISTIC_STAGES & c.STAGE_TRADE)
        self.assertEqual(settings["stage_names"], ["D1 veteran or rookie"])
        row = _room_row(space.layout(self.applied)["allocations"])
        self.assertEqual((row["va"], row["size"]), (0x1529000, 0x3000))

    def test_the_page_and_sites_hold_exactly_the_linked_template(self):
        code, image = self.code, XbeImage(self.applied)
        record = code.settings_record(code.STAGE_D1, shadow=False)
        self.assertEqual(image.read(0x1529000, 0x3000), code.page_bytes(0x1529000, record))
        for label, at, original, patched in code.sites(0x1529000, code.STAGE_D1):
            self.assertEqual(image.read(at, 5), patched, label)
            self.assertEqual(XbeImage(self.slice1).read(at, 5), original, label)
        sign = next(h for h in code.HOOKS if h[2] == "sign_entry")
        self.assertEqual(image.read(sign[0], 5), sign[1])

    def test_realistic_then_retail_is_the_source_plus_the_empty_reservation(self):
        room = self.room
        retail, receipt = room.apply(self.applied, "retail")
        reserved, _ = space.extend_scaleout(self.slice1, room.REQUESTS)
        self.assertEqual(retail, reserved)
        self.assertEqual(receipt["status"], "retail")
        self.assertEqual(XbeImage(retail).read(0x1529000, 0x3000), b"\xcc" * 0x3000)
        self.assertEqual(room.read_settings(retail)["reserved"], True)
        self.assertEqual(room.install_stages(retail, self.code.STAGE_D1)[0], self.applied)
        self.assertEqual(room.apply(self.slice1, "retail"), (self.slice1, room.apply(self.slice1, "retail")[1]))
        self.assertEqual(room.apply(self.slice1, "retail")[1]["changed_bytes"], 0)
        again, receipt = room.install_stages(self.applied, self.code.STAGE_D1)
        self.assertEqual((again, receipt["status"]), (self.applied, "already_applied"))

    def test_a_calibration_record_is_recognized_and_replaced_by_the_studio_record(self):
        room, code = self.room, self.code
        record = code.settings_record(code.STAGE_D1 | code.STAGE_D2D3, shadow=False, h0_ppm=12500)
        page = code.page_bytes(0x1529000, record)
        custom = room._patch(self.applied, [(0x1529000, XbeImage(self.applied).read(0x1529000, 0x3000), page)])
        settings = room.read_settings(custom)
        self.assertEqual((settings["status"], settings["stages"], settings["shadow"], settings["h0_ppm"]),
                         ("applied", 3, False, 12500))
        self.assertEqual(room.install_stages(custom, code.STAGE_D1)[0], self.applied)

    def test_a_signing_stage_page_links_the_ir_store_and_retail_restores_all_three_sites(self):
        from mod_editor.core import nfl2k5_injured_reserve as ir, nfl2k5_franchise_economy as economy
        room, code = self.room, self.code
        stages = code.STAGE_D1 | code.STAGE_SIGN | code.STAGE_E2  # only E2 reads the IR store link
        # b81 #49 (the re-check's item 3): a signing page reads as current only beside the economy's health test, so
        # the page goes on the executable with its economy (revision 7 on this disc) upgraded, as the Studio routes do
        applied = room.install_stages(economy.apply(self.slice1)[0], code.STAGE_D1)[0]
        store = ir.store_va(applied)
        self.assertTrue(store)
        record = code.settings_record(stages, shadow=True)
        page = code.page_bytes(0x1529000, record, ir_store_va=store)
        self.assertEqual(page[code.LINK_IR_STORE:code.LINK_IR_STORE + 4], store.to_bytes(4, "little"))
        edits = [(0x1529000, XbeImage(applied).read(0x1529000, 0x3000), page)]
        edits += [(at, original, patched) for label, at, original, patched in code.sites(0x1529000, stages)
                  if label == "sign_entry"]
        self.assertEqual(len(edits), 2)
        self.assertEqual(room._ir_store_va(applied, code.STAGE_D1 | code.STAGE_SIGN), 0)
        signing = room._patch(applied, edits)
        settings = room.read_settings(signing)
        self.assertEqual((settings["status"], settings["stages"]), ("applied", stages))
        # the same page beside the disc's own economy (no health test) is a half-installed executable
        old = room.read_settings(room._patch(self.applied, [(0x1529000, XbeImage(self.applied).read(0x1529000, 0x3000),
                                                                page)] + edits[1:]))
        self.assertEqual(old["status"], "foreign")
        self.assertIn("health test (revision 12)", old["reason"])
        unlinked = code.page_bytes(0x1529000, record, ir_store_va=0)
        self.assertEqual(room.status(room._patch(signing, [(0x1529000, page, unlinked)])), "foreign")
        retail, _ = room.apply(signing, "retail")
        self.assertEqual(retail, room.apply(applied, "retail")[0])
        sign_at, sign_retail = next((h[0], h[1]) for h in code.HOOKS if h[2] == "sign_entry")
        self.assertEqual(XbeImage(retail).read(sign_at, 5), sign_retail)
        self.assertTrue(room.requirements(self.applied, stages))  # 4a needs modern IR and ownership applied
        # C20: bit 16 is installable (its own page, nfl2k5_qb_trades); its needs are named, never skipped.
        self.assertTrue(all(m.startswith("Quarterback trades need") or "128 MB" in m
                            for m in room.requirements(self.applied, code.STAGE_TRADE)))

    def test_foreign_site_bytes_are_refused_with_and_without_the_page(self):
        room = self.room
        for name, image in (("no page", self.slice1), ("page", self.applied),
                            ("empty reservation", room.apply(self.applied, "retail")[0])):
            for at, original, label, _stage in self.code.HOOKS:
                with self.subTest(image=name, site=label):
                    xbe = XbeImage(image)
                    data = bytearray(image)
                    offset = xbe.offset(at + 1, 1)
                    data[offset] ^= 0x40
                    foreign = bytes(data)
                    self.assertEqual(room.status(foreign), "foreign")
                    for level in room.LEVELS:
                        with self.assertRaisesRegex(ValueError, "not recognized"):
                            room.apply(foreign, level)

    def test_foreign_page_bytes_are_refused(self):
        room = self.room
        xbe = XbeImage(self.applied)
        for name, va in (("code", 0x1529004), ("settings", 0x1529000 + self.code.SETTINGS_OFFSET + 12),
                         ("link word", 0x1529000 + self.code.LINK_IR_STORE), ("counters", 0x1529000 + 0x2040),
                         ("ring", 0x1529000 + 0x2400), ("tail", 0x152BFFF)):
            with self.subTest(span=name):
                data = bytearray(self.applied)
                data[xbe.offset(va, 1)] ^= 0x01
                foreign = bytes(data)
                self.assertEqual(room.status(foreign), "foreign")
                for level in room.LEVELS:
                    with self.assertRaises(ValueError):
                        room.apply(foreign, level)
        retail = room.apply(self.applied, "retail")[0]
        data = bytearray(retail)
        data[XbeImage(retail).offset(0x152A000, 1)] = 0x90
        self.assertEqual(room.status(bytes(data)), "foreign")

    def test_realistic_needs_the_standard_executable_and_its_dependencies(self):
        retail = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
        if not retail.is_file():
            self.skipTest("the private retail default.xbe is absent")
        payload = retail.read_bytes()
        self.assertEqual(len(self.room.requirements(payload, self.code.STAGE_D1)), 3)
        self.assertEqual(self.room.status(payload), "retail")
        with self.assertRaisesRegex(ValueError, "128 MB standard executable"):
            self.room.apply(payload, "realistic")
        self.assertEqual(self.room.apply(payload, "retail")[0], payload)


class FloorOwnerTests(unittest.TestCase):
    """The floor's owner side (DESIGN addendum F1 to F8): stage bit 64, the 0x248010 site for bit 8 or 64, the native
    signing routine the last resort enters (F7.5) authenticated, the floor's needs, Retail restoring everything."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_qb_room as room, nfl2k5_sim_qb_injuries as qb
        cls.room, cls.code = room, room._code()
        cls.source = _private("NFL2K5_B81_REVIEWED_TEST_DISC", HELMET_XBE_SHA)
        cls.slice1, _ = qb.apply(cls.source, "realistic")
        # b81 integration (practice squad merge): the helmet disc's economy is revision 7, which reads "legacy" since
        # revision 8; the floor needs the current economy, so the fixture upgrades it in place as the Studio routes do.
        from mod_editor.core import nfl2k5_franchise_economy as economy
        cls.slice1, _ = economy.apply(cls.slice1)

    def _changed(self, payload, va, data):
        image, out = XbeImage(payload), bytearray(payload)
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
        return bytes(out)

    def test_star_retention_reads_the_same_with_the_signing_call(self):
        # nfl2k5_star_retention authenticates the weekly advance's stage-6 caller window 0x247FD7..0x248015, which holds
        # the 0x248010 call the floor (and stage 4a) replaces; only the room's own call into its page is accepted.
        from mod_editor.core import nfl2k5_injured_reserve as ir, nfl2k5_star_retention as retention
        room = self.room
        base, _ = ir.apply(self.slice1, "modern", standard_guard=True)
        floor, _ = room.apply(base, "realistic", stages=room.STAGE_FLOOR | 1)
        self.assertEqual(retention.status(base), retention.status(floor))
        self.assertEqual(retention.status(floor), "applied")
        self.assertEqual(retention.apply(floor)[1]["status"], "already_applied")
        other = room._patch(floor, [(0x248010, XbeImage(floor).read(0x248010, 5), bytes.fromhex("e800000000"))])
        self.assertEqual(retention.status(other), "foreign")

    def test_the_floor_bit_and_its_site(self):
        room, code = self.room, self.code
        self.assertEqual((room.STAGE_FLOOR, room.STAGE_OVER_CAP), (64, 128))
        self.assertEqual((code.STAGE_FLOOR, code.STAGE_OVER_CAP, code.STAGE_MASK), (64, 128, 511))  # D3 = 256
        labels = {label: at for label, at, _o, _p in room._sites(0x1529000, code.STAGE_D1)}
        # Floor review step 2: 0x24807A enters end_entry (room_entry's pass, then the end-of-advance floor) and the
        # floor adds the stage advance's 0x248687.
        self.assertEqual(labels, {"pregame_entry": 0x247DCA, "end_entry": 0x24807A})
        self.assertEqual({label: at for label, at, *_ in room._sites(0x1529000, room.STAGE_FLOOR)},
                         {"pregame_entry": 0x247DCA, "end_entry": 0x24807A, "sign_entry": 0x248010,
                          "stage_entry": 0x248687})
        self.assertEqual(room._site_stages(room.STAGE_FLOOR) & code.STAGE_SIGN, code.STAGE_SIGN)
        self.assertEqual(room._site_stages(code.STAGE_D1), code.STAGE_D1)
        self.assertFalse(room.REALISTIC_STAGES & room.STAGE_FLOOR)  # set only at the floor handover, by the lead

    def test_over_the_cap_is_retired_and_the_ungated_entry_is_not_read(self):
        # Floor review F1(b), route A: the floor signs only through the gated routine and never over the cap, so bit 128
        # is refused for new installs and the native signing routine 0x322BB0..0x322DF1 is no longer the owner's to read.
        from mod_editor.core import nfl2k5_injured_reserve as ir
        room = self.room
        base, _ = ir.apply(self.slice1, "modern", standard_guard=True)
        for stages in (room.STAGE_OVER_CAP, room.STAGE_FLOOR | room.STAGE_OVER_CAP):
            with self.subTest(stages=stages):
                with self.assertRaisesRegex(ValueError, "over the cap is retired"):
                    room.apply(base, "realistic", stages=stages)
        floor, _ = room.apply(base, "realistic")
        for name, va in (("entry", 0x322BB0), ("body start", 0x322BB6), ("body", 0x322C40), ("return", 0x322DEE)):
            with self.subTest(case=name):
                changed = room._patch(floor, [(va, XbeImage(floor).read(va, 1), b"\xcc")])
                self.assertEqual(room.status(changed), "applied")
                self.assertEqual(room.apply(changed, "retail")[0],
                                 room._patch(room.apply(floor, "retail")[0],
                                             [(va, XbeImage(floor).read(va, 1), b"\xcc")]))
                self.assertFalse(any("native signing routine" in line
                                     for line in room.requirements(changed, room.STAGE_FLOOR)))

    def test_the_stage_advance_site(self):
        # Floor review step 2 (01535a35b): 0x248687, the stage advance's call 0x27EDF0 where every case converges, enters
        # stage_entry for bit 64 only. It is authenticated with the other sites and Retail restores it.
        from mod_editor.core import nfl2k5_injured_reserve as ir
        room, code = self.room, self.code
        site, retail = 0x248687, bytes.fromhex("e864670300")
        self.assertIn((site, retail, "stage_entry", room.STAGE_FLOOR), code.HOOKS)
        base, _ = ir.apply(self.slice1, "modern", standard_guard=True)
        empty = space.extend_scaleout(base, room.REQUESTS)[0]
        floor, receipt = room.apply(base, "realistic", stages=room.STAGE_FLOOR)
        self.assertIn(hex(site), receipt["sites"])
        call = XbeImage(floor).read(site, 5)
        self.assertEqual(call[0], 0xE8)
        self.assertEqual(site + 5 + int.from_bytes(call[1:], "little", signed=True), room.VA + code.LABELS["stage_entry"])
        piece3, _ = room.apply(base, "realistic", stages=code.STAGE_D1 | code.STAGE_D2)
        self.assertEqual(XbeImage(piece3).read(site, 5), retail)  # no floor, no stage advance call
        self.assertEqual(room.apply(floor, "retail")[0], empty)
        self.assertEqual(XbeImage(empty).read(site, 5), retail)
        foreign_call = bytes.fromhex("e800000000")
        for name, payload in (("floor page", floor), ("empty reservation", empty), ("piece 3 page", piece3)):
            with self.subTest(case=name):
                changed = room._patch(payload, [(site, XbeImage(payload).read(site, 5), foreign_call)])
                self.assertEqual(room.status(changed), "foreign")
                for level in ("retail", "realistic"):
                    with self.assertRaisesRegex(ValueError, "not recognized"):
                        room.apply(changed, level)

    def test_the_economy_routines_the_floor_calls_are_authenticated(self):
        room = self.room
        self.assertIsNone(room.floor_economy_problem(self.slice1))
        retail = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
        if retail.is_file():
            self.assertIn("restructure", room.floor_economy_problem(retail.read_bytes()))
        for name, va, data, word in (("restructure", 0x3B9F60, b"\xc3", "restructure"),
                                     ("cut-down jump", room.SMART_CUT + 1, b"\x00", "smart cut"),
                                     ("smart cut body", 0x3E21D4, b"\xcc", "smart cut")):
            with self.subTest(case=name):
                self.assertIn(word, room.floor_economy_problem(self._changed(self.slice1, va, data)))

    def test_the_floors_needs(self):
        room, code = self.room, self.code
        self.assertEqual(room.requirements(self.slice1, code.STAGE_D1), [])
        needs = room.requirements(self.slice1, code.STAGE_D1 | room.STAGE_FLOOR)
        # The helmet test executable has the economy and the practice squad but not modern IR or the ownership page.
        self.assertEqual(needs, ["Emergency quarterback signings need modern injured reserve.",
                                 "Emergency quarterback signings need the franchise ownership safeguards."])
        foreign = self._changed(self.slice1, 0x3B9F60, b"\xc3")
        self.assertIn("The quarterback floor found unrecognized code in the economy's restructure (0x3B9F60).",
                      room.requirements(foreign, code.STAGE_D1 | room.STAGE_FLOOR))
        # Without the floor bit the economy's routines are not the owner's business (the changed byte also breaks the
        # section digest the other owners check, so only the floor's own line is compared).
        self.assertFalse(any("restructure" in line for line in room.requirements(foreign, code.STAGE_D1)))
        with self.assertRaisesRegex(ValueError, "over the cap is retired"):
            room.requirements(self.slice1, code.STAGE_D1 | room.STAGE_FLOOR | room.STAGE_OVER_CAP)

    def test_install_stages_needs_modern_ir_and_ownership_and_round_trips(self):
        from mod_editor.core import nfl2k5_injured_reserve as ir
        room, code = self.room, self.code
        stages = code.STAGE_D1 | room.STAGE_FLOOR
        with self.assertRaisesRegex(ValueError, "modern injured reserve"):
            room.install_stages(self.slice1, stages)
        upgraded, _ = ir.apply(self.slice1, "modern", standard_guard=True)  # the real IR installer adds ownership
        floor, receipt = room.install_stages(upgraded, stages)
        settings = room.read_settings(floor)
        self.assertEqual((settings["status"], settings["stages"], settings["shadow"]), ("applied", stages, False))
        self.assertEqual(receipt["sites"], ["0x247dca", "0x24807a", "0x248010", "0x248687"])
        empty = space.extend_scaleout(upgraded, room.REQUESTS)[0]
        self.assertEqual(room.apply(floor, "retail")[0], empty)
        self.assertEqual(room.install_stages(empty, stages)[0], floor)
        self.assertEqual(room.apply(floor, "realistic")[0], room.apply(empty, "realistic")[0])  # Studio record wins
        self.assertEqual(room.status(self._changed(floor, 0x3B9F60, b"\xc3")), "foreign")

    def test_49_the_current_page_reads_beside_the_economys_health_test(self):
        """b81 #49 (the re-check's item 3): the current page's signings mirror the economy's revision-12 health test
        (pick_at, the floor's choose, the trades page's free_agent), so a page with the signing or floor stages reads as
        current only when every part of that test (PICKER_PARTS: two windows and three calls) holds what the economy
        writes. Each part put back to retail, or one byte changed, reads foreign and names it; a page without those
        stages (D1 alone) still reads applied."""
        from mod_editor.core import nfl2k5_injured_reserve as ir, nfl2k5_franchise_economy as economy
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        room, code = self.room, self.code
        upgraded, _ = ir.apply(self.slice1, "modern", standard_guard=True)
        floor, _ = room.install_stages(upgraded, code.STAGE_D1 | room.STAGE_FLOOR)
        d1, _ = room.install_stages(upgraded, code.STAGE_D1)
        self.assertEqual((room.status(floor), room.status(d1)), ("applied", "applied"))
        retail = XbeImage(retail_bytes())
        parts = [site for site in economy.sites() if site.va in economy.PICKER_PARTS]
        # b82: this disc has MyCareer, so one of the 19 places that keep MyPlayer from an automatic cut lies in the wish scan's window;
        # without them every part is the economy's own, and each part is changed from what really stands in the executable
        self.assertEqual(economy.career_pick_status(floor), "applied")
        plain, built = XbeImage(economy.without_career_pick(floor)), XbeImage(floor)
        self.assertEqual([site.va for site in parts if built.read(site.va, len(site.patched)) != site.patched], [0x324730])
        for site in parts:
            original = retail.read(site.va, len(site.patched))
            self.assertNotEqual(original, site.patched)
            self.assertEqual(plain.read(site.va, len(site.patched)), site.patched)
            written = built.read(site.va, len(site.patched))
            changed = written[:-1] + bytes([written[-1] ^ 1])
            for how, data in (("retail", original), ("not recognized", changed)):
                with self.subTest(part=hex(site.va), how=how):
                    settings = room.read_settings(room._patch(floor, [(site.va, written, data)]))  # sealed
                    self.assertEqual(settings["status"], "foreign")
                    self.assertIn(f"health test (revision 12): its code at {site.va:#x} is {how}", settings["reason"])
                    self.assertEqual(room.status(room._patch(d1, [(site.va, written, data)])), "applied")
        self.assertEqual({site.va for site in parts}, {0x3E9340, 0x322BE4, 0x322C59, 0x324730, 0x324321})

    def test_a_floor_page_installs_the_signing_site_and_retail_restores_everything(self):
        room, code = self.room, self.code
        if not hasattr(code, "STAGE_FLOOR"):
            self.skipTest("the page template has no floor yet ([native] commits it)")
        applied, _ = room.install_stages(self.slice1, code.STAGE_D1)
        stages = code.STAGE_D1 | room.STAGE_FLOOR
        record = code.settings_record(stages)
        page = code.page_bytes(0x1529000, record, ir_store_va=room._ir_store_va(applied, stages))
        edits = [(0x1529000, XbeImage(applied).read(0x1529000, 0x3000), page)]
        edits += [(at, original, patched) for label, at, original, patched in room._sites(0x1529000, stages)
                  if label in ("sign_entry", "stage_entry")]
        self.assertEqual(len(edits), 3)
        floor = room._patch(applied, edits)
        self.assertEqual((room.read_settings(floor)["status"], room.read_settings(floor)["stages"]), ("applied", stages))
        self.assertEqual(room.apply(floor, "retail")[0], room.apply(applied, "retail")[0])
        restructure = room._patch(floor, [(0x3B9F60, XbeImage(floor).read(0x3B9F60, 1), b"\xc3")])
        self.assertEqual(room.status(restructure), "foreign")



class PreviousRevisionTests(unittest.TestCase):
    """Pages an earlier revision's Studio wrote ([validator]'s finding at c8683ea7e, lead's request): the floor handover
    (template 75257128, stage set 192; the P2a candidate c93f6c0d), the reviewed stage 0 + 3a page (78d3633d3, stage
    set 1; candidate 4af354d7) and the D1 + D2 handover (template 65259084 at 692062151, 195; the P6 candidate
    72a78fce). They read "previous"; Realistic upgrades them in place to the current template
    (the bytes of a fresh install on the same source, no allocator row moves); Retail restores the source plus the
    empty reservation; any other page is still foreign. The previous executables are rebuilt here from the frozen
    templates and must equal the hashes recorded when those revisions were built."""

    # b81 merge of 5854e5144 (slices 2 and 3): the injury option's Realistic now writes slices 1 to 3, so every rebuilt
    # previous executable differs from the one its panel ran (on slice 1 alone). Re-pinned to the rebuilds at the merged
    # head; the panel executables were, in order: 72a78fce (P6 candidate at 692062151), 9e1f2b83 (P6-final at
    # 66d8a7e1b), 58462a62 (P2a-final at 66d8a7e1b), c93f6c0d / a0a81494 (floor handover), 4af354d7 / 6aef88eb (3a).
    # Integration merge of qb34 (scoring + stability revision 4 under the room): re-pinned again; every rebuild differs
    # from its 5854e5144 rebuild only where its source (the injury option's executable) differs, plus the shared registry
    # and header fields; the room's page and sites are unchanged. The 5854e5144 values were D1D2 52f4d9fe, REVIEW_67
    # 1c68a15f, REVIEW_64 e6928baf, FLOOR ab292056 / 6e14638a, STAGE_3A 449e651e / e3270c1b.
    # Practice squad merge (economy revision 8): the fixture's economy is upgraded first, so re-pinned once more; each
    # rebuild differs from its qb34-merge rebuild exactly where the economy upgrade changes its source (plus one header
    # digest byte). The qb34-merge values were D1D2 cdb2fd96, REVIEW_67 e0acccbd, REVIEW_64 15a779c5, FLOOR 5087b8d3 /
    # 5a798bf1, STAGE_3A cd746c09 / 33b007d0.
    # Combined calibration levers (merge queue item 15): re-pinned once more; every rebuild differs from its
    # practice-squad-merge rebuild exactly where the injury option's executable differs (the QB bank's tables for
    # QB_CHANCE_SCALE 1.06, the scoring site's breakaway stop 68, the registry hash and digests).
    # b81 integration (#36 CPU trades + #35 game outcomes merge): both lanes re-pinned these rebuilt previous executables
    # for their own change (the trades owner's pages and registry; the QB option's revision 5 bank); with both merged
    # every one moves again. Re-measured on the merged code; the upgrade and restore round trips below pass on it.
    # b81 integration (#34 economy rev 10 merge): the economy lane's note, then re-measured again:
    # Economy revision 10 (with team building's revision 9 and its 6c5a4ec17 review fixes, and the hole rule on the
    # mid-rank header, then the one retune round of 11/25 the review fixes and the 11/25 constants): re-pinned. Every rebuild differs from the same rebuild on
    # 3647cabab only inside the economy's own sites (revisions 9 and 10) plus two section digests (40 bytes). The
    # earlier values were D1D2 5d471c14, REVIEW_67 08087d17, REVIEW_64 c22d95b6, FLOOR 55e52233 / 8652889e,
    # STAGE_3A 5b3c065a / 0af4c40f, HANDOVER 61724296 / 58e85935 (3647cabab's revision 9 had already moved them).
    # b81 #46 (economy K/P cover: three more windows, roster_a/roster_h rewritten, the stage-9 table entry, the cover from stage 7, the smart cut's pick (#46c)): re-pinned;
    # every rebuild differs from its 6e37263e1 rebuild only inside the economy's own sites plus one section digest
    # (20 bytes; floor and 3a checked byte for byte). The 6e37263e1 values were D1D2 a7667035, REVIEW_67 2860ea73, REVIEW_64 e53ef640, FLOOR a4d3322e, FLOOR_EMPTY a9f8c440, STAGE_3A 5faed0e6, STAGE_3A_EMPTY f70579bd, HANDOVER_67 a3560aa2, HANDOVER_64 926cbb2d.
    # b81 #46 review (F1 the stage-9 sim call 0x247E77 instead of the table entry, F3-F5 the one-release cover and its three
    # windows, D2/D3 the club count and the cut's bound): re-pinned; each rebuild differs from its a44936f8e rebuild only inside
    # the economy's own sites, one section digest (20 bytes) and the table entry 0x2480A8, retail again (floor checked byte
    # for byte). The a3dbd0774 values were D1D2 3b2b3735, REVIEW_67 e31e867d, REVIEW_64 a6cbdcd4, FLOOR 7516651d, FLOOR_EMPTY 04067f62, STAGE_3A a415e37e, STAGE_3A_EMPTY d05a6bf9, HANDOVER_67 ff3eaeed, HANDOVER_64 78d362eb.
    # b81 integration (#45 + #46 merge, 11/27): every rebuild is on a base the economy upgraded to the current revision,
    # and #45 (revision 11) rewrites its two rank windows (value 0x2BD440, r10_15e9d0 0x15E9D0): each rebuild differs from
    # #46's exactly there and in the section digests (3 runs, 67 bytes; the room's pages and sites unchanged). #46's values
    # were D1D2 c45f5ae1, REVIEW_67 dbbf1994, REVIEW_64 d037908f, FLOOR 2bba2ade, FLOOR_EMPTY 07a4e865, STAGE_3A 9bb3a549,
    # STAGE_3A_EMPTY 9f1dd439, HANDOVER_67 30e484cf, HANDOVER_64 d2a0f3b6.
    # b81 #49 (economy revision 12: the week and contracts windows, the picker window 0x3E9340 and the picker's two calls
    # 0x322BE4 / 0x322C59): re-pinned; every rebuild differs from its 0a81b94d4 rebuild only in those five places and the
    # section digests (each rebuild with revision 11's two windows put back and the three new parts retail has the old
    # hash). The 0a81b94d4 values were FLOOR 827f1eab, FLOOR_EMPTY 2cb5341b, STAGE_3A ef49e73a, STAGE_3A_EMPTY 0ade5b38, D1D2 c99e7013, REVIEW_67 9dddcdd5, REVIEW_64 61c65c9a, HANDOVER_67 85fe7b26, HANDOVER_64 74a13710.
    # b81 #49 re-check (revision 12's wish scan: the call 0x324321 and its window 0x324730): re-pinned; every rebuild
    # differs from its 6e5e4c0db rebuild only in those two places and the section digests (each with them put back to
    # retail has the 6e5e4c0db hash). The 6e5e4c0db values were FLOOR 81440ffa, FLOOR_EMPTY cf7adbb1, STAGE_3A eb3bf6c3,
    # STAGE_3A_EMPTY ebfce896, D1D2 a561fae8, REVIEW_67 0da5ce3d, REVIEW_64 9095d4ab, HANDOVER_67 d1d0873e, HANDOVER_64 8e11abca.
    # b81 integration (scoring2 rev 3 + economy2 rev 14 price_scale 1.08 merge, 12/02): re-pinned; each rebuild is on a
    # base built with qb.apply (scoring rev 3) and economy.apply (rev 14), so the room's pages and sites are unchanged.
    # b81 stream-yards (W^X, QBMEDv6 + the room's tail page): re-pinned; slice 1 is qb.apply on the helmet disc, whose bank
    # moved its mutable state to the data-only page 2, and the empty reservation now also reserves the room's tail page.
    # Merge round 3 (stream-yards merged onto the round-2 scoring guard): re-pinned again; stream-yards' own values were
    # D1D2 40e942ab, REVIEW_67 a65d2ed7, REVIEW_64 eabfcfda, FLOOR 3eddd19d, FLOOR_EMPTY ee84d176, STAGE_3A f4ba29aa, STAGE_3A_EMPTY ecb0d971, HANDOVER_67 55015792, HANDOVER_64 30c72361.
    # Before: D1D2 bdc08eea, REVIEW_67 b5cf384e, REVIEW_64 c744a340, FLOOR b030664f, FLOOR_EMPTY 4616b15e, STAGE_3A b664bc86, STAGE_3A_EMPTY bfa614af, HANDOVER_67 dc1b5fc1, HANDOVER_64 4aaa3752.
    # Integration round 3 (economy revision 15, stream-roster-logic's one-byte fullback step, depth_step[0][8] 0 -> -1 in roster_n):
    # re-pinned; every rebuild runs economy.apply on its base, so all nine moved. Proof that the byte is the only cause: with that
    # one byte put back to 0 the same rebuild code reproduces every previous value below byte for byte (D1D2 9d037144, REVIEW_67
    # 6a84e027, REVIEW_64 71cc120f, FLOOR 63c7c4a1, FLOOR_EMPTY dea97ac4, STAGE_3A b86789e5, STAGE_3A_EMPTY cdcbbc83,
    # HANDOVER_67 0dd349ab, HANDOVER_64 90b9b812).
    # Merge round 3 (stream-franchise merged: its IR runtime change, on top of economy revision 15): the nine rebuilds
    # moved again (each runs economy.apply and ir.apply on its base); before: FLOOR e79cae41, FLOOR_EMPTY a657f55e, STAGE_3A c4404135, STAGE_3A_EMPTY 11cd9f6e, D1D2 37235df6, REVIEW_67 21a9fb0a, REVIEW_64 cbccf2fa, HANDOVER_67 71fb2a05, HANDOVER_64 789129b6.
    # Merge round 3 (economy revision 16, the fullback on IR: fill's call and economy_need16 in roster_a / sq_c): the nine
    # rebuilds moved again (each runs economy.apply on its base). Proof that revision 16 is the only cause: at 3c9bca990 the
    # same code reproduces every previous value, and with only 5c111199f's two economy files on top of it, every value below.
    # Before: D1D2 2fceaf6d, REVIEW_67 692e4dcc, REVIEW_64 96e66827, FLOOR ad4f6e2c, FLOOR_EMPTY 040ec2ed, STAGE_3A c4404135, STAGE_3A_EMPTY 11cd9f6e, HANDOVER_67 66d0f03f, HANDOVER_64 f03af8b5.
    # Integration round 3 (economy revision 17, the full club's fullback: economy_fb17 in the new window r17_a, upkeep's call in
    # roster_a): the nine rebuilds moved again (each runs economy.apply on its base); only the economy files differ from
    # d916e8a11, where the previous values held. Before: D1D2 6f4b1739, REVIEW_67 f7cea7c3, REVIEW_64 3203ae75, FLOOR 4298b999, FLOOR_EMPTY 559a1c71, STAGE_3A f6021c47, STAGE_3A_EMPTY 6f796832, HANDOVER_67 c45fcd89, HANDOVER_64 c80c8b75.
    # Revision 17 review fix 4 (economy_fb17 recounts before the budget): moved again. Before: D1D2 fe983099, REVIEW_67 ba8744c0, REVIEW_64 49a28e42, FLOOR 6ed99bfb, FLOOR_EMPTY e69f7000, STAGE_3A 2e672545, STAGE_3A_EMPTY 0a637008, HANDOVER_67 6a0e57da, HANDOVER_64 15901a8a.
    # 12/22, the Injured Reserve screen (computer clubs bring back their best man first): the seven rebuilds that run ir.apply moved.
    # Proof that it is the only cause: with nfl2k5_injured_reserve_code_b81_pre_best_first as the runtime the same code gives all nine
    # values from before: D1D2 63f5939d, REVIEW_67 a41fe262, REVIEW_64 2e753f3a, FLOOR 11d1c5be, FLOOR_EMPTY 8a743798,
    # HANDOVER_67 9de32c4b, HANDOVER_64 3e13da67.
    # Menu version, injured reserve (a person's team can always fill its own 20): seven of the nine rebuilds moved, each runs
    # ir.apply on its base. Proof that it is the only cause: with the previous nfl2k5_injured_reserve_code.py in its place the
    # same code gives all nine values below as they were. Before: FLOOR 26499867, FLOOR_EMPTY 47f65ffa, D1D2 74ae4df5, REVIEW_67 11ac41c6, REVIEW_64 32d9b839, HANDOVER_67 94ef8830, HANDOVER_64 f0ef2adf.
    # Menu version, simulated seasons (rules kept after an own game, sacks and passing on the 2026 ratings): all nine moved, each stands on
    # the injury option's executable. Proof that it is the only cause: with the six modules of the simulation as they were before those two
    # commits the same code gives all nine values as they were. Before: D1D2 b18cfc22, REVIEW_67 6ef4bd86, REVIEW_64 b4de832b, FLOOR 15ba92e8,
    # FLOOR_EMPTY 7bab8140, STAGE_3A 46e464c0, STAGE_3A_EMPTY 1b69ce58, HANDOVER_67 f0084762, HANDOVER_64 2c08ab68.
    # Three injured reserve messages say "team" now, not "club" (12 bytes of text in ir's page): the same seven moved. Proof:
    # with the previous nfl2k5_injured_reserve_code.py all nine are as before. Before: FLOOR 27efe8b2, FLOOR_EMPTY 7ab34dfb, D1D2 470ff909, REVIEW_67 2b29b8be, REVIEW_64 8306b1eb, HANDOVER_67 c70fdbda, HANDOVER_64 09c78106.
    # Simulated games credit the second tackler and exactly the play's yards (943c4289e, 7f53caa6f, ac6f24445, 72cb15823): all nine moved.
    # Proof that it is the only cause: with the simulation's modules as at ebbf707a5 the same code gives all nine as before. Before: D1D2 29d5bc31,
    # REVIEW_67 7ae3c647, REVIEW_64 6e89a649, FLOOR ab34e5df, FLOOR_EMPTY 01587523, STAGE_3A 2bec9d1a, STAGE_3A_EMPTY cac03e1e, HANDOVER_67 300e2873, HANDOVER_64 e97bd7c5.
    # Economy revision 18 (8c2ee5c3e, d7a37bba5: all nine stand on economy.apply) and the injured reserve program (22f180023, 3d9db7968:
    # the seven on ir.apply). Proof that they are the only cause: with the economy's and injured reserve's modules as at a5a9fc0d3 the same
    # code gives all nine as before, with the economy's alone the two STAGE_3A. Before: D1D2 c2497091, REVIEW_67 84adb083, REVIEW_64 de0bb511, FLOOR f8c6090e,
    # FLOOR_EMPTY 82fc13a4, STAGE_3A fa6e858e, STAGE_3A_EMPTY 636d9e0c, HANDOVER_67 8867baa9, HANDOVER_64 880539fb.
    # Economy revision 19 (12/28: a computer club short of fit men calls one up or signs one): all nine moved, each stands on
    # economy.apply. Proof that it is the only cause: with the economy's two modules as at 92eb448f1 the same code gives all nine as
    # before, and each new program differs from its old one only in the windows 0x97930, 0x256120 and 0x386940 and one section
    # digest (424 bytes). Before: D1D2 a2e25084, REVIEW_67 9165184c, REVIEW_64 42154a36, FLOOR c9fcbeda, FLOOR_EMPTY a541a92d,
    # STAGE_3A 4995595d, STAGE_3A_EMPTY ff62ce47, HANDOVER_67 11e5cf48, HANDOVER_64 871a0473.
    D1D2_SHA = "a8163d6e0dfb572e570a199ac7bf5aa2f296c9a1fc23cede500e86530885dd86"
    REVIEW_67_SHA = "d8758aafba4fa2780d9fdb25b31b6f774ef274264c0c3f556c08be8bba1185f5"
    REVIEW_64_SHA = "6ba4917c4884b0f86058751ede4c648ea552b61df30147f1bcd8357fac2e65df"
    FLOOR_SHA = "3cac12c11ab9bdd7eeaec1339098b01a9211d015cf5f1e5a3bd73b6e5e515763"
    FLOOR_EMPTY_SHA = "321dd3ed05c0c60f0ea54663274b57182a6f135eb28623a4d987e1f7a7f5fc9b"
    STAGE_3A_SHA = "39f2bdd951960c683f9c12050906b2c766a804688e28f0c7b4707c1d8e4d3224"
    STAGE_3A_EMPTY_SHA = "dbcadff1322aa439dccc90673ae8b2b1138fef42a0b27c33041239b41bf2af69"
    # b2672e398's page (C21/C23 freeze it as "previous"): the P5 and P6-5ff panels ran f5270f4d (67) and 35ce7727 (64)
    # on slice 1 alone; rebuilt here at the merged head.
    HANDOVER_67_SHA = "801b1cd5c7b599e8cedbbaec8534b0b78da6aa7c66e0821a0902c48d065b9747"
    HANDOVER_64_SHA = "c21f4397088347de20dec4ebf3cfb90062708c060f554cf712471887dc98c9ec"

    @classmethod
    # b81 modern numbers (modern IR's number-rights revision, 866fe3a8d / 911e590e3): the fixture's base is built with
    # ir.apply, so every rebuild on that base differs from its earlier rebuild exactly in the IR runtime's code (its own
    # allocation) and the digests; the room's pages and sites are unchanged, and the 3a rebuilds (no IR) did not move.
    # The earlier values were D1D2 5d471c14, REVIEW_67 08087d17, REVIEW_64 c22d95b6, FLOOR 55e52233, FLOOR_EMPTY 8652889e, HANDOVER_67 61724296, HANDOVER_64 58e85935.
    # Review S2 (IR rollover renumbers after the store is rebuilt) moved them again; before it: D1D2 103a4a6a, REVIEW_67 35d7feb5, REVIEW_64 3d752303, FLOOR 217c10a8, FLOOR_EMPTY 68c1556b, HANDOVER_67 8a2c1b18, HANDOVER_64 566e68b5.
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_injured_reserve as ir, nfl2k5_qb_room as room, nfl2k5_sim_qb_injuries as qb
        cls.room = room
        source = _private("NFL2K5_B81_REVIEWED_TEST_DISC", HELMET_XBE_SHA)
        cls.slice1, _ = qb.apply(source, "realistic")
        # b81 integration (practice squad merge): economy revision 7 on the helmet disc upgraded to the current one, as
        # the Studio routes do before the floor (the floor authenticates the current economy's routines)
        from mod_editor.core import nfl2k5_franchise_economy as economy
        cls.slice1, _ = economy.apply(cls.slice1)
        cls.base, _ = ir.apply(cls.slice1, "modern", standard_guard=True)
        cls.floor_empty, cls.floor = cls._written_by("nfl2k5_qb_room_code_b81_floor", cls.base, 192)
        cls.stage_3a_empty, cls.stage_3a = cls._written_by("nfl2k5_qb_room_code_b81_3a", cls.slice1, 1)
        _empty, cls.d1d2 = cls._written_by("nfl2k5_qb_room_code_b81_d1d2", cls.base, 195)
        _empty, cls.review67 = cls._written_by("nfl2k5_qb_room_code_b81_floor_review", cls.base, 67)
        _empty, cls.review64 = cls._written_by("nfl2k5_qb_room_code_b81_floor_review", cls.base, 64)
        _empty, cls.handover67 = cls._written_by("nfl2k5_qb_room_code_b81_handover", cls.base, 67)
        _empty, cls.handover64 = cls._written_by("nfl2k5_qb_room_code_b81_handover", cls.base, 64)

    @classmethod
    def _written_by(cls, template, source, stages):
        """(empty reservation, what that revision's Studio wrote): its whole page and its calls, byte for byte."""
        import importlib
        old, room = importlib.import_module(f"mod_editor.core.{template}"), cls.room
        empty = space.extend_scaleout(source, room.REQUESTS)[0]
        page = old.page_bytes(room.VA, old.settings_record(stages), ir_store_va=0)
        edits = [(room.VA, b"\xcc" * room.SIZE, page)]
        edits += [(at, o, p) for _l, at, o, p in old.sites(room.VA, stages | 8 if stages & 64 else stages)]
        return empty, room._patch(empty, edits)

    @staticmethod
    def _rows(payload):
        """Allocator rows, the trades page's left out: Realistic is 383 on this base (the trades review's F1), which adds
        that one row at 0x152C000 and moves none (StudioTrades in test_b81_qb_room_trades.py pins it)."""
        return [(r["owner"], r["kind"], r["va"], r["size"]) for r in space.layout(payload)["allocations"]
                if r["owner"] != "nfl2k5_qb_trades"]

    def _changed(self, payload, va, data):
        image, out = XbeImage(payload), bytearray(payload)
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
        return bytes(out)

    def test_the_rebuilt_previous_executables_are_the_recorded_ones(self):
        # MyPlayer is never released by his own club (b82): the helmet disc has MyCareer, so economy.apply writes the 19 places of
        # that rule into each rebuild too. The recorded values are the rebuilds without them; with them put back, every byte is as built.
        from mod_editor.core import nfl2k5_franchise_economy as economy

        def sha(data):
            plain = economy.without_career_pick(data)
            self.assertEqual((economy.career_pick_status(data), economy.career_pick_status(plain)), ("applied", "absent"))
            self.assertEqual(economy.with_career_pick(plain), data)
            return hashlib.sha256(plain).hexdigest()
        self.assertEqual((sha(self.floor), sha(self.floor_empty)), (self.FLOOR_SHA, self.FLOOR_EMPTY_SHA))
        self.assertEqual((sha(self.stage_3a), sha(self.stage_3a_empty)), (self.STAGE_3A_SHA, self.STAGE_3A_EMPTY_SHA))
        self.assertEqual(sha(self.d1d2), self.D1D2_SHA)
        self.assertEqual((sha(self.review67), sha(self.review64)), (self.REVIEW_67_SHA, self.REVIEW_64_SHA))
        self.assertEqual((sha(self.handover67), sha(self.handover64)), (self.HANDOVER_67_SHA, self.HANDOVER_64_SHA))

    def test_status_reads_previous(self):
        room = self.room
        for payload, revision, stages in ((self.floor, "b81 floor handover", 192), (self.stage_3a, "b81 stage 3a", 1),
                                          (self.d1d2, "b81 D1 + D2 handover", 195),
                                          (self.review67, "b81 floor review", 67), (self.review64, "b81 floor review", 64),
                                          (self.handover67, "b81 floor + D1 + D2 hand-over", 67),
                                          (self.handover64, "b81 floor + D1 + D2 hand-over", 64)):
            with self.subTest(revision=revision):
                settings = room.read_settings(payload)
                self.assertEqual((settings["status"], settings.get("revision"), settings.get("stages")),
                                 ("previous", revision, stages))
                self.assertEqual(room.status(payload), "previous")

    def test_realistic_upgrades_the_floor_page_in_place(self):
        room = self.room
        for stages in (None, 64):
            with self.subTest(stages=stages):
                upgraded, receipt = room.apply(self.floor, "realistic", stages=stages)
                fresh, _ = room.apply(self.base, "realistic", stages=stages)
                self.assertEqual(upgraded, fresh)
                self.assertEqual(receipt["upgraded_from"], "b81 floor handover")
                self.assertEqual(self._rows(upgraded), self._rows(self.floor))
                self.assertEqual(room.read_settings(upgraded)["status"], "applied")

    def test_the_d1_d2_page_upgrades_and_restores(self):
        room = self.room
        upgraded, receipt = room.apply(self.d1d2, "realistic")
        self.assertEqual(upgraded, room.apply(self.base, "realistic")[0])
        self.assertEqual((receipt["upgraded_from"], self._rows(upgraded)), ("b81 D1 + D2 handover", self._rows(self.d1d2)))
        self.assertEqual(room.apply(self.d1d2, "retail")[0], self.floor_empty)  # 87346291 + the empty reservation

    def test_the_floor_review_pages_upgrade_and_restore(self):
        # The page 66d8a7e1b's Studio wrote (P6-final and P2a-final; the witnesses there) differs from the current one
        # (the pool-free choose, 5ff30d9f8): it reads previous, upgrades to a fresh install and restores.
        room = self.room
        for payload, stages in ((self.review67, None), (self.review64, 64)):
            with self.subTest(stages=stages):
                upgraded, receipt = room.apply(payload, "realistic", stages=stages)
                self.assertEqual(upgraded, room.apply(self.base, "realistic", stages=stages)[0])
                self.assertEqual(receipt["upgraded_from"], "b81 floor review")
                self.assertEqual(self._rows(upgraded), self._rows(payload))
                self.assertEqual(room.apply(payload, "retail")[0], self.floor_empty)

    def test_the_hand_over_pages_upgrade_and_restore(self):
        # C21: the page b2672e398's Studio wrote (f5270f4d, 35ce7727: the P5 and P6-5ff candidates) differs from the
        # current one (E1/E2's protected release); it reads previous, upgrades to a fresh install and restores.
        room = self.room
        for payload, stages in ((self.handover67, None), (self.handover64, 64)):
            with self.subTest(stages=stages):
                upgraded, receipt = room.apply(payload, "realistic", stages=stages)
                self.assertEqual(upgraded, room.apply(self.base, "realistic", stages=stages)[0])
                self.assertEqual(receipt["upgraded_from"], "b81 floor + D1 + D2 hand-over")
                self.assertEqual(self._rows(upgraded), self._rows(payload))
                self.assertEqual(room.apply(payload, "retail")[0], self.floor_empty)

    def test_the_hand_over_page_at_every_set_its_studios_wrote(self):
        # The E1/E2 review's F1 and the standing rule: every page and stage set a Studio at a head
        # merged to integration could write reads "previous" at every later head. b2672e398's page was written at 67,
        # 64 and 3 (Custom 0) there, and at 327 and 263 (Custom 0) by the D3/D4 hand-over's Studio at 9c7f38657 (the
        # lead's witnesses 72ca9c12, 961d13db, ba363326). Each reads previous, upgrades in place to a fresh 367 (E1 and
        # E2 on, the stage set this branch's needs allow) and restores to the empty reservation.
        room = self.room
        fresh, _ = room.install_stages(self.base, 367)
        for stages in (67, 64, 3, 327, 263):
            with self.subTest(stages=stages):
                _empty, payload = self._written_by("nfl2k5_qb_room_code_b81_handover", self.base, stages)
                settings = room.read_settings(payload)
                self.assertEqual((settings["status"], settings.get("revision"), settings.get("stages")),
                                 ("previous", "b81 floor + D1 + D2 hand-over", stages))
                upgraded, receipt = room.install_stages(payload, 367)
                self.assertEqual(upgraded, fresh)
                self.assertEqual((receipt["upgraded_from"], receipt["stages"]), ("b81 floor + D1 + D2 hand-over", 367))
                self.assertEqual(self._rows(upgraded), self._rows(payload))
                self.assertEqual(room.apply(payload, "retail")[0], self.floor_empty)

    def test_the_trades_era_page_at_every_set_its_studio_wrote(self):
        # #49 (the floor's F1 fix) changed the page; every executable built from 11/21 until then holds 0a81b94d4's
        # (the same bytes since 665b04995): 383 where 4b's needs are installed (its trades page the current one), 367
        # elsewhere, 64 for the floor alone and 263 for Custom 0. That Studio's bytes are rebuilt here from a fresh
        # install by putting the frozen template's page and calls in place of the current ones (the trades page and every
        # other byte are what both Studios write). Each reads previous, upgrades in place to exactly a fresh install of
        # the same set, and Retail restores what Retail restores on the fresh one.
        import importlib
        room = self.room
        old = importlib.import_module("mod_editor.core.nfl2k5_qb_room_code_b81_383")
        from mod_editor.core import nfl2k5_qb_room_code as new
        for stages in (383, 367, 263, 64):
            with self.subTest(stages=stages):
                fresh, _ = room.apply(self.base, "realistic", stages=stages)
                link = room._ir_store_va(fresh, stages)
                site_stages = stages | 8 if stages & 64 else stages
                written = {at: p for _l, at, _o, p in old.sites(room.VA, site_stages)}
                edits = [(room.VA, new.page_bytes(room.VA, new.settings_record(stages), ir_store_va=link),
                          old.page_bytes(room.VA, old.settings_record(stages), ir_store_va=link))]
                edits += [(at, p, written[at]) for _l, at, _o, p in new.sites(room.VA, site_stages)]
                payload = room._patch(fresh, edits)
                self.assertNotEqual(payload, fresh)
                settings = room.read_settings(payload)
                self.assertEqual((settings["status"], settings.get("revision"), settings.get("stages")),
                                 ("previous", "b81 room before the floor's F1 fix", stages))
                self.assertEqual(settings["trades"], "applied" if stages & 16 else "retail")
                upgraded, receipt = room.apply(payload, "realistic", stages=stages)
                self.assertEqual(upgraded, fresh)
                self.assertEqual(receipt["upgraded_from"], "b81 room before the floor's F1 fix")
                self.assertEqual(room.apply(payload, "retail")[0], room.apply(fresh, "retail")[0])

    def test_the_floor_f1_preview_page_at_every_set_its_studio_wrote(self):
        # QB2 added the stateless first-round rookie D1 bonus; every executable built from the floor F1 fix through
        # preview cb688cea9 holds nfl2k5_qb_room_code_b81_f1 (sets 383, 367, 263, 64). Each reads previous, upgrades
        # in place to byte-for-byte equal to a fresh install, and restores to Retail cleanly.
        import importlib
        room = self.room
        old = importlib.import_module("mod_editor.core.nfl2k5_qb_room_code_b81_f1")
        from mod_editor.core import nfl2k5_qb_room_code as new
        for stages in (383, 367, 263, 64):
            with self.subTest(stages=stages):
                fresh, _ = room.apply(self.base, "realistic", stages=stages)
                link = room._ir_store_va(fresh, stages)
                site_stages = stages | 8 if stages & 64 else stages
                written = {at: p for _l, at, _o, p in old.sites(room.VA, site_stages)}
                edits = [(room.VA, new.page_bytes(room.VA, new.settings_record(stages), ir_store_va=link),
                          old.page_bytes(room.VA, old.settings_record(stages), ir_store_va=link))]
                edits += [(at, p, written[at]) for _l, at, _o, p in new.sites(room.VA, site_stages)]
                payload = room._patch(fresh, edits)
                self.assertNotEqual(payload, fresh)
                settings = room.read_settings(payload)
                self.assertEqual((settings["status"], settings.get("revision"), settings.get("stages")),
                                 ("previous", "b81 room before QB2 R1 bonus (cb688cea9)", stages))
                self.assertEqual(settings["trades"], "applied" if stages & 16 else "retail")
                upgraded, receipt = room.apply(payload, "realistic", stages=stages)
                self.assertEqual(upgraded, fresh)
                self.assertEqual(receipt["upgraded_from"], "b81 room before QB2 R1 bonus (cb688cea9)")
                self.assertEqual(room.apply(payload, "retail")[0], room.apply(fresh, "retail")[0])

    def test_a_383_executable_built_before_49_upgrades_in_place(self):
        # The independent review's finding 6, the field case: what every 0a81b94d4-built executable with 4b's needs holds,
        # the trades-era room page at 383 together with C24's trades page (nfl2k5_qb_trades_code_b81_c24, its site
        # unchanged). It reads previous with the trades page previous too, upgrades in place to exactly a fresh install
        # and Retail restores what Retail restores on the fresh one.
        import importlib
        room = self.room
        old = importlib.import_module("mod_editor.core.nfl2k5_qb_room_code_b81_383")
        old_trades = importlib.import_module("mod_editor.core.nfl2k5_qb_trades_code_b81_c24")
        from mod_editor.core import nfl2k5_qb_room_code as new, nfl2k5_qb_trades as trades
        fresh, _ = room.apply(self.base, "realistic")
        self.assertEqual(room.read_settings(fresh)["stages"], 383)
        link = room._ir_store_va(fresh, 383)
        written = {at: p for _l, at, _o, p in old.sites(room.VA, 383)}
        edits = [(room.VA, new.page_bytes(room.VA, new.settings_record(383), ir_store_va=link),
                  old.page_bytes(room.VA, old.settings_record(383), ir_store_va=link))]
        edits += [(at, p, written[at]) for _l, at, _o, p in new.sites(room.VA, 383)]
        tlink = room._trades_link(fresh)
        edits.append((trades.VA, trades.page(tlink), old_trades.page_bytes(trades.VA, room.VA, ir_store_va=tlink)))
        at, original, patched = trades._code().site(trades.VA)
        self.assertEqual(old_trades.site(trades.VA), (at, original, patched))           # C24's site is today's
        payload = room._patch(fresh, edits)
        settings = room.read_settings(payload)
        self.assertEqual((settings["status"], settings.get("revision"), settings["stages"], settings["trades"]),
                         ("previous", "b81 room before the floor's F1 fix", 383, "previous"))
        self.assertEqual(trades.revision(payload)[0], "b81 4b trades C24")
        upgraded, receipt = room.apply(payload, "realistic")
        self.assertEqual(upgraded, fresh)
        self.assertEqual(receipt["upgraded_from"], "b81 room before the floor's F1 fix")
        self.assertEqual(room.apply(payload, "retail")[0], room.apply(fresh, "retail")[0])

    def test_retail_restores_the_floor_page(self):
        restored, receipt = self.room.apply(self.floor, "retail")
        self.assertEqual(restored, self.floor_empty)
        self.assertEqual((receipt["restored_stages"], receipt["restored_revision"]), (192, "b81 floor handover"))

    def test_the_stage_3a_page_upgrades_and_restores(self):
        room = self.room
        self.assertEqual(room.apply(self.stage_3a, "retail")[0], self.stage_3a_empty)
        self.assertEqual(room.apply(self.stage_3a, "realistic", stages=3)[0],
                         room.apply(self.stage_3a_empty, "realistic", stages=3)[0])
        # The current Realistic carries the floor, whose needs this executable lacks: refused with the needs.
        with self.assertRaisesRegex(ValueError, "modern injured reserve"):
            room.apply(self.stage_3a, "realistic")

    def test_star_retention_accepts_the_floor_pages_signing_call(self):
        from mod_editor.core import nfl2k5_star_retention as retention
        self.assertEqual(retention.status(self.base), "applied")
        self.assertEqual(retention.status(self.floor), "applied")
        self.assertEqual(retention.apply(self.floor)[1]["status"], "already_applied")

    def test_anything_else_is_still_foreign(self):
        import importlib
        room = self.room
        old = importlib.import_module("mod_editor.core.nfl2k5_qb_room_code_b81_floor")
        current_calls = {at: p for _l, at, _o, p in room._code().sites(room.VA, 64 | 8)}
        _empty, unwritten = self._written_by("nfl2k5_qb_room_code_b81_floor", self.base, 64)  # a set no Studio wrote
        cases = {"page code byte": self._changed(self.floor, room.VA + 0x10, b"\x90"),
                 "settings record": self._changed(self.floor, room.VA + old.SETTINGS_OFFSET + 8, b"\x41"),
                 "old page, current call": self._changed(self.floor, 0x248010, current_calls[0x248010]),
                 "stage set no Studio wrote": unwritten,
                 "3a page with a changed byte": self._changed(self.stage_3a, room.VA + 0x20, b"\x90"),
                 # The floor handover never wrote the stage advance site (floor review step 2); a call there is foreign.
                 "floor handover page, stage advance call": room._patch(
                     self.floor, [(0x248687, XbeImage(self.floor).read(0x248687, 5), current_calls[0x248687])])}
        for name, payload in cases.items():
            with self.subTest(case=name):
                self.assertEqual(room.status(payload), "foreign")
                for level in ("retail", "realistic"):
                    with self.assertRaisesRegex(ValueError, "not recognized"):
                        room.apply(payload, level)

class TestOnlyInstallTests(unittest.TestCase):
    """install_stages(test_without_needs=True) replays recorded seasons on executables made before modern IR and the
    ownership page; it skips only the dependency checks, and nothing in the Studio can reach it."""

    def test_the_studio_never_reaches_the_calibration_path(self):
        import re
        hits = []
        for path in [*(ROOT / "mod_editor").rglob("*.py"), ROOT / "tools/nfl2k5_modpack.py"]:
            if path.name in ("nfl2k5_qb_room.py", "nfl2k5_cpu_trades.py"):   # each owner's own calibration path
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"install_stages|test_without_needs", text):
                hits.append(str(path.relative_to(ROOT)))
        self.assertEqual(hits, [])

    def test_the_floor_without_its_needs_on_9f435b38(self):
        from mod_editor.core import nfl2k5_qb_room as room, nfl2k5_sim_qb_injuries as qb
        source = _private("NFL2K5_B81_REVIEWED_TEST_DISC", HELMET_XBE_SHA)
        slice1, _ = qb.apply(source, "realistic")
        # b81 economy r10: the floor authenticates the CURRENT economy's restructure, and revision 10 changed it (no
        # restructure under 3 years left, no 6-to-2 deal), so the helmet disc's revision 7 economy is upgraded first, as
        # the Studio routes and PreviousRevisionTests do.
        from mod_editor.core import nfl2k5_franchise_economy as economy
        slice1, _ = economy.apply(slice1)
        stages = room.STAGE_FLOOR
        with self.assertRaisesRegex(ValueError, "modern injured reserve"):
            room.install_stages(slice1, stages)
        replay, receipt = room.install_stages(slice1, stages, test_without_needs=True)
        self.assertTrue(receipt["test_without_needs"])
        self.assertEqual((room.read_settings(replay)["stages"], room.read_settings(replay)["shadow"]), (64, False))
        self.assertEqual(room.apply(replay, "retail")[0], space.extend_scaleout(slice1, room.REQUESTS)[0])
        with self.assertRaisesRegex(ValueError, "over the cap is retired"):
            room.install_stages(slice1, stages | room.STAGE_OVER_CAP, test_without_needs=True)
        # Authentication still applies (the byte is changed with resealed digests, so only the routine differs).
        changed = room._patch(slice1, [(0x3B9F60, XbeImage(slice1).read(0x3B9F60, 1), b"\xc3")])
        with self.assertRaisesRegex(ValueError, "restructure"):
            room.install_stages(changed, stages, test_without_needs=True)


class ReleasedV09OwnerTests(unittest.TestCase):
    def test_the_released_v09_executable_takes_and_returns_the_room(self):
        from mod_editor.core import nfl2k5_qb_room as room
        source = _private("NFL2K5_V09_XISO", V09_XBE_SHA)
        self.assertEqual(room.requirements(source, room._code().STAGE_D1), [])
        applied, receipt = room.install_stages(source, room._code().STAGE_D1)
        self.assertEqual(room.status(applied), "applied")
        before = space.layout(source)["allocations"]
        after = space.layout(applied)["allocations"]
        self.assertEqual([r for r in before if r["owner"] != space.DIRECTORY_OWNER and r not in after], [])
        self.assertEqual(_room_row(after)["va"], 0x1529000)
        self.assertEqual(room.apply(applied, "retail")[0], space.extend_scaleout(source, room.REQUESTS)[0])


if __name__ == "__main__":
    unittest.main()
