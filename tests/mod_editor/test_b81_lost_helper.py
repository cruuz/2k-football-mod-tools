"""Beta 81: a helper process that ends by itself costs time, never a step of the build.

On a computer with little memory, or under a security program, one helper process can be ended from outside. The field
colour, the stadium models, the 2026 venue art, the playing surfaces and the uniform folds then stopped with "A process
in the process pool was terminated abruptly", and the disc came out without them (or, for a step that cannot be left
out, not at all). The build now finishes the remaining work itself, with the same bytes.
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import (nfl2k5_modern_color as colour, nfl2k5_modern_metlife as metlife,  # noqa: E402
                             nfl2k5_modern_surfaces as surfaces, nfl2k5_modern_venues_2026 as venues,
                             nfl2k5_relief_2026 as relief)

BUILD = os.getpid()


def lost(job):
    """The job's result; every helper process that takes one ends without a word."""
    if os.getpid() != BUILD:
        os._exit(9)
    return job


@unittest.skipIf(sys.platform in ("win32", "darwin"), "helpers start fresh there and would count as the build")
class LostHelper(unittest.TestCase):
    jobs = [(f"s{number:02}.iff", number, b"art") for number in range(7)]

    def test_the_stadium_models_and_the_folds_finish(self):
        said = []
        self.assertEqual(metlife.run_jobs(lost, self.jobs, workers=3, progress=lambda *line: said.append(line)), self.jobs)
        self.assertEqual(said[-1][1:], (7, 7))
        self.assertEqual(list(relief._pool_map(lost, self.jobs, 3)), self.jobs)

    def test_the_venue_art_finishes(self):
        with patch.object(venues, "_compile_job", lost), patch.dict(os.environ, NFL2K5_DISABLE_COMPILE_CACHE="1"):
            done = list(venues._stream(iter(self.jobs), 3))
        self.assertEqual(sorted(done), self.jobs)

    def test_the_project_compiler_says_what_to_do(self):
        from mod_editor.gui.ux_text import fix_hint
        self.assertIn("Close other programs, then build again", fix_hint(
            "A process in the process pool was terminated abruptly while the future was running or pending."))

    def test_no_step_of_the_build_opens_a_pool_without_this(self):
        for module in (colour, surfaces, relief, metlife):
            self.assertNotIn("ProcessPoolExecutor", Path(module.__file__).read_text(encoding="utf-8"), module.__name__)


if __name__ == "__main__":
    unittest.main()
