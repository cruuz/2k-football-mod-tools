"""The broadcast look of the call screen, the last play card, the pause menu, the play art on the field
(beta 81), the menus outside a game and the messages on the field (beta 82).

Eight pieces, each its own build option, so that one can be turned off without touching the others. A chosen piece that
cannot go on stops the build (mod_build._apply_broadcast_look). This module only knows how to put a piece on a disc and
how to read it back; what a piece draws is in its own module (``nfl2k5_playcall_look``, ``nfl2k5_last_play_look``, ``nfl2k5_pause_look``, ``nfl2k5_field_route_look``, ``nfl2k5_menu_look``, ``nfl2k5_caption_look``).

The first five are late owners of the 128 MB build's executable space, in the order of ``PIECES`` and behind every other
owner; the messages on the field and the marks at the
players are written over the old drawing and ask for no space; the audible panel stands behind
the areas of the menus. The call screen also rewrites three scenes of outer file 346, the audible panel one more and the marks at the players three, and the last play card three overlay scenes, every
one of them inside the bytes it already has. A piece is only ever written onto the untouched original of its places.
"""
from __future__ import annotations

from . import nfl2k5_audible_look as audible
from . import nfl2k5_caption_look as messages
from . import nfl2k5_player_marker_look as marker
from . import nfl2k5_field_route_look as field_art
from . import nfl2k5_last_play_look as last_play
from . import nfl2k5_menu_look as menus
from . import nfl2k5_menu_marks as marks
from . import nfl2k5_pause_look as pause
from . import nfl2k5_playcall_look as play_call
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

PIECES = ("play_call_look", "last_play_look", "pause_menu_look", "field_art_look", "menu_look", "field_message_look", "player_marker_look", "audible_panel_look")
LATE_PIECES = ("audible_panel_look",)     # installed behind the areas of the menus (LATE_OWNERS)
MODULES = dict(play_call_look=play_call, last_play_look=last_play, pause_menu_look=pause, field_art_look=field_art, menu_look=menus,
               field_message_look=messages, player_marker_look=marker, audible_panel_look=audible)
CAPTIONS = {
    "play_call_look": "Play call screen in the scorebar's look (experimental)",
    "last_play_look": "Last play card in the scorebar's look (experimental)",
    "pause_menu_look": "Pause menu in the scorebar's look (experimental)",
    "field_art_look": "Play art on the field: modern lines (experimental)",
    "menu_look": "Menus in the scorebar's look (experimental)",
    "field_message_look": "Messages on the field in the scorebar's look (experimental)",
    "player_marker_look": "Name, ring, energy bars and kick meter in the broadcast look (experimental)",
    "audible_panel_look": "Audible panel at the line in the scorebar's look (experimental)",
}
HELP_TEXTS = {
    "play_call_look": ("Formations, plays, defenses and Coach's Pick stand in one wide panel in the club's colour, with the game "
                       "still visible above it. Every play is drawn new from the game's own play data, with the faces of the "
                       "players it goes to. Buttons and menus work as before. Needs the 128 MB memory option."),
    "last_play_look": ("What happened on the last play stands on a small card in the upper left corner while you call the next "
                       "one, and the field fills the whole screen behind the menu instead of a small window. Needs the 128 MB memory option."),
    "pause_menu_look": ("The pause menu, its options and its questions use the same panel as the play call screen, with the team "
                        "stats beside the menu. Every entry keeps its place. Needs the 128 MB memory option."),
    "field_art_look": ("The routes you see on the field before the snap are thinner, with clear arrow points; the first read is "
                       "yellow and the rest carry the club's colour. Needs the 128 MB memory option."),
    "menu_look": ("The MyNFL schedule, lists, options, tables and question windows get the scorebar's look over the whole "
                  "picture, and a menu that still has its old art no longer stands between black bars. Every entry and value "
                  "stays as it was. Needs the 128 MB memory option and widescreen."),
    "field_message_look": ("Two Minute Warning, linebacker shifts, interceptions and the other short messages over the field stand on "
                           "a dark plate in the scorebar's look, and the game sound badge of 2004 no longer appears before the kickoff or "
                           "before the second half. Needs the 128 MB memory option and widescreen."),
    "player_marker_look": ("Your player has his name and a thin ring in his controller's colour at his feet, a man outside the "
                           "picture gets an arrow at its edge, and the energy bars and the kick meter with the wind are drawn in "
                           "the scorebar's look. Who gets one, the meter's timing and the wind stay the game's own. Goes on over "
                           "Kick meter (2026 ESPN style) too. Needs the 128 MB memory option and widescreen."),
    "audible_panel_look": ("When you call an audible, the panel shows the play as the play call screen draws it, with run or pass, the "
                           "player it goes to and the button that calls it, on offense and on defense. Every button works as before. "
                           "Takes the place of the audible panel's button legend. Needs the 128 MB memory option and widescreen."),
}
LEFT_OUT_64 = "It keeps its code in the extra executable sections of the 128 MB build. A 64 MB build keeps the original."
OUTER = 346
OWNER = "nfl2k5_broadcast_look"   # the one name in the reservation list; the pages keep their own names in the allocator


# b82: after the stadium title of the flight before a kickoff the game raises title row 0x1E, the badge "ESPN VIDEOGAMES GAME
# SOUND, FEATURING DOLBY DIGITAL" of 2004. 0x318510 does nothing else, and it leaves by the jump at 0x31851D when the presentation
# is over; with the messages on the field that jump is always taken. No voice line and no timer hangs on the row.
SOUND_BADGE = (0x318510, bytes.fromhex("81ec200f0000e85507e1ff85c0751a8d4c2400e8481dd7ff8d4c2400c74424481e000000e8b727d7ff81c4200f0000c3"))
BADGE_JUMP = 0x31851D          # 75 (jne) becomes EB (jmp)

# The flight before the second half is a script in the game's files. It raises the same badge (row 0x1E, or 0x1F with "Dolby Pro
# Logic II") through the script command at 0x2604D0, "raise this title row". The command sends every row it has no own drawing for
# to one common call (ja at 0x2604DE); that jump now passes through six filler bytes in front of the command, which let rows below
# 0x1E go on and return for the last two. The title table has 32 rows, so only the two badges stay down. The script goes on by
# itself: its wait counts only the titles that stand. Pinned are the 14 filler bytes and the whole command.
BADGE_COMMAND = (0x2604C2, bytes.fromhex("90" * 14 + "e8cbcae7ff8b484883c1ef83f9067738ff248d2005260050e893f4ffffe99ecde7ff50e8c8f6ffffe993cde7ff50e8bdf7ffffe988cde7ff50e8b2f9ffffe97dcde7ffe8e8fcffffe973cde7ff8d4900"))
BADGE_ROWS = ((0x2604C2, bytes.fromhex("83f90d7c51c3")),    # cmp ecx, 0xD (row 0x1E less 0x11); jl 0x260518, the common call; ret
              (0x2604DF, b"\xe2"))                            # ja 0x260518 becomes ja 0x2604C2


class BroadcastLookError(ValueError):
    pass


def _badge_command_new() -> bytes:
    va, old = BADGE_COMMAND
    new = bytearray(old)
    for at, data in BADGE_ROWS:
        new[at - va:at - va + len(data)] = data
    return bytes(new)


def sound_badge_status(payload: bytes) -> str:
    """retail / applied / previous / foreign: whether the sound badge still stands in the flights before the kickoff and before
    the second half. "previous": only the first is gone."""
    va, old = SOUND_BADGE
    at = BADGE_JUMP - va
    try:
        image = XbeImage(bytes(payload))
        first, second = image.read(va, len(old)), image.read(BADGE_COMMAND[0], len(BADGE_COMMAND[1]))
    except (ValueError, IndexError):
        return "foreign"
    one = {old: "retail", old[:at] + b"\xeb" + old[at + 1:]: "applied"}.get(first, "foreign")
    two = {BADGE_COMMAND[1]: "retail", _badge_command_new(): "applied"}.get(second, "foreign")
    return one if one == two else "previous" if (one, two) == ("applied", "retail") else "foreign"


def drop_sound_badge(payload: bytes, *, enabled: bool = True) -> bytes:
    """Leave the sound badge out of both flights. Off is identity."""
    state = sound_badge_status(payload) if enabled else "applied"
    if state == "applied":
        return payload
    if state not in ("retail", "previous"):
        raise BroadcastLookError("the sound badge's places have other changes")
    image, out = XbeImage(bytes(payload)), bytearray(payload)
    for va, data in ((BADGE_JUMP, b"\xeb"), *BADGE_ROWS):
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
    section = image.section(BADGE_JUMP)
    out[section.header + 36:section.header + 56] = messages._digest(out, section)
    return bytes(out)


def _messages_status(payload: bytes, widescreen: bool = True) -> str:
    """The messages and the sound badge together. "previous": a disc from before the badge was left out, or with only the first one gone."""
    state, badge = messages.status(bytes(payload), widescreen=widescreen), sound_badge_status(payload)
    if "foreign" in (state, badge):
        return "foreign"
    return state if state == badge else "previous" if state == "applied" and badge in ("retail", "previous") else "mixed"


def requests(piece: str) -> tuple:
    """What a piece asks of the 128 MB build's executable space."""
    if piece == "field_message_look":
        return ()                 # written over the old drawing
    return play_call.requests(heads=True, memory_mb=128) if piece == "play_call_look" else MODULES[piece].REQUESTS


REQUESTS = tuple(row for piece in PIECES for row in requests(piece))
REQUEST_OWNERS = tuple(MODULES[piece].OWNER for piece in PIECES if requests(piece))   # the allocator's names, in the order of LATE_OWNERS


def _archive(target, writable=False):
    from .nfl2k5_espn_wipes_boards import _outer_image
    return _outer_image()(target, writable=writable)


def _bundle(archive) -> tuple[int, bytes]:
    entry = archive.entries[OUTER]
    return entry.virtual_offset, archive.read(entry.virtual_offset, entry.size)


def _cards(archive) -> tuple[dict, dict]:
    places = {}
    for name, (index, at, size, _pin) in last_play.SCENES.items():
        entry = archive.entries[index]
        if at + size > entry.size:
            raise BroadcastLookError(f"{name}: the disc's file is too short")
        places[name] = entry.virtual_offset + at
    return places, {name: archive.read(places[name], last_play.SCENES[name][2]) for name in places}


def status(piece: str, target, payload: bytes, *, widescreen: bool = True) -> str:
    """retail / applied / mixed / foreign of one piece on a disc image whose executable is ``payload``."""
    try:
        if piece == "pause_menu_look":
            return pause.status(payload)
        if piece == "field_art_look":
            return field_art.status(payload)
        if piece == "field_message_look":
            return _messages_status(payload, widescreen)
        if piece == "menu_look":
            state = menus.status(payload)
            if state == "applied":
                with _archive(target) as archive:
                    if any(before != after for _at, before, after in marks.edits(archive)):
                        return "mixed"
            return state
        with _archive(target) as archive:
            if piece == "play_call_look":
                return play_call.status(payload, _bundle(archive)[1])
            if piece == "player_marker_look":
                return marker.status(payload, _bundle(archive)[1])
            if piece == "audible_panel_look":
                return audible.status(payload, _bundle(archive)[1])
            states = last_play._states(payload, _cards(archive)[1], widescreen)     # the card and the whole field behind it
            return "foreign" if "foreign" in states.values() else states["cards"] if states["cards"] == states["field"] else "mixed"
    except (OSError, ValueError, KeyError, IndexError):
        return "foreign"


def reserve(piece: str, payload: bytes) -> bytes:
    """The piece's place in the executable, behind every owner that is already there."""
    if not space.is_scaleout(payload):
        raise BroadcastLookError("it needs the extended executable space of the 128 MB build")
    have = {(row["owner"], row["kind"]) for row in space.layout(payload)["allocations"]}
    missing = tuple(row for row in requests(piece) if row[:2] not in have)
    return space.extend_scaleout(payload, missing)[0] if missing else payload


def apply_xbe(payload: bytes, piece: str, scenes=None, *, widescreen: bool = True) -> tuple[bytes, dict]:
    """One piece on the executable alone: ``(executable, receipt)``. ``scenes`` is what the piece also rewrites, outer file
    346 for the call screen and the audible panel and the three spans by name for the last play card; the receipt carries them back rewritten."""
    payload = reserve(piece, payload)
    if piece == "pause_menu_look":
        return pause.apply(payload, enabled=True, widescreen=widescreen), {"scenes": None}
    if piece == "field_art_look":
        return field_art.apply(payload, enabled=True)[0], {"scenes": None}
    if piece == "menu_look":
        if not widescreen:
            raise BroadcastLookError("it is drawn for widescreen only so far")
        return menus.apply(payload, enabled=True)[0], {"scenes": None}
    if piece == "field_message_look":
        if not widescreen:
            raise BroadcastLookError("it is drawn for widescreen only so far")
        return drop_sound_badge(messages.apply_parts(bytes(payload), captions=True)), {"scenes": None}
    if piece in ("play_call_look", "player_marker_look", "audible_panel_look"):
        if piece == "play_call_look":
            payload, new = play_call.apply(payload, scenes, enabled=True, heads=True, memory_mb=128)
        elif not widescreen:
            raise BroadcastLookError("it is drawn for widescreen only so far")
        elif piece == "player_marker_look":
            payload, new = marker.apply(payload, scenes)
        else:
            payload, new = audible.apply(payload, scenes, enabled=True)
        if len(new) != len(scenes):
            raise BroadcastLookError("the scenes would no longer fit")
        return payload, {"scenes": new}
    payload, new = last_play.apply_parts(payload, scenes, cards=True, field=True, widescreen=widescreen)
    return payload, {"scenes": new}


def apply(piece: str, target, payload: bytes, write_xbe, *, widescreen: bool = True) -> dict:
    """Put one piece on the disc image. ``write_xbe(payload)`` stores the executable. The caller stops the
    build on a failure; scenes are written last, so an executable that does not fit leaves them alone. Returns the step's receipt."""
    state = status(piece, target, payload, widescreen=widescreen)
    if state == "applied":
        return {"state": "applied", "changed": False, "code_bytes": 0, "scene_bytes": 0}
    if state != "retail" and state != "previous":
        raise BroadcastLookError(f"this disc has other changes in the same place ({state})")
    places, scenes = {}, None
    if piece in ("play_call_look", "last_play_look", "player_marker_look", "audible_panel_look"):
        with _archive(target) as archive:
            if piece != "last_play_look":
                places, scenes = _bundle(archive)
            else:
                places, scenes = _cards(archive)
    built, receipt = apply_xbe(payload, piece, scenes, widescreen=widescreen)
    new, edits = receipt["scenes"], []
    if piece in ("play_call_look", "player_marker_look", "audible_panel_look"):
        edits = [(places + i, new[i:i + 65536]) for i in range(0, len(new), 65536) if new[i:i + 65536] != scenes[i:i + 65536]]
    elif piece == "last_play_look":
        edits = [(places[name], new[name]) for name in places if new[name] != scenes[name]]
    elif piece == "menu_look":
        with _archive(target) as archive:
            edits = [(at, after) for at, before, after in marks.edits(archive) if before != after]
    write_xbe(built)
    if edits:
        with _archive(target, writable=True) as archive:
            for at, data in edits:
                archive.write(at, data)
    if status(piece, target, built, widescreen=widescreen) != "applied":
        raise BroadcastLookError("it did not read back as written")
    return {"state": "applied", "changed": True, "code_bytes": len(built) - len(payload), "scene_bytes": sum(len(data) for _at, data in edits)}


def reservations(payload: bytes) -> list[dict]:
    """Every place of the executable the installed pieces own, for the reservation list (their pages are the allocator's rows)."""
    rows = {row["owner"]: row["va"] for row in reversed(space.layout(payload)["allocations"]) if row["kind"] == "code"} if space.status(payload) == "applied" else {}
    out = []

    def add(piece, places):
        out.extend(dict(owner=OWNER, piece=piece, start=hex(va), end=hex(va + size), size=size, basis="full owner site") for va, size in places)

    if play_call.OWNER in rows:
        add("play_call_look", [(va, len(old)) for va, old, _new in play_call.program(rows[play_call.OWNER])])
    if last_play.OWNER in rows:
        add("last_play_look", [(va, len(after)) for va, (_pin, after) in {**last_play.program(rows[last_play.OWNER]), **last_play.PREVIEW}.items()])
    if pause.OWNER in rows:
        add("pause_menu_look", [(va, len(old)) for _name, va, old, _new in pause._hooks(rows[pause.OWNER])])
    if field_art.OWNER in rows:
        add("field_art_look", [(va, len(old)) for _name, va, old, _new in field_art.sites(rows[field_art.OWNER])])
    if menus.OWNER in rows:
        add("menu_look", [(va, len(old)) for _name, va, old, _new in (*menus.hooks(rows[menus.OWNER]), *menus.main_menu_hooks(rows[menus.OWNER]))])
    if audible.OWNER in rows:
        add("audible_panel_look", [(va, 5) for va in audible.places(payload)])
    if messages.status(bytes(payload)) == "applied":
        add("field_message_look", [(va, len(new)) for va, new in messages.program().items()])
        badge = sound_badge_status(payload)
        if badge in ("applied", "previous"):
            add("field_message_look", [(BADGE_JUMP, 1)])
        if badge == "applied":
            add("field_message_look", [(va, len(data)) for va, data in BADGE_ROWS])
    if marker.status(bytes(payload)) == "applied":
        add("player_marker_look", marker.places())
    return out


__all__ = ["CAPTIONS", "HELP_TEXTS", "LEFT_OUT_64", "PIECES", "REQUESTS", "REQUEST_OWNERS", "BroadcastLookError", "apply", "apply_xbe", "drop_sound_badge", "requests", "reservations", "reserve",
           "sound_badge_status", "status"]
