"""Opening a released disc: the whole-image identity hash cannot trip the 15-minute disc-read limit (reviewer 1, 12/10).

mod_build.released_disc_name hashed the whole 6.3 GB image inside the inspection child that studio_inspection times
out after 900 s; on a USB 2.0 drive (7 MB/s) the hash alone reaches that limit. The child now reports the size and
default.xbe candidates only, and the parent hashes after the timed child returns. What is recognised does not change.
Failing first at d916e8a11: the child hashed (no pending candidates), so a throttled hash ran inside the limit.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import mod_build, studio_inspection  # noqa: E402


class ReleaseHashOutsideTheLimit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.disc = Path(self.tmp.name) / "release.xiso.iso"
        self.disc.write_bytes(b"R" * 65536)

    def test_the_child_defers_and_never_hashes_the_image(self):
        sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
        from test_mod_build_performance import synthetic_disc
        disc = Path(self.tmp.name) / "synthetic.iso"
        synthetic_disc(disc)
        release = {"name": "SOFTDRINK 2K28 v0.9", "image_sha256": "0" * 64}
        with mock.patch.object(mod_build, "DEFER_RELEASE_HASH", True), \
                mock.patch.object(mod_build, "released_disc_candidates", return_value=[release]), \
                mock.patch.object(mod_build, "released_disc_name", side_effect=AssertionError("hashed in the child")):
            out = mod_build.inspect(disc)
        self.assertEqual(out["softdrink_release_pending"], ["SOFTDRINK 2K28 v0.9"])
        self.assertEqual((out["softdrink_release"], out["v09_standard_update"]), (None, False))

    def test_a_throttled_hash_after_the_child_is_not_timed_out(self):
        child = {"container": "xiso", "throw": None, "softdrink_release_pending": ["SOFTDRINK 2K28 v0.9"],
                 "modern_injured_reserve": "previous", "backfield_cards": "retail",
                 "k128_settings": {"require_128": True}}

        def child_run(*args, **kwargs):
            self.assertEqual(kwargs["timeout"], studio_inspection.INSPECT_TIMEOUT_SECONDS)
            return subprocess.CompletedProcess(args, 0, json.dumps(child), "")

        def slow_hash(source, executable=None):        # a throttled read: longer than the (shortened) limit
            time.sleep(1.5)
            return "SOFTDRINK 2K28 v0.9"
        with mock.patch.object(studio_inspection, "INSPECT_TIMEOUT_SECONDS", 1), \
                mock.patch.object(studio_inspection.subprocess, "run", side_effect=child_run), \
                mock.patch.object(mod_build, "released_disc_name", side_effect=slow_hash):
            state = studio_inspection.inspect_source(self.disc)
        self.assertEqual(state["softdrink_release"], "SOFTDRINK 2K28 v0.9")
        self.assertTrue(state["v09_standard_update"])
        self.assertNotIn("softdrink_release_pending", state)

    def test_no_candidate_no_hash(self):
        with mock.patch.object(mod_build, "released_disc_name", side_effect=AssertionError("hashed")):
            out = mod_build.finish_release_identity({"container": "xiso", "softdrink_release_pending": []}, self.disc)
        self.assertEqual((out["softdrink_release"], out["v09_standard_update"]), (None, False))

    def test_in_process_inspection_still_names_the_release(self):
        with mock.patch.object(mod_build, "released_disc_name", return_value="SOFTDRINK 2K28 v0.8") as named:
            out = mod_build.finish_release_identity({"container": "xiso"}, self.disc)
        named.assert_called_once()
        self.assertEqual(out["softdrink_release"], "SOFTDRINK 2K28 v0.8")


if __name__ == "__main__":
    unittest.main()
