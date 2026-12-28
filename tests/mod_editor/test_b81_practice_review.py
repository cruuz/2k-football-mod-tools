"""The four findings of the independent review of the practice work (12/22/2026), each with the case that failed before."""
import unittest
from dataclasses import replace
from unittest import mock

from mod_editor.core import (mod_build, nfl2k5_audible_legend as legend, nfl2k5_my_career_mode as career,
                             nfl2k5_practice_hall as hall, nfl2k5_practice_places as places,
                             nfl2k5_protection_calls as protection, nfl2k5_two_minute_drill as drill)


class PracticeReview(unittest.TestCase):
    def test_no_patched_byte_lies_inside_the_guards_of_the_calls_and_the_legend(self):
        labels = drill.code_for(0x1564740, 0x1565000)[1]
        sites = [(name, at, len(old)) for name, at, old, _new in drill._sites(labels)]
        for module in (protection, legend, career):
            for row in module.GUARDS:
                va, size = row[0], row[1]
                for name, at, length in sites:
                    self.assertFalse(at < va + size and va < at + length, (module.__name__, name, hex(va)))

    def test_the_drill_brings_the_injury_patch_with_the_coachs_desk_practice(self):
        for drill_on, desk, memory, wanted in ((True, True, 128, True), (False, True, 128, False), (True, False, 128, False),
                                               (True, True, 64, False)):
            plan = mod_build.BuildPlan("a", "b", two_minute_drill=drill_on, franchise_practice=desk, console_memory=memory)
            self.assertIs(mod_build._drill_with_injuries(plan).practice_injuries, wanted, (drill_on, desk, memory))

    def test_a_plan_that_cannot_carry_them_says_so(self):
        for field in ("practice_places", "two_minute_drill"):
            plan = mod_build.BuildPlan("a", "b", **{field: True, "console_memory": 128})
            self.assertIn(mod_build.PRACTICE_NEEDS_SCALEOUT, mod_build._option_rule_problems(plan), field)
            plan = replace(plan, camera=True)
            self.assertNotIn(mod_build.PRACTICE_NEEDS_SCALEOUT, mod_build._option_rule_problems(plan), field)

    def test_the_steps_never_leave_something_out_without_a_word(self):
        said, receipt = [], {"steps": [], "result": {}}
        plan = mod_build.BuildPlan("a", "b", franchise_practice=True, console_memory=128)
        with mock.patch.object(mod_build, "_xbe_bytes", return_value=b""), \
                mock.patch.object(mod_build, "space_is_scaleout", return_value=False):
            mod_build._apply_practice_club_lock(plan, "disc", receipt, lambda *a: said.append(a[0]))
        self.assertIn("left out", receipt["result"]["practice_club_lock"]); self.assertIn("left out", said[0])

    def test_the_halls_files_with_outdoor_code_are_not_the_hall(self):
        files = {hall.HALL_FILE: b"x", hall.FILLER_FILE: hall.FILLER}
        scenes = mock.Mock(); scenes.bundle_scenes.return_value = ["field", "stadium"]
        with mock.patch.object(places, "status", return_value="applied"), mock.patch.object(hall, "_files", return_value=files), \
                mock.patch.object(hall.pf.sm, "_ml", return_value=scenes):
            for has, wanted in ((True, "applied"), (False, "foreign")):
                with mock.patch.object(places, "_recognize", return_value=("applied", (0, 0), has)):
                    self.assertEqual(hall.image_status("disc", b"xbe"), wanted)


if __name__ == "__main__":
    unittest.main()
