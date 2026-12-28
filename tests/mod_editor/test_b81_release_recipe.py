"""b81 #43 (integration tasks 5 and 6): the SOFTDRINK release recipe turns on every beta 81 option the release ships.

The combined lead's B build (022022548, xbe d40f9e44) left CPU team building off: a stock preset derives team_building
from that preset's own franchise_economy and draft_ai (mod_build.py, b81 team building), softdrink_experimental has the
economy off, and the release recipe turned the economy on without naming team building. A recipe is the preset plus its
overrides (modpack_sources.build_plan), so every beta 81 option whose preset value is not the release's must be named.

- GateRecipe: the softdrink gate in data/nfl2k5_release_gates.json (the source the staged recipe copies are regenerated
  from) builds a plan with every release option on. Runs everywhere.
- StagedRecipes: the staged release sources (NFL2K5_B81_STANDARD_SOURCES, v10-sources-128 and its v10-sources-64 sibling)
  are the reviewed files (sha256 pins); each 128 MB document builds that plan, and each 64 MB document builds the
  v0.9 64 MB plan but for its correctness fixes (no new beta 81 feature at 64 MB in v0.10).
- FinalBuild: a finished build's own readback (NFL2K5_B81_FINAL_BUILD: the disc image or its default.xbe) reads
  "applied" for every beta 81 franchise owner its recipe turns on, never "retail"; with NFL2K5_B81_FINAL_RECEIPT, the
  receipt's plan carries the release values, no step was left out and its left_out list is empty (the final clean
  build runs with NFL2K5_BUILD_STRICT=1). The readback is taken again here: a full build takes its receipt
  readback before the late owner steps (team building, injured reserve), so the receipt's own copy can be stale.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import mod_build, modpack_sources  # noqa: E402

STANDARD_SOURCES = Path(os.environ.get("NFL2K5_B81_STANDARD_SOURCES",
                                       "/media/user/Storage/2K5-project/beta81/v10-sources-128"))
DOCUMENTS = ("recipe.json", "assets/documents/frozen-recipe.json", "SOFTDRINK-build-recipe.json")

# The release's beta 81 options and the value each 128 MB build must carry (integration task 6; each lane's REVIEW_ME
# names its option key).
RELEASE_128 = {
    "team_building": True,            # #31 CPU clubs draft and sign for need (the owner's Chiefs WR fix), #43
    "franchise_economy": True,        # #34 economy revision 10
    "draft_ai": True,                 # team building runs inside the draft AI
    "modern_numbers": "modern",       # #32 modern numbers (128 MB only)
    "honors_page": True,              # #38 the season award vote installs with the honors owner
    "season_2026": True,              # #37 SportsCenter news; the booth, stadium welcome and stale-speech lines
    "sportscenter_lineup": True,      # #37 SportsCenter lines
    "sim_realism": True,              # #35 simulated outcomes and #27 fullback targets ride with season realism
    "sim_qb_injuries": "realistic",   # qb34; the room and CPU trades follow it (below)
    "classic_crowd": True,            # #33 the classic Seamen's crowd
    "modern_gillette": False,         # #24: the game's original building stays
    "weekly_progression": True,       # #40 league aging
    "player_progress": True,          # #40 league aging
    "star_career": True,              # #40 star_career re-derived from the aging curves
    "modern_injured_reserve": True,   # the QB floor's needs; modern numbers' IR rule
    "helmet_side_numbers": True,
    "show_block_guard": True,         # #22 the playoff overtime crash fix
    "rookie_faces": True,             # #30
    "franchise_history": True,        # stream-history I08: live franchise history footer on with history_screen
}
# Unnamed, these follow the quarterback option (DESIGN_CHANGES C1, ruling R6); on the release recipe they resolve to:
DERIVED_128 = {"qb_room": "realistic", "cpu_trades": "realistic"}
# The 64 MB edition:
# no new beta 81 feature in v0.10, only correctness fixes. Its plan is the v0.9 64 MB recipe's plan but for these:
CORRECTNESS_64 = {"edition_save_notes": True,                                    # beta 81 review M1: the 64 MB save messages
                  "cpu_qb_zone_windows": False, "cpu_qb_recheck": False,        # off in every edition: more sacks, fewer points (65 games)
                  "music_policy": "retail", "music_userlist": False,            # the game's own menu tracks: twelve jukebox songs are spoken outtakes
                  "modern_gillette": False}   # off in every edition since 11/25; the stadium light is made for the original building
NOT_IN_64 = {"team_building": False, "modern_numbers": False, "sim_qb_injuries": None, "franchise_history": False}
V09_SOURCES_64 = STANDARD_SOURCES.parent / "v09-sources-64"

# The reviewed staged recipe documents (#43: team_building true and modern_gillette false added to the overrides of
# the three 128 MB documents, nothing else changed; regenerate the pins with the folder, never by hand).
STAGED_SHA256 = {
    128: {
        "recipe.json": "ffa9fa615cb6746fc673d326c6b109817f93840dd4222b2da936ca1d93b1c8d6",
        "assets/documents/frozen-recipe.json": "cadc5cf138bf24b0e2c2d190552f0a58fdf3708540b28fc50c733c64506127e2",
        "SOFTDRINK-build-recipe.json": "1ee9a314d783b2deeb846f1c732ac36b17c0670f5e3cc2caa06ef6f8e8d5063f",
    },
    64: {   # unchanged by #43 (ruling 1): the v0.10 64 MB documents as staged
        "recipe.json": "9bb478d9ce6cb333374b2fe251897a2091ed8b0011b4e70c54f7167373522db0",
        "assets/documents/frozen-recipe.json": "b1a5749b5469daf40b4b0c8df1a9baf4ddf0b7cd101764c0b7a21f35cbd8a2e8",
        "SOFTDRINK-build-recipe.json": "b2bf694a94412e4c54dd65e546364d8280aa29d24556895643f5357baf157152",
    },
}

# Beta 81 franchise owners in a finished build's readback (mod_build.inspect keys) and when the recipe turns each on.
READBACK_OWNERS = {
    "team_building": lambda p: p.team_building,
    "franchise_economy": lambda p: p.franchise_economy,
    "draft_ai": lambda p: p.draft_ai,
    "cpu_trades": lambda p: mod_build._cpu_trades_plan(p)[0] == "realistic",
    "qb_room": lambda p: mod_build._qb_room_level(p) == "realistic",
    "modern_numbers": lambda p: p.modern_numbers == "modern",
    "honors_page": lambda p: p.honors_page,
    "sim_realism": lambda p: p.sim_realism,
    "sim_outcomes": lambda p: p.sim_realism and p.console_memory == 128,
    "sim_qb_injuries": lambda p: p.sim_qb_injuries not in (None, "retail"),
    "player_progress": lambda p: p.player_progress,
    "weekly_progression": lambda p: p.weekly_progression,
    "star_career": lambda p: p.star_career,
    "modern_injured_reserve": lambda p: p.modern_injured_reserve,
    "sportscenter_lineup": lambda p: p.sportscenter_lineup,
    "rookie_faces": lambda p: p.rookie_faces,
    "show_block_guard": lambda p: p.show_block_guard,
    "franchise_history": lambda p: p.franchise_history,
}
# Owners the readback has no key for, read with their own status function on the finished executable.
MODULE_OWNERS = {
    "nfl2k5_awards": lambda p: p.honors_page,
    "nfl2k5_sportscenter_news": lambda p: p.console_memory == 128 and p.season_2026,
}


def _gate_recipe():
    gates = json.loads((ROOT / "data/nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]
    gate = next(g for g in gates if g["id"] == "softdrink")
    # {"given": true} marks a source asset the staged folder supplies (an intro, a marks pack): not a plan value here
    overrides = {k: v for k, v in gate["overrides"].items() if not (isinstance(v, dict) and v.get("given"))}
    return {"preset": gate["preset"], "overrides": overrides}


class _Assert:
    def assert_release(self, plan, wanted, derived=None):
        got = {key: getattr(plan, key) for key in wanted}
        self.assertEqual({k: v for k, v in got.items() if v != wanted[k]}, {})
        for key, value in (derived or {}).items():
            level = mod_build._qb_room_level(plan) if key == "qb_room" else mod_build._cpu_trades_plan(plan)[0]
            self.assertEqual(level, value, key)


class GateRecipe(_Assert, unittest.TestCase):
    def test_the_release_gate_turns_on_every_beta_81_option_it_ships(self):
        plan = modpack_sources.build_plan(_gate_recipe())
        self.assertEqual(plan.console_memory, 128)
        self.assert_release(plan, RELEASE_128, DERIVED_128)

    def test_the_gate_names_team_building_because_the_preset_derives_it_off(self):
        # The preset rule stays (ruling a): softdrink_experimental has the economy off, so it derives team building off;
        # the recipe that turns the economy on must name team building itself.
        preset = mod_build.apply_preset(mod_build.BuildPlan("", ""), "softdrink_experimental")
        self.assertEqual((preset.franchise_economy, preset.team_building), (False, False))
        self.assertIs(_gate_recipe()["overrides"].get("team_building"), True)

    def test_every_option_whose_preset_value_is_not_the_releases_is_named(self):
        # The sweep's rule as a test: an option left unnamed takes the preset's value (or build_plan's: an unnamed
        # sim_qb_injuries reads None), so each release option the preset or build_plan leaves elsewhere is named.
        recipe = _gate_recipe()
        bare = modpack_sources.build_plan({"preset": recipe["preset"], "overrides": {}})
        unnamed = sorted(key for key, value in RELEASE_128.items()
                         if getattr(bare, key) != value and key not in recipe["overrides"])
        self.assertEqual(unnamed, [])


@unittest.skipUnless((STANDARD_SOURCES / "recipe.json").is_file(), "private release sources absent: NFL2K5_B81_STANDARD_SOURCES")
class StagedRecipes(_Assert, unittest.TestCase):
    def editions(self):
        for memory in (128, 64):
            root = STANDARD_SOURCES.parent / f"v10-sources-{memory}"
            if (root / "recipe.json").is_file():
                yield memory, root

    def test_the_staged_documents_are_the_reviewed_files(self):
        for memory, root in self.editions():
            for name in DOCUMENTS:
                with self.subTest(memory=memory, document=name):
                    self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(), STAGED_SHA256[memory][name])

    def test_each_staged_document_builds_the_release(self):
        for memory, root in self.editions():
            for name in DOCUMENTS:
                with self.subTest(memory=memory, document=name):
                    plan = modpack_sources.build_plan(json.loads((root / name).read_text(encoding="utf-8")))
                    self.assertEqual(plan.console_memory, memory)
                    if memory == 128:
                        self.assert_release(plan, RELEASE_128, DERIVED_128)
                        self.assertEqual(mod_build.validate_plan(plan), [])
                    else:
                        self.assertEqual({key: getattr(plan, key) for key in NOT_IN_64}, NOT_IN_64)

    @unittest.skipUnless((V09_SOURCES_64 / "SOFTDRINK-build-recipe.json").is_file(), "the v0.9 64 MB sources are absent")
    def test_the_64_mb_edition_is_v09s_but_for_its_correctness_fixes(self):
        from dataclasses import fields
        v09 = modpack_sources.build_plan(json.loads((V09_SOURCES_64 / "SOFTDRINK-build-recipe.json").read_text(encoding="utf-8")))
        sources = {"source", "target", "roster_edits", "notes", "name", "custom_intro", "modern_venues_2026",
                   "official_marks_pack", "playbook_packs", "weather_plan",   # the documents' own text and asset paths
                   "player_tags"}   # the star list follows the roster of the edition (tools/b81/b81_release_stars.py)
        for name in DOCUMENTS:
            with self.subTest(document=name):
                plan = modpack_sources.build_plan(json.loads(
                    (STANDARD_SOURCES.parent / "v10-sources-64" / name).read_text(encoding="utf-8")))
                changed = {f.name: getattr(plan, f.name) for f in fields(plan)
                           if f.name not in sources and getattr(plan, f.name) != getattr(v09, f.name)}
                self.assertEqual(changed, CORRECTNESS_64)

FINAL_BUILD = os.environ.get("NFL2K5_B81_FINAL_BUILD")
FINAL_RECIPE = os.environ.get("NFL2K5_B81_FINAL_RECIPE", str(STANDARD_SOURCES / "SOFTDRINK-build-recipe.json"))
FINAL_RECEIPT = os.environ.get("NFL2K5_B81_FINAL_RECEIPT")


@unittest.skipUnless(FINAL_BUILD and Path(FINAL_BUILD).is_file() and Path(FINAL_RECIPE).is_file(),
                     "set NFL2K5_B81_FINAL_BUILD to the final disc (or its default.xbe); NFL2K5_B81_FINAL_RECIPE defaults to "
                     "the staged 128 MB build recipe")
class FinalBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = modpack_sources.build_plan(json.loads(Path(FINAL_RECIPE).read_text(encoding="utf-8")))
        cls.readback = mod_build.inspect(FINAL_BUILD)
        cls.xbe = mod_build._xbe_bytes(Path(FINAL_BUILD))

    def test_every_beta_81_franchise_owner_the_recipe_turns_on_reads_applied(self):
        wanted = [key for key, on in READBACK_OWNERS.items() if on(self.plan)]
        self.assertIn("team_building", wanted)
        # merge round 3: with franchise history on (stream-history I08 put it in the release recipe), Player
        # Progress is installed hosted by the history footer host, and the build's own final check expects "hosted"
        # (mod_build._player_progress_hosted); every other owner reads "applied".
        expected = {key: ("hosted" if key == "player_progress" and mod_build._player_progress_hosted(self.plan)
                          else "applied") for key in wanted}
        self.assertEqual({key: self.readback.get(key) for key in wanted if self.readback.get(key) != expected[key]}, {})
        import importlib
        states = {name: importlib.import_module("mod_editor.core." + name).status(self.xbe)
                  for name, on in MODULE_OWNERS.items() if on(self.plan)}
        self.assertEqual({name: state for name, state in states.items() if state != "applied"}, {})

    def test_no_beta_81_franchise_owner_reads_retail(self):
        self.assertEqual(sorted(key for key in READBACK_OWNERS if self.readback.get(key) == "retail"
                                and READBACK_OWNERS[key](self.plan)), [])

    @unittest.skipUnless(FINAL_RECEIPT and Path(FINAL_RECEIPT).is_file(), "set NFL2K5_B81_FINAL_RECEIPT to the Studio receipt")
    def test_no_step_of_the_build_was_left_out(self):
        receipt = json.loads(Path(FINAL_RECEIPT).read_text(encoding="utf-8"))
        problems = [f"plan.{key} = {receipt['plan'].get(key)!r}" for key, value in RELEASE_128.items()
                    if receipt["plan"].get("console_memory", 128) == 128 and receipt["plan"].get(key) != value]
        problems += [f"{step['step']} left out: {step.get('reason') or step.get('user_notes')}"
                     for step in receipt["steps"] if step.get("status") == "left_out"]
        # the Seamen lane's rule (11/27): the final clean build runs with NFL2K5_BUILD_STRICT=1, so an optional step that
        # fails stops it; its receipt's left_out list (build_steps: optional steps restored and left out) must be empty
        problems += [f"receipt left_out: {row.get('step') if isinstance(row, dict) else row}"
                     for row in receipt.get("left_out") or ()]
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
