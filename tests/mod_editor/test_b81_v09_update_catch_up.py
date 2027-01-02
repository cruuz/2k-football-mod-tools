"""b81 v0.9 update: the in-place update of the released v0.9 standard
disc brings every executable owner a full build installs whose v0.9 form the owner's own apply() upgrades in place.

The reviewer measured that even with every box ticked the updated executable kept the v0.9 revision of the simulated
Games Played credit (sim_stats, "previous"), the SPECIAL returner sites (returner_fix, "legacy"), the opening-toss
deferral (coin_defer, "previous"), the LED clock digits (clock_led, "legacy"), the coach record fix, the franchise load
guard and had no modern jersey numbers, so the new award vote ran on the old Games Played credit. Each of those owners now
rides EVERY v0.9 update (V09_UPDATE_TRUTH in mod_build: an owner rides with the features that depend on it).

The executable each update ends on is taken from the Studio's own preflight chain (nothing is written; the 6 GB image
hash is taken as the release's, as test_b81_released_disc_owners.CurrentV09Update does), for the two ends a user can
pick: one box (starting backfield cards) and every box with Simulated injuries on Realistic.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mod_editor.core import mod_build

V09_DISC = Path(os.environ.get("NFL2K5_V09_RELEASED_DISC",
                               "/media/user/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE",
                                 "/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))

MIXES = {"one_box": dict(backfield_cards=True),
         "all_boxes_realistic": dict(save_list_type_guard=True, modern_injured_reserve=True, backfield_cards=True,
                                     gadget_play=True, team_building=True, sim_qb_injuries="realistic"),
         "all_boxes_retail": dict(save_list_type_guard=True, modern_injured_reserve=True, backfield_cards=True,
                                  gadget_play=True, team_building=True, sim_qb_injuries="retail"),
         "ir_trades_realistic": dict(modern_injured_reserve=True, cpu_trades="realistic"),
         # Custom 0% installs the room's piece 3 without the floor and leaves Realistic trades out
         # without modern injured reserve; a quarterback room setting alone brings the room and the trades setting
         "custom0_trades_realistic": dict(sim_qb_injuries="custom", custom_rate=0.0, cpu_trades="realistic"),
         "room_realistic_alone": dict(qb_room="realistic")}
# Not parts of the released executable: v0.9's own code reads the first two "foreign" there as well (12/26).
NOT_ON_V09 = {"uniform_choice": "off on v0.9; other parts of v0.9 write in its place",
              "flatter_deep_ball": "off on v0.9; the throw settings of v0.9 are in its place",
              "prospect_names": "names on the disc; an executable alone cannot show them"}
# Changed on December 28 after mod_build's own list of what stays was closed; the update leaves both as they are on v0.9.
STAYS_SINCE_DECEMBER_28 = {"camera": "the original TV camera in games you only watch needs a full build",
                           "qb_accuracy": "the straighter bullet passes need a full build"}
# The executable steps of the update's expected chain, in chain order; the last one that runs gives the final executable.
LAST_STEPS = ("_squads_upgrade", "_v09_catch_up_upgrade")


def updated_executables():
    """{mix: (receipt, final executable)} from the Studio's own preflight chain on the released disc."""
    executable = mod_build._xbe_bytes(V09_DISC)
    release = mod_build._v09_reference(V09_DISC, executable)
    out = {}
    for name, choices in MIXES.items():
        seen = []
        patches = []
        for step in LAST_STEPS:
            real = getattr(mod_build, step, None)
            if real is None:
                continue

            def spy(payload, _real=real):
                result = _real(payload)
                seen.append(result[0])
                return result
            patches.append(mock.patch.object(mod_build, step, side_effect=spy))
        plan = mod_build.v09_disc_update(V09_DISC, Path(tempfile.gettempdir()) / "never-written-v09.iso", **choices)
        with mock.patch("mod_editor.core.modpack.hash_file", return_value=release["image_sha256"]):
            for p in patches:
                p.start()
            try:
                receipt = mod_build._update_v09_disc(plan, lambda *_: None, preflight=True, project=False)
            finally:
                for p in patches:
                    p.stop()
        out[name] = (receipt, seen[-1], plan)
    return executable, out


def inspected(executable: bytes) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "default.xbe"
        path.write_bytes(executable)
        report = mod_build.inspect(path)
    return {key: value for key, value in report.items() if key != "path" and isinstance(value, str)}


def site_bytes_equal_retail_install(module, updated: bytes) -> list[int]:
    """Offsets (past the headers) where the owner's install on the retail executable differs from retail and the
    updated executable differs from that install: an in-place owner's sites must be byte-identical to a full build's."""
    retail = RETAIL_XBE.read_bytes()
    installed, _ = module.apply(retail)
    assert len(installed) == len(retail)
    changed = [i for i in range(0x1000, len(retail)) if retail[i] != installed[i]]
    assert changed, module.__name__
    return [i for i in changed if updated[i] != installed[i]]


@unittest.skipUnless(V09_DISC.is_file(), "the released v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class V09UpdateCatchUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.mixes = updated_executables()

    def owner_rides_every_update(self, module_name, key, before_state, *, in_place_sites=False):
        module = mod_build._core_module(module_name)
        self.assertEqual(module.status(self.before), before_state, module_name)
        for mix, (receipt, after, _plan) in self.mixes.items():
            with self.subTest(mix=mix):
                self.assertEqual(module.status(after), "applied")
                self.assertIn(key, receipt["v09_update"])
                if in_place_sites and RETAIL_XBE.is_file():
                    self.assertEqual(site_bytes_equal_retail_install(module, after), [])

    def test_games_played_credit_rides_every_update(self):
        """The award vote's defensive peers need 12 games (nfl2k5_awards.PEER_MIN_GAMES); the v0.9 sim_stats (pace only)
        does not credit substitutes with a game, so the vote and its Games Played credit arrive together."""
        self.owner_rides_every_update("nfl2k5_sim_stats", "sim_stats", "previous", in_place_sites=True)

    def test_special_returner_sites_ride_every_update(self):
        """Depth locks revision 6 rides every update (league aging); the returner fix shares the all-star call with it."""
        self.owner_rides_every_update("nfl2k5_returner_fix", "returner_fix", "legacy", in_place_sites=True)

    def test_opening_toss_deferral_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_coin_defer", "coin_defer", "previous")

    def test_the_hotfixes_ride_every_update_last(self):
        """hf811 score fix: an overturned ruling counts for the club that ran the play on an updated v0.9 disc too. Its owner
        appends an allocation behind every other one, so it is behind the other catch-up rows (Astra review of the fix, note 4).
        hf812: so does the suggested call's, which stands behind it in LATE_OWNERS, and the fantasy draft's: the last row."""
        self.assertEqual(mod_build._V09_CATCH_UP[-3:], (("overturn_log", "nfl2k5_overturn_log", "previous", "apply"),
                                                         ("suggested_call", "nfl2k5_suggested_call", "previous", "apply"),
                                                         ("fantasy_pool", "nfl2k5_fantasy_pool", "previous", "apply")))
        self.assertIn(("overturn_log", "every", ("overturn_log",)), [row[:3] for row in mod_build.V09_UPDATE_TRUTH])
        self.assertIn(("suggested_call", "every", ("suggested_call",)), [row[:3] for row in mod_build.V09_UPDATE_TRUTH])
        self.assertIn(("fantasy_pool", "every", ("fantasy_pool",)), [row[:3] for row in mod_build.V09_UPDATE_TRUTH])
        self.owner_rides_every_update("nfl2k5_overturn_log", "overturn_log", "previous")
        self.owner_rides_every_update("nfl2k5_suggested_call", "suggested_call", "previous")
        self.owner_rides_every_update("nfl2k5_fantasy_pool", "fantasy_pool", "previous")

    def test_led_clock_digits_ride_every_update(self):
        self.owner_rides_every_update("nfl2k5_clock_led", "modern_clock_led", "legacy")

    def test_coach_records_fix_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_coach_career_fix", "coach_career_fix", "previous", in_place_sites=True)

    def test_franchise_load_guard_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_load_user_team_guard", "load_user_team_guard", "previous",
                                      in_place_sites=True)

    def test_modern_jersey_numbers_ride_every_update(self):
        self.owner_rides_every_update("nfl2k5_modern_numbers", "modern_numbers", "retail")

    def test_re_signing_speech_rides_with_the_economy(self):
        """A full build installs it with the franchise economy (throw tuning, b81 I13); every update brings the economy."""
        self.owner_rides_every_update("nfl2k5_resign_speech", "resign_speech", "retail", in_place_sites=True)

    def test_practice_with_two_full_rosters_rides_every_update(self):
        """The update brings practice squads of 16, so 130 men reach the loading loop that wrote behind its table."""
        self.owner_rides_every_update("nfl2k5_practice_reserves", "practice_reserves", "previous")

    def test_catch_odds_and_star_ride_every_update(self):
        self.owner_rides_every_update("nfl2k5_catch_slider", "catch_slider", "previous")
        self.owner_rides_every_update("nfl2k5_player_star", "player_star", "legacy")

    def test_the_overfull_frame_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_display_list_stability", "xemu_display_list_fix", "retail")


    def test_the_truth_table_names_exactly_the_steps_of_each_choice(self):
        """V09_UPDATE_TRUTH (what the release notes and the Build page say) against the receipt of the real chain."""
        for mix, (receipt, _after, plan) in self.mixes.items():
            with self.subTest(mix=mix):
                self.assertEqual(sorted(set(receipt["v09_update"])), sorted(mod_build.v09_update_steps(plan)))

    def test_the_truth_table_names_exactly_the_owners_each_choice_moves(self):
        before = inspected(self.before)
        for mix, (receipt, after, plan) in self.mixes.items():
            with self.subTest(mix=mix):
                state = inspected(after)
                moved = {key for key in set(before) | set(state) if before.get(key) != state.get(key)}
                named = {owner for step, when, owners, _what in mod_build.V09_UPDATE_TRUTH
                         if mod_build._v09_update_when(plan, when) for owner in owners}
                self.assertEqual(sorted(moved), sorted(named))
                self.assertEqual({k: state[k] for k in moved if state[k] not in ("applied", "current")}, {})

    def test_what_stays_v09_is_named_and_only_that_reads_earlier_after_the_update(self):
        before = inspected(self.before)
        stays = {key for key, _why, _text in mod_build.V09_UPDATE_STAYS}
        modules = {key: mod_build._core_module("nfl2k5_" + key) for key in stays if key not in before}
        self.assertEqual(sorted(key for key, module in modules.items() if module is None), [])
        for mix, (_receipt, after, plan) in self.mixes.items():
            with self.subTest(mix=mix):
                state = inspected(after)
                # the owners of a choice this update does not make stay as they are on v0.9 too (named in the table)
                unchosen = {owner for _step, when, owners, _what in mod_build.V09_UPDATE_TRUTH
                            if not mod_build._v09_update_when(plan, when) for owner in owners}
                kept = stays | unchosen | set(STAYS_SINCE_DECEMBER_28)
                self.assertEqual({k: (before.get(k), state.get(k)) for k in kept if state.get(k) != before.get(k)}, {})
                # a part that lives in the disc's pictures alone has no state in the executable, and the table says so
                data_only = {k for k, m in modules.items() if not hasattr(m, "status")}
                self.assertLessEqual(data_only, {k for k, why, _text in mod_build.V09_UPDATE_STAYS if why == "disc data"})
                self.assertEqual({k: (m.status(self.before), m.status(after)) for k, m in modules.items() if k not in data_only
                                  if m.status(after) != m.status(self.before)}, {})
                earlier = {k for k, v in state.items() if v in ("previous", "legacy")}
                self.assertEqual(sorted(earlier - kept), [])
                # 12/26: the older 16:9 picture read "foreign" and so stayed behind without a word
                unread = {k for k, v in state.items() if v == "foreign"}
                self.assertEqual(sorted(unread - kept - set(NOT_ON_V09)), [])


class V09UpdateDependencies(unittest.TestCase):
    """Task 2: for every mix of the update's choices a user can reach, each installed owner's requirements are installed
    too (V09_UPDATE_REQUIRES, enforced by _update_v09_disc before it copies)."""

    @staticmethod
    def reachable_mixes():
        import itertools
        sims = (dict(), dict(sim_qb_injuries="retail"), dict(sim_qb_injuries="realistic"),
                dict(sim_qb_injuries="custom", custom_rate=0.0), dict(sim_qb_injuries="custom", custom_rate=0.5))
        for boxes in itertools.product((False, True), repeat=len(mod_build.V09_UPDATE_CHOICES)):
            for sim in sims:
                for trades, room in itertools.product((None, "retail", "realistic"), repeat=2):
                    choices = dict(zip(mod_build.V09_UPDATE_CHOICES, boxes), **sim)
                    if trades is not None:
                        choices["cpu_trades"] = trades
                    if room is not None:
                        choices["qb_room"] = room
                    try:
                        yield choices, mod_build.v09_disc_update("v09.iso", "new.iso", **choices)
                    except ValueError:
                        continue   # no choice at all: the page and the command refuse it

    def test_every_reachable_mix_installs_each_owners_requirements(self):
        count = 0
        for choices, plan in self.reachable_mixes():
            count += 1
            with self.subTest(**{k: v for k, v in choices.items() if v}):
                steps = mod_build.v09_update_steps(plan)
                self.assertEqual(mod_build._v09_update_missing(plan, steps), [])
        self.assertGreater(count, 1400)

    def test_the_tables_name_known_steps(self):
        steps = {step for step, *_ in mod_build.V09_UPDATE_TRUTH}
        for step, needs, _why in mod_build.V09_UPDATE_REQUIRES:
            self.assertIn(step, steps)
            self.assertIn(needs, steps)
        for key, _name, _state, _how in mod_build._V09_CATCH_UP:
            self.assertIn((key, "every"), {(step, when) for step, when, *_ in mod_build.V09_UPDATE_TRUTH})
        every = {step for step, when, *_ in mod_build.V09_UPDATE_TRUTH if when == "every"}
        for step, needs, _why in mod_build.V09_UPDATE_REQUIRES:
            if step in every:
                self.assertIn(needs, every, f"{step} rides every update, so {needs} must too")

    def test_a_mix_that_would_break_a_requirement_is_refused(self):
        plan = mod_build.v09_disc_update("v09.iso", "new.iso", backfield_cards=True)
        steps = [s for s in mod_build.v09_update_steps(plan) if s != "sim_stats"]
        self.assertEqual(mod_build._v09_update_missing(plan, steps), [("season_awards", "sim_stats")])


V09_XBE = Path(os.environ.get("NFL2K5_V09_RELEASED_XBE", ""))


@unittest.skipUnless(V09_XBE.is_file(), "the released v0.9 default.xbe is absent (NFL2K5_V09_RELEASED_XBE)")
class V09CatchUpInPlace(unittest.TestCase):
    """The disc route's writer (_apply_v09_catch_up_in_place) writes exactly what the preflight chain computes, reads every
    owner back as applied and records each in the receipt; run again on its own output it refuses (no owner reads its
    v0.9 state any more)."""

    def test_the_in_place_writer_equals_the_expected_chain(self):
        released = V09_XBE.read_bytes()
        expected, upgrade = mod_build._v09_catch_up_upgrade(released)
        self.assertEqual(sorted(upgrade), sorted(key for key, *_ in mod_build._V09_CATCH_UP))
        disc = {"xbe": released}
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda _target: disc["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes",
                                  side_effect=lambda _target, payload: disc.__setitem__("xbe", payload)):
            mod_build._apply_v09_catch_up_in_place(Path("copy.iso"), receipt, lambda *_: None)
            self.assertEqual(disc["xbe"], expected)
            self.assertEqual([step["step"] for step in receipt["steps"]], ["v09_catch_up"])
            self.assertEqual(receipt["result"], {key: "applied" for key, *_ in mod_build._V09_CATCH_UP})
            with self.assertRaisesRegex(ValueError, "expected sim_stats to read previous"):
                mod_build._apply_v09_catch_up_in_place(Path("copy.iso"), receipt, lambda *_: None)


if __name__ == "__main__":
    unittest.main()
