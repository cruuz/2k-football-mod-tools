"""ordered_map's pool workers get the shared initializer arguments from a private temporary file, not the start pipe.

On Windows each worker is started by writing the pickled process object (initializer and its arguments included,
12.7 MB for the play-scoring executable) into a pipe whose read end the parent itself keeps open; a worker that
died before reading it left the parent blocked in that write for ever, with the pool not broken and no fallback.
Now only the file's name travels there; the file is removed when the map ends however it ends.
"""

from __future__ import annotations

import hashlib
import os
import pickle
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_late_steps as late  # noqa: E402

BIG = bytes(range(256)) * (13 * 1024 * 1024 // 256)          # 13 MB, like the executable play scoring shares
_SHARED = []


def keep(data, tag):                                           # top level: the pool pickles it
    _SHARED[:] = [hashlib.sha256(data).hexdigest(), len(data), tag]


def describe(task):
    if task == "boom":
        raise ValueError("boom")
    return (task, *_SHARED)


EXPECTED = (hashlib.sha256(BIG).hexdigest(), len(BIG), "tag")


class _Recording:
    """Wrap the real executor and keep what ordered_map hands it."""

    seen: list = []

    def __init__(self, *args, **kwargs):
        from concurrent.futures.process import ProcessPoolExecutor as Real
        _Recording.seen.append(kwargs)
        self._pool = Real(*args, **kwargs)

    def submit(self, *args, **kwargs):
        return self._pool.submit(*args, **kwargs)

    def shutdown(self, *args, **kwargs):
        return self._pool.shutdown(*args, **kwargs)


class InitargsFile(unittest.TestCase):
    def setUp(self):
        self.files = []
        real = getattr(late, "_initargs_file", None)
        if real is None:                                        # the unfixed module: nothing to record
            return

        def record(initargs):
            path = real(initargs)
            self.files.append(path)
            return path
        patcher = patch.object(late, "_initargs_file", side_effect=record)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_gone(self):
        self.assertTrue(self.files and all(path is not None for path in self.files), self.files)
        for path in self.files:
            self.assertFalse(os.path.exists(path), path)

    def test_the_process_object_stays_tiny_with_a_13_mb_argument(self):
        _Recording.seen = []
        with patch("concurrent.futures.ProcessPoolExecutor", _Recording):
            got = list(late.ordered_map(describe, [1, 2, 3, 4], 2, initializer=keep, initargs=(BIG, "tag")))
        self.assertEqual(got, [(t, *EXPECTED) for t in (1, 2, 3, 4)])
        (given,) = _Recording.seen
        # What a spawned worker's process object carries besides the two queues: the initializer and its arguments.
        self.assertLess(len(pickle.dumps((given["initializer"], given["initargs"]))), 2048)
        self.assertIs(given["initializer"], late._initialize_from_file)
        self.assert_gone()

    def test_results_equal_the_serial_path(self):
        serial = list(late.ordered_map(describe, list(range(6)), 1, initializer=keep, initargs=(BIG, "tag")))
        pooled = list(late.ordered_map(describe, list(range(6)), 3, initializer=keep, initargs=(BIG, "tag")))
        costed = list(late.ordered_map(describe, list(range(6)), 3, initializer=keep, initargs=(BIG, "tag"),
                                       cost=lambda t: t % 3))
        self.assertEqual(serial, [(t, *EXPECTED) for t in range(6)])
        self.assertEqual(pooled, serial)
        self.assertEqual(costed, serial)
        self.assert_gone()

    def test_the_file_is_gone_after_a_task_exception(self):
        with self.assertRaisesRegex(ValueError, "boom"):
            list(late.ordered_map(describe, [1, "boom", 3], 2, initializer=keep, initargs=(BIG, "tag")))
        self.assert_gone()

    def test_the_file_is_gone_after_a_broken_pool_and_the_fallback_uses_the_original_initializer(self):
        from concurrent.futures.process import BrokenProcessPool

        class Broken:
            def __init__(self, *args, **kwargs):
                pass

            def submit(self, *args):
                raise BrokenProcessPool("lost")

            def shutdown(self, **kwargs):
                pass
        _SHARED.clear()
        with patch("concurrent.futures.ProcessPoolExecutor", Broken):
            got = list(late.ordered_map(describe, [1, 2, 3], 4, initializer=keep, initargs=(BIG, "tag")))
        self.assertEqual(got, [(t, *EXPECTED) for t in (1, 2, 3)])
        self.assert_gone()

    def test_the_file_is_gone_when_the_pool_cannot_start(self):
        with patch("concurrent.futures.ProcessPoolExecutor", side_effect=OSError("no fork")):
            got = list(late.ordered_map(describe, [1, 2], 4, initializer=keep, initargs=(BIG, "tag")))
        self.assertEqual(got, [(t, *EXPECTED) for t in (1, 2)])
        self.assert_gone()

    def test_the_file_is_gone_when_the_caller_stops_early(self):
        results = late.ordered_map(describe, list(range(8)), 3, initializer=keep, initargs=(BIG, "tag"))
        self.assertEqual(next(results), (0, *EXPECTED))
        results.close()
        self.assert_gone()

    def test_a_file_that_cannot_be_written_sends_the_arguments_the_old_way(self):
        _Recording.seen = []
        with patch("tempfile.mkstemp", side_effect=OSError(28, "No space left")), \
                patch("concurrent.futures.ProcessPoolExecutor", _Recording):
            got = list(late.ordered_map(describe, [1, 2], 2, initializer=keep, initargs=(BIG, "tag")))
        self.assertEqual(got, [(t, *EXPECTED) for t in (1, 2)])
        self.assertIs(_Recording.seen[0]["initializer"], keep)
        self.assertEqual(self.files, [None])

    def test_no_file_without_initializer_arguments(self):
        self.assertEqual([row[0] for row in late.ordered_map(describe, [1, 2], 2)], [1, 2])
        self.assertEqual(self.files, [])

    def test_the_file_is_private_and_holds_exactly_the_arguments(self):
        path = late._initargs_file((BIG, "tag"))
        try:
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with open(path, "rb") as stream:
                self.assertEqual(pickle.load(stream), (BIG, "tag"))
        finally:
            late._remove_initargs_file(path)
        self.assertFalse(os.path.exists(path))
        self.files.append(path)

    def test_the_new_worker_initializer_pickles_by_reference(self):
        self.assertIs(pickle.loads(pickle.dumps(late._initialize_from_file)), late._initialize_from_file)


class Spawn(unittest.TestCase):
    """Windows starts workers with spawn: run a pool that way, as a script, with a 13 MB shared argument."""

    def test_spawned_workers_receive_the_arguments(self):
        script = textwrap.dedent(f"""
            import glob, hashlib, multiprocessing, os, sys, tempfile
            sys.path[:0] = [{str(ROOT)!r}]
            from mod_editor.core import nfl2k5_late_steps as late
            BIG = bytes(range(256)) * (13 * 1024 * 1024 // 256)
            SEEN = []

            def keep(data, tag):
                SEEN[:] = [hashlib.sha256(data).hexdigest(), tag, os.getpid()]

            def look(task):
                return (task, SEEN[0], SEEN[1], SEEN[2] != PARENT)

            PARENT = int(os.environ.get("POOL_PARENT", "0"))

            def main():
                multiprocessing.set_start_method("spawn")
                os.environ["POOL_PARENT"] = str(os.getpid())
                before = set(glob.glob(os.path.join(tempfile.gettempdir(), "nfl2k5-late-initargs-*")))
                got = list(late.ordered_map(look, [1, 2, 3, 4], 2, initializer=keep, initargs=(BIG, "tag")))
                want = hashlib.sha256(BIG).hexdigest()
                assert got == [(t, want, "tag", True) for t in (1, 2, 3, 4)], got
                after = set(glob.glob(os.path.join(tempfile.gettempdir(), "nfl2k5-late-initargs-*")))
                assert after <= before, after - before
                print("SPAWN-INITARGS-OK")

            if __name__ == "__main__":
                multiprocessing.freeze_support()
                main()
        """)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run_spawn_initargs.py"
            path.write_text(script)
            done = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=600,
                                  env=dict(os.environ, PYTHONPATH=str(ROOT), TMPDIR=folder))
        self.assertIn("SPAWN-INITARGS-OK", done.stdout, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
