"""Majestic 13 needs the scale-out executable space for its own light rig: a plan without it is refused (beta 81).

Coordinator ruling (HANDOFF_B82 section 12, 12/11): Majestic 13's light rig (nfl2k5_majestic13_rig) is a late allocator
owner appended to the scale-out sections, and it never turns the allocator on by itself. A plan whose executable has
no scale-out would have built the venue lit by the old open-roof light (the step logged it and went on). Ruling: do
not ship a silently mis-lit stadium and do not force the allocator behind the user's back (up to 212,992 bytes
resident, and SportsCenter news with the 2026 season at 128 MB); make it a visible requirement on the Build page, the
same route as the other option rules (mod_build._option_rule_problems / validate_plan, and _build's first checks with
the identical sentence), and the step itself refuses with that sentence if an executable still arrives without it.

Measured 12/12 (executable-only Studio builds from the retail default.xbe on the rebased branch, team sleeves off as
they need a disc image): the Basic preset at 128 MB AND at 64 MB builds the scale-out sections .AS0003-.AS0005, so
Basic + Majestic 13 gets its rig and is NOT refused; a default BuildPlan stays retail (no allocator at all); one option
alone on a default plan: contract_college_guard, intro_autoskip, injured_reserve_guard at 128 MB, camera, qb_accuracy
all build the scale-out; injured_reserve_guard at 64 MB leaves the executable retail. The first executable pass keeps
the legacy layout for coverage_slider, all_stadiums, scramble_tuning, abilities and zone_drop_cap alone.
The fixture class repeats the cheap ones against the real allocator (NFL2K5_RETAIL_XBE).

Failing first at the rebased light-rig commit (4d8a1a509, 366f8e02d once its rig pin was restored): no rule, so
validate_plan returns [] for a default plan with Majestic 13 ticked, and the step has no refusal.
"""
from __future__ import annotations

import dataclasses
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import mod_build  # noqa: E402

BUILD_SOURCE = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
START = "Majestic 13 needs the extended executable space"


def plain(**fields):
    return dataclasses.replace(mod_build.BuildPlan("in.iso", "out.iso"), **fields)


def preset(name, **fields):
    return dataclasses.replace(mod_build.apply_preset(mod_build.BuildPlan("in.iso", "out.iso", **fields), name),
                               majestic13=True)


class TheRule(unittest.TestCase):
    def sentence(self):
        return getattr(mod_build, "MAJESTIC13_NEEDS_SCALEOUT", None)

    def test_the_sentence_says_what_the_stadium_needs_and_what_it_costs(self):
        sentence = self.sentence()
        self.assertIsNotNone(sentence, "mod_build.MAJESTIC13_NEEDS_SCALEOUT is missing")
        self.assertTrue(sentence.startswith(START), sentence)
        for words in ("scale-out", "light", "212,992 bytes", "SportsCenter news", "turn Majestic 13 off"):
            self.assertIn(words, sentence)

    def test_a_plan_without_the_scale_out_is_refused_with_the_sentence(self):
        for fields in (dict(), dict(console_memory=64), dict(injured_reserve_guard=True, console_memory=64),
                       dict(coverage_slider=True), dict(all_stadiums=True, scramble_tuning=True)):
            with self.subTest(fields=fields):
                self.assertEqual(mod_build._option_rule_problems(plain(majestic13=True, **fields)), [self.sentence()])

    def test_every_preset_builds_the_space_so_majestic_13_is_not_refused_there(self):
        # measured: Basic at 128 MB and at 64 MB has the scale-out (it is not the plan the 12/11 note assumed)
        for name in mod_build.PRESETS:
            for memory in (128, 64):
                with self.subTest(preset=name, memory=memory):
                    plan = preset(name, console_memory=memory)
                    self.assertTrue(plan.majestic13)
                    self.assertNotIn(self.sentence(), mod_build._option_rule_problems(plan))

    def test_an_option_that_builds_the_space_meets_the_requirement(self):
        for fields in (dict(contract_college_guard=True), dict(intro_autoskip=True),
                       dict(injured_reserve_guard=True, console_memory=128), dict(camera=True),
                       dict(sim_realism=True), dict(cpu_scrambles="modern")):
            with self.subTest(fields=fields):
                self.assertEqual(mod_build._option_rule_problems(plain(majestic13=True, **fields)), [])

    def test_majestic_13_off_is_never_refused_and_a_malformed_value_is_left_to_the_type_check(self):
        self.assertEqual(mod_build._option_rule_problems(plain()), [])
        self.assertEqual(mod_build._option_rule_problems(plain(majestic13=1)), [])

    def test_a_recipe_from_a_preset_is_not_refused(self):
        from mod_editor.core import modpack_sources
        for name in mod_build.PRESETS:
            with self.subTest(preset=name):
                plan = modpack_sources.build_plan({"preset": name, "overrides": {"majestic13": True}})
                self.assertTrue(plan.majestic13)
                self.assertNotIn(self.sentence(), mod_build._option_rule_problems(plan))


    def test_the_scale_out_fields_are_the_memory_models_plus_the_two_measured_options(self):
        from mod_editor.core import nfl2k5_memory_budget as budget
        spills = {"roster_draft_pick_ownership", "roster_hback_roles"}      # read from the roster document there
        self.assertEqual(set(mod_build.MAJESTIC13_SCALEOUT_FIELDS),
                         set(budget.SCALEOUT_FIELDS) - spills | {"contract_college_guard", "intro_autoskip"})

    def test_the_rule_works_without_the_memory_model(self):
        from unittest import mock
        with mock.patch.dict(sys.modules, {"mod_editor.core.nfl2k5_memory_budget": None}):
            self.assertEqual(mod_build._option_rule_problems(plain(majestic13=True)), [self.sentence()])
            self.assertEqual(mod_build._option_rule_problems(plain(majestic13=True, camera=True)), [])


class TheEngine(unittest.TestCase):
    def test_the_first_checks_and_the_step_refuse_with_the_same_sentence(self):
        self.assertEqual(BUILD_SOURCE.count("raise ValueError(MAJESTIC13_NEEDS_SCALEOUT)"), 2)
        first = BUILD_SOURCE.index("raise ValueError(MAJESTIC13_NEEDS_SCALEOUT)")
        self.assertLess(first, BUILD_SOURCE.index('_optional(receipt, target, progress, "majestic13")'))
        self.assertIn("out.append(MAJESTIC13_NEEDS_SCALEOUT)", BUILD_SOURCE)

    def test_the_step_refuses_before_it_writes_anything(self):
        # inside the optional step (a normal build leaves the venue out with the sentence as its note, a strict build
        # stops), and before apply_to_image: no bundle, row or picture is written without the rig
        step = BUILD_SOURCE.index('_optional(receipt, target, progress, "majestic13")')
        refusal = BUILD_SOURCE.index("raise ValueError(MAJESTIC13_NEEDS_SCALEOUT)", step)
        self.assertLess(refusal, BUILD_SOURCE.index("majestic.apply_to_image(target", step))
        self.assertIn("can_install(", BUILD_SOURCE[step:refusal])

    def test_the_engine_refuses_a_plan_without_the_space_before_it_reads_the_source(self):
        from nfl2k5_throw_tuning_test import _build_synthetic_xbe
        with tempfile.TemporaryDirectory(prefix="majestic13-requirement-") as raw:
            root = Path(raw)
            xbe = root / "default.xbe"
            xbe.write_bytes(_build_synthetic_xbe())
            with self.assertRaises(ValueError) as caught:
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out.xbe"), majestic13=True))
            self.assertIn(START, str(caught.exception))
            self.assertFalse((root / "out.xbe").exists())


@unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE") and Path(os.environ.get("NFL2K5_RETAIL_XBE", "")).is_file(),
                     "needs the retail default.xbe (NFL2K5_RETAIL_XBE)")
class TheRuleAgreesWithTheAllocator(unittest.TestCase):
    """Executable-only builds from retail (no disc, a few seconds each): what the rule says equals whether the built
    executable could take the rig (nfl2k5_majestic13_rig.can_install)."""

    def build(self, root, **fields):
        from mod_editor.core import nfl2k5_majestic13_rig as rig
        target = root / "default.xbe"
        if target.exists():
            target.unlink()
        plan = dataclasses.replace(mod_build.BuildPlan(os.environ["NFL2K5_RETAIL_XBE"], str(target), overwrite=True),
                                   **fields)
        mod_build.build(plan, lambda *a, **k: None)
        return rig.can_install(target.read_bytes())

    def test_cheap_plans(self):
        cases = (dict(), dict(contract_college_guard=True), dict(intro_autoskip=True),
                 dict(injured_reserve_guard=True, console_memory=128), dict(injured_reserve_guard=True, console_memory=64))
        with tempfile.TemporaryDirectory(prefix="majestic13-allocator-") as raw:
            for fields in cases:
                with self.subTest(fields=fields):
                    has_space = self.build(Path(raw), **fields)
                    refused = mod_build._option_rule_problems(plain(majestic13=True, **fields)) != []
                    self.assertEqual(refused, not has_space)


if __name__ == "__main__":
    unittest.main()
