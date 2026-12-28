"""b81 #43: a 64 MB build fits again under v0.10 code.

New parts are for the 128 MB edition only. Two beta 81 fixed pages at the top of the
scale-out pool, helmet side numbers (#18, 0x152D000) and the classic Seamen's crowd (#33, 0x1532000), were on in the
presets at 64 MB and cost a 64 MB build about 356 KB at NRG Stadium (s37): the v0.9 64 MB recipe no longer fit. They are
now 128 MB only, like modern numbers (review M1) and the gadget plays: a 64 MB plan clears them, the memory model refuses
them, and their steps refuse them in place. A plan that does not fit names a set of options that, turned off together,
makes it fit (computed and checked by the model), and points 64 MB players to the v0.9 64 MB pack (R56).
"""
import json
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import mod_build, modpack_sources  # noqa: E402
from mod_editor.core import nfl2k5_console_memory as cm, nfl2k5_memory_budget as mb  # noqa: E402

PAGES = ("helmet_side_numbers", "classic_crowd")
ONLY_128 = (*PAGES, "guardian_caps_2026",     # b81 helmets: main memory, not a fixed page
            "cpu_passer_rules", "cpu_return_burst", "charged_rush", "line_reach",
            "super_bowl_patches")     # b81: late code owners
CHOICE_128 = ("rookie_caps",)         # b81: 128 MB only as well, and off in every preset
SOURCES = Path(os.environ.get("NFL2K5_B81_STANDARD_SOURCES",
                              "/media/user/Storage/2K5-project/beta81/v10-sources-128")).parent


class OneHundredTwentyEightOnly(unittest.TestCase):
    def test_both_pages_need_128_mb(self):
        rules = cm.requires_128()
        for key in PAGES:
            self.assertIn(key, rules)
            self.assertIn("fixed page", mb.REQUIRES_128[key])

    def test_every_preset_clears_them_at_64_mb_and_the_experimental_keeps_them_at_128(self):
        for name in mod_build.PRESETS:
            plan = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
            with self.subTest(preset=name):
                self.assertEqual([key for key in ONLY_128 + CHOICE_128 if getattr(plan, key)], [])
        full = mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_experimental")
        self.assertEqual([getattr(full, key) for key in ONLY_128], [True] * len(ONLY_128))
        self.assertEqual([getattr(full, key) for key in CHOICE_128], [False])
        self.assertLessEqual(set(CHOICE_128), set(cm.requires_128()))

    def test_the_64_mb_recipe_keeps_the_small_layout(self):
        """A late code owner left on at 64 MB costs about 200 KB, whatever its size."""
        found = mb.owners(mb._turn_off(mb.options(mod_build.apply_preset(
            mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_experimental")), []), 64)
        self.assertEqual([o for o in ("cpu_passer_rules", "carrier_burst", "line_play", "rookie_caps") if o in found], [])

    def test_a_64_mb_plan_that_asks_for_them_is_refused_before_any_disc_work(self):
        base = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_basic")
        for key, words in (("helmet_side_numbers", "Helmet side numbers"), ("classic_crowd", "classic Seamen"),
                           ("guardian_caps_2026", "Guardian Caps"), ("super_bowl_patches", "Super Bowl")):
            with self.subTest(option=key):
                problems = cm.problems(replace(base, **{key: True}), fit=False)
                self.assertEqual(len(problems), 1)
                self.assertIn("cannot include", problems[0])

    def test_the_helmet_sides_step_refuses_in_place_at_64_mb(self):
        plan = mod_build.BuildPlan("s", "t", console_memory=64, helmet_side_numbers=True)
        with self.assertRaises(ValueError) as caught:
            mod_build._apply_helmet_side_numbers(plan, Path("t.iso"), {"steps": [], "result": {}}, lambda *_: None)
        self.assertEqual(str(caught.exception), mod_build.HELMET_SIDES_NEED_128)

    def test_the_crowd_step_refuses_in_place_at_64_mb_rather_than_leaving_it_out(self):
        import inspect
        source = inspect.getsource(mod_build._build)
        refusal = source.index("raise ValueError(CLASSIC_CROWD_NEEDS_128)")
        self.assertLess(refusal, source.index('_optional(receipt, target, progress, "classic_crowd")'))


class TeamBuildingAt64(unittest.TestCase):
    """b81 #45 re-review (REVIEW_45 F1): team building keeps seven resident pages (0x1535000..0x153BFFF), so a 64 MB
    build cannot have it. Before, the model refused a 64 MB plan with it with the wrong advice (turn off the scorebug),
    and a plan trimmed past the model stopped in the step ("a late owner can only be appended to a sealed scale-out
    image")."""

    def test_team_building_needs_128_mb_and_every_preset_clears_it_at_64(self):
        self.assertIn("team_building", cm.requires_128())
        self.assertIn("seven", mb.REQUIRES_128["team_building"])
        for name in mod_build.PRESETS:
            plan = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
            with self.subTest(preset=name):
                self.assertFalse(plan.team_building)

    def test_a_64_mb_plan_with_team_building_is_refused_naming_it_and_nothing_else(self):
        base = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_basic")
        self.assertEqual(cm.problems(base), [])                               # the plan fits without it
        problems = cm.problems(replace(base, team_building=True))
        self.assertEqual(len(problems), 1, problems)                          # the 128 MB rule, not a fit refusal
        self.assertIn("cannot include", problems[0])
        self.assertIn(cm.label("team_building"), problems[0])
        self.assertNotIn("will not fit", problems[0])
        self.assertNotIn(cm.label("scorebug"), problems[0])
        self.assertEqual(mod_build.validate_plan(replace(base, team_building=True)), problems)

    def test_the_team_building_step_refuses_in_place_at_64_mb(self):
        plan = mod_build.BuildPlan("s", "t", console_memory=64, team_building=True)
        with self.assertRaises(ValueError) as caught:
            mod_build._apply_team_building(plan, Path("t.iso"), {"steps": [], "result": {}}, lambda *_: None)
        self.assertEqual(str(caught.exception), mod_build.TEAM_BUILDING_NEEDS_128)


class RefusalAdvice(unittest.TestCase):
    """The memory model itself (no game files): an over-budget 64 MB plan names a checked, minimal set."""

    @classmethod
    def setUpClass(cls):
        base = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_basic")
        cls.plan = cm.without_forced(replace(base, scorebug=True, hair_styles=True, modern_lambeau=True, my_career=True))
        cls.prediction = mb.predict(cls.plan, 64)

    def test_the_named_set_turned_off_together_fits_and_each_member_is_needed(self):
        self.assertFalse(self.prediction["fits"])
        found = self.prediction["fitting_set"]
        self.assertTrue(found)
        off = lambda groups: replace(self.plan, **{f: mb.off_value(f) for g in groups for f in g})  # noqa: E731
        self.assertTrue(mb.predict(off(found), 64)["fits"])
        for group in found:
            with self.subTest(dropped=group[0]):
                self.assertFalse(mb.predict(off([g for g in found if g is not group]), 64)["fits"])

    def test_the_refusal_names_that_set_and_the_64_mb_pack(self):
        text = cm.refusal(cm.predict(self.plan))
        self.assertIn("together makes it fit (the memory model checked this set)", text)
        for group in self.prediction["fitting_set"]:
            self.assertIn(cm.label(group[0]), text)
        self.assertNotIn("for example", text)
        self.assertTrue(text.endswith(cm.POINTER_64), text)
        self.assertIn("github.com/cruuz/softdrink-2k28/releases", cm.POINTER_64)

    def test_a_preset_that_does_not_fit_is_sent_to_the_button_that_makes_it_fit(self):
        # it said "no set of the options left on makes it fit" while the page's own button makes these two fit
        for name in ("softdrink_advanced", "softdrink_experimental"):
            with self.subTest(preset=name):
                plan = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
                self.assertEqual(cm.forced_off(plan), [])
                text = cm.refusal(cm.predict(plan))
                self.assertIn(cm.RECOMMENDED_BUTTON, text)
                self.assertNotIn("no set of", text)
                self.assertTrue(mb.predict(replace(plan, **cm.recommended_profile(plan)), 64)["fits"])

    def test_a_plan_that_fits_has_no_set_to_name(self):
        fitting = mb.predict(mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_basic"), 64)
        self.assertTrue(fitting["fits"])
        self.assertEqual(fitting["fitting_set"], [])


class FrontOfficeDelegationIs128Only(unittest.TestCase):
    """merge round 3 (12/7): stream-franchise I18's owner forced the 64 MB build onto the scale-out layout
    (+200,704 resident bytes; the v0.9/v0.10 64 MB recipes went 169,024 B over at NRG Stadium). Every preset clears it at
    64 MB and the memory model refuses it there."""

    def test_every_preset_clears_it_at_64_mb_and_the_model_refuses_it(self):
        base = mod_build.BuildPlan("retail.iso", "built.iso", console_memory=64)
        for name in mod_build.PRESETS:
            with self.subTest(preset=name):
                self.assertFalse(mod_build.apply_preset(base, name).front_office_delegation)
        self.assertIn("front_office_delegation", mb.REQUIRES_128)
        self.assertTrue(any("Front Office" in problem for problem in
                            mod_build.validate_plan(replace(mod_build.apply_preset(base, "softdrink_basic"),
                                                            front_office_delegation=True))))


@unittest.skipUnless((SOURCES / "v09-sources-64" / "SOFTDRINK-build-recipe.json").is_file(),
                     "private release sources absent: NFL2K5_B81_STANDARD_SOURCES")
class SixtyFourMegabyteRecipes(unittest.TestCase):
    def test_the_v09_and_v010_64_mb_recipes_validate_under_this_code(self):
        for folder in ("v09-sources-64", "v10-sources-64"):
            path = SOURCES / folder / "SOFTDRINK-build-recipe.json"
            if not path.is_file():
                continue
            with self.subTest(recipe=folder):
                plan = modpack_sources.build_plan(json.loads(path.read_text(encoding="utf-8")))
                self.assertEqual(plan.console_memory, 64)
                self.assertEqual([key for key in ONLY_128 if getattr(plan, key)], [])
                self.assertEqual(mod_build.validate_plan(plan), [])


if __name__ == "__main__":
    unittest.main()
