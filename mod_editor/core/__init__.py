"""UI-independent model and safety boundary for the mod editor."""

import sys as _sys


def _no_wmi_platform_queries(platform_module=None, sys_module=None) -> None:
    """Keep ``platform`` from asking Windows Management Instrumentation (WMI) or running ``ver`` (win32 only).

    Python 3.12's ``platform.uname()`` (and machine(), system(), release(), version(), platform(), processor(),
    win32_ver()) asks WMI through COM first (``platform._wmi_query``). That query has no time limit; with a slow or
    broken WMI service, or under Wine, it can block forever, which hung a build at "Verifying disc files" (the step
    cache key reads platform.machine()). Here ``_wmi_query`` raises OSError, the stdlib's own "not supported" answer,
    so ``_win32_ver`` and ``_get_machine_win32`` take their fallbacks (sys.getwindowsversion(), the registry and the
    PROCESSOR_ARCHITEW6432 / PROCESSOR_ARCHITECTURE variables; machine() stays "AMD64" on 64-bit Windows). The
    fallback's ``_syscmd_ver`` would run the ``ver`` shell command (a console window and a process from pythonw);
    it is answered from sys.getwindowsversion() in the same (system, release, version) shape. On modern Windows
    the stdlib discards ``ver``'s four-part version anyway and uses getwindowsversion().platform_version, so the
    answers are the same. Nothing is queried here, so the uname cache stays cold. Based on the bundled CPython
    3.12.10 platform module (byte-for-byte the 3.12.3 source's bytecode with docstrings stripped); every attribute
    is checked, so another Python version keeps whatever its stdlib does.
    """

    sys_module = sys_module or _sys
    if sys_module.platform != "win32":
        return
    if platform_module is None:
        import platform as platform_module
    if hasattr(platform_module, "_wmi_query"):
        def _wmi_query(*_keys):
            raise OSError("not supported")
        platform_module._wmi_query = _wmi_query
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


_no_wmi_platform_queries()

from .capabilities import Capability, CapabilityRegistry, CapabilityRegistryLoader
from .apf_digital_font import create_apf_digital_font_recipe
from .controller import ModEditorController
from .gameplay_inspection import (
    inspect_draft_priority,
    inspect_gameplay_sliders,
    inspect_nfl_franchise_limit,
    inspect_nfl_save_inventory,
)
from .menu_modes import inspect_main_menu
from .presentation_inspection import inspect_apf_scorebug_presentation
from .model import GameId, ModProject, ReplacementItem
from .providers import ProviderOrchestrator, ProviderRequest, ProviderRunResult
from .recipes import (
    RecipeError,
    ScorebugRecipeEdit,
    create_apf_helmet_recipe,
    create_apf_jersey_recipe,
    create_apf_pants_recipe,
    create_apf_shoulder_recipe,
    create_nfl_scorebug_recipe,
)
from .uniform_sharing import (
    inspect_apf_helmet_sharing,
    inspect_apf_jersey_sharing,
    inspect_apf_pants_sharing,
    inspect_apf_shoulder_sharing,
    inspect_nfl_uniform_sharing,
)

__all__ = [
    "Capability",
    "CapabilityRegistry",
    "CapabilityRegistryLoader",
    "GameId",
    "ModEditorController",
    "ModProject",
    "ProviderOrchestrator",
    "ProviderRequest",
    "ProviderRunResult",
    "RecipeError",
    "ReplacementItem",
    "ScorebugRecipeEdit",
    "create_apf_digital_font_recipe",
    "create_apf_helmet_recipe",
    "create_apf_jersey_recipe",
    "create_apf_pants_recipe",
    "create_apf_shoulder_recipe",
    "create_nfl_scorebug_recipe",
    "inspect_draft_priority",
    "inspect_gameplay_sliders",
    "inspect_apf_helmet_sharing",
    "inspect_apf_jersey_sharing",
    "inspect_apf_pants_sharing",
    "inspect_apf_shoulder_sharing",
    "inspect_apf_scorebug_presentation",
    "inspect_main_menu",
    "inspect_nfl_franchise_limit",
    "inspect_nfl_save_inventory",
    "inspect_nfl_uniform_sharing",
]
