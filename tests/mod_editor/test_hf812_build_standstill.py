"""Hotfix 81.2: a build on Linux with Python 3.13 stood still without a message.

NumPy 2.3.5 carries OpenBLAS 0.3.30. After a fork (a pool of helper processes) its next call with more than one thread takes
``server_lock`` in exec_blas_async and takes it again in blas_thread_init: the thread waits for itself, forever. The Studio
runs that library with one thread, which never comes near the lock. Each case runs in its own process.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]

SOLVE = '''
import numpy as np
def solve():
    m = np.random.default_rng(1).random((600, 64))
    return np.linalg.solve(m.T @ m + np.eye(64) * .1, m.T)
'''


class NoStandstill(unittest.TestCase):
    def run_code(self, code, threads="8", timeout=90):
        env = dict(os.environ, PYTHONPATH=str(ROOT), QT_QPA_PLATFORM="offscreen")
        # as on a player's computer: nothing set, or a number of his own. The test runners set 1, which hid this.
        for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            env.pop(name, None)
        if threads:
            env["OPENBLAS_NUM_THREADS"] = threads
        process = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        try:
            out, err = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            self.fail("the process stood still")
        self.assertEqual(process.returncode, 0, err[-2000:])
        return out.split()

    def test_the_studio_sets_one_thread_before_numpy(self):
        for threads in ("", "8"):
            with self.subTest(threads or "not set"):
                out = self.run_code("import os, mod_editor\nprint(os.environ['OPENBLAS_NUM_THREADS'])", threads)
                self.assertEqual(out, ["1"])

    def test_it_is_the_first_thing_the_package_loads(self):
        lines = (ROOT / "mod_editor" / "__init__.py").read_text(encoding="utf-8").splitlines()
        self.assertIn("import math_threads", next(line for line in lines if line.startswith(("import ", "from "))))
        words = (ROOT / "mod_editor" / "math_threads.py").read_text(encoding="utf-8").splitlines()
        self.assertEqual([line for line in words if line.startswith(("import ", "from "))], ["import os as _os"])

    def test_processes_the_studio_starts_inherit_it(self):
        out = self.run_code("import mod_editor, subprocess, sys\n"
                            "subprocess.run([sys.executable, '-c', 'import os; print(os.environ[\"OPENBLAS_NUM_THREADS\"])'], check=True)")
        self.assertEqual(out, ["1"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc")
    def test_numpy_starts_no_threads_of_its_own(self):
        out = self.run_code("import mod_editor, os\n" + SOLVE + "solve()\nprint(len(os.listdir('/proc/self/task')))")
        self.assertEqual(out, ["1"])

    def test_a_solve_after_starting_a_program_ends(self):
        out = self.run_code("import mod_editor, subprocess, sys\n" + SOLVE
                            + "solve()\nsubprocess.run([sys.executable, '-c', ''], check=True)\nsolve()\nprint('done')")
        self.assertEqual(out, ["done"])

    # Not on macOS: Apple's own matrix library, which NumPy uses there, does not allow a sum in a forked child. The Studio never
    # does that on a Mac: its helpers start as new processes.
    @unittest.skipUnless(sys.platform.startswith("linux"), "only Linux makes its helpers by fork")
    def test_a_solve_after_a_pool_of_helpers_ends(self):
        """Fails only where the library has the fault (NumPy 2.3.5), on a computer with more than one processor."""
        out = self.run_code("import mod_editor, os\n" + SOLVE + '''
solve()
child = os.fork()
if child == 0:
    solve()
    os._exit(0)
print(os.waitpid(child, 0)[1])
solve()
print("done")
''')
        self.assertEqual(out, ["0", "done"])


if __name__ == "__main__":
    unittest.main()
