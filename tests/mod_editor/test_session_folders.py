"""Temporary folders of a Studio window: gone when it ends, and gone at the next start when it was killed."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.gui import session_folders as sf  # noqa: E402

PREFIX = "2k5-texture-masters-"
CHILD = f"""
import sys, time; sys.path.insert(0, {str(ROOT)!r})
from mod_editor.gui.session_folders import session_folder
class Owner: pass
owner = Owner()
folder, _end = session_folder(owner, {PREFIX!r})
(folder / "picture.source").write_bytes(b"x" * 1000)
print(folder, flush=True)
if sys.argv[1] == "error": raise RuntimeError("stopped")
if sys.argv[1] == "wait": time.sleep(120)
"""


class SessionFolders(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name).resolve()
        for name in ("TMPDIR", "TEMP", "TMP"):
            patcher = mock.patch.dict(os.environ, {name: str(self.root)})
            patcher.start()
            self.addCleanup(patcher.stop)

    def child(self, how: str) -> tuple[subprocess.Popen, Path]:
        process = subprocess.Popen([sys.executable, "-c", CHILD, how], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process, Path(process.stdout.readline().strip())

    def test_the_end_of_the_program_and_an_error_remove_the_folder(self):
        for how in ("end", "error"):
            with self.subTest(how=how):
                process, folder = self.child(how)
                process.wait(60)
                self.assertEqual(folder.parent, self.root)
                self.assertFalse(folder.exists())

    def test_a_killed_studio_s_folder_goes_at_the_next_start_and_an_open_one_s_stays(self):
        killed, left = self.child("wait")
        _running, kept = self.child("wait")
        killed.kill()
        killed.wait(60)
        self.assertTrue((left / "picture.source").exists())
        # the question must not touch the abandoned one, in whichever order the drive lists the two (12/24)
        for order in ([left, kept], [kept, left]):
            with mock.patch.object(Path, "iterdir", lambda _self, order=order: iter(order)):
                self.assertTrue(sf.another_studio_is_open(self.root))
            self.assertTrue((left / sf.LOCK).exists())
        self.assertEqual(sf.remove_abandoned(self.root), [left])
        self.assertTrue((kept / "picture.source").exists())
        # time alone never makes the open one's folder abandoned
        self.assertEqual(sf.remove_abandoned(self.root, now=time.time() + 90 * 24 * 3600), [])
        _running.kill()
        _running.wait(60)
        self.assertFalse(sf.another_studio_is_open(self.root))

    def test_only_our_own_old_folders_are_touched(self):
        old = self.root / (PREFIX + "abcdefgh")             # of a Studio before the lock file
        other = self.root / "2k5-texture-masters-my own pictures"
        for folder in (old, other):
            folder.mkdir()
            (folder / "a.png").write_bytes(b"x")
        self.assertEqual(sf.remove_abandoned(self.root), [], "a fresh one may belong to an older Studio that is open")
        self.assertEqual(sf.remove_abandoned(self.root, now=time.time() + sf.UNLOCKED_AGE + 60), [old])
        self.assertTrue((other / "a.png").exists())

    def test_a_link_is_not_followed(self):
        target = self.root / "pictures"
        target.mkdir()
        (target / "a.png").write_bytes(b"x")
        link = self.root / ("2k5-fitted-" + "abcdefgh")
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this system does not allow links here")
        self.assertEqual(sf.remove_abandoned(self.root, now=time.time() + 10 * sf.UNLOCKED_AGE), [])
        self.assertTrue((target / "a.png").exists())

    def test_a_missing_temporary_folder_is_no_error(self):
        self.assertEqual(sf.remove_abandoned(self.root / "gone"), [])


if __name__ == "__main__":
    unittest.main()
