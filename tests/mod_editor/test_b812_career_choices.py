"""The two switches of hotfix 81.2 for MyCareer (build_choices): CAREER_CAMERA and CAREER_WEATHER, in all four combinations.

Each combination runs in its own process, because the modules read their switch when they are loaded. What v0.10.1 wrote into
the retail program is pinned here: it was made with the released commit 5bcfd967c.
"""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.nfl2k5_my_career_fixture import XBE

ROOT = Path(__file__).resolve().parents[2]
#: the retail program with v0.10.1's MyCareer and Career Home, and with v0.10.1's coach record fix
RELEASED_CAREER = "3981917af5f3fba2f22b5abcefbd39daf6c192be07d37c69cecb136cbc7ef57e"
RELEASED_RECORDS = "d7d92929e258ccdb53528769a20dfda4364a4894587821c9e5807a84b7ff9c9c"
#: the executables of released discs (private): NFL2K5_RELEASED_XBES = paths, separated like PATH
RELEASED = [p for p in os.environ.get("NFL2K5_RELEASED_XBES", "").split(os.pathsep) if p and Path(p).is_file()]
RUN = """
import hashlib, json, sys
sys.path.insert(0, {root!r})
from mod_editor.core import build_choices
build_choices.CAREER_CAMERA, build_choices.CAREER_WEATHER = {camera}, {weather}
from mod_editor.core import nfl2k5_coach_career_fix as records, nfl2k5_my_career_home as home, nfl2k5_my_career_mode as mode
def digest(b): return hashlib.sha256(b).hexdigest()
def states(b): return [mode.status(b), home.status(b), records.status(b)]
retail = open({xbe!r}, "rb").read()
career = home.apply(mode.apply(retail)[0])[0]
both, other = records.apply(career)[0], records.apply(retail)[0]
out = dict(career=digest(career), records=digest(other), both=digest(both), states=states(both), revision=records.REVISION,
           other_order=digest(home.apply(mode.apply(other)[0])[0]), words=[records.BUILD_CAPTION, records.HELP_TEXT], released=[])
for path in {released!r}:
    before = open(path, "rb").read(); after = before
    if mode.status(before) != "retail": after = mode.apply(after)[0]
    after = records.apply(after)[0]
    out["released"].append([states(before), states(after), before == after])
print(json.dumps(out))
"""


@unittest.skipUnless(XBE.is_file(), "retail extraction required")
class CareerChoicesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = {}
        for camera in (True, False):
            for weather in (True, False):
                code = RUN.format(root=str(ROOT), xbe=str(XBE), camera=camera, weather=weather, released=RELEASED)
                run = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, cwd=ROOT)
                if run.returncode:
                    raise AssertionError(run.stderr[-2000:])
                cls.made[camera, weather] = json.loads(run.stdout.splitlines()[-1])

    def test_every_combination_is_complete_in_either_order(self):
        for made in self.made.values():
            self.assertEqual(made["states"], ["applied"] * 3)
            self.assertEqual(made["both"], made["other_order"])
        self.assertEqual(len({made["both"] for made in self.made.values()}), 4)

    def test_off_is_what_v0_10_1_wrote(self):
        for (camera, weather), made in self.made.items():
            with self.subTest(camera=camera, weather=weather):
                (self.assertNotEqual if camera else self.assertEqual)(made["career"], RELEASED_CAREER)
                (self.assertNotEqual if weather else self.assertEqual)(made["records"], RELEASED_RECORDS)
                self.assertEqual(made["revision"], 4 if weather else 3)

    def test_the_words_follow_the_weather(self):
        for (_camera, weather), made in self.made.items():
            for text in made["words"]:
                (self.assertIn if weather else self.assertNotIn)("weather", text)

    @unittest.skipUnless(RELEASED, "released executables not given (NFL2K5_RELEASED_XBES)")
    def test_a_released_program_reads_as_done_or_is_updated_in_place(self):
        for (camera, weather), made in self.made.items():
            for (before, after, same) in made["released"]:
                with self.subTest(camera=camera, weather=weather, before=before):
                    full = before[0] != "retail"                          # the 64 MB version has no MyCareer
                    career = "retail" if not full else "previous" if camera else "applied"
                    self.assertEqual(before, [career, career, "previous" if weather else "applied"])
                    self.assertEqual(after, ["applied" if full else "retail"] * 2 + ["applied"])
                    self.assertEqual(same, not weather and not (camera and full))


if __name__ == "__main__":
    unittest.main()
