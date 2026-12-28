"""Practice in MyNFL and MyCareer: your own club, and no way to swap it on Team Select (beta 81).

The triggers there let you take other teams whose depth charts you cannot touch. Practice of your own club is your club
against your club.

Practice from the Coach's Desk (``nfl2k5_franchise_practice``) and from the MyCareer apartment opens the same Team Select
screen (0x5275F8) as Practice from the main menu. Both teams are already set when it opens; there the triggers step
through the teams and both triggers together spin a random one. Read in the program:

* the screen's first event (0x2C21C0) calls the common set-up 0x2C1950 with flow 3 and ESI = the screen manager. The set-up
  writes 1 into 0xACF66C, the game's own switch for the random spin (read by 0x2C0F10 and 0x2C1B60);
* the button loop calls 0x2C2240 (next team) and 0x2C2310 (previous team), each with two arguments;
* the draw event (0x2C1250) writes the two team names with 0x6BC30, whose second argument puts buttons beside a text: 1 is
  L and R with their arrows, 2 the sticks (the uniform row), 0 nothing;
* event 4 (0x2C16B0) puts "for Random Team" into the button help unless 0x128C70 says the console is on Xbox Live.

What this owner does, whenever the screen below Team Select is neither the main menu's Scrimmage Settings (0x501834)
nor Game Modes itself (0x5015CC):

* from the Coach's Desk of a franchise both sides become the club whose menus are open (0xE3C0A0, set by 0x13EC90), not
  simply the first club with a coach at the controls, so a second or third club of your own practises with its own men;
* the switch 0xACF66C is put to 0 after the set-up, which stops the spin, and with it at 0 the triggers do nothing, L
  and R do not stand beside the names, and the button help does not offer a random team.

The side of each controller and the uniforms can still be chosen. MyCareer keeps the two clubs it has set: the created
player exists once on the disc, and with his club on both sides he would stand on the field twice. Practice from the main
menu keeps its free choice of teams.
"""
from __future__ import annotations

import struct

from . import nfl2k5_franchise_practice as desk
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_late_page import LatePage, LatePageError, branch

OWNER = "nfl2k5_practice_club_lock"
CODE_SIZE = 0xA0
SETUP_VA, NEXT_VA, PREVIOUS_VA, ONLINE_VA, TEXT_VA = 0x2C1950, 0x2C2240, 0x2C2310, 0x128C70, 0x6BC30
RETAIL_SETTINGS = desk.SCRIM_DESCRIPTOR_VA
GAME_MODES = 0x5015CC                # the 2-Minute Drill opens Team Select straight from here, with a free choice of teams
DESK_SETTINGS = desk.CAVE_DESCRIPTOR_VA
SPIN, LEAGUE, MENU_CLUB = 0xACF66C, 0xE576A0, 0xE3C0A0
FRANCHISE = 2
SITES = (("practice_team_select_enter", 0x2C21C8, SETUP_VA, "enter"),
         ("practice_next_team", 0x2C2503, NEXT_VA, "next"),
         ("practice_previous_team", 0x2C252F, PREVIOUS_VA, "previous"),
         ("practice_random_help", 0x2C16B8, ONLINE_VA, "help"),
         ("practice_first_name", 0x2C13BA, TEXT_VA, "name"), ("practice_second_name", 0x2C13FD, TEXT_VA, "name"))
GUARDS = (("Team Select set-up", 0x2C1950, 0x7D, "7f97f6365a2dddc7ae6e8bb91670c2cd1a1ea1d01f1e4b9de9003bfdab3e7b82"), ("practice Team Select event", 0x2C21C0, 0xF, "0e07f9bdc99ad743158687949985b56bdca09c44addf606ecde077137057494c"),
          ("Team Select button help", 0x2C16B0, 0x35, "cda877b74b67f39a7423f8e6872fad12e2584840e732ea68154aa8318e3f16f1"), ("Team Select button loop", 0x2C24E5, 0x57, "79bd2615374da162823dc17d05043427944a983683c3b308ec326739b1058c88"),
          ("Team Select names", 0x2C137C, 0x86, "09d4b6cd054cf142465b65f7f8f903c6fdeb989637815d9751699667c9ae0c22"),
          ("club of the open menus", 0x13EC80, 6, "2fb0f36c9ee13b2ca176f8ab3c4418f7061b6ee2b6f3ee4bdd109d204c43c667"),
          ("setter of that club", 0x13EC90, 7, "b6bfefcd1ddc7159a4e5679968247b35f30618478739af6a2787770b1885d687"))


def code_for(va):
    from .nfl2k5_moment_context import _Asm
    word = lambda v: struct.pack("<I", v).hex()                  # noqa: E731
    a = _Asm(va)
    a.label("enter")                                             # eax = 3 (the flow), esi = the screen manager
    a.b("50 8b8e00010000 8b54cef8")                              # push eax; ecx = depth; edx = the screen below
    a.b("81fa" + word(GAME_MODES)); a.j8("74", "free")
    a.b("81fa" + word(RETAIL_SETTINGS)); a.j8("75", "own")
    a.label("free")
    a.b("58"); a.j32("e9", SETUP_VA)                             # from the main menu: as ever
    a.label("own")
    a.b("81fa" + word(DESK_SETTINGS)); a.j8("75", "set")         # MyCareer has set its own two clubs
    a.b("833d" + word(LEAGUE) + f"{FRANCHISE:02x}"); a.j8("75", "set")
    a.b("8b0d" + word(MENU_CLUB) + "85c9"); a.j8("74", "set")
    a.b("51"); a.j32("e8", desk.SET_TEAM_A_VA); a.b("59"); a.j32("e8", desk.SET_TEAM_B_VA)
    a.label("set")
    a.b("58"); a.j32("e8", SETUP_VA)
    a.b("8325" + word(SPIN) + "00 c3")
    for name, target in (("next", NEXT_VA), ("previous", PREVIOUS_VA)):
        a.label(name)
        a.b("833d" + word(SPIN) + "00"); a.j8("74", "nothing"); a.j32("e9", target)
    a.label("nothing"); a.b("33c0 c20800")                       # xor eax,eax ; ret 8, as the handlers end
    a.label("help")
    a.b("833d" + word(SPIN) + "00"); a.j8("74", "no_help"); a.j32("e9", ONLINE_VA)
    a.label("no_help"); a.b("33c0 40 c3")
    a.label("name")                                              # ecx = text, edx = its buttons
    a.b("833d" + word(SPIN) + "00"); a.j8("75", "text"); a.b("33d2"); a.label("text"); a.j32("e9", TEXT_VA)
    code, labels = a.assemble()
    return code, labels


def _sites(labels):
    return [(name, at, branch(at, target), branch(at, labels[label])) for name, at, target, label in SITES]


PAGE = LatePage(OWNER, CODE_SIZE, code_for, _sites, GUARDS, "the club lock of practice")
REQUESTS = (PAGE.request,)
status, can_install, verify, revert = PAGE.status, PAGE.can_install, PAGE.verify, PAGE.revert


def apply(payload):
    """Only over the Coach's Desk Practice row; without it there is nothing to lock."""
    # its own settings screen is what the lock looks for; the row table around it has later owners on a full build
    if XbeImage(payload).read(DESK_SETTINGS, len(desk.clone_descriptor())) != desk.clone_descriptor():
        raise LatePageError("the Practice row of the Coach's Desk is not installed")
    return PAGE.apply(payload)


__all__ = ["CODE_SIZE", "GUARDS", "OWNER", "PAGE", "REQUESTS", "SITES", "apply", "can_install", "code_for", "revert",
           "status", "verify"]
