"""New MyNFL settings (beta 82): the row "Existing Injuries", and Auto Save On from the start. USA retail.

The page "MyNFL Options" names its rows and its events through two pointers in .rdata. This owner keeps its own copies of
both lists (one row more, three handlers of its own) and points the page at them. No game code is changed, so a league that
MyCareer starts from its own code goes exactly the way it went before.

Existing Injuries is On every time the page opens; START then runs the game's own handler. Off heals every man before the
game's league start, so the injured reserve owner finds nobody to place; the men the roster keeps for injured reserve get
their places in the depth chart back, and a club over 53 men moves its lowest rated backups to its own practice squad. Nobody is
released. The start keeps a copy of the roster in the main heap and puts it back when the player goes back, so On after Off
has its injuries again. Without memory for the copy nothing is changed: the game says so and stays on the page. The runtime's
comment (tools/new_league/runtime.c) has the rules.

Auto Save is On every time the page opens and stays what it was if the player backs out. A new league still has no save
slot: the first save is the player's own, and Auto Save writes to that slot from then on.

The rows are copied from the executable at build time, so this owner installs after Auto Save and the coach carousel. A
copy that no longer matches the page's rows reads "previous" and is renewed by a second apply. Nothing is added to a save.
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_new_league"
STATE_OWNER = "nfl2k5_new_league_state"
CODE_SIZE, STATE_SIZE = 3328, 32
MARK_OFFSET, MARK_BIT = 0x0F, 0x10     # a player's record: hurt now, starts when healthy (field unknown_0f, value 16 added)
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (STATE_OWNER, "data", STATE_SIZE, 16))
BUILD_CAPTION = "New MyNFL: Existing Injuries, Auto Save On (experimental)"
ROW_TITLE = "Existing Injuries"
HELP_TEXT = ("A new MyNFL gets the setting Existing Injuries: turned off, the league starts with every player healthy, the real "
             "starters back and nobody released. Auto Save starts On there and uses the slot of your own first save.")

EVENTS_POINTER, ROWS_POINTER = 0x00500DCC, 0x00500DD8     # in the page's definition 0x500DC8
EVENTS_VA, EVENTS_SIZE = 0x00500AB0, 0x28                 # four pairs (event, handler record) and the end
ROWS_VA, ROW_SIZE, ROW_COUNT = 0x00500AF0, 0x34, 13
AFTER_ROW = 2                                             # the new row stands under Auto Save
RECORD_SIZE = 0x48
RECORD_USED = 0x28                                         # its one action (0x24) and the zero that ends the list
# event: (its record, offset of the function in it, our function)
HANDLERS = {0x0B: (0x005009D8, 4, "nl_start"), 1: (0x00500A20, 12, "nl_enter"), 2: (0x00500A68, 12, "nl_leave")}
START_SLOT = 0x005009DC
SWITCH_HIGHEST, SWITCH_LOWEST, SWITCH_WIDTH = 0x00147EC0, 0x00147ED0, 0x00147EE0     # an Off | On row's own callbacks
# Read by the runtime or called by it; other owners' edits inside are masked by reading only what nobody edits.
GUARDS = ((0x00500AB0, 0x28), (0x00500DC8, 4), (0x005009D8, 0x48), (0x00500D94, 0x34), (0x00148CB0, 0x40), (0x000E6680, 0x22),
          (0x002BD410, 8), (0x00147EC0, 0x40), (0x004ED994, 8),
          (0x004F0F48, 4),                                 # the margin of the depth chart locks, 0.03
          (0x00038FB0, 6), (0x00048700, 0x27), (0x00048870, 0x4D),      # the main heap: which, allocate, free
          (0x0014E520, 0x19))                              # the notice with one button
GUARD_SHA256 = "6e01c52026441a63205b2d39a423a15e03921c435f2c45b7b071f8896b38a49e"
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError)


class NewLeagueError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise NewLeagueError(message)


def _allocations(payload):
    from . import nfl2k5_xbe_space as space
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)}
    if rows:
        require(all(o in rows and (rows[o]["kind"], rows[o]["size"], rows[o]["align"]) == (k, s, a) for o, k, s, a in REQUESTS),
                "Missing or foreign new league allocation")
    return rows


def autosave_state(payload):
    """The address of Auto Save's state, 0 in a build without it or with its row switched back."""
    from . import nfl2k5_franchise_autosave as autosave
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    owned = {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == autosave.OWNER}
    if not owned:
        return 0
    getter = struct.unpack("<I", XbeImage(payload).read(autosave.ROW_VAS[0] + 20, 4))[0]
    return owned["data"]["va"] if 0 <= getter - owned["code"]["va"] < owned["code"]["size"] else 0


def code_for(payload, code_va, state_va):
    """The runtime, its settings, then the page's lists as this executable has them now."""
    from . import nfl2k5_new_league_code as assembly
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    out = bytearray(assembly.CODE)
    for off, kind, _symbol, value in assembly.RELOCATIONS:
        target = code_va + value + struct.unpack_from("<I", out, off)[0] - (code_va + off if kind == 2 else 0)
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    struct.pack_into("<II", out, assembly.LABELS["nl_config"] + 8, state_va, autosave_state(payload))

    def add(content):
        out.extend(bytes(-len(out) % 4))
        at = code_va + len(out)
        out.extend(content)
        return at

    def label(name):
        return code_va + assembly.LABELS[name]

    title = add((ROW_TITLE + "\0").encode("utf-16-le"))
    events = bytearray(image.read(EVENTS_VA, EVENTS_SIZE))
    for at in range(0, EVENTS_SIZE - 8, 8):
        event, record = struct.unpack_from("<2I", events, at)
        if event in HANDLERS:
            va, field, name = HANDLERS[event]
            require(record == va, "Foreign event list on the new league page")
            content = bytearray(image.read(va, RECORD_SIZE))
            struct.pack_into("<I", content, field, label(name))
            require(not any(content[RECORD_USED - 4:]), "Foreign event record on the new league page")
            struct.pack_into("<I", events, at + 4, add(content[:RECORD_USED]))
    events_va = add(events)
    rows = [image.read(ROWS_VA + ROW_SIZE * i, ROW_SIZE) for i in range(ROW_COUNT + 1)]
    rows.insert(AFTER_ROW, struct.pack("<13I", 5, title, 0, SWITCH_HIGHEST, SWITCH_LOWEST, label("nl_get"), label("nl_toggle"),
                                       label("nl_toggle"), label("nl_text"), SWITCH_WIDTH, 0, 0, 0))
    rows_va = add(b"".join(rows))
    require(len(out) <= CODE_SIZE, "The new league code exceeds its allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc"), events_va, rows_va


def pointer_sites(events_va, rows_va):
    return [("new_league_events", EVENTS_POINTER, struct.pack("<I", EVENTS_VA), struct.pack("<I", events_va)),
            ("new_league_rows", ROWS_POINTER, struct.pack("<I", ROWS_VA), struct.pack("<I", rows_va))]


def installed_sites(payload):
    rows = _allocations(payload)
    if not rows or _recognize(payload) == "retail":
        return []
    _, events_va, rows_va = code_for(payload, rows[OWNER]["va"], rows[STATE_OWNER]["va"])
    return pointer_sites(events_va, rows_va)


def _recognize(payload):
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    rows = _allocations(payload)
    require(hashlib.sha256(b"".join(image.read(va, size) for va, size in GUARDS)).hexdigest() == GUARD_SHA256,
            "Foreign new league page")
    if not rows:
        require(rdata.status(payload, pointer_sites(EVENTS_VA, ROWS_VA)) == "retail", "Foreign new league page pointers")
        return "retail"
    want, events_va, rows_va = code_for(payload, rows[OWNER]["va"], rows[STATE_OWNER]["va"])
    state = rdata.status(payload, pointer_sites(events_va, rows_va))
    require(state != "foreign", "Foreign new league page pointers")
    have = image.read(rows[OWNER]["va"], CODE_SIZE)
    if have == want:
        return state
    if state == "retail":
        require(have == b"\xcc" * CODE_SIZE, "Foreign new league code")
        return "retail"
    # the same runtime with an older copy of the page's rows or another Auto Save address
    config = _config_at()
    require(have[:config] == want[:config] and have[config + 16:events_va - rows[OWNER]["va"]]
            == want[config + 16:events_va - rows[OWNER]["va"]], "Foreign new league code")
    return "previous"


def _config_at():
    from . import nfl2k5_new_league_code as assembly
    return assembly.LABELS["nl_config"]


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload, *, enabled=True):
    """Install the row and the defaults, renew the copied rows, or give the page its own lists back (the space stays)."""
    from . import nfl2k5_rdata_sites as rdata
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    require(type(enabled) is bool, "The new league settings must be on or off")
    try:
        state = _recognize(payload)
    except _ERRORS as exc:
        raise NewLeagueError(f"foreign/mixed new league input: {exc}") from exc
    common = dict(owner=OWNER, runtime_witnessed=False)
    if state == ("applied" if enabled else "retail"):
        return payload, dict(common, status="already_applied" if enabled else "retail", changed_bytes=0, edits=[])
    before, allocation_receipt = payload, {}
    if not _allocations(payload):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "The new league settings need the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    rows = _allocations(payload)
    code_va = rows[OWNER]["va"]
    want, events_va, rows_va = code_for(payload, code_va, rows[STATE_OWNER]["va"])
    sites = pointer_sites(events_va, rows_va)
    edits = []
    if enabled:
        have = XbeImage(payload).read(code_va, CODE_SIZE)
        if have != want:
            payload, _ = space.install_code(payload, OWNER, want, previous=have if state == "previous" else None)
        payload, receipt = rdata.apply(payload, sites, "new league page")
        edits = receipt["edits"]
    else:
        payload, receipt = rdata.apply(payload, [(n, va, new, old) for n, va, old, new in sites], "new league page")
        edits = receipt["edits"]
    require(space.status(payload) == "applied" and _recognize(payload) == ("applied" if enabled else "retail"),
            "New league settings postcondition failed")
    return payload, dict(common, status="applied" if enabled else "retail",
                         before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(payload).hexdigest(),
                         changed_bytes=space.count_differing_bytes(before, payload), file_growth=len(payload) - len(before),
                         allocation=allocation_receipt, code_va=hex(code_va), edits=edits, autosave_default=bool(autosave_state(payload)),
                         reservations=[r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)])
