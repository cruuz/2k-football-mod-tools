"""Which roster a disc is made with, and whether the rest of SOFTDRINK 2K28 fits it.

Hotfix 81.2 (GreenBayPayton, 1/1/2027): the Build page has one place for a roster file. SOFTDRINK 2K28 puts its 2026 roster
there; an export from the Rosters page, made on the original disc's 2004 roster, silently took its place. The league artwork
still put 2026 faces over the 2004 men's, and the build stopped after ten minutes at "moment scans: the target ids are
foreign", after Check my project had passed. Everything here answers from the files alone, before anything is built.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import functools
import json
from pathlib import Path
from typing import Any

#: The original disc's main roster (the body of outer resource 5), which every 2004-based export names as its source.
RETAIL_BODY_SHA256 = "b1164eeed262988dc97d840ba59f6274c1f5d4505249474e4cafd4e322d9f7ae"
SOFTDRINK, OLD, OTHER = "softdrink", "2004", "other"
EDITS_SCHEMA = "2k5_mod_studio_roster_edits/v1"

#: {head id a moment or classic team's man is copied to: the original disc's player who uses it} (nfl2k5_moment_scans.json
#: against the original roster; the one id missing here, 544, is used by nobody).
_OLD_OWNERS = {
    36: 457, 57: 1726, 322: 1859, 391: 1738, 407: 868, 411: 1453, 413: 1842, 557: 436, 600: 1860, 694: 1695, 848: 731, 859: 492,
    873: 327, 883: 767, 908: 1710, 1157: 1919, 1345: 1166, 1425: 722, 1441: 946, 1770: 717, 1909: 60, 1932: 1924, 1953: 566, 2009: 1619,
    2098: 394, 2101: 266, 2708: 1042, 2713: 1254, 2733: 736, 2774: 1051, 2790: 1777, 2792: 1637, 3006: 1257, 3041: 160, 3042: 1930, 3061: 1484,
    3082: 1752, 3091: 129, 3177: 1931, 3193: 164, 3559: 78, 3641: 35, 5071: 619, 5200: 350, 6425: 53}


def kind_of(document: Mapping[str, Any]) -> str:
    """What a roster-edits document is: SOFTDRINK 2K28's whole 2026 roster, changes to the 2004 one, or another disc's."""
    if "roster_refresh" in document:
        return SOFTDRINK
    return OLD if document.get("source_body_sha256") == RETAIL_BODY_SHA256 else OTHER


def words_for(path: str, document: Mapping[str, Any], *, disc_state: str = "retail") -> str:
    """One line for the Build page: the roster this disc will have."""
    if not path:
        return ("The original 2004 roster." if disc_state == "retail" else "The roster that is already on your disc.")
    name = Path(path).name
    if not document:
        return f"{name}, which could not be read."
    if kind_of(document) == SOFTDRINK:
        as_of = str((document.get("roster_refresh") or {}).get("as_of") or "")
        return "SOFTDRINK 2K28's 2026 roster" + (f" (as of {as_of})." if as_of else ".")
    count = len(document.get("edits") or ())
    base = "the original 2004 roster" if kind_of(document) == OLD else "another disc's roster"
    return f"Your file {name}: {base} with changes to {count:,} player{'' if count == 1 else 's'}."


# ------------------------------------------------------------------ do the faces fit the roster
def needs_old_faces(plan: Any) -> bool:
    """Whether this build copies 2004 head scans for the NFL Moments or the classic teams (mod_build, step moment_scans)."""
    return bool(getattr(plan, "espn25_rosters", False) or getattr(plan, "espn25_more_moments", False)
                or (getattr(plan, "classic_teams", False) and getattr(plan, "historic_teams_quick_game", False)))


def replaced_heads(edits: Iterable[Mapping[str, Any]]) -> tuple[frozenset[int], frozenset[int]]:
    """(face ids, portrait ids) that a project's artwork replaces."""
    faces, portraits = set(), set()
    for edit in edits:
        kind = edit.get("kind")
        try:
            if kind == "live_face" and edit.get("family", "f") == "f":
                faces.add(int(edit["face_id"]))
            elif kind == "player_portrait":
                portraits.add(int(edit["portrait_id"]))
        except (KeyError, TypeError, ValueError):
            continue
    return frozenset(faces), frozenset(portraits)


@functools.lru_cache(maxsize=2)
def _heads_of_file(path: str, _stamp: tuple) -> tuple[frozenset[int], frozenset[int]]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return replaced_heads(row for row in document.get("edits") or () if isinstance(row, Mapping))


def heads_of_project(path: str | Path) -> tuple[frozenset[int], frozenset[int]]:
    """``replaced_heads`` of a league project file, read again only when the file changed; nothing when it can't be read."""
    try:
        info = Path(path).stat()
        return _heads_of_file(str(path), (info.st_size, info.st_mtime_ns))
    except (OSError, ValueError):
        return frozenset(), frozenset()


def photos_after(document: Mapping[str, Any]) -> frozenset[int]:
    """The reserved head ids the original roster still uses once ``document``'s changes are in it."""
    photos = {index: slot for slot, index in _OLD_OWNERS.items()}
    used = set(photos.values())
    for edit in document.get("edits") or ():
        photo = (edit.get("fields") or {}).get("photo_id")
        if photo is not None and edit.get("pool", "primary") == "primary" and edit.get("index") in photos:
            used.discard(photos[edit["index"]])
            photos[edit["index"]] = int(photo)
    return frozenset(used | (set(photos.values()) & set(_OLD_OWNERS)))


def faces_without_a_place(photos: Iterable[int], heads: tuple[frozenset[int], frozenset[int]]) -> list[str]:
    """The men of the NFL Moments and classic teams whose 2004 face would be lost: the roster still uses the head id their
    scan is copied to, and the artwork replaces their own. The step moment_scans stops a build at the first of them."""
    from . import nfl2k5_moment_scans as scans
    used, (faces, portraits) = frozenset(photos), heads
    return [row["name"] for row in scans.load() if row["slot"] in used
            and row["retail"] in (portraits if row["shape"] == "portrait" else faces)]


def roster_problem(plan: Any, document: Mapping[str, Any], heads: tuple[frozenset[int], frozenset[int]],
                   photos: Iterable[int] | None = None) -> str:
    """Why this roster can't be built with this artwork, and what to press; "" when it can.

    ``photos``: the head ids of the finished main roster when they are known (the start of a build reads the disc);
    None: the original roster with the document's changes."""
    if not needs_old_faces(plan) or kind_of(document) == SOFTDRINK and photos is None:
        return ""
    lost = faces_without_a_place(photos_after(document) if photos is None else photos, heads)
    if not lost:
        return ""
    path = getattr(plan, "roster_edits", "")
    whose = (f"Your roster file {Path(path).name} is built on the 2004 roster" if path else
             "This disc would keep the 2004 roster, because no roster file is chosen")
    return (f"{whose}, but SOFTDRINK 2K28's artwork puts 2026 players' faces over {len(lost)} of its men. The build would stop. "
            "Press \"Use SOFTDRINK's 2026 roster\", or untick \"Include SOFTDRINK league artwork\" to build your own roster "
            "without our art.")


def check_before_build(plan: Any, edits: Iterable[Mapping[str, Any]], progress=None) -> None:
    """The same question at the start of a build, answered from the disc itself: any disc, any roster file."""
    if not needs_old_faces(plan):
        return
    heads = replaced_heads(edits)
    if not (heads[0] or heads[1]):
        return
    from . import nfl2k5_roster_records as rr
    document = rr.read_edits(Path(plan.roster_edits)) if plan.roster_edits else {}
    if kind_of(document) == SOFTDRINK:
        return              # its men have their own ids; the finished roster is checked again at the step itself
    (progress or (lambda *_: None))("Checking that the faces fit the roster", 0, 0)
    roster = rr.load_image(plan.source)
    body = bytes(roster.original)
    if document:
        body, _receipt = rr.apply_body(body, {key: value for key, value in document.items() if key != "appearance_assets"})
    photos = frozenset(player.record.values["photo_id"] for player in rr.RosterDocument(body).players)
    problem = roster_problem(plan, document, heads, photos)
    if problem:
        raise ValueError(problem)
