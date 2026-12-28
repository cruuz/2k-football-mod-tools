"""The recommended 128 MB build is the SOFTDRINK 2K28 release recipe (data/nfl2k5_release_gates.json, gate "softdrink").

The rule: what we play is what users build. A new option that nobody switched on must not be missing there by
accident, so every option that is off in that recipe stands here with its reason. A new option that is off, or one that
was switched on and still stands here, fails."""
import json
import os
import sys
import unittest
from dataclasses import MISSING, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import mod_build  # noqa: E402

#: option: why the recommended 128 MB build leaves it off
OFF_ON_PURPOSE = {
    "rookie_caps": "two simulated franchises filled with 90+ players and one free agency each passed 20e9 instructions",
    # choices of the person who builds
    "overwrite": "a file dialog answer, not a feature",
    "keep_washington_redskins": "a user's choice; the recipe uses the 2026 name",
    "position_pools_keep_olb": "compatibility with older custom saves",
    "trim_intro_videos": "the recipe has its own intro video instead",
    # a stricter variant of something that is on
    "abilities_lock_right_stick": "restriction; base moves stay available",
    "abilities_lock_special_moves": "restriction; abilities only add bonuses",
    "abilities_button_moves_stars_only": "restriction; the stick and charge rules are the ones in use",
    "cpu_clock2_overtime": "variant of the CPU clock option, off in every preset",
    "music_userlist": "the menus play the game's own seven tracks; twelve of the 59 jukebox songs are spoken outtakes",
    # replaced by, or in conflict with, something that is on
    "accel_ramp": "off in the released recipes since v0.8",
    "guardian_cap": "the older helmet trial; Modern helmets is on and the two exclude each other",
    "guardian_overlay": "the older cap; it excludes the hair styles",
    "guardian_everyone_practice": "caps only for the players who really wear one",
    "kick_power": "the Basic preset's kicking fix; Modern kick rules is on",
    "kickoff_relocated": "an unfinished kickoff trial; the dynamic kickoff is on",
    "modern_arrowhead": "Kansas City comes from the 2026 venue art",
    "xbe_space": "a test switch for the space allocator, which the other options turn on by themselves",
    # measured or decided against, 2026-12-22
    "cpu_qb_zone_windows": "measured harmful: more sacks, fewer points for the computer's quarterbacks",
    "cpu_play_brake": "the computer repeats a play less often: decided 2026-12-23",
    "cpu_qb_recheck": "never tested together with the new passing code",
    "cpu_qb_tiers": "turns the zone windows on, so it costs the same sacks (65 test games, 2026-12-22)",
    "cpu_catch_burst": "long catches: still being measured, decided 2026-12-23",
    "cpu_run_burst": "long runs: still being measured, decided 2026-12-23",
    "letter_grades": "hides the gap between good players and stars; numbers are shown instead",
    # stadiums that keep the game's own building
    "modern_gillette": "2026-11-25: the original Gillette is better than our model",
    "modern_lambeau": "since beta 76 the recipe keeps the original Lambeau Field",
    # built, but never accepted in a running game
    "catch_snap_limit": "experimental, off until an emulator witness",
    "coach_carousel": "experimental, off until its emulator test passes",
    "cpu_runner_vision": "experimental, off until its emulator test passes",
    "db_dive_window": "experimental, unwitnessed",
    "audible_legend": "2026-12-22: the new audible panel names every button itself and takes its place",
    "flatter_deep_ball": "off in every preset; the throw settings in use replace it",
    "franchise_2026_rules": "experimental, off in every preset",
    "kickoff_return_blocking": "waits for a feel test",
    "majestic13_super_bowl": "off in every preset; Majestic 13 itself is on",
    "playbook_pair": "experimental, off in every preset",
    "read_option_runtime": "experimental, off in every preset",
    "reserves_16": "experimental; the practice squad options are the ones in use",
    "scramble_blocking": "waits for a feel test",
    "senior_bowl": "experimental, off in every preset",
    "music_shuffle": "2026-12-24: with it the menus of the running game stay silent; without it the game plays its own music",
    "seven_on_seven": "held until it is repaired",
    # needs something this build is not
    "edition_save_notes": "messages of the 64 MB edition",
    "hires_pack": "needs the user's own texture folder",
}


def recommended():
    """{option: value} of the release recipe over its preset, the way a build reads them."""
    gates = json.loads((ROOT / "data" / "nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]
    gate = next(g for g in gates if g["id"] == "softdrink")
    values = {f.name: f.default for f in fields(mod_build.BuildPlan) if f.default is not MISSING}
    values.update(mod_build.PRESETS[gate["preset"]])
    values.update(gate["overrides"])
    return values


class RecommendedBuildTests(unittest.TestCase):
    def test_every_option_that_is_off_stands_here_with_its_reason(self):
        off = {name for name, value in recommended().items() if value is False}
        self.assertEqual(sorted(off - set(OFF_ON_PURPOSE)), [],
                         "off in the recommended 128 MB build and nobody said why: switch it on in the release recipe "
                         "(and data/nfl2k5_release_gates.json), or add its reason here")
        self.assertEqual(sorted(set(OFF_ON_PURPOSE) - off), [], "listed as off, but it is on or gone: remove it here")
        for name, reason in OFF_ON_PURPOSE.items():
            self.assertGreater(len(reason), 10, name)

    def test_it_is_the_128_mb_build(self):
        self.assertEqual(recommended()["console_memory"], 128)

    def test_the_presets_alone_carry_no_new_stadium(self):
        """The stadiums need the art that comes with the SOFTDRINK project (project rule, 2026-12-22)."""
        stadiums = [n for n in recommended() if n.startswith("modern_") and n in {
            "modern_metlife", "modern_metlife_model", "modern_sofi", "modern_highmark", "modern_att", "modern_levis",
            "modern_allegiant", "modern_mercedes_benz", "modern_usbank", "modern_lucas_oil", "modern_state_farm",
            "modern_hard_rock", "modern_everbank", "modern_gillette", "modern_lambeau"}]
        self.assertEqual(len(stadiums), 15)
        for preset, values in mod_build.PRESETS.items():
            self.assertEqual([n for n in stadiums if values.get(n)], [], preset)

    def test_no_build_turns_on_the_three_quarterback_reading_options(self):
        """Off everywhere, at 64 MB too, and only selectable (project rule, 2026-12-22): the zone windows gave the computer's
        quarterbacks more sacks and fewer points, the tiers turn the windows on, and none of the three was tested together
        with the new passing code."""
        from mod_editor.core import nfl2k5_memory_budget as budget

        names = ("cpu_qb_zone_windows", "cpu_qb_recheck", "cpu_qb_tiers")
        self.assertLessEqual(set(names), {f.name for f in fields(mod_build.BuildPlan)})       # still there to select
        read = lambda values, name: values.get(name) if isinstance(values, dict) else getattr(values, name, None)
        builds = {"the recommended 128 MB build": recommended(), "the 64 MB profile": budget.recommended_64_profile()}
        for preset, values in mod_build.PRESETS.items():
            builds[preset] = values
            for memory in (128, 64):
                builds[f"{preset} at {memory} MB"] = mod_build.apply_preset(
                    mod_build.BuildPlan("", "", console_memory=memory), preset)
        gates = json.loads((ROOT / "data" / "nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]
        for gate in gates:                                                      # Redskins kept and trimmed intro as well
            builds["the check build " + gate["id"]] = {**mod_build.PRESETS[gate["preset"]], **gate.get("overrides", {})}
        folder = os.environ.get("NFL2K5_B81_STANDARD_SOURCES")                  # the recipe files of Full and LITE themselves
        for name in ("recipe.json", "SOFTDRINK-build-recipe.json", "assets/documents/frozen-recipe.json") if folder else ():
            recipe = Path(folder).parent / "v10-sources-64" / name              # Full's staged copy takes its options from the gate list
            builds["the LITE document " + name] = json.loads(recipe.read_text(encoding="utf-8"))["overrides"]
        for build, values in builds.items():
            with self.subTest(build=build):
                self.assertEqual([name for name in names if read(values, name)], [])


if __name__ == "__main__":
    unittest.main()
