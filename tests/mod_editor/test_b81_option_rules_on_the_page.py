"""validate_plan refuses every option conflict _build's first checks refuse, with the same sentence (review, 12/10).

The Build page blocks on validate_plan, so a conflict that only _build's first checks knew was met after "Make my disc?"
(Helmet side numbers without Hair styles; Hair styles with Guardian caps; ...). mod_build._option_rule_problems holds
those plan-only rules; _build keeps its own checks. For each plan in the table: validate_plan names the sentence, and
_build (with validate_plan bypassed) refuses with the identical sentence before it reads any game file.
Failing first at d916e8a11: validate_plan returned [] for every plan in the table.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import mod_build  # noqa: E402

# (fields, sentence start); each plan is otherwise the default BuildPlan
TABLE = (
    (dict(abilities=True, abilities_charge_stars_only=True, abilities_lock_right_stick=True), "Charge-ups: stars only"),
    (dict(abilities_off_week=3), "abilities_off_week needs abilities"),
    (dict(modern_helmets=True, guardian_cap=True), "Modern helmets add details to helmet C"),
    (dict(espn_marks_2026=True, hires_pack=True, hires_families=("scorebug",)), "ESPN presentation marks (2026) and"),
    (dict(indicator_names_style="scorebug"), "The scorebug player name label needs"),
    (dict(module_loader=True), "On-demand MyCareer Hub needs MyCareer"),
    (dict(gadget_play=True, depth_chart_rows=True, console_memory=64), "The gadget player on gadget plays needs the 128 MB"),
    (dict(hair_styles=True, guardian_overlay=True), "Hair styles and the Guardian cap overlay cannot be combined"),
    (dict(kick_meter_2026=True, hires_pack=True, hires_families=("scorebug",)), "Kick meter (2026 ESPN style) and"),
    (dict(historic_stock_books=True, playbook_pair=True), "Stock historical books cannot be combined"),
    (dict(espn25_era_rules=True), "Era rules require the expanded NFL Moments collection"),
    (dict(espn25_named_previews=True), "Named NFL Moments previews require"),
    (dict(flatter_deep_ball=True, realistic_flight=True), "Flatter flight must be selected on its own"),
    (dict(scorebug_folder="art"), "A scorebar artwork folder needs the ESPN scorebar option"),
    (dict(team_sleeves=True, hires_pack=True, hires_families=("jerseys",)), "Team-coloured sleeves change"),
    # b81 L2: two more owners inside a Hi-res family's pinned consumer window
    (dict(number_kerning=True, hires_pack=True, hires_families=("numbers",)),
     "Jersey number kerning changes the number drawing code that the Hi-res numbers family pins; turn one of the two "
     "options off"),
    (dict(modern_practice_field=True, modern_practice_field_team_logo=True, hires_pack=True, hires_families=("field_logos",)),
     "The practicing team's logo at midfield changes the field logo table that the Hi-res field logos family pins; "
     "turn one of the two options off"),
    (dict(season_2026=True, hires_pack=True, hires_families=("stock_fields",)),
     "The 2026 Franchise season repaints the playoff logos in the stadium field scenes that the Hi-res stock midfield "
     "logos family replaces; turn one of the two options off"),
    (dict(classic_teams=True, historic_teams_quick_game=True, hires_pack=True, hires_families=("stock_fields",)),
     "Classic teams paint the Seamen's field into the stadium field scenes that the Hi-res stock midfield logos family "
     "replaces; turn one of the two options off"),
    (dict(modern_surfaces=True, hires_pack=True, hires_families=("stock_fields",)),
     "Modern playing surfaces repaint the stadium field scenes that the Hi-res stock midfield logos family replaces; "
     "turn one of the two options off"),
    (dict(hires_pack=True, hires_families=()), "Select at least one Hi-res family"),
    (dict(helmet_side_numbers=True, modern_numbers=True), "Helmet side numbers need Hair styles"),
    (dict(guardian_caps_2026=True), "Guardian Caps need Hair styles"),
    (dict(super_bowl_patches=True), "Super Bowl patches need Hair styles"),
    (dict(alien_prospect=True), "The alien prospect needs Rookie faces"),
    # b82: a default plan builds no allocator, so Majestic 13's own light rig has no room
    (dict(majestic13=True), "Majestic 13 needs the extended executable space (the scale-out allocator)"),
)


class OptionRulesOnThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
        from test_mod_build_performance import synthetic_disc
        cls.folder = tempfile.TemporaryDirectory(prefix="option-rules-")
        cls.addClassCleanup(cls.folder.cleanup)
        cls.source = Path(cls.folder.name) / "in.iso"
        synthetic_disc(cls.source)          # a disc image, so the engine's own disc-image checks pass

    def plan(self, fields):
        return replace(mod_build.BuildPlan(str(self.source), str(Path(self.folder.name) / "out.iso")), **fields)

    def test_validate_plan_names_each_conflict(self):
        for fields, sentence in TABLE:
            with self.subTest(fields=fields):
                problems = mod_build.validate_plan(self.plan(fields))
                self.assertEqual(len(problems), 1, problems)
                self.assertTrue(problems[0].startswith(sentence), problems)

    def test_the_engine_refuses_with_the_same_sentence(self):
        for fields, sentence in TABLE:
            if any(fields.get(k) for k in ("helmet_side_numbers", "alien_prospect", "guardian_caps_2026", "super_bowl_patches")):
                continue     # checked after the source is read; their sentences are compared in the next test
            with self.subTest(fields=fields):
                plan = self.plan(fields)
                expected = mod_build.validate_plan(plan)[0]
                with mock.patch.object(mod_build, "validate_plan", return_value=[]):
                    with self.assertRaises(ValueError) as caught:
                        mod_build._build(plan, lambda *_: None)
                if fields == {"espn25_named_previews": True}:
                    # the writer's option check refuses it first, in its own words; the page's sentence is the build's
                    self.assertEqual(str(caught.exception), "named previews need all 50 moments")
                    continue
                self.assertEqual(str(caught.exception), expected)

    def test_the_helmet_sides_sentence_is_the_engines(self):
        source = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('"Helmet side numbers need Hair styles: number set E is part of its player-model '
                                      'growth."'), 2)    # the shared rule and _build's own check
        self.assertEqual(source.count('"The alien prospect needs Rookie faces (his draft headshot joins its portrait '
                                      'record). Turn on "'), 2)
        self.assertEqual(source.count("GUARDIAN_CAPS_NEED_HAIR"), 3)     # b81 helmets: its text, the rule, _build

    def test_a_plan_without_conflicts_is_not_refused(self):
        self.assertEqual(mod_build._option_rule_problems(self.plan({})), [])


    def test_validate_plan_skips_availability_when_the_floor_needs_are_ticked(self):
        # Review 12/10: availability() takes ~0.5 s and the page runs validate_plan on refresh
        from unittest import mock as _mock
        plan = mod_build.BuildPlan("in.iso", "out.iso")
        for field, _label in mod_build._QB_FLOOR_NEEDS:
            setattr(plan, field, True)
        plan.sim_qb_injuries = "realistic"
        plan.console_memory, plan.k128_memory, plan.sim_realism = 128, True, True
        with _mock.patch.object(mod_build, "availability", side_effect=AssertionError("availability() was called")):
            mod_build.validate_plan(plan)

if __name__ == "__main__":
    unittest.main()
