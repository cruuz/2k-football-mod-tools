"""The coin toss says what each answer gives, and no team ever kicks off in both halves (hotfix 81.2).

Noah, 2027-01-01: "we probably need to redo how people choose the coin toss to avoid this issue ... nobody wants to kick
both halves. That just isn't a scenario that needs to happen." Eight players had kicked off twice, or thought so.

The rule lives in the 2004 game itself: the answer stores who kicks off (0xB82B0 -> [0xE602F0]) and the second half starts
with the other team (0x158620). Its row "Kick" therefore always meant "kick off now, have the ball after halftime", which is
what deferring means. Only our own computer deferral broke it: it asked the person for the first half and then took the
second half for the computer whatever the answer was. ``nfl2k5_coin_defer`` revision 4 ends that: the computer takes the row
itself. This module is the other half, the same bytes in every edition (Full, LITE, an updated v0.9 disc, any Build options):

* The winner's two rows: "Defer" - "You kick off now. Your ball after halftime." and "Receive" - "Your ball first. Theirs after
  halftime." The heading says who won. The cursor starts where it did, on Receive. The rows are filled before the question is
  handed to the screen, which draws its own copy.
* After a computer's answer the notice says what it means for the person: "Ravens deferred" - "You get the ball first. They
  get it after halftime." / "Ravens will receive" - "You get the ball after halftime."
* Two people on two teams, or nobody: the words name the clubs, and both people see the notice after either answer.
* The second half starts as in 2004, without a card: the kickoff's play menu is open by then, and a pop-up is never seen.
* Overtime has no deferral: "Kick off" - "They get the ball first. You get it next." Where the first score wins (2004's rule,
  or a moment of an old season) the line ends after the first sentence.
* The goal: at the opening toss the team that kicks off picks it, as in the NFL (rule 4-2-2: who defers the choice leaves
  receiving to the other team and has the goal). In 2004 the loser of the toss always did. In overtime the loser still does;
  the original gave him the wrong goal when the winner kicked off, because the game stores the goal of the kicking team.

Room: the game's code for the six answers was six copies of one routine. They share one now, in the same bytes
(tools/coin_toss/toss.s). The words are kept in single bytes and written out wide. No space is taken from anybody.
One bit of the game's flag word 0xE602FC, 31, which no code of the game or the mod uses, remembers that the winner of the
opening toss deferred; the word is cleared with every new game (0x55E20).
"""
from __future__ import annotations

import struct

from . import nfl2k5_coin_toss_code as assembly
from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_coin_toss"
BUILD_CAPTION = "Coin toss: what each answer gives"
HELP_TEXT = ("The coin toss says what you get. \"Defer\": you kick off now and get the ball after halftime. \"Receive\": you get the ball "
             "first, the other team after halftime. When the computer wins the toss, the card says what its answer means for you. "
             "Every team kicks off exactly one half.")
SHOW_CALL = 0x25E1A7                                         # a question of the toss goes to the screen (call 0x8ACF0)
LABEL_DEFER = 0xE8B658                                       # the first row's word, "Kick", and its 12 bytes

#: the original bytes of every place
RETAIL = {
    "sides": bytes.fromhex(
        "a18891c3008b0d8c91c30081ec040200003bc156577507e8743ae0ffeb05e87d3ae0ff8b3d8c91c3008b158891c30033c93bd70f95c18bf0"
        "418bf9b901000000e8eba0e5ffe8b6fdffff85c07574833d80ffe50008751ba14c01e60085c0751268000100008d5424108bcee8f0e3faff"
        "eb148b960401000068000100008d4c2410e89a28ddff8d4c24088d44240c51bafcb3e800b99491c3008944240ce89ec1deff6800820b0068"
        "9491c300683cb4e8005633ffe867fdffff5f5e81c404020000c35f5e81c404020000e9719fe5ff90a18891c3008b0d8c91c30081ec040200"
        "003bc156577507e8a439e0ffeb05e8ad39e0ff8b3d8c91c3008b158891c30033c93bd70f95c18bf0418bf933c9e81ea0e5ffe8e9fcffff85"
        "c07574833d80ffe50008751ba14c01e60085c0751268000100008d5424108bcee823e3faffeb148b960401000068000100008d4c2410e8cd"
        "27ddff8d4c24088d44240c51ba50b4e800b99491c3008944240ce8d1c0deff6800820b00689491c300683cb4e8005633ffe89afcffff5f5e"
        "81c404020000c35f5e81c404020000e9a49ee5ff90909090"
    ),
    "question": bytes.fromhex(
        "a18891c3008b0d8c91c30081ec0c0200003bc156577507e8d438e0ffeb05e8dd38e0ff8b3d8c91c3008b158891c30033c93bd70f95c18bf0"
        "a180ffe5004183f8088bf9751ba14c01e60085c0751268000100008d5424188bcee862e2faffeb148b960401000068000100008d4c2418e8"
        "0c27ddff"
    ),
    "answers": bytes.fromhex(
        "a18891c3008b0d8c91c30081ec040200003bc156577507e8c436e0ffeb05e8ad36e0ff8b3d8c91c3008b158891c30033c93bd70f94c18bf0"
        "c7059091c30001000000418bf9b97c000000e82198e0ffb901000000e8d79ce5ffe8e2f9ffff85c0756ca18c91c30085c0c7442408ecb5e8"
        "007508c7442408f8b5e8008d44240850ba04b6e800b99491c300e8f1bddeff8d4c240c8d542408894c240852ba18b6e800b91492c300e8d5"
        "bddeff6860e32500689491c300683cb4e80056bf1492c300e89bf9ffff5f5e81c404020000c35f5e81c404020000e905fdffff9090909090"
        "a18891c3008b0d8c91c30081ec040200003bc156577507e8e435e0ffeb05e8cd35e0ff8b3d8c91c3008b158891c30033c93bd70f94c18bf0"
        "a180ffe5004183f8088bf9751ba14c01e60085c0751268000100008d5424108bcee862dffaffeb148b960401000068000100008d4c2410e8"
        "0c24ddffb97d000000c7059091c30000000000e80897e0ff33c9e8c19be5ffe8ccf8ffff85c0756ca18c91c30085c0c7442408ecb5e80075"
        "08c7442408f8b5e8008d44240850ba04b6e800b99491c300e8dbbcdeff8d4c240c8d542408894c240852ba34b6e800b91492c300e8bfbcde"
        "ff6860e32500689491c300683cb4e80056bf1492c300e885f8ffff5f5e81c404020000c35f5e81c404020000e9effbffff90909090909090"
        "9090909090909090"
    ),
    "heading": bytes.fromhex(
        "85c0c744240cecb5e8007508c744240cf8b5e8008d4c240c51ba04b6e800b99491c300e81cbcdeff"
    ),
    "faces": bytes.fromhex(
        "81ec0402000057b976000000c7058891c30001000000e8a595e0ffbf02000000e86bf7ffff85c00f8582000000833d80ffe500087520a14c"
        "01e60085c075176800010000e8e733e0ff8d54240c8bc8e89cddfaffeb19e8d533e0ff8b900401000068000100008d4c240ce84122ddff8d"
        "4c24048d44240851ba74b6e800b99491c30089442408e845bbdeff6880250a00689491c300683cb4e800e89133e0ff5033ffe809f7ffff5f"
        "81c404020000c35f81c404020000e9953ce4ff909090909081ec0402000057b977000000c7058891c30000000000e8e594e0ffbf02000000"
        "e8abf6ffff85c00f8582000000833d80ffe500087520a14c01e60085c075176800010000e82733e0ff8d54240c8bc8e8dcdcfaffeb19e815"
        "33e0ff8b900401000068000100008d4c240ce88121ddff8d4c24048d44240851ba98b6e800b99491c30089442408e885badeff6890250a00"
        "689491c300683cb4e800e8d132e0ff5033ffe849f6ffff5f81c404020000c35f81c404020000e9e53be4ff9090909090"
    ),
    "label_defer": bytes.fromhex(
        "4b00690063006b0000000000"
    ),
    "show_call": bytes.fromhex(
        "e844cbe2ff"
    ),
}


def _new():
    call = lambda place, name: b"\xe8" + struct.pack("<i", assembly.LABELS[name] - place - 5)
    return {**{name: raw for name, (_at, raw) in assembly.CODE.items()},
            "label_defer": "Defer\0".encode("utf-16le"),
            "show_call": call(SHOW_CALL, "rows")}


def sites():
    """(label, address, the original's bytes, ours)"""
    places = {**{name: at for name, (at, _raw) in assembly.CODE.items()}, "label_defer": LABEL_DEFER, "show_call": SHOW_CALL}
    return [(name, places[name], RETAIL[name], raw) for name, raw in _new().items()]


def status(payload):
    return rdata.status(payload, sites())


def apply(payload):
    """In place, no allocation."""
    patched, receipt = rdata.apply(payload, sites(), OWNER)
    return patched, dict(receipt, owner=OWNER, status="applied", reservations=[])


def neighbor_sites(payload):
    """For owners that pin parts of the toss (nfl2k5_coin_defer): our sites when exactly our bytes stand there."""
    return sites() if status(payload) == "applied" else []
