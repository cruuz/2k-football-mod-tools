"""MyNFL's own pages in the look of the full screen menus. Build only, off by default, 128 MB builds. EXPERIMENTAL.

The desk, the front office and ESPN.com (0xF3E90 in their definitions): the game keeps their rows, cursor and buttons, our code
draws them as full pages with the next game, the division, the injured, the cap, the power rankings beside the list.
Team standings and power rankings the same way, with every column at once (0x54CEA0, 0x561448), and MyNFL Status (0x585548):
the owner's goals, how they stand, the coach's contract.
The draft room's four boards as full pages: the prospects (player table of tools/roster_table), the round's board, the needs,
the scouted men. The draft's suggested picks (right stick down) as messages from the club's scouts on a phone, in place of
the 2004 organizer. The draft screen's draw handler (0x537D34) goes to our code, which draws all five views
and hands on to the handler that stood there before (the original's, or the draft clock's). The draft's old
black strip, drawn after every screen (0x1776A0), is left out of a picture the phone has filled. What it shows is
the game's own: the six suggestions (0x31E0F0), the needs (0x31DEA0), the workout numbers and the scouting sentences.
It writes the old page's list of six and the game's "taken" marks around it, both as the original does; no save changes.

Install it after the draft clock and the compensatory picks. The compiled code comes from tools/mynfl_pages.
"""
from __future__ import annotations

from base64 import b85decode
import hashlib
import struct
import zlib

from . import nfl2k5_mynfl_pages_code as built
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_mynfl_pages"
BUILD_CAPTION = "MyNFL pages in the broadcast look"
HELP_TEXT = ("MyNFL's desk, front office, weekly preparation, standings, contracts and draft fill the whole screen in the look of the "
             "scorebar, and the draft's suggested picks come as messages on a phone. Needs the 128 MB memory option and the widescreen picture.")
CODE_SIZE = 0x28000                   # a place with room: a correction does not move the areas behind it
STATE_SIZE = (built.STATE_SIZE + 15) & -16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
SLOT = 0x537D34                       # the draft screen's draw handler
RETAIL_DRAW = 0x326250
STRIP = 0x1776A0                      # draws the old strip; its first call goes to our check
RETAIL_STRIP = bytes.fromhex("e84bd5eeff")
# The page functions in the pages' own definitions: place, the original's function, ours.
PAGES = {0x522198: (0xF3E90, "hub_page"), 0x525344: (0xF3E90, "hub_page"), 0x52566C: (0xF3E90, "hub_page"),   # desk, office, ESPN.com
         0x54CEA8: (0xF3DA0, "standings_page"), 0x5603EC: (0xF40F0, "roster_page"), 0x561450: (0xF40F0, "ranking_page"), 0x585550: (0xF3DA0, "status_page"),
         0x584BB0: (0xF40F0, "cap_page"), 0x522A70: (0xF3DA0, "inbox_page"),
         0x557B34: (0xF3DA0, "contract_page"), 0x557DC4: (0xF3DA0, "contract_page"),
         **{page + 8: (0xF3E90, "hub_page") for page in (0x51FEE4, 0x5203C4, 0x52054C, 0x51FCE4, 0x51FADC)},      # weekly preparation, day, coaching, scouting, opponent
         **{page + 8: (0xF3DA0, "week_page") for page in (0x51F4B0, 0x51FBB0, 0x51F630, 0x51F880, 0x51F758, 0x51F9A8, 0x520088, 0x52D9F8)},   # scouting's own pages, training results, coach
         0x5578F4: (0x347B00, "contract_tick"), 0x557B5C: (0x347B00, "contract_tick")}      # both pages' own list, every picture
# The draft so far (0x560168), a sheet a round and all of them on the last: how many picks, who stands in a row.
PICKS = {0x55E088 + 0xB8 * i + at: do for i in range(8) for at, do in ((0x30, (0x3254F0, "picks_count")), (0x48, (0x325550, "picks_man")))}
# Stadium Music, start and end of a new clip: the drawing only (an amplifier of 2004), what the pages do stays the game's.
CLIP = {0x52FC14: (0x35A0A0, "clip_page"), 0x52FDC4: (0x35A2C0, "clip_page")}
# Player Progress and Preparation Results, the only two readers of these 17 lists (one a position): OVERALL by our own column record.
ORDER = {0x550340 + 0x110 * i: (0x540BA8, "healthy_column") for i in range(17)}
# Texts of the game that say it differently from our pages, changed in their own room: place: (the game's, ours).
TEXTS = {
    0xEB64BC: ("%d hours  ", "%d hr"),                              # Scouting Manager, TODAY: "1 hours"; read only at 0x35F9DB
    0xEA27E4: ("Run Coverage", "Run Defense"),                      # Rookie Card, draft room and draft list (names of 0xAE1818, asked by 0x31D0A0)
    0xEA27DC: ("RCO", "RDF"),
    0xE6A1E8: ("RUN COVERAGE", "RUN DEFENSE"),                      # a position's most important ratings (0xE5DF0), the number is 0xE5540
    0xE6A1E0: ("RCO", "RDF"),
    0xEA5EC0: ("Run Coverage", "Run Defense"),                      # column of the player tables
    0xEA5EB8: ("RCO", "RDF"),
    0xEAF1B8: ("Run Coverage", "Run Defense"),                      # rows of the player editor and of Create Player
}


def _text_words(old, new):
    """[(offset, the game's word, ours)] of a text, only the words that change; what is left of the old one is zero."""
    raw = [t.encode("utf-16le").ljust((2 * len(old) + 5) // 4 * 4, b"\0") for t in (old, new)]
    return [(i, *(struct.unpack_from("<I", r, i)[0] for r in raw)) for i in range(0, len(raw[0]), 4) if raw[0][i:i + 4] != raw[1][i:i + 4]]


TEXT_WORDS = {va + i: (old, new) for va, texts in TEXTS.items() for i, old, new in _text_words(*texts)}
WORDS = PAGES | PICKS | CLIP | ORDER
# The desk and the standings draw their old picture a second time from the message 8 of their own action lists, over ours
# (seen in the running game): the entry gets a message nobody sends. Both functions only draw (0x142A30, 0x3554B0, 0x355CD0).
# Other parts move such a list, so it is found through the page's definition.
OVERDRAWN, DRAW_AGAIN, NOBODY = (0x522190, 0x54CEA0, 0x522A68), 8, 0x7F
# The draft's list of prospects (template 0x55FCA0) is the player table of tools/roster_table: one number column as the key of
# the sort, a sort button, all positions first. {word of a sheet: (the game's word, ours)}; its column list moves with the sheet.
DRAFT_LIST, DRAFT_SORT, FIRST_SHEET, SHEET_STEP, ALL_POSITIONS = 0x55FCA0 + 0xF4, 0x55FCA0 + 220, 0x55E648, 0xC8, 17
SHEET = {0x94: (0xAE85E8, "by_column"), 0x98: (0, 1), 0x9C: (0x542518, "column"), 0xA0: (0x5408E8, 0)}
RETAIL_PAGES = {va: old for va, (old, _) in WORDS.items()}
# What the page calls and nobody else changes: address, size, SHA-256. The pick (0x31E0F0), the needs (0x31DEA0) and the
# persons' clubs (0xC4D50) have owners of their own, which keep their calls.
GUARDS = (
    (0x31CE40, 0x170, "6449a5829465a82fbede2952587572a3e8b1b38b95bd47e7d6f1c51d4dbb848b"),   # what the club scouted
    (0x31CFB0, 0x350, "1b924e3e7534b29881c4ccac98e5fb5b2638a040b078f6e3c6cc607ea99f5d55"),   # workout numbers
    (0x31D770, 0x190, "fd240145e0d388d3ecfc2df3df8875c57ff097bda5ce53fd943914bb950adf08"),   # value of a prospect
    (0x31D900, 0xC0, "651cf643555c3711bfcede99e30e44e01e7251022e8e602683c8b3565b7ab68b"),    # scouting sentence
    (0x324EA0, 0x30, "97cb2ab01e5a667695123c10fbad7ac91470e3989429932d6089feac8335a73c"),    # takes the marks off
    (0x326250, 0x182, "4be03d6b121fb7bf84c144e03f0360756e439815f3d93890d7f635fd9128f216"),   # the original's drawing
)
_ERRORS = (ValueError, KeyError, IndexError, struct.error)


class MyNflPagesError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise MyNflPagesError(message)


def _places(text):
    at, out = 0, []
    for step in text.split():
        at += int(step, 16)
        out.append(at)
    return out


def code_for(code_va, state_va, old_draw):
    """Our code for this place, this state block and the draw handler that stood in the slot."""
    body = bytearray(zlib.decompress(b85decode(built.BODY)))
    for rows, change in ((built.WITH_BASE, code_va - built.BASE), (built.AGAINST_BASE, built.BASE - code_va),
                         (built.WITH_STATE, state_va - built.STATE), (built.WITH_OLD_DRAW, old_draw - built.OLD_DRAW)):
        for at in _places(rows):
            struct.pack_into("<I", body, at, (struct.unpack_from("<I", body, at)[0] + change) % 2**32)
    return bytes(body).ljust(CODE_SIZE, b"\xcc")


def _strip_jump(code_va):
    return b"\xe9" + struct.pack("<i", code_va + built.LABELS["old_strip"] - (STRIP + 5))


def _our_pages(code_va):
    return {va: code_va + built.LABELS[name] for va, (_, name) in WORDS.items()}


def _draft_list(payload, code_va=None):
    """{place: value} of the prospects' table, the game's own or (with code_va) ours."""
    image = XbeImage(payload)
    word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    sheets = []
    while len(sheets) < 24 and (sheet := word(DRAFT_LIST + 4 * len(sheets))):
        _require((sheet - FIRST_SHEET) % SHEET_STEP == 0 and 0 <= (sheet - FIRST_SHEET) // SHEET_STEP < 18, "the draft's list is not the game's")
        sheets.append(sheet)
    last = [s for s in sheets if word(s + 0x20) == ALL_POSITIONS]
    _require(len(last) == 1, "the draft's list has no page of all positions")
    rest = [s for s in sheets if s not in last]
    out = {DRAFT_LIST + 4 * i: s for i, s in enumerate(last + rest if code_va else rest + last)}
    out[DRAFT_SORT] = code_va + built.LABELS["sort_column"] if code_va else 0
    for s in sheets:
        for at, (old, new) in SHEET.items():
            if at == 0x94:
                old += 8 * ((s - FIRST_SHEET) // SHEET_STEP)
            out[s + at] = old if not code_va else code_va + built.LABELS[new] if isinstance(new, str) else new
    return out


def _theirs(payload):
    return RETAIL_PAGES | {va: old for va, (old, _) in TEXT_WORDS.items()} | _second_pictures(payload, DRAW_AGAIN) | _draft_list(payload)


def _ours(payload, code_va):
    return _our_pages(code_va) | {va: new for va, (_, new) in TEXT_WORDS.items()} | _second_pictures(payload, NOBODY) | _draft_list(payload, code_va)


def _second_pictures(payload, value):
    """{place: value} of the entries that draw the old picture again."""
    word, out = XbeImage(payload), {}
    for page in OVERDRAWN:
        at = struct.unpack("<I", word.read(page + 4, 4))[0]
        for _ in range(16):
            message = struct.unpack("<I", word.read(at, 4))[0]
            if message in (0, DRAW_AGAIN, NOBODY):
                break
            at += 8
        _require(message in (DRAW_AGAIN, NOBODY), f"the action list of the page {page:#x} is not as expected")
        out[at] = value
    return out


def _rows(payload):
    if not space.is_scaleout(payload):
        return {}
    return {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER}


def _old_draw(payload):
    """The handler our code hands over to: the draft clock's when that is installed, else the original's."""
    from . import nfl2k5_draft_clock as clock
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == clock.OWNER]
    return clock.draw_entry(rows[0]["va"]) if rows else RETAIL_DRAW


def _recognize(payload):
    rows = _rows(payload)
    for va, size, digest in GUARDS:
        _require(hashlib.sha256(XbeImage(payload).read(va, size)).hexdigest() == digest, f"other changes at {va:#x}")
    now = struct.unpack("<I", XbeImage(payload).read(SLOT, 4))[0]
    strip = XbeImage(payload).read(STRIP, 5)
    entries = {va: struct.unpack("<I", XbeImage(payload).read(va, 4))[0] for va in (*WORDS, *TEXT_WORDS, *_second_pictures(payload, 0), *_draft_list(payload))}
    retail = _theirs(payload)
    if not rows:
        _require(strip == RETAIL_STRIP, "the draft's old strip is changed by something else")
        _require(entries == retail, "one of the MyNFL pages has another page function")
        old = _old_draw(payload) if space.is_scaleout(payload) else RETAIL_DRAW
        _require(now == old, "the draft screen's draw handler is not one we know")
        return "retail"
    _require(set(rows) == {"code", "data"} and (rows["code"]["size"], rows["data"]["size"]) == (CODE_SIZE, STATE_SIZE),
             "the space of the MyNFL pages is not as expected")
    old, va = _old_draw(payload), rows["code"]["va"]
    raw = XbeImage(payload).read(va, CODE_SIZE)
    if raw == b"\xcc" * CODE_SIZE and now == old and strip == RETAIL_STRIP and entries == retail:
        return "retail"
    _require(raw == code_for(va, rows["data"]["va"], old) and now == va + built.LABELS["phone_draw"] and strip == _strip_jump(va)
             and entries == _ours(payload, va),
             "mixed or foreign MyNFL pages")
    return "applied"


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def underlying_view(payload):
    """The executable with our hooks as they were before us, for the draft clock's own check."""
    if not _rows(payload) or status(payload) != "applied":
        return payload
    return _with_hooks(payload, _old_draw(payload), RETAIL_STRIP, _theirs(payload))


def _with_hooks(payload, handler, strip, entries):
    data, image = bytearray(payload), XbeImage(payload)
    at = image.offset(STRIP, 5)
    data[at:at + 5] = strip
    for va, value in ((SLOT, handler), *entries.items()):
        struct.pack_into("<I", data, image.offset(va, 4), value)
    for section in _sections(data):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in (SLOT, STRIP, *entries)):
            data[section.header_offset + 36:section.header_offset + 56] = section_digest(data, section)
    return bytes(data)


def apply(payload):
    """Install, or replay an identical installation: (executable, receipt)."""
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise MyNflPagesError(f"the draft screen of this executable is not as expected: {exc}") from exc
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0)
    _require(space.is_scaleout(payload), "the MyNFL pages need the extended executable space of the 128 MB build")
    before, rows = payload, _rows(payload)
    missing = [r for r in REQUESTS if r[1] not in rows]
    if missing:
        payload, _ = space.extend_scaleout(payload, missing)
    rows, old = _rows(payload), _old_draw(payload)
    va = rows["code"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(va, rows["data"]["va"], old))
    result = _with_hooks(payload, va + built.LABELS["phone_draw"], _strip_jump(va), _ours(payload, va))
    _require(_recognize(result) == "applied" and space.status(result) == "applied", "the MyNFL pages did not read back as written")
    return result, dict(owner=OWNER, status="applied", code_va=hex(va), state_va=hex(rows["data"]["va"]), old_draw=hex(old),
                        code_bytes=built.SIZE, before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(), changed_bytes=space.count_differing_bytes(before, result))


def reservations(payload):
    return [dict(owner=OWNER, start=hex(SLOT), end=hex(SLOT + 4), size=4, basis="draw handler of the draft screen"),
            dict(owner=OWNER, start=hex(STRIP), end=hex(STRIP + 5), size=5, basis="the draft's old strip, left out behind the phone"),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="page function of a MyNFL page") for va in WORDS),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="a text of the game: 1 HR, RUN DEFENSE") for va in TEXT_WORDS),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="old picture of a MyNFL page, drawn a second time")
              for va in _second_pictures(payload, 0)),
            *(dict(owner=OWNER, start=hex(va), end=hex(va + 4), size=4, basis="the draft's list of prospects as a player table")
              for va in _draft_list(payload))] if _rows(payload) else []


__all__ = ["OWNER", "REQUESTS", "MyNflPagesError", "apply", "code_for", "reservations", "status", "underlying_view"]
