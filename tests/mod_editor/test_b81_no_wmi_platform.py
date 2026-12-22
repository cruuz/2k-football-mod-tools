"""The Studio never asks Windows Management Instrumentation (WMI) what machine it runs on.

Python 3.12's platform.uname() asks WMI through COM first, with no time limit; with a slow or broken WMI service
(and under Wine) that hung a build at "Verifying disc files", where the step cache key reads platform.machine().
mod_editor/core/windows_platform.py, the first thing mod_editor/core imports, replaces platform._wmi_query with the
stdlib's own "not supported" answer and answers the fallback's `ver` shell command from sys.getwindowsversion(). These
tests run the Windows code paths of a fresh copy of this Python's platform module on any OS, with sys.platform patched
to win32, fake WMI and `ver` recorders and a fake sys.getwindowsversion().

Python 3.11's platform module has no WMI code: there the unguarded Windows paths run the `ver` shell command instead,
and its release table stops at Windows 10. The tests ask this Python's own platform module which of the two it is.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import mod_editor.core  # noqa: E402,F401 - its first import installs the guard under test
from mod_editor.core import windows_platform as guard_module  # noqa: E402

WINVER = types.SimpleNamespace(platform_version=(10, 0, 22631), product_type=1, service_pack_major=0)
WINVER_TUPLE = (10, 0, 22631, 2, "")


def stdlib_platform():
    """This Python's platform module as the stdlib ships it (not the shared, possibly guarded, sys.modules one)."""
    spec = importlib.util.find_spec("platform")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STDLIB_ASKS_WMI = hasattr(stdlib_platform(), "_wmi_query")                 # Python 3.12 and newer
WINDOWS_11 = "11" if sys.version_info >= (3, 12) else "10"                 # what this stdlib calls build 22631


class _WinVer(tuple):
    platform_version = WINVER.platform_version
    product_type = 1
    service_pack_major = 0


def fresh_platform():
    """A private copy of the stdlib platform module (its caches cold), with WMI and `ver` recorders."""
    module = stdlib_platform()
    calls = []

    def wmi(table, *keys):
        calls.append(("wmi", table, keys))
        data = {"OS": {"Version": "10.0.22631", "ProductType": "1", "BuildType": "Multiprocessor Free",
                       "ServicePackMajorVersion": "0", "ServicePackMinorVersion": "0"},
                "CPU": {"Architecture": "9", "Manufacturer": "GenuineIntel", "Caption": "Intel64 Family 6"}}[table]
        return (data[k] for k in keys)

    def ver(system="", release="", version="", supported_platforms=("win32", "win16", "dos")):
        calls.append(("ver",))
        return "Microsoft", "Windows", "10.0.22631.4602"

    if STDLIB_ASKS_WMI:                     # never give a Python a WMI query it does not have
        module._wmi_query = wmi
    module._syscmd_ver = ver
    # No os.uname on Windows: give the module an os without it, so uname() takes its Windows path.
    windows_os = types.ModuleType("os")
    windows_os.__dict__.update({k: v for k, v in os.__dict__.items() if k != "uname"})
    module.os = windows_os
    return module, calls


def windows(environment=None):
    env = {"PROCESSOR_ARCHITECTURE": "AMD64", "PROCESSOR_IDENTIFIER": "Intel64 Family 6 Model 154, GenuineIntel"}
    env.update(environment or {})
    return [patch.object(sys, "platform", "win32"),
            patch.object(sys, "getwindowsversion", lambda: _WinVer(WINVER_TUPLE), create=True),
            patch.dict(os.environ, env)]


def everything(module):
    return dict(uname=tuple(module.uname()), machine=module.machine(), system=module.system(),
                release=module.release(), version=module.version(), platform=module.platform(),
                win32_ver=module.win32_ver(), processor=module.processor())


class NoWmiTests(unittest.TestCase):
    def run_windows(self, guard: bool, environment=None):
        module, calls = fresh_platform()
        patches = windows(environment)
        for item in patches:
            item.start()
        try:
            if guard:
                guard_module._no_wmi_platform_queries(module)
                self.assertIsNone(module._uname_cache)                # the guard itself queries nothing
                self.assertEqual(calls, [])
            values = everything(module)
        finally:
            for item in reversed(patches):
                item.stop()
        return values, calls

    def test_control_without_the_guard_the_windows_paths_ask_wmi_or_a_shell(self):
        values, calls = self.run_windows(guard=False)
        if STDLIB_ASKS_WMI:
            self.assertIn(("wmi", "CPU", ("Architecture",)), calls)
            self.assertTrue(any(call[0] == "wmi" and call[1] == "OS" for call in calls))
        else:
            self.assertIn(("ver",), calls)
            self.assertFalse([call for call in calls if call[0] == "wmi"])
        self.assertEqual(values["release"], WINDOWS_11)

    def test_with_the_guard_no_call_reaches_wmi_or_a_shell(self):
        values, calls = self.run_windows(guard=True)
        self.assertEqual(calls, [])
        self.assertEqual(values["machine"], "AMD64")
        self.assertEqual(values["system"], "Windows")
        self.assertEqual(values["version"], "10.0.22631")
        self.assertEqual(values["release"], WINDOWS_11)

    def test_machine_and_version_answers_are_unchanged(self):
        before, _ = self.run_windows(guard=False)
        after, _ = self.run_windows(guard=True)
        for key in ("machine", "system", "version", "release"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(after["uname"][:5], before["uname"][:5])
        # processor() is informational: WMI gave "caption, manufacturer", the fallback PROCESSOR_IDENTIFIER.
        self.assertEqual(after["processor"], "Intel64 Family 6 Model 154, GenuineIntel")

    def test_a_32_bit_process_on_64_bit_windows_still_reports_amd64(self):
        after, calls = self.run_windows(guard=True, environment={"PROCESSOR_ARCHITECTURE": "x86",
                                                                 "PROCESSOR_ARCHITEW6432": "AMD64"})
        self.assertEqual((after["machine"], calls), ("AMD64", []))

    def test_the_step_cache_stamp_and_keys_are_unchanged(self):
        import tempfile
        from mod_editor.core import nfl2k5_late_steps as late
        folder = tempfile.TemporaryDirectory(prefix="no-wmi-stepcache-")
        self.addCleanup(folder.cleanup)
        for name in ("PIL", "numpy", "unicorn"):                         # imported once, outside the patched modules
            try:
                __import__(name)
            except ImportError:
                pass
        stamps, keys = [], []
        for guard in (False, True):
            module, calls = fresh_platform()
            patches = windows() + [patch.dict(sys.modules, {"platform": module})]
            for item in patches:
                item.start()
            try:
                if guard:
                    guard_module._no_wmi_platform_queries(module)
                stamps.append(late.toolchain())
                keys.append(late.StepCache("play-scoring", code=(), root=Path(folder.name)).key("input-digest"))
            finally:
                for item in reversed(patches):
                    item.stop()
            self.assertEqual(stamps[-1]["machine"], "AMD64")
            if guard:
                self.assertEqual(calls, [])
        self.assertEqual(stamps[0], stamps[1])
        self.assertEqual(keys[0], keys[1])
        self.assertIsNotNone(keys[0])

    def kernel32(self, answer):
        """A fake ctypes.windll whose GetNativeSystemInfo writes ``answer`` (None: writes nothing)."""
        import ctypes
        calls = []

        def native(pointer):
            calls.append("GetNativeSystemInfo")
            if isinstance(answer, BaseException):
                raise answer
            if answer is not None:
                pointer._obj.wProcessorArchitecture = answer
        fake = types.SimpleNamespace(kernel32=types.SimpleNamespace(GetNativeSystemInfo=native))
        return patch.object(ctypes, "windll", fake, create=True), calls

    def test_a_subprocess_without_processor_variables_still_reports_amd64(self):
        # The build service runs the visual project compile with five variables only, none of them PROCESSOR_*.
        bare = {k: v for k, v in os.environ.items() if not k.startswith("PROCESSOR_")}
        native, native_calls = self.kernel32(9)
        module, calls = fresh_platform()
        with patch.dict(os.environ, bare, clear=True), patch.object(sys, "platform", "win32"), \
                patch.object(sys, "getwindowsversion", lambda: _WinVer(WINVER_TUPLE), create=True), native:
            guard_module._no_wmi_platform_queries(module)
            machine = module.machine()
            uname = module.uname()
        self.assertEqual((machine, uname.machine), ("AMD64", "AMD64"))
        self.assertEqual(calls, [])
        self.assertIn("GetNativeSystemInfo", native_calls)

    def test_kernel32_answers_map_like_platform_and_failures_fall_back_to_the_environment(self):
        for answer, environ, want in ((9, {}, "AMD64"), (12, {}, "ARM64"), (0, {}, "x86"),
                                      (None, {"PROCESSOR_ARCHITECTURE": "AMD64"}, "AMD64"),   # wrote nothing
                                      (4, {"PROCESSOR_ARCHITECTURE": "AMD64"}, "AMD64"),      # no name in the table
                                      (OSError("no such call"), {"PROCESSOR_ARCHITEW6432": "AMD64",
                                                                 "PROCESSOR_ARCHITECTURE": "x86"}, "AMD64"),
                                      (OSError("no such call"), {}, "")):
            with self.subTest(answer=answer, environ=environ):
                native, _calls = self.kernel32(answer)
                with native:
                    self.assertEqual(guard_module._native_machine(environ), want)
        # No windll at all (another OS): the environment answers.
        import ctypes
        if not hasattr(ctypes, "windll"):
            self.assertEqual(guard_module._native_machine({"PROCESSOR_ARCHITECTURE": "AMD64"}), "AMD64")

    def test_the_fallbacks_are_installed_before_wmi_is_switched_off(self):
        order = []

        class Recording(types.ModuleType):
            def __setattr__(self, name, value):
                order.append(name)
                super().__setattr__(name, value)
        module = Recording("platform")
        for name in ("_wmi_query", "_syscmd_ver", "_get_machine_win32"):
            types.ModuleType.__setattr__(module, name, lambda *a: None)
        fake_sys = types.SimpleNamespace(platform="win32", getwindowsversion=lambda: _WinVer(WINVER_TUPLE))
        guard_module._no_wmi_platform_queries(module, fake_sys)
        self.assertEqual(order, ["_syscmd_ver", "_get_machine_win32", "_wmi_query"])

    def test_linux_and_macos_are_untouched(self):
        for name in ("linux", "darwin"):
            module, calls = fresh_platform()
            names = [n for n in ("_wmi_query", "_syscmd_ver", "_get_machine_win32") if hasattr(module, n)]
            self.assertEqual("_wmi_query" in names, STDLIB_ASKS_WMI)
            original = [getattr(module, n) for n in names]
            with patch.object(sys, "platform", name):
                guard_module._no_wmi_platform_queries(module)
            self.assertEqual([getattr(module, n) for n in names], original, name)

    def test_another_python_without_these_attributes_is_left_alone(self):
        module = types.ModuleType("platform")
        with patch.object(sys, "platform", "win32"):
            guard_module._no_wmi_platform_queries(module, sys)
        self.assertEqual(sorted(k for k in vars(module) if not k.startswith("__")), [])

    def test_the_guard_is_installed_when_mod_editor_core_is_imported(self):
        """The package's first import is the guard module, and importing that module on win32 patches ``platform``."""
        package = ast.parse((ROOT / "mod_editor/core/__init__.py").read_text(encoding="utf-8"))
        first = next(n for n in package.body if isinstance(n, (ast.Import, ast.ImportFrom)))
        self.assertEqual((first.module, first.level, [a.name for a in first.names]), (None, 1, ["windows_platform"]))
        spec = importlib.util.spec_from_file_location("a_fresh_guard", ROOT / "mod_editor/core/windows_platform.py")
        for name, installed in (("win32", True), ("linux", False)):
            with self.subTest(name):
                module, calls = fresh_platform()
                before = (module._syscmd_ver, module._get_machine_win32, getattr(module, "_wmi_query", None))
                patches = windows()[1:] + [patch.object(sys, "platform", name),
                                           patch.dict(sys.modules, {"platform": module})]
                for item in patches:
                    item.start()
                try:
                    spec.loader.exec_module(importlib.util.module_from_spec(spec))
                finally:
                    for item in reversed(patches):
                        item.stop()
                after = (module._syscmd_ver, module._get_machine_win32, getattr(module, "_wmi_query", None))
                changed = [a is not b for a, b in zip(after, before)]
                self.assertEqual(changed, [installed, installed, installed and STDLIB_ASKS_WMI])
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
