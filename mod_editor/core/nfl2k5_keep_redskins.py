"""Keep Washington's retail Redskins identity (b81 stream-redskins W4, Noah 12/3).

The 2026 conversion renames the retail Washington Redskins to the Commanders and repaints their menu colours,
artwork, stadium and booth lines. This option, ``BuildPlan.keep_washington_redskins`` (default False), leaves every
one of those layers at retail while the other clubs still take their 2026 names and art.

The identifiers are stable across rosters: the main ROST's team index 25, its asset code ``29`` (two characters,
never a substring: San Francisco's p8 resource is ``3829``), the uniform selectors ``29H0``/``29A0`` and their
alternates ``29H9``/``29A9``, the stadium prefix ``s29`` and the menu colour row keyed by code ``29``.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

WASHINGTON_TEAM_INDEX = 25
WASHINGTON_ASSET_CODE = "29"
WASHINGTON_UNIFORM_SELECTORS = ("29H0", "29A0", "29H9", "29A9")
WASHINGTON_VENUE = "s29"
WASHINGTON_NICKNAME = "REDSKINS"
DEFAULT_NICKNAME = "COMMANDERS"

#: The league-project kinds whose asset_code is the club's. Portraits and faces are a person, not the club identity;
#: uniform_equipment_texture rows name a texture set, not a team.
PROJECT_KINDS = frozenset({"live_number_nameplate", "team_select", "live_helmet", "torso", "sleeve", "pants"})
#: P8 textures whose resource or name carries Washington's mark. ``p8:3829`` is San Francisco and stays.
PROJECT_P8_PREFIXES = ("p8:3859:", "p8:4176:", "p8:3096:29_flipchip", "p8:3102:logo_29_",
                       "p8:3103:logo_s29_", "p8:3103:mini_h29_", "p8:3103:mini_a29_", "p8:53:29_teamlogo_",
                       "p8:29:")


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
    return isinstance(asset_id, str) and any(asset_id.startswith(prefix) for prefix in PROJECT_P8_PREFIXES)


def filter_project_edits(edits: Iterable[Any], *, keep_washington: bool) -> list[Any]:
    """The project edits a build writes: unchanged unless the option is on, which drops Washington's identity."""
    rows = list(edits)
    if not keep_washington:
        return rows
    return [edit for edit in rows if not is_washington_edit(edit)]


def plan_edit_filter(plan: Any) -> Callable[[dict], bool] | None:
    """The filter the build service needs for this plan, or None when Washington is converted as usual."""
    return is_washington_edit if getattr(plan, "keep_washington_redskins", False) else None

