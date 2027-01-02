"""Review (12/10): the reservation inventory records every fixed site the release build writes.

The cfdd3c53 release executable changed 370 bytes at 71 sites outside every span of the inventory regenerated for its
source (4c55aa68c): owners the release recipe turns on and the observed preset leaves off (era rules, stock books, venue
names, classic crowd), writers of the observed preset build no wrapper saw (History screen, compensatory picks,
alternate fields, captain patches) and writers that need the league's own data (Super Bowl hosts, forward pass ruling).
The generator now reserves their sites from the owners' own tables, and refuses a preset build with unreserved bytes.
"""
from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_cave_manifest as cm  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import OracleError, XbeImage  # noqa: E402

# The review's two unattributed sites and one changed run of every other owner (VA, size), from the cfdd3c53 diff.
REVIEW_RUNS = {
    "nfl2k5_moment_venues": ((0x127182, 4), (0x1C08E0, 4), (0x62C96, 5)),
    "nfl2k5_era_rules": ((0xB156C, 5), (0x22DFF0, 7), (0xB9B9A, 10)),
    "nfl2k5_stock_books": ((0x62902, 10), (0x207F99, 6)),
    "nfl2k5_classic_crowd": ((0x62D86, 5), (0x320AA0, 4), (0x6B630, 5)),
    "nfl2k5_history_screen": ((0x115A30, 5), (0x358793, 1), (0x525674, 4)),
    "s47comp_picks": ((0x13EF93, 5), (0x324D82, 8)),
    "s47art_alt_field": ((0x9C6E1, 6),),
    "s47art_captain_patch": ((0x8F5E6, 6),),
    "s47mynfl_captains": ((0x2B85B9, 6), (0x2B85F0, 5), (0x247CFD, 5), (0x2BF8B0, 5)),
    "nfl2k5_super_bowl_hosts": ((0xE79530, 1), (0xE79540, 1)),
    "nfl2k5_throw_tuning": ((0x2368DF, 2),),
    # the shows' recordings: its five routines and the open file's number
    "nfl2k5_play_clips": ((0x11D116, 227), (0x11D23B, 91), (0x11D2A8, 80), (0x11D47D, 46), (0x11D501, 79), (0xBB4A0C, 4)),
    # the second sound badge: a filler and one byte of a jump
    "nfl2k5_broadcast_look": ((0x2604C2, 6), (0x2604DF, 1)),
    # hotfix 81.2: the sprint ring of a tapped sprint, which the observed probe's older sprint form does not write
    "nfl2k5_abilities_runtime": ((0xF91C0, 9),),
    # the rest pages on a disc with MyCareer
    "nfl2k5_rest_pages": ((0x14D315, 7), (0x6E6E0, 6)),
}


def _recorder():
    recorder = cm.Recorder.__new__(cm.Recorder)
    recorder.image, recorder.mapping_end, recorder.spans = SimpleNamespace(base=0x10000), 0x2000000, []
    return recorder


class DeclaredSiteTests(unittest.TestCase):
    def test_every_reviewed_run_lies_in_its_owners_declared_site(self):
        rows = cm.declared_owner_sites()
        for owner, runs in REVIEW_RUNS.items():
            for va, size in runs:
                hits = [r for r in rows if r[1] <= va and va + size <= r[1] + r[2]]
                self.assertEqual([r[0] for r in hits], [owner], hex(va))

    def test_declared_rows_are_positive_and_unique(self):
        rows = cm.declared_owner_sites()
        self.assertTrue(all(size > 0 for _o, _va, size, _l in rows))
        self.assertEqual(len({(o, va) for o, va, _s, _l in rows}), len(rows))

    def test_bytes_another_owner_holds_keep_that_owner(self):
        recorder = _recorder()
        recorder.reserve(0xB9BA4, 2, "nfl2k5_defensive_try", "test")
        recorder.reserve(0xB9B9A, 1, "nfl2k5_era_rules", "test")  # its own earlier span is no obstacle
        recorder.reserve_unowned(0xB9B9A, 12, "nfl2k5_era_rules", "declared", yield_to=cm.ERA_RULES_CHAINED_OWNERS)
        mine = [(int(s["start"], 0), s["size"]) for s in recorder.spans if s["basis"] == "declared"]
        self.assertEqual(mine, [(0xB9B9A, 10)])
        recorder.reserve(0x15851C, 6, "nfl2k5_kick_rules", "test")
        recorder.reserve_unowned(0x15851C, 6, "nfl2k5_era_rules", "late", yield_to=cm.ERA_RULES_CHAINED_OWNERS)   # a site another owner holds whole
        self.assertFalse([s for s in recorder.spans if s["basis"] == "late"])

    def test_a_middle_hole_is_reserved_on_both_sides(self):
        recorder = _recorder()
        recorder.reserve(0x10004, 2, "other", "test")
        recorder.reserve_unowned(0x10000, 10, "mine", "declared", yield_to={"other"})
        mine = [(int(s["start"], 0), s["size"]) for s in recorder.spans if s["owner"] == "mine"]
        self.assertEqual(mine, [(0x10000, 4), (0x10006, 4)])

    # Review 12/10 item 1: the carve-out is the era rules' chained sites against their known neighbours only.
    def test_review_proof_a_held_declared_site_is_an_error_not_silently_dropped(self):
        recorder = _recorder()
        recorder.reserve(0x115A30, 5, "unrelated_owner", "test")
        with self.assertRaisesRegex(OracleError, "0x115a30.*unrelated_owner"):
            recorder.reserve_unowned(0x115A30, 5, "nfl2k5_history_screen", "declared")
        self.assertFalse([s for s in recorder.spans if s["owner"] == "nfl2k5_history_screen"])

    def test_era_rules_yield_only_to_their_chained_neighbours(self):
        recorder = _recorder()
        recorder.reserve(0x15851C, 6, "unrelated_owner", "test")
        with self.assertRaisesRegex(OracleError, "unrelated_owner"):
            recorder.reserve_unowned(0x15851C, 6, "nfl2k5_era_rules", "declared", yield_to=cm.ERA_RULES_CHAINED_OWNERS)

    def test_declared_sites_pass_yields_to_era_neighbours_and_refuses_any_other_holder(self):
        from mod_editor.core import nfl2k5_era_rules as era
        rows = [r for r in cm.declared_owner_sites() if r[0] == era.OWNER]
        recorder = _recorder()
        for _owner, va, size, _label in rows:
            recorder.reserve(va, size, "nfl2k5_kick_rules", "test")
        recorder.reserve_declared_sites()
        self.assertFalse([s for s in recorder.spans if s["owner"] == era.OWNER])
        self.assertTrue([s for s in recorder.spans if s["owner"] == "nfl2k5_history_screen"])
        for holder, va in (("unrelated_owner", 0x2368DF), ("nfl2k5_kick_rules", 0x62902)):
            recorder = _recorder()
            recorder.reserve(va, 2, holder, "test")
            with self.assertRaisesRegex(OracleError, holder):
                recorder.reserve_declared_sites()

    def test_the_fifth_super_bowl_yields_only_to_the_majestic_13_switch(self):
        """12/23: the observed builds have no host row for Super Bowl LXV, so only Majestic 13's switch writes the code of
        season index 4; the declared host site met it and the run would have stopped at its very end."""
        from mod_editor.core import nfl2k5_majestic13_xbe as majestic, nfl2k5_super_bowl_hosts as hosts
        self.assertIn(majestic.FRANCHISE_VA, [host["va"] for host in hosts.HOSTS])
        recorder = _recorder()
        recorder.reserve(majestic.FRANCHISE_VA, 8, majestic.OWNER, "test")
        recorder.reserve_declared_sites()
        held = {int(s["start"], 0) for s in recorder.spans if s["owner"] == hosts.OWNER}
        self.assertEqual(held, {host["va"] for host in hosts.HOSTS} - {majestic.FRANCHISE_VA})
        other = next(host["va"] for host in hosts.HOSTS if host["va"] != majestic.FRANCHISE_VA)
        for holder, va in (("unrelated_owner", majestic.FRANCHISE_VA), (majestic.OWNER, other)):
            recorder = _recorder()
            recorder.reserve(va, 2, holder, "test")
            with self.assertRaisesRegex(OracleError, holder):
                recorder.reserve_declared_sites()

    def test_history_yields_the_word_of_espn_coms_rows_only_to_fantasy_leaders(self):
        """12/25: Fantasy Leaders puts its row into the list the History screen made; the run of the table stopped at its end."""
        from mod_editor.core import nfl2k5_fantasy_leaders as fantasy, nfl2k5_history_screen as history
        sites = [va for owner, va, _size, _label in cm.declared_owner_sites() if owner == history.OWNER]
        self.assertIn(fantasy.ROWS_WORD, sites)
        recorder = _recorder()
        recorder.reserve(fantasy.ROWS_WORD, 4, fantasy.OWNER, "test")
        recorder.reserve_declared_sites()
        held = {int(s["start"], 0) for s in recorder.spans if s["owner"] == history.OWNER}
        self.assertEqual(held, set(sites) - {fantasy.ROWS_WORD})
        other = next(va for va in sites if va != fantasy.ROWS_WORD)
        for holder, va in (("unrelated_owner", fantasy.ROWS_WORD), (fantasy.OWNER, other)):
            recorder = _recorder()
            recorder.reserve(va, 1, holder, "test")
            with self.assertRaisesRegex(OracleError, holder):
                recorder.reserve_declared_sites()

    def test_the_phone_beside_the_trophy_room_of_a_lite_disc(self):
        from mod_editor.core import nfl2k5_crib_trophy_room as room
        _name, va, retail, _new = room.PHONE_SIGN
        self.assertIn((room.OWNER, va, len(retail)), {(o, at, size) for o, at, size, _l in cm.declared_owner_sites()})

    def test_sportscenters_look_and_the_player_trophies_are_declared_whole(self):
        """12/25: both write the program in a disc step the recorder doesn't see, or that no observed build runs."""
        from mod_editor.core import nfl2k5_player_trophies as trophies, nfl2k5_sportscenter_look as sportscenter
        rows = {(owner, va, size) for owner, va, size, _label in cm.declared_owner_sites()}
        wanted = {("nfl2k5_sportscenter_look", va, len(new)) for va, _retail, new in sportscenter._program().values()}
        wanted |= {("nfl2k5_player_trophies", va, len(ours)) for va, ours in trophies._program().values()}
        self.assertGreater(len(wanted), 40)
        self.assertEqual(wanted - rows, set())

    def test_the_two_repairs_in_place_declare_their_filler_and_leave_the_games_code_to_the_larger_owner(self):
        """12/27: the finished 64 MB disc had the trade story's repair in four fillers that stood on no list."""
        from mod_editor.core import nfl2k5_save_room as save_room, nfl2k5_trade_story_guard as trade_story
        rows = {(owner, va, size) for owner, va, size, _label in cm.declared_owner_sites()}
        for owner, count in ((trade_story, 4), (save_room, 3)):
            fillers = {(owner.OWNER, va, len(retail)) for _l, va, retail, _new in owner.sites() if set(retail) == {0x90}}
            self.assertEqual(len(fillers), count)
            self.assertEqual({row for row in rows if row[0] == owner.OWNER}, fillers)
            for _owner, va, _size in fillers:
                recorder = _recorder()
                recorder.reserve(va, 2, "unrelated_owner", "test")
                with self.assertRaisesRegex(OracleError, "unrelated_owner"):
                    recorder.reserve_declared_sites()

    def test_the_dormant_probe_leaves_the_two_stand_ins_out(self):
        """12/27: the probe turns SportsCenter news off, so the trade story's repair ran there and the table run stopped at
        its very end (five places without an owner)."""
        import inspect
        from mod_editor.core import mod_build, nfl2k5_save_room as save_room, nfl2k5_trade_story_guard as trade_story
        owners = {"_apply_trade_story_guard": trade_story, "_apply_save_room": save_room}
        self.assertEqual(set(cm.STAND_INS), set(owners))
        for name, owner in owners.items():
            self.assertIn(owner.__name__.rsplit(".", 1)[-1], inspect.getsource(getattr(mod_build, name)))
        source = inspect.getsource(cm.build_manifest)
        probe = source.index("Building the separate dormant-owner allocation probe")
        left_out = source.index("for name in STAND_INS:")
        self.assertLess(probe, left_out)
        self.assertLess(left_out, source.index("build.build(replace(plan"))

    def test_play_calling_and_coachs_pick_are_declared_whole(self):
        """12/25: they ride with the CPU coaches, whom an observed build leaves out; every finished disc has them."""
        from mod_editor.core import nfl2k5_coach_pick as pick, nfl2k5_play_calling as calling
        rows = {(owner, va, size) for owner, va, size, _label in cm.declared_owner_sites()}
        wanted = {("nfl2k5_play_calling", va, len(retail)) for _name, va, retail, _ in calling.sites()}
        wanted |= {("nfl2k5_coach_pick", va, len(retail)) for _name, va, retail, _ in pick.sites(0)}
        self.assertLessEqual({0x1642A4, 0x17F1D0, 0x20B7C0, 0x23CF16, 0x2D3CA5, 0x2E309B, 0x2E44C9, 0xAA67E, 0xAA7CA}, {va for _o, va, _s in wanted})
        self.assertEqual(wanted - rows, set())

    def test_the_neighbour_set_names_real_owners(self):
        from mod_editor.core import (nfl2k5_anniversary_kickoff as ak, nfl2k5_coin_defer as coin,
                                     nfl2k5_decided_clock as clock, nfl2k5_defensive_try as dt)
        self.assertEqual(cm.ERA_RULES_CHAINED_OWNERS, frozenset({ak.OWNER, coin.OWNER, clock.OWNER, dt.OWNER,
                                                                  "nfl2k5_kick_rules", "nfl2k5_overtime"}))


class UnreservedChangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        cls.retail = retail_bytes()
        cls.image = XbeImage(cls.retail)

    def test_declared_sites_are_mapped_retail_bytes(self):
        from mod_editor.core import nfl2k5_play_clips as clips
        in_memory = []       # places the game clears at its start: they are in no file
        for owner, va, size, label in cm.declared_owner_sites():
            section = self.image.section(va, size)
            if section is not None and va >= section.file_end:
                in_memory.append((owner, va, size))
                continue
            self.assertEqual(len(self.image.read(va, size)), size, (owner, label))
        self.assertEqual(in_memory, [(clips.OWNER, clips.OPENED, 4)])

    def test_changed_bytes_outside_spans_are_reported(self):
        self.assertEqual(cm.unreserved_changes(self.retail, self.retail, []), [])
        changed = bytearray(self.retail)
        at = self.image.offset(0x127182, 4)
        changed[at:at + 4] = bytes(b ^ 0xFF for b in changed[at:at + 4])
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), []), [(0x127182, 0x127186)])
        span = dict(start=hex(0x127181), end=hex(0x127186), size=5, owner="nfl2k5_moment_venues", basis="test")
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), [span]), [])
        half = dict(span, end=hex(0x127184), size=3)
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), [half]), [(0x127184, 0x127186)])

    def test_the_player_pieces_are_recorded_under_the_name_their_step_calls(self):
        """12/23: the build installs them through install_code, the recorder knew only apply, and 25 bytes in six places had no
        owner at the run's very end."""
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core import (nfl2k5_equipment_pieces as equipment, nfl2k5_guardian_cap_nxt as caps,
                                     nfl2k5_helmet_types as helmets, nfl2k5_super_bowl_patch as patch_)
        self.assertNotIn("install_code", cm.writer_names(space))
        payload = space.apply(self.retail, space.dormant_union(), scaleout=True)[0]
        for module in (caps, equipment, helmets, patch_):
            if not module.available():
                continue
            self.assertIn("install_code", cm.writer_names(module))
            recorder = cm.Recorder(self.retail)
            before, (payload, _receipt) = payload, recorder.wrapper(module, "install_code")(payload)
            self.assertNotEqual(before, payload)
            for name, va, retail, _new in module.sites(0x14DA000):
                self.assertTrue([s for s in recorder.spans if s["owner"] == module.OWNER and s["basis"].startswith("full owner site")
                                 and int(s["start"], 0) <= va and int(s["end"], 0) >= va + len(retail)], (module.OWNER, name))

    def test_the_name_of_the_moments_mode_is_recorded_under_its_owner(self):
        """12/24: every build writes five texts (NFL Moments); no wrapper saw them and the run stopped at its very end."""
        from mod_editor.core import nfl2k5_moments_name as name
        recorder = cm.Recorder(self.retail)
        named, _ = recorder.wrapper(name, "apply")(self.retail)
        self.assertEqual({(s["owner"], int(s["start"], 0), s["size"]) for s in recorder.spans
                          if s["basis"].startswith("full owner site")},
                         {("nfl2k5_moments_name", va, room) for _label, va, room, _old, _new in name.XBE_SITES})
        self.assertEqual(cm.unreserved_changes(self.retail, named, [s for s in recorder.spans]), [])
        self.assertIn("nfl2k5_moments_name", Path(cm.__file__).read_text(encoding="utf-8").split("def build_manifest", 1)[1])

    def test_the_pop_ups_places_are_declared_and_share_only_the_number_cell(self):
        from mod_editor.core import nfl2k5_espn_panels as panels, nfl2k5_modern_numbers as numbers, nfl2k5_xbe_space as space
        rows = {(va, size) for owner, va, size, _label in cm.declared_owner_sites() if owner == cm.PANELS_OWNER}
        self.assertEqual(rows, {(va, len(new)) for va, _retail, new in (panels.PROGRAM | panels.SEVEN).values()})
        call = next(site for _n, site, plain, _t in numbers.list_sites(space.MODERN_NUMBERS_VA)
                    if panels.PROGRAM["position_number"][0] <= site < panels.PROGRAM["position_number"][0]
                    + len(panels.PROGRAM["position_number"][2]))
        recorder = cm.Recorder(self.retail)
        recorder.reserve(call, 5, "nfl2k5_modern_numbers", "test")
        recorder.reserve_declared_sites()
        recorder = cm.Recorder(self.retail)
        recorder.reserve(panels.PROGRAM["card_words"][0], 5, "unrelated_owner", "test")
        with self.assertRaisesRegex(OracleError, "unrelated_owner"):
            recorder.reserve_declared_sites()

    def test_the_number_spacing_alone_is_recorded_under_its_owner(self):
        """12/23: the 2026 season writes the spacing through apply_spacing; no wrapper saw it and the run stopped at its end."""
        from mod_editor.core import nfl2k5_number_kerning as kerning
        self.assertIn("apply_spacing", cm.WRITERS)
        recorder = cm.Recorder(self.retail)
        spaced, _ = recorder.wrapper(kerning, "apply_spacing")(self.retail)
        self.assertNotEqual(spaced, self.retail)
        self.assertEqual(cm.unreserved_changes(self.retail, spaced, recorder.spans), [])
        self.assertTrue(any(int(s["start"], 0) <= kerning.BLOCK_VA and int(s["end"], 0) >= kerning.BLOCK_VA + kerning.BLOCK_SIZE
                            and s["owner"] == kerning.OWNER for s in recorder.spans))


if __name__ == "__main__":
    unittest.main()
