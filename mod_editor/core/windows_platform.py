"""On Windows, answer what machine this is without asking Windows Management Instrumentation (WMI).

mod_editor/core/__init__.py imports this module first, so the guard is in place before any other Studio module can ask
``platform`` anything. The code lives here and not in the package file because the saved-texture cache
(nfl2k5_stage_cache) leaves package ``__init__`` files out of a compile's identity: they may only re-export. Nothing here
decides what a compile writes: the answers are the ones the standard library gives.
"""

import sys as _sys


_MACHINES = ("x86", "MIPS", "Alpha", "PowerPC", None, "ARM", "ia64", None, None, "AMD64", None, None, "ARM64")


def _native_machine(environ=None) -> str:
    """platform.machine() on Windows without WMI: kernel32 GetNativeSystemInfo, else the PROCESSOR_* variables.

    GetNativeSystemInfo is an in-process kernel32 call (no COM, no service, nothing to wait for). Its
    wProcessorArchitecture is mapped with platform.py's own table; the field starts at 0xFFFF so a call that wrote
    nothing is not read as 0 ("x86"). A missing call or an unknown value falls back to PROCESSOR_ARCHITEW6432, then
    PROCESSOR_ARCHITECTURE, as the stdlib does. This matters where a subprocess runs with a reduced environment
    without those variables (the visual project compile), where the stdlib's fallback alone would answer "".
    """
    import os
    environ = os.environ if environ is None else environ
    try:
        import ctypes

        class _SystemInfo(ctypes.Structure):
            _fields_ = [("wProcessorArchitecture", ctypes.c_uint16), ("wReserved", ctypes.c_uint16),
                        ("dwPageSize", ctypes.c_uint32), ("lpMinimumApplicationAddress", ctypes.c_void_p),
                        ("lpMaximumApplicationAddress", ctypes.c_void_p), ("dwActiveProcessorMask", ctypes.c_size_t),
                        ("dwNumberOfProcessors", ctypes.c_uint32), ("dwProcessorType", ctypes.c_uint32),
                        ("dwAllocationGranularity", ctypes.c_uint32), ("wProcessorLevel", ctypes.c_uint16),
                        ("wProcessorRevision", ctypes.c_uint16)]
        info = _SystemInfo()
        info.wProcessorArchitecture = 0xFFFF
        ctypes.windll.kernel32.GetNativeSystemInfo(ctypes.byref(info))
        code = info.wProcessorArchitecture
        if code < len(_MACHINES) and _MACHINES[code]:
            return _MACHINES[code]
    except Exception:  # noqa: BLE001 - no ctypes, no windll, no such call: the environment answers
        pass
    return environ.get("PROCESSOR_ARCHITEW6432", "") or environ.get("PROCESSOR_ARCHITECTURE", "")


def _no_wmi_platform_queries(platform_module=None, sys_module=None) -> None:
    """Keep ``platform`` from asking Windows Management Instrumentation (WMI) or running ``ver`` (win32 only).

    Python 3.12's ``platform.uname()`` (and machine(), system(), release(), version(), platform(), processor(),
    win32_ver()) asks WMI through COM first (``platform._wmi_query``). That query has no time limit; with a slow or
    broken WMI service, or under Wine, it can block forever, which hung a build at "Verifying disc files" (the step
    cache key reads platform.machine()). Here, in this order: ``_syscmd_ver`` (the fallback's ``ver`` shell command,
    a console window and a process from pythonw) is answered from sys.getwindowsversion() in the same (system,
    release, version) shape; ``_get_machine_win32`` asks kernel32 GetNativeSystemInfo (``_native_machine``), so
    machine() stays "AMD64" on 64-bit Windows even in a subprocess without the PROCESSOR_* variables; and last
    ``_wmi_query`` raises OSError, the stdlib's own "not supported" answer, so ``_win32_ver`` and
    ``_Processor.get_win32`` take their fallbacks (getwindowsversion(), the registry, PROCESSOR_IDENTIFIER). The
    stdlib normalizes ``ver``'s version to major.minor.build, which is getwindowsversion().platform_version, so the
    answers are the same. Nothing is queried here, so the uname cache stays cold. Based on the bundled CPython
    3.12.10 platform module (byte-for-byte the 3.12.3 source's bytecode with docstrings stripped); every attribute
    is checked, so another Python version keeps whatever its stdlib does.
    """

    sys_module = sys_module or _sys
    if sys_module.platform != "win32":
        return
    if platform_module is None:
        import platform as platform_module
    if hasattr(platform_module, "_syscmd_ver") and hasattr(sys_module, "getwindowsversion"):
        def _syscmd_ver(system="", release="", version="", supported_platforms=("win32", "win16", "dos")):
            if sys_module.platform not in supported_platforms:
                return system, release, version
            try:
                winver = sys_module.getwindowsversion()
                major, minor, build = getattr(winver, "platform_version", None) or tuple(winver)[:3]
            except (OSError, TypeError, ValueError):
                return system, release, version
            return system, release, f"{major}.{minor}.{build}"
        platform_module._syscmd_ver = _syscmd_ver
    if hasattr(platform_module, "_get_machine_win32"):
        def _get_machine_win32():
            return _native_machine()
        platform_module._get_machine_win32 = _get_machine_win32
    if hasattr(platform_module, "_wmi_query"):
        def _wmi_query(*_keys):
            raise OSError("not supported")
        platform_module._wmi_query = _wmi_query


_no_wmi_platform_queries()
