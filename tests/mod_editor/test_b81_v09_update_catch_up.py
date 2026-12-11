"""b81 v0.9 update (coordinator 12/10, after reviewer 3's table B1b): the in-place update of the released v0.9 standard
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
                               "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE",
                                 "/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))

MIXES = {"one_box": dict(backfield_cards=True),
         "all_boxes_realistic": dict(save_list_type_guard=True, modern_injured_reserve=True, backfield_cards=True,
                                     gadget_play=True, team_building=True, sim_qb_injuries="realistic"),
         "all_boxes_retail": dict(save_list_type_guard=True, modern_injured_reserve=True, backfield_cards=True,
                                  gadget_play=True, team_building=True, sim_qb_injuries="retail"),
         "ir_trades_realistic": dict(modern_injured_reserve=True, cpu_trades="realistic")}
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

    def test_led_clock_digits_ride_every_update(self):
        self.owner_rides_every_update("nfl2k5_clock_led", "modern_clock_led", "legacy")

    def test_coach_records_fix_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_coach_career_fix", "coach_career_fix", "previous", in_place_sites=True)

    def test_franchise_load_guard_rides_every_update(self):
        self.owner_rides_every_update("nfl2k5_load_user_team_guard", "load_user_team_guard", "previous",
                                      in_place_sites=True)

    def test_modern_jersey_numbers_ride_every_update(self):
        self.owner_rides_every_update("nfl2k5_modern_numbers", "modern_numbers", "retail")


if __name__ == "__main__":
    unittest.main()
