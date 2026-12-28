"""Keep Washington's retail Redskins identity (b81 stream-redskins W4, 12/3).

The 2026 conversion renames the retail Washington Redskins to the Commanders and repaints their menu colours,
artwork, stadium and booth lines. This option, ``BuildPlan.keep_washington_redskins`` (default False), leaves every
one of those layers at retail while the other clubs still take their 2026 names and art.

The identifiers are stable across rosters: the main ROST's team index 25, its asset code ``29`` (two characters,
never a substring: San Francisco's p8 resource is ``3829``), the uniform selectors ``29H0``/``29A0`` and their
alternates ``29H9``/``29A9``, the stadium prefix ``s29`` and the menu colour row keyed by code ``29``.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable

#: The modern form's own pictures: the four finished kits, the venue, the boards, the crowd, the coach, the menu cards.
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_keep_redskins_2026"

WASHINGTON_TEAM_INDEX = 25
WASHINGTON_ASSET_CODE = "29"
WASHINGTON_UNIFORM_SELECTORS = ("29H0", "29A0", "29H9", "29A9")
WASHINGTON_VENUE = "s29"
WASHINGTON_NICKNAME = "REDSKINS"
DEFAULT_NICKNAME = "COMMANDERS"

#: The league-project kinds whose asset_code is the club's. Portraits and faces are a person, not the club identity.
PROJECT_KINDS = frozenset({"live_number_nameplate", "team_select", "live_helmet", "torso", "sleeve", "pants"})
#: The archive outers that belong to Washington alone. A project asset id ``p8:<outer>:<name>`` or
#: ``tset:<outer>:...`` names an archive outer, not a club code: outer 53 holds Washington's team logo and PDA logo
#: (29_teamlogo_00_h0, pdalogo; outer 29 is CHICAGO's 05_teamlogo_00_h0), and the uniform sets 29H0..29H9 and
#: 29A0..29A9 are outers 3859..3868 and 4176..4185 (mod_editor/data/nfl2k5_uniform_equipment_export_catalog.v1.json).
WASHINGTON_LOGO_OUTER = 53
WASHINGTON_UNIFORM_OUTERS = frozenset(range(3859, 3869)) | frozenset(range(4176, 4186))
WASHINGTON_OUTERS = WASHINGTON_UNIFORM_OUTERS | {WASHINGTON_LOGO_OUTER}
#: Shared menu atlases (one outer for many clubs) whose Washington texture is named by its resource name.
PROJECT_P8_PREFIXES = ("p8:3096:29_flipchip", "p8:3102:logo_29_", "p8:3103:logo_s29_", "p8:3103:mini_h29_",
                       "p8:3103:mini_a29_")
_OUTER_ASSET = re.compile(r"^(?:p8|tset):(\d+):")


def is_washington_code(code: Any) -> bool:
    """True for the club's two-character asset code (``29``, or a numeric 29); never for ``3829``."""
    if isinstance(code, bool) or code is None:
        return False
    if isinstance(code, int):
        return code == 29
    text = str(code)
    return len(text) == 2 and text.isdigit() and int(text) == 29


def is_washington_selector(selector: Any) -> bool:
    """True for a uniform selector of the club: ``29H0``, ``29A0`` or an alternate such as ``29H9``."""
    return (isinstance(selector, str) and len(selector) == 4 and selector[:2] == WASHINGTON_ASSET_CODE
            and selector[2] in "HA" and selector[3].isdigit())


def is_washington_edit(edit: dict) -> bool:
    """Whether one league-project edit converts Washington's identity (the project filter drops these)."""
    if not isinstance(edit, dict):
        return False
    kind = edit.get("kind")
    if kind in PROJECT_KINDS and is_washington_code(edit.get("asset_code")):
        return True
    if kind == "unif_color" and is_washington_selector(edit.get("selector")):
        return True
    asset_id = edit.get("asset_id")
    if not isinstance(asset_id, str):
        return False
    found = _OUTER_ASSET.match(asset_id)
    if found and int(found.group(1)) in WASHINGTON_OUTERS:
        return True
    return any(asset_id.startswith(prefix) for prefix in PROJECT_P8_PREFIXES)


def is_modern(plan: Any) -> bool:
    """The modern form of the option (12/24: the old logo and name on the new uniforms, end zones and midfield).

    With the 2026 season on a 128 MB build, Washington takes every 2026 layer as the Commanders do, and each picture that
    shows the club's name or mark is the Redskins version from ``DATA_DIR``. A 64 MB build, or one without the 2026
    season, keeps Washington as the retail disc has it."""
    return bool(getattr(plan, "keep_washington_redskins", False) and getattr(plan, "season_2026", False)
                and getattr(plan, "console_memory", None) != 64)


def leave_retail(plan: Any) -> bool:
    """The option's first form: every Washington layer stays as the retail disc made it."""
    return bool(getattr(plan, "keep_washington_redskins", False)) and not is_modern(plan)


@lru_cache(maxsize=None)
def manifest() -> dict:
    """What the modern form replaces, layer by layer, each picture with its SHA-256."""
    document = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    if document.get("schema") != "nfl2k5_keep_redskins_2026/v1":
        raise ValueError("unsupported Redskins picture list")
    return document


def picture_bytes(name: str) -> bytes:
    """One reviewed picture of the modern form."""
    import hashlib
    data = (DATA_DIR / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest()["files"].get(name):
        raise ValueError(f"{name}: not the reviewed Redskins picture")
    return data


def is_washington_menu_edit(edit: dict) -> bool:
    """A league-project edit that puts the Commanders' mark in the menus (the modern form drops only these: the uniform
    edits are the base its finished kits are painted on)."""
    if not is_washington_edit(edit):
        return False
    if edit.get("kind") == "team_select":
        return True
    asset_id = edit.get("asset_id")
    if not isinstance(asset_id, str):
        return False
    return asset_id.startswith((f"p8:{WASHINGTON_LOGO_OUTER}:",) + PROJECT_P8_PREFIXES)


def filter_project_edits(edits: Iterable[Any], *, keep_washington: bool) -> list[Any]:
    """The project edits a build writes: unchanged unless the option is on, which drops Washington's identity."""
    rows = list(edits)
    if not keep_washington:
        return rows
    return [edit for edit in rows if not is_washington_edit(edit)]


def plan_edit_filter(plan: Any) -> Callable[[dict], bool] | None:
    """The filter the build service needs for this plan, or None when Washington is converted as usual."""
    if not getattr(plan, "keep_washington_redskins", False):
        return None
    return is_washington_menu_edit if is_modern(plan) else is_washington_edit
