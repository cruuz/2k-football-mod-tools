"""The areas of the menus outside a game (beta 82): one list for everything the build, the Studio and the checks need.

Every area is a build option of its own, on in the recommended 128 MB build (mod_build.MENUS_ON). It goes in whole or the build stops with a plain sentence; off
leaves the disc byte for byte as it was. The areas are drawn for the 16:9 picture and the 128 MB build. With anything else
the game's own pages stay.

The order of ``AREAS`` is the order of LATE_OWNERS and of the build. ``underlying_view`` gives other owners the executable
with the game's own bytes in every place that an installed area holds exactly, so that their own checks stay as strict as
they were."""
from __future__ import annotations

from functools import lru_cache
import struct
from typing import NamedTuple

from . import nfl2k5_create_pages as create
from . import nfl2k5_game_ticker as scores
from . import nfl2k5_gamecast_live as gamecast
from . import nfl2k5_loading_show as loading
from . import nfl2k5_moments_look as moments
from . import nfl2k5_mynfl_pages as mynfl
from . import nfl2k5_player_card as card
from . import nfl2k5_manual_text as manual
from . import nfl2k5_player_trophies as trophies
from . import nfl2k5_controller_assign as assign
from . import nfl2k5_fantasy_leaders as fantasy
from . import nfl2k5_team_select as select
from . import nfl2k5_profile_pages as profile
from . import nfl2k5_rest_pages as rest
from . import nfl2k5_roster_table as tables
from . import nfl2k5_sharp_helmets as helmets
from . import nfl2k5_sportscenter_look as sportscenter
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage


class MenuAreaError(ValueError):
    pass


class Area(NamedTuple):
    key: str          # the build option
    module: object
    label: str        # in step lists and messages
    caption: str      # in the Studio
    help: str
    program: bool = True   # writes the executable through the 128 MB build's planner


_NEEDS = " Needs the 128 MB memory option and widescreen."
AREAS = (
    Area("gamecast_live", gamecast, "GameCast Live and Play By Play", "GameCast Live and Play By Play in the scorebar's look (experimental)",
         "The live page of another game and its play by play fill the whole picture, with the field, the drive and the teams' "
         "colours. Scores, plays and buttons are the game's own." + _NEEDS),
    Area("roster_table", tables, "Rosters, contracts and trades as wide tables", "Rosters, contracts, free agents and trades as wide tables (experimental)",
         "The lists of players show every rating, age, contract and need side by side across the whole picture, with the picked "
         "player beside them. Sorting and every action stay." + _NEEDS),
    Area("mynfl_pages", mynfl, "MyNFL pages in the broadcast look", "MyNFL pages in the scorebar's look (experimental)", mynfl.HELP_TEXT),
    Area("create_pages", create, "Create a player and a team", "Create a player and a team in the scorebar's look (experimental)",
         "The pages that make or change a player or a team fill the whole picture, with the player or the team's logo beside "
         "the rows. Every row and value is the game's own." + _NEEDS),
    Area("player_card_look", card, "Player card", "Player card in the scorebar's look (experimental)",
         "The card of a player opens as a full page: photo, ratings, this season and his career." + _NEEDS),
    Area("moments_look", moments, "NFL Moments pages with photos", moments.BUILD_CAPTION, moments.HELP_TEXT),
    Area("league_scores_look", scores, "Scores around the league under the scorebar", "Scores around the league under the scorebar (experimental)",
         "In MyNFL games a strip slides in below the scorebar as the teams walk to the line: the week's other scores with each "
         "team's record and the best player, your division, injuries and your next game. After a round it rests for eight "
         "plays, and it stays away in the last two minutes of a half and in overtime." + _NEEDS),
    Area("loading_show", loading, "Loading pages and the camera behind them", "Loading pages in the scorebar's look (experimental)",
         "The way into a game shows both teams, their records and leaders over the whole picture, and the first load gets a new "
         "picture." + _NEEDS),
    Area("sportscenter_look", sportscenter, "SportsCenter in the broadcast look", "SportsCenter in the scorebar's look (experimental)",
         "SportsCenter's cards, tables and studio in the look of the scorebar. The show itself is the game's own." + _NEEDS, program=False),
    Area("rest_pages", rest, "Playoff Tree, awards and plain pages", "Playoff Tree, awards and plain pages in the scorebar's look (experimental)",
         "The Playoff Tree, which now has a way in, the awards, the rookie card, the player lineup, the fantasy draft, the "
         "league and controller setup and the picture before kickoff fill the whole screen. The clubs' logos on the disc get the "
         "Super Bowl marks of the seasons ahead." + _NEEDS),
    Area("profile_pages", profile, "VIP and Coach Profile", "VIP and Coach Profile in the scorebar's look (experimental)", profile.HELP_TEXT),
    Area("controller_assign", assign, "Controller Assign", assign.BUILD_CAPTION, assign.HELP_TEXT),
    Area("fantasy_leaders", fantasy, "Fantasy Leaders on ESPN.com", fantasy.BUILD_CAPTION, fantasy.HELP_TEXT),
    Area("team_select", select, "Team Select", select.BUILD_CAPTION, select.HELP_TEXT),
)
KEYS = tuple(area.key for area in AREAS)
BY_KEY = {area.key: area for area in AREAS}
REQUESTS = tuple(row for area in AREAS if area.program for row in area.module.REQUESTS)
LEFT_OUT_64 = "It keeps its code in the extra executable sections of the 128 MB build. A 64 MB build keeps the original pages."
OWNER_KEYS = {row[0]: area.key for area in AREAS if area.program for row in area.module.REQUESTS}


HELMETS = ("loading_show", "sportscenter_look")      # they show the shared helmet pictures large: either brings the sharp ones


def _word(value):
    return struct.pack("<I", value & 0xFFFFFFFF)


def _read(image):
    return lambda va: struct.unpack("<I", image.read(va, 4))[0]


def _of_mynfl(payload, base):
    ours, theirs = mynfl._ours(payload, base), mynfl._theirs(payload)
    return [(mynfl.SLOT, _word(mynfl._old_draw(payload)), _word(base + mynfl.built.LABELS["phone_draw"])),
            (mynfl.STRIP, mynfl.RETAIL_STRIP, mynfl._strip_jump(base)), *((va, _word(theirs[va]), _word(ours[va])) for va in ours)]


def _of_create(payload, base):
    image = XbeImage(payload)
    words = create.edits(create._original(image, base), {name: base + at for name, at in create.LABELS.items()})
    return [(va, _word(old), _word(new)) for va, old, new in words] + [row[1:] for row in create._jumps(base)] + [create.FREE_FOR_TEAMS]


def _of_tables(payload, _base):
    return [(va, _word(old), _word(new)) for va, old, new in tables._wanted(payload, 2026)[2]]


def _of_moments(_payload, base):
    return [*((va, _word(old), _word(base + moments.LABELS[entry])) for va, old, entry in moments.POINTERS),
            *((va, old, moments._call(base, va, entry)) for va, old, entry in moments.CALLS), *moments.IN_PLACE]


_ROWS = {
    "gamecast_live": lambda _payload, base: [row[1:] for row in gamecast.hooks(base)],
    "roster_table": _of_tables,
    "mynfl_pages": _of_mynfl,
    "create_pages": _of_create,
    "player_card_look": lambda _payload, base: [row[1:] for row in card._sites({name: base + at for name, at in card.LABELS.items()})],
    "moments_look": _of_moments,
    "league_scores_look": lambda _payload, base: list(scores.program(base)),
    "loading_show": lambda _payload, base: [row[1:] for row in loading.edits(base)],
    # MyCareer's row is read from its place itself: MyCareer's own check reads beneath the areas (underlying_view) and would come back here for ever
    "rest_pages": lambda payload, base: [row[1:] for row in rest._edits(base, rest.pages_of(payload), XbeImage(payload).read(rest.CAREER_LOOK[0], 1) == b"\xe9")],
    "profile_pages": lambda payload, base: profile.places(payload, base)
    + (trophies.places(payload) if trophies.program_status(payload) == "applied" else []),      # not on a disc with another roster
    "controller_assign": lambda _payload, base: [row[1:] for row in assign.hooks(base)],
    "fantasy_leaders": lambda payload, _base: fantasy.places(payload),
    "team_select": lambda payload, base: [row[1:] for row in select.hooks(base, select.XbeImage(payload))],
}


def places(payload, key):
    """[(address, the bytes before us, ours)] of one area where the executable has room for it, else []."""
    if key not in _ROWS or not space.is_scaleout(payload):
        return []
    owner = BY_KEY[key].module.OWNER
    base = next((row["va"] for row in space.layout(payload)["allocations"] if (row["owner"], row["kind"]) == (owner, "code")), None)
    return [] if base is None else _ROWS[key](payload, base)


@lru_cache(maxsize=2)
def _beneath(payload):
    from .nfl2k5_bump_strength import _sections, section_digest
    image, back = XbeImage(payload), {}
    for key in reversed(tuple(_ROWS)):
        try:
            rows = places(payload, key)
        except (ValueError, KeyError, IndexError, TypeError, struct.error):
            continue                                                 # not exactly ours: the others' checks see it as it is
        back.update((va, before) for va, before, after in rows if before != after and image.read(va, len(after)) == after)
    if not back:
        return payload
    for row in space.layout(payload)["allocations"]:                 # a page inside another owner's program: with its seal
        inside = {va: before for va, before in back.items() if row["va"] <= va < row["va"] + row["size"]}
        if inside:
            was = image.read(row["va"], row["size"])
            now = bytearray(was)
            for va, before in inside.items():
                now[va - row["va"]:va - row["va"] + len(before)] = before
                del back[va]
            payload, _ = space.install_code(payload, row["owner"], bytes(now), previous=was)
    image, out = XbeImage(payload), bytearray(payload)
    for va, before in back.items():
        at = image.offset(va, len(before))
        out[at:at + len(before)] = before
    for section in _sections(payload):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in back):
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(out, section)
    return bytes(out)


def underlying_view(payload):
    """The executable as it was before the areas, for the checks of the owners below. Only bytes that are exactly ours turn back."""
    payload = bytes(payload)
    return _beneath(payload) if space.is_scaleout(payload) else payload


def reservations(payload):
    """Every place of the original program that an installed area owns. A word that an area puts into another module's own page
    (Team Select into the 2-Minute Drill's copy of a page record) stays that page's: a page has one owner in the inventory."""
    pages = space.layout(payload)["allocations"] if space.is_scaleout(payload) else []
    there = {row["owner"] for row in pages}
    foreign = lambda owner, va: any(row["owner"] != owner and row["va"] <= va < row["va"] + row["size"] for row in pages)
    return [dict(owner=area.module.OWNER, start=hex(va), end=hex(va + len(before)), size=len(before), basis=f"place of the option {area.key}")
            for area in AREAS if area.program and area.module.OWNER in there and area.module.status(payload) == "applied"
            for va, before, after in places(payload, area.key) if before != after and not foreign(area.module.OWNER, va)]


def _small_mark(archive):
    """What is still to write for the silver rim of the small Panthers mark, which the strip of scores shows on black."""
    from . import nfl2k5_menu_marks as marks
    return [(at, after) for (_file, _name, size, _rim), (at, before, after) in zip(marks.PLACES, marks.edits(archive)) if size == 64 and before != after]


def _archive(target, writable=False):
    from .nfl2k5_espn_wipes_boards import _outer_image
    return _outer_image()(target, writable=writable)


def status(key, target, payload):
    """retail / applied / mixed / foreign of one area on a disc whose executable is ``payload``."""
    area = BY_KEY[key]
    try:
        states = {area.module.status(payload)} if area.program else set()
        if key in ("moments_look", "loading_show", "sportscenter_look", "rest_pages"):
            states.add(area.module.image_status(target))
        elif key == "league_scores_look" and states == {"applied"}:
            with _archive(target) as archive:
                states |= {"mixed"} if _small_mark(archive) else set()
        elif key == "profile_pages" and states == {"applied"}:
            if manual.image_status(target, payload) != "applied" or trophies.status(target, payload) not in ("applied", "left_out"):
                states = {"mixed"}
        if key in HELMETS and states == {"applied"} and helmets.image_status(target) == "retail":
            states = {"mixed"}
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"
    return "foreign" if "foreign" in states else states.pop() if len(states) == 1 else "mixed"


def _overlaps(payload, built, key):
    """Places of this area that another installed area changes too."""
    mine = places(built, key)
    return [(hex(va), other) for other in _ROWS if other != key and BY_KEY[other].module.status(payload) == "applied"
            for at, old, _new in places(payload, other) for va, before, _after in mine if va < at + len(old) and at < va + len(before)]


def apply_xbe(payload, key):
    """One area on the executable alone: ``(executable, receipt)``."""
    module = BY_KEY[key].module
    out = module.apply(payload) if module in (mynfl, profile) else module.apply(payload, enabled=True)
    built, receipt = out if isinstance(out, tuple) else (out, {"state": "applied", "changed": out != payload})
    shared = _overlaps(payload, built, key)
    if shared:
        raise MenuAreaError(f"it would change places of another area ({', '.join(f'{va} {other}' for va, other in shared[:3])})")
    return built, receipt


def apply(key, target, payload, write_xbe, *, source, widescreen, memory_mb):
    """Put one area on the build's own output. Returns the step's receipt; every refusal is one plain reason."""
    if memory_mb != 128:
        raise MenuAreaError("it needs the 128 MB memory option")
    if not widescreen:
        raise MenuAreaError("it needs the widescreen picture (16:9)")
    area, state = BY_KEY[key], status(key, target, payload)
    if state == "applied":
        return {"state": "applied", "changed": False}
    if state == "foreign":
        raise MenuAreaError("this disc has other changes in the same places")
    receipt = {}
    if area.program:
        built, receipt = apply_xbe(payload, key)
        write_xbe(built)
    if key in ("moments_look", "loading_show", "rest_pages"):
        receipt = {**receipt, "disc": area.module.apply_to_image(target)}
    elif key == "profile_pages":
        receipt = {**receipt, "manual": manual.apply_to_image(target, built), "trophies": trophies.install(target, built, write_xbe)}
    elif key == "sportscenter_look":
        receipt = area.module.apply_to_image(target, source=source, widescreen=True)
    elif key == "league_scores_look":
        with _archive(target, writable=True) as archive:
            for at, data in _small_mark(archive):
                archive.write(at, data)
    if key in HELMETS:
        receipt = {**receipt, "helmets": helmets.apply_to_image(target)}
    return {k: v for k, v in receipt.items() if k not in ("step", "reservations")} | {"state": "applied"}


__all__ = ["AREAS", "KEYS", "BY_KEY", "OWNER_KEYS", "REQUESTS", "LEFT_OUT_64", "Area", "MenuAreaError", "apply", "apply_xbe", "places", "reservations", "status", "underlying_view"]
