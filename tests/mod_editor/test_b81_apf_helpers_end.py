"""The helper processes of an APF build leave the memory: soon after the build, and when the Studio is ended hard.

Each case runs a small program of its own that starts the real pool of tools/apf_logo_patch.py with two helpers.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROGRAM = '''
import os, sys, time
sys.path[:0] = [{root!r}, {tools!r}]
import apf_logo_patch as logo


def pid_of_helper(_):
    time.sleep(0.3)
    return os.getpid()


if __name__ == "__main__":
    logo.crest_worker_count = lambda jobs: min(jobs, 2)
    logo.POOL_IDLE_SECONDS = {idle}
    for turn in range({turns}):
        pids = sorted(set(logo.ordered_crest_map(pid_of_helper, range(4))))
        print(*pids, flush=True)
        time.sleep({pause})
    sys.stdin.readline()
'''


def alive(pid: int) -> bool:
    """A process that has ended but was not yet collected by its parent counts as ended."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.OpenProcess(0x00100000, False, pid)           # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) == 0x102     # WAIT_TIMEOUT: still running
        finally:
            kernel32.CloseHandle(handle)
    if sys.platform.startswith("linux"):
        try:
            return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


class HelpersEnd(unittest.TestCase):
    def start(self, folder: str, *, idle: float, turns: int = 1, pause: float = 0) -> subprocess.Popen:
        script = Path(folder) / "studio.py"
        script.write_text(PROGRAM.format(root=str(ROOT), tools=str(ROOT / "tools"), idle=idle, turns=turns, pause=pause),
                          encoding="utf-8")
        environment = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY")}
        process = subprocess.Popen([sys.executable, "-B", str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, env=environment)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stdin.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def helpers(self, process: subprocess.Popen) -> list[int]:
        pids = [int(x) for x in process.stdout.readline().split()]
        self.assertTrue(pids, "the program started no helpers")
        self.assertNotIn(process.pid, pids)

        def end() -> None:                  # a red test must not leave helpers either
            for pid in pids:
                if alive(pid):
                    try:
                        os.kill(pid, 9)             # Windows: ends it too, whatever the number
                    except OSError:                 # it ended in between
                        pass
        self.addCleanup(end)
        return pids

    def assert_all_end(self, pids: list[int], why: str) -> None:
        limit = time.monotonic() + 120       # a busy hosted machine needs its time
        while any(map(alive, pids)) and time.monotonic() < limit:
            time.sleep(0.2)
        self.assertEqual([pid for pid in pids if alive(pid)], [], why)

    def folder(self) -> str:
        import tempfile
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        return holder.name

    def test_they_end_soon_after_the_build_while_the_studio_stays_open(self) -> None:
        process = self.start(self.folder(), idle=0.5)
        pids = self.helpers(process)
        self.assert_all_end(pids, "helpers stay in memory after the build")
        self.assertIsNone(process.poll(), "the program itself must still be open")

    def test_they_end_when_the_studio_is_ended_hard(self) -> None:
        process = self.start(self.folder(), idle=600)
        pids = self.helpers(process)
        self.assertTrue(all(map(alive, pids)))
        process.kill()
        process.wait()
        self.assert_all_end(pids, "helpers stay in memory without their Studio")

    def test_operations_close_together_share_helpers_and_a_later_one_gets_new_ones(self) -> None:
        together = self.start(self.folder(), idle=600, turns=2)
        first, second = self.helpers(together), self.helpers(together)
        self.assertLessEqual(len({*first, *second}), 2, "every step of a build would start its helpers again")
        apart = self.start(self.folder(), idle=0.2, turns=2, pause=10)
        first, second = self.helpers(apart), self.helpers(apart)
        self.assertFalse(set(first) & set(second))


if __name__ == "__main__":
    unittest.main()
