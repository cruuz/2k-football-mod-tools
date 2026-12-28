"""The VIP and Coach Profile in the look of the full screen menus. Build only, off by default, 128 MB builds. EXPERIMENTAL.

All eleven pages of a VIP's profile (five for a guest), the four of a coach, and the way there: VIP, Manage VIP, Select
Profile and the Stat Book. With them Celebrations, the Sound Test and, where the Crib
is only the trophy room, the whole Trophy Room. Game Registration became GET THE MOD, the Xbox Live sign-in ONLINE, COMING SOON,
the notebook of the Game Manual a page (manual.h). The game works the numbers out, turns the
pages (left and right trigger) and goes back as before; our code only draws. No save changes.
Two more definitions of the old profile (0x574D70, 0x574EE8) stand in no list and are opened by nothing: left alone.

The compiled code comes from tools/profile_pages.
"""
from __future__ import annotations

from base64 import b85decode
import hashlib
import struct
import zlib

from . import nfl2k5_profile_pages_code as built
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_profile_pages"
BUILD_CAPTION = "VIP and Coach Profile in the broadcast look"
HELP_TEXT = ("VIP, Manage VIP, Stat Book and every page of the VIP Profile and the Coach Profile as full pages in the look of the scorebar: habits as charts, rushing and "
             "passing on a field, the VIP next to the NFL's 2025 averages. The numbers, the pages and the buttons stay the game's own. "
             "Game Registration becomes GET THE MOD, the three old films say 2004, Xbox Live becomes ONLINE: COMING SOON, Credits names everybody who made this version, the Game Manual reads like every other page. "
             "Needs the 128 MB memory option and the widescreen picture. Experimental.")
CODE_SIZE = 0x15000                   # a place with room: a correction does not move the areas behind it
STATE_SIZE = (built.STATE_SIZE + 15) & -16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
PROFILE = 0xF3DA0                     # the original's page function
VIP = (0x572A38, 0x572BB0, 0x572D28, 0x572EA0, 0x573018, 0x573190, 0x573308, 0x573480, 0x5735F8, 0x573770, 0x5738E8)
COACH = (0x573AB0, 0x573BD8, 0x573D00, 0x573E28)
# {place in a page's definition: (the original's function, ours)}
PAGES = {page + 8: (PROFILE, "profile_page") for page in VIP + COACH}
# The way there: VIP and Manage VIP are lists of rows, Select Profile and the Stat Book are tables. Cursor, rows and buttons stay the game's.
ROWS, TABLES = 0xF3E90, 0xF40F0
WAY = {0x574BF8: (ROWS, "vip_rows"), 0x574AF8: (ROWS, "vip_rows"), 0x5745F8: (TABLES, "vip_tables"), 0x5747E0: (TABLES, "vip_tables")}
PAGES |= {page + 8: row for page, row in WAY.items()}
CELEBRATIONS, SOUND_TEST, ONLINE, REGISTRATION, MANUAL = 0x5755A4, 0x52BFA0, 0x525FCC, 0x5406D8, 0x5840D8
MORE = {CELEBRATIONS: (TABLES, "vip_tables"), SOUND_TEST: (PROFILE, "profile_page"), ONLINE: (PROFILE, "profile_page"), REGISTRATION: (PROFILE, "profile_page"),
        MANUAL: (PROFILE, "profile_page")}
PAGES |= {page + 8: row for page, row in MORE.items()}
# Extras, the row Credits under GET THE MOD: it opens our own page of who made this version (its words: tools/profile_pages/credits.txt). The
# original's credits stay whole, X on our page opens them and B leads back.
CREDITS_ROW, OLD_CREDITS = 0x540840, 0x583950
PAGES[CREDITS_ROW + 8] = (OLD_CREDITS, "credits_def")
# Entries in these pages' own action lists that draw what our solid page covers or repeats: 8 writes the old title again (0x34FC40,
# 0x34FD20), 9 draws the club's wallpaper (0x6C080), 660,000 instructions a picture that nobody sees. They get a
# message nobody sends (the order here is the lists' own). ONLINE loses its whole list: it asked about unsaved data, loaded online.iff,
# signed in and led to every page behind it. Every list is found through its page's definition and belongs to that page alone.
SILENT, NOBODY = dict.fromkeys(VIP + COACH, (9, 8)) | {ONLINE: (6, 7, 1, 2), MANUAL: (7,)}, 0x7F
# What the pages call or stand on and nobody else changes: address, size, SHA-256.
GUARDS = (
    (0x34E7B0, 0x142F, "39fe917e0dcfe7779d0897a002092270d41b09ad152ace1717d7c27e7c18e4fd"),   # works out the habits when a page opens
    (0x34FC00, 0x39, "18263409f88333e9c20919b284a41bc90a1ed2000ad4f56e55e008d9c370a07a"),        # one picture of a VIP page: the triggers turn it
    (0x24A710, 0x500, "1e708094fc467d55598108e2eaadd986492d43bcef23a91e7fd9952c996a9133"),        # the box of something reached: its times and its way in and out (our jump stands behind it)
    (0x34FD30, 0x23, "9245dae0a4aefe9f8e31f6ab6498046054f407ad8fe2d523aa6f73efd29ad546"),       # the same for a coach
    (0x275b8c, 0x3a, "876ed8924953e4a7f0d5308f7450a9ef82605beff181fe5b239ab001c669f960"),        # the camera of the room, up to its switch
    (0x275d0a, 0x20e, "5fc3f0d94e686c572896176faa96af9d860b9c0e772d2b1b19c7347bce34dba2"),       # draws the parts of the Crib, behind our call
    (0x273093, 0x73, "d8c41539073b443ec888cb27e9030495efbf8bf744b174da3b8d62096977e438"),        # the trophy that turns, up to its camera
    (0x27310b, 0xd4, "7399bf2207cd09a7313a1b082adc27e7d76d7d99fe979107db63108076ce4b5b"),        # and behind it
)
# The box that slides in when a VIP reached something (a milestone, credits at the end of a game): its draw function goes to
# ours. Its words, its time and its way in and out stay the game's (0x24A710 to 0x24AC0F).
BOX, BOX_BEFORE = 0x24AC10, bytes.fromhex("558bec83e4")
# "Hey VIP1, you've got a phone call. Head to your Crib ...": where the trophy room is all that is left of the Crib
# (nfl2k5_crib_trophy_room) nobody can take that call, so its box doesn't come (0xEA0A2: jne becomes jmp).
CALL, CALL_BEFORE, CALL_NEVER = 0xEA0A2, bytes.fromhex("0f85a7000000"), bytes.fromhex("90e9a7000000")
# The Trophy Room, only where nfl2k5_crib_trophy_room cut the rest of the Crib away. ROOM: "mov eax, [state of the room]" becomes the
# call of ours, which draws and answers 0, or answers the state for the game to draw. Below it the old title and frame of the
# trophy that turns (two calls) the page function of the list START opens, and the one of the room (it wrote the old button line).
ROOM, ROOM_BEFORE = 0x275D05, bytes.fromhex("a14874ac00")
OLD_TITLE = {0x273084: bytes.fromhex("e867b0ffff"), 0x27308E: bytes.fromhex("e83db1ffff")}
ROOM_LIST, ROOM_PAGE = 0x524DD8 + 8, 0x524FA0 + 8
# The cameras of the room and of the trophy that turns: their calls of 0x2AC80 go through ours, so they fill 16:9 (crib_wide in crib.c).
ROOM_CAMERAS, CAMERA_SWITCH = (0x275BC6, 0x273106), 0x2AC80
# The game's servers are gone. The rest of ONLINE's definition: its title is the menu row's word, no help line, no layout and no
# objects of the sign-in, and the page step takes B back by itself (the sign-in did that in its own function). The main menu tried to sign in silently when it opened (0x146790), the start asked about an invitation that
# waits (0x146730): both calls go. So the word "signed in" (0xBB7F44) and the word "online" (0xBB7F40), which 0x14CBA0, 0x14CC00 and the
# pause menu ask before they show an online row, stay 0.
WORDS = {ONLINE: (0xE9B2B0, 0xE8B1A8), ONLINE + 0xC: (0x525FA8, 0), ONLINE + 0x18: (0xE9B2D4, 0), ONLINE + 0x1C: (0xAA2698, 0),
         ONLINE + 0x28: (5, 0x10), ONLINE + 0x2C: (1, 0),
         # Extras, Game Manual: its last chapter of 15 explained Xbox Live and asked for an account. It isn't read, counted or listed.
         0x371489: (0x58D978, 0x58D974), 0x371635: (0xCC3CB8, 0xCC3CA4), 0x3717D1: (15, 14),
         # Features, Roster Manager: the row Downloaded Rosters asks what Online Options asks (0x14CBA0) and so stays hidden.
         0x555190: (0, 0x14CBA0)}
CALLS = {0x327A6D: 0x146790, 0xF5ADC: 0x146730}
# Every word a player without an account can meet: never longer than the original.
TEXTS = {
    0xE8B1A8: ("Xbox Live", "Online"),                       # row of the main menu
    0xEA48E4: ("Game Registration", "Get the Mod"),          # row of Extras and title of its page
    0xEA483C: ("Offensive Training", "2004 Offense Video"),   # the three films of Extras are the original's: the rows say so
    0xEA4864: ("Defensive Training", "2004 Defense Video"),
    0xEA488C: ("ESPN VIDEOGAMES", "2004 Trailer"),
    0xE6FCC8: ("Watched the ESPN VIDEOGAMES Movie", "Watched the 2004 Trailer"),      # its trophy: list, card and pop-up read this one text (0x10F290)
    0xEAA7B8: ("First Person Football can only be played with a single controller.  Go Online to challenge your friends in a head to head First Person Football game.",
               "First Person Football can only be played with a single controller."),
    0xEB1278: ("No Downloaded Rosters are available.  Rosters may be downloaded via Xbox Live on the Main Menu.  An Xbox Live account is required.",
               "No Downloaded Rosters are available."),
    0xEB13D0: ("%s is damaged and must be downloaded again via the Xbox Live menu.", "%s is damaged and cannot be used."),
}
_ERRORS = (ValueError, KeyError, IndexError, struct.error)


class ProfilePagesError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise ProfilePagesError(message)


def _places(text):
    at, out = 0, []
    for step in text.split():
        at += int(step, 16)
        out.append(at)
    return out


def code_for(code_va, state_va):
    """Our code for this place and this state block."""
    body = bytearray(zlib.decompress(b85decode(built.BODY)))
    for rows, change in ((built.WITH_BASE, code_va - built.BASE), (built.AGAINST_BASE, built.BASE - code_va),
                         (built.WITH_STATE, state_va - built.STATE)):
        for at in _places(rows):
            struct.pack_into("<I", body, at, (struct.unpack_from("<I", body, at)[0] + change) % 2**32)
    return bytes(body).ljust(CODE_SIZE, b"\xcc")


def _word(image, va):
    return struct.unpack("<I", image.read(va, 4))[0]


def _silenced(payload):
    """{place: message} of the entries that go quiet, with the message the game has there."""
    image, out = XbeImage(payload), {}
    for page, messages in SILENT.items():
        at, left = _word(image, page + 4), list(messages)
        for _ in range(16):
            message = _word(image, at)
            if not message or not left:
                break
            if message in left:
                left.remove(message)
                out[at] = message
            elif message == NOBODY:             # ours: they stand in the list in the order the lists of the game have
                out[at] = left.pop(0)
            at += 8
        _require(not left, f"the action list of the page {page:#x} is not as expected")
    return out


def _theirs(payload):
    return {va: old for va, (old, _) in PAGES.items()} | _silenced(payload)


def _ours(payload, code_va):
    return {va: code_va + built.LABELS[name] for va, (_, name) in PAGES.items()} | dict.fromkeys(_silenced(payload), NOBODY)


def _text(words, room):
    """The words in the place of `room`, zeros behind them."""
    _require(len(words) <= len(room), "a text is longer than its place")
    return words.encode("utf-16le").ljust(2 * len(room) + 2, b"\0")


def _pieces(payload, code_va=None):
    """{place: bytes} of the changes that are no page of the list: the game's own, or (with code_va) ours."""
    camera = lambda to: {va: b"\xe8" + struct.pack("<i", to - va - 5) for va in ROOM_CAMERAS}
    theirs = {**camera(CAMERA_SWITCH), BOX: BOX_BEFORE, CALL: CALL_BEFORE, ROOM: ROOM_BEFORE, **OLD_TITLE, ROOM_LIST: struct.pack("<I", ROWS), ROOM_PAGE: struct.pack("<I", PROFILE),
              **{va: struct.pack("<I", old) for va, (old, _) in WORDS.items()}, **{va: b"\xe8" + struct.pack("<i", to - va - 5) for va, to in CALLS.items()},
              **{va: _text(old, old) for va, (old, _) in TEXTS.items()}}
    if code_va is None:
        return theirs
    from . import nfl2k5_crib_trophy_room as crib
    ours = theirs | {BOX: b"\xe9" + struct.pack("<i", code_va + built.LABELS["popup"] - (BOX + 5)), **{va: struct.pack("<I", new) for va, (_, new) in WORDS.items()},
                     **dict.fromkeys(CALLS, b"\x90" * 5), **{va: _text(new, old) for va, (old, new) in TEXTS.items()}}
    if crib.status(payload) == "applied":
        ours |= {**camera(code_va + built.LABELS["crib_wide"]), CALL: CALL_NEVER, ROOM: b"\xe8" + struct.pack("<i", code_va + built.LABELS["crib"] - (ROOM + 5)),
                 **{va: b"\x90" * 5 for va in OLD_TITLE}, ROOM_LIST: struct.pack("<I", code_va + built.LABELS["crib_list"]),
                 ROOM_PAGE: struct.pack("<I", code_va + built.LABELS["profile_page"])}
    return ours


def _rows(payload):
    if not space.is_scaleout(payload):
        return {}
    return {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER}


def _recognize(payload):
    image, rows = XbeImage(payload), _rows(payload)
    for va, size, digest in GUARDS:
        _require(hashlib.sha256(image.read(va, size)).hexdigest() == digest, f"other changes at {va:#x}")
    theirs = _theirs(payload)
    now = {va: _word(image, va) for va in theirs}
    pieces = {va: image.read(va, len(old)) for va, old in _pieces(payload).items()}
    if not rows and pieces[CALL] == CALL_NEVER:
        from . import nfl2k5_crib_trophy_room as crib      # the 64 MB build has no pages: there the cut of the Crib ends the call itself
        if crib.status(payload) == "applied":
            pieces[CALL] = CALL_BEFORE
    if not rows:
        _require(now == theirs and pieces == _pieces(payload), "one of the profile pages has another page function")
        return "retail"
    _require(set(rows) == {"code", "data"} and (rows["code"]["size"], rows["data"]["size"]) == (CODE_SIZE, STATE_SIZE),
             "the space of the profile pages is not as expected")
    va = rows["code"]["va"]
    raw = image.read(va, CODE_SIZE)
    if raw == b"\xcc" * CODE_SIZE and now == theirs and pieces == _pieces(payload):
        return "retail"
    _require(raw == code_for(va, rows["data"]["va"]) and now == _ours(payload, va)
             and pieces == _pieces(payload, va), "mixed or foreign profile pages")
    return "applied"


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def registered(payload):
    """{page: whether the program calls our code for it}, read back from a finished disc's program."""
    rows = _rows(payload)
    if "code" not in rows:
        return dict.fromkeys((va - 8 for va in PAGES), False)
    image, ours = XbeImage(payload), _ours(payload, rows["code"]["va"])
    return {va - 8: _word(image, va) == ours[va] for va in PAGES}


def underlying_view(payload):
    """The executable with the pages' definitions as they were before us, for another owner's own check."""
    if not _rows(payload) or status(payload) != "applied":
        return payload
    return _with(payload, _theirs(payload), _pieces(payload))


def places(payload, base):
    """[(address, the bytes before us, ours)] with our code at ``base``, for the list of the menus' areas."""
    before, after = _theirs(payload), _ours(payload, base)
    return ([(va, struct.pack("<I", before[va]), struct.pack("<I", after[va])) for va in before]
            + [(va, old, _pieces(payload, base)[va]) for va, old in _pieces(payload).items()])


def _with(payload, words, pieces):
    data, image = bytearray(payload), XbeImage(payload)
    for va, value in ({va: struct.pack("<I", v) for va, v in words.items()} | pieces).items():
        at = image.offset(va, len(value))
        data[at:at + len(value)] = value
    for section in _sections(data):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in (*words, *pieces)):
            data[section.header_offset + 36:section.header_offset + 56] = section_digest(data, section)
    return bytes(data)


def apply(payload):
    """Install, or replay an identical installation: (executable, receipt)."""
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise ProfilePagesError(f"the profile pages of this executable are not as expected: {exc}") from exc
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0)
    _require(space.is_scaleout(payload), "the profile pages need the extended executable space of the 128 MB build")
    before, rows = payload, _rows(payload)
    missing = [r for r in REQUESTS if r[1] not in rows]
    if missing:
        payload, _ = space.extend_scaleout(payload, missing)
    rows = _rows(payload)
    va = rows["code"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(va, rows["data"]["va"]))
    result = _with(payload, _ours(payload, va), _pieces(payload, va))
    _require(_recognize(result) == "applied" and space.status(result) == "applied", "the profile pages did not read back as written")
    return result, dict(owner=OWNER, status="applied", code_va=hex(va), state_va=hex(rows["data"]["va"]), code_bytes=built.SIZE,
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result))


def reservations(payload):
    return [*(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="page function of a profile page") for va in PAGES),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="what a profile page would draw under or over ours")
              for va in _silenced(payload)),
            dict(owner=OWNER, start=hex(BOX), end=hex(BOX + 5), size=5, basis="draw function of the box of something reached"),
            dict(owner=OWNER, start=hex(CALL), end=hex(CALL + 6), size=6, basis="the Crib's phone call, off where the Crib is only the trophy room"),
            dict(owner=OWNER, start=hex(ROOM), end=hex(ROOM + 5), size=5, basis="draws the Trophy Room"),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 5), size=5, basis="old title over the trophy that turns") for va in OLD_TITLE),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 5), size=5, basis="camera of the Trophy Room, fills 16:9") for va in ROOM_CAMERAS),
            dict(owner=OWNER, start=hex(ROOM_LIST), end=hex(ROOM_LIST + 4), size=4, basis="page function of the Trophy Room's list"),
            dict(owner=OWNER, start=hex(ROOM_PAGE), end=hex(ROOM_PAGE + 4), size=4, basis="page function of the Trophy Room"),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="definition of the page ONLINE, last chapter of the manual") for va in WORDS),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 5), size=5, basis="signs in or asks about an invitation without being asked") for va in CALLS),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + len(_text(old, old))), size=len(_text(old, old)), basis="words about the closed online service")
              for va, (old, _) in TEXTS.items())] if _rows(payload) else []


__all__ = ["OWNER", "REQUESTS", "ProfilePagesError", "apply", "code_for", "places", "registered", "reservations", "status", "underlying_view"]
