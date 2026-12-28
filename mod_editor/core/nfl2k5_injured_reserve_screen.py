"""The Injured Reserve screen of MyNFL (b81 ir-screen). EXPERIMENTAL / UNWITNESSED.

MyNFL gets a visible injured reserve that can be opened and managed.

Coach's Desk > Front Office gets the row "Injured Reserve" below Contracts. The screen (tools/
nfl2k5_injured_reserve_screen/runtime.c, drawn like Team History) shows a club's injured reserve and, on Black/White, its
injured players on the roster: position, name, overall, injury, weeks left, games missed of 4, and the week he can be back.
L and R page through all 32 clubs; only the user's own club can be managed. A brings back or places (or says why not), X
opens the player card. The rules (4 games, 8 returns a season, 20 per club) stay in nfl2k5_injured_reserve, whose store the
screen reads; no save field is added.

Also here, because both belong to what the player sees of injured reserve:
  * the Injuries screen's fixed button text "to place on Injured Reserve" was wrong for a player already on it (A brings
    him back): now "for Injured Reserve options";
  * the franchise start (0x13EEDF, right after the rules owner filled the lists): the roster stores a real injury as weeks
    from Week 1, and the game counts one week down at each preseason advance too, so with "Preseason Games" on the
    preseason weeks (stage table byte 0x5151B4) are added to the players on injured reserve, never into a career-ending
    injury. The start runs once per franchise: a load or a new season adds nothing;
  * the Coach's Desk (0x14301A, after its other weekly messages): one message names the user's players who can return now, once
    for each; it is remembered in RAM only, so a loaded save shows it once more.

The Practice Squad screen is the row below: every
club's practice squad, A elevates an own player or signs another club's to the user's 53 (one year at the league minimum),
refused with a message when the roster is full or the cap has no room.

Needs modern injured reserve (nfl2k5_injured_reserve "applied"). Two fixed pages at 0x1542000 and one at 0x154E000 (code and
read-only tables, no writes into them) and 64 bytes of data for the screens' place in the lists.
"""
from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_injured_reserve as rules
from . import nfl2k5_injured_reserve_screen_code as runtime
from . import nfl2k5_rdata_sites as rdata
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.IR_SCREEN_OWNER
STATE_OWNER = space.IR_SCREEN_STATE_OWNER
SQUAD_OWNER = space.PRACTICE_SQUAD_PAGE_OWNER
OWNERS = (OWNER, SQUAD_OWNER, STATE_OWNER)
BUILD_KEY = "injured_reserve_screen"
BUILD_CAPTION = "Injured Reserve and Practice Squad screens"
HELP_TEXT = ("MyNFL, Front Office, Injured Reserve: every club's list with injury, weeks left, games missed and the week a "
             "player can return. Bring your players back or place them there. Real injuries of a new franchise also last "
             "through the preseason. A message at the Coach's Desk tells you when a player can return. Front Office, "
             "Practice Squad: every club's practice squad; elevate your own players or sign another club's to your roster.")
CODE_SIZE = space.IR_SCREEN_SIZE
DATA_SIZE = space.IR_SCREEN_STATE_SIZE
REQUESTS = (space.IR_SCREEN_REQUEST, space.PRACTICE_SQUAD_PAGE_REQUEST, space.IR_SCREEN_STATE_REQUEST)

FRONT_OFFICE_ROWS_FIELD = 0x0052534C        # descriptor 0x52533C + 0x10
FRONT_OFFICE_ROWS = 0x00525168
ROW_SIZE = 0x34
RETAIL_ROWS = 8
CONTRACTS_ROW = 1                           # the new row goes right below Contracts
LAYOUT = 0x00EAA50C                         # "league_news_common" (Team Standings, Team History)
HANDLER = 0x000F3DA0                        # B goes back
BACKGROUND = 0x0006C080
FRAME = (0x02400044, 0x018D0052)
FLAGS = 0x15
EVENT_ENTER, EVENT_LEAVE, EVENT_INPUT, EVENT_DRAW, EVENT_BACKGROUND = 1, 2, 6, 8, 9
EVENT_NONE = 0x7F                            # never comes: the wide pages (nfl2k5_roster_table) draw both screens in place of EVENT_DRAW
OWN_COLOURS = 0x0052B8E8                      # the game's event list that calls 0x69E50: logo and background of the user's club

DESK_VA = 0x0014301A                        # call 0x24BF80        (the last step of the Coach's Desk entry)
DESK_RETAIL = bytes.fromhex("e8618f1000")
TRADE_VA = 0x00348171                       # call 0x2BC670        (the Player Trade screen carries out the trade)
TRADE_RETAIL = bytes.fromhex("e8fa44f7ff")
TRADE_LIMIT_VA = 0x002BB0ED                 # call 0x247AF0        (the other club's roster limit in the check of a trade)
TRADE_LIMIT_RETAIL = b"\xe8" + struct.pack("<i", 0x247AF0 - 0x2BB0ED - 5)
CARD_VA = 0x00241D61                        # pops, eax = 0, ret  (no club has the man: the player card asks for his kit)
CARD_RETAIL = bytes.fromhex("5e5d5f33c05bc3")
SKILL_VA = 0x000E6647                       # mov edx, 1           (the menus' skills: as the injury lowers them)
SKILL_RETAIL = bytes.fromhex("ba01000000")
OVERALL_VA = 0x003206AE                     # call 0xE6660         (the player card's big number)
OVERALL_RETAIL = b"\xe8" + struct.pack("<i", 0xE6660 - 0x3206AE - 5)
NAME_VA = 0x000E66D0                        # the name of a man's injury: 0xE66B0's entry + 4, or one space without an entry
NAME_RETAIL = bytes.fromhex("e8dbffffff85c074048b4004c3b8f0a2e600c3") + b"\x90" * 13
SEEN_VA = 0x000E66FA                        # shr eax, 22; and eax, 255   (not diagnosed yet: his weeks pick the sentence)
SEEN_RETAIL = bytes.fromhex("c1e81625ff000000")
START_VA = 0x0013EEDF                       # mov eax, [0xE60120]   ("Preseason Games")
START_RETAIL = bytes.fromhex("a12001e600")
FOOTER_OLD = "to place on Injured Reserve"
FOOTER_NEW = "for Injured Reserve options"
FOOTER_VAS = (0x00E9D140, 0x00E9D1D8)
_ERRORS = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


class InjuredReserveScreenError(ValueError):
    """Unsupported executable, foreign or mixed installation, or no room for the owner."""


def _require(ok, message):
    if not ok:
        raise InjuredReserveScreenError(message)


def _utf16(text: str) -> bytes:
    return text.encode("utf-16-le") + b"\0\0"


def content(state_va: int, store_va: int, item_rows: bytes) -> tuple[bytes, bytes, int]:
    """The Injured Reserve pages, the Practice Squad page (which also holds the menu's rows) and the VA of those rows."""
    first, second = space.IR_SCREEN_VA, space.PRACTICE_SQUAD_PAGE_VA
    _require(second - first == runtime.SQUAD_AT, "the runtime was linked for other pages")
    symbols = {"code": first, "state": state_va, "store": store_va}
    pages = {first: bytearray(runtime.CODE), second: bytearray(runtime.SQUAD_CODE)}
    for offset, kind, symbol, value in runtime.RELOCATIONS:
        page = second if offset >= runtime.SQUAD_AT else first
        here = first + offset - page
        target = symbols[symbol] + value + struct.unpack_from("<i", pages[page], here)[0]
        if kind == 2:
            target -= first + offset
        struct.pack_into("<I", pages[page], here, target & 0xFFFFFFFF)
    at = {name: first + offset for name, offset in runtime.LABELS.items()}

    def put(page: int, data: bytes) -> int:
        out = pages[page]
        out.extend(bytes(-len(out) % 4))
        out.extend(data)
        return page + len(out) - len(data)

    def event(function: int) -> int:
        return put(first, struct.pack("<II28x", 1, function) + bytes(4))       # 0x6E578: a zero type ends the list

    # read-only: both screens use the same background and buttons. The second page also holds the trade and the menu.
    shared = event(BACKGROUND), event(at["irs_input"])

    def screen(title: str, enter: str, draw: str) -> tuple[int, int]:
        name = put(first, _utf16(title))
        events = ((EVENT_BACKGROUND, shared[0]), (EVENT_ENTER, event(at[enter])), (EVENT_LEAVE, OWN_COLOURS), (EVENT_INPUT, shared[1]),
                  (EVENT_DRAW, event(at[draw])))
        event_list = put(first, b"".join(struct.pack("<II", *row) for row in events) + bytes(8))
        return name, put(first, struct.pack("<11I", name, event_list, HANDLER, 0, 0, 0, LAYOUT, 0, *FRAME, FLAGS))

    screens = (screen("Injured Reserve", "irs_enter", "irs_draw"),
               screen("Practice Squad", "irs_squad_enter", "irs_squad_draw"))
    split = ROW_SIZE * (CONTRACTS_ROW + 1)
    rows = put(second, item_rows[:split] + b"".join(struct.pack("<13I", 0, *row, *([0] * 10)) for row in screens)
               + item_rows[split:] + struct.pack("<I", 3) + bytes(ROW_SIZE - 4))
    _require(len(pages[first]) <= CODE_SIZE, "the injured reserve screen exceeds its two pages")
    _require(len(pages[second]) <= space.PRACTICE_SQUAD_PAGE_SIZE, "the practice squad screen exceeds its page")
    return (bytes(pages[first]).ljust(CODE_SIZE, b"\xcc"),
            bytes(pages[second]).ljust(space.PRACTICE_SQUAD_PAGE_SIZE, b"\xcc"), rows)


def _injury_sites(code_va: int = 0) -> list[tuple[str, int, bytes, bytes]]:
    """A hurt man (+0x20 below zero) without a stored injury reads "Undisclosed" wherever the game asks for the name."""
    name = (b"\x51\xe8" + struct.pack("<i", 0xE66B0 - NAME_VA - 6)                        # push ecx; call 0xE66B0
            + bytes.fromhex("5985c074048b4004c3")                                         # pop ecx; the entry's name; ret
            + bytes.fromhex("83792000b8f0a2e6007d05b8")                                   # not hurt: one space, as before
            + struct.pack("<I", code_va + runtime.LABELS["irs_undisclosed"]) + b"\xc3")
    _require(len(name) == len(NAME_RETAIL), "the name function must fill its own place")
    seen = b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_injury"] - SEEN_VA - 5) + b"\x90" * 3
    return [("injury_name", NAME_VA, NAME_RETAIL, name), ("injury_not_diagnosed", SEEN_VA, SEEN_RETAIL, seen)]


def injury_sites(payload: bytes) -> list[tuple[str, int, bytes, bytes]]:
    """The two sites in the game's injury reader when this owner has its pages, else none. The Front Office owner, which pins
    the reader, judges it with the game's own bytes there."""
    try:
        found = allocations(payload)
        return _injury_sites(found["code"]["va"]) if found else []
    except _ERRORS:
        return []


def _sites(code_va: int = 0, rows_va: int = 0) -> list[tuple[str, int, bytes, bytes]]:
    call = b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_start"] - START_VA - 5)
    trade = b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_trade"] - TRADE_VA - 5)
    limit = b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_limit"] - TRADE_LIMIT_VA - 5)
    card = b"\xe9" + struct.pack("<i", code_va + runtime.LABELS["irs_card_club"] - CARD_VA - 5) + b"\x90\x90"
    desk = b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_desk"] - DESK_VA - 5)
    out = [("front_office_rows", FRONT_OFFICE_ROWS_FIELD, struct.pack("<I", FRONT_OFFICE_ROWS), struct.pack("<I", rows_va)),
           ("franchise_start_weeks", START_VA, START_RETAIL, call),
           ("coachs_desk_message", DESK_VA, DESK_RETAIL, desk),
           ("player_trade", TRADE_VA, TRADE_RETAIL, trade),
           ("player_trade_limit", TRADE_LIMIT_VA, TRADE_LIMIT_RETAIL, limit),
           ("player_card_kit", CARD_VA, CARD_RETAIL, card),
           ("player_card_skills", SKILL_VA, SKILL_RETAIL, b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_rating"] - SKILL_VA - 5)),
           ("player_card_overall", OVERALL_VA, OVERALL_RETAIL,
            b"\xe8" + struct.pack("<i", code_va + runtime.LABELS["irs_overall"] - OVERALL_VA - 5))]
    out += _injury_sites(code_va)
    out += [(f"injuries_footer_{i}", va, _utf16(FOOTER_OLD), _utf16(FOOTER_NEW)) for i, va in enumerate(FOOTER_VAS, 1)]
    return out


def _item_rows(image: XbeImage) -> bytes:
    rows = image.read(FRONT_OFFICE_ROWS, ROW_SIZE * (RETAIL_ROWS + 1))
    kinds = struct.unpack_from("<I", rows, ROW_SIZE * RETAIL_ROWS)[0], struct.unpack_from("<I", rows, ROW_SIZE)[0]
    _require(kinds == (3, 9), "the Front Office menu is not the known one")
    return rows[:ROW_SIZE * RETAIL_ROWS]


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in OWNERS}
    _require(not rows or (set(rows) == set(OWNERS) and rows[STATE_OWNER]["size"] == DATA_SIZE
                          and all((rows[owner]["va"], rows[owner]["size"]) == want for owner, want in (
                              (OWNER, (space.IR_SCREEN_VA, CODE_SIZE)),
                              (SQUAD_OWNER, (space.PRACTICE_SQUAD_PAGE_VA, space.PRACTICE_SQUAD_PAGE_SIZE))))),
             "foreign injured reserve screen allocation")
    return {"code": rows[OWNER], "squad": rows[SQUAD_OWNER], "data": rows[STATE_OWNER]} if rows else {}


def pages(payload: bytes) -> tuple[tuple[int, int], ...]:
    """Injured Reserve, Practice Squad: (word with the page's step function, word with the kind of its drawing event)."""
    image, out = XbeImage(payload), []
    word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    rows = word(FRONT_OFFICE_ROWS_FIELD)
    if rows == FRONT_OFFICE_ROWS:
        return ()
    for i in (1, 2):
        page = word(rows + ROW_SIZE * (CONTRACTS_ROW + i) + 8)
        event = word(page + 4)
        while word(event) not in (0, EVENT_DRAW, EVENT_NONE):
            event += 8
        _require(word(event), "an injured reserve screen without its drawing")
        out.append((page + 8, event))
    return tuple(out)


def _own_words(payload: bytes, body: list[bytes], starts: tuple[int, int]) -> list[bytes]:
    """The two pages with this owner's words where the wide pages (nfl2k5_roster_table) have put theirs. Only a step function
    inside that owner's code counts, and only together with the drawing event taken out."""
    wide = next((r for r in space.layout(payload)["allocations"] if (r["owner"], r["kind"]) == ("nfl2k5_roster_table", "code")), None)
    if wide is None:
        return body
    body = [bytearray(b) for b in body]
    for step, event in pages(payload):
        at = [next(((b, va - start) for b, start in zip(body, starts) if start <= va < start + len(b)), None) for va in (step, event)]
        if None in at:
            continue
        (a, i), (b, j) = at
        if wide["va"] <= struct.unpack_from("<I", a, i)[0] < wide["va"] + wide["size"] and struct.unpack_from("<I", b, j)[0] == EVENT_NONE:
            struct.pack_into("<I", a, i, HANDLER)
            struct.pack_into("<I", b, j, EVENT_DRAW)
    return [bytes(b) for b in body]


def _recognize(payload: bytes) -> str:
    _require(space.status(payload) != "foreign", "foreign XBE geometry")
    image, found = XbeImage(payload), allocations(payload)
    body = [image.read(found[part]["va"], found[part]["size"]) for part in ("code", "squad")] if found else []
    if not found or all(page == b"\xcc" * len(page) for page in body):
        _require(rdata.status(payload, _sites()) == "retail", "injured reserve screen sites changed without the screen")
        return "retail"
    store = rules.store_va(payload)
    _require(store and rules.status(payload) == "applied", "the screen needs modern injured reserve")
    *expected, rows_va = content(found["data"]["va"], store, _item_rows(image))
    body = _own_words(payload, body, (found["code"]["va"], found["squad"]["va"]))
    _require(body == expected, "foreign injured reserve screen code")
    _require(rdata.status(payload, _sites(found["code"]["va"], rows_va)) == "applied", "mixed injured reserve screen sites")
    return "applied"


def status(payload: bytes) -> str:
    """retail, applied or foreign"""
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def refusal(payload: bytes) -> str | None:
    """Why ``status`` reads foreign, or None."""
    try:
        _recognize(payload)
    except _ERRORS as exc:
        return str(exc) or type(exc).__name__
    return None


def reservations(payload: bytes) -> list[dict]:
    return [r for r in space.reservations(payload) if r["owner"] in OWNERS] + [
        dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
             basis="pinned live " + label + "; not a cave") for label, va, before, _after in _sites()]


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the screen over modern injured reserve. Idempotent."""
    state = _recognize(payload)
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0)
    _require(rules.status(payload) == "applied", "the Injured Reserve screen needs modern injured reserve on this disc")
    before = payload
    if not allocations(payload):
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    found = allocations(payload)
    body, squad, rows_va = content(found["data"]["va"], rules.store_va(payload), _item_rows(XbeImage(payload)))
    payload, code_receipt = space.install_code(payload, OWNER, body)
    payload, squad_receipt = space.install_code(payload, SQUAD_OWNER, squad)
    sites = _sites(found["code"]["va"], rows_va)
    payload, site_receipt = rdata.apply(payload, sites, OWNER)
    _require(status(payload) == "applied", "injured reserve screen postcondition failed")
    return payload, {**common, **site_receipt, "status": "applied", "code_va": hex(found["code"]["va"]),
                     "data_va": hex(found["data"]["va"]), "code_bytes": len(runtime.CODE), "code_install": code_receipt,
                     "squad_va": hex(found["squad"]["va"]), "squad_bytes": len(runtime.SQUAD_CODE), "squad_install": squad_receipt,
                     "changed_bytes": space.count_differing_bytes(before, payload),
                     "sites": [dict(label=label, va=hex(va), size=len(old)) for label, va, old, _new in sites]}
