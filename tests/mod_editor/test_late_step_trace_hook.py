"""b81 (coordinator 11/29, fix every bug found): late_step_trace.trace() left an audit hook running for the rest of the
process (sys.addaudithook cannot be undone). After any test that traced a late step, every open() in a later test ran
the hook, which builds a pathlib.Path: test_xdvdfs_compact.test_replace_retries_a_briefly_held_windows_file sets
os.name to "nt", so the hook built a WindowsPath and raised NotImplementedError out of that test's read_bytes(). It
failed only in a multi-file run (the #47 lane's broad list) and passed on its own.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.b77 import late_step_trace


def _read(path: Path) -> bytes:
    return path.read_bytes()


class TheAuditHookIsInertAfterTheTrace(unittest.TestCase):
    def test_an_open_after_a_trace_never_runs_the_trace_code(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "data.bin"
            data.write_bytes(b"x")
            late_step_trace.trace(_read, data)                       # installs the hook (as the late-step tests do)
            with mock.patch.object(os, "name", "nt"):                # what the xdvdfs Windows test does
                self.assertEqual(open(data, "rb").read(), b"x")      # raised NotImplementedError ('WindowsPath')

    def test_a_trace_still_records_what_its_function_opens(self):
        root = late_step_trace.ROOT
        target = root / "data" / "nfl2k5_released_discs.json"
        _result, seen = late_step_trace.trace(_read, target)
        self.assertIn("data/nfl2k5_released_discs.json", seen["data"])
        _result, seen = late_step_trace.trace(lambda: None)        # a second trace starts empty
        self.assertEqual(seen["data"], [])

    def test_a_hook_error_never_breaks_the_traced_function(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "data.bin"
            data.write_bytes(b"y")
            with mock.patch.object(late_step_trace, "_relative", side_effect=RuntimeError("hook fault")):
                result, _seen = late_step_trace.trace(_read, data)
            self.assertEqual(result, b"y")


if __name__ == "__main__":
    unittest.main()
