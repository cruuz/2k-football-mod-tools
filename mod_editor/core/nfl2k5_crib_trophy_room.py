"""The Crib keeps only the Trophy Room side: the shop is cut. EXPERIMENTAL (b778 xs1; 10/22).

Only the trophy room with the awards stays, everything else of the Crib is cut (10/22). Job pg2 renames "The Crib" to "Trophy Room"; this owner only removes things.

How the Crib works (static disassembly of the USA executable, xs1 emulator runs cribC2..C4):
* The Crib is one native screen (descriptor 0x524FA0) with a state word at 0xAC7448 (1..25), set only through
  0x276810 (SetCribState, the new state on the stack). Draw and input dispatch on it (tables 0x275EB4, 0x27861C).
  State 1 loads the room; 3 is the free-look room; 6/7 are the trophy cabinets and the TROPHY VIEWER (0x273070);
  12 is the "NEW CATALOG AVAILABLE / unlock one of the following catalogs" shop popup (0x274400 / input 0x278150).
* Entering, state 1 asks 0x275B00 "is a new catalog available?" and goes to 12 (the shop) instead of 3 (the room)
  when one is: 0x277185 ``je 0x277195`` (to ``push 3``) falls through to ``push 0xC``. State 2 (first visit)
  goes to 12 on A at 0x2771FF ``push 0xC``.
* START opens the Crib options list, row table 0x524CA0 (0x34-byte rows, kind 3 ends it): User Card, Catalogs
  (the shop, submenu 0x523A48), Crib Items (the item shop, 0x523F50), Milestone Info, Exit.
* Room furniture, the arcade games, jukebox, home theater, bobbleheads and the celebrity phone are items bought
  with Crib Credits from those catalogs. The trophies are earned, never bought.

What this owner changes (in-place edits, no allocation):
* 0x277185 ``74 0E`` -> ``EB 0E``: entering always goes to the room (state 3), never to the catalog popup.
* 0x2771FF ``6A 0C`` -> ``6A 03``: the first-visit screen continues to the room, not the catalog popup.
* The options list becomes User Card, Milestone Info, Exit (the two shop rows removed, the table ends after Exit;
  the freed rows are zero). Nothing left on screen leads to a removed screen.
* The Crib's 16 calls of the item-ownership test (OWNED_CALLS) answer "not owned", and a gate on SetCribState
  (CUT_STATES) turns every item screen into the plain room: arcade games, bobbleheads, catalogs, Crib Items,
  celebrity phone, movies and the LED ticker can no longer open, whatever a profile bought. Decor placed earlier stays
  as static props (see CUT_STATES). The save is untouched (switching this off shows the items again), and the game's
  own unlockables check outside the Crib keeps every team, stadium, movie, cheat and celebration bought earlier.
* Crib Credits are no longer shown (credit_sites): nothing can be bought with them.
* The places in the room beside the cabinets offer nothing any more (SPOTS): games placed earlier could still be started.
Kept: the room, the trophy cabinets and TROPHY VIEWER, User Card, Milestone Info, Exit. Crib Credits still accrue
in the save (harmless, not shown). The 23 Crib movies are cut separately by ``nfl2k5_crib_reclaim`` (417 MB of disc).
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_crib_trophy_room"
EVIDENCE = "EXPERIMENTAL"
REQUESTS = ()
BUILD_CAPTION = "The Crib: keep only the Trophy Room (removes the shops)"
# b780-b13 (10/28): plain words about what this option does, that all three
# presets tick it, and how to get the whole Crib back (untick it and build; the save itself is never changed).
HELP_TEXT = ("EXPERIMENTAL. Ticked, the Crib keeps only the room, your trophies, User Card and Milestone Info. The catalog "
             "popup, the Catalogs and Crib Items shops, the arcade games, bobbleheads, celebrity phone, movies and scrolling "
             "sign no longer open, even for items a profile already bought. What the shop sold for use outside the Crib is "
             "free for everybody: the cheats, the ten celebrations, the nine celebrity teams and four extra stadiums. Your "
             "save is not changed. All three presets tick this. Untick it to keep the whole Crib: a disc "
             "built without it shows everything the profile bought again. The name is a separate option, The Crib is now "
             "the Trophy Room.")
ROW = 0x34
OPTIONS = 0x00524CA0                 # User Card, Catalogs, Crib Items, Milestone Info, Exit, end
RETAIL_OPTIONS_SHA256 = "84676015b6b79fab7f54ec158c0de81ee2ce73f54d79b2848d2057451f1d05ab"   # 6 rows
ENTRY = ("crib_entry_skips_catalog_popup", 0x00277185, bytes.fromhex("740e"), bytes.fromhex("eb0e"))
# The Crib's own calls of the profile's item-ownership test 0x13FBA0 (stdcall, one stack argument; per-profile 64-bit
# variant masks at 0xBC7150 + item * 8). Each becomes "add esp, 4 / xor eax, eax": inside the Crib nothing bought is
# owned, so bought furniture, games, jukebox, theater, bobbleheads and phone are neither drawn nor offered as hotspots.
# The game's other caller (0x10E912, the unlockables check for teams, stadiums, movies, cheats, celebrations and
# soundtracks bought earlier) is NOT touched, so nothing unlocked outside the Crib is lost.
OWNED_CALLS = (0x0026FED1, 0x0026FF31, 0x0026FF89, 0x00270424, 0x00270456, 0x002706D0, 0x00271E90, 0x00272171,
               0x002721D0, 0x00272270, 0x00272381, 0x002723E2, 0x00272489, 0x0027352B, 0x00274AE1, 0x00277C3D)
IS_OWNED = 0x0013FBA0
NOT_OWNED = bytes.fromhex("83c40431c0")   # add esp, 4 ; xor eax, eax
# Every Crib screen change goes through SetCribState 0x276810 (state on the stack). A gate in front of it turns every
# item screen into the plain room (state 3): 5 arcade games, 8/9 bobblehead case and viewer, 12..16 catalog popup,
# catalogs, catalog items and Crib Items, 18..20 celebrity phone / challenge / recap, 21/22 movies, 23 LED ticker.
# Kept: 1/2 loading and first visit, 3 room, 4 zoom, 6/7 trophy cabinets and TROPHY VIEWER, 10/11 User Card and its
# milestone pages, 17 MILESTONE INFO, 24/25 exit. Placed decor stays as static room props (the room is built from the
# profile's placement table, which also holds the default furniture, walls and floors; nothing in the save changes).
CUT_STATES = (5, 8, 9, 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 23)
STATE_MASK = sum(1 << n for n in CUT_STATES)
SET_STATE = ("crib_state_gate", 0x00276810, bytes.fromhex("558bec83e4f0"), None)   # push ebp; mov ebp, esp; and esp, -16
SET_STATE_RESUME = 0x00276816
# The gate lives in the catalog popup's draw routine (state 12, 0x274400..0x274502, 258 bytes), called only from the
# draw table entry for state 12 (0x275DE2). The gate makes state 12 impossible, so that routine is dead code.
GATE_VA, GATE_ROOM = 0x00274400, 0x102
RETAIL_GATE_ROOM = bytes.fromhex(
    "558bec83e4f081ec9002000068cce3e8006a01e818fdffff8d4c2410e8ff24ddffb902000000e825b4e7ff8bd08d4c24"
    "10e87a25ddffbac0c0c0ff8d4c2410e80c27ddffba030000008d4c2410e8ae25ddff8b0d5474ac00e8a328f2ff85c068"
    "0000a041680000b8428d4c2418680000a0430f848a000000e8f325ddff8b0d5474ac00e818e2f1ff8944240c8d44240c"
    "50baf8e3e8008d8c2494000000e85e5fddff8d9424900000008d4c2410e8bed7e7ff680000a041680000f042680000a0"
    "438d4c241ce8a625ddffba40e4e8008d4c2410e898d7e7ff680000a041680000bc43680000a0438d4c241ce88025ddff"
    "baa0e4e8008d4c2410e872d7e7ff8be55dc3")


def gate_code():
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(GATE_VA)
    a.b("50")                                        # push eax (SetCribState's eax input)
    a.b("8b442408")                                  # mov eax, [esp+8]  (the requested state)
    a.b("83f81f")                                    # cmp eax, 31
    a.j8("77", "keep")                               # ja keep
    a.b("51")                                        # push ecx
    a.b("b9" + struct.pack("<I", STATE_MASK).hex())  # mov ecx, mask
    a.b("0fa3c1")                                    # bt ecx, eax
    a.b("59")                                        # pop ecx (flags kept)
    a.j8("73", "keep")                               # jnc keep
    a.b("c744240803000000")                          # mov dword [esp+8], 3  (the room)
    a.label("keep")
    a.b("58")                                        # pop eax
    a.b("558bec83e4f0")                              # the replaced prologue
    a.jmp_abs(SET_STATE_RESUME)
    body = a.assemble()
    require(len(body) <= GATE_ROOM, "Crib state gate exceeds its dead routine")
    return body


# The places to stand in the room (0x51AD30, 20 bytes each) name what A opens there. Games a profile had PLACED before the cut
# were still offered (the test 0x26F640 looks at what is placed, not at what is owned): A then loaded the darts, whose file is
# only a stub on our disc, and "Home Theater", "Bobblehead Case", "Jukebox" and the phone were offered to everybody. These places
# now offer nothing (the number of things at the place becomes 0; the object stays, the zoom reads its camera without a check): one
# can still stand there and look around. The cabinets 17..22 keep theirs. Per place: the object and how many things it offered.
SPOTS = {23: (0xAC7290, 3), 24: (0xAC7250, 3), 25: (0xAC7210, 3), 26: (0xAC71D0, 3), 31: (0xAC7190, 3), 32: (0xAC7150, 3),
         40: (0xAC7110, 3), 47: (0xAC70D0, 1), 49: (0xAC7090, 1), 55: (0xAC7050, 1), 59: (0xAC7010, 1)}


def spot_sites():
    return [(f"crib_place_{n}_offers_nothing", va, struct.pack("<I", count), bytes(4)) for n, (va, count) in SPOTS.items()]


def _jump(op, at, to):
    return op + struct.pack("<i", to - at - len(op) - 4)


def _text(text, room):
    raw = text.encode("utf-16-le") + b"\0\0"
    require(len(raw) <= room, f"{text!r} does not fit its place")
    return raw.ljust(room, b"\0")


def credit_sites():
    """No Crib Credits on screen: the one place that takes them (0x271EF0, "buy") belongs to the closed shop. The count in the
    profile goes on as before and the save is the game's. What is shown instead is how many trophies are new."""
    new_line = (b"\x8b\xcf" + _jump(b"\xe8", 0x10F187, 0x191CE0)            # mov ecx, edi ; the profile's history
                + b"\x97\x50" + _jump(b"\xe8", 0x10F18E, 0x10F0A0)          # xchg eax, edi ; push eax ; how many are new
                + b"\x5f\x85\xc0" + _jump(b"\x0f\x84", 0x10F196, 0x10F225)  # pop edi ; test eax, eax ; je: the next profile
                ).ljust(31, b"\x90")
    return [
        ("credits_after_a_game", 0x0010F185, bytes.fromhex(
            "8bc7e844f0ffff85c00f84910000008bcfe8452b08006a015057e83cffffff"), new_line),
        ("credits_after_a_game_text", 0x00E70D58, _text("%s%s has earned %u Crib Credits", 64), _text("%s%s, new trophies: %u", 64)),
        ("credits_total_counts_milestones", 0x0010F0BC, _jump(b"\xe8", 0x10F0BC, 0x10EFF0) + b"\x03\xd8", b"\x43".ljust(7, b"\x90")),
        ("credits_in_the_milestone_box", 0x0010F62A, bytes.fromhex("8bce"), bytes.fromhex("eb37")),        # past both sentences
        ("credits_page_ends_with_the_milestones", 0x0010ED78, bytes.fromhex("8b0ddc3bba"), bytes.fromhex("478bc7eb11")),
        ("credits_page_no_points", 0x00110A2A, bytes.fromhex("8bce"), bytes.fromhex("eb99")),               # an empty cell
        ("credits_page_total_text", 0x00E710B8, _text("MILESTONE POINTS TOTAL", 48), _text("NEW TROPHIES", 48)),
    ]


# What the shop sold for use outside the room. The game asks 0x10E8F0 "is item N owned"; item 0 is its own word for "free for all",
# so an entry is unlocked by writing 0 where its item number stands. One place per entry: each can stay closed on its own, nothing
# is written into a profile, and with this option off the shop and its prices are the original's. The cut room itself never asks
# 0x10E8F0 (it asks 0x13FBA0, OWNED_CALLS), so its games, phone and theater stay closed.
# (name, item, the places of its number)
CHEATS = (("Power Pocket", 0x140, 0x10EF31, 0x110C64), ("Stick Um", 0x142, 0x10EF3F, 0x110C85), ("Da Juice", 0x144, 0x10EF4D, 0x110CA6),
          ("Crusher", 0x143, 0x10EF5B, 0x110CC7), ("Crazy Kick", 0x141, 0x10EF69, 0x110CE8), ("Kickin' or Stickin'", 0x13F, 0x10EF77, 0x110D09),
          ("Big Head Mode", 0x151, 0x10EF85, 0x110D2A), ("Mini Mode", 0x150, 0x10EF93, 0x110D4B))
CELEBRATIONS = tuple((name, 0x130 + i, 0x5859A8 + 8 * i) for i, name in enumerate((
    "The Bullseye", "To The Bank", "The Lazy Patch", "Let's Get Rolling", "Namu Navarro", "The Robot 2.0", "The Sprinkler",
    "The Herman", "The Typewriter", "The Wap")))
# (name, team number, item, place)
TEAMS = (("Cincinnati Electra Shock", 0x61, 0x126, 0xA97264), ("Bristol Swamis", 0x21, 0x127, 0xA9726C), ("Los Angeles Locos", 0x60, 0x128, 0xA97274),
         ("Baurtwell Funkmasters", 0x62, 0x129, 0xA9727C), ("Upper Darby Cheesesteaks", 0x5F, 0x12A, 0xA97284), ("Bristol Risky Picks", 0x5C, 0x12B, 0xA9728C),
         ("Los Angeles DreamTeam", 0x63, 0x12C, 0xA97294), ("Canton Hammerheads", 0x5E, 0x12D, 0xA9729C), ("Bristol Wingadoros", 0x5D, 0x12E, 0xA972A4))
# (name on our disc, file, item, place). s41 to s44 have no row in the stadium list any more: the Super Bowl hosts h41 to h44 stand
# there and were never locked.
STADIUMS = (("Future Aloha Stadium", "s39", 0x147, 0xA9721C), ("ESPN Stadium", "s48", 0x148, 0xA97224), ("Super Bowl LXI", "s40", 0x149, 0xA9722C),
            ("Ulterior Super Bowl", "s45", 0x14E, 0xA97254), ("Visual Concepts Dome", "s36", 0x14F, 0xA9725C))
# Named, never opened: the seven hidden free agents of 2004 (0x4F87AC: item, photo number). They are not on today's roster.
HIDDEN_PLAYERS = {0x114: ("Chris Berman", 0x1BA5), 0x115: ("David Arquette", 0x1BA9), 0x116: ("Funk Master Flex", 0x1BAB),
                  0x117: ("Jamie Kennedy", 0x1BA8), 0x118: ("Mel Kiper", 0x1BA3), 0x119: ("Steve-O", 0x1BAC), 0x11A: ("Trey Wingo", 0x1BA4)}


def unlock_sites():
    """Cheats and celebrations. Teams and stadiums: only those that have been played (team_sites, stadium_sites)."""
    rows = [(f"free_{name}", va, item) for name, item, *places in CHEATS + CELEBRATIONS for va in places]
    return [(name.lower().replace(" ", "_").replace("'", ""), va, struct.pack("<I", item), bytes(4)) for name, va, item in rows]


# A cheat stays on until somebody turns it off, and the eight switches (0xE601D8) lie in the block every save begins with: one turned
# on in Play Now would go along into the next MyNFL or MyCareer game. At the start of a league game (mode 6 and 7) they go off; the
# pause menu still offers them there, with the game's own warning. The code stands behind the gate, in the same dead routine.
CHEATS_OFF_VA, GAME_START, NEW_GAME = GATE_VA + 0x40, 0x110FC0, 0x10DFF0


def cheats_off_code():
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(CHEATS_OFF_VA)
    a.b("e8" + struct.pack("<i", NEW_GAME - CHEATS_OFF_VA - 5).hex())      # what stood at 0x110FC0
    a.b("a180ffe500")                                 # mov eax, [game mode]
    a.b("83e806")                                    # sub eax, 6  (6 playoffs, 7 season of MyNFL and MyCareer)
    a.b("83f801")                                    # cmp eax, 1
    a.j8("77", "done")                               # ja done
    a.b("33c0")                                      # xor eax, eax
    for i in range(8):
        a.b("a3" + struct.pack("<I", 0xE601D8 + 4 * i).hex())              # mov [switch], eax
    a.label("done")
    a.b("c3")
    return a.assemble()


def cheats_off_sites():
    body, at = cheats_off_code(), CHEATS_OFF_VA - GATE_VA
    return [("cheats_off_in_a_league_game", GAME_START, _jump(b"\xe8", GAME_START, NEW_GAME), _jump(b"\xe8", GAME_START, CHEATS_OFF_VA)),
            ("cheats_off_code", CHEATS_OFF_VA, RETAIL_GATE_ROOM[at:at + len(body)], body)]


# ESPN Stadium is the home of the Sarasota Seamen on our discs, with their name in both end zones. It stays closed, and the four
# celebrity teams that played there (Swamis, Risky Picks, Wingadoros, Hammerheads) get another home. The game sets the stadium of a
# game in one place (0x77470, its record in ecx): when that is ESPN Stadium and the home team is one of the four, the record with
# the number HOME_OF_THE_FOUR goes there instead. Rosters and saves are not touched.
HOME_VA, SET_STADIUM, STADIUM_NOW, HOME_NOW, ROSTER_ROOT = GATE_VA + 0x80, 0x77470, 0xE5FE64, 0xE5FE68, 0xB72918
ESPN_STADIUM, HOME_OF_THE_FOUR = 48, 36
RETAIL_SET_STADIUM = bytes.fromhex("890d64fee500c3")


def home_code():
    from .nfl2k5_draft_ai import _Asm
    word = lambda va: struct.pack("<I", va).hex()
    a = _Asm(HOME_VA)
    a.b("890d" + word(STADIUM_NOW))                  # what stood at 0x77470
    a.b("85c9"); a.j8("74", "out")                   # no record
    a.b("80797c%02x" % ESPN_STADIUM); a.j8("75", "out")
    a.b("50"); a.b("a1" + word(HOME_NOW))            # push eax ; mov eax, [home team]
    a.b("85c0"); a.j8("74", "done")
    a.b("0fb78018010000")                            # movzx eax, word [eax + 0x118]: the team's number
    a.b("83f821"); a.j8("74", "four")                # Swamis
    a.b("83e85c83f802"); a.j8("77", "done")          # 0x5C, 0x5D, 0x5E: Risky Picks, Wingadoros, Hammerheads
    a.label("four")
    a.b("51"); a.b("a1" + word(ROSTER_ROOT))         # push ecx ; mov eax, [the roster]
    a.b("8b48108b4014")                              # mov ecx, [eax + 0x10] ; mov eax, [eax + 0x14]: how many, the first
    a.label("next")
    a.b("49"); a.j8("78", "none")                    # dec ecx ; js: the list has no such record, ESPN Stadium stays
    a.b("80787c%02x" % HOME_OF_THE_FOUR); a.j8("74", "found")
    a.b("83e880"); a.j8("eb", "next")                # sub eax, -0x80
    a.label("found")
    a.b("a3" + word(STADIUM_NOW))
    a.label("none")
    a.b("59")
    a.label("done")
    a.b("58")
    a.label("out")
    a.b("c3")
    return a.assemble()


# RANDOM TEAM keeps drawing from the teams it could draw before: while Team Select spins (steps left at 0xACF680 home, 0xACF684
# away) the question "is this celebrity team open" (0x10E960) is answered with no. The question comes from Team Select's own team
# filter only. The demo game needs nothing: it draws from the 32 clubs and the created teams (0x639E0, 0xC09B0), never by this
# question.
SPIN_VA, SPIN_JUMP, IS_ITEM_OWNED = GATE_VA + 0xD0, 0x10E97E, 0x10E8F0


def spin_code():
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(SPIN_VA)
    a.b("a180f6ac00")                                # mov eax, [steps left, home]
    a.b("0b0584f6ac00")                              # or eax, [steps left, away]
    a.j8("75", "closed")
    a.b(_jump(b"\xe9", SPIN_VA + 13, IS_ITEM_OWNED).hex())                  # what stood there: is the item owned
    a.label("closed")
    a.b("33c0c3")                                    # xor eax, eax ; ret
    return a.assemble()


def spin_sites():
    body, at = spin_code(), SPIN_VA - GATE_VA
    require(at + len(body) <= GATE_ROOM, "the random team's rule exceeds its dead routine")
    return [("random_team_without_celebrities", SPIN_JUMP, _jump(b"\xe9", SPIN_JUMP, IS_ITEM_OWNED), _jump(b"\xe9", SPIN_JUMP, SPIN_VA)),
            ("random_team_without_celebrities_code", SPIN_VA, RETAIL_GATE_ROOM[at:at + len(body)], body)]


def home_sites():
    body, at = home_code(), HOME_VA - GATE_VA
    require(at + len(body) <= GATE_ROOM, "the four teams' home exceeds its dead routine")
    return [("home_of_the_four_teams", SET_STADIUM, RETAIL_SET_STADIUM, _jump(b"\xe9", SET_STADIUM, HOME_VA).ljust(7, b"\x90")),
            ("home_of_the_four_teams_code", HOME_VA, RETAIL_GATE_ROOM[at:at + len(body)], body)]


# Played on the R10 on 12/25, one quick game each: kits, field and boards load, the game starts, runs and is left again. The new home
# is the Visual Concepts Dome: indoors like ESPN Stadium, with the NFL shield at midfield and no team's name.
PLAYED_TEAMS = tuple(name for name, *_ in TEAMS)
PLAYED_STADIUMS = ("Super Bowl LXI", "Future Aloha Stadium", "Ulterior Super Bowl", "Visual Concepts Dome")   # not ESPN Stadium


# "Hey VIP1, you've got a phone call. Head to your Crib to see who's calling you!": in the cut room nobody can take that call. The
# box stays away when the program goes on at 0xEA0A2 as if a call were waiting already (jne becomes jmp): then no call is chosen,
# none is written into the profile, and nothing waits for an answer. With the pages of the 128 MB build nfl2k5_profile_pages does
# this, in the same six bytes; the 64 MB build has no such pages, so there it is done here (apply(..., no_call=True)).
PHONE = ("no_phone_call_from_the_crib", 0xEA0A2, bytes.fromhex("0f85a7000000"), bytes.fromhex("90e9a7000000"))
# The red phone that rings beside TROPHY ROOM in the main menu: 0xEA410 says whether a call or a message waits for a profile. A VIP
# saved in the original game often brings one along, and here nobody can take it, so the answer is no (xor eax,eax; ret). The pages
# of the 128 MB build draw a main menu without the phone.
PHONE_SIGN = ("no_phone_beside_the_trophy_room", 0xEA410, bytes.fromhex("568bf1"), bytes.fromhex("33c0c3"))
PHONES = (PHONE, PHONE_SIGN)


def phone_call(payload):
    """"comes", "never" or "foreign": whether the Crib's phone call, its box and its sign in the main menu, can still come."""
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    now = [image.read(va, len(old)) for _name, va, old, _new in PHONES]
    return "comes" if now == [p[2] for p in PHONES] else "never" if now == [p[3] for p in PHONES] else "foreign"


def later_sites():
    """What came after the first release of this option (12/24)."""
    return (spot_sites() + credit_sites() + unlock_sites() + cheats_off_sites() + home_sites() + spin_sites()
            + team_sites(PLAYED_TEAMS) + stadium_sites(PLAYED_STADIUMS))


def team_sites(names=()):
    """One team of the nine (TEAMS) each, by name."""
    return [(f"free_team_{number:x}", va, struct.pack("<I", item), bytes(4)) for name, number, item, va in TEAMS if name in names]


def stadium_sites(names=()):
    return [(f"free_stadium_{code}", va, struct.pack("<I", item), bytes(4)) for name, code, item, va in STADIUMS if name in names]


def gate_sites(payload=None):
    """The hook at SetCribState and the gate body over the dead state-12 draw routine (its retail bytes pinned)."""
    hook = (b"\xe9" + struct.pack("<i", GATE_VA - SET_STATE[1] - 5)).ljust(len(SET_STATE[2]), b"\x90")
    body = gate_code()
    return [(SET_STATE[0], SET_STATE[1], SET_STATE[2], hook),
            ("crib_state_gate_code", GATE_VA, RETAIL_GATE_ROOM[:len(body)], body)]


INTRO = ("crib_first_visit_skips_catalog_popup", 0x002771FF, bytes.fromhex("6a0c"), bytes.fromhex("6a03"))
GUARDS = (
    (0x002770E0, 0xF0, "1c329d177f236ac354cdcd35376cf5b81ec6b7260cb8a66c89d6f8edf89037eb"),   # state 1 input (entry)
    (0x002771D0, 0x40, "23a092b0d903136ae09434262125f0843e1e990638727ce6da5db19cf5bda4d9"),   # state 2 input (first visit)
    (0x00276810, 0x20, "c765078fa79d8f475d9c0869a37fb43c3183b34ff38d89f3e16e5da92f8fcfbd"),   # SetCribState
    (0x00275DE2, 0x05, "e9697da8dc4e23db1173594afa782a49e2c43df75752c8e45bcb18d664a94868"),   # state 12 draw call
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, UnicodeError, OSError)


class CribError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise CribError(message)


def options_after(retail_rows):
    """User Card, Milestone Info, Exit, the end row, then zeros (same 6-row span)."""
    rows = [retail_rows[i * ROW:(i + 1) * ROW] for i in range(6)]
    require(struct.unpack_from("<I", rows[5], 0)[0] == 3, "foreign Crib options terminator")
    out = rows[0] + rows[3] + rows[4] + rows[5]
    return out + bytes(6 * ROW - len(out))


def owned_call(va):
    return b"\xe8" + struct.pack("<i", IS_OWNED - va - 5)


def owned_sites():
    return [(f"crib_owns_nothing_{va:x}", va, owned_call(va), NOT_OWNED) for va in OWNED_CALLS]


def sites(retail_rows):
    return [ENTRY, INTRO, *gate_sites(), *owned_sites(), ("crib_options_rows", OPTIONS, bytes(retail_rows), options_after(retail_rows))]


def _recognize(payload):
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    states = set()
    current = image.read(OPTIONS, 6 * ROW)
    retail_rows = current
    if hashlib.sha256(current).hexdigest() != RETAIL_OPTIONS_SHA256:
        retail_rows = None  # not retail: only the exact applied form is accepted below
    edits = []
    for name, va, before, after in (ENTRY, INTRO, *gate_sites(), *owned_sites()):
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if raw == after else "foreign")
        edits.append((va, before))
    if retail_rows is not None:
        states.add("retail")
    else:
        states.add("applied" if _applied_rows_ok(current) else "foreign")
    require(states in ({"retail"}, {"applied"}), "foreign or mixed Crib trophy-room state")
    for name, va, before, after in later_sites():
        require(image.read(va, len(before)) in (before, after), f"foreign Crib site at {va:#x} ({name})")
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for at, before in edits:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"foreign Crib prerequisite at {va:#x}")
    return next(iter(states))


def missing(payload):
    """What a disc made before 12/24 still has of these: it counts as applied and gets them when the writer runs again."""
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    return [site for site in later_sites() if image.read(site[1], len(site[2])) == site[2]]


def _applied_rows_ok(current):
    """The applied table: rows User Card, Milestone Info, Exit (retail bytes), the end row, zeros."""
    rows = [current[i * ROW:(i + 1) * ROW] for i in range(6)]
    kinds = [struct.unpack_from("<I", r, 0)[0] for r in rows[:4]]
    labels = [struct.unpack_from("<I", r, 4)[0] for r in rows[:3]]
    return (kinds == [0, 0, 9, 3] and labels == [_USER_CARD, _MILESTONE, _EXIT] and not any(rows[4] + rows[5])
            and hashlib.sha256(b"".join(rows[:4])).hexdigest() == APPLIED_ROWS_SHA256)


# Retail row label pointers (UTF-16 strings in .string_) and the applied rows' digest (from the retail rows).
_USER_CARD, _MILESTONE, _EXIT = 0x00E9AC50, 0x00E9AC90, 0x00E9ACB0
APPLIED_ROWS_SHA256 = "7f13f7d5018988e049de2f95a12f4b0d8f8c44564023806df8934c66a1f6b812"


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload, *, no_call=False):
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    state = status(payload)
    require(state != "foreign", "foreign/mixed Crib input; rebuild from the original")
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    later = missing(payload)
    if no_call:
        require(phone_call(payload) != "foreign", f"foreign Crib site at {PHONE[1]:#x} or {PHONE_SIGN[1]:#x} (the phone call)")
        later += PHONES if phone_call(payload) == "comes" else []
    if state == "applied" and not later:
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    image = XbeImage(payload)
    retail_rows = image.read(OPTIONS, 6 * ROW)
    buf = bytearray(payload)
    edits = (sites(retail_rows) if state == "retail" else []) + later
    for _name, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"Crib site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(_recognize(result) == "applied", "Crib trophy-room postcondition failed")
    return result, dict(common, status="applied", changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        edits=[dict(label=n, va=hex(v), size=len(o)) for n, v, o, _w in edits])


__all__ = ["OWNER", "REQUESTS", "OPTIONS", "ENTRY", "INTRO", "OWNED_CALLS", "CUT_STATES", "SPOTS", "spot_sites", "credit_sites", "later_sites", "unlock_sites", "team_sites", "stadium_sites", "home_sites", "spin_sites", "PLAYED_TEAMS", "PLAYED_STADIUMS", "CHEATS", "CELEBRATIONS", "TEAMS", "STADIUMS",
           "HIDDEN_PLAYERS", "PHONE", "PHONE_SIGN", "PHONES", "phone_call", "missing", "owned_sites", "gate_code", "gate_sites", "GUARDS", "options_after", "sites", "status", "apply"]
