"""The whole NFL 2K5 roster record, decoded and encoded: the data layer behind ★ Rosters.

This is the studio's port of what Flying Finn's *NFL 2K5 GameSave Editor* (Glen Leskinen, 2005-2016)
and Bad_AL's *NFL2K5Tool* know about the 0x54 player record, plus the two things only Finn ever had --
the **contract block** and the **save signature** -- and the two things only the studio has: the
``+0x2C`` history-stream pointer and the ``+0x28`` rank/side depth semantics.  Field credit:
Flying Finn (Glen Leskinen) and Bad_AL; the map was re-verified byte for byte against the retail disc
``ROST`` resource before anything here was written (see ``FIELDS`` and the module tests).

Where the records live
----------------------
The Xbox roster save's ``SAVEGAME.DAT`` **is** the disc's ``ROST`` body: pack ``vc_53450030/0``,
outer entry 5, a 0x20-byte wrapper over a 0x90F60 body.  A franchise save carries the same block at a
constant ``+0x2E0`` prefix, and every pointer in it is field-relative (``target = field + i32 - 1``),
so the block is position independent -- ``RosterDocument`` finds it by its own ``ROST`` preamble and
works the same on a disc, a bare body and either kind of save.

The roster object is the block at ``+0x40``:

===========  ==========================================================================
obj+0x00/04  primary player count (2,479 retail) and the table (stride 0x54)
obj+0x08/0C  secondary player count (68 -- the class generator's templates) and its table
obj+0x18/1C  team count (52) and the team table (stride 0x1F4)
obj+0x20/24  college count (266) and the college table (stride 8: name pointer, index)
obj+0x38/3C  free-agent count (241) and a list of relative pointers to player records
obj+0x40/44  the season-stat pool ``nfl2k5_team_history`` rebuilds (used dwords, base)
obj+0x50/54  the generated draft-name pool ``nfl2k5_prospect_names`` rewrites
===========  ==========================================================================

A team record: 65 relative player pointers at ``+0x000``, nickname ``+0x104``, abbreviation
``+0x108``, label pair ``+0x110``, **player count byte** ``+0x11C``, city ``+0x138``, coach pointer
``+0x14C``, scheme word ``+0x150`` (0 = 4-3, 1 = 3-4, 2 = dual).  The pointer list is the depth
order: slot 0 is the top of the team's list, and moving a player up or down is a list rotation, which
is exactly how Finn's ↑↓ arrows behave.

The 0x54 record
---------------
``FIELDS`` covers **all 84 bytes with no gaps** -- every named field from Finn's grid plus one
explicitly named ``unknown_*`` field for every bit nobody has named yet (his ten hidden ``Unk``
columns and the record's zero padding).  That is what makes ``decode_record`` /``encode_record``
byte-exact on all 2,547 retail records: nothing is dropped, so nothing has to be guessed on the way
back out.  Editing one field rewrites only that field's bits.

The string pools
----------------
Player names are zero-terminated UTF-16LE strings packed **solid** into the body: 5,094 strings in
0x7B970..0x8B7D0, one per pointer, with **zero free bytes** (colleges sit immediately before at
0x79F5C, the generated-name pool immediately after).  So the pool cannot grow, and ``StringPool``
implements the only three honest moves, the same three ``nfl2k5_prospect_names`` uses:

1. **reuse** -- point at a string that already exists (this is Finn's shared-name trick, and it is
   how you beat the rename limit);
2. **rewrite in place** -- when the current string has no other user and the new one is no longer
   (a shorter name frees the tail as a reusable block);
3. **refuse** -- ``RosterPoolFull`` when neither works.  Nothing is ever written outside the span the
   pool was discovered from.

Position schemes
----------------
A position **code** is stable; what it MEANS is decided by the patches the disc carries, so this
module carries three views of the same 17 codes and every reader takes one (``POSITION_SCHEMES``):
``retail``, ``edge`` (``nfl2k5_edge_rename``: 16 prints EDGE, no code moves) and ``one_pool``
(``nfl2k5_position_pools`` + ``tools/nfl2k5_roster_reclassify``: 16 = EDGE, 15 = the interior,
11 = LB, and **10 is retired** -- it keeps its retail name on screen but no player carries it).
``detect_scheme`` reads a disc's own patch states through ``mod_build.inspect`` and falls back to
the records themselves (an empty OLB code in the primary pool is the reclassify signature); the
ratings, the jersey ranges and the depth chains stay keyed by the CODE, because that is what the
game indexes.

Save containers
---------------
``EXTRA`` = HMAC-SHA1(SigKey16, entire ``SAVEGAME.DAT``), 20 bytes.  ``SIG_KEY`` is the literal Finn
carries at file 0x247A88 of ``enf2k5editor.exe``; it is byte-identical to what the studio's own
``nfl2k5_save_writer.derive_sig_key`` computes from the retail XBE certificate (asserted by the
tests when the retail extraction is present), so the two lanes agree and neither needs the other.
``SaveContainer`` reads a zip, a directory or a loose ``SAVEGAME.DAT``, **verifies the stored EXTRA
on load** and refuses a save it cannot re-sign honestly; on write it rewrites ``SAVEGAME.DAT`` and
``EXTRA`` and copies every other member byte for byte.  hf811: a save made in the xbased emulator is
signed under its kernel's zero title key (``XBASED_SIG_KEY``); the container remembers which key the
stored EXTRA verifies with (``sign_key``) and signs its copy with the same one, so the copy goes back to
the emulator it came from.

Nothing here writes to the source.  The image writer edits a disc-image COPY through
``OuterImage`` the way ``nfl2k5_player_tags`` does, and the save writer always writes beside the
original.  Unwitnessed in game.
"""

from __future__ import annotations

import csv
import copy
import datetime as dt
import hashlib
import hmac
import importlib
import io
import json
import re
import shutil
import struct
import sys
import zipfile
from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]

# --------------------------------------------------------------------------------------------- layout
ROST_OUTER_INDEX = 5
RESOURCE_HEADER_SIZE = 0x20
BODY_SIZE = 0x90F60
RESOURCE_SIZE = RESOURCE_HEADER_SIZE + BODY_SIZE
# b779-int1: the disc main ROST outer entry sizes: retail, the grown version-18 arena (0x92060) and every capacity arena
# (beta-78 0xB0060, beta-79 0xCA060 from ag1's 4,096-record growth). Fixed 0xB0060 refused the grown v0.8 roster in the
# dated refresh pass of a full build ("outer entry 5 is 0xca060 bytes, not the main roster").
def _main_roster_resource_sizes():
    from . import nfl2k5_roster_arena as arena
    return (RESOURCE_SIZE, 0x92060) + tuple(arena.disc_resource_size(size) for size in arena.CAPACITY_ARENA_SIZES)


MAIN_ROSTER_RESOURCE_SIZES = _main_roster_resource_sizes()
OBJ_OFF = 0x40
# where the roster object sits relative to the ROST preamble, by version: 17 = the disc resource layout (object at
# +0x40); 0 = the runtime arena the game serialises into SAVEGAME.DAT (object at +0x20; the file-relative wrapper at
# 0x2E0, preamble at 0x300, object at 0x320, arena of 0x91000 bytes ending at 0x91320 in every real save examined)
ROST_VERSIONS = {17: 0x40, 0: 0x20, 18: 0x40, 1: 0x20}
PLAYER_SIZE = 0x54
TEAM_SIZE = 0x1F4
SPECIAL_TEAM_OFFSETS = {"h": 0x194, "kr1": 0x195, "kr2": 0x196,
                        "k": 0x197, "ls": 0x198, "pr": 0x199}
TEAM_SLOTS = 65


# b780 hunt5: the six specialist bytes above are slot indexes into the team's pointer list (0xFF = nobody), and the
# depth-chart builder 0xE7C50 fields KR1, KR2 and PR (and the holder at 0xE8009) straight from them. The game keeps them
# on their players when it changes a list: its removal handler 0xC3A90 clears a role on the removed slot and moves the
# roles on later slots up one place (signed bytes, so 0xFF stays 0xFF). The Studio's list edits follow the same rule, so
# a release, trade, signing into a slot or an arrow move never leaves a tackle returning punts.
def specialists_after_removal(values: Sequence[int], slot: int) -> list[int]:
    """The six bytes as the game's removal handler 0xC3A90 leaves them after it takes ``slot`` out of the list."""

    out = []
    for value in values:
        if value == slot:
            value = 0xFF
        elif slot < value < 0x80:
            value -= 1
        out.append(value)
    return out


def specialists_after_insert(values: Sequence[int], slot: int) -> list[int]:
    """An insert at ``slot`` moves every later player down one place; each role moves with its player."""

    return [value + 1 if slot <= value < 0x80 else value for value in values]


def specialists_after_exchange(values: Sequence[int], first: int, second: int) -> list[int]:
    """Two slots trade players (the arrows, a swap inside one team); each role stays with its player."""

    return [second if value == first else first if value == second else value for value in values]


def _kept_specialist_slot(loaded: int, loaded_list: Sequence[int], now_list: Sequence[int]) -> int | None:
    """Where a role the loaded roster put on slot ``loaded`` sits after membership edits that keep roles on their
    players: that player's slot now, 0xFF if he left the list, ``None`` if the loaded byte named no listed player."""

    if loaded == 0xFF:
        return 0xFF
    if loaded >= len(loaded_list):
        return None
    player = loaded_list[loaded]
    return list(now_list).index(player) if player in now_list else 0xFF


COLLEGE_SIZE = 8
POOLS = ("primary", "secondary")
POOL_FIELDS = {"primary": (OBJ_OFF + 0x00, OBJ_OFF + 0x04), "secondary": (OBJ_OFF + 0x08, OBJ_OFF + 0x0C)}
TEAM_COUNT_FIELD, TEAM_TABLE_FIELD = OBJ_OFF + 0x18, OBJ_OFF + 0x1C
COLLEGE_COUNT_FIELD, COLLEGE_TABLE_FIELD = OBJ_OFF + 0x20, OBJ_OFF + 0x24
FREE_AGENT_COUNT_FIELD, FREE_AGENT_LIST_FIELD = OBJ_OFF + 0x38, OBJ_OFF + 0x3C

TEAM_NICKNAME = 0x104
TEAM_ABBREVIATION = 0x108
TEAM_LABEL_PAIR = 0x110
TEAM_PLAYER_COUNT = 0x11C
TEAM_CITY = 0x138
TEAM_COACH = 0x14C
TEAM_SCHEME_WORD = 0x150

RETAIL_PRIMARY_COUNT = 2479
RETAIL_SECONDARY_COUNT = 68
RETAIL_TEAM_COUNT = 52
RETAIL_COLLEGE_COUNT = 266
RETAIL_FREE_AGENT_COUNT = 241
# sha256 of the retail ROST body (0x90F60 bytes, disc pack 0 outer entry 5 minus its 0x20 wrapper)
RETAIL_BODY_SHA256 = "b1164eeed262988dc97d840ba59f6274c1f5d4505249474e4cafd4e322d9f7ae"

SAVE_BLOCK_OFFSET = 0x300               # real saves: 0x20-byte wrapper at 0x2E0, ROST preamble (version 0) at 0x300
FRANCHISE_BLOCK_OFFSET = 0x2E0          # earlier guess for a franchise save; kept as a candidate

# --------------------------------------------------------------------------------------------- signing
# The 16 bytes Finn's editor carries at file 0x247A88 ("722E...FF80" -- his Delphi string has eight
# more hex digits that Copy(s,1,32) throws away).  Title-static and public by construction: the
# studio's nfl2k5_save_writer derives the identical key from the retail XBE certificate.
SIG_KEY = bytes.fromhex("722E7565FB841B09E938DA756393FF80")
# hf811 (12/31): the xbased emulator replaces the Xbox kernel and has no console keys. Its
# XboxSignatureKey stays zero (its native/kernel/ex.c; "xbased's kernel signs as a console whose title keys are
# zero", native/app/ui/xemu_import.c), and the game's XCalculateSignatureBegin (0x1FC47) keys the HMAC with that
# export as it is, so a save made there carries EXTRA = HMAC-SHA1(16 zero bytes, SAVEGAME.DAT). xbased accepts a
# retail-signed save only for a game its own import has noted, so its saves are written back under its key.
XBASED_SIG_KEY = bytes(16)
#: (name, key) of every signature a save may carry, the retail one first
SAVE_SIGNERS = (("retail", SIG_KEY), ("xbased", XBASED_SIG_KEY))
SAVEGAME_NAME = "SAVEGAME.DAT"
EXTRA_NAME = "EXTRA"
EXTRA_SIZE = 20
SAVE_TITLE_ID = "53450030"

EDITS_SCHEMA = "2k5_mod_studio_roster_edits/v1"

# ------------------------------------------------------------------------------------ membership
# Team membership is the pointer lists, nothing else: a record carries no team field.  Finn's
# limits are lifted from his binary's own message strings (research/flying-finn/re/dstrings.txt:
# VA 0x4A4A74 "must maintain at least 42 players", 0x4A2FB4 "Max players reached", 0x4A4A38 "Max
# free agents reached", 0x4A4E0C "Free Agents cannot be placed on Injured Reserve", 0x4A6990
# "Invalid operation on a draft class").  The free-agent ceiling is the game's own: the list's
# append helper at 0x242560 refuses at ``cmp eax,0x9C4`` (2,500) and writes the new pointer at
# ``list + count*4`` with no reallocation, so the list is a fixed 2,500-slot buffer (0x3F364..0x41A74
# on the disc, 10,000 bytes) whose entries past the count are never read -- a save carries stale
# absolute pointers there, which is why the capacity is the constant bounded by the next table and
# not "the zero run after the list".
TEAM_MIN_PLAYERS = 42
TEAM_MAX_PLAYERS = 54
FREE_AGENT_LIST_CAP = 0x9C4          # the game's append helper (0x242560): cmp eax,0x9C4 ; jb append
# The 32 NFL clubs and the two created-team slots: a player may sit on at most one of these.  The
# squads after them (Bristol/Canton fantasy teams, the six alumni sides, AFC/NFC/NFL) point at the
# same records as the clubs -- 364 retail players are on a club and an all-star side at once.
CLUB_TEAM_COUNT = 34
FLAG_NFL_PLAYER = 0x04           # +0x08 bit 2: every rostered / free-agent retail record carries it
PBP_FULL_NAME_WORD = 4           # Finn's "PBP Last Only" unchecked: the word at +0x08 is 4
PBP_LAST_ONLY_WORD = 5           # Finn's "PBP Last Only" checked: the word at +0x08 is 5 (0x04 stays set)
PHOTO_CLEARED = 0xFFFF           # Finn's Clear Photo: the game asks its global "nophoto" picture for this id
FLAG_PROSPECT = 0x10             # +0x08 bit 4: the class generator's mark (or byte [esi+8],0x10 @ 0x2BE8D7)
MSG_RELEASE_MINIMUM = "Unable to release player! {team} must maintain at least {minimum} players."
MSG_RELEASE_MAX_FREE_AGENTS = "Unable to release player! Max free agents reached."
MSG_SIGN_MAX_PLAYERS = "Unable to acquire player! Max players reached."       # Finn spelt it "aquire"
MSG_FREE_AGENT_IR = "Free Agents cannot be placed on Injured Reserve."
MSG_DRAFT_CLASS = "Invalid operation on a draft class."
# Why the draft class is off limits (two real saves, 2026-09-04): the game does not keep the class as
# a list.  At load it regenerates 380 prospects into a fixed window of records -- the 380 after the
# last real player, indices 1937..2316 in retail, celebrity records included -- and marks each one
# with +0x08 bit 4 (FUN_002BE6F0).  A team pointer at a window record would not take him out of the
# class, and a player moved into the window would be regenerated over.  So prospects are edited in
# place and never signed, released or swapped.
DRAFT_CLASS_WHY = ("the game regenerates the draft class into a fixed window of records at load "
                   "(the 380 after the last real player) and flags them itself, so a team pointer "
                   "would not take a prospect out of the class; edit prospects in place instead")
# The franchise auto depth chart's side field for a rank (FUN_002BDCF0, via
# tools/nfl2k5_roster_reclassify): a player who joins a team goes to the bottom of his position's
# chain, rank = players already at that code (capped at 7), side by this rule.
DEPTH_ROW_CAP = 7
DEPTH_SIDE_FOR_RANK = {0: 2, 1: 0, 2: 1}
# b81 R4 (Codex's native witness, finn-facts FACTS.md): the depth chart screen (row picker 0x242AE0) and the fielded
# starter (0xE80D0 / 0xE8790) follow the stored depth rank at +0x28 bits 10-12; the club's pointer order changes
# neither. Paired positions carry a second order in bits 13-15 (the side): the retail chart draws the left slot (LT,
# LG, LWR, LCB, LDE, LDT, LOLB, ILB/LILB) from the rank order and the right slot (RT, RG, RWR, RCB, RDE, RDT, ROLB,
# RILB) from the side order (slot table 0x5140D8, +0x44 chain). The game's own chart swap (0x242CA0) exchanges one
# order's rows between two players and sets that order's lock bit on both, which is what keeps a change through the
# patched weekly pass.
DEPTH_FIELDS = ("depth_rank", "depth_side")
DEPTH_LOCK_BITS = {"depth_rank": 0x01, "depth_side": 0x02}
PAIRED_DEPTH_CODES = (3, 4, 7, 10, 11, 13, 14, 15, 16)          # nfl2k5_depth_locks.PAIRED_POSITIONS
_RETAIL_DEPTH_SLOTS = {3: ("LWR", "RWR"), 4: ("LCB", "RCB"), 7: ("HB", "HB 2nd order"), 10: ("LOLB", "ROLB"),
                       11: ("ILB", "RILB"), 13: ("LG", "RG"), 14: ("LT", "RT"), 15: ("LDT", "RDT"), 16: ("LDE", "RDE")}


def depth_slot_names(code: int, scheme: str = "retail") -> tuple[str, str | None]:
    """What the game's depth chart calls a position's rank order and, for a paired position, its side order."""

    code = int(code)
    if code not in PAIRED_DEPTH_CODES:
        return position_name(code, scheme), None
    name = position_name(code, scheme)
    if name == position_name(code, "retail") and code in _RETAIL_DEPTH_SLOTS:
        return _RETAIL_DEPTH_SLOTS[code]
    if code == 7:
        return name, f"{name} 2nd order"
    return (f"L{name}", f"R{name}") if len(name) <= 3 else (f"L {name}", f"R {name}")


class RosterRecordError(ValueError):
    """The roster decoder/encoder cannot proceed."""


class RosterPoolFull(RosterRecordError):
    """A string pool has no room for a longer name and no existing copy to share."""


class MembershipRefused(RosterRecordError):
    """A release / sign / swap the roster rules do not allow (Finn's own thresholds and refusals)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RosterRecordError(message)


# --------------------------------------------------------------------------------------------- enums
POSITIONS = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
# Finn calls slot 7 "RB"; the studio's own tools call it "HB".  Both names resolve on import.
POSITION_ALIASES = {"RB": 7, "HB": 7}
POSITION_GROUPS = {
    "QB": ("QB",), "RB": ("HB", "FB"), "WR": ("WR",), "TE": ("TE",), "OL": ("C", "G", "T"),
    "DL": ("DT", "DE"), "LB": ("OLB", "ILB"), "DB": ("CB", "FS", "SS"), "K/P": ("K", "P"),
}
ENUM_OLB, ENUM_ILB, ENUM_DT, ENUM_DE = 10, 11, 15, 16
# The four codes the one-pool pass rearranges; every other code means the same thing in all schemes.
FRONT_CODES = (ENUM_OLB, ENUM_ILB, ENUM_DT, ENUM_DE)
POSITION_LONG_NAMES = ("Quarterback", "Kicker", "Punter", "Wide Receiver", "Cornerback",
                       "Free Safety", "Strong Safety", "Halfback", "Fullback", "Tight End",
                       "Outside Linebacker", "Inside Linebacker", "Center", "Guard", "Tackle",
                       "Defensive Tackle", "Defensive End")

# --------------------------------------------------------------------------------- position schemes
# What a position CODE means depends on which patches the disc carries, so the editor cannot show
# the retail 17 names on every roster:
#
# * ``retail``   -- the shipped table above.
# * ``edge``     -- ``nfl2k5_edge_rename``: every place the game prints "Def End" / "Defensive End"
#                   reads EDGE / Edge Rusher.  **The codes do not move**: 16 is still the same pool.
# * ``one_pool`` -- ``nfl2k5_position_pools`` + ``tools/nfl2k5_roster_reclassify``: 16 = EDGE (4-3
#                   ends and 3-4 outside backers), 15 = the interior (4-3 tackles, the 3-4 nose and
#                   the 3-4 ends), 11 = LB (every off-ball backer) and **10 is retired** -- it keeps
#                   its retail name everywhere the game prints a roster position (see the "One LB
#                   row" note in ``nfl2k5_position_pools``) but no player on a reclassified roster
#                   carries it, and the editor must never write it back.
#
# The 3-4 nose is not a roster position: it is DT #1 on the 3-4 depth-chart tab ("NT", a slot label
# from ``nfl2k5_modern_positions``), so code 15 stays "DT" here and says so in its long name.
POSITION_SCHEMES = ("retail", "edge", "one_pool")
SCHEME_TITLES = {
    "retail": "Retail (17 positions)",
    "edge": "EDGE names (DE renamed, same 17 codes)",
    "one_pool": "One pool (EDGE / LB / interior, OLB retired)",
}
# The Build patch that puts a disc on each scheme -- the state ``detect_scheme_from_states`` reads.
SCHEME_PATCH_NAMES = {"retail": "", "edge": "edge_rename", "one_pool": "position_pools"}


def _relabel(table: Sequence[str], changes: Mapping[int, str]) -> tuple[str, ...]:
    out = list(table)
    for index, text in changes.items():
        out[index] = text
    return tuple(out)


SCHEME_POSITION_NAMES: dict[str, tuple[str, ...]] = {
    "retail": POSITIONS,
    "edge": _relabel(POSITIONS, {ENUM_DE: "EDGE"}),
    "one_pool": _relabel(POSITIONS, {ENUM_DE: "EDGE", ENUM_ILB: "LB"}),
}
SCHEME_POSITION_LONG_NAMES: dict[str, tuple[str, ...]] = {
    "retail": POSITION_LONG_NAMES,
    "edge": _relabel(POSITION_LONG_NAMES, {ENUM_DE: "Edge Rusher"}),
    "one_pool": _relabel(POSITION_LONG_NAMES, {
        ENUM_DE: "Edge Rusher",
        ENUM_ILB: "Linebacker",
        ENUM_DT: "Defensive Tackle (interior; the 3-4 nose is DT #1)",
        ENUM_OLB: "Outside Linebacker (retired -- no player carries it)"}),
}
# Codes the scheme keeps in the data but no longer fills, and where a stray one has to go.
SCHEME_RETIRED_CODES: dict[str, tuple[int, ...]] = {"retail": (), "edge": (), "one_pool": (ENUM_OLB,)}
SCHEME_RETIRED_REPLACEMENT: dict[str, dict[int, int]] = {
    "retail": {}, "edge": {}, "one_pool": {ENUM_OLB: ENUM_ILB},
}

_RETAIL_GROUP_CODES: dict[str, tuple[int, ...]] = {
    "QB": (0,), "RB": (7, 8), "WR": (3,), "TE": (9,), "OL": (12, 13, 14),
    "DL": (ENUM_DT, ENUM_DE), "LB": (ENUM_OLB, ENUM_ILB), "DB": (4, 5, 6), "K/P": (1, 2),
}
SCHEME_GROUP_CODES: dict[str, dict[str, tuple[int, ...]]] = {
    "retail": _RETAIL_GROUP_CODES,
    "edge": _RETAIL_GROUP_CODES,
    # under one pool the edge rushers are their own roster position, so they get their own chip and
    # "DL" means the interior; a stray retired OLB still shows under LB, because that is what the
    # game does with it (enum 10 behaves exactly like an LB, it is only unnamed on the roster).
    "one_pool": {"QB": (0,), "RB": (7, 8), "WR": (3,), "TE": (9,), "OL": (12, 13, 14),
                 "DL": (ENUM_DT,), "EDGE": (ENUM_DE,), "LB": (ENUM_OLB, ENUM_ILB),
                 "DB": (4, 5, 6), "K/P": (1, 2)},
}
SCHEME_CHIP_ORDER: dict[str, tuple[str, ...]] = {
    "retail": ("All", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "K/P"),
    "edge": ("All", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "K/P"),
    "one_pool": ("All", "QB", "RB", "WR", "TE", "OL", "DL", "EDGE", "LB", "DB", "K/P"),
}

# Every name any scheme uses, plus Finn's RB, resolved to the code it stores.  Import accepts all of
# them whatever the loaded scheme is, so a spreadsheet written against a retail disc still reads on
# a one-pool disc (and the other way round).
POSITION_CODE_BY_TEXT: dict[str, int] = {
    text.upper(): code
    for names in reversed(list(SCHEME_POSITION_NAMES.values()))
    for code, text in enumerate(names)
}
POSITION_CODE_BY_TEXT.update(POSITION_ALIASES)


def normalise_scheme(scheme: str | None) -> str:
    """The scheme name, defaulting to retail; an unknown name is a programming error."""

    name = str(scheme or "retail")
    _require(name in POSITION_SCHEMES, f"unknown position scheme {scheme!r}; use one of {POSITION_SCHEMES}")
    return name


def position_names(scheme: str = "retail") -> tuple[str, ...]:
    return SCHEME_POSITION_NAMES[normalise_scheme(scheme)]


def position_name(code: int, scheme: str = "retail") -> str:
    names = position_names(scheme)
    return names[code] if 0 <= code < len(names) else f"?{code}"


def position_long_name(code: int, scheme: str = "retail") -> str:
    names = SCHEME_POSITION_LONG_NAMES[normalise_scheme(scheme)]
    return names[code] if 0 <= code < len(names) else f"position {code}"


def position_code(text: str | int, scheme: str = "retail") -> int:
    """A position code from a name in any scheme, Finn's ``RB``, or a plain number."""

    normalise_scheme(scheme)
    if isinstance(text, int):
        return int(text)
    value = str(text).strip()
    code = POSITION_CODE_BY_TEXT.get(value.upper())
    if code is not None:
        return code
    _require(value.lstrip("-").isdigit(), f"{value!r} is not a position name or number")
    return int(value)


def retired_position_codes(scheme: str = "retail") -> tuple[int, ...]:
    return SCHEME_RETIRED_CODES[normalise_scheme(scheme)]


def is_retired_position(code: int, scheme: str = "retail") -> bool:
    return int(code) in retired_position_codes(scheme)


def live_position_codes(scheme: str = "retail") -> tuple[int, ...]:
    """The codes a roster on this scheme is allowed to store, in table order."""

    retired = retired_position_codes(scheme)
    return tuple(code for code in range(len(POSITIONS)) if code not in retired)


def replacement_position_code(code: int, scheme: str = "retail") -> int:
    """Where a retired code has to go on this scheme (10 -> 11 under one pool)."""

    return SCHEME_RETIRED_REPLACEMENT[normalise_scheme(scheme)].get(int(code), int(code))


def check_position_code(code: int, scheme: str = "retail") -> None:
    """Refuse a code the scheme retired, naming the code that replaces it."""

    if is_retired_position(code, scheme):
        instead = replacement_position_code(code, scheme)
        raise RosterRecordError(
            f"{position_name(code, 'retail')} (code {code}) is retired on a "
            f"{SCHEME_TITLES[normalise_scheme(scheme)]} roster; use "
            f"{position_name(instead, scheme)} (code {instead}) instead")


def position_groups(scheme: str = "retail") -> dict[str, tuple[int, ...]]:
    return SCHEME_GROUP_CODES[normalise_scheme(scheme)]


def chip_order(scheme: str = "retail") -> tuple[str, ...]:
    return SCHEME_CHIP_ORDER[normalise_scheme(scheme)]

HANDS = ("Left", "Right")
BODIES = ("Skinny", "Normal", "Large", "Extra Large")
HELMETS = ("Standard", "Revolution")
FACE_SHIELDS = ("None", "Clear", "Dark")
YES_NO = ("No", "Yes")
GLOVES = ("None", "Type 1", "Type 2", "Type 3", "Type 4", "Team 1", "Team 2", "Team 3", "Team 4", "Taped")
WRISTS = ("None", "Single White", "Double White", "Single Black", "Double Black", "Neoprene Small",
          "Neoprene Large", "Elastic Small", "Elastic Large", "Single Team", "Double Team",
          "Taped Small", "Taped Large", "Quarterback")
# The game's own order, from the option table default.xbe keeps at 0x555BC4 (file 0x54B0E4): sixteen
# entries, which is exactly what the two 4-bit elbow fields can hold.  Until beta 74 this list skipped
# White Turf, Black Turf and Taped, so "High White" wrote the value the game shows as White Turf and
# the three real High pads could not be chosen at all (X_Ray, #2k5-ideas, 2026-09-20).
ELBOWS = ("None", "White", "Black", "White/Black Stripe", "Black/White Stripe", "Black/Team Stripe",
          "Team", "White/Team Stripe", "Elastic", "Neoprene", "White Turf", "Black Turf", "Taped",
          "High White", "High Black", "High Team")
SLEEVES = ("None", "White", "Black", "Team")
TURTLENECKS = SLEEVES
SHOES = ("Style 1", "Style 2", "Style 3", "Style 4", "Style 5", "Style 6", "Taped")
NECK_ROLLS = ("None", "Collar", "Roll", "Washboard", "Bulging")
CONTRACT_TYPES = ("Front Load", "Descending", "Balanced", "Middle", "Edge", "Up Down", "Ascending", "Back Load")
CONTRACT_BONUSES = ("N/A", "10%", "20%", "30%", "40%", "50%", "60%", "70%")
SKINS = tuple(f"Skin {n}" for n in range(1, 23))
FACES = tuple(f"Face {n}" for n in range(1, 16))
FACE_MASKS = tuple(f"Face Mask {n}" for n in range(1, 28))
# Finn's grouping labels for the 22 skin values, in the order his combo shows them.
SKIN_GROUPS = ("Lightest", "Light", "Light Medium", "Dark Medium", "Dark", "Darkest")

# Derived controls that write a rating byte for you: the segmented Power Run Style the game's own
# editor shows, and the throw-style parity bit that moves without disturbing the Scramble magnitude.
ABILITY_BITS = {
    "speedster": ("unknown_52", 0x20),
    "right_stick_moves": ("unknown_52", 0x40),
    "juke": ("unknown_52", 0x80),
    "spin": ("unknown_53_high", 0x01),
    "truck": ("unknown_53_high", 0x02),
    "hurdle": ("unknown_53_high", 0x04),
    "stiff_arm": ("unknown_53_high", 0x08),
}
ABILITY_LABELS = {"speedster": "Speedster", "right_stick_moves": "Right-Stick Moves",
                  "juke": "Juke (phase 2)", "spin": "Spin (phase 2)",
                  "truck": "Shoulder Charge / Truck (phase 2)",
                  "hurdle": "Hurdle (phase 2)", "stiff_arm": "Stiff-Arm (phase 2)"}
ABILITY_TIERS = ("Unranked", "Star", "Superstar", "X-Factor")
VIRTUAL_FIELDS = ("power_run_style_bucket", "throw_style", "guardian_cap", "ability_tier",
                  "left_arm_sleeve", "right_arm_sleeve", "arm_sleeve_colour", "white_gloves")

# b775-hs1: roster +0x0D bits 0-3 (labels kept in step with nfl2k5_hair_styles.STYLE_LABELS by its tests)
HAIR_STYLES = ("Retail (Dreads bit)", "Retail dreads", "Long locs", "Short twists", "Long hair, blond",
               "Long hair, brown", "Afro puff", "Braids", "Bun", "Mullet, brown", "Mullet, blond",
               "Long locs, light ends", "Long hair, black", "No hair model",
               "Long wavy hair, light brown", "Long straight hair, red blond")

# b81 equipment: +0x0E, a sleeve per arm (labels kept in step with nfl2k5_equipment_pieces by its tests)
ARM_SLEEVES = ("As the Sleeves field", "Full sleeve", "Forearm sleeve", "Upper arm sleeve")
ARM_SLEEVE_COLOURS = ("White with a white jersey, team colour with a coloured one", "White", "Black", "Team colour",
                      "White with a white jersey, black with a coloured one",
                      "White upper arm; forearm in team colour with a white jersey, bare with a coloured one",
                      "Gold", "Orange")
ARM_SLEEVE_BITS = {"left_arm_sleeve": (0, 3), "right_arm_sleeve": (2, 3), "arm_sleeve_colour": (4, 7), "white_gloves": (7, 1)}   # shift, mask

ENUMS: dict[str, Sequence[str]] = {
    "ability_tier": ABILITY_TIERS,
    "left_arm_sleeve": ARM_SLEEVES, "right_arm_sleeve": ARM_SLEEVES, "arm_sleeve_colour": ARM_SLEEVE_COLOURS,
    "white_gloves": YES_NO,
    "guardian_cap": YES_NO,
    "position": POSITIONS, "hand": HANDS, "body": BODIES, "helmet": HELMETS,
    "face_shield": FACE_SHIELDS, "dreads": YES_NO, "eye_black": YES_NO, "mouthpiece": YES_NO,
    "hair_style": HAIR_STYLES,
    "left_glove": GLOVES, "right_glove": GLOVES, "left_wrist": WRISTS, "right_wrist": WRISTS,
    "left_elbow": ELBOWS, "right_elbow": ELBOWS, "sleeves": SLEEVES, "turtleneck": TURTLENECKS,
    "left_shoe": SHOES, "right_shoe": SHOES, "neck_roll": NECK_ROLLS,
    "contract_type": CONTRACT_TYPES, "contract_bonus": CONTRACT_BONUSES,
    "skin": SKINS, "face": FACES, "face_mask": FACE_MASKS,
}

# --------------------------------------------------------------------------------------------- ratings
# byte order (+0x36..+0x51).  There are **28** rating bytes, and three of them are style channels
# rather than ordinary scalars (2026-09-04 executable study, BETA59_RESEARCH_RATINGS_ROSTER_LIMITS
# _PLAYBOOKS §1; the game's own label stubs are at 0x000E5CC0, the per-position label/getter lists at
# .rdata 0x004F5258 / 0x004F55B8):
#
# * ``power_run_style`` (+0x4D) -- the game's editor shows it as Finesse / Balanced / Power, decoded
#   at 0x00344E19 / 0x00344E24 as ``< 33`` / ``< 66`` / else, and its cycler writes exactly 50/99/1.
#   Gameplay reads it as ``value x 0.01``, a blend weight, which is why retail quantised it.
# * ``scramble`` (+0x4F) -- a hidden rating with its own editor row ("Scramble", label 0xEAF280) that
#   the Player Card never prints.  **Its low bit is the only parity test on any rating byte anywhere
#   in .text** (``and ecx,ebx`` at 0x002D92B1): it picks between three families of directional
#   animation sets, and the magnitude is read separately (with Agility, threshold 1.5) to choose
#   between the two even families.  The animation is believed -- not proved -- to be the throw /
#   release motion.  Parity and magnitude are independent, so the studio edits them separately.
# * ``kicking_style`` (+0x4B) -- named KICKING STYLE by the game's own getter family (0x0E5780) and
#   held at exactly 99 for every K, 1 for every P and 49 for everyone else.  No consumer is proved
#   and there is no editor row for it, so the studio ships it EXPERIMENTAL.
#
# No other rating byte is bit-tested anywhere in the executable: there is no hidden parity scheme.
RATING_BYTE_ORDER = (
    "speed", "agility", "pass_arm_strength", "stamina", "kick_power", "durability", "strength",
    "jumping", "coverage", "run_route", "tackle", "break_tackle", "pass_accuracy",
    "pass_read_coverage", "catch", "run_blocking", "pass_blocking", "hold_onto_ball", "pass_rush",
    "run_coverage", "kick_accuracy", "kicking_style", "leadership", "power_run_style", "composure",
    "scramble", "consistency", "aggressiveness",
)
STYLE_RATINGS = ("power_run_style", "scramble", "kicking_style")

# Power Run Style: the thresholds and the three values the game's own cycler writes.
POWER_RUN_STYLES = ("Finesse", "Balanced", "Power")
POWER_RUN_STYLE_VALUES = (1, 50, 99)
POWER_RUN_STYLE_THRESHOLDS = (33, 66)          # < 33 Finesse, < 66 Balanced, else Power

# Scramble: the magnitude presets the game's own templates use, and the parity toggle.
SCRAMBLE_PRESETS = (("Pocket", 10), ("Balanced", 50), ("Scrambling", 90))
THROW_STYLES = ("Even", "Odd")     # compatible throw_style key; odd = scrambler
SCRAMBLE_AGILITY_THRESHOLD = 1.5               # 0.01*Scramble + 0.01*Agility, [0x004E6D0C]

# Kicking Style: retail's three values.  EXPERIMENTAL -- no consumer proved.
KICKING_STYLE_PRESETS = (("Punter", 1), ("Default", 49), ("Kicker", 99))

# The game's own create-a-player templates ("Pocket QB", "Scrambling QB", "Speed WR", "Power HB",
# ...): .rdata 0x005561B8, 51 records of 0x74 = a label pointer plus 28 int32 slots.  The record for
# a player is ``3 * position + variant`` (0x343466..0x34347B: ``movzx eax,[edx+0x35]`` then
# ``lea ecx,[ecx+eax*2] ; add eax,ecx ; imul eax,eax,0x74``), so the table covers all seventeen
# positions QB..DE (the old 36-record census stopped fifteen records too early).  **All 28 slots are
# proved** by the apply routine at 0x343460 (FUN_00343460, the only reader of the table besides the
# label getter at 0x343FA0): it is unrolled, one ``mov ecx,[eax+4+4*slot]`` per slot followed by a
# ``mov byte ptr [record+OFF],cl``, and CREATE_PLAYER_TEMPLATE_SLOT_OFFSETS is that sequence read
# off the disassembly.  A slot of -1 does NOT mean "leave alone": the routine loads ``bl = 0x4B``
# once (0x34349F) and writes **75** for every -1; every other value is clamped to 0..100
# (``cmp cl,0x64`` at 0x3434AE and siblings).  The values below are the retail table, pinned by
# CREATE_PLAYER_TEMPLATES_SHA256; ``read_templates`` reads the same table out of any default.xbe.
CREATE_PLAYER_TEMPLATES_RDATA = 0x005561B8
CREATE_PLAYER_TEMPLATE_COUNT = 51
CREATE_PLAYER_TEMPLATE_STRIDE = 0x74
CREATE_PLAYER_TEMPLATE_APPLY_VA = 0x343460
CREATE_PLAYER_TEMPLATE_APPLY_END_VA = 0x343BFA
CREATE_PLAYER_TEMPLATE_APPLY_SHA256 = "484d5eed9b63b4e6a74e9d002ec53c078af2294d902331c30e1322badf2ebad9"
CREATE_PLAYER_TEMPLATES_SHA256 = "1bfe454b4a3764b9663de78064f54651e48551e7b36c4519983398460dea685d"
CREATE_PLAYER_TEMPLATE_DEFAULT = 75            # mov bl,0x4B at 0x34349F: what a -1 slot writes
CREATE_PLAYER_TEMPLATE_MAX = 100               # cmp cl,0x64: values above are clamped, below 0 -> 0
CREATE_PLAYER_TEMPLATE_VARIANTS = 3
CREATE_PLAYER_TEMPLATE_POSITIONS = 17          # all retail position codes
CREATE_PLAYER_TEMPLATE_SLOT_OFFSETS = (
    0x36, 0x37, 0x42, 0x38, 0x43, 0x41, 0x47, 0x4D, 0x44, 0x45, 0x46, 0x3F, 0x49, 0x48,
    0x40, 0x3E, 0x3A, 0x4A, 0x39, 0x3B, 0x4C, 0x4F, 0x4E, 0x3C, 0x3D, 0x4B, 0x50, 0x51,
)
CREATE_PLAYER_TEMPLATE_SLOTS = {
    slot: RATING_BYTE_ORDER[offset - 0x36] for slot, offset in enumerate(CREATE_PLAYER_TEMPLATE_SLOT_OFFSETS)
}
# (label, 28 slot values) in table order: record i is position i // 3, variant i % 3
RETAIL_CREATE_PLAYER_TEMPLATES: tuple[tuple[str, tuple[int, ...]], ...] = (
    ('Pocket QB', (45, 35, 85, 88, 82, 35, 50, 50, 10, 20, 20, 10, 15, 15, 20, 20, 10, 10, 80, 75, 70, 10, 65, 50, 50, 70, 50, 60)),
    ('Scrambling QB', (70, 65, 75, 85, 78, 55, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 10, 10, 80, 75, 70, 90, 65, 50, 50, 70, 50, 75)),
    ('Balanced QB', (55, 50, 82, 82, 80, 45, 50, 50, 10, 20, 20, 10, 15, 15, 20, 20, 10, 10, 80, 75, 70, 50, 65, 50, 50, 70, 50, 60)),
    ('Kicker', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 85, 85, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Kicker', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 85, 85, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Kicker', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 85, 85, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Punter', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 88, 78, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Punter', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 88, 78, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Punter', (40, 30, 35, 35, 10, 35, 50, 1, 10, 20, 20, 10, 15, 15, 20, 20, 88, 78, 80, 75, 55, 10, 65, 30, 50, 50, 50, 60)),
    ('Speed WR', (90, 85, 35, 35, 10, 45, 60, 1, 70, 20, 20, 75, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 75, -1, 50, 60)),
    ('Hands WR', (75, 80, 35, 35, 10, 55, 75, 50, 85, 20, 20, 80, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 85, -1, 50, 60)),
    ('Balanced WR', (80, 83, 35, 35, 10, 50, 65, 50, 78, 20, 20, 78, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 80, -1, 50, 60)),
    ('Cover CB', (90, 85, 35, 35, 10, 35, 50, 1, 35, 20, 20, 10, 35, 15, 35, 85, 10, 10, 80, 75, 55, 10, 65, 50, 85, 60, 50, 60)),
    ('Physical CB', (80, 80, 35, 35, 10, 35, 50, 50, 25, 20, 20, 10, 55, 15, 55, 70, 10, 10, 80, 75, 55, 10, 65, 50, 75, 74, 50, 75)),
    ('Balanced CB', (85, 83, 35, 35, 10, 35, 50, 50, 30, 20, 20, 10, 50, 15, 50, 78, 10, 10, 80, 75, 55, 10, 65, 50, 80, 70, 50, 60)),
    ('Cover FS', (85, 75, 35, 35, 10, 35, 50, 50, 25, 20, 20, 10, 35, 15, 45, 80, 10, 10, 80, 75, 55, 10, 65, 50, 60, 60, 50, 60)),
    ('Physical FS', (60, 70, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 65, 15, 75, 68, 10, 10, 80, 75, 55, 10, 65, 65, 60, 74, 50, 75)),
    ('Balanced FS', (78, 72, 35, 35, 10, 35, 50, 50, 15, 20, 20, 10, 55, 15, 70, 73, 10, 10, 80, 75, 55, 10, 65, 50, 60, 70, 50, 60)),
    ('Cover SS', (82, 70, 35, 35, 10, 35, 50, 50, 25, 20, 20, 10, 40, 15, 50, 79, 10, 10, 80, 75, 55, 10, 65, 50, 60, 58, 50, 60)),
    ('Physical SS', (70, 60, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 70, 15, 80, 67, 10, 10, 80, 75, 55, 10, 65, 65, 60, 70, 50, 75)),
    ('Balanced SS', (75, 65, 35, 35, 10, 35, 50, 50, 15, 20, 20, 10, 60, 15, 75, 72, 10, 10, 80, 75, 55, 10, 65, 60, 60, 65, 50, 60)),
    ('Finesse HB', (86, 85, 35, 35, 10, 75, 86, 1, 65, 40, 50, 60, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 60, -1, 50, 60)),
    ('Power HB', (75, 70, 35, 35, 10, 85, 82, 99, 55, 50, 50, 50, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 65, 60, -1, 50, 75)),
    ('Balanced HB', (80, 78, 35, 35, 10, 80, 84, 50, 60, 45, 50, 55, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 60, 60, -1, 50, 60)),
    ('Blocking FB', (70, 50, 35, 35, 10, 75, 78, 99, 35, 80, 75, 30, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 65, 50, -1, 50, 75)),
    ('Catching FB', (77, 65, 35, 35, 10, 75, 82, 99, 70, 70, 65, 68, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 50, -1, 50, 60)),
    ('Balanced FB', (73, 55, 35, 35, 10, 75, 80, 99, 60, 75, 75, 55, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 55, 50, -1, 50, 60)),
    ('Catching TE', (81, 70, 35, 35, 10, 65, 65, 99, 85, 65, 65, 80, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 50, 60, -1, 50, 60)),
    ('Blocking TE', (72, 50, 35, 35, 10, 60, 60, 99, 60, 83, 80, 60, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 70, 60, -1, 50, 75)),
    ('Balanced TE', (75, 60, 35, 35, 10, 65, 63, 99, 78, 78, 78, 78, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 60, 60, -1, 50, 60)),
    ('Run Stop OLB', (70, 65, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 90, 55, 85, 55, 10, 10, 80, 75, 55, 10, 65, 75, 50, 55, 50, 75)),
    ('Coverage OLB', (82, 75, 35, 35, 10, 35, 50, 50, 25, 20, 20, 10, 65, 70, 75, 75, 10, 10, 80, 75, 55, 10, 65, 65, 50, 85, 50, 60)),
    ('Balanced OLB', (75, 70, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 75, 65, 80, 60, 10, 10, 80, 75, 55, 10, 65, 70, 50, 65, 50, 60)),
    ('Run Stop ILB', (68, 65, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 92, 55, 90, 50, 10, 10, 80, 75, 55, 10, 65, 75, 50, 55, 50, 75)),
    ('Coverage ILB', (80, 75, 35, 35, 10, 35, 50, 50, 25, 20, 20, 10, 70, 75, 80, 70, 10, 10, 80, 75, 55, 10, 65, 65, 50, 85, 50, 60)),
    ('Balanced ILB', (75, 70, 35, 35, 10, 35, 50, 50, 10, 20, 20, 10, 83, 68, 85, 60, 10, 10, 80, 75, 55, 10, 65, 70, 50, 65, 50, 60)),
    ('Run Blocking OL', (50, 50, 35, 35, 10, 35, 50, 99, 10, 85, 75, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 75, 50, 55, 50, 75)),
    ('Pass Blocking OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 75, 85, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 70, 50, 85, 50, 60)),
    ('Balanced OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 80, 80, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 65, 50, 65, 50, 60)),
    ('Run Blocking OL', (50, 50, 35, 35, 10, 35, 50, 99, 10, 85, 75, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 75, 50, 55, 50, 75)),
    ('Pass Blocking OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 75, 85, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 70, 50, 85, 50, 60)),
    ('Balanced OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 80, 80, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 65, 50, 65, 50, 60)),
    ('Run Blocking OL', (50, 50, 35, 35, 10, 35, 50, 99, 10, 85, 75, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 75, 50, 55, 50, 75)),
    ('Pass Blocking OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 75, 85, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 70, 50, 85, 50, 60)),
    ('Balanced OL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 80, 80, 10, 15, 15, 20, 20, 10, 10, 80, 75, 55, 10, 65, 65, 50, 65, 50, 60)),
    ('Run Stop DL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 92, 60, 90, 20, 10, 10, 80, 75, 55, 10, 65, 80, 50, 55, 50, 75)),
    ('Pass Rush DL', (70, 65, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 70, 88, 80, 20, 10, 10, 80, 75, 55, 10, 65, 70, 50, 70, 50, 75)),
    ('Balanced DL', (60, 60, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 83, 80, 85, 20, 10, 10, 80, 75, 55, 10, 65, 75, 50, 65, 50, 75)),
    ('Run Stop DL', (50, 55, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 92, 60, 90, 20, 10, 10, 80, 75, 55, 10, 65, 80, 50, 55, 50, 75)),
    ('Pass Rush DL', (70, 65, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 70, 88, 80, 20, 10, 10, 80, 75, 55, 10, 65, 70, 50, 70, 50, 75)),
    ('Balanced DL', (60, 60, 35, 35, 10, 35, 50, 99, 10, 20, 20, 10, 83, 80, 85, 20, 10, 10, 80, 75, 55, 10, 65, 75, 50, 65, 50, 75)),
)

ENUMS["power_run_style_bucket"] = POWER_RUN_STYLES
ENUMS["throw_style"] = THROW_STYLES
RATING_OFFSETS = {name: 0x36 + index for index, name in enumerate(RATING_BYTE_ORDER)}
RATING_LABELS = {
    "speed": "Speed", "agility": "Agility", "strength": "Strength", "jumping": "Jumping",
    "coverage": "Coverage", "pass_rush": "Pass Rush", "run_coverage": "Run Coverage",
    "pass_blocking": "Pass Blocking", "run_blocking": "Run Blocking", "catch": "Catch",
    "run_route": "Run Route", "break_tackle": "Break Tackle", "hold_onto_ball": "Hold On To Ball",
    "power_run_style": "Power Run Style (raw)", "pass_accuracy": "Pass Accuracy",
    "pass_arm_strength": "Pass Arm Strength", "pass_read_coverage": "Pass Read Coverage",
    "tackle": "Tackle", "kick_power": "Kick Power", "kick_accuracy": "Kick Accuracy",
    "stamina": "Stamina", "durability": "Durability", "leadership": "Leadership",
    "scramble": "Scramble (animation style)", "composure": "Composure", "consistency": "Consistency",
    "aggressiveness": "Aggressiveness", "kicking_style": "Kicking Style (+0x4B)",
}
# Finn's ENF2k5Attributes.txt order -- what his Attributes tab shows, top to bottom.
RATING_UI_ORDER = (
    "speed", "agility", "strength", "jumping", "coverage", "pass_rush", "run_coverage",
    "pass_blocking", "run_blocking", "catch", "run_route", "break_tackle", "hold_onto_ball",
    "power_run_style", "pass_accuracy", "pass_arm_strength", "pass_read_coverage", "tackle",
    "kick_power", "kick_accuracy", "stamina", "durability", "leadership", "scramble", "composure",
    "consistency", "aggressiveness",
)
RATING_MAX = 99
RATING_MAX_LARGE = 127          # Finn's Tools > Options > "Large Attribute Values"

# The studio's own headline "OVR" per position -- an estimate, NOT the game's formula (the game's
# weights live in the executable and have not been extracted).  Documented here so the number in the
# grid is explainable and moves when the ratings that matter for the position move.
_SKILL = {
    "QB": {"pass_accuracy": 28, "pass_read_coverage": 22, "pass_arm_strength": 18, "composure": 10,
           "scramble": 6, "speed": 6, "agility": 5, "consistency": 5},
    "HB": {"speed": 20, "agility": 18, "break_tackle": 18, "strength": 10, "catch": 8,
           "hold_onto_ball": 8, "run_blocking": 6, "jumping": 5, "stamina": 5},
    "FB": {"run_blocking": 24, "strength": 18, "break_tackle": 16, "speed": 12, "catch": 10,
           "agility": 10, "hold_onto_ball": 10},
    "WR": {"catch": 28, "run_route": 22, "speed": 20, "agility": 12, "jumping": 10, "hold_onto_ball": 8},
    "TE": {"catch": 24, "run_blocking": 18, "run_route": 16, "speed": 12, "pass_blocking": 10,
           "strength": 10, "agility": 10},
    "C": {"run_blocking": 38, "pass_blocking": 38, "strength": 16, "agility": 8},
    "DT": {"pass_rush": 28, "tackle": 22, "strength": 22, "run_coverage": 16, "agility": 6, "speed": 6},
    "DE": {"pass_rush": 32, "tackle": 20, "strength": 18, "run_coverage": 14, "speed": 10, "agility": 6},
    "ILB": {"tackle": 26, "run_coverage": 20, "coverage": 16, "pass_rush": 14, "speed": 12, "strength": 12},
    "CB": {"coverage": 30, "speed": 22, "agility": 16, "tackle": 14, "jumping": 10, "catch": 8},
    "SS": {"coverage": 22, "tackle": 24, "speed": 20, "agility": 14, "jumping": 10, "strength": 10},
    "K": {"kick_power": 50, "kick_accuracy": 50},
}
OVERALL_WEIGHTS: dict[str, dict[str, int]] = {
    **_SKILL,
    "G": _SKILL["C"], "T": _SKILL["C"], "OLB": _SKILL["ILB"], "FS": _SKILL["CB"], "P": _SKILL["K"],
}
# The rating semantics belong to the CODE, not to the label the disc prints: the game's own
# per-position rating labels and getters are indexed by the position enum (.rdata 0x004F5258 /
# 0x004F55B8), so a one-pool LB (code 11) reads the ILB card set and a one-pool EDGE (code 16) reads
# the DE card set -- only the wording on screen changes.  Renaming a position must never move a
# player onto another position's weights, which is exactly what happened while ``OVERALL_WEIGHTS``
# was keyed by the displayed name: "LB" and "EDGE" are not retail names, so they fell through to the
# flat average.
RATING_PROFILE_BY_CODE: dict[int, str] = {code: name for code, name in enumerate(POSITIONS)}
OVERALL_WEIGHTS_BY_CODE: dict[int, dict[str, int]] = {
    code: OVERALL_WEIGHTS[name] for code, name in RATING_PROFILE_BY_CODE.items() if name in OVERALL_WEIGHTS
}


def rating_profile(code: int) -> str:
    """Which retail position's rating card set the game uses for this code."""

    return RATING_PROFILE_BY_CODE.get(int(code), f"?{code}")


def key_ratings(code: int, limit: int = 4) -> tuple[str, ...]:
    """The ratings that carry this code's profile, heaviest first (the studio's own weighting)."""

    weights = OVERALL_WEIGHTS_BY_CODE.get(int(code))
    if not weights:
        return ()
    ordered = sorted(weights.items(), key=lambda item: (-item[1], item[0]))
    return tuple(name for name, _weight in ordered[:limit])

# The attribute cards, grouped the way the ★ Rosters right-hand panel shows them.
ATTRIBUTE_CARDS: dict[str, tuple[str, ...]] = {
    # every rating appears on exactly one card: "scramble" lives on Style, with its parity toggle
    "Athletic": ("speed", "agility", "strength", "jumping", "stamina", "durability", "break_tackle"),
    "Skills": ("catch", "run_route", "hold_onto_ball", "pass_accuracy", "pass_arm_strength",
               "pass_read_coverage", "tackle", "coverage", "pass_rush", "run_coverage",
               "run_blocking", "pass_blocking", "kick_power", "kick_accuracy"),
    "Mental": ("leadership", "composure", "consistency", "aggressiveness"),
    # the three style channels, first-class: two segmented controls over the bytes plus the raw values
    "Style": ("power_run_style_bucket", "power_run_style", "throw_style", "scramble", "kicking_style"),
    "Appearance": ("skin", "face", "body", "dreads", "hair_style", "eye_black", "helmet", "face_mask", "face_shield",
                   "mouthpiece", "turtleneck", "sleeves", "left_arm_sleeve", "right_arm_sleeve", "arm_sleeve_colour",
                   "neck_roll", "left_glove", "right_glove", "white_gloves",
                   "left_wrist", "right_wrist", "left_elbow", "right_elbow", "left_shoe", "right_shoe",
                   "hand", "photo_id"),
    "Identity": ("position", "jersey", "years_pro", "height", "weight", "birth_month",
                 "birth_day", "birth_year", "pbp_id", "player_type"),
    "Contract": ("contract_value", "contract_type", "contract_bonus", "contract_length", "contract_remaining"),
}
NUMERIC_LIMITS: dict[str, tuple[int, int]] = {
    "jersey": (0, 99), "years_pro": (0, 31), "height": (60, 84), "weight": (150, 405),
    # The record's century context further narrows this to one 100-year window.
    "birth_month": (1, 12), "birth_day": (1, 31), "birth_year": (1, 9999),
    "pbp_id": (0, 65535), "photo_id": (0, 65535), "player_type": (0, 255),
    "contract_value": (0, 65535), "contract_length": (0, 15), "contract_remaining": (0, 15),
    "depth_rank": (0, 7), "depth_side": (0, 7),
}


# --------------------------------------------------------------------------------------------- experience
# beta 77 (job f12; 2026-10-07).
# The game's years pro (+0x25 bits 0-4) counts the seasons a player is IN, the current one included:
# a rookie stores 1, a second-year player 2.  Proof, all read from the shipped executable and the retail roster:
#   * the Player Card's YRS PRO line (0x145DA0) prints "R" for exactly the stored value 1 and the number for every
#     other value (so a stored 0 prints "0"); the "Years Pro:R" card (0x347422) and the roster list (0x6E0D8) agree;
#   * retail 2004: Fitzgerald, Eli Manning and Rivers (2004 draft) store 1, Brady (2000) 5, Favre (1991) 14, Rice 20,
#     and no club or free agent stores 0;
#   * the class generator copies a template whose years pro is 1; the Postseason rollover (0x47220, from 0x247B40)
#     adds 1 to every allocated non-prospect; the Preseason aging (0xE63F0) applies curve[y] - curve[y-1] for the
#     stored y; the rookie predicate behind the Rookie of the Year filters and Rookie Watch (0x1137F0) is y < 2;
#   * the career-stat history keeps the k-th pro season in slot k, so the CURRENT season is slot y and the last
#     completed season is slot y - 1 (retail Brady, y = 5, has slots 1..4).
# nflverse `years_exp` (and every NFL "experience" column) counts COMPLETED seasons: a rookie is 0.  Writing it
# straight into the record made every 2026 draftee read 0, every 2025 draftee read R, and every veteran one year low.
ROOKIE_YEARS_PRO = 1
YEARS_PRO_MAX = 31                        # the field is five bits
# b779 fh1 (10/28): the stored years pro is the
# number of NFL seasons since the player entered the league, counting the season in progress (rookie = 1), whether or not
# he played in every one.  That is what the game's own rollover (0x247B40) adds one to each year, what the Player Card
# labels its season rows from (year = base - (years pro - slot)), and what age, progression and retirement are tuned to.
# The first year is nflverse's ``entry_year`` (data/nfl2k5_entry_years_2026.v1.json).  The earlier ``game_rookie_1``
# convention (nflverse accrued seasons + 1) is refused wherever a data file or edits document is stamped with it.
YEARS_PRO_CONVENTION = "game_years_in_league"
YEARS_PRO_CONVENTION_NOTE = ("years pro = NFL seasons since the player entered the league, counting the season in progress "
                             "(rookie = 1, the card prints R): base season - nflverse entry_year + 1")


def years_pro_from_years_exp(years_exp: Any) -> int:
    """nflverse ``years_exp`` / NFL accrued seasons (rookie 0) -> the game's years pro (rookie 1).

    An empty value is refused, not read as a rookie: nflverse leaves ``years_exp`` blank when it does not know (its 1998,
    1999 and 2001 roster files have none), and reading those blanks as rookies would put whole rosters on R.  A negative or
    non-numeric value is refused too; the field saturates at 31."""

    if years_exp is None or (isinstance(years_exp, str) and not years_exp.strip()):
        raise RosterRecordError("years of experience is empty (unknown, not a rookie): the caller must supply it")
    try:
        value = int(float(years_exp))
    except (TypeError, ValueError):
        raise RosterRecordError(f"years of experience {years_exp!r} is not a number") from None
    _require(value >= 0, f"years of experience {value} is negative")
    return min(YEARS_PRO_MAX, value + ROOKIE_YEARS_PRO)


def years_pro_for_season(season: int, entry_year: int) -> int:
    """The game's years pro in ``season`` for a player who entered the league in ``entry_year`` (rookie year = 1)."""

    _require(entry_year <= season, f"entry year {entry_year} is after season {season}")
    return min(YEARS_PRO_MAX, season - entry_year + ROOKIE_YEARS_PRO)


def accrued_seasons(years_pro: int) -> int:
    """The inverse view: completed seasons (the nflverse / CBA convention) for a stored years pro."""

    return max(0, int(years_pro) - ROOKIE_YEARS_PRO)


def years_pro_label(years_pro: int) -> str:
    """What the Player Card prints: ``R`` for a rookie (stored 1), the stored number otherwise."""

    return "R" if int(years_pro) == ROOKIE_YEARS_PRO else str(int(years_pro))


def is_rookie_years_pro(years_pro: int) -> bool:
    """The game's own rookie predicate (0x1137F0, behind Rookie of the Year and Rookie Watch): stored value < 2."""

    return int(years_pro) <= ROOKIE_YEARS_PRO


# --------------------------------------------------------------------------------------------- fields
@dataclass(frozen=True)
class Field:
    """One stored field: ``width`` bits at ``shift`` inside the ``size``-byte LE word at ``offset``."""

    name: str
    offset: int
    size: int
    shift: int
    width: int
    label: str = ""
    note: str = ""

    @property
    def mask(self) -> int:
        return ((1 << self.width) - 1) << self.shift

    @property
    def maximum(self) -> int:
        return (1 << self.width) - 1


def _f(name: str, offset: int, size: int, shift: int, width: int, label: str = "", note: str = "") -> Field:
    return Field(name, offset, size, shift, width, label or name.replace("_", " ").title(), note)


FIELDS: tuple[Field, ...] = (
    _f("college_pointer", 0x00, 4, 0, 32, "College pointer", "relative pointer to the 8-byte college record"),
    _f("pbp_id", 0x04, 2, 0, 16, "Play-By-Play Name", "index into the recorded name bank"),
    _f("photo_id", 0x06, 2, 0, 16, "Photo", "portrait id (f%04d)"),
    _f("player_type", 0x08, 1, 0, 8, "Player Type",
       "4 = NFL player, 0 = draft class. Bit 2 (0x04) is the game's NFL player marker (it keeps him eligible), "
       "not a name setting. Finn's play-by-play last-name-only setting is the whole word at +0x08 (this byte "
       "and +0x09) equal to 5"),
    _f("unknown_09", 0x09, 1, 0, 8, "Unknown +0x09"),
    _f("contract_value", 0x0A, 2, 0, 16, "Contract Value", "in $10,000 units: 377 = $3.77m"),
    _f("left_shoe", 0x0C, 1, 0, 3, "Left Shoe"),
    _f("right_shoe", 0x0C, 1, 3, 3, "Right Shoe"),
    _f("helmet", 0x0C, 1, 6, 1, "Helmet"),
    _f("headless", 0x0C, 1, 7, 1, "Headless Bit", "Finn's 12Unk1; a set bit renders the model without a head"),
    _f("hair_style", 0x0D, 1, 0, 4, "Hair Style",
       "b775-hs1: 0 = retail (the Dreads bit decides), 1 = retail dreads, 2-12 = the added hair models, "
       "13 = no hair model (nfl2k5_hair_styles; needs that build step); zero in every retail record"),
    _f("unknown_0d_high", 0x0D, 1, 4, 4, "Unknown +0x0D bits 4-7"),
    _f("unknown_0e", 0x0E, 1, 0, 8, "Unknown +0x0E"),
    _f("unknown_0f", 0x0F, 1, 0, 8, "Unknown +0x0F"),
    _f("first_name_pointer", 0x10, 4, 0, 32, "First name pointer"),
    _f("last_name_pointer", 0x14, 4, 0, 32, "Last name pointer"),
    _f("dreads", 0x18, 1, 0, 1, "Dreads"),
    _f("hand", 0x18, 1, 1, 1, "Best Hand", "0 = Left, 1 = Right; the row the game's own editor toggles"),
    _f("eye_black", 0x18, 1, 2, 1, "Eye Black"),
    _f("body", 0x18, 1, 3, 2, "Body Type"),
    _f("turtleneck", 0x18, 1, 5, 2, "Turtleneck"),
    _f("skin_low", 0x18, 1, 7, 1, "Skin bit 0"),
    _f("skin_high", 0x19, 1, 0, 4, "Skin bits 1-4"),
    _f("birth_month", 0x19, 1, 4, 4, "Birth month"),
    _f("birth_day", 0x1A, 1, 0, 5, "Birth day"),
    _f("birth_year_low", 0x1A, 1, 5, 3, "Birth year bits 0-2"),
    _f("birth_year_high", 0x1B, 1, 0, 4, "Birth year bits 3-6"),
    _f("unknown_1b_high", 0x1B, 1, 4, 4, "Unknown +0x1B bits 4-7"),
    _f("sleeves", 0x1C, 1, 0, 2, "Sleeves"),
    _f("neck_roll", 0x1C, 1, 2, 3, "Neck Roll"),
    _f("mouthpiece", 0x1C, 1, 5, 1, "Mouth Piece"),
    _f("left_glove_low", 0x1C, 1, 6, 2, "Left glove bits 0-1"),
    _f("left_glove_high", 0x1D, 1, 0, 2, "Left glove bits 2-3"),
    _f("right_glove", 0x1D, 1, 2, 4, "Right Glove"),
    _f("left_wrist_low", 0x1D, 1, 6, 2, "Left wrist bits 0-1"),
    _f("left_wrist_high", 0x1E, 1, 0, 2, "Left wrist bits 2-3"),
    _f("right_wrist", 0x1E, 1, 2, 4, "Right Wrist"),
    _f("left_elbow_low", 0x1E, 1, 6, 2, "Left elbow bits 0-1"),
    _f("left_elbow_high", 0x1F, 1, 0, 2, "Left elbow bits 2-3"),
    _f("right_elbow", 0x1F, 1, 2, 4, "Right Elbow"),
    _f("unknown_1f_high", 0x1F, 1, 6, 2, "Unknown +0x1F bits 6-7", "Finn's 28Unk1"),
    _f("unknown_20_bit0", 0x20, 4, 0, 1, "Unknown +0x20 bit 0", "Finn's 32Unk1"),
    _f("unknown_20_bits12", 0x20, 4, 1, 2, "Unknown +0x20 bits 1-2"),
    _f("jersey", 0x20, 4, 3, 7, "Jersey Number"),
    _f("face_mask", 0x20, 4, 10, 5, "Face Mask"),
    _f("face_shield", 0x20, 4, 15, 2, "Face Shield"),
    _f("face", 0x20, 4, 17, 4, "Face"),
    _f("unknown_20_bit21", 0x20, 4, 21, 1, "Unknown +0x22 bit 5", "Finn's 32Unk2"),
    _f("unknown_20_high", 0x20, 4, 22, 10, "Unknown +0x22/+0x23 high", "an 8-bit field at bits 22-29 plus two flag bits"),
    _f("contract_remaining", 0x24, 1, 0, 4, "Years Remaining"),
    _f("unknown_24_high", 0x24, 1, 4, 4, "Unknown +0x24 bits 4-7", "Finn's 36Unk"),
    _f("years_pro", 0x25, 1, 0, 5, "Years Pro",
       "seasons in the league, this one included: 1 = rookie (the card prints R), 2 = second year; not nflverse years_exp"),
    _f("unknown_25_high", 0x25, 1, 5, 3, "Unknown +0x25 bits 5-7"),
    _f("contract_type", 0x26, 1, 0, 4, "Contract Type"),
    _f("contract_bonus", 0x26, 1, 4, 4, "Signing Bonus"),
    _f("contract_length", 0x27, 1, 0, 4, "Contract Length"),
    _f("unknown_27_high", 0x27, 1, 4, 4, "Unknown +0x27 bits 4-7", "Finn's 39Unk"),
    _f("injured_reserve", 0x28, 2, 0, 8, "Injured Reserve", "Finn writes 0xEE here when a player goes on IR"),
    _f("unknown_29_low", 0x28, 2, 8, 2, "Unknown +0x29 bits 0-1", "Finn's 41Unk"),
    _f("depth_rank", 0x28, 2, 10, 3, "Depth Rank"),
    _f("depth_side", 0x28, 2, 13, 3, "Depth Side"),
    _f("weight_raw", 0x2A, 1, 0, 8, "Weight", "pounds - 150"),
    _f("height", 0x2B, 1, 0, 8, "Height", "inches"),
    _f("history_pointer", 0x2C, 4, 0, 32, "History Pointer", "the per-season stat stream nfl2k5_team_history rebuilds"),
    _f("unknown_30", 0x30, 4, 0, 32, "Unknown +0x30..+0x33"),
    _f("pool_kind", 0x34, 1, 0, 8, "Pool Kind"),
    _f("position", 0x35, 1, 0, 8, "Position"),
    *(_f(name, 0x36 + index, 1, 0, 8, RATING_LABELS[name]) for index, name in enumerate(RATING_BYTE_ORDER)),
    _f("unknown_52", 0x52, 1, 0, 8, "Unknown +0x52"),
    _f("star_tag", 0x53, 1, 0, 1, "Star Tag", "the studio's own bit; nfl2k5_player_tags writes it"),
    _f("unknown_53_high", 0x53, 1, 1, 7, "Unknown +0x53 bits 1-7"),
)
FIELD_BY_NAME = {f.name: f for f in FIELDS}
COMPOSITE_FIELDS = ("skin", "birth_year", "left_glove", "left_wrist", "left_elbow", "weight")
# The composites the record keeps in two halves. An edits document always carries both halves of one (see edits_document).
SPLIT_FIELDS = ("skin", "birth_year", "left_glove", "left_wrist", "left_elbow")
POINTER_FIELDS = ("college_pointer", "first_name_pointer", "last_name_pointer", "history_pointer")


def field_coverage() -> list[int]:
    """Bits claimed per record byte -- 8 for all 84 bytes, which is what makes the codec exact."""

    bits = [0] * PLAYER_SIZE
    for f in FIELDS:
        for bit in range(f.shift, f.shift + f.width):
            bits[f.offset + bit // 8] += 1
    return bits


_FIELD_NAMES = tuple(f.name for f in FIELDS)
_DECODED: dict[bytes, tuple[int, ...]] = {}      # b81 item 6: raw record -> field values (bounded below)
_DECODED_LIMIT = 16384
# b81 wave 3: records this process has produced with encode_record. decode_record of such bytes gives back the exact
# values that made them, so a record decoded from them can reuse the bytes instead of encoding again (a composed franchise
# edit re-reads the whole roster and then writes it, 4,164 encodes, about 0.6 s).
_ENCODED_RAW: set[bytes] = set()


def decode_record(raw: bytes) -> dict[str, int]:
    """Every field of one 0x54 record, named fields and unknown bits alike.

    b81: remembered by the record's bytes. One franchise edit read the 4,164-record SOFTDRINK arena nine times
    (the Rosters document and the save codecs' checks each decode every record); unchanged records now come from
    this table. A fresh dict is returned every time, so callers may edit it."""

    _require(len(raw) == PLAYER_SIZE, f"a player record is {PLAYER_SIZE} bytes, got {len(raw)}")
    key = bytes(raw)
    known = _DECODED.get(key)
    if known is not None:
        return dict(zip(_FIELD_NAMES, known))
    out: dict[str, int] = {}
    for f in FIELDS:
        word = int.from_bytes(raw[f.offset: f.offset + f.size], "little")
        out[f.name] = (word >> f.shift) & ((1 << f.width) - 1)
    if len(_DECODED) >= _DECODED_LIMIT:
        _DECODED.clear()
    _DECODED[key] = tuple(out[name] for name in _FIELD_NAMES)
    return out


def encode_record(values: Mapping[str, int]) -> bytes:
    """The 0x54 bytes for a full field mapping (the inverse of :func:`decode_record`)."""

    words: dict[tuple[int, int], int] = {}
    for f in FIELDS:
        _require(f.name in values, f"encode_record is missing the field {f.name!r}")
        value = int(values[f.name])
        _require(0 <= value <= f.maximum, f"{f.name} = {value} does not fit in {f.width} bits")
        key = (f.offset, f.size)
        words[key] = words.get(key, 0) | (value << f.shift)
    raw = bytearray(PLAYER_SIZE)
    for (offset, size), word in words.items():
        raw[offset: offset + size] = word.to_bytes(size, "little")
    return bytes(raw)


HISTORY_END_BIT = 0x80000000          # the last word of a player's history stream
HISTORY_POSTSEASON_BIT = 0x20000000   # a postseason row (0x14EDB0 phase 1)
HISTORY_CLEAR_FIELDS = (13, 8, 2)     # receiving, passing and rushing yards: the three averages the game divides by
HISTORY_CLEAR_WORDS = 6
HISTORY_CAPACITY_LARGE, HISTORY_CAPACITY_SMALL = 50_000, 20_000


def neutral_history(slot: int) -> tuple[int, ...]:
    """b81 R9: the six-word stream the game's own writer 0x14F220 leaves when it records zero for fields 2, 8 and 13 in
    the regular season and then the postseason of season slot ``slot`` (Codex's native witness: slot 9 gave
    0x248D0000 0x24880000 0x24820000 0x048D0000 0x04880000 0x84820000). Every getter reads zero and the three averages
    have a row to divide by."""

    _require(0 <= int(slot) <= 31, f"season slot {slot} is outside 0-31")
    words = [phase | (int(slot) << 23) | (field << 16)
             for phase in (HISTORY_POSTSEASON_BIT, 0) for field in HISTORY_CLEAR_FIELDS]
    words[-1] |= HISTORY_END_BIT
    return tuple(words)


def _signed(value: int) -> int:
    return value - (1 << 32) if value >= (1 << 31) else value


def validate_reference_year(year: int | None) -> int | None:
    _require(year is None or (type(year) is int and 100 <= year <= 9999),
             "birth-year reference must be an integer in 100..9999, or None")
    return year


def decode_birth_year(raw: int, reference_year: int | None = None) -> int:
    """Resolve live DOBs in [current year - 99, current year].

    Modulo-100 storage cannot identify an archived person over a century old.
    Without context retain the legacy 1955..2054 pivot and 100..127 encodings
    produced by old Studio writers. Reading never rewrites those encodings.
    """
    _require(type(raw) is int and 0 <= raw <= 127, "birth-year bits must be in 0..127")
    validate_reference_year(reference_year)
    if reference_year is None:
        return 1900 + raw if raw > 54 else 2000 + raw
    return reference_year - (reference_year - raw % 100) % 100


def encode_birth_year(year: int, reference_year: int | None = None) -> int:
    """Write canonical modulo-100 births only when that context can round-trip."""
    validate_reference_year(reference_year)
    _require(type(year) is int and 1 <= year <= 9999, "birth year must be an integer in 1..9999")
    ceiling = 2054 if reference_year is None else reference_year
    _require(ceiling - 99 <= year <= ceiling,
             f"birth year {year} is outside {ceiling - 99}..{ceiling}; set the current year context")
    return year % 100


def franchise_reference_year(payload: bytes | bytearray, preamble: int,
                             base_year: int = 2004) -> int | None:
    """Only infer a season index from the known full franchise envelope.

    A bare/wrapped ROST or an arbitrary opaque suffix carries no year context.
    The executable base year is never inferred from a save's bytes.
    """
    from . import nfl2k5_save_writer as writer
    writer.validate_franchise_base_year(base_year)
    from . import nfl2k5_franchise_extension as ext
    if ext.layout(payload) is not None:              # b780 j23: every franchise footer
        payload = payload[:ext.native_length(payload)]
    else:
        from . import nfl2k5_player_progression as progress
        at = progress.footer_start(payload)
        if at is not None:
            payload = payload[:at]
    native_size = len(payload)
    from . import nfl2k5_my_career_save as career
    if native_size in career.SIZES:
        native_size = career.native_size(payload)
    if (native_size in (writer.FRANCHISE_SAVE_SIZE, writer.FRANCHISE_SAVE_SIZE + 0x1000) + writer.CAPACITY_SAVE_SIZES
            and preamble == 0x300
            and payload[0x2E0:0x2E4] == b"ROST"
            and struct.unpack_from("<I", payload, 0x2E4)[0] == 0x91020 + native_size - writer.FRANCHISE_SAVE_SIZE
            and payload[0x30C:0x310] == b"ROST"
            and struct.unpack_from("<I", payload, 0x310)[0] == (1 if native_size > writer.FRANCHISE_SAVE_SIZE else 0)):
        return base_year + payload[writer.FRANCHISE_YEAR_OFFSET + native_size - writer.FRANCHISE_SAVE_SIZE]
    return None


def finn_ir_marker(values: Mapping[str, int]) -> bool:
    """Finn's injured-reserve marker in a save without an IR list (b81 finn-r2 review F1): +0x28 is exactly 0x00EE (the
    low byte Finn writes over a healthy player's empty injury id) and the game's injured bit (+0x20 bit 31) is clear.
    A low byte of 0xEE alone is not enough: the game's own injury id 750 (0x2EE) ends in it (T.J. Edwards on the
    SOFTDRINK 2026 season). In a franchise save the IR list decides, never this byte."""

    return (int(values["injured_reserve"]) == 0xEE and int(values["unknown_29_low"]) == 0
            and not int(values["unknown_20_high"]) & 0x200)


class PlayerRecord:
    """A decoded 0x54 record with typed access to every field and to the composites."""

    __slots__ = ("values", "scheme", "reference_year", "_encoded")

    def __init__(self, values: Mapping[str, int], scheme: str = "retail", *,
                 reference_year: int | None = None) -> None:
        self.values: dict[str, int] = dict(values)
        self._encoded: tuple[tuple[tuple[str, int], ...], bytes] | None = None
        # which position table this record's code should be READ through; the stored bytes never
        # change with it (see POSITION_SCHEMES)
        self.scheme: str = normalise_scheme(scheme)
        self.reference_year = validate_reference_year(reference_year)

    @classmethod
    def decode(cls, raw: bytes, scheme: str = "retail", *, reference_year: int | None = None) -> "PlayerRecord":
        record = cls(decode_record(raw), scheme, reference_year=reference_year)
        key = bytes(raw)
        if key in _ENCODED_RAW:
            record._encoded = (tuple(record.values.items()), key)
        return record

    def encode(self) -> bytes:
        """The 0x54 bytes. b81: remembered against the exact field values, so writing a 4,164-record roster encodes only
        the records that changed since the last write (every franchise edit wrote the roster twice, about 3 s)."""

        key = tuple(self.values.items())
        cached = self._encoded
        if cached is not None and cached[0] == key:
            return cached[1]
        raw = encode_record(self.values)
        self._encoded = (key, raw)
        if len(_ENCODED_RAW) >= _DECODED_LIMIT:
            _ENCODED_RAW.clear()
        _ENCODED_RAW.add(raw)
        return raw

    def copy(self) -> "PlayerRecord":
        return PlayerRecord(self.values, self.scheme, reference_year=self.reference_year)

    @property
    def depth_locks(self) -> dict[str, bool]:
        """Independent rank/side/KR1/KR2/PR locks; +0x53's star is separate."""
        from .nfl2k5_depth_locks import LOCK_BITS
        return {role: bool(self.values["unknown_52"] & bit) for role, bit in LOCK_BITS.items()}

    def set_depth_lock(self, role: str, enabled: bool = True) -> None:
        """Raw record setter. Use the document API to validate team conflicts."""
        from .nfl2k5_depth_locks import lock_bit
        bit = lock_bit(role)
        _require(isinstance(enabled, bool), "enabled must be a boolean")
        value = self.values["unknown_52"]
        self.values["unknown_52"] = value | bit if enabled else value & ~bit

    @property
    def abilities(self) -> dict[str, bool]:
        return {name: bool(self.values[field] & bit) for name, (field, bit) in ABILITY_BITS.items()}

    def set_ability(self, name: str, enabled: bool) -> None:
        _require(name in ABILITY_BITS, f"unknown ability {name!r}")
        _require(isinstance(enabled, bool), "enabled must be a boolean")
        field, bit = ABILITY_BITS[name]
        self.values[field] = self.values[field] | bit if enabled else self.values[field] & ~bit

    @property
    def ability_tier(self) -> int:
        """Rules v2 tier, physical footer +0x53 bits 6..7. No inferred star."""
        return (self.values["unknown_53_high"] >> 5) & 3

    @ability_tier.setter
    def ability_tier(self, value: int) -> None:
        _require(type(value) is int and 0 <= value <= 3, "ability tier accepts 0..3")
        self.values["unknown_53_high"] = (self.values["unknown_53_high"] & 0x1f) | value << 5

    # ------------------------------------------------------------------ raw field access
    @property
    def guardian_cap(self) -> bool:
        """The overlay selection at physical +0x53 bit 5, separate from abilities."""
        return bool(self.values["unknown_53_high"] & 0x10)

    @guardian_cap.setter
    def guardian_cap(self, enabled: bool) -> None:
        _require(type(enabled) is bool, "Guardian cap requires a Boolean")
        value = self.values["unknown_53_high"]
        self.values["unknown_53_high"] = value | 0x10 if enabled else value & ~0x10

    def _arm_get(self, name: str) -> int:
        shift, mask = ARM_SLEEVE_BITS[name]
        return self.values["unknown_0e"] >> shift & mask

    def _arm_set(self, name: str, value: int) -> None:
        """A sleeve on one arm switches the old "sleeves" field off: the game would draw that one on both arms, under it."""
        shift, mask = ARM_SLEEVE_BITS[name]
        _require(0 <= int(value) < len(ENUMS[name]), f"{name} accepts 0..{len(ENUMS[name]) - 1}, got {value}")
        self.values["unknown_0e"] = self.values["unknown_0e"] & ~(mask << shift) & 0xFF | int(value) << shift
        if self.values["unknown_0e"] & 0x0F:
            self.values["sleeves"] = 0

    left_arm_sleeve = property(lambda self: self._arm_get("left_arm_sleeve"),
                               lambda self, value: self._arm_set("left_arm_sleeve", value))
    right_arm_sleeve = property(lambda self: self._arm_get("right_arm_sleeve"),
                                lambda self, value: self._arm_set("right_arm_sleeve", value))
    arm_sleeve_colour = property(lambda self: self._arm_get("arm_sleeve_colour"),
                                 lambda self, value: self._arm_set("arm_sleeve_colour", value))
    # the gloves he wears, both hands, plain white: none of the game's own pairs is
    white_gloves = property(lambda self: self._arm_get("white_gloves"),
                            lambda self, value: self._arm_set("white_gloves", value))

    @property
    def sleeves_twice(self) -> bool:
        """The old field and a sleeve per arm at once: nobody may leave a build like this."""
        return bool(self.values["sleeves"] and self.values["unknown_0e"] & 0x0F)

    def get(self, name: str) -> int:
        if name in ABILITY_BITS:
            return int(self.abilities[name])
        if name in COMPOSITE_FIELDS or name in VIRTUAL_FIELDS:
            return int(getattr(self, name))
        _require(name in FIELD_BY_NAME, f"no roster field named {name!r}")
        return self.values[name]

    def set(self, name: str, value: int, *, normalise_commentary: bool = True) -> None:
        if name == "guardian_cap":
            _require(type(value) in (int, bool) and value in (0, 1), "Guardian cap accepts 0 or 1")
            self.guardian_cap = bool(value)
            return
        if name in STYLE_RATINGS or name in VIRTUAL_FIELDS:
            _require(type(value) is int, f"{name} requires a whole number")
        if name in ABILITY_BITS:
            _require(value in (0, 1), "ability accepts 0 or 1")
            self.set_ability(name, bool(value))
            return
        if name in COMPOSITE_FIELDS or name in VIRTUAL_FIELDS:
            setattr(self, name, int(value))
            return
        f = FIELD_BY_NAME.get(name)
        _require(f is not None, f"no roster field named {name!r}")
        assert f is not None
        _require(0 <= int(value) <= f.maximum, f"{f.label} accepts 0..{f.maximum}, got {value}")
        self.values[name] = int(value)
        if name == "sleeves" and int(value):
            self.values["unknown_0e"] &= 0x80       # the old choice for both arms takes the sleeve per arm away
        if normalise_commentary and name == "jersey" and PBP_NUMBER_BASE <= self.values["pbp_id"] < PBP_NUMBER_BASE + 100:
            self.values["pbp_id"] = number_commentary_id(int(value))

    # ------------------------------------------------------------------ composites
    @property
    def skin(self) -> int:
        return self.values["skin_low"] | (self.values["skin_high"] << 1)

    @skin.setter
    def skin(self, value: int) -> None:
        _require(0 <= value <= 31, f"skin accepts 0..31, got {value}")
        self.values["skin_low"] = value & 1
        self.values["skin_high"] = (value >> 1) & 0xF

    @property
    def birth_year(self) -> int:
        raw = self.values["birth_year_low"] | (self.values["birth_year_high"] << 3)
        return decode_birth_year(raw, self.reference_year)

    @birth_year.setter
    def birth_year(self, value: int) -> None:
        raw = encode_birth_year(value, self.reference_year)
        if self.birth_year == value:
            return  # Preserve legacy 100..127 encodings on a no-op assignment.
        self.values["birth_year_low"] = raw & 0x7
        self.values["birth_year_high"] = (raw >> 3) & 0xF

    @property
    def birth_date(self) -> dt.date | None:
        month, day = self.values["birth_month"], self.values["birth_day"]
        if not (1 <= month <= 12 and 1 <= day <= 31):
            return None
        try:
            return dt.date(self.birth_year, month, day)
        except ValueError:
            return None

    @birth_date.setter
    def birth_date(self, value: dt.date) -> None:
        self.birth_year = value.year  # Validate before mutating month/day.
        self.values["birth_month"] = value.month
        self.values["birth_day"] = value.day

    @property
    def weight(self) -> int:
        return self.values["weight_raw"] + 150

    @weight.setter
    def weight(self, value: int) -> None:
        _require(150 <= value <= 405, f"weight accepts 150..405 lb, got {value}")
        self.values["weight_raw"] = value - 150

    def _split(self, name: str) -> int:
        return self.values[f"{name}_low"] | (self.values[f"{name}_high"] << 2)

    def _set_split(self, name: str, value: int) -> None:
        _require(0 <= value <= 15, f"{name} accepts 0..15, got {value}")
        self.values[f"{name}_low"] = value & 0x3
        self.values[f"{name}_high"] = (value >> 2) & 0x3

    @property
    def left_glove(self) -> int:
        return self._split("left_glove")

    @left_glove.setter
    def left_glove(self, value: int) -> None:
        self._set_split("left_glove", value)

    @property
    def left_wrist(self) -> int:
        return self._split("left_wrist")

    @left_wrist.setter
    def left_wrist(self, value: int) -> None:
        self._set_split("left_wrist", value)

    @property
    def left_elbow(self) -> int:
        return self._split("left_elbow")

    @left_elbow.setter
    def left_elbow(self, value: int) -> None:
        self._set_split("left_elbow", value)

    # ------------------------------------------------------------------ style channels
    @property
    def power_run_style_bucket(self) -> int:
        """0 Finesse / 1 Balanced / 2 Power, decoded the way the game's own editor decodes it."""

        value = self.values["power_run_style"]
        low, high = POWER_RUN_STYLE_THRESHOLDS
        return 0 if value < low else (1 if value < high else 2)

    @power_run_style_bucket.setter
    def power_run_style_bucket(self, index: int) -> None:
        _require(type(index) is int and 0 <= index < len(POWER_RUN_STYLE_VALUES),
                 f"power run style accepts 0..{len(POWER_RUN_STYLE_VALUES) - 1}, got {index}")
        self.values["power_run_style"] = POWER_RUN_STYLE_VALUES[index]

    @property
    def throw_style(self) -> int:
        """The parity bit of Scramble (+0x4F): the only bit test on any rating byte in the game."""

        return self.values["scramble"] & 1

    @throw_style.setter
    def throw_style(self, style: int) -> None:
        _require(type(style) is int and style in (0, 1), f"throw style is 0 or 1, got {style}")
        self.values["scramble"] = (self.values["scramble"] & ~1) | style

    def set_scramble_magnitude(self, value: int) -> None:
        """Move the Scramble rating without disturbing the throw-style bit."""

        _require(type(value) is int and 0 <= value <= 255, f"scramble accepts 0..255, got {value}")
        self.values["scramble"] = (value & ~1) | (self.values["scramble"] & 1)

    @property
    def mobile_quarterback(self) -> bool:
        """The engine's own second test: 0.01*Scramble + 0.01*Agility > 1.5 picks the high family."""

        return (self.values["scramble"] + self.values["agility"]) / 100.0 > SCRAMBLE_AGILITY_THRESHOLD

    # ------------------------------------------------------------------ conveniences
    @property
    def position_code(self) -> int:
        return self.values["position"]

    @property
    def position_name(self) -> str:
        """The abbreviation this record's scheme prints for its code (retail unless told otherwise)."""

        return position_name(self.values["position"], self.scheme)

    @property
    def position_long_name(self) -> str:
        return position_long_name(self.values["position"], self.scheme)

    @property
    def rating_profile(self) -> str:
        """The retail position whose rating card set the game uses for this record's code."""

        return rating_profile(self.values["position"])

    @property
    def player_type_word(self) -> int:
        """The little-endian word at +0x08 that Finn's player form reads (player_type, then unknown_09)."""

        return self.values["player_type"] | (self.values["unknown_09"] << 8)

    @property
    def pbp_last_name_only(self) -> bool:
        """Finn's "PBP Last Only" checkbox: checked exactly when the whole word at +0x08 equals 5."""

        return self.player_type_word == PBP_LAST_ONLY_WORD

    @property
    def on_injured_reserve(self) -> bool:
        """The low byte Finn writes on IR (any id ending in 0xEE, which includes the game's injury 750). Not the
        Studio's IR test: use ``RosterDocument.is_on_injured_reserve`` (b81 finn-r2 review F1). Kept for the callers
        that only become more cautious with it (save-to-disc, team transfer); see finn-r2/REVIEW_ME.md."""
        return self.values["injured_reserve"] == 0xEE

    @property
    def contract_millions(self) -> float:
        return self.values["contract_value"] / 100.0

    @property
    def contract_penalty_millions(self) -> float:
        """Finn shows this greyed out: value x bonus%.  Derived, never stored."""

        return self.contract_millions * self.values["contract_bonus"] * 0.10

    @property
    def height_text(self) -> str:
        inches = self.values["height"]
        return f"{inches // 12}'{inches % 12}\""

    def ratings(self) -> dict[str, int]:
        return {name: self.values[name] for name in RATING_BYTE_ORDER}

    def overall(self) -> int:
        """The grid's headline number: this module's own position-weighted rating, 0-99.

        **Not the game's overall.**  The executable computes its own from weights nobody has
        extracted yet; this is a documented, stable estimate (``OVERALL_WEIGHTS``) that sorts a
        depth chart sensibly and moves when you edit the ratings that matter for the position."""

        weights = OVERALL_WEIGHTS_BY_CODE.get(self.values["position"])
        if not weights:
            named = [self.values[name] for name in RATING_BYTE_ORDER if name not in STYLE_RATINGS]
            return round(sum(named) / len(named))
        total = sum(self.values[name] * weight for name, weight in weights.items())
        return max(0, min(99, round(total / sum(weights.values()))))


# --------------------------------------------------------------------------------------------- strings
def encoded_size(text: str) -> int:
    """Bytes a zero-terminated UTF-16LE string needs."""

    return len(text.encode("utf-16-le")) + 2


@dataclass
class Allocation:
    offset: int
    capacity: int               # bytes, including the terminator
    text: str


class StringPool:
    """The player-name (or college-name) strings, as a set of fixed byte allocations.

    The pool is discovered from the pointers that reference it, so it never claims a byte the
    retail data did not already spend on a string of this kind.  Reuse first, rewrite in place
    second, refuse third -- there is nowhere to grow into.
    """

    def __init__(self, body: bytearray, offsets: Iterable[int], label: str) -> None:
        self.body = body
        self.label = label
        self.blocks: dict[int, Allocation] = {}
        self.free: dict[int, int] = {}          # offset -> capacity
        used = sorted(set(offsets))
        _require(bool(used), f"the {label} pool has no strings")
        for offset in used:
            text, size = read_utf16z(body, offset)
            self.blocks[offset] = Allocation(offset, size, text)
        self.start = used[0]
        self.end = max(a.offset + a.capacity for a in self.blocks.values())
        # any byte inside the span that no string claims is free space we may reuse
        cursor = self.start
        for offset in used:
            block = self.blocks[offset]
            if offset > cursor:
                self.free[cursor] = offset - cursor
            cursor = max(cursor, offset + block.capacity)
        if cursor < self.end:
            self.free[cursor] = self.end - cursor
        self._by_text: dict[str, list[int]] = {}
        for block in self.blocks.values():
            self._by_text.setdefault(block.text, []).append(block.offset)

    # ------------------------------------------------------------------ reads
    def text_at(self, offset: int) -> str:
        block = self.blocks.get(offset)
        return block.text if block is not None else read_utf16z(self.body, offset)[0]

    def offsets_for(self, text: str) -> list[int]:
        return list(self._by_text.get(text, ()))

    def release_if_unused(self, offset: int) -> bool:
        """Give a block back once its last pointer has moved away (the reuse path leaves one)."""

        if offset not in self.blocks:
            return False
        self._release(offset)
        return True

    @property
    def capacity_bytes(self) -> int:
        return self.end - self.start

    @property
    def free_bytes(self) -> int:
        return sum(self.free.values())

    def summary(self) -> dict[str, Any]:
        return {"label": self.label, "start": f"0x{self.start:x}", "end": f"0x{self.end:x}",
                "strings": len(self.blocks), "unique": len(self._by_text),
                "capacity_bytes": self.capacity_bytes, "free_bytes": self.free_bytes,
                "free_blocks": len(self.free)}

    # ------------------------------------------------------------------ writes
    def _write(self, offset: int, capacity: int, text: str) -> Allocation:
        raw = text.encode("utf-16-le") + b"\0\0"
        _require(len(raw) <= capacity, f"{self.label}: {text!r} does not fit in {capacity} bytes")
        self.body[offset: offset + len(raw)] = raw
        block = Allocation(offset, capacity, text)
        self.blocks[offset] = block
        self._by_text.setdefault(text, []).append(offset)
        return block

    @staticmethod
    def _merge(free: dict[int, int], offset: int, capacity: int) -> None:
        """Give ``capacity`` bytes at ``offset`` back, joined to any free neighbour."""

        end = offset + capacity
        follower = free.pop(end, None)
        if follower is not None:
            end += follower
        for start, size in list(free.items()):
            if start + size == offset:
                del free[start]
                offset = start
                break
        free[offset] = end - offset

    def _release(self, offset: int) -> None:
        block = self.blocks.pop(offset, None)
        if block is None:
            return
        holders = self._by_text.get(block.text)
        if holders and offset in holders:
            holders.remove(offset)
            if not holders:
                self._by_text.pop(block.text, None)
        self._merge(self.free, offset, block.capacity)

    def _take_free(self, need: int) -> tuple[int, int]:
        """Smallest free block that fits (best fit keeps the big holes for the long names)."""

        size, offset = min((size, offset) for offset, size in self.free.items() if size >= need)
        del self.free[offset]
        spare = size - need
        if spare >= 2:                          # the remainder can still hold an empty string
            self.free[offset + need] = spare
            return offset, need
        return offset, size                     # a remainder under one terminator stays with the block

    def place(self, text: str, *, current: int | None, sole_user: bool) -> int:
        """Offset the pointer should carry for ``text``; writes bytes only when it has to.

        ``current`` is the offset the pointer holds now and ``sole_user`` says whether it is the
        only pointer at that offset (only then may the bytes there be rewritten)."""

        existing = self._by_text.get(text)
        if existing:
            return existing[0]                                  # reuse: Finn's shared name
        need = encoded_size(text)
        releasable = current if (sole_user and current is not None and current in self.blocks) else None
        trial = dict(self.free)
        if releasable is not None:
            self._merge(trial, releasable, self.blocks[releasable].capacity)
        if not any(size >= need for size in trial.values()):
            raise RosterPoolFull(
                f"the {self.label} pool is full: {text!r} needs {need} bytes and the largest free "
                f"block is {max(trial.values(), default=0)}. Point this player at a name that "
                f"already exists, or shorten another player's name first.")
        if releasable is not None:
            self._release(releasable)
        offset, capacity = self._take_free(need)
        return self._write(offset, capacity, text).offset


def read_utf16z(body: bytes | bytearray, offset: int) -> tuple[str, int]:
    """The zero-terminated UTF-16LE string at ``offset`` and the bytes it occupies."""

    _require(0 <= offset < len(body), f"string offset 0x{offset:x} is outside the body")
    end = offset
    while end + 1 < len(body) and body[end: end + 2] != b"\0\0":
        end += 2
    return bytes(body[offset:end]).decode("utf-16-le", "replace"), end + 2 - offset


# --------------------------------------------------------------------------------------------- document
@dataclass
class TeamRecord:
    index: int
    offset: int
    nickname: str
    abbreviation: str
    city: str
    player_count: int
    slots: list[int] = dc_field(default_factory=list)      # body offsets of the players, depth order
    original_slots: tuple[int, ...] = ()                   # what the list held when we parsed it
    coach_offset: int | None = None
    scheme: int = 0
    clean_parse: bool = True                               # count byte == pointers we could resolve
    repaired: bool = False                                 # a repair rewrote the count / the whole list
    stadium_index: int | None = None                       # record ordinal, not the stadium's asset ID
    kind: int | None = None
    asset_id: int | None = None

    @property
    def reordered(self) -> bool:
        return tuple(self.slots) != self.original_slots

    @property
    def changed(self) -> bool:
        """Order or membership differs from the load state (``reordered`` is the older name)."""

        return self.reordered

    @property
    def is_club(self) -> bool:
        return self.index < 32 or (self.kind in (2, 4) if self.kind is not None else self.index < CLUB_TEAM_COUNT)

    @property
    def display(self) -> str:
        return f"{self.city} {self.nickname}".strip() or self.abbreviation or f"Team {self.index}"


@dataclass
class Player:
    pool: str
    index: int
    offset: int
    record: PlayerRecord
    first: str = ""
    last: str = ""
    college: str = ""
    college_index: int | None = None
    teams: list[int] = dc_field(default_factory=list)
    group: str = "pool"                                     # team / free_agent / draft_class / pool

    @property
    def key(self) -> str:
        birth = self.record.birth_date
        return f"{self.last},{self.first},{birth.isoformat() if birth else ''}"

    @property
    def display(self) -> str:
        return f"{self.first} {self.last}".strip() or f"#{self.index}"


class RosterDocument:
    """A whole roster block: players, teams, colleges, free agents and the two string pools.

    Load it from a disc image / loose packs, a bare ROST body or an Xbox save container; edit the
    records and names in memory; write it back to a **copy** of whichever it came from.
    """

    def __init__(self, body: bytes | bytearray, *, base: int = 0, source: str = "body",
                 container: "SaveContainer | None" = None, resource_header: bytes = b"",
                 scheme: str = "retail", reference_year: int | None = None,
                 base_year: int = 2004, modern_ir: bool = False) -> None:
        self.modern_ir = bool(modern_ir)
        self.body = bytearray(body)
        self.base = base
        self.source = source
        self.container = container
        self.resource_header = bytes(resource_header)
        self.original = bytes(body)
        self.scheme = normalise_scheme(scheme)
        self.base_year = base_year
        self.reference_year = validate_reference_year(
            reference_year if reference_year is not None else franchise_reference_year(body, base, base_year))
        # what the data alone says; the panel overwrites it with the disc's patch states or the
        # user's choice (see detect_scheme)
        self.scheme_detection: dict[str, Any] = {}
        self._parse()
        self.set_scheme(self.scheme)

    @property
    def college_warning(self) -> str:
        from .nfl2k5_college_check import warning
        return warning(sum(player.college_index is None for player in self.players))

    def set_reference_year(self, year: int | None) -> None:
        """Change DOB interpretation only; no stored fields or dirty state change."""
        self.reference_year = validate_reference_year(year)
        for player in self.players:
            player.record.reference_year = self.reference_year

    # ------------------------------------------------------------------ position scheme
    def set_scheme(self, scheme: str) -> str:
        """Read every position code through ``scheme`` (retail | edge | one_pool).

        Nothing in the body changes: this decides which names the editor prints, which chips it
        offers, which codes the Position picker will write and which code a CSV's ``OLB`` maps to.
        """

        self.scheme = normalise_scheme(scheme)
        for player in self.players:
            player.record.scheme = self.scheme
        return self.scheme

    def position_census(self, pool: str | None = "primary") -> dict[int, int]:
        """How many players carry each position code, by default in the primary pool only.

        The 68 secondary records are the class generator's templates: they are keyed one per enum
        and ``tools/nfl2k5_roster_reclassify`` deliberately leaves them alone, so a reclassified
        roster still holds an OLB template.  Counting them would hide the one signal there is.
        """

        counts = {code: 0 for code in range(len(POSITIONS))}
        for player in self.players:
            if pool is not None and player.pool != pool:
                continue
            code = player.record.values["position"]
            counts[code] = counts.get(code, 0) + 1
        return counts

    # ------------------------------------------------------------------ pointers
    def rel(self, field_offset: int) -> int | None:
        value = struct.unpack_from("<i", self.body, field_offset)[0]
        return None if value == 0 else field_offset + value - 1

    def set_rel(self, field_offset: int, target: int | None) -> None:
        struct.pack_into("<i", self.body, field_offset, 0 if target is None else target - field_offset + 1)

    def u32(self, offset: int) -> int:
        return struct.unpack_from("<I", self.body, offset)[0]

    # ------------------------------------------------------------------ parse
    def _parse(self) -> None:
        b, base = self.body, self.base
        _require(len(b) >= base + 0x100, "the roster block is truncated")
        _require(bytes(b[base + 0x0C: base + 0x10]) == b"ROST", "ROST preamble (magic at +0x0C)")
        self.version = self.u32(base + 0x10)
        _require(self.version in ROST_VERSIONS, f"ROST version {self.version} (expected 17 for a disc "
                                                 "resource or 0 for a save arena)")
        if self.version in (1, 18):
            # The grown schema owns a fixed tail and moved tables. Validate all
            # pointers against that boundary before the editor follows them.
            from .nfl2k5_save_rost import decode
            decode(bytes(b), base_year=self.base_year, reference_year=self.reference_year)
        root = self.rel(base + 0x14)
        expected_root = base + ROST_VERSIONS[self.version]
        _require(root == expected_root, f"the roster object should sit at +0x{ROST_VERSIONS[self.version]:x}, "
                                        f"found {root}")
        # every object field below is written as OBJ_OFF + x (the disc layout); a version-0 save arena keeps the
        # same object 0x20 bytes earlier, so address them through a virtual base instead of the real one
        ob = self.obj_base = root - OBJ_OFF
        self.players: list[Player] = []
        self.by_offset: dict[int, Player] = {}
        for pool in POOLS:
            count_field, table_field = ob + POOL_FIELDS[pool][0], ob + POOL_FIELDS[pool][1]
            count = self.u32(count_field)
            table = self.rel(table_field)
            _require(table is not None, f"the {pool} player table pointer is null")
            assert table is not None
            _require(0 <= count <= 8000, f"implausible {pool} player count {count}")
            _require(table + count * PLAYER_SIZE <= len(b), f"the {pool} player table runs past the body")
            for index in range(count):
                offset = table + index * PLAYER_SIZE
                player = Player(pool=pool, index=index, offset=offset,
                                record=PlayerRecord.decode(bytes(b[offset: offset + PLAYER_SIZE]),
                                                           self.scheme, reference_year=self.reference_year))
                self.players.append(player)
                self.by_offset[offset] = player
        self.primary_table = self.rel(ob + POOL_FIELDS["primary"][1])
        # colleges
        self.colleges: list[str] = []
        self.college_offsets: list[int] = []
        college_count = self.u32(ob + COLLEGE_COUNT_FIELD)
        college_table = self.rel(ob + COLLEGE_TABLE_FIELD)
        self.college_table = college_table
        self.college_count = college_count
        college_strings: list[int] = []
        if college_table is not None and 0 < college_count <= 4000:
            for index in range(college_count):
                record = college_table + index * COLLEGE_SIZE
                target = self.rel(record)
                self.college_offsets.append(record)
                if target is None:
                    self.colleges.append("")
                    continue
                college_strings.append(target)
                self.colleges.append(read_utf16z(b, target)[0])
        self.college_record_index = {offset: i for i, offset in enumerate(self.college_offsets)}
        from . import nfl2k5_roster_storage as storage
        arena_end = len(b)
        if base >= 0x20 and b[base - 0x20:base - 0x1C] == b"ROST":
            arena_end = base + self.u32(base - 0x1C)
        from . import nfl2k5_roster_arena as arena
        try:
            self.overflow = arena.read(b, root, arena_end, self.version)
        except arena.ArenaError as exc:
            raise RosterRecordError(str(exc)) from exc
        self.arena_end = arena_end
        from .nfl2k5_save_rost import Layout
        descriptor = arena.capacity_descriptor(b, Layout(self.version, None, base, root, arena_end))
        self.original_primary_count = self.u32(ob + POOL_FIELDS["primary"][0]) - (descriptor[0] if descriptor else 0)

        try:
            self.stadiums = storage.read_stadiums(b, root=root, end=arena_end)
        except storage.RosterStorageError as exc:
            raise RosterRecordError(str(exc)) from exc
        # teams
        self.teams: list[TeamRecord] = []
        team_count = self.u32(ob + TEAM_COUNT_FIELD)
        team_table = self.rel(ob + TEAM_TABLE_FIELD)
        _require(team_table is not None and 0 < team_count <= 128, "the team table is missing or implausible")
        assert team_table is not None
        self.team_table = team_table
        for index in range(team_count):
            offset = team_table + index * TEAM_SIZE
            count = b[offset + TEAM_PLAYER_COUNT]
            slots: list[int] = []
            for slot in range(min(count, TEAM_SLOTS)):
                target = self.rel(offset + slot * 4)
                if target is None or target not in self.by_offset:
                    break
                slots.append(target)
                self.by_offset[target].teams.append(index)
            coach = self.rel(offset + TEAM_COACH)
            try:
                stadium = storage.team_stadium(b, offset, self.stadiums)
            except storage.RosterStorageError as exc:
                raise RosterRecordError(f"team {index}: {exc}") from exc
            team = TeamRecord(index=index, offset=offset,
                              nickname=self._string_at(offset + TEAM_NICKNAME),
                              abbreviation=self._string_at(offset + TEAM_ABBREVIATION),
                              city=self._string_at(offset + TEAM_CITY),
                              player_count=count, slots=slots, original_slots=tuple(slots),
                              coach_offset=coach,
                              stadium_index=stadium.index if stadium else None,
                              kind=self.u32(offset + 0x128),
                              asset_id=struct.unpack_from('<H', b, offset + 0x118)[0],
                              scheme=struct.unpack_from("<H", b, offset + TEAM_SCHEME_WORD)[0],
                              clean_parse=(count == len(slots) and count <= TEAM_SLOTS))
            self.teams.append(team)
        # free agents
        self.free_agents: list[int] = []
        fa_count = self.u32(ob + FREE_AGENT_COUNT_FIELD)
        fa_list = self.rel(ob + FREE_AGENT_LIST_FIELD)
        if fa_list is not None and 0 <= fa_count <= 4000:
            for index in range(fa_count):
                target = self.rel(fa_list + index * 4)
                if target is None or target not in self.by_offset:
                    break
                self.free_agents.append(target)
        self.free_agent_list = fa_list
        self.free_agent_count_field = fa_count
        self.original_free_agents: tuple[int, ...] = tuple(self.free_agents)
        self.free_agent_capacity = self._measure_free_agent_capacity()
        # Reserve ownership is separate from active pointers and keyed by stable identity.
        from . import nfl2k5_practice_squad as ps
        self.reserve_owner: dict[tuple[str, int], int] = {}
        self.reserves: dict[int, tuple[int, ...]] = {}
        for team in self.teams:
            raw = bytes(b[team.offset:team.offset + TEAM_SIZE])
            metadata = (raw[ps.VERSION_OFFSET], raw[ps.COUNT], raw[ps.MARKER_OFFSET])
            # Legacy corrupt active lists remain available to the existing repair UI.
            # Any reserve metadata must pass the strict storage decoder.
            try:
                ids = ps.reserve_list(raw, team_offset=team.offset,
                                      player_pool_offset=self.primary_table, overflow=self.overflow,
                                      team_index=team.index) if metadata != (0, 0, 0) else ()
                for index in ids:
                    key = ("primary", index)
                    _require(key not in self.reserve_owner, "duplicate reserve owner")
                    target = self.primary_table + index * PLAYER_SIZE
                    _require(target in self.by_offset and self.by_offset[target].pool == "primary",
                             "reserve index outside primary pool")
                    _require(not any(self.teams[t].is_club for t in self.by_offset[target].teams)
                             and target not in self.free_agents, "reserve has another owner")
                    self.reserve_owner[key] = team.index
                self.reserves[team.index] = ids
            except ps.PracticeSquadError as exc:
                raise RosterRecordError(f"{team.display}: {exc}") from exc
        # names, colleges and groups
        name_offsets: list[int] = []
        self.name_refs: dict[int, int] = {}
        for player in self.players:
            for key in ("first_name_pointer", "last_name_pointer"):
                if player.record.values[key]:
                    target = self._pointer_target(player.offset, key)
                    name_offsets.append(target)
                    self.name_refs[target] = self.name_refs.get(target, 0) + 1
        self.names = StringPool(self.body, name_offsets, "player name")
        if self.names.free:
            self._protect_split_name_pool()
        self.college_pool = StringPool(self.body, college_strings, "college") if college_strings else None
        free_agent_set = set(self.free_agents)
        for player in self.players:
            player.first = self._player_string(player, "first_name_pointer")
            player.last = self._player_string(player, "last_name_pointer")
            record_offset = self._pointer_target(player.offset, "college_pointer") if player.record.values["college_pointer"] else None
            player.college_index = self.college_record_index.get(record_offset) if record_offset is not None else None
            player.college = self.colleges[player.college_index] if player.college_index is not None else ""
            self._reclassify(player, free_agent_set)
        if self.reserve_owner:
            try:
                ps.validate_save(bytes(b))
            except ValueError as exc:
                raise RosterRecordError(str(exc)) from exc

    def _reclassify(self, player: Player, free_agent_set: set[int] | None = None) -> str:
        """team / free_agent / draft_class / pool from the lists and the +0x08 flags.

        The disc ships its prospects with +0x08 = 0; a save carries the runtime's own mark instead
        (bit 4, written by the class generator), so both read as the draft class."""

        members = free_agent_set if free_agent_set is not None else set(self.free_agents)
        kind = player.record.values["player_type"]
        if (player.pool, player.index) in self.reserve_owner:
            player.group = "reserve"
        elif player.offset in members and self.club_of(player) is None:
            player.group = "free_agent"
        elif player.teams:
            player.group = "team"
        elif player.pool == "primary" and (kind == 0 or kind & FLAG_PROSPECT):
            if player.first or player.last:
                player.group = "draft_class"
            else:
                player.group = "draft_slot" if player.index < self.original_primary_count else "draft_capacity"
        else:
            player.group = "pool"
        return player.group

    def _table_starts(self) -> list[int]:
        """Where every object-level table begins (the pointer fields of the roster object)."""

        starts = []
        for field in (0x04, 0x0C, 0x1C, 0x24, 0x2C, 0x34, 0x3C, 0x44, 0x4C, 0x54, 0x5C):
            try:
                target = self.rel(self.obj_base + OBJ_OFF + field)
            except struct.error:
                continue
            if target is not None and 0 < target < len(self.body):
                starts.append(target)
        return starts

    def _measure_free_agent_capacity(self) -> int:
        """Pointer slots the free-agent list can hold: the game's own 2,500 cap (``FREE_AGENT_LIST_CAP``),
        bounded by the room to the next table so a foreign layout can never be overrun.  2,500 on the
        disc and in every real save examined; the bytes past the count are junk the game never reads."""

        if self.free_agent_list is None:
            return 0
        later = [start for start in self._table_starts() if start > self.free_agent_list]
        limit = min(later) if later else len(self.body)
        room = max(0, (limit - self.free_agent_list) // 4)
        return max(len(self.free_agents), min(FREE_AGENT_LIST_CAP, room))

    def _string_at(self, field_offset: int) -> str:
        target = self.rel(field_offset)
        return "" if target is None else read_utf16z(self.body, target)[0]

    def _pointer_target(self, record_offset: int, key: str) -> int:
        f = FIELD_BY_NAME[key]
        field_offset = record_offset + f.offset
        value = _signed(int.from_bytes(self.body[field_offset: field_offset + 4], "little"))
        return field_offset + value - 1

    def _player_string(self, player: Player, key: str) -> str:
        if not player.record.values[key]:
            return ""
        return self.names.text_at(self._pointer_target(player.offset, key))

    # ------------------------------------------------------------------ queries
    def by_pool(self, pool: str) -> list[Player]:
        return [p for p in self.players if p.pool == pool]

    def team_players(self, index: int) -> list[Player]:
        return [self.by_offset[offset] for offset in self.teams[index].slots]

    def group_players(self, group: str) -> list[Player]:
        return [p for p in self.players if p.group == group]

    def summary(self) -> dict[str, Any]:
        return {"players": len(self.players), "primary": len(self.by_pool("primary")),
                "secondary": len(self.by_pool("secondary")), "teams": len(self.teams),
                "colleges": len(self.colleges), "free_agents": len(self.free_agents),
                "draft_class": len(self.group_players("draft_class")),
                "draft_slots": len(self.group_players("draft_slot")),
                "draft_capacity": len(self.group_players("draft_capacity")),
                "names": self.names.summary(), "source": self.source,
                "scheme": self.scheme, "base": f"0x{self.base:x}"}

    def depth_chart(self, team_index: int) -> dict[int, list[Player]]:
        """The team's players grouped by position CODE, in the game's own rank order.

        The depth chart is per code, not per label: under one pool the edge rushers (16) and the
        interior (15) are separate chains even though retail called both "DL", and the retired
        OLB code shares the LB chain because the game's kind mapping already sends it there.
        """

        chart: dict[int, list[Player]] = {}
        for player in self.team_players(team_index):
            chart.setdefault(player.record.values["position"], []).append(player)
        for group in chart.values():
            group.sort(key=lambda p: (p.record.values["depth_rank"], p.record.values["depth_side"],
                                      p.index))
        return chart

    def depth_slot(self, team_index: int, player: Player) -> tuple[int, int]:
        """``(nth, of)`` for this player inside his own position code on this team, 1-based."""

        group = self.depth_chart(team_index).get(player.record.values["position"], [])
        for index, candidate in enumerate(group):
            if candidate is player:
                return index + 1, len(group)
        return 0, len(group)

    def set_position(self, player: Player, code: int | str) -> int:
        """Set a position through the loaded scheme, refusing a code the scheme retired."""

        value = position_code(code, self.scheme)
        check_position_code(value, self.scheme)
        player.record.set("position", value)
        return value

    def change_position(self, player: Player, code: int | str) -> dict[str, Any]:
        """A position change on the Rosters page (b780 sub1, Q63): set the position, and on a club also unlock the
        player and put him at the bottom of his new position's chain, the way sign and transfer do. Keeping his old
        rank, side and locks would seat him on a row another locked starter owns at the new position, and the roster
        could then not be saved or built ("conflicting depth locks"). Returns the old values for undo."""

        before = {key: player.record.values[key] for key in ("position", "depth_rank", "depth_side", "unknown_52")}
        value = self.set_position(player, code)
        club = self.club_of(player)
        if value != before["position"] and club is not None:
            self._rerank(player, club)
        return before

    def restore_position(self, player: Player, values: Mapping[str, int]) -> None:
        """Undo of ``change_position``: the position, depth rows and lock bits exactly as they were."""

        for key in ("position", "depth_rank", "depth_side", "unknown_52"):
            player.record.values[key] = int(values[key])

    def paste_player(self, target: Player, source: PlayerRecord, *, mode: str = "all",
                     abilities: bool = False, identity: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Finn's Paste onto ``target`` without carrying another player's slot (b81 R7).

        ``copy_player`` keeps the target's depth rank/side, lock bits, injury (id, weeks, status) and IR
        state, player kind, pool kind and star tag.  A pasted position is checked against the loaded scheme
        first (a retired code refuses the whole paste, nothing changes) and then set the way a position edit
        sets it: on a club the player goes to the bottom of his new position's chain, unlocked.

        ``mode="exact"`` is Finn's Paste Player-Exact Copy, tailored: everything ``all`` copies, plus first and
        last name, college (by name), play-by-play id and photo id.  ``identity`` carries the copied player's
        ``{"first", "last", "college"}``.  The names go through ``set_name``, which points a shared name string
        elsewhere instead of renaming every player who shares it (Finn's text edit renames them all).  Finn also
        points both players at ONE career-history stream, which would make them share every future stat; the
        Studio keeps the target's own history link.  A bad name or an unknown position refuses the whole paste.

        Returns ``{"count", "before", "position_changed", "identity_before", "identity"}``; ``before`` is the
        record to restore for undo and ``identity_before`` is ``{"first", "last", "college_index"}``."""

        _require(self.by_offset.get(target.offset) is target, "player belongs to another document")
        new_position = None
        if mode in ("all", "exact") and source.values["position"] != target.record.values["position"]:
            new_position = int(source.values["position"])
            check_position_code(new_position, self.scheme)
        wanted: dict[str, Any] = {}
        if mode == "exact":
            _require(identity is not None, "Paste exact copy needs the copied player's names and college")
            wanted["first"] = validate_name(identity["first"])
            wanted["last"] = validate_name(identity["last"])
            college = str(identity.get("college") or "")
            wanted["college_index"] = self.colleges.index(college) if college and college in self.colleges else None
            wanted["college_missing"] = bool(college) and wanted["college_index"] is None
        before = target.record.copy()
        identity_before = {"first": target.first, "last": target.last, "college_index": target.college_index}
        count = 0
        identity_result: dict[str, Any] = {}
        if mode == "exact":
            changed_first = target.first != wanted["first"]
            changed_last = target.last != wanted["last"]
            try:
                if changed_first:
                    self.set_name(target, "first", wanted["first"])
                if changed_last:
                    self.set_name(target, "last", wanted["last"])
            except RosterRecordError:
                if changed_first and target.first != identity_before["first"]:
                    self.set_name(target, "first", identity_before["first"])
                raise
            count += int(changed_first) + int(changed_last)
            if wanted["college_index"] is not None and wanted["college_index"] != target.college_index:
                self.set_college(target, wanted["college_index"])
                count += 1
            identity_result = {"first": changed_first, "last": changed_last,
                               "college_missing": wanted["college_missing"],
                               "college": wanted["college_index"] is not None
                               and wanted["college_index"] != identity_before["college_index"]}
        count += copy_player(source, target.record, mode=mode, abilities=abilities)
        if new_position is not None:
            target.record.values["position"] = before.values["position"]
            self.change_position(target, new_position)
        return {"count": count, "before": before, "position_changed": new_position is not None,
                "identity_before": identity_before, "identity": identity_result}

    def restore_pasted_player(self, target: Player, values: Mapping[str, int],
                              identity: Mapping[str, Any] | None = None) -> None:
        """Undo or redo of ``paste_player``: the record values put back, except the name and college pointers,
        which live in the shared string pool and are re-pointed through ``set_name`` and ``set_college`` instead
        (a stale pointer value would no longer match the body).  ``identity`` is ``{"first", "last",
        "college_index"}`` for an exact paste, or None."""

        _require(self.by_offset.get(target.offset) is target, "player belongs to another document")
        skip = {"college_pointer", "first_name_pointer", "last_name_pointer"}
        target.record.values.update({key: value for key, value in values.items() if key not in skip})
        if identity is not None:
            for which in ("first", "last"):
                if getattr(target, which) != identity[which]:
                    self.set_name(target, which, identity[which])
            index = identity.get("college_index")
            if index is not None and index != target.college_index:
                self.set_college(target, index)

    # ------------------------------------------------------------------ edits
    def _protect_split_name_pool(self) -> None:
        """A relocated roster can place other live objects inside the outer range of player names."""
        from bisect import bisect_left
        from . import nfl2k5_roster_arena as arena, nfl2k5_save_rost as codec

        try:
            parsed = codec.decode(self.original, preamble=self.base)
            pointers = sorted(target for f in arena.pointer_fields(parsed) if (target := parsed.rel(f)) is not None)
        except ValueError:
            # An unfamiliar layout can still reuse the referenced names and their own allocations.
            self.names.free.clear()
            return
        tables = [(t.offset, t.offset + t.count * t.stride) for t in parsed.tables.values()
                  if t.offset is not None and t.count]
        for start, size in tuple(self.names.free.items()):
            end = start + size
            step = bisect_left(pointers, start)
            if ((step < len(pointers) and pointers[step] < end)
                    or any(left < end and start < right for left, right in tables)):
                del self.names.free[start]

    def set_name(self, player: Player, which: str, text: str) -> dict[str, Any]:
        """Set a player's first or last name through the shared pool.  ``which`` is first|last."""

        _require(which in ("first", "last"), "which must be 'first' or 'last'")
        key = "first_name_pointer" if which == "first" else "last_name_pointer"
        text = validate_name(text)
        current = self._pointer_target(player.offset, key) if player.record.values[key] else None
        if current is not None and self.names.text_at(current) == text:
            return {"changed": False, "offset": current, "mode": "unchanged"}
        users = self.name_refs.get(current, 0) if current is not None else 0
        before_free = self.names.free_bytes
        offset = self.names.place(text, current=current, sole_user=users <= 1)
        field_offset = player.offset + FIELD_BY_NAME[key].offset
        self.set_rel(field_offset, offset)
        player.record.values[key] = int.from_bytes(self.body[field_offset: field_offset + 4], "little")
        if current is not None:
            remaining = self.name_refs.get(current, 1) - 1
            if remaining <= 0:
                self.name_refs.pop(current, None)
            else:
                self.name_refs[current] = remaining
        self.name_refs[offset] = self.name_refs.get(offset, 0) + 1
        if current is not None and current != offset and self.name_refs.get(current, 0) == 0:
            self.names.release_if_unused(current)
        setattr(player, which, text)
        self._reclassify(player)
        mode = "shared" if self.name_refs[offset] > 1 else ("in place" if offset == current else "moved")
        return {"changed": True, "offset": offset, "mode": mode,
                "free_bytes_before": before_free, "free_bytes_after": self.names.free_bytes}

    def set_college(self, player: Player, index: int) -> None:
        _require(0 <= index < len(self.college_offsets), f"college index {index} is outside 0..{len(self.college_offsets) - 1}")
        offset = player.offset + FIELD_BY_NAME["college_pointer"].offset
        self.set_rel(offset, self.college_offsets[index])
        player.record.values["college_pointer"] = int.from_bytes(self.body[offset: offset + 4], "little")
        player.college_index = index
        player.college = self.colleges[index]

    # ------------------------------------------------------------------ depth chart (b81 R4)
    def depth_order(self, team_index: int, code: int, field: str = "depth_rank") -> list[Player]:
        """One position's order on a club as the game's chart reads it: by the stored row, then pointer order."""

        _require(field in DEPTH_FIELDS, f"{field!r} is not a depth order")
        team = self.teams[team_index]
        players = [(slot, self.by_offset[offset]) for slot, offset in enumerate(team.slots)
                   if self.by_offset[offset].record.values["position"] == int(code)]
        players.sort(key=lambda item: (item[1].record.values[field], item[0]))
        return [player for _slot, player in players]

    def _depth_snapshot(self, team_index: int, code: int) -> dict[int, tuple[int, int, int]]:
        return {p.offset: (p.record.values["depth_rank"], p.record.values["depth_side"], p.record.values["unknown_52"])
                for p in self.depth_order(team_index, code)}

    def roster_state_ranges(self) -> list[tuple[int, int]]:
        """b81 item 6: the body ranges that hold roster STATE (player records, every team's pointer list and count, the
        free-agent list and its count). An edit whose bytes miss all of these cannot change what this document parsed,
        so it can be written straight into ``body`` without re-reading the whole roster."""

        ranges = [(p.offset, p.offset + PLAYER_SIZE) for p in self.players]
        for team in self.teams:
            ranges.append((team.offset, team.offset + TEAM_SLOTS * 4))
            ranges.append((team.offset + TEAM_PLAYER_COUNT, team.offset + TEAM_PLAYER_COUNT + 1))
        if self.free_agent_list is not None:
            ranges.append((self.free_agent_list, self.free_agent_list + 4 * max(self.free_agent_capacity, 1)))
            count_field = self.obj_base + OBJ_OFF + 0x38
            ranges.append((count_field, count_field + 4))
        return ranges

    def restore_depth(self, snapshot: Mapping[int, Sequence[int]]) -> None:
        """Undo of ``place_in_depth`` / ``settle_depth``: rows and lock bits exactly as they were."""

        for offset, (rank, side, flags) in snapshot.items():
            values = self.by_offset[offset].record.values
            values["depth_rank"], values["depth_side"], values["unknown_52"] = int(rank), int(side), int(flags)

    def settle_depth(self, team_index: int, code: int, field: str, pinned: Mapping[int, int],
                     *, lock: bool = True, displaced: Player | None = None) -> dict[str, Any]:
        """Seat one position order on a club: each ``pinned`` player (record offset -> row) at his row (in row order; a
        taken row goes to the
        next free one), everyone else in his current order in the rows left, rows unique and gap-free from 0 (the
        eighth and later players share row 7, the game's overflow row). Players whose row changed get that order's
        lock bit, as the game's own chart swap does, so the patched weekly pass keeps the new order (it still frees a
        CPU club's lock when an unlocked player is 3 or more overall points better).

        On a paired position one player must not start in both slots (LT and RT). If the new top of this order is also
        the top of the other order, he and ``displaced`` (who started here before; by default the old top of this
        order) exchange their rows in the other order: the two starters swap sides. Returns ``{"before", "changed"}``
        with ``before`` for ``restore_depth``."""

        _require(field in DEPTH_FIELDS, f"{field!r} is not a depth order")
        code = int(code)
        _require(field == "depth_rank" or code in PAIRED_DEPTH_CODES,
                 f"{position_name(code, self.scheme)} has one depth order (the side order is for paired positions)")
        order = self.depth_order(team_index, code, field)
        position_of = {p.offset: i for i, p in enumerate(order)}
        _require(all(offset in position_of for offset in pinned), "a pinned player is not on this club at this position")
        before = self._depth_snapshot(team_index, code)
        old_top = order[0] if order else None
        seats: list[Player | None] = [None] * len(order)
        for offset, row in sorted(pinned.items(), key=lambda item: (int(item[1]), position_of[item[0]])):
            wanted = max(0, min(int(row), len(order) - 1))
            free = [i for i, seat in enumerate(seats) if seat is None]
            seats[min((i for i in free if i >= wanted), default=max(free))] = order[position_of[offset]]
        rest = iter(p for p in order if p.offset not in pinned)
        seats = [player if player is not None else next(rest) for player in seats]
        reordered = {p.offset for row, p in enumerate(seats) if position_of[p.offset] != row}
        for row, player in enumerate(seats):
            player.record.values[field] = min(row, DEPTH_ROW_CAP)
        locked = {offset: {field} for offset in reordered}
        other = "depth_side" if field == "depth_rank" else "depth_rank"
        if code in PAIRED_DEPTH_CODES and len(seats) > 1:
            # the other order stays as it was, made unique and gap-free (housekeeping, no new lock) ...
            for row, player in enumerate(self.depth_order(team_index, code, other)):
                player.record.values[other] = min(row, DEPTH_ROW_CAP)
            # ... unless the new top here also tops it: then the two starters swap sides
            top = seats[0]
            previous = displaced if displaced is not None else old_top
            if (top.record.values[other] == 0 and previous is not None and previous is not top
                    and previous.offset in position_of):
                a, b = top.record.values, previous.record.values
                a[other], b[other] = b[other], a[other]
                for offset in (top.offset, previous.offset):
                    locked.setdefault(offset, set()).add(other)
        changed = [p for p in seats if (p.record.values["depth_rank"], p.record.values["depth_side"])
                   != before[p.offset][:2]]
        if lock:
            for player in seats:
                for name in locked.get(player.offset, ()):
                    player.record.values["unknown_52"] |= DEPTH_LOCK_BITS[name]
        return {"before": before, "changed": changed}

    def place_in_depth(self, player: Player, row: int, field: str = "depth_rank") -> dict[str, Any]:
        """Put ``player`` at ``row`` (0 = starter) of his position's order on his club: what the Rosters arrows and the
        CSV's depth columns do. Refused for a player who is not on a club's active list. See ``settle_depth``."""

        _require(self.by_offset.get(player.offset) is player, "player belongs to another document")
        _require((player.pool, player.index) not in self.reserve_owner,
                 "a reserve has no depth chart row; promote him first")
        team_index = self.club_of(player)
        _require(team_index is not None and player.offset in self.teams[team_index].slots,
                 f"{player.display} is not on a club's active list, so he has no depth chart row")
        assert team_index is not None
        code = player.record.values["position"]
        order = self.depth_order(team_index, code, field)
        target = max(0, min(int(row), len(order) - 1))
        displaced = order[target] if order[target] is not player else None
        return self.settle_depth(team_index, code, field, {player.offset: target}, displaced=displaced)

    def move_in_depth(self, team_index: int, slot: int, delta: int) -> bool:
        """Move one player up or down his team's POINTER list. The game's depth chart and starters do not follow this
        order (they follow the stored depth rank, see ``place_in_depth``); it decides only what the six specialist bytes
        index, which is why they move with their players here (b780 hunt5). The Rosters arrows use ``place_in_depth``."""

        team = self.teams[team_index]
        target = slot + delta
        if not (0 <= slot < len(team.slots) and 0 <= target < len(team.slots)):
            return False
        team.slots[slot], team.slots[target] = team.slots[target], team.slots[slot]
        self._set_specialists(team, specialists_after_exchange(self._specialists(team), slot, target))
        return True

    # ------------------------------------------------------------------ special teams (b81 R3)
    # Codex's native witness (finn-facts FACTS.md): the six bytes at team +0x194..+0x199 are signed indexes into the
    # club's pointer list (0xFF = nobody): holder, KR1, KR2, stored kicker, stored long snapper, PR. KR1, KR2 and PR
    # pick the screen rows and the formation's returners. The holder byte selects the holder.
    # The stored kicker and long snapper bytes do not decide who plays:
    # K #1 kicks, P #1 punts and the center at C #2 snaps on punts and kicks (rank order). On SOFTDRINK the weekly pass
    # puts a returner back on the player who holds that returner's lock claim (+0x52), so the claim moves with him.
    RETURNER_ROLES = ("kr1", "kr2", "pr")
    RETURNER_CODES = (3, 4, 5, 6, 7, 8)              # WR, CB, FS, SS, HB, FB: the lock owners the patch accepts

    def special_teams(self, team_index: int) -> dict[str, Any]:
        """The club's special teams as the game picks them: the role bytes (as players) and the depth-chart roles."""

        team = self.teams[team_index]
        def at(value: int) -> Player | None:
            return self.by_offset[team.slots[value]] if value < 0x80 and value < len(team.slots) else None
        stored = dict(zip(SPECIAL_TEAM_OFFSETS, self._specialists(team)))
        kickers, punters, centers = (self.depth_order(team_index, code) for code in (1, 2, 12))
        return {"holder": at(stored["h"]), "kr1": at(stored["kr1"]), "kr2": at(stored["kr2"]), "pr": at(stored["pr"]),
                "kicker": kickers[0] if kickers else None, "punter": punters[0] if punters else None,
                "long_snapper": centers[1] if len(centers) > 1 else None,
                "stored_kicker": at(stored["k"]), "stored_long_snapper": at(stored["ls"]), "bytes": stored}

    def special_teams_snapshot(self, team_index: int) -> dict[str, Any]:
        team = self.teams[team_index]
        return {"team": team_index, "bytes": self._specialists(team),
                "players": {p.offset: (p.record.values["depth_rank"], p.record.values["depth_side"],
                                       p.record.values["unknown_52"]) for p in self.team_players(team_index)}}

    def restore_special_teams(self, snapshot: Mapping[str, Any]) -> None:
        self._set_specialists(self.teams[int(snapshot["team"])], snapshot["bytes"])
        self.restore_depth(snapshot["players"])

    def _role_slot(self, team: TeamRecord, player: Player | None) -> int:
        if player is None:
            return 0xFF
        _require(player.offset in team.slots, f"{player.display} is not on {team.display}'s active list")
        return team.slots.index(player.offset)

    def set_special_role(self, team_index: int, role: str, player: Player | None) -> None:
        """Holder, KR1, KR2 or PR (``None`` = nobody): the team byte, and for a returner his lock claim, which leaves
        whoever held it so the patched weekly pass keeps the choice. Kicker, punter and long snapper go through
        ``set_depth_role``: the game picks them by depth rank."""

        _require(role in ("holder",) + self.RETURNER_ROLES, f"{role!r} is not a team byte role; use set_depth_role")
        team = self._team_for_membership(team_index)
        _require(team.is_club, "special teams belong to a club")
        _require(player is None or self.by_offset.get(player.offset) is player, "player belongs to another document")
        if role in self.RETURNER_ROLES and player is not None:
            _require(player.record.values["position"] in self.RETURNER_CODES,
                     f"{player.display} is a {player.record.position_name}: returners are WR, CB, FS, SS, HB or FB "
                     "(the positions the returner lock accepts)")
        slot = self._role_slot(team, player)
        values = self._specialists(team)
        values[list(SPECIAL_TEAM_OFFSETS).index("h" if role == "holder" else role)] = slot
        self._set_specialists(team, values)
        if role in self.RETURNER_ROLES:
            if player is None:
                for peer in self.team_players(team_index):
                    peer.record.set_depth_lock(role, False)
            else:
                self.set_depth_lock(player, role, True, team_index=team_index)

    def set_depth_role(self, team_index: int, role: str, player: Player) -> dict[str, Any]:
        """The kicker (K #1), punter (P #1) or long snapper (the center at C #2, who snaps on punts and kicks): a depth
        chart change (``place_in_depth``), and the stored kicker / long snapper byte follows him (the game does not use
        it to pick who plays; the weekly pass refills the snapper byte for a computer-run club)."""

        rows = {"kicker": (1, 0, "k"), "punter": (2, 0, None), "long_snapper": (12, 1, "ls")}
        _require(role in rows, f"{role!r} is not a depth chart role")
        code, row, byte = rows[role]
        team = self._team_for_membership(team_index)
        _require(player.record.values["position"] == code,
                 f"{player.display} is a {player.record.position_name}; make him "
                 f"{position_name(code, self.scheme)} first (the game picks this role by {position_name(code, self.scheme)} "
                 "depth)")
        if role == "long_snapper":
            _require(len(self.depth_order(team_index, code)) >= 2,
                     "the snap on punts and kicks comes from the second center by depth; this club has one center")
        result = self.place_in_depth(player, row)
        if byte is not None:
            values = self._specialists(team)
            values[list(SPECIAL_TEAM_OFFSETS).index(byte)] = self._role_slot(team, player)
            self._set_specialists(team, values)
        return result

    # ------------------------------------------------------------------ b81 R9: Clear Stats
    # Finn's Clear Stats writes 0 to the player's +0x2C history link. Codex's native witness (finn-facts
    # TEAM_AND_HISTORY.md, history_clear_native.py) showed that crashes the game: the average reader 0x14EEC0 divides
    # by the number of matching rows at 0x14EEF2, and the passing/receiving/rushing comparators (fields 8, 13, 2) reach it
    # with zero rows. The safe clear points the player at a NEW six-word private stream (zero-valued fields 13, 8 and 2,
    # postseason then regular season, in his current season slot), written at the end of the used pool exactly as the
    # game's writer 0x14F220 leaves it, and counts the six words at root+0x40. The old stream is left as it was, so any
    # other player sharing it keeps it, and every other byte of the save is unchanged.
    def history_pool(self) -> dict[str, int]:
        """The career-stat pool: where it starts, the words used, the native capacity (0x14E7E0: 50,000 with 35 or more
        team records, else 20,000) and the free words, after checking its unused room touches no other table."""

        from .nfl2k5_save_rost import TABLES
        root = self.obj_base + OBJ_OFF
        used = self.u32(root + 0x40)
        pool = self.rel(root + 0x44)
        _require(pool is not None, "this roster has no career-stat pool")
        assert pool is not None
        capacity = HISTORY_CAPACITY_LARGE if self.u32(root + 0x18) >= 35 else HISTORY_CAPACITY_SMALL
        end = pool + 4 * capacity
        _require(used <= capacity and end <= self.arena_end,
                 f"the career-stat pool ({used:,} of {capacity:,} words) does not fit this roster block")
        for name, count_field, pointer_field, stride, _maximum in TABLES:
            count, start = self.u32(root + count_field), self.rel(root + pointer_field)
            if count and start is not None:
                _require(start + count * stride <= pool or start >= end,
                         f"the {name} table sits inside the career-stat pool's room")
        return {"offset": pool, "used": used, "capacity": capacity, "free": capacity - used}

    def _history_link(self, player: Player) -> int:
        return player.offset + FIELD_BY_NAME["history_pointer"].offset

    def history_words(self, player: Player, pool: Mapping[str, int] | None = None) -> tuple[int, ...]:
        """The player's history stream as this document holds it now (empty when he has none)."""

        value = player.record.values["history_pointer"]
        if not value:
            return ()
        pool = pool or self.history_pool()
        start = self._history_link(player) + _signed(value) - 1
        used_end = pool["offset"] + 4 * pool["used"]
        _require(pool["offset"] <= start < used_end and (start - pool["offset"]) % 4 == 0,
                 f"{player.display}: the history link points outside the used pool")
        words = []
        for at in range(start, used_end, 4):
            words.append(self.u32(at))
            if words[-1] & HISTORY_END_BIT:
                break
        _require(bool(words) and bool(words[-1] & HISTORY_END_BIT), f"{player.display}: unterminated history stream")
        return tuple(words)

    def history_is_clear(self, player: Player, pool: Mapping[str, int] | None = None) -> bool:
        """True when the player already reads the neutral stream for his current season slot."""

        value = player.record.values["history_pointer"]
        if not value:
            return False
        pool = pool or self.history_pool()
        start = self._history_link(player) + _signed(value) - 1
        relative = start - pool["offset"]
        # Only an exact neutral stream can be skipped. Clearing a damaged link installs a new
        # stream at the verified pool tail and never follows or changes its former target.
        if relative < 0 or relative % 4 or relative + 4 * HISTORY_CLEAR_WORDS > 4 * pool["used"]:
            return False
        return struct.unpack_from("<6I", self.body, start) == neutral_history(player.record.values["years_pro"])

    def history_state(self, offsets: Sequence[int], words: int) -> dict[str, Any]:
        """What ``clear_history`` changes, for undo: the used count, the next ``words`` pool words and the players'
        links."""

        pool = self.history_pool()
        start = pool["offset"] + 4 * pool["used"]
        return {"used": pool["used"], "start": start, "tail": bytes(self.body[start:start + 4 * words]),
                "links": {offset: self.by_offset[offset].record.values["history_pointer"] for offset in offsets}}

    def restore_history(self, state: Mapping[str, Any]) -> None:
        struct.pack_into("<I", self.body, self.obj_base + OBJ_OFF + 0x40, int(state["used"]))
        start, tail = int(state["start"]), bytes(state["tail"])
        self.body[start:start + len(tail)] = tail
        for offset, value in state["links"].items():
            self.by_offset[int(offset)].record.values["history_pointer"] = int(value)

    def clear_history(self, players: Sequence[Player]) -> dict[str, Any]:
        """Clear each player's season and career stats, the clubs on his history card and his own honor credits the safe
        way (see above). Refuses, changing nothing, when the pool has fewer free words than six per player; a player who
        already reads a neutral stream is left alone. Returns the before/after states for undo."""

        pool = self.history_pool()
        todo: list[Player] = []
        already: list[Player] = []
        for player in players:
            if player in todo or player in already:
                continue
            (already if self.history_is_clear(player, pool) else todo).append(player)
        need = HISTORY_CLEAR_WORDS * len(todo)
        if need > pool["free"]:
            raise RosterRecordError(
                f"the career-stat pool has {pool['free']:,} free words of {pool['capacity']:,} and clearing "
                f"{len(todo)} player{'' if len(todo) == 1 else 's'} needs {need:,} ({HISTORY_CLEAR_WORDS} each). Nothing "
                "was changed. The game makes room by folding old seasons as it plays; a fuller clear needs a separate "
                "proof first")
        offsets = [p.offset for p in todo]
        before = self.history_state(offsets, need)
        at = before["start"]
        for player in todo:
            for index, word in enumerate(neutral_history(player.record.values["years_pro"])):
                struct.pack_into("<I", self.body, at + 4 * index, word)
            player.record.values["history_pointer"] = (at - self._history_link(player) + 1) & 0xFFFFFFFF
            at += 4 * HISTORY_CLEAR_WORDS
        struct.pack_into("<I", self.body, self.obj_base + OBJ_OFF + 0x40, pool["used"] + need)
        after = {"used": pool["used"] + need, "start": before["start"],
                 "tail": bytes(self.body[before["start"]:at]),
                 "links": {p.offset: p.record.values["history_pointer"] for p in todo}}
        return {"cleared": todo, "already": already, "words": need, "used_before": pool["used"],
                "used_after": pool["used"] + need, "capacity": pool["capacity"], "before": before, "after": after}

    def _specialists(self, team: TeamRecord) -> list[int]:
        """The team's six specialist slot bytes (holder, KR1, KR2, K, LS, PR) as this document holds them now."""

        return [self.body[team.offset + offset] for offset in SPECIAL_TEAM_OFFSETS.values()]

    def _set_specialists(self, team: TeamRecord, values: Sequence[int]) -> None:
        for offset, value in zip(SPECIAL_TEAM_OFFSETS.values(), values):
            self.body[team.offset + offset] = value

    def specialist_snapshot(self) -> dict[int, tuple[list[int], list[int]]]:
        """Every team's list and its six specialist bytes, for ``keep_specialists_on_players``."""

        return {team.index: (list(team.slots), self._specialists(team)) for team in self.teams}

    def keep_specialists_on_players(self, before: Mapping[int, tuple[Sequence[int], Sequence[int]]]) -> None:
        """After lists were rebuilt wholesale: each role ends on the player who held it in ``before`` (0xFF if he
        left that list, the game's removal rule 0xC3A90); a byte that named nobody on the list stays as it was."""

        for team in self.teams:
            slots_before, values = before[team.index]
            kept = [_kept_specialist_slot(v, slots_before, team.slots) for v in values]
            self._set_specialists(team, [v if k is None else k for v, k in zip(values, kept)])

    def set_depth_lock(self, player: Player, role: str, enabled: bool = True,
                       *, team_index: int | None = None) -> None:
        """Lock the current chain row or claim a returner role on this team.

        Conflicting chain locks refuse before mutation. Returner selection
        transfers that role's bit from its previous owner. The next patched
        in-game compaction resolves the returner bit to a roster-slot index.
        The Rosters arrows (``place_in_depth``) change the stored rank or side
        row and set these bits for the players they move.
        """
        from .nfl2k5_depth_locks import lock_bit
        lock_bit(role)
        _require(isinstance(enabled, bool), "enabled must be a boolean")
        _require(self.by_offset.get(player.offset) is player, "player belongs to another document")
        if not enabled:
            player.record.set_depth_lock(role, False)
            return
        if team_index is None:
            team_index = self.club_of(player)
        _require(team_index is not None, "select a rostered player and team before locking")
        assert team_index is not None
        team = self._team_for_membership(team_index)
        _require(player.offset in team.slots, "player is not on the selected team")
        peers = self.team_players(team_index)
        if role in ("rank", "side"):
            field = "depth_" + role
            row = player.record.values[field]
            conflicts = [p for p in peers if p is not player and row < 7
                         and p.record.position_code == player.record.position_code
                         and p.record.values[field] == row and p.record.depth_locks[role]]
            _require(not conflicts, f"{role} row {row} already has a locked player")
        else:
            _require(player.record.position_code in (3, 4, 5, 6, 7, 8),
                     "returner locks require WR, CB, FS, SS, HB or FB")
            for peer in peers:
                if peer is not player:
                    peer.record.set_depth_lock(role, False)
        player.record.set_depth_lock(role, True)

    def depth_lock_conflicts(self, team_index: int) -> list[dict[str, Any]]:
        """Diagnose imported duplicate claims without changing any record.

        Rank 7 is overflow and may have multiple owners. Returner claims are
        team-wide; rank/side claims are scoped to a player's position pool.
        """
        groups: dict[tuple, list[Player]] = {}
        for player in self.team_players(team_index):
            for role, enabled in player.record.depth_locks.items():
                if not enabled:
                    continue
                key: tuple = (role,)
                if role in ("rank", "side"):
                    row = player.record.values["depth_" + role]
                    if row == 7:
                        continue
                    key += (player.record.position_code, row)
                groups.setdefault(key, []).append(player)
        return [{"role": key[0], "position": key[1] if len(key) > 1 else None,
                 "row": key[2] if len(key) > 1 else None,
                 "players": [p.offset for p in players]}
                for key, players in groups.items() if len(players) > 1]

    # ------------------------------------------------------------------ membership
    def reserve_players(self, team_index: int) -> list[Player]:
        return [self.by_offset[self.primary_table + index * PLAYER_SIZE]
                for index in self.reserves.get(team_index, ())]

    def reserve_limit(self, team_index: int) -> int:
        """The selected save's capacity, including its explicit eligibility bit."""
        from . import nfl2k5_practice_squad as ps
        return self.overflow.limit(team_index) if self.overflow is not None and team_index < 32 else ps.RESERVE_LIMIT

    def adopt_body(self, payload: bytes) -> None:
        """Publish re-decoded bytes, retaining objects held by the UI and undo commands."""
        _require(len(payload) == len(self.body), "the roster arena changed size")
        fresh = RosterDocument(payload, base=self.base, source=self.source, container=self.container,
                               resource_header=self.resource_header, scheme=self.scheme,
                               reference_year=self.reference_year, base_year=self.base_year, modern_ir=self.modern_ir)
        old_players = {(p.pool, p.index): p for p in self.players}
        _require(set(old_players) == {(p.pool, p.index) for p in fresh.players},
                 "pool remapping requires an explicit complete identity map")
        _require(all(old_players[p.pool, p.index].offset == p.offset for p in fresh.players),
                 "pool relocation requires an explicit identity remap")
        _require(len(fresh.teams) == len(self.teams), "team remapping requires an explicit identity map")
        # Re-decoding a membership move must not forget freed name allocations.
        # Retain the known arena bounds, then rediscover free gaps from live strings.
        for old_pool, new_pool in ((self.names, fresh.names), (self.college_pool, fresh.college_pool)):
            if old_pool is None or new_pool is None:
                continue
            new_pool.start = min(old_pool.start, new_pool.start)
            new_pool.end = max(old_pool.end, new_pool.end)
            cursor, free = new_pool.start, {}
            for offset, allocation in sorted(new_pool.blocks.items()):
                if offset > cursor:
                    free[cursor] = offset - cursor
                cursor = max(cursor, offset + allocation.capacity)
            if cursor < new_pool.end:
                free[cursor] = new_pool.end - cursor
            new_pool.free = free
        original, detection = self.original, self.scheme_detection
        for i, player in enumerate(fresh.players):
            current = old_players[player.pool, player.index]
            _require(current.offset == player.offset, "pool relocation requires an explicit identity remap")
            current.__dict__.update(player.__dict__)
            fresh.players[i] = current
            fresh.by_offset[current.offset] = current
        for i, team in enumerate(fresh.teams):
            current = self.teams[i]
            current.__dict__.update(team.__dict__)
            fresh.teams[i] = current
        self.__dict__.update(fresh.__dict__)
        self.original, self.scheme_detection = original, detection

    def reserve_move_precheck(self, team_index: int, primary_index: int, *, promote: bool) -> None:
        """The refusals of ``nfl2k5_practice_squad.reserve_transaction`` that the document state answers, in its words,
        without encoding and re-decoding the whole save (b81: that full check took about 3 s a player on the 4,096-player
        SOFTDRINK save, and the Rosters page ran it for every player it selected). Promote and Demote still run the full
        transaction when pressed, so an arena that cannot be repacked is refused there."""

        from . import nfl2k5_practice_squad as ps
        try:
            ps._require(self.version in (0, 1), 'reserve moves require a signed-save copy')
            ps._require(type(team_index) is int and 0 <= team_index < min(32, len(self.teams)), 'select an NFL team')
            player = next((p for p in self.by_pool("primary") if p.index == primary_index), None)
            ps._require(player is not None, 'invalid primary player identity')
            assert player is not None
            flags = player.record.values["player_type"]
            ps._require(bool(flags & 4) and not flags & 0x18, 'player is inactive, retired, or a draft prospect')
            ps._require(player.record.values["injured_reserve"] != 0xEE,     # the game's own screen test (b81 finn-r2)
                        "the game's practice squad screen will not move him: his injury code ends in the byte the game also uses to mark injured reserve (0xEE). Activate him from injured reserve, or heal him, first")
            team = self.teams[team_index]
            reserves = list(self.reserves.get(team_index, ()))
            if promote:
                ps._require(primary_index in reserves, 'player is not a reserve owned by this team')
                ps._require(len(team.slots) < ps.ACTIVE_LIMIT, 'promotion requires fewer than 53 active players')
            else:
                ps._require(team.slots.count(player.offset) == 1, 'player is not active on this team')
                limit = self.reserve_limit(team_index)
                ps._require(len(reserves) < limit, f'practice squad is full ({limit} players)')
        except ValueError as exc:
            raise MembershipRefused(str(exc)) from exc

    def reserve_move_check(self, team_index: int, primary_index: int, *, promote: bool) -> None:
        from . import nfl2k5_practice_squad as ps
        try:
            ps.reserve_transaction(self.to_body(), team_index, primary_index,
                                   promote=promote, check_only=True)
        except ValueError as exc:
            raise MembershipRefused(str(exc)) from exc

    def _reserve_move(self, team_index: int, primary_index: int, *, promote: bool) -> dict[str, Any]:
        from . import nfl2k5_practice_squad as ps
        try:
            candidate, receipt = ps.reserve_transaction(self.to_body(), team_index, primary_index, promote=promote)
            self.adopt_body(candidate)
        except ValueError as exc:
            raise MembershipRefused(str(exc)) from exc
        return receipt

    def promote_reserve(self, team_index: int, primary_index: int) -> dict[str, Any]:
        return self._reserve_move(team_index, primary_index, promote=True)

    def demote_active(self, team_index: int, primary_index: int) -> dict[str, Any]:
        return self._reserve_move(team_index, primary_index, promote=False)

    def _inherited_lock_conflicts(self, source: bytes | None = None) -> set:
        """Exhibition-squad lock conflicts the loaded bytes already had (the released v0.7 roster carries a dozen on its
        celebrity, alumni and all-star squads). Keyed by team, role, position, row and the players involved."""
        cached = getattr(self, "_inherited_locks", None)
        if cached is not None and source is None:
            return cached
        pristine = type(self)(self.original if source is None else source, base=self.base, scheme=self.scheme,
                              reference_year=self.reference_year, base_year=self.base_year)
        keys = set()
        for team in pristine.teams:
            if team.index >= 32:
                for c in pristine.depth_lock_conflicts(team.index):
                    keys.add((team.index, c["role"], c["position"], c["row"], tuple(sorted(c["players"]))))
        if source is None:
            self._inherited_locks = keys
        return keys

    def check_depth_locks(self, *, exhibition: bool = True, inherited_from: bytes | None = None) -> int:
        """Refuse conflicting depth locks.

        ``exhibition=False`` (read-only checks of a game-written save, for example Franchise > Upgrade) only enforces
        the 32 clubs and returns how many conflicts it did not enforce. With the default, an exhibition-squad conflict
        that the loaded bytes (``inherited_from``, default this document's own original) already had is not an error:
        the released v0.7 roster has such conflicts and the game loads and saves them fine; a conflict an edit
        creates is still refused."""
        skipped = 0
        inherited = None
        for team in self.teams:
            conflicts = self.depth_lock_conflicts(team.index)
            if not exhibition and team.index >= 32:
                skipped += len(conflicts)
                continue
            # Retail celebrity/alumni/Pro Bowl teams alias active club records.
            # Club locks cannot be independent on those views. Keep diagnostics
            # visible, but do not reject otherwise valid club assignments solely
            # because several clubs' locked players also share an exhibition team.
            if team.index >= 32:
                conflicts = [c for c in conflicts if not all(
                    any(t < 32 for t in self.by_offset[offset].teams)
                    for offset in c["players"])]
                if conflicts:
                    if inherited is None:
                        inherited = self._inherited_lock_conflicts(inherited_from)
                    # hf812: an edit can also take a man out of such a conflict (a release clears his locks). What is left
                    # of it was there before; it was taken for a new one, and nothing could be exported after releasing
                    # Chris Brooks from Green Bay ("NFL NFL: conflicting depth locks")
                    conflicts = [c for c in conflicts if not any(
                        known[:4] == (team.index, c["role"], c["position"], c["row"]) and set(c["players"]) <= set(known[4])
                        for known in inherited)]
            _require(not conflicts,
                     f"{team.display}: conflicting depth locks; unlock or assign distinct rows before saving")
        return skipped

    def team_of(self, player: Player) -> int | None:
        """The first team this player is listed on (a club before an all-star side), or None."""

        if not player.teams:
            return None
        return min(player.teams)

    def club_of(self, player: Player) -> int | None:
        """The NFL club (or created-team slot) the player is on, ignoring the all-star squads."""

        owner = self.reserve_owner.get((player.pool, player.index))
        if owner is not None:
            return owner
        clubs = [index for index in player.teams if self.teams[index].is_club]
        return min(clubs) if clubs else None

    def is_free_agent(self, player: Player) -> bool:
        return player.offset in self.free_agents

    def is_draft_class(self, player: Player) -> bool:
        return player.group in ("draft_class", "draft_slot", "draft_capacity")

    def membership_context(self) -> dict[str, Any]:
        """The whole-document part of ``check_operation``, read once: the injured-reserve players of a franchise
        save and the reserve lists' validity. A batch of operations (b81 M3) passes it to every ``check_operation``
        and ``release`` instead of re-reading the document for each player (about half a second each on the
        SOFTDRINK roster)."""

        context = self.injured_reserve_context()
        invalid = ""
        if any(self.reserves.values()):
            from .nfl2k5_practice_squad import validate_save
            try:
                validate_save(self.to_body())
            except ValueError as exc:
                invalid = str(exc)
        return {**context, "invalid": invalid}

    def injured_reserve_context(self) -> dict[str, Any]:
        """Who is on injured reserve, read once (b81 finn-r2 review F1): ``{"franchise", "ir_players"}``. Pass it to
        ``is_on_injured_reserve`` for many players (the Rosters grid, a batch)."""

        from .nfl2k5_franchise_save import FranchiseSave, is_franchise_save
        franchise = is_franchise_save(bytes(self.body))
        ir_players: frozenset[int] = frozenset()
        if franchise:
            ir_players = frozenset(e.player_index for e in FranchiseSave(bytes(self.body)).injured_reserve())
        return {"franchise": franchise, "ir_players": ir_players}

    def is_on_injured_reserve(self, player: Player, context: Mapping[str, Any] | None = None) -> bool:
        """THE injured-reserve test of the Studio (b81 finn-r2 review F1): in a franchise save the IR list (the legacy
        cells and the modern extension) decides; in a roster save or a disc roster, which have no IR list, only Finn's
        exact marker (``finn_ir_marker``). ``PlayerRecord.on_injured_reserve`` (any low byte 0xEE) is not this test:
        the game's own injury id 750 (0x2EE) ends in that byte."""

        context = self.injured_reserve_context() if context is None else context
        if context["franchise"]:
            return player.pool == "primary" and player.index in context["ir_players"]
        return finn_ir_marker(player.record.values)

    def check_operation(self, player: Player, operation: str, *, context: Mapping[str, Any] | None = None) -> None:
        """Finn's refusals, before any list is touched."""

        _require(self.by_offset.get(player.offset) is player, "player belongs to another document")
        if (player.pool, player.index) in self.reserve_owner:
            raise MembershipRefused("Promote this team's reserve before signing, moving, releasing, swapping or placing on IR")
        if context is None:
            context = self.membership_context()
        if self.is_on_injured_reserve(player, context):            # b81 finn-r2 review F1: the IR list, or Finn's marker
            raise MembershipRefused("Activate this player from injured reserve first")
        if context["invalid"]:
            raise MembershipRefused(context["invalid"])
        if self.is_draft_class(player):
            raise MembershipRefused(f"{MSG_DRAFT_CLASS} {player.display}: {DRAFT_CLASS_WHY}.")
        if operation == "injured_reserve" and self.is_free_agent(player) and self.club_of(player) is None:
            raise MembershipRefused(MSG_FREE_AGENT_IR)

    def membership_limit(self, team_index: int) -> int:
        from .nfl2k5_franchise_save import is_franchise_save, FranchiseSave
        capacity = 70 if self.overflow is not None and team_index < 32 else TEAM_SLOTS
        limit = min(TEAM_SLOTS, capacity - len(self.reserves.get(team_index, ())))
        if is_franchise_save(bytes(self.body)) and FranchiseSave(bytes(self.body)).header.stage >= 8:
            limit = min(limit, 53)
        return limit

    def projected_ir_players(self, team_index: int, slots=None) -> set[int]:
        """Offsets the modern franchise-start pass will place on IR for this club."""
        if not self.modern_ir or self.version not in (17, 18) or not 0 <= team_index < min(32, len(self.teams)):
            return set()
        from . import nfl2k5_injured_reserve as ir
        extra_remaining = ir.EXTENDED_CAP
        for team in self.teams[:team_index + 1]:
            held = set()
            for offset in slots if team.index == team_index and slots is not None else team.slots:
                player = self.by_offset[offset]
                injury = player.record.values["unknown_20_high"]
                if not injury & 0x200 or injury & 0xff < ir.LONG_WEEKS:
                    continue
                if len(held) == ir.CAP:
                    break
                if len(held) >= ir.LEGACY_SLOTS:
                    if extra_remaining == 0 or player.pool != "primary" or player.index > 0xfff:
                        continue
                    extra_remaining -= 1
                held.add(offset)
        return held

    def projected_ir_count(self, team_index: int, slots=None) -> int:
        return len(self.projected_ir_players(team_index, slots))

    def active_count(self, team_index: int, slots=None) -> int:
        slots = self.teams[team_index].slots if slots is None else slots
        return len(slots) - self.projected_ir_count(team_index, slots)

    def season_limit(self, team_index: int) -> int:
        """The most players this club may hold at this time of the year (hf812: it was 54 for every roster, and a club of
        the 2026 rosters with 59 men could sign nobody).

        The game's own count: 53 from the first week of a franchise's regular season on, and before it the club's 65 places
        less its practice squad. A roster whose clubs all keep to Finn's 54 keeps that number."""
        limit = self.membership_limit(team_index)
        if self.overflow is not None or any(self.reserves.values()) or any(
                team.is_club and len(team.slots) > TEAM_MAX_PLAYERS for team in self.teams):
            return limit
        return min(limit, TEAM_MAX_PLAYERS)

    def active_limit(self, team_index: int, maximum: int | None = None) -> int:
        limit = self.season_limit(team_index)
        if self.modern_ir and self.version in (17, 18) and self.teams[team_index].is_club:
            limit = 53
        return limit if maximum is None else min(maximum, limit)

    def _check_sign_room(self, team: TeamRecord, player: Player, maximum: int | None) -> None:
        limit, places = self.active_limit(team.index, maximum), self.membership_limit(team.index)
        after = self.active_count(team.index, [*team.slots, player.offset])
        if after > limit:
            raise MembershipRefused(f"{MSG_SIGN_MAX_PLAYERS} {team.display} has {self.active_count(team.index)} active players, and "
                                    f"the limit {'in the regular season' if limit == 53 else 'now'} is {limit}. "
                                    f"Release {after - limit} of them first.")
        if len(team.slots) >= places:
            held = len(self.reserves.get(team.index, ()))
            raise MembershipRefused(f"{MSG_SIGN_MAX_PLAYERS} {team.display} has {len(team.slots)} players"
                                    + (f" and {held} on the practice squad" if held else "")
                                    + f", and every place is taken. Release {len(team.slots) + 1 - places} of them first.")

    def _team_for_membership(self, team_index: int) -> TeamRecord:
        _require(0 <= team_index < len(self.teams), f"no team {team_index}")
        team = self.teams[team_index]
        if not team.clean_parse:
            raise MembershipRefused(
                f"{team.display}: the count byte says {team.player_count} players but only "
                f"{len(team.slots)} pointers resolve; repair the roster before moving players on it")
        return team

    def _rerank(self, player: Player, team_index: int) -> dict[str, tuple[int, int]]:
        """Put a player at the bottom of his position's chain on ``team_index`` (the franchise auto
        depth chart's own rank/side rule).  Returns the before/after of the two fields."""

        code = player.record.values["position"]
        same = [p for p in self.team_players(team_index)
                if p is not player and p.record.values["position"] == code]
        rank = min(len(same), DEPTH_ROW_CAP)
        side = min(DEPTH_SIDE_FOR_RANK.get(rank, rank), DEPTH_ROW_CAP)
        before = (player.record.values["depth_rank"], player.record.values["depth_side"])
        # Assignments belong to the previous roster/pool, not the destination.
        player.record.values["unknown_52"] &= ~0x1F
        player.record.values["depth_rank"] = rank
        player.record.values["depth_side"] = side
        return {"depth_rank": (before[0], rank), "depth_side": (before[1], side)}

    def _detach(self, player: Player, team_index: int) -> int:
        team = self.teams[team_index]
        slot = team.slots.index(player.offset)
        del team.slots[slot]
        # the game's removal handler 0xC3A90: his roles are cleared, the roles below him move up with their players
        self._set_specialists(team, specialists_after_removal(self._specialists(team), slot))
        player.teams.remove(team_index)
        if team.is_club or (self.club_of(player) is None and not self.is_free_agent(player)):
            player.record.values["unknown_52"] &= ~0x1F
        return slot

    def _attach(self, player: Player, team_index: int, slot: int | None) -> int:
        team = self.teams[team_index]
        at = len(team.slots) if slot is None else max(0, min(int(slot), len(team.slots)))
        team.slots.insert(at, player.offset)
        # an insert above the end moves the later players (and their roles) down one place; an append moves nobody
        self._set_specialists(team, specialists_after_insert(self._specialists(team), at))
        player.teams.append(team_index)
        player.teams.sort()
        return at

    def release(self, player: Player, team_index: int | None = None, *,
                minimum: int = TEAM_MIN_PLAYERS, context: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Release a player to free agency: compact the team's pointer list, drop its count, append
        him to the free-agent list.  His record is not touched (retail free agents keep the rank and
        side bits of their last team, so the game does not need them cleared)."""

        self.check_operation(player, "release", context=context)
        if team_index is None:
            team_index = self.team_of(player)
        _require(team_index is not None, f"{player.display} is not on a team")
        assert team_index is not None
        team = self._team_for_membership(team_index)
        _require(player.offset in team.slots, f"{player.display} is not on {team.display}")
        if self.active_count(team.index, [p for p in team.slots if p != player.offset]) < minimum:
            raise MembershipRefused(MSG_RELEASE_MINIMUM.format(team=team.display, minimum=minimum))
        enter_free_agency = team.is_club and not self.is_free_agent(player)
        if enter_free_agency and len(self.free_agents) >= self.free_agent_capacity:
            raise MembershipRefused(f"{MSG_RELEASE_MAX_FREE_AGENTS} The list holds "
                                    f"{self.free_agent_capacity} pointers and all are used.")
        slot = self._detach(player, team_index)
        if enter_free_agency:
            self.free_agents.append(player.offset)
        self._reclassify(player)
        return {"operation": "release", "player": player.display, "pool": player.pool,
                "index": player.index, "from": {"kind": "team", "team": team.abbreviation,
                                                "team_index": team_index, "slot": slot},
                "to": {"kind": player.group}, "team_players": len(team.slots),
                "free_agents": len(self.free_agents), "group": player.group}

    def sign(self, player: Player, team_index: int, *, slot: int | None = None,
             maximum: int | None = None) -> dict[str, Any]:
        """Sign a free agent to a team: take him off the free-agent list, add him to the team's
        pointer list (at the bottom, or at ``slot``), bump the count, and rank him at the end of
        his position's chain.  A player already on another club has to be moved, not signed."""

        self.check_operation(player, "sign")
        team = self._team_for_membership(team_index)
        _require(player.offset not in team.slots, f"{player.display} is already on {team.display}")
        if team.is_club:
            other = self.club_of(player)
            if other is not None:
                raise MembershipRefused(f"{player.display} is on {self.teams[other].display}; move him "
                                        "between teams instead of signing him twice")
        self._check_sign_room(team, player, maximum)
        was_free_agent = self.is_free_agent(player)
        old_group = player.group
        if was_free_agent and team.is_club:
            self.free_agents.remove(player.offset)
        at = self._attach(player, team_index, slot)
        depth = (self._rerank(player, team_index) if team.is_club or
                 (self.club_of(player) is None and not was_free_agent) else {})
        self._reclassify(player)
        return {"operation": "sign", "player": player.display, "pool": player.pool,
                "index": player.index,
                "from": {"kind": old_group},
                "to": {"kind": "team", "team": team.abbreviation, "team_index": team_index, "slot": at},
                "depth": depth, "team_players": len(team.slots),
                "free_agents": len(self.free_agents), "group": player.group}

    def transfer(self, player: Player, to_team: int, *, from_team: int | None = None,
                 slot: int | None = None, minimum: int = TEAM_MIN_PLAYERS,
                 maximum: int | None = None) -> dict[str, Any]:
        """Move a player from one team's list to another's (a trade without a counterpart)."""

        self.check_operation(player, "transfer")
        if from_team is None:
            from_team = self.club_of(player) if self.teams[to_team].is_club else self.team_of(player)
        _require(from_team is not None, f"{player.display} is not on a team")
        assert from_team is not None
        _require(from_team != to_team, f"{player.display} is already on {self.teams[to_team].display}")
        source = self._team_for_membership(from_team)
        target = self._team_for_membership(to_team)
        _require(player.offset in source.slots, f"{player.display} is not on {source.display}")
        _require(player.offset not in target.slots, f"{player.display} is already on {target.display}")
        if self.active_count(source.index, [p for p in source.slots if p != player.offset]) < minimum:
            raise MembershipRefused(MSG_RELEASE_MINIMUM.format(team=source.display, minimum=minimum))
        self._check_sign_room(target, player, maximum)
        was = self._detach(player, from_team)
        at = self._attach(player, to_team, slot)
        depth = self._rerank(player, to_team)
        self._reclassify(player)
        return {"operation": "transfer", "player": player.display, "pool": player.pool,
                "index": player.index,
                "from": {"kind": "team", "team": source.abbreviation, "team_index": from_team, "slot": was},
                "to": {"kind": "team", "team": target.abbreviation, "team_index": to_team, "slot": at},
                "depth": depth, "group": player.group}

    def swap(self, first: Player, second: Player) -> dict[str, Any]:
        """Exchange two rostered players' slots: each takes the other's team and list position, and
        each is re-ranked at the end of his position's chain on the new team.  Counts do not move,
        so the 42 / 54 limits cannot be crossed.  Two players of one team only trade list places (b780
        hunt5): their ranks, sides and locks stay, so a swap never benches a starter."""

        self.check_operation(first, "swap")
        self.check_operation(second, "swap")
        _require(first is not second, "pick two different players")
        team_a, team_b = self.team_of(first), self.team_of(second)
        _require(team_a is not None, f"{first.display} is not on a team")
        _require(team_b is not None, f"{second.display} is not on a team")
        assert team_a is not None and team_b is not None
        a, b = self._team_for_membership(team_a), self._team_for_membership(team_b)
        if team_a != team_b:
            _require(second.offset not in a.slots, f"{second.display} is already on {a.display}")
            _require(first.offset not in b.slots, f"{first.display} is already on {b.display}")
            if self.modern_ir:
                for team, departing, arriving in ((a, first, second), (b, second, first)):
                    after = [arriving.offset if p == departing.offset else p for p in team.slots]
                    before, count = self.active_count(team.index), self.active_count(team.index, after)
                    if count > max(before, self.active_limit(team.index)) or count < min(before, TEAM_MIN_PLAYERS):
                        raise MembershipRefused(f"{team.display} would have {count} active players after this swap")

        slot_a, slot_b = a.slots.index(first.offset), b.slots.index(second.offset)
        a.slots[slot_a], b.slots[slot_b] = second.offset, first.offset
        if team_a == team_b:
            self._set_specialists(a, specialists_after_exchange(self._specialists(a), slot_a, slot_b))
        else:
            # each player leaves his club the way 0xC3A90 takes him out (his roles cleared) and the newcomer fills
            # the same slot, so nobody else moves and every other role keeps its player
            self._set_specialists(a, [0xFF if v == slot_a else v for v in self._specialists(a)])
            self._set_specialists(b, [0xFF if v == slot_b else v for v in self._specialists(b)])
        if team_a != team_b:
            first.teams.remove(team_a)
            first.teams.append(team_b)
            first.teams.sort()
            second.teams.remove(team_b)
            second.teams.append(team_a)
            second.teams.sort()
        depth = ({first.display: self._rerank(first, team_b), second.display: self._rerank(second, team_a)}
                 if team_a != team_b else {})
        return {"operation": "swap", "players": (first.display, second.display),
                "first": {"pool": first.pool, "index": first.index, "from": a.abbreviation,
                          "to": b.abbreviation, "slot": slot_b},
                "second": {"pool": second.pool, "index": second.index, "from": b.abbreviation,
                           "to": a.abbreviation, "slot": slot_a},
                "depth": depth}

    def membership_snapshot(self) -> dict[str, Any]:
        """Everything the membership operations touch, for undo: every team list, the free-agent
        list and every record's rank/side bits."""

        return {"body": self.to_body(),
                "teams": {team.index: list(team.slots) for team in self.teams},
                "free_agents": list(self.free_agents),
                "depth_locks": {p.offset: p.record.values["unknown_52"] for p in self.players},
                "depth": {p.offset: (p.record.values["depth_rank"], p.record.values["depth_side"])
                          for p in self.players}}

    def restore_membership(self, snapshot: Mapping[str, Any]) -> None:
        if "body" in snapshot:
            self.adopt_body(snapshot["body"])
            return
        for team in self.teams:
            team.slots = list(snapshot["teams"][team.index])
        self.free_agents = list(snapshot["free_agents"])
        for offset, (rank, side) in snapshot["depth"].items():
            record = self.by_offset[offset].record
            record.values["depth_rank"], record.values["depth_side"] = rank, side
        for offset, value in snapshot.get("depth_locks", {}).items():
            self.by_offset[offset].record.values["unknown_52"] = value
        self._reindex_membership()

    def _reindex_membership(self) -> None:
        for player in self.players:
            player.teams = []
        for team in self.teams:
            for offset in team.slots:
                self.by_offset[offset].teams.append(team.index)
        members = set(self.free_agents)
        for player in self.players:
            player.teams.sort()
            self._reclassify(player, members)

    # ------------------------------------------------------------------ membership text
    @staticmethod
    def _read_lists(body: bytes | bytearray, teams: Sequence[TeamRecord], obj_base: int,
                    by_offset: Mapping[int, Any]) -> tuple[dict[int, list[int]], list[int]]:
        """The team pointer lists and the free-agent list as ``body`` holds them (any load state)."""

        def rel(field_offset: int) -> int | None:
            value = struct.unpack_from("<i", body, field_offset)[0]
            return None if value == 0 else field_offset + value - 1

        slots: dict[int, list[int]] = {}
        for team in teams:
            count = body[team.offset + TEAM_PLAYER_COUNT]
            found: list[int] = []
            for slot in range(min(count, TEAM_SLOTS)):
                target = rel(team.offset + slot * 4)
                if target is None or target not in by_offset:
                    break
                found.append(target)
            slots[team.index] = found
        free: list[int] = []
        fa_count = struct.unpack_from("<I", body, obj_base + FREE_AGENT_COUNT_FIELD)[0]
        fa_list = rel(obj_base + FREE_AGENT_LIST_FIELD)
        if fa_list is not None and 0 <= fa_count <= 4000:
            for index in range(fa_count):
                target = rel(fa_list + index * 4)
                if target is None or target not in by_offset:
                    break
                free.append(target)
        return slots, free

    def _read_reserve_lists(self, body: bytes | bytearray) -> dict[int, tuple[int, ...]]:
        from . import nfl2k5_practice_squad as ps
        from . import nfl2k5_roster_arena as arena
        overflow = arena.read(body, self.obj_base + OBJ_OFF, self.arena_end, self.version)
        result = {}
        for team in self.teams:
            raw = body[team.offset:team.offset + TEAM_SIZE]
            result[team.index] = (ps.reserve_list(raw, team_offset=team.offset,
                                                  player_pool_offset=self.primary_table,
                                                  overflow=overflow, team_index=team.index)
                                  if (raw[ps.VERSION_OFFSET], raw[ps.COUNT], raw[ps.MARKER_OFFSET]) != (0, 0, 0) else ())
        return result

    def _membership_map(self, slots: Mapping[int, Sequence[int]], free: Sequence[int],
                        reserves: Mapping[int, Sequence[int]] | None = None) -> dict[int, str]:
        """offset -> membership text, for one load state of the lists."""

        by_offset: dict[int, list[tuple[int, int, int]]] = {}
        for team_index, members in slots.items():
            for slot, offset in enumerate(members):
                by_offset.setdefault(offset, []).append((team_index, slot, len(members)))
        reserve_owners = {index: team for team, indices in (reserves or {}).items() for index in indices}
        free_set = set(free)
        out: dict[int, str] = {}
        for player in self.players:
            entries = sorted(by_offset.get(player.offset, []))
            if player.pool == "primary" and player.index in reserve_owners:
                text = f"{self.teams[reserve_owners[player.index]].abbreviation} Reserves"
            elif player.offset in free_set and not any(self.teams[t].is_club for t, _, _ in entries):
                text = "Free Agents" + "".join(" + " + self.teams[t].abbreviation for t, _, _ in entries)
            elif entries:
                team_index, slot, count = entries[0]
                text = f"{self.teams[team_index].abbreviation} ({slot + 1} of {count})"
                extra = [self.teams[t].abbreviation for t, _s, _c in entries[1:]]
                if extra:
                    text += " + " + " + ".join(extra)
            elif player.offset in free_set:
                text = "Free Agents"
            else:
                kind = player.record.values["player_type"]
                text = "Pool"
                if player.pool == "primary" and (kind == 0 or kind & FLAG_PROSPECT):
                    text = ("Draft Class" if player.first or player.last else
                            "Draft generator slot" if player.index < self.original_primary_count else "Unused class capacity")
            out[player.offset] = text
        return out

    def membership_text(self, player: Player) -> str:
        """Where the player is now: ``IND (12 of 53)``, ``IND (3 of 53) + AMW``, ``Free Agents``…"""

        owner = self.reserve_owner.get((player.pool, player.index))
        if owner is not None:
            return f"{self.teams[owner].abbreviation} Reserves"
        return self._membership_map({t.index: t.slots for t in self.teams}, self.free_agents)[player.offset]

    def original_membership(self) -> dict[int, str]:
        """offset -> membership text as the roster was loaded (or as ``original`` says)."""

        slots, free = self._read_lists(self.original, self.teams, self.obj_base, self.by_offset)
        return self._membership_map(slots, free, self._read_reserve_lists(self.original))

    def membership_changes(self) -> list[dict[str, Any]]:
        """Every player whose team / free-agent membership differs from the load state."""

        slots, free = self._read_lists(self.original, self.teams, self.obj_base, self.by_offset)
        before_reserves = self._read_reserve_lists(self.original)
        before_map = self._membership_map(slots, free, before_reserves)
        now_map = self._membership_map({t.index: t.slots for t in self.teams}, self.free_agents, self.reserves)
        before_teams: dict[int, list[tuple[int, int]]] = {}
        for team_index, members in slots.items():
            for slot, offset in enumerate(members):
                before_teams.setdefault(offset, []).append((team_index, slot))
        before_free = set(free)
        now_free = set(self.free_agents)
        out: list[dict[str, Any]] = []
        for player in self.players:
            was_teams = sorted(before_teams.get(player.offset, []))
            now_teams = sorted((t, self.teams[t].slots.index(player.offset)) for t in player.teams)
            if [t for t, _s in was_teams] == [t for t, _s in now_teams] and \
                    (player.offset in before_free) == (player.offset in now_free) and \
                    [t for t, ids in before_reserves.items() if player.pool == "primary" and player.index in ids] == \
                    [t for t, ids in self.reserves.items() if player.pool == "primary" and player.index in ids]:
                continue
            out.append({"pool": player.pool, "index": player.index, "name": player.display,
                        "was": before_map[player.offset], "now": now_map[player.offset],
                        "was_teams": was_teams, "now_teams": now_teams,
                        "was_free_agent": player.offset in before_free,
                        "now_free_agent": player.offset in now_free,
                        "free_agent_slot": (self.free_agents.index(player.offset)
                                            if player.offset in now_free else None)})
        return out

    # ------------------------------------------------------------------ serialise
    def to_body(self, *, normalise_commentary: bool = True) -> bytes:
        """Write records, membership and strings, repairing edited commentary by default.

        A field-scoped writer may defer commentary to the final disc/save pass so its
        receipt covers only the fields it owns.
        """

        out = bytearray(self.body)
        surname_ids = recorded_surname_ids() if normalise_commentary else {}
        original = RosterDocument.__new__(RosterDocument)
        original.body = bytearray(self.original)
        original.base = self.base
        for player in self.players:
            # A read/serialize round trip stays lossless, including retail's stored zero ordinal.
            # Writers repair the whole output; edits made directly through the document repair
            # the affected identities here as well (a shared string can change without moving).
            if normalise_commentary:
                before_record = self.original[player.offset:player.offset + PLAYER_SIZE]
                dirty = False
                if player.record.encode() != before_record:
                    before_values = decode_record(before_record)
                    dirty = any(player.record.values[key] != before_values[key] for key in
                                ("first_name_pointer", "last_name_pointer", "jersey", "pbp_id"))
                if not dirty and player.record.values["pbp_id"] in ({0, PBP_DOUBLE_ZERO, PBP_NUMBER_FALLBACK} | PBP_UNRECORDED_NAMES):
                    for which, key in (("first", "first_name_pointer"), ("last", "last_name_pointer")):
                        was = original._player_string_at(player.offset, key) if player.record.values[key] else ""
                        dirty |= was != getattr(player, which)
                if dirty:
                    normalise_player_commentary(player, surname_ids)
            out[player.offset: player.offset + PLAYER_SIZE] = player.record.encode()
        for team in self.teams:
            # only a team whose list actually changed is rewritten.  A reorder writes the parsed
            # slots only, so a pointer we could not resolve stays exactly as the roster shipped it;
            # a membership change (only allowed on a cleanly parsed team) rewrites all 65 slots and
            # the count byte, the way Finn's IR diff showed the game keeps them (compacted, zero tail)
            if not team.changed and not team.repaired:
                continue
            if len(team.slots) == len(team.original_slots) and not team.repaired:
                for slot, target in enumerate(team.slots):
                    field_offset = team.offset + slot * 4
                    struct.pack_into("<i", out, field_offset, target - field_offset + 1)
                continue
            _require(team.clean_parse, f"{team.display}: cannot rewrite a list that did not parse cleanly")
            from . import nfl2k5_practice_squad as ps
            raw = bytes(out[team.offset:team.offset + TEAM_SIZE])
            # Snapshot reserves before moving the active boundary.
            active = [(offset - self.primary_table) // PLAYER_SIZE for offset in team.slots]
            if self.overflow is not None:
                from . import nfl2k5_roster_arena as arena
                from .nfl2k5_save_rost import decode
                arena.repack(out, decode(bytes(self.body)), team.index, active, self.reserves[team.index])
            else:
                out[team.offset:team.offset + TEAM_SIZE] = ps.repack_team(
                    raw, active, self.reserves[team.index], team_offset=team.offset,
                    player_pool_offset=self.primary_table, player_count=len(self.by_pool("primary")),
                    mark=bool(raw[ps.VERSION_OFFSET]))
        if tuple(self.free_agents) != self.original_free_agents:
            _require(self.free_agent_list is not None, "this roster has no free-agent list")
            _require(len(self.original_free_agents) == self.free_agent_count_field,
                     "the free-agent list did not parse cleanly; refusing to rewrite it")
            _require(len(self.free_agents) <= self.free_agent_capacity,
                     f"the free-agent list holds {self.free_agent_capacity} pointers")
            assert self.free_agent_list is not None
            struct.pack_into("<I", out, self.obj_base + FREE_AGENT_COUNT_FIELD, len(self.free_agents))
            span = max(len(self.free_agents), len(self.original_free_agents))
            for index in range(span):
                field_offset = self.free_agent_list + index * 4
                if index < len(self.free_agents):
                    struct.pack_into("<i", out, field_offset, self.free_agents[index] - field_offset + 1)
                else:
                    struct.pack_into("<i", out, field_offset, 0)
        if self.version in (0, 1) and any(self.body[t.offset + 0x19b] in (1, 2) for t in self.teams):
            from . import nfl2k5_practice_squad as ps
            try:
                for team in self.teams[:32]:
                    if team.changed or team.repaired:
                        out = bytearray(ps.recompute_salary(bytes(out), team.index))
            except ValueError as exc:
                raise MembershipRefused(str(exc)) from exc
        return bytes(out)

    def changed_offsets(self) -> list[int]:
        after = self.to_body()
        return [i for i in range(len(after)) if after[i] != self.original[i]]

    def diff(self) -> list[dict[str, Any]]:
        """Per-player differences against the body this document was loaded from.

        Pointer fields are reported as the **text** they resolve to (first / last / college), not as
        offsets: where a name landed in the pool is an implementation detail, and a name that moved
        without changing is not an edit anybody wants to read."""

        out: list[dict[str, Any]] = []
        original = RosterDocument.__new__(RosterDocument)     # a cheap read-only view of the load state
        original.body = bytearray(self.original)
        original.base = self.base
        for player in self.players:
            before = PlayerRecord.decode(self.original[player.offset: player.offset + PLAYER_SIZE],
                                         reference_year=self.reference_year)
            changes = {name: (before.values[name], player.record.values[name])
                       for name in player.record.values
                       if name not in POINTER_FIELDS and before.values[name] != player.record.values[name]}
            texts: dict[str, tuple[str, str]] = {}
            for which, key in (("first", "first_name_pointer"), ("last", "last_name_pointer")):
                was = original._player_string_at(player.offset, key) if before.values[key] else ""
                now = getattr(player, which)
                if was != now:
                    texts[which] = (was, now)
            was_college = original._college_name_at(player.offset, self.colleges, self.college_record_index)
            if was_college != player.college:
                texts["college"] = (was_college, player.college)
            # b81 R9: a new history link is Clear Stats (the only writer of this pointer); say so, not the offset
            history = before.values["history_pointer"] != player.record.values["history_pointer"]
            if changes or texts or history:
                out.append({"pool": player.pool, "index": player.index, "name": player.display,
                            "changes": changes, "texts": texts, "membership": None, "history_cleared": history})
        moved = {(m["pool"], m["index"]): m for m in self.membership_changes()}
        for entry in out:
            move = moved.pop((entry["pool"], entry["index"]), None)
            if move is not None:
                entry["membership"] = (move["was"], move["now"])
        for move in moved.values():
            out.append({"pool": move["pool"], "index": move["index"], "name": move["name"],
                        "changes": {}, "texts": {}, "membership": (move["was"], move["now"])})
        out.sort(key=lambda e: (e["pool"] != "primary", e["index"]))
        return out

    def _player_string_at(self, record_offset: int, key: str) -> str:
        return read_utf16z(self.body, self._pointer_target(record_offset, key))[0]

    def _college_name_at(self, record_offset: int, colleges: Sequence[str],
                         index_by_offset: Mapping[int, int]) -> str:
        raw = int.from_bytes(self.body[record_offset: record_offset + 4], "little")
        if not raw:
            return ""
        target = record_offset + _signed(raw) - 1
        position = index_by_offset.get(target)
        return colleges[position] if position is not None and position < len(colleges) else ""


def validate_name(text: str) -> str:
    """A name the game's fixed 16-wchar buffers and its own data both accept."""

    value = " ".join(str(text).split())
    _require(bool(value), "a name cannot be empty")
    _require(len(value) <= 15, f"{value!r} is longer than the game's 15-character name buffer")
    for character in value:
        _require(character.isalnum() or character in " '-.", f"{value!r} contains {character!r}")
    return value


# --------------------------------------------------------------------------------------------- loaders
def _outer_image():
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    return importlib.import_module("nfl2k5_playbook_position_recode").OuterImage


def _entry(archive) -> Any:
    entries = archive.entries
    _require(len(entries) > ROST_OUTER_INDEX, f"the archive has no outer entry {ROST_OUTER_INDEX}")
    entry = entries[ROST_OUTER_INDEX]
    _require(entry.size in MAIN_ROSTER_RESOURCE_SIZES,
             f"outer entry {ROST_OUTER_INDEX} is 0x{entry.size:x} bytes, not the main roster")
    return entry


def find_block_base(payload: bytes) -> int:
    """Where the ROST block starts inside a save arena (0 for a roster save, 0x2E0 for a franchise)."""

    for candidate in (0, SAVE_BLOCK_OFFSET, FRANCHISE_BLOCK_OFFSET):
        if (len(payload) > candidate + 0x18 and payload[candidate + 0x0C: candidate + 0x10] == b"ROST"
                and struct.unpack_from("<I", payload, candidate + 0x10)[0] in ROST_VERSIONS):
            return candidate
    index = payload.find(b"ROST", 0, 0x10000)
    while index != -1:
        base = index - 0x0C
        if base >= 0 and struct.unpack_from("<I", payload, base + 0x10)[0] in ROST_VERSIONS:
            return base
        index = payload.find(b"ROST", index + 1, 0x10000)
    raise RosterRecordError("no ROST block found in this save")


def load_body(body: bytes, *, scheme: str = "retail", reference_year: int | None = None) -> RosterDocument:
    """A bare ROST body (0x90F60 bytes on the retail disc)."""

    return RosterDocument(body, base=0, source="body", scheme=scheme, reference_year=reference_year)


def image_rules(path: Path | str) -> tuple[int, bool]:
    from . import mod_build, nfl2k5_injured_reserve as ir, nfl2k5_season_length as seasons
    source = Path(path)
    if source.is_dir():
        source = source / "default.xbe"
    if not source.is_file():
        return 2004, False
    try:
        payload = mod_build._xbe_bytes(source)
        return seasons.read_year(payload) or 2004, ir.status(payload) in ("applied", "previous")
    except (OSError, ValueError, struct.error):
        return 2004, False


def load_image(path: Path | str, *, scheme: str = "retail", detect: bool = False,
               reference_year: int | None = None) -> RosterDocument:
    """The main roster resource of a disc image or a loose pack folder (read-only).

    With ``detect=True`` the disc's own patch states decide the position scheme (see
    ``detect_scheme``); otherwise the caller says, and ``retail`` is the default.
    """

    with _outer_image()(path) as archive:
        entry = _entry(archive)
        resource = archive.read(entry.virtual_offset, entry.size)
    _require(resource[:4] == b"ROST" and len(resource) in MAIN_ROSTER_RESOURCE_SIZES,
             "the roster resource is foreign")
    year, modern_ir = image_rules(path)
    document = RosterDocument(resource[RESOURCE_HEADER_SIZE:], base=0, source=str(path),
                              resource_header=resource[:RESOURCE_HEADER_SIZE], scheme=scheme,
                              reference_year=reference_year, base_year=year, modern_ir=modern_ir)
    if detect:
        document.scheme_detection = detect_scheme(document, source=path)
        document.set_scheme(str(document.scheme_detection["scheme"]))
    return document


def resource_status(resource: bytes) -> str:
    """retail | edited | foreign for an outer-entry-5 payload."""

    if len(resource) not in MAIN_ROSTER_RESOURCE_SIZES or resource[:4] != b"ROST":
        return "foreign"
    body = resource[RESOURCE_HEADER_SIZE:]
    if hashlib.sha256(body).hexdigest() == RETAIL_BODY_SHA256:
        return "retail"
    try:
        RosterDocument(body)
    except (RosterRecordError, struct.error):
        return "foreign"
    return "edited"


def status(path: Path | str) -> str:
    with _outer_image()(path) as archive:
        entry = _entry(archive)
        return resource_status(archive.read(entry.virtual_offset, entry.size))


# ------------------------------------------------------------------------------------ scheme detection
# Retail primary-pool census, measured on the disc: OLB 191, ILB 131, DT 183, DE 204 (2,479 records).
# After ``tools/nfl2k5_roster_reclassify`` the same pool reads OLB 0, LB 305, DT 208, EDGE 196: every
# OLB has become an LB (4-3 teams) or an EDGE (3-4 teams), so **an empty OLB code is the signal**.
# The 68 secondary templates keep one record per enum -- OLB included -- which is why the census
# counts the primary pool only.
RETAIL_PRIMARY_POSITION_CENSUS = {
    0: 147, 1: 70, 2: 69, 3: 242, 4: 248, 5: 86, 6: 108, 7: 138, 8: 101, 9: 141,
    10: 191, 11: 131, 12: 107, 13: 158, 14: 155, 15: 183, 16: 204,
}


def detect_scheme_from_data(document: RosterDocument) -> dict[str, Any]:
    """Infer the position scheme from the roster records alone (a save or a bare ROST body).

    The heuristic, and its limits, stated plainly:

    * **one_pool** when the primary pool has **no** player at code 10 while codes 11 and 16 both
      have players.  Retail ships 191 OLBs, and the reclassify pass is the only thing that empties
      the code, so an empty OLB pool on a roster that still has linebackers and ends is decisive.
    * anything else reads as **retail**, because the EDGE rename is text: it rewrites the
      executable's strings and 247 "Def End" last names in the *historic* ROST resources, and
      touches nothing in the main roster body.  A save or a loose body therefore **cannot** show
      it, and the editor says so rather than guessing.

    Either way the user can override with the panel's "Position scheme" selector.
    """

    census = document.position_census("primary")
    olb, lb, interior, edge = (census.get(code, 0) for code in FRONT_CODES)
    if olb == 0 and lb > 0 and edge > 0:
        return {
            "scheme": "one_pool", "confidence": "high", "census": census, "source": "roster data",
            "why": (f"no primary-pool player carries the retired OLB code (retail has "
                    f"{RETAIL_PRIMARY_POSITION_CENSUS[10]}), and the roster still holds {lb} at LB "
                    f"(11), {edge} at EDGE (16) and {interior} interior (15)"),
        }
    return {
        "scheme": "retail", "confidence": "low", "census": census, "source": "roster data",
        "why": (f"{olb} primary-pool players still carry OLB (10), so this roster has not been "
                "reclassified. Roster data cannot show the EDGE rename -- that patch only rewrites "
                "text in the executable and in the historic ROST name strings -- so pick "
                "\"EDGE names\" yourself if this came from an EDGE disc"),
    }


def detect_scheme_from_states(states: Mapping[str, Any]) -> dict[str, Any]:
    """Read the scheme off a disc's own patch statuses (``mod_build.inspect``).

    ``position_pools`` is the one-pool patch (OLB retired, 11 = LB, 16 = EDGE), ``edge_rename`` is
    the DE -> EDGE text pass (executable) with ``edge_rename_disc`` its pack-side half, and
    ``scheme_labels`` is only the depth-chart slot names, which never move a roster code.
    """

    def text(value: Any) -> str:
        if isinstance(value, Mapping):
            return str(value.get("status", "unknown"))
        return str(value if value is not None else "unknown")

    pools, labels = text(states.get("position_pools")), text(states.get("scheme_labels"))
    xbe, disc = text(states.get("edge_rename")), text(states.get("edge_rename_disc"))
    common = {"confidence": "high", "source": "disc patch states",
              "states": {"position_pools": pools, "edge_rename": xbe, "edge_rename_disc": disc,
                         "scheme_labels": labels}}
    if pools in ("applied", "needs_fix"):
        return {**common, "scheme": "one_pool",
                "why": f"the disc's {SCHEME_PATCH_NAMES['one_pool']} patch reads {pools} "
                       f"(scheme_labels {labels})"}
    if "applied" in (xbe, disc):
        return {**common, "scheme": "edge",
                "why": (f"the EDGE rename reads applied (executable {xbe}, disc text {disc}) and "
                        f"position_pools reads {pools}")}
    if pools in ("unknown", "n/a", "foreign") and xbe in ("unknown", "n/a", "foreign"):
        return {**common, "scheme": "retail", "confidence": "low",
                "why": f"the disc's patch states are {pools} / {xbe}; falling back to the retail table"}
    return {**common, "scheme": "retail",
            "why": f"position_pools reads {pools} and the EDGE rename reads {xbe}"}


def inspect_states(source: Path | str) -> dict[str, Any] | None:
    """The four patch states ``detect_scheme_from_states`` needs, or ``None`` if we cannot read them."""

    try:
        from . import mod_build                            # local: mod_build imports this module back
        # b780 studio1: not mod_build.inspect, the whole Build read (50 s on a retail disc, over 3 minutes on a SOFTDRINK one,
        # on the Rosters page's own thread); the same four values, read from the executable once.
        report = mod_build.inspect_scheme_states(Path(source))
    except Exception:                                       # noqa: BLE001 - detection is never fatal
        return None
    return {key: report.get(key) for key in
            ("position_pools", "edge_rename", "edge_rename_disc", "scheme_labels")}


def detect_scheme(document: RosterDocument, *, source: Path | str | None = None,
                  states: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Decide the position scheme for a loaded roster.

    A disc can say for itself (its patch states); a save or a bare body can only be inferred from
    the records.  When both are available they are combined, and a disagreement is reported rather
    than silently resolved -- a disc whose executable carries the pools but whose ROST was never
    reclassified is a real, broken state somebody could hand us.
    """

    data = detect_scheme_from_data(document)
    if states is None and source is not None:
        states = inspect_states(source)
    if not states:
        return {**data, "data": data, "disc": None, "note": ""}
    disc = detect_scheme_from_states(states)
    note = ""
    scheme = disc["scheme"]
    if disc["scheme"] == "one_pool" and data["scheme"] != "one_pool":
        note = ("the executable carries the one-pool patch but the roster still has "
                f"{data['census'].get(10, 0)} players at the retired OLB code: run the reclassify "
                "pass (Build & Share -> Advanced) or the depth chart will not fill")
    elif data["scheme"] == "one_pool" and disc["scheme"] != "one_pool":
        scheme = "one_pool"
        note = ("the roster is reclassified (no OLB) but the executable's position_pools patch "
                f"reads {disc.get('states', {}).get('position_pools', 'unknown')}: the names below "
                "follow the roster")
    why = disc["why"] + ("; " + data["why"] if data["scheme"] == "one_pool" else "")
    return {"scheme": scheme, "confidence": disc["confidence"], "source": "disc patch states",
            "why": why, "census": data["census"], "note": note, "data": data, "disc": disc}


# --------------------------------------------------------------------------------------------- saves
@dataclass
class SaveMember:
    name: str
    data: bytes


class SaveContainer:
    """An Xbox NFL 2K5 save: SAVEGAME.DAT + EXTRA plus whatever else the container carries.

    Reads an Action Replay ``.zip``, an extracted save directory or a loose ``SAVEGAME.DAT`` with
    its ``EXTRA`` beside it.  The stored EXTRA is verified on load; writing re-signs and copies
    every other member byte for byte, because renaming or dropping ``SaveMeta.xbx`` is what makes
    the game call a save corrupt.
    """

    def __init__(self, kind: str, path: Path, members: dict[str, bytes], savegame_name: str,
                 extra_name: str, verified: bool, sign_key: bytes = SIG_KEY) -> None:
        self.kind = kind
        self.path = path
        self.members = members
        self.savegame_name = savegame_name
        self.extra_name = extra_name
        self.verified = verified
        # hf811: the key the stored EXTRA verified with (retail, or xbased's); every copy is signed with it
        _require(any(sign_key == key for _name, key in SAVE_SIGNERS), "unknown save signing key")
        self.sign_key = bytes(sign_key)

    @property
    def signer(self) -> str:
        """``retail`` or ``xbased``: whose key this container's copies are signed with."""

        return signer_name(self.sign_key)

    # ------------------------------------------------------------------ construction
    @classmethod
    def load(cls, path: Path | str, *, require_signature: bool = True) -> "SaveContainer":
        source = Path(path).expanduser()
        _require(source.exists(), f"{source} does not exist")
        if source.is_dir():
            members = {}
            for item in sorted(source.rglob("*")):
                if item.is_file():
                    members[item.relative_to(source).as_posix()] = item.read_bytes()
            kind = "directory"
        elif zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as archive:
                members = {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}
            kind = "zip"
        else:
            members = {source.name: source.read_bytes()}
            extra = source.with_name(EXTRA_NAME)
            if extra.is_file():
                members[EXTRA_NAME] = extra.read_bytes()
            kind = "loose"
        savegame_name = _member_named(members, SAVEGAME_NAME)
        _require(savegame_name is not None, f"no {SAVEGAME_NAME} in {source}")
        assert savegame_name is not None
        # hf811 (review): the EXTRA in the chosen SAVEGAME.DAT's own folder; another folder's only when the container
        # holds this one save (as before), so a second copy's signature never stands in for a missing one
        sibling = _sibling_extra(savegame_name)
        single = sum(name.rsplit("/", 1)[-1].upper() == SAVEGAME_NAME.upper() for name in members) == 1
        extra_name = (next((name for name in members if name.upper() == sibling.upper()), None)
                      or (_member_named(members, EXTRA_NAME) if single else None) or sibling)
        stored = members.get(extra_name)
        key = signing_key(members[savegame_name], stored) if stored is not None else None
        verified = key is not None
        if require_signature:
            _require(stored is not None, f"no {EXTRA_NAME} beside {savegame_name}; refusing to edit a save "
                                         "whose signature we cannot check")
            _require(verified, "the stored EXTRA does not match SAVEGAME.DAT; this save is already "
                               "damaged and re-signing it would hide that")
        return cls(kind, source, members, savegame_name, extra_name, verified, key or SIG_KEY)

    # ------------------------------------------------------------------ content
    @property
    def savegame(self) -> bytes:
        return self.members[self.savegame_name]

    def document(self, *, scheme: str = "retail", base_year: int = 2004,
                 reference_year: int | None = None) -> RosterDocument:
        payload = self.savegame
        base = find_block_base(payload)
        return RosterDocument(payload, base=base, source=str(self.path), container=self, scheme=scheme,
                              base_year=base_year, reference_year=reference_year)

    def with_savegame(self, payload: bytes) -> dict[str, bytes]:
        members = dict(self.members)
        members[self.savegame_name] = payload
        members[self.extra_name] = sign_save(payload, self.sign_key)
        return members

    def write(self, target: Path | str, payload: bytes, *, overwrite: bool = False) -> dict[str, Any]:
        """Write a re-signed copy of this container.  Never writes over the source.

        The loose save writer stages and verifies every member. A drive with atomic folder renames receives a new
        folder in one step. Other destinations use per-file publication with rollback and report any retained
        recovery paths. An output folder inside the source save is refused."""

        from . import nfl2k5_save_writer as writer
        from . import platform_compat

        destination = platform_compat.io_path(platform_compat.absolute_path(Path(target).expanduser()))
        source = platform_compat.io_path(platform_compat.absolute_path(self.path))
        _require(not platform_compat.paths_alias(destination, source) and destination.resolve() != source.resolve(),
                 "the target must not be the source save")
        if self.kind == "directory":
            # A copy inside the source folder becomes one of its members and mixes the two saves.
            inside = (platform_compat.path_is_within(destination, source)
                      or platform_compat.path_is_within(destination.resolve(), source.resolve()))
            _require(not inside, "Choose an output folder outside the source save. A copy inside it would mix "
                                 "the two saves.")
        members = self.with_savegame(payload)
        _require(members[self.savegame_name] == payload
                 and verify_extra(payload, members[self.extra_name], self.sign_key),
                 "the re-signed copy does not verify")
        if self.kind == "zip" or destination.suffix.lower() == ".zip":
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in self.members:
                    archive.writestr(name, members[name])
            with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as check:
                _require({info.filename: check.read(info) for info in check.infolist() if not info.is_dir()} == members,
                         "signed-copy members differ on read-back")
            files = {destination: buffer.getvalue()}
            new_root = None
        else:
            files = {}
            for name, data in members.items():
                item = destination.joinpath(*name.split("/"))
                _require(platform_compat.path_is_within(item, destination), f"unsafe member name {name!r}")
                files[item] = data
            new_root = destination
        source_files = [source] if source.is_file() else [p for p in source.rglob("*") if p.is_file()]
        if self.kind == "loose" and source.with_name(EXTRA_NAME).is_file():
            source_files.append(source.with_name(EXTRA_NAME))
        previous = {}
        for path in files:
            _require(not any(platform_compat.paths_alias(path, item) for item in source_files),
                     f"{path} is part of the source save")
            try:
                previous[path] = writer.output_state(path)
            except writer.SaveWriterError as exc:
                raise RosterRecordError(str(exc)) from exc
            _require(overwrite or previous[path] is None, f"{path} exists")
        try:
            writer.publish_save_files(files, previous, new_root=new_root)
        except writer.SaveWriterError as exc:
            raise RosterRecordError(str(exc)) from exc
        written = str(destination)
        untouched = [name for name in self.members if name not in (self.savegame_name, self.extra_name)]
        return {"target": written, "kind": self.kind, "savegame": self.savegame_name,
                "extra": self.extra_name, "extra_sha1": members[self.extra_name].hex(),
                "members_copied_byte_for_byte": untouched, "signed": True, "signed_for": self.signer,
                "readback_verified": True}


def _member_named(members: Mapping[str, bytes], leaf: str) -> str | None:
    for name in members:
        if name.rsplit("/", 1)[-1].upper() == leaf.upper():
            return name
    return None


def _sibling_extra(savegame_name: str) -> str:
    head = savegame_name.rsplit("/", 1)
    return f"{head[0]}/{EXTRA_NAME}" if len(head) == 2 else EXTRA_NAME


def sign_save(savegame: bytes, key: bytes = SIG_KEY) -> bytes:
    """``EXTRA`` for a SAVEGAME.DAT: HMAC-SHA1(SigKey16, the whole file); ``key`` = the retail key or xbased's."""

    return hmac.new(key, savegame, hashlib.sha1).digest()


def verify_extra(savegame: bytes, extra: bytes, key: bytes = SIG_KEY) -> bool:
    return len(extra) == EXTRA_SIZE and hmac.compare_digest(sign_save(savegame, key), bytes(extra))


def signing_key(savegame: bytes, extra: bytes) -> bytes | None:
    """The key the stored EXTRA was made with (retail first, then xbased's), or None when neither verifies."""

    for _name, key in SAVE_SIGNERS:
        if verify_extra(savegame, extra, key):
            return key
    return None


def signer_name(key: bytes) -> str:
    for name, known in SAVE_SIGNERS:
        if key == known:
            return name
    raise RosterRecordError("unknown save signing key")


def load_save(path: Path | str, *, require_signature: bool = True, scheme: str = "retail",
              detect: bool = False, base_year: int = 2004, reference_year: int | None = None) -> RosterDocument:
    document = SaveContainer.load(path, require_signature=require_signature).document(
        scheme=scheme, base_year=base_year, reference_year=reference_year)
    if detect:
        document.scheme_detection = detect_scheme(document)
        document.set_scheme(str(document.scheme_detection["scheme"]))
    return document


def changed_ranges(before: bytes | bytearray, after: bytes | bytearray, *, block: int = 4096) -> list[tuple[int, int]]:
    """``[start, end)`` byte ranges where two same-length buffers differ (block-compared, then byte-exact)."""

    _require(len(before) == len(after), "the two buffers differ in length")
    out: list[tuple[int, int]] = []
    view_a, view_b = memoryview(before), memoryview(after)
    for base in range(0, len(before), block):
        end = min(base + block, len(before))
        if view_a[base:end] == view_b[base:end]:
            continue
        i = base
        while i < end:
            if before[i] != after[i]:
                j = i
                while j < end and before[j] != after[j]:
                    j += 1
                if out and out[-1][1] == i:
                    out[-1] = (out[-1][0], j)
                else:
                    out.append((i, j))
                i = j
            else:
                i += 1
    return out


def ranges_touch(ranges: Sequence[tuple[int, int]], regions: Sequence[tuple[int, int]]) -> bool:
    """Whether any of ``ranges`` overlaps any of ``regions`` (both ``[start, end)``)."""

    from bisect import bisect_left
    merged: list[list[int]] = []
    for start, end in sorted(regions):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    ends = [end for _start, end in merged]
    for start, end in ranges:
        k = bisect_left(ends, start + 1)            # the first merged region that ends after ``start``
        if k < len(merged) and merged[k][0] < end:
            return True
    return False


def save_document(document: RosterDocument, target: Path | str, *, overwrite: bool = False) -> dict[str, Any]:
    """Write an edited save-loaded document to a re-signed copy beside the original."""

    _require(document.container is not None, "this document did not come from a save container")
    assert document.container is not None
    document.check_depth_locks()
    payload = document.to_body()        # for a save-loaded document this is the whole arena
    payload, _commentary_receipt = repair_commentary_body(
        payload, base=document.base, reference_year=document.reference_year)
    _require(len(payload) == len(document.container.savegame), "the arena changed size; refusing to write")
    from .nfl2k5_practice_squad import validate_save
    if document.version in (0, 1) or any(document.reserves.values()):
        validate_save(payload)
    return document.container.write(target, payload, overwrite=overwrite)


# --------------------------------------------------------------------------------------------- edits doc
def edits_document(document: RosterDocument, *, name: str = "", author: str = "") -> dict[str, Any]:
    """A sparse, shareable record of everything changed since load (the Build & Share asset)."""

    document.check_depth_locks()
    from . import nfl2k5_practice_squad as ps
    original_reserves = document._read_reserve_lists(document.original)
    for team in document.teams:
        raw = document.original[team.offset:team.offset + TEAM_SIZE]
        old = original_reserves[team.index]
        _require(old == document.reserves[team.index],
                 "Reserve moves require a signed-save copy; Build & Share cannot represent these moves")
    edits = []
    for entry in document.diff():
        player = next(p for p in document.players if p.pool == entry["pool"] and p.index == entry["index"])
        # the identity is the name the SOURCE roster carried, so a target disc can be cross-checked
        was_first = entry["texts"]["first"][0] if "first" in entry["texts"] else player.first
        was_last = entry["texts"]["last"][0] if "last" in entry["texts"] else player.last
        item: dict[str, Any] = {"pool": entry["pool"], "index": entry["index"], "last": was_last,
                                "first": was_first,
                                "fields": {key: after for key, (_before, after) in entry["changes"].items()}}
        if entry["texts"]:
            item["names"] = {key: after for key, (_before, after) in entry["texts"].items()}
        if entry.get("membership"):
            # a moved player's depth bits are pinned even when they happen to equal the load state:
            # the replay re-ranks him on arrival, and the document, not the re-rank, must decide
            for name in ("depth_rank", "depth_side"):
                item["fields"].setdefault(name, player.record.values[name])
        # b81: a value kept in two halves travels whole. With only the changed half, "Quarterback" on the left wrist
        # became "Taped Large" on a roster whose other half differed from the one the edit was made on.
        for split in SPLIT_FIELDS:
            halves = (f"{split}_low", f"{split}_high")
            if any(half in item["fields"] for half in halves):
                for half in halves:
                    item["fields"].setdefault(half, player.record.values[half])
        if item["fields"] or item.get("names"):
            edits.append(item)
    moves = []
    for move in document.membership_changes():
        player = next(p for p in document.players if p.pool == move["pool"] and p.index == move["index"])
        # a move is stated as where the player ENDS UP (the club or the free-agent list, and the slot
        # he sits at), so a replay can rebuild it on another copy of the roster in any order
        now_clubs = [(t, s) for t, s in move["now_teams"]]
        was_clubs = [(t, s) for t, s in move["was_teams"]]
        moves.append({"pool": player.pool, "index": player.index, "first": player.first,
                      "last": player.last, "was": move["was"], "now": move["now"],
                      "from_teams": [{"team": document.teams[t].abbreviation, "team_index": t, "slot": s}
                                     for t, s in was_clubs],
                      "to_teams": [{"team": document.teams[t].abbreviation, "team_index": t, "slot": s}
                                   for t, s in now_clubs],
                      "was_free_agent": move["was_free_agent"], "free_agent": move["now_free_agent"],
                      "free_agent_slot": move["free_agent_slot"]})
    document_out = {"schema": EDITS_SCHEMA, "name": name, "author": author,
                    "source_body_sha256": hashlib.sha256(document.original).hexdigest(),
                    "players": len(document.players), "edits": edits}
    if moves:
        document_out["moves"] = moves
    specials = []
    loaded_lists, _loaded_free = document._read_lists(document.original, document.teams, document.obj_base,
                                                      document.by_offset)
    for team in document.teams:
        roles = {}
        for role, offset in SPECIAL_TEAM_OFFSETS.items():
            slot = document.body[team.offset + offset]
            if slot == document.original[team.offset + offset]:
                continue
            # b780 hunt5: a membership edit keeps each role on its player the way the game's removal handler does,
            # and the replay of the same moves does that again on any roster; only a role somebody chose is recorded
            kept = _kept_specialist_slot(document.original[team.offset + offset],
                                         loaded_lists.get(team.index, []), team.slots)
            if slot == kept or (kept is None and slot != 255 and slot >= len(team.slots)):
                continue
            if slot == 255:
                roles[role] = None
            else:
                _require(slot < len(team.slots), f"{team.display}: invalid {role} slot")
                player = document.by_offset[team.slots[slot]]
                roles[role] = {"pool": player.pool, "index": player.index,
                               "first": player.first, "last": player.last}
        if roles:
            specials.append({"team_index": team.index, "team": team.abbreviation, "roles": roles})
    if specials:
        document_out["special_teams"] = specials
    return document_out


def edits_between(base_body: bytes, patched_body: bytes, *, name: str = "") -> dict[str, Any]:
    """The roster-edits document that turns ``base_body`` into ``patched_body``.

    Share uses this to recover the edit from a patched copy when the creator no longer has the
    JSON: the document is rebuilt from the two rosters themselves."""

    document = RosterDocument(patched_body)
    document.original = bytes(base_body)
    return edits_document(document, name=name)


# b81: the names a person writes ("left_wrist", "skin", "guardian_cap") as well as the raw fields. Before, a document
# that used one lost the change with nothing but a log line.
EDITABLE_NAMES = frozenset(COMPOSITE_FIELDS) | frozenset(VIRTUAL_FIELDS) | frozenset(ABILITY_BITS)


def edits_notes(document: Mapping[str, Any]) -> list[str]:
    """What a person should know before a roster-edits document is used, one plain sentence per player and field.

    Two things: a field this Studio does not have (it is skipped), and half of a value kept in two halves (an export
    from before b81). A half cannot be repaired: it is right only on a roster that already holds the other half."""

    notes: list[str] = []
    for entry in document.get("edits") or []:
        fields = entry.get("fields") or {}
        who = (f"{entry.get('first') or ''} {entry.get('last') or ''}".strip()
               or f"{entry.get('pool', 'primary')} record {entry.get('index', '?')}")
        for name in fields:
            if name not in FIELD_BY_NAME and name not in EDITABLE_NAMES:
                notes.append(f"{who}: \"{name}\" is not a field this Studio knows, so it is skipped.")
        for split in SPLIT_FIELDS:
            if split not in fields and (f"{split}_low" in fields) != (f"{split}_high" in fields):
                notes.append(f"{who}: this file is from an older version and holds only part of the "
                             f"{split.replace('_', ' ')}. Export it again, or check this value after the build.")
    return notes


def read_edits(source: Path | str | Mapping[str, Any]) -> dict[str, Any]:
    from .nfl2k5_roster_snapshot import SCHEMA as snapshot_schema
    # utf-8-sig (b780 Q58): Windows Notepad saves a hand-edited file with a byte-order mark; plain utf-8 refused it
    # with "Unexpected UTF-8 BOM". A file without the mark reads exactly as before.
    document = source if isinstance(source, Mapping) else json.loads(Path(source).read_text(encoding="utf-8-sig"))
    _require(isinstance(document, Mapping), "a roster-edits file must be a JSON object")
    _require(str(document.get("schema")) in (EDITS_SCHEMA, snapshot_schema),
             f"unknown roster-edits schema {document.get('schema')!r}; expected {EDITS_SCHEMA}")
    edits = document.get("edits")
    _require(isinstance(edits, list), "the roster-edits document has no edits list")
    _require(isinstance(document.get("moves", []), list), "the roster-edits moves must be a list")
    _require(isinstance(document.get("special_teams", []), list),
             "the roster-edits special_teams must be a list")
    if "qb_throw_power" in document:
        from . import nfl2k5_qb_throw_power
        nfl2k5_qb_throw_power.normalise_directive(document["qb_throw_power"])
    if document.get("staff"):
        # b780 c2-staff: the coaching staff's own shape (clubs, names, created coaches); the roster checks come later
        from . import nfl2k5_coach_staff
        try:
            nfl2k5_coach_staff.normalize(document["staff"])
        except nfl2k5_coach_staff.StaffError as exc:
            raise RosterRecordError(f"Coaching staff: {exc}") from exc
    if "years_pro_convention" in document:
        # b779 fh1: a document stamped with another years pro meaning is refused, never mixed with this one
        _require(document["years_pro_convention"] == YEARS_PRO_CONVENTION,
                 f"the roster-edits document counts years pro as {document['years_pro_convention']!r}; this Studio writes "
                 f"{YEARS_PRO_CONVENTION!r} (seasons since entering the NFL). Convert it with tools/b77/b779_years_in_league.py")
    return dict(document)


def apply_special_teams(roster: RosterDocument, entries: Sequence[Mapping[str, Any]]) -> int:
    """Resolve explicit specialist identities after membership/name replay.

    These six bytes are roster indices, never player depth ranks. P and the
    on-field LS still use their positional depth lists. All entries validate
    before mutation; unknown roles, stale names and absent members refuse.
    This authors no locks: callers supply the existing player lock fields.
    """
    index = {(p.pool, p.index): p for p in roster.players}
    writes: dict[int, int] = {}
    seen = set()
    for entry in entries:
        _require(isinstance(entry, Mapping), "special team entry must be an object")
        number = entry.get("team_index")
        _require(type(number) is int and 0 <= number < len(roster.teams), "invalid special team index")
        team = roster.teams[number]
        _require(entry.get("team") == team.abbreviation, "special team abbreviation mismatch")
        _require(number not in seen, "duplicate special team entry")
        seen.add(number)
        roles = entry.get("roles")
        _require(isinstance(roles, Mapping) and bool(roles), "special team roles must be a nonempty object")
        for role, identity in roles.items():
            _require(role in SPECIAL_TEAM_OFFSETS, f"unknown special team role {role!r}")
            slot = 255
            if identity is not None:
                _require(isinstance(identity, Mapping), "specialist identity must be an object or null")
                _require(type(identity.get("index")) is int, "invalid specialist player index")
                player = index.get((identity.get("pool"), identity["index"]))
                _require(player is not None, "specialist player is absent")
                _require(identity.get("first") == player.first and identity.get("last") == player.last,
                         "specialist player name mismatch")
                _require(player.offset in team.slots, "specialist is not an active member of this team")
                slot = team.slots.index(player.offset)
            writes[team.offset + SPECIAL_TEAM_OFFSETS[role]] = slot
    for offset, slot in writes.items():
        roster.body[offset] = slot
    return len(writes)


def apply_college_aliases(roster: RosterDocument, aliases, updates) -> None:
    """Reclaim unused college labels without growing the native table or pool."""
    labels = list(roster.colleges)
    by = {(p.pool, p.index): p for p in roster.players}
    changes = {}
    for change in updates:
        key = (change["pool"], change["index"])
        player = by.get(key)
        _require(player is not None and (player.first, player.last) == (change["first"], change["last"]),
                 "college identity mismatch")
        _require(key not in changes, "duplicate college update")
        changes[key] = change["college"]
    # A slot vacated by an explicit, identity-pinned update is not a surviving
    # reference. All updates and aliases commit together in the private body.
    used = {p.college_index for p in roster.players
            if changes.get((p.pool, p.index), p.college) == p.college}
    seen = set()
    for alias in aliases:
        i = alias["index"]
        _require(type(i) is int and 0 <= i < len(labels) and i not in seen, "invalid college alias slot")
        seen.add(i)
        if labels[i] == alias["name"]:
            continue
        _require(labels[i] == alias["expected"] and i not in used, "college alias is stale or still referenced")
        name = alias["name"]
        _require(isinstance(name, str) and 0 < len(name) <= 64 and all(ord(c) >= 32 for c in name), "invalid college label")
        labels[i] = name
    pool = roster.college_pool
    _require(pool is not None, "college string pool absent")
    # UTF-16 suffix sharing keeps all labels within the original fixed span.
    # Every table entry still points at a complete NUL-terminated string.
    packed = bytearray()
    offsets = {}
    for name in sorted(set(labels), key=lambda s:(-len(s),s)):
        parent = next((s for s in offsets if s.endswith(name)), None)
        if parent is not None:
            offsets[name] = offsets[parent] + len(parent.encode("utf-16-le")) - len(name.encode("utf-16-le"))
        else:
            offsets[name] = len(packed)
            packed.extend(name.encode("utf-16-le") + b"\0\0")
    _require(len(packed) <= pool.capacity_bytes, "college aliases exceed fixed string span")
    roster.body[pool.start:pool.end] = packed + bytes(pool.capacity_bytes-len(packed))
    for i, name in enumerate(labels):
        roster.set_rel(roster.college_offsets[i], pool.start + offsets[name])
    roster.colleges = labels
    by = {(p.pool,p.index):p for p in roster.players}
    for change in updates:
        p = by.get((change["pool"], change["index"]))
        _require(p is not None and (p.first,p.last) == (change["first"],change["last"]), "college identity mismatch")
        _require(change["college"] in labels, "missing college label")
        roster.set_college(p, labels.index(change["college"]))


def apply_body(body: bytes, source: Path | str | Mapping[str, Any], *,
               scheme: str | None = None, refresh_follows: bool = False, modern_ir: bool = False) -> tuple[bytes, dict[str, Any]]:
    """Apply a roster-edits document to a ROST body; returns the new body and a receipt.

    ``scheme`` is the TARGET roster's position scheme.  It defaults to what the target's own
    records say (``detect_scheme_from_data``), and it is what stops an edit authored on a retail
    disc from writing the retired OLB code into a reclassified one: the code is mapped to the pool
    that absorbed it and the receipt's log says so, for every record it moved.
    """

    doc = read_edits(source)
    if "appearance_assets" in doc:
        from . import nfl2k5_roster_appearance_transfer as appearance
        appearance.validate_bundle(doc["appearance_assets"])
    from . import nfl2k5_roster_snapshot as snapshot
    if doc["schema"] == snapshot.SCHEMA:
        return snapshot.apply_body(body, doc, scheme=scheme)
    roster = RosterDocument(body, modern_ir=modern_ir)
    target_scheme = normalise_scheme(scheme) if scheme else str(detect_scheme_from_data(roster)["scheme"])
    roster.set_scheme(target_scheme)
    index: dict[tuple[str, int], Player] = {(p.pool, p.index): p for p in roster.players}
    log: list[str] = []
    applied = 0
    fields_written = 0
    moved = replay_moves(roster, doc.get("moves") or [], log)
    for entry in doc["edits"]:
        key = (str(entry.get("pool", "primary")), int(entry.get("index", -1)))
        player = index.get(key)
        if player is None:
            log.append(f"{key}: no such roster record")
            continue
        expected_last = str(entry.get("last", "") or "")
        if expected_last and expected_last != player.last:
            log.append(f"{key}: the record now holds {player.display!r}, the edit was made for "
                       f"{entry.get('first', '')} {expected_last}".strip())
        changed = False
        for name, value in dict(entry.get("fields") or {}).items():
            if name not in FIELD_BY_NAME and name not in EDITABLE_NAMES:
                log.append(f"{key}: unknown field {name!r}")
                continue
            if name in POINTER_FIELDS:
                log.append(f"{key}: {name} is a pointer and cannot travel between roster copies")
                continue
            if name == "position" and is_retired_position(int(value), target_scheme):
                instead = replacement_position_code(int(value), target_scheme)
                log.append(f"{key}: the edit sets "
                           f"{position_name(int(value), 'retail')} (code {value}), retired on this "
                           f"{SCHEME_TITLES[target_scheme]} roster; wrote "
                           f"{position_name(instead, target_scheme)} (code {instead}) instead")
                value = instead
            try:
                player.record.set(name, int(value))
            except RosterRecordError as exc:
                log.append(f"{key}: {exc}")
                continue
            fields_written += 1
            changed = True
        for which, text in dict(entry.get("names") or {}).items():
            try:
                if which == "college":
                    _require(text in roster.colleges, f"{text!r} is not one of this roster's colleges")
                    roster.set_college(player, roster.colleges.index(str(text)))
                else:
                    roster.set_name(player, which, str(text))
            except RosterRecordError as exc:
                log.append(f"{key} {which}: {exc}")
                continue
            fields_written += 1
            changed = True
        applied += 1 if changed else 0
    if doc.get("college_aliases") or doc.get("college_updates"):
        apply_college_aliases(roster, doc.get("college_aliases", []), doc.get("college_updates", []))
    if "free_agent_pool" in doc:
        # Explicit dated membership excludes historic/all-star aliases that also
        # occur in retail's FA pointer list. Their historic records survive.
        selected = []
        for identity in doc["free_agent_pool"]:
            player = index.get((identity["pool"], identity["index"]))
            _require(player is not None and player.offset in roster.free_agents,
                     "free-agent pool may only retain existing free-agent slots")
            _require(not player.teams and player.group == "free_agent", "free-agent pool has another owner")
            _require((player.first, player.last) == (identity["first"], identity["last"]), "free-agent identity mismatch")
            _require(player.offset not in selected, "duplicate free-agent slot")
            selected.append(player.offset)
        roster.free_agents = selected
    coach_edits = apply_coach_edits(roster.body, roster.teams, doc, log, obj_base=roster.obj_base)
    coaches = coach_edits["coach_names_written"]
    uniform_years = apply_team_uniform_years(roster.body, roster.teams, doc.get("teams") or [], log)
    # A dated refresh validates its final club chains after membership changes.
    # Alumni aliases cannot own independent locks, including on a replay after
    # one of their aliased NFL players has moved to a reserve list.
    # fx1 (review pr67 #2): the build applies a dated refresh in a later pass of its own (refresh_follows) and the
    # refresh validates the final club chains; this pass must not judge the locks on the pre-refresh membership.
    if not doc.get("roster_refresh") and not refresh_follows:
        roster.check_depth_locks()
    out = roster.to_body()
    # Resolve against the final serialized membership, including reserve repacks.
    special_count = 0
    if doc.get("special_teams"):
        final_roster = RosterDocument(out)
        special_count = apply_special_teams(final_roster, doc["special_teams"])
        out = final_roster.to_body()
    history_receipt = None
    if doc.get("franchise_history"):
        from . import nfl2k5_franchise_history
        out, history_receipt = nfl2k5_franchise_history.apply_body(out, doc["franchise_history"])
    fa_receipt = None
    if doc.get("modern_free_agents"):
        from . import nfl2k5_free_agents
        _require(doc["modern_free_agents"] == "2026-10-05", "Unknown free-agent pool version")
        out, fa_receipt = nfl2k5_free_agents.apply_body(out)
        if doc.get("restore_historic_spare_capacity"):
            _require(doc["restore_historic_spare_capacity"] is True,
                     "Historic spare capacity marker must be Boolean")
            from . import nfl2k5_spare_capacity
            out, spare_receipt = nfl2k5_spare_capacity.apply_body(out)
            fa_receipt = dict(fa_receipt, historic_spare_capacity=spare_receipt)
    refresh_receipt = None
    if doc.get("roster_refresh"):
        from . import nfl2k5_roster_refresh
        out, refresh_receipt = nfl2k5_roster_refresh.apply_body(out, doc["roster_refresh"])
        if doc.get("restore_import_floor"):
            # b775: a refresh's new identities take vacant create records; Anniversary moments and historic games
            # import two 53-player teams at once and need 106 of them (nfl2k5_spare_capacity.restore_import_floor).
            _require(doc["restore_import_floor"] is True, "Import floor marker must be Boolean")
            from . import nfl2k5_spare_capacity
            out, floor_receipt = nfl2k5_spare_capacity.restore_import_floor(out)
            refresh_receipt = dict(refresh_receipt, import_floor=floor_receipt)
    created_receipt = None
    if doc.get("created_history"):
        # b779 fh1: season history for the real players created from zero (free agents, refresh signings); after every
        # pass that creates an identity, before the honors owner appends its award words.
        from . import nfl2k5_created_history
        _require(doc["created_history"] == nfl2k5_created_history.DATA_VERSION, "Unknown created-history version")
        out, created_receipt = nfl2k5_created_history.apply_body(out, nfl2k5_created_history.load_data())
    return out, {"roster_refresh": refresh_receipt, "modern_free_agents": fa_receipt, "franchise_history": history_receipt,
                 "created_history": created_receipt, "edits": len(doc["edits"]), "players_changed": applied,
                 "fields_written": fields_written, "moves": len(doc.get("moves") or []),
                 "players_moved": moved, "coach_names_written": coaches,
                 "coach_records_written": coach_edits["coach_records_written"], "coach_staff": coach_edits["coach_staff"],
                 "team_uniform_years_written": uniform_years,
                 "special_team_slots_written": special_count, "notes": edits_notes(doc), "log": log}


def apply_final_ratings(body: bytes, entries: Sequence[Mapping[str, Any]], scheme: str | None = None,
                        modern_ir=None, absent: list[str] | None = None) -> bytes:
    """A document's ``final_ratings``: {pool, index, first, last, born [year, month, day], values{rating: 0..99}}
    written as they stand. A man is the record at ``index`` when its name and birth date agree, else the one record of
    his pool that does (the 64 MB roster holds some at other places). Unlike ``edits`` nothing is skipped quietly: a
    field that is not a rating or a name two records share is refused, and a man this roster does not hold is refused
    unless the caller collects him in ``absent`` (the 64 MB edition keeps fewer free agents)."""

    roster = RosterDocument(body, modern_ir=modern_ir)
    roster.set_scheme(normalise_scheme(scheme) if scheme else str(detect_scheme_from_data(roster)["scheme"]))

    def born(player) -> tuple:
        values = player.record.values
        return (player.record.birth_year, values["birth_month"], values["birth_day"])

    index = {(p.pool, p.index): p for p in roster.players}
    people: dict[tuple, list] = {}
    for player in roster.players:
        people.setdefault((player.pool, player.first, player.last, born(player)), []).append(player)
    for entry in entries:
        key = (entry["pool"], entry["first"], entry["last"], tuple(entry["born"]))
        player = index.get((entry["pool"], int(entry["index"])))
        if player is None or (player.pool, player.first, player.last, born(player)) != key:
            found = people.get(key, [])
            if not found and absent is not None:
                absent.append(f"{entry['first']} {entry['last']}")
                continue
            _require(len(found) == 1, f"final_ratings: {entry['first']} {entry['last']} is "
                     f"{'not on this roster' if not found else 'on it twice'}")
            player = found[0]
        for name, value in entry["values"].items():
            _require(name in RATING_BYTE_ORDER and 0 <= int(value) <= RATING_MAX,
                     f"final_ratings: {name} {value} is not a rating")
            player.record.set(name, int(value))
    return roster.to_body()


def apply_final_ratings_image(path, entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``final_ratings`` on the main roster of a disc image or pack folder (a copy), same size, read back. The build
    runs this after every roster writer (and after the QB Throw Power curve), so the values are the ones played."""

    modern_ir = image_rules(path)[1]
    absent: list[str] = []
    with _outer_image()(path, writable=True) as archive:
        entry = _entry(archive)
        before = archive.read(entry.virtual_offset, entry.size)
        _require(before[:4] == b"ROST", "the roster resource is foreign")
        after = before[:RESOURCE_HEADER_SIZE] + apply_final_ratings(before[RESOURCE_HEADER_SIZE:], entries,
                                                                    modern_ir=modern_ir, absent=absent)
        _require(len(after) == len(before), "the roster resource size changed")
        _require(archive.write(entry.virtual_offset, after) == len(after), "short write of the roster resource")
        _require(archive.read(entry.virtual_offset, entry.size) == after, "read-back of the roster differs")
    return {"status": "applied", "players": len(entries) - len(absent), "not_on_this_roster": len(absent),
            "bytes_changed": sum(x != y for x, y in zip(before, after))}


#: Team record: the year pair of uniform styles 1..14 (u16 first, u16 last), the pair Team Select's CURRENT UNIFORM
#: labels a style with (0xE3530: style 0 "Current Uniform"; a pair with first != last and last < 1900 reads
#: "%d  Alternate %d", other unequal pairs "%d - %d Uniform", equal pairs "%d Uniform"); 0xE2A90 treats a zero
#: pair as no style. The four Team Select handlers skip a zero pair (job u3s, Unicorn on the v0.5 executable), so
#: the game does not need a gapless table; the spare styles of job m1 rely on their zero pair in this roster.
TEAM_UNIFORM_YEARS = 0x15A
TEAM_UNIFORM_STYLES = 14


def apply_team_uniform_years(body: bytearray, teams: Sequence[TeamRecord], entries: Sequence[Mapping[str, Any]],
                             log: list[str]) -> int:
    """Team-record edits from a roster-edits document's ``teams`` list: {"team_index": n (the record ordinal),
    "team": retail abbreviation (a cross-check; optional), "uniform_years": {"<style 1..14>": [first, last]},
    "enable_styles": [style, ...] (optional)}.
    A style that already exists (non-zero pair) is relabelled, only to a non-zero pair. A style with a zero pair is
    written only when ``enable_styles`` names it: that makes a style selectable whose kits and Team Select art the
    disc already carries (job u3s: the retail kits past the table, the Bengals' 6 and 7 and the Jets' 7; the plan
    checks the disc, ``nfl2k5_uniform_slots.validate_plan``). Returns the pairs written (job u7: the Rams' 2026
    alternates read "2026  Alternate 1..3")."""

    written = 0
    by_index = {team.index: team for team in teams}
    for entry in entries:
        index = entry.get("team_index")
        team = by_index.get(int(index)) if isinstance(index, int) else None
        if team is None:
            log.append(f"teams: no team record {index!r}")
            continue
        expected = entry.get("team")
        if expected and expected != team.abbreviation:
            log.append(f"teams: record {team.index} is {team.abbreviation!r}, the edit names {expected!r}; skipped")
            continue
        enable = entry.get("enable_styles") or []
        if not (isinstance(enable, (list, tuple)) and all(type(s) is int and 1 <= s <= TEAM_UNIFORM_STYLES
                                                          for s in enable)):
            log.append(f"teams {team.abbreviation}: enable_styles {enable!r} is not a list of styles 1..14; skipped")
            continue
        for style_text, pair in dict(entry.get("uniform_years") or {}).items():
            style = int(style_text)
            if not 1 <= style <= TEAM_UNIFORM_STYLES or not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                log.append(f"teams {team.abbreviation}: style {style_text!r} or pair {pair!r} is not valid")
                continue
            first, last = (int(v) for v in pair)
            at = team.offset + TEAM_UNIFORM_YEARS + 4 * (style - 1)
            current = struct.unpack_from("<HH", body, at)
            if (current == (0, 0) and style not in enable) or not (0 <= first <= 0xFFFF and 0 <= last <= 0xFFFF) \
                    or (first, last) == (0, 0):
                log.append(f"teams {team.abbreviation}: style {style} is {current}; only an existing style (or one "
                           f"named in enable_styles) is written, to a non-zero pair (got {pair!r})")
                continue
            struct.pack_into("<HH", body, at, first, last)
            written += 1
    return written


#: Career numbers in a coach record (Finn's map, nfl2k5_franchise_save.COACH_FIELDS; the Coach Matchup screen shows
#: wins-losses-ties and total seasons). All unsigned 16-bit.
COACH_NUMBER_FIELDS = {"seasons_with_team": 0x1C, "total_seasons": 0x1E, "wins": 0x20, "losses": 0x22,
                       "ties": 0x24, "winning_seasons": 0x30, "super_bowls": 0x32, "playoff_wins": 0x34,
                       "playoff_losses": 0x36, "super_bowl_wins": 0x38, "super_bowl_losses": 0x3A}


def _coach_tool():
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    return importlib.import_module("nfl_coach_roster_name_workflow")


def apply_coach_names(body: bytearray, teams: Sequence[TeamRecord], entries: Sequence[Mapping[str, Any]],
                      log: list[str]) -> int:
    """Head coaches from a roster-edits document's ``coaches`` list: {"team": abbreviation, "first": text,
    "last": text, "bio": [line, line, line] (optional), "fields": {name: number} (optional: the career numbers
    the Coach Matchup screen shows, see COACH_NUMBER_FIELDS)}. Returns the coaches written.

    The 35 coach records point at 175 strings (first, last and three biography lines each) that sit back to back
    in one region of the main ROST, each referenced by exactly one pointer and by nothing else (checked here with
    the coach tool's census of every known ROST string pointer). The region is rewritten as one piece: every string
    in record order, the new names and biographies in place of the old ones (a replaced coach's retail biography
    describes the 2004 coach, so it is cleared unless the entry gives one), each pointer aimed at its string, and
    the unused tail zeroed. The region never grows; if the new text does not fit, nothing is written and the log
    says so. Coach strings are outside the player name pool, so no player edit can reuse them.

    An entry that carries none of ``first`` / ``last`` / ``bio`` / ``fields`` (only the record keys of
    ``apply_coach_records``: ratings, tendencies, announcer, height_in, weight_lb) is not a name edit: it is skipped
    here, so a record-only entry never clears the coach's biography or rewrites the string region."""

    entries = [entry for entry in entries if any(key in entry for key in ("first", "last", "bio", "fields"))]
    if not entries:
        return 0
    cw = _coach_tool()
    snapshot = bytes(body)
    tables = cw.parse_roster_body(snapshot)
    references = cw.known_string_pointer_references(snapshot, tables)
    coach_of_team = {team: coach for coach, team_list in cw.coach_team_refs(snapshot, tables).items()
                     for team in team_list}
    table = tables["coaches"]
    fields = (0x00, 0x04, 0x08, 0x0C, 0x10)
    slots: list[tuple[int, int, str]] = []          # (pointer field, current target, text)
    for index in range(table["count"]):
        record = table["offset"] + index * cw.COACH_STRIDE
        for field in fields:
            target = cw.relative_target(snapshot, record + field, f"coach {index} +0x{field:x}")
            if target is None:
                log.append(f"coach {index} +0x{field:x} has no string; coach names left as they are")
                return 0
            slots.append((record + field, target, cw.utf16z(snapshot, target, f"coach {index} +0x{field:x}")))
    ordered = sorted(slots, key=lambda slot: slot[1])
    region_start = ordered[0][1]
    cursor = region_start
    for field_offset, target, text in ordered:
        if target != cursor or references.get(target, 0) != 1:
            log.append("the coach strings are not one back-to-back region of singly referenced strings; "
                       "coach names left as they are")
            return 0
        cursor += (len(text) + 1) * 2
    region_end = cursor
    wanted: dict[int, dict[int, str]] = {}
    for entry in entries:
        key = str(entry.get("team", "") or "").strip().casefold()
        team = next((t for t in teams if t.abbreviation.casefold() == key), None)
        if team is None or team.index not in coach_of_team:
            log.append(f"coach of {entry.get('team')!r}: no such team, or the team has no coach record")
            continue
        bio = [str(line) for line in list(entry.get("bio") or [])[:3]]
        bio += [""] * (3 - len(bio))
        texts = {0x08: bio[0], 0x0C: bio[1], 0x10: bio[2]}
        for field, key in ((0x00, "first"), (0x04, "last")):
            if entry.get(key):                     # a name left out keeps the retail one
                texts[field] = str(entry[key])
        if any("\0" in text for text in texts.values()):
            log.append(f"coach of {team.abbreviation}: NUL in a name")
            return 0
        wanted[coach_of_team[team.index]] = texts
    if not wanted:
        return 0
    layout = bytearray()
    pointers: list[tuple[int, int]] = []
    for position, (field_offset, _target, text) in enumerate(slots):
        index, field = divmod(position, len(fields))
        text = wanted.get(index, {}).get(fields[field], text)
        pointers.append((field_offset, region_start + len(layout)))
        layout += text.encode("utf-16-le") + b"\0\0"
    if len(layout) > region_end - region_start:
        log.append(f"the coach strings need {len(layout)} bytes and the region holds {region_end - region_start}; "
                   "coach names left as they are")
        return 0
    numbers: list[tuple[int, int]] = []
    for entry in entries:
        key = str(entry.get("team", "") or "").strip().casefold()
        team = next((t for t in teams if t.abbreviation.casefold() == key), None)
        if team is None or team.index not in coach_of_team:
            continue
        record = table["offset"] + coach_of_team[team.index] * cw.COACH_STRIDE
        for name, value in dict(entry.get("fields") or {}).items():
            if name not in COACH_NUMBER_FIELDS or not isinstance(value, int) or not 0 <= value <= 0xFFFF:
                log.append(f"coach of {team.abbreviation}: field {name}={value!r} is not a known 16-bit coach number; "
                           "coach names left as they are")
                return 0
            numbers.append((record + COACH_NUMBER_FIELDS[name], value))
    body[region_start:region_end] = bytes(layout) + bytes(region_end - region_start - len(layout))
    for field_offset, target in pointers:
        struct.pack_into("<i", body, field_offset, target - field_offset + 1)
    for offset, value in numbers:
        struct.pack_into("<H", body, offset, value)
    # read back: every coach record resolves to the intended strings
    check = bytes(body)
    for position, (field_offset, _target, text) in enumerate(slots):
        index, field = divmod(position, len(fields))
        expect = wanted.get(index, {}).get(fields[field], text)
        got = cw.utf16z(check, cw.relative_target(check, field_offset, "coach"), "coach")
        _require(got == expect, f"coach {index} +0x{fields[field]:x} reads {got!r} after the rewrite")
    return len(wanted)


# ---------------------------------------------------------------------------------- coach records (b780 c1-coachdata)
# What a coach record holds besides his name and career numbers.  Byte map read from the retail default.xbe (the seeding
# routine FUN_002818D0, the statistics readers 0x280D10 / 0x280F30 / 0x281D90 and the commentary handler at 0x5A37D) and
# proved with the game's own code in Unicorn: tests/mod_editor/test_b780_c1_coach_records_native.py.
COACH_RECORD_SIZE = 0xA8
COACH_TABLE_COUNT = 35
COACH_HEIGHT_AT, COACH_WEIGHT_AT = 0x14, 0x16                      # u16 each: inches, pounds (no reader found in the game)
COACH_FLAGS_AT = 0x1A
COACH_FLAG_FREE, COACH_FLAG_GENERIC = 0x01, 0x02                    # free record (Create Team) / "no recorded name"
COACH_RATINGS_AT = 0x42                                             # 23 bytes, 0..99, in the order the Coach Matchup prints
COACH_RATING_NAMES = ("overall", "offense", "rush_for", "pass_for", "defense", "pass_rush", "pass_coverage",
                      "qb", "rb", "te", "wr", "ol", "dl", "lb", "db", "special_teams", "professionalism",
                      "preparation", "conditioning", "motivation", "leadership", "discipline", "respect")
#: The play-calling tendency block (+0x59..+0xA7).  FUN_002818D0 copies it into the CPU's 216-byte decision statistics when
#: a game starts (and the coach_ai profile of a 2026 club then overwrites only the first 100 of those bytes), so it is
#: the starting tendency of every side that has no 2026 profile.  name -> (record offset, values, kind): "percent" values
#: are 0..100 each, "share" values are a distribution that sums to 100.
COACH_TENDENCY_GROUPS: dict[str, tuple[int, int, str]] = {
    "run_share": (0x59, 1, "percent"),                 # percent of calls that are runs (the rest are passes)
    "run_by_score": (0x5A, 6, "percent"),              # run percent: lead 1-7, lead 8-14, lead 15+, trail 1-7, trail 8+, tied
    "run_redzone": (0x60, 1, "percent"),               # run percent inside the opponent 20
    "run_by_down_distance": (0x61, 16, "percent"),     # run percent: downs 1..4 (rows) x to-go <=2, 3-7, 8-10, 11+ (columns)
    "run_lane": (0x7E, 5, "share"),                    # run lanes: left outside, left inside, middle, right inside, right outside
    "formation_run": (0x83, 5, "share"),               # formation class of a run call: gun, split backs, I form, one back, empty
    "formation_pass": (0x88, 5, "share"),              # formation class of a pass call (same five classes)
    "personnel_run": (0x8D, 11, "share"),              # personnel package of a run call, by playbook category code 0..10
    "personnel_pass": (0x98, 11, "share"),             # personnel package of a pass call (codes: 0 Jacks 2RB 3TE, 1 Jumbo 1RB 3TE 1WR,
                                                       # 2 Jokers 2RB 2TE 1WR, 3 Ace 1RB 2TE 2WR, 4 Pro 2RB 1TE 2WR, 5 Pistol 11p,
                                                       # 6 Kings 1RB 1TE 3WR, 7 Queens 2RB 3WR, 9 Flush 1RB 4WR, 10 5 Wide; 8 unused)
    "no_huddle": (0xA5, 1, "percent"),                 # hurry-up roll, percent of eligible snaps (a run of 3 to 5 follows)
}
COACH_RECORD_KEYS = ("ratings", "tendencies", "announcer", "height_in", "weight_lb")
COACH_ANNOUNCER = {"generic": True, "named": False}


def plan_coach_record(entry: Mapping[str, Any]) -> tuple[dict[int, bytes], bool | None]:
    """Validate one ``coaches`` entry's record fields and return ({record offset: bytes}, generic announcer or None).

    Pure: nothing is read or written.  Every problem raises RosterRecordError naming the field, so a bad entry is
    refused whole (never half-written)."""

    writes: dict[int, bytes] = {}
    ratings = entry.get("ratings")
    if ratings is not None:
        _require(isinstance(ratings, Mapping), "ratings must be an object of rating name -> number")
        for name, value in ratings.items():
            _require(name in COACH_RATING_NAMES, f"unknown coach rating {name!r}; known: {', '.join(COACH_RATING_NAMES)}")
            _require(type(value) is int and 0 <= value <= 99, f"rating {name}={value!r} is not a whole number 0..99")
            writes[COACH_RATINGS_AT + COACH_RATING_NAMES.index(name)] = bytes((value,))
    tendencies = entry.get("tendencies")
    if tendencies is not None:
        _require(isinstance(tendencies, Mapping), "tendencies must be an object of group name -> numbers")
        for name, value in tendencies.items():
            _require(name in COACH_TENDENCY_GROUPS,
                     f"unknown tendency group {name!r}; known: {', '.join(COACH_TENDENCY_GROUPS)}")
            at, count, kind = COACH_TENDENCY_GROUPS[name]
            values = [value] if count == 1 and type(value) is int else value
            _require(isinstance(values, (list, tuple)) and len(values) == count,
                     f"tendency {name} needs {count} number(s), got {value!r}")
            _require(all(type(v) is int and 0 <= v <= 100 for v in values),
                     f"tendency {name} values must be whole numbers 0..100, got {list(values)!r}")
            if kind == "share":
                _require(sum(values) == 100, f"tendency {name} is a distribution and must add up to 100, got {sum(values)}")
            writes[at] = bytes(values)
    height, weight = entry.get("height_in"), entry.get("weight_lb")
    if height is not None:
        _require(type(height) is int and 48 <= height <= 96, f"height_in {height!r} is not whole inches 48..96")
        writes[COACH_HEIGHT_AT] = struct.pack("<H", height)
    if weight is not None:
        _require(type(weight) is int and 100 <= weight <= 450, f"weight_lb {weight!r} is not whole pounds 100..450")
        writes[COACH_WEIGHT_AT] = struct.pack("<H", weight)
    announcer = entry.get("announcer")
    generic = None
    if announcer is not None:
        _require(announcer in COACH_ANNOUNCER, f"announcer {announcer!r} is not 'generic' or 'named'")
        generic = COACH_ANNOUNCER[announcer]
    return writes, generic


def apply_coach_records(body: bytearray, teams: Sequence[TeamRecord], entries: Sequence[Mapping[str, Any]],
                        log: list[str], *, obj_base: int | None = None) -> int:
    """Write the record fields of a roster-edits document's ``coaches`` entries into ``body`` (the same shape as
    ``apply_coach_names``, which it follows): ``ratings`` {name: 0..99}, ``tendencies`` {group: number(s)}
    (COACH_TENDENCY_GROUPS), ``announcer`` "generic" | "named", ``height_in`` and ``weight_lb``.  Returns the coach
    records written.  ``obj_base`` is the roster object's virtual base (``RosterDocument.obj_base``); a disc body has it
    at 0 and finds it itself, a save arena passes it.

    Fixed-span writes only: every byte it may touch is named by the plan, the coach table is located through the
    roster object (retail, grown and save-arena rosters alike) and checked (35 records of 0xA8 bytes inside the body,
    the team's coach pointer on a record boundary, the record not a free Create Team record), and after the write the
    whole body is compared with its snapshot: a byte outside the planned spans is a bug and raises.  A bad entry is
    logged with its team and reason and skipped whole; the other entries still land."""

    wanted = [entry for entry in entries if any(key in entry for key in COACH_RECORD_KEYS)]
    if not wanted:
        return 0
    try:
        if obj_base is None:
            root = 0x14 + struct.unpack_from("<i", body, 0x14)[0] - 1
            obj_base = root - OBJ_OFF
        field = obj_base + OBJ_OFF + 0x34
        pointer = struct.unpack_from("<i", body, field)[0]
        table = None if pointer == 0 else field + pointer - 1
        count = struct.unpack_from("<I", body, obj_base + OBJ_OFF + 0x30)[0]
    except struct.error:
        log.append("coach records: the roster object cannot be read; coach ratings, tendencies and flags left as they are")
        return 0
    if table is None or count != COACH_TABLE_COUNT or table + count * COACH_RECORD_SIZE > len(body):
        log.append(f"coach records: the coach table is not the supported {COACH_TABLE_COUNT} records of "
                   f"0x{COACH_RECORD_SIZE:X} bytes (count {count}); coach ratings, tendencies and flags left as they are")
        return 0
    table_end = table + count * COACH_RECORD_SIZE
    plans: dict[int, tuple[dict[int, bytes], bool | None, str]] = {}
    for entry in wanted:
        label = str(entry.get("team", "") or "").strip()
        team = next((t for t in teams if t.abbreviation.casefold() == label.casefold()), None)
        if team is None or team.coach_offset is None:
            log.append(f"coach records of {label!r}: no such team, or the team has no coach record; skipped")
            continue
        at = team.coach_offset
        if not (table <= at < table_end and (at - table) % COACH_RECORD_SIZE == 0):
            log.append(f"coach records of {team.abbreviation}: the team's coach pointer is not a coach record; skipped")
            continue
        try:
            writes, generic = plan_coach_record(entry)
        except RosterRecordError as exc:
            log.append(f"coach records of {team.abbreviation}: {exc}; skipped")
            continue
        if body[at + COACH_FLAGS_AT] & COACH_FLAG_FREE:
            log.append(f"coach records of {team.abbreviation}: the record is a free Create Team record; skipped")
            continue
        index = (at - table) // COACH_RECORD_SIZE
        if index in plans and plans[index][:2] != (writes, generic):
            log.append(f"coach records of {team.abbreviation}: two entries give coach record {index} different values; "
                       f"both skipped")
            plans[index] = ({}, None, "conflict")
            continue
        plans.setdefault(index, (writes, generic, team.abbreviation))
    plans = {index: plan for index, plan in plans.items() if plan[2] != "conflict"}
    if not plans:
        return 0
    snapshot = bytes(body)
    allowed: list[tuple[int, int]] = []
    for index, (writes, generic, _label) in plans.items():
        record = table + index * COACH_RECORD_SIZE
        for rel, data in writes.items():
            body[record + rel: record + rel + len(data)] = data
            allowed.append((record + rel, record + rel + len(data)))
        if generic is not None:
            flags = body[record + COACH_FLAGS_AT]
            body[record + COACH_FLAGS_AT] = (flags | COACH_FLAG_GENERIC) if generic else (flags & ~COACH_FLAG_GENERIC & 0xFF)
            allowed.append((record + COACH_FLAGS_AT, record + COACH_FLAGS_AT + 1))
    # nothing outside the planned spans may have moved: compare the whole body with its snapshot
    cursor = 0
    for start, end in sorted(allowed):
        _require(body[cursor:start] == snapshot[cursor:start], "coach records: a byte outside the planned spans changed")
        cursor = max(cursor, end)
    _require(body[cursor:] == snapshot[cursor:], "coach records: a byte outside the planned spans changed")
    # read back: every planned byte reads as planned, the free flag is still clear
    for index, (writes, generic, label) in plans.items():
        record = table + index * COACH_RECORD_SIZE
        for rel, data in writes.items():
            _require(bytes(body[record + rel: record + rel + len(data)]) == data,
                     f"coach records of {label}: +0x{rel:X} reads back differently after the write")
        flags = body[record + COACH_FLAGS_AT]
        _require(not flags & COACH_FLAG_FREE and (generic is None or bool(flags & COACH_FLAG_GENERIC) == generic),
                 f"coach records of {label}: the flags read back as 0x{flags:02X}")
    return len(plans)


def apply_coach_edits(body: bytearray, teams: Sequence[TeamRecord], document: Mapping[str, Any],
                      log: list[str], *, obj_base: int | None = None) -> dict[str, Any]:
    """Every coach edit of a roster-edits document, in the build's order (b780): the ``coaches`` names, biographies and
    career numbers by club, then the per-club coach records (c1-coachdata's ``apply_coach_records`` belongs HERE, with
    ``obj_base``), then the coaching ``staff`` (head coach moves and created coaches, ``nfl2k5_coach_staff``), whose
    content moves carry what the earlier writers put in each record. The build and
    ``nfl2k5_coach_ai.roster_readiness`` both call this, so the readiness check sees the roster the build writes."""

    names = apply_coach_names(body, teams, document.get("coaches") or [], log)
    records = None
    # c1-coachdata (b780): the per-club ratings, tendencies and announcer flag of the same ``coaches`` entries. Looked up
    # here so that, once that job's writer is in this module, it runs BEFORE the staff and a moved coach carries it;
    # apply_body must not call it a second time after this function (it would write the old club's data onto him).
    records_writer = globals().get("apply_coach_records")
    if records_writer is not None and document.get("coaches"):
        records = records_writer(body, teams, document["coaches"], log, obj_base=obj_base)
    staff = None
    if document.get("staff"):
        from . import nfl2k5_coach_staff
        staff = nfl2k5_coach_staff.apply_to_body(body, teams, document["staff"], log)
    return {"coach_names_written": names, "coach_records_written": records, "coach_staff": staff}


def _resolve_team(roster: RosterDocument, entry: Mapping[str, Any]) -> int | None:
    """A move's team by abbreviation first (the identity people read), then by index."""

    wanted = str(entry.get("team", "") or "").strip().casefold()
    if wanted:
        for team in roster.teams:
            if team.abbreviation.casefold() == wanted:
                return team.index
    index = entry.get("team_index")
    if isinstance(index, int) and 0 <= index < len(roster.teams):
        return index
    return None


def replay_moves(roster: RosterDocument, moves: Sequence[Mapping[str, Any]], log: list[str]) -> int:
    """Rebuild the team / free-agent membership a document describes, as one transaction.

    Every mover is detached from the lists first and attached to the destination lists second, so
    a swap between two full teams and a chain of moves both land; then the END STATE is checked
    against the rules (42 minimum, active/reserve capacity, no player on two clubs, free-agent capacity). If it
    fails, the lists go back to what the target roster had and the reason is logged -- the fields
    are still applied.  Returns the number of players moved."""

    if not moves:
        return 0
    snapshot = roster.membership_snapshot()
    # b780 hunt5: who holds each specialist role before the transaction (see the end of phase 2)
    roles_before = roster.specialist_snapshot()
    by_key = {(p.pool, p.index): p for p in roster.players}
    movers: list[tuple[Player, Mapping[str, Any]]] = []
    for entry in moves:
        key = (str(entry.get("pool", "primary")), int(entry.get("index", -1)))
        player = by_key.get(key)
        if player is None:
            log.append(f"{key}: no such roster record (move skipped)")
            continue
        expected_last = str(entry.get("last", "") or "")
        if expected_last and expected_last != player.last:
            log.append(f"{key}: the record now holds {player.display!r}, the move was made for "
                       f"{entry.get('first', '')} {expected_last}".strip())
        if roster.is_draft_class(player):
            log.append(f"{key}: {MSG_DRAFT_CLASS} {DRAFT_CLASS_WHY} (move skipped)")
            continue
        if key in roster.reserve_owner:
            log.append(f"{key}: reserve moves require a signed-save copy (move skipped)")
            continue
        movers.append((player, entry))
    original_clubs = {player.offset: roster.club_of(player) for player, _ in movers}
    # phase 1: detach every mover from every team list, and from the free-agent list only when
    # the document says he stops being one (a free agent who stays one keeps his place in the list)
    for player, entry in movers:
        for team_index in list(player.teams):
            roster._detach(player, team_index)
        if not entry.get("free_agent") and player.offset in roster.free_agents:
            roster.free_agents.remove(player.offset)
    # phase 2: attach at the recorded destinations (lowest slot first so the recorded slots hold)
    placements: list[tuple[int, int, Player]] = []
    free_placements: list[tuple[int, Player]] = []
    for player, entry in movers:
        for target in entry.get("to_teams") or []:
            team_index = _resolve_team(roster, target)
            if team_index is None:
                log.append(f"{player.display}: no team {target.get('team')!r} on this roster; he is "
                           "left as a free agent")
                if player.offset not in roster.free_agents:
                    free_placements.append((10 ** 6, player))
                continue
            placements.append((int(target.get("slot", 10 ** 6)), team_index, player))
        if entry.get("free_agent") and player.offset not in roster.free_agents:
            slot = entry.get("free_agent_slot")
            free_placements.append((int(slot) if isinstance(slot, int) else 10 ** 6, player))
    for slot, player in sorted(free_placements, key=lambda item: item[0]):
        if player.offset not in roster.free_agents:
            roster.free_agents.insert(max(0, min(slot, len(roster.free_agents))), player.offset)
    new_clubs = {p.offset: t for _, t, p in placements if roster.teams[t].is_club}
    for slot, team_index, player in sorted(placements, key=lambda item: (item[0], item[1])):
        if player.offset in roster.teams[team_index].slots:
            continue
        if len(roster.teams[team_index].slots) >= TEAM_SLOTS:
            log.append(f"{player.display}: {roster.teams[team_index].display} has no free pointer slot")
            continue
        roster._attach(player, team_index, slot)
        club = new_clubs.get(player.offset)
        if ((club == team_index and club != original_clubs[player.offset]) or
                (club is None and original_clubs[player.offset] is None and not roster.is_free_agent(player))):
            roster._rerank(player, team_index)
    roster._reindex_membership()
    for player, _entry in movers:
        club = roster.club_of(player)
        if club == original_clubs[player.offset] and (club is not None or roster.is_free_agent(player)):
            player.record.values["unknown_52"] = snapshot["depth_locks"][player.offset]
            player.record.values["depth_rank"], player.record.values["depth_side"] = snapshot["depth"][player.offset]
    # Phase 1 takes each mover off every list he is on and phase 2 puts him back where the document says, so a
    # player who stays on a team (an all-star squad beside his new club) is detached and attached again there.
    # Each role ends on the player who held it before the transaction (0xFF if he left that list): the game's
    # removal rule 0xC3A90 for a departure, and no change for a player who only went out and back in.
    roster.keep_specialists_on_players(roles_before)
    # phase 3: the end state must obey the rules the editor enforced when the document was made --
    # relative to what the target roster already had, so a club that was under 42 before the moves
    # is only a problem if the moves took it lower. The current codec owns the active/reserve cap.
    problems: list[str] = []
    before_counts = {index: len(slots) for index, slots in snapshot["teams"].items()}
    touched = {t for _s, t, _p in placements}
    for player, entry in movers:
        touched.update(t for t in (_resolve_team(roster, x) for x in entry.get("from_teams") or [])
                       if t is not None)
    for team_index in sorted(touched):
        team = roster.teams[team_index]
        now, before = len(team.slots), before_counts.get(team_index, 0)
        if not team.clean_parse:
            problems.append(f"{team.display} did not parse cleanly")
        active = roster.active_count(team_index)
        prior_active = roster.active_count(team_index, snapshot["teams"].get(team_index, ()))
        if team.is_club and 0 < active < TEAM_MIN_PLAYERS and active < prior_active:
            problems.append(f"{team.display} would drop to {active} players (minimum {TEAM_MIN_PLAYERS})")
        limit = roster.membership_limit(team_index)
        if now > limit and now > before:
            problems.append(f"{team.display} would grow to {now} players (cap {limit}, including reserve storage)")
        if roster.modern_ir and active > max(prior_active, roster.active_limit(team_index)):
            problems.append(f"{team.display} would grow to {active} active players (cap {roster.active_limit(team_index)})")
        if now > TEAM_SLOTS:
            problems.append(f"{team.display} would need {now} pointer slots (the record holds {TEAM_SLOTS})")
    for player, _entry in movers:
        if len([t for t in player.teams if roster.teams[t].is_club]) > 1:
            problems.append(f"{player.display} would be on two clubs")
    if len(roster.free_agents) > roster.free_agent_capacity:
        problems.append(f"the free-agent list would hold {len(roster.free_agents)} of {roster.free_agent_capacity}")
    if problems:
        roster.restore_membership(snapshot)
        log.append("moves skipped, the roster would break the rules: " + "; ".join(sorted(set(problems))))
        return 0
    return len(movers)


def apply(path: Path | str, source: Path | str | Mapping[str, Any], *,
          progress: Callable[[str], None] | None = None,
          scheme: str | None = None, refresh_follows: bool = False) -> dict[str, Any]:
    """Write a roster-edits document into the main roster of the disc image at ``path`` (a COPY).

    ``scheme`` is the target disc's position scheme; ``None`` reads it off the target's records.
    """

    say = progress or (lambda _m: None)
    edits = read_edits(source)
    with _outer_image()(path, writable=True) as archive:
        entry = _entry(archive)
        before = archive.read(entry.virtual_offset, entry.size)
        state = resource_status(before)
        _require(state in ("retail", "edited"), f"the roster resource is {state}; refusing")
        say("Applying the roster edits")
        modern_ir = bool(edits.get("moves")) and image_rules(path)[1]
        body, receipt = apply_body(before[RESOURCE_HEADER_SIZE:], edits, scheme=scheme,
                                   refresh_follows=refresh_follows, modern_ir=modern_ir)
        body, commentary_receipt = repair_commentary_body(body)
        receipt["commentary"] = {k: v for k, v in commentary_receipt.items() if k != "edits"}
        # b778 fr1: the last word on the main roster: no player leaves without a college record (a null word
        # stops the Franchise Contracts / Free Agents screens on that player). Only null words change.
        from . import nfl2k5_college_check
        body, receipt["college_null_repair"] = nfl2k5_college_check.heal_null_references(body, source="main roster")
        replacement = before[:RESOURCE_HEADER_SIZE] + body
        from . import nfl2k5_college_refs
        nfl2k5_college_refs.verify_table_edit(archive, before[RESOURCE_HEADER_SIZE:], body)
        appearance_writes = []
        if "appearance_assets" in edits:
            from . import nfl2k5_roster_appearance_transfer as appearance
            appearance_writes = appearance.prepare_writes(archive, edits["appearance_assets"], body)
        if replacement == before and not appearance_writes:
            return {"status": state, "already_applied": True, "outer_index": ROST_OUTER_INDEX, **receipt}
        if replacement != before:
            say("Writing the edited roster")
            count = archive.write(entry.virtual_offset, replacement)
            _require(count == len(replacement), "short write of the roster resource")
            _require(archive.read(entry.virtual_offset, entry.size) == replacement,
                     "read-back of the roster resource differs")
        if appearance_writes:
            say("Writing the roster's faces and portraits")
            receipt["appearance_resources"] = appearance.apply_writes(archive, appearance_writes)
    return {"status": resource_status(replacement), "outer_index": ROST_OUTER_INDEX,
            "virtual_offset": f"0x{entry.virtual_offset:x}", **receipt}


# --------------------------------------------------------------------------------------------- CSV twin
CSV_IDENTITY = ("pool", "index", "team", "first", "last", "position", "jersey", "years_pro",
                "height", "weight", "hand", "college", "birth_date", "pbp_id", "photo_id",
                "contract_value", "contract_type", "contract_bonus", "contract_length",
                "contract_remaining", "skin", "face", "body", "dreads", "eye_black", "helmet",
                "face_mask", "face_shield", "mouthpiece", "turtleneck", "sleeves", "neck_roll",
                "left_glove", "right_glove", "left_wrist", "right_wrist", "left_elbow",
                "right_elbow", "left_shoe", "right_shoe", "depth_rank", "depth_side", "player_type")
CSV_LOCK_COLUMNS = tuple("lock_" + role for role in ("rank", "side", "kr1", "kr2", "pr"))
CSV_COLUMNS = (CSV_IDENTITY + RATING_BYTE_ORDER + tuple(ABILITY_BITS) +
               ("guardian_cap", "ability_tier", "birth_month", "birth_day", "birth_year",
                "power_run_style_bucket", "throw_style") + CSV_LOCK_COLUMNS
               + ("hair_style",  # b775-hs1: last, so earlier columns keep their places
                  "left_arm_sleeve", "right_arm_sleeve", "arm_sleeve_colour", "white_gloves"))
CSV_TEXT_COLUMNS = frozenset({"team", "first", "last", "college", "birth_date"})
CSV_HELP = (
    "CSV uses pool + index from the loaded roster; keep both columns. Import previews every changed "
    "field and refused row before applying valid rows as one Undo action. Positions use this roster's "
    "selected scheme. Height is inches, weight is pounds, contract value is in $10,000 units. "
    "UTF-8, comma separated. Text starting with a digit, apostrophe or spreadsheet formula character "
    "gets a protective apostrophe, removed on import; this preserves leading zeros and long numeric "
    "names without formulas. Excel may display that apostrophe. Numeric fields are small whole numbers "
    "without significant leading zeros; pointers and long numeric identifiers are never exported. "
    "For Excel use Data > From Text/CSV, UTF-8, and Text for names, college and birth_date. "
    "Conflicting edits to a raw field and its style/date view refuse the row. "
    "depth_rank and depth_side are the depth chart rows the game uses (0 = starter): a changed row seats the "
    "player there on his club, the others in that position keep their order below him, and the moved players "
    "are locked to their rows (a lock column in the same row wins). "
    "CSV files exported by Bad_AL's NFL2K5Tool also import directly; rows are matched by team "
    "and name, with position and jersey as tie-breakers. By default only its 27 rating columns "
    "are applied; its position, jersey, appearance, equipment and bio columns are ignored and "
    "counted in the preview. Tick 'Also import appearance and bio columns' in the preview to "
    "import the rest. "
    "Your source is unchanged; use the page's copy or saved-edits action after review."
)
CSV_MAX_BYTES = 16 * 1024 * 1024


def _csv_protect(value: Any) -> Any:
    if isinstance(value, str) and value and (value[0] in "'=+-@\t\r\n" or value[0].isdigit()):
        return "'" + value
    return value


def _csv_unprotect(value: str) -> str:
    return value[1:] if value.startswith("'") else value
CSV_READ_ONLY = frozenset({"pool", "index"})
FREE_AGENT_CSV_WORDS = frozenset({"free_agent", "free agents", "free agent", "fa"})


def _csv_row(document: RosterDocument, player: Player) -> dict[str, Any]:
    record = player.record
    birth = record.birth_date
    row: dict[str, Any] = {
        "pool": player.pool, "index": player.index,
        "team": (f"reserve:{document.teams[document.reserve_owner[player.pool, player.index]].abbreviation}"
                 if (player.pool, player.index) in document.reserve_owner else
                 document.teams[player.teams[0]].abbreviation if player.teams else player.group),
        "first": player.first, "last": player.last, "position": record.position_name,
        "jersey": record.values["jersey"], "years_pro": record.values["years_pro"],
        "height": record.values["height"], "weight": record.weight,
        "hand": HANDS[record.values["hand"]], "college": player.college,
        "birth_date": birth.isoformat() if birth else "",
        "pbp_id": record.values["pbp_id"], "photo_id": record.values["photo_id"],
        "contract_value": record.values["contract_value"],
        "contract_type": CONTRACT_TYPES[record.values["contract_type"]] if record.values["contract_type"] < len(CONTRACT_TYPES) else record.values["contract_type"],
        "contract_bonus": CONTRACT_BONUSES[record.values["contract_bonus"]] if record.values["contract_bonus"] < len(CONTRACT_BONUSES) else record.values["contract_bonus"],
        "contract_length": record.values["contract_length"],
        "contract_remaining": record.values["contract_remaining"],
        "skin": record.skin, "face": record.values["face"],
        "body": BODIES[record.values["body"]], "dreads": YES_NO[record.values["dreads"]],
        "hair_style": HAIR_STYLES[record.values["hair_style"]],
        "eye_black": YES_NO[record.values["eye_black"]], "helmet": HELMETS[record.values["helmet"]],
        "face_mask": record.values["face_mask"],
        "face_shield": FACE_SHIELDS[record.values["face_shield"]] if record.values["face_shield"] < len(FACE_SHIELDS) else record.values["face_shield"],
        "mouthpiece": YES_NO[record.values["mouthpiece"]],
        "turtleneck": TURTLENECKS[record.values["turtleneck"]], "sleeves": SLEEVES[record.values["sleeves"]],
        "neck_roll": NECK_ROLLS[record.values["neck_roll"]] if record.values["neck_roll"] < len(NECK_ROLLS) else record.values["neck_roll"],
        "left_glove": record.left_glove, "right_glove": record.values["right_glove"],
        "left_wrist": record.left_wrist, "right_wrist": record.values["right_wrist"],
        "left_elbow": record.left_elbow, "right_elbow": record.values["right_elbow"],
        "left_shoe": record.values["left_shoe"], "right_shoe": record.values["right_shoe"],
        "depth_rank": record.values["depth_rank"], "depth_side": record.values["depth_side"],
        "player_type": record.values["player_type"],
    }
    row.update({name: int(value) for name, value in record.abilities.items()})
    row["guardian_cap"] = int(record.guardian_cap)
    row.update({name: record.get(name) for name in ARM_SLEEVE_BITS})
    row["ability_tier"] = record.ability_tier
    row.update(record.ratings())
    for name in ("birth_month", "birth_day", "birth_year", "power_run_style_bucket", "throw_style"):
        row[name] = record.get(name)
    row.update({"lock_" + role: int(value) for role, value in record.depth_locks.items()})
    return row


def export_csv(document: RosterDocument, players: Sequence[Player] | None = None, *,
               delimiter: str = ",") -> str:
    """Export exact player identities and every card field in the loaded scheme.

    Text cells vulnerable to spreadsheet coercion/formulas carry an apostrophe.
    No formula wrappers are emitted. See CSV_HELP for Excel import instructions.
    """

    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(CSV_COLUMNS), delimiter=delimiter,
                            lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    for player in (players if players is not None else document.players):
        row = _csv_row(document, player)
        writer.writerow({key: _csv_protect(value) if key in CSV_TEXT_COLUMNS else value
                         for key, value in row.items()})
    return stream.getvalue()


def _enum_value(name: str, text: str) -> int:
    table = ENUMS.get(name)
    value = str(text).strip()
    if table is not None:
        folded = value.casefold()
        for index, label in enumerate(table):
            if label.casefold() == folded:
                return index
        if name == "position" and value.upper() in POSITION_CODE_BY_TEXT:
            # every scheme's names resolve, so "OLB", "ILB", "LB", "DE", "EDGE" and "RB" all read
            return POSITION_CODE_BY_TEXT[value.upper()]
    _require(value.lstrip("-").isdigit(), f"{name}: {text!r} is not one of {table or 'the accepted values'}")
    return int(value)


# ------------------------------------------------------------------- NFL2K5Tool twin
# Bad_AL's NFL2K5Tool exports its text box as "csv": a "#Position,fname,lname,..." header, then a
# "Team = 49ers    Players:53" section line before each club's player rows.  The names and the
# appearance spelling below come from its enum definitions and GetPlayerData, not from a guess:
# https://github.com/BAD-AL/NFL2K5Tool/blob/master/EnumDefinitions.cs
# https://github.com/BAD-AL/NFL2K5Tool/blob/master/GamesaveTool.cs
NFL2K5TOOL_CSV = "nfl2k5tool"
STUDIO_CSV = "studio"

NFL2K5TOOL_COLUMNS: dict[str, str] = {
    "position": "position", "jerseynumber": "jersey",
    "speed": "speed", "agility": "agility", "strength": "strength", "jumping": "jumping",
    "coverage": "coverage", "passrush": "pass_rush", "runcoverage": "run_coverage",
    "passblocking": "pass_blocking", "runblocking": "run_blocking", "catch": "catch",
    "runroute": "run_route", "breaktackle": "break_tackle", "holdontoball": "hold_onto_ball",
    "powerrunstyle": "power_run_style", "passaccuracy": "pass_accuracy",
    "passarmstrength": "pass_arm_strength", "passreadcoverage": "pass_read_coverage",
    "tackle": "tackle", "kickpower": "kick_power", "kickaccuracy": "kick_accuracy",
    "stamina": "stamina", "durability": "durability", "leadership": "leadership",
    "scramble": "scramble", "composure": "composure", "consistency": "consistency",
    "aggressiveness": "aggressiveness", "college": "college", "dob": "birth_date",
    "pbp": "pbp_id", "photo": "photo_id", "yearspro": "years_pro", "hand": "hand",
    "weight": "weight", "height": "height", "bodytype": "body", "skin": "skin",
    "face": "face", "dreads": "dreads", "helmet": "helmet", "facemask": "face_mask",
    "visor": "face_shield", "eyeblack": "eye_black", "mouthpiece": "mouthpiece",
    "leftglove": "left_glove", "rightglove": "right_glove", "leftwrist": "left_wrist",
    "rightwrist": "right_wrist", "leftelbow": "left_elbow", "rightelbow": "right_elbow",
    "sleeves": "sleeves", "leftshoe": "left_shoe", "rightshoe": "right_shoe",
    "neckroll": "neck_roll", "turtleneck": "turtleneck",
}
NFL2K5TOOL_HEADER_ALIASES = {
    "firstname": "fname", "lastname": "lname",
    "number": "jerseynumber", "jersey": "jerseynumber",
    "birthdate": "dob", "dateofbirth": "dob", "stamana": "stamina",
}
NFL2K5TOOL_IDENTITY_COLUMNS = frozenset({"fname", "lname", "team"})
NFL2K5TOOL_UNSUPPORTED_COLUMNS = {"depth": "the tool's Depth byte has no Studio CSV field"}
# The tool's 27 PlayerOffsets ratings, including PowerRunStyle.  Everything else it can write --
# position, jersey number, college, dates, ids, body and equipment -- is ignored unless the caller
# explicitly opts in, so a ratings sheet made for another roster cannot silently overwrite this
# roster's look or identity.  Names are the tool's own header key names, lowercased.
NFL2K5TOOL_RATING_COLUMNS = frozenset({
    "speed", "agility", "strength", "jumping", "coverage", "passrush", "runcoverage",
    "passblocking", "runblocking", "catch", "runroute", "breaktackle", "holdontoball",
    "powerrunstyle", "passaccuracy", "passarmstrength", "passreadcoverage", "tackle",
    "kickpower", "kickaccuracy", "stamina", "durability", "leadership", "scramble",
    "composure", "consistency", "aggressiveness",
})
NFL2K5TOOL_NON_RATING_COLUMNS = frozenset(NFL2K5TOOL_COLUMNS) - NFL2K5TOOL_RATING_COLUMNS


def _csv_key(value: Any) -> str:
    return "".join(ch for ch in str(value).casefold() if ch.isalnum())


def _nfl2k5tool_label(text: str, labels: Sequence[str], name: str) -> str:
    wanted = _csv_key(text)
    for label in labels:
        if _csv_key(label) == wanted:
            return label
    raise ValueError(f"{text!r} is not one of the {name} values")


def _nfl2k5tool_number(text: str) -> str:
    try:
        return str(int(str(text).strip()))
    except ValueError as exc:
        raise ValueError(f"{text!r} is not a whole number") from exc


def _nfl2k5tool_height(text: str) -> str:
    value = str(text).strip().rstrip('"')
    if "'" in value:
        feet, inches = value.split("'", 1)
        if feet.strip().isdigit() and inches.strip().isdigit():
            return str(int(feet) * 12 + int(inches))
    return _nfl2k5tool_number(value)


def _nfl2k5tool_date(text: str) -> str:
    value = str(text).strip()
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y"):
        try:
            return dt.datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"{text!r} is not a date like 3/26/1976")


def _nfl2k5tool_power_style(text: str) -> str:
    key = _csv_key(text)
    names = ("finesse", "balanced", "power")
    if key in names:
        return str(POWER_RUN_STYLE_VALUES[names.index(key)])
    return _nfl2k5tool_number(text)


def _nfl2k5tool_shoe(text: str) -> str:
    key = _csv_key(text)
    if key.startswith("shoe") and key[4:].isdigit():
        text = "Style " + key[4:]
    return _nfl2k5tool_label(text, SHOES, "shoe")


def _nfl2k5tool_face(text: str) -> str | None:
    key = _csv_key(text)
    named = key.startswith("face")
    digits = key[4:] if named else key
    if digits.isdigit():
        value = int(digits) - 1 if named else int(digits)
        if value >= 0:
            index = value & 0x0F
            return FACES[index] if index < len(FACES) else None
    return _nfl2k5tool_label(text, FACES, "face")


def _nfl2k5tool_cell(column: str, text: str, document: RosterDocument) -> str:
    if column == "position":
        return position_name(position_code(str(text).strip()), document.scheme)
    if column == "birth_date":
        return _nfl2k5tool_date(text)
    if column == "height":
        return _nfl2k5tool_height(text)
    if column == "power_run_style":
        return _nfl2k5tool_power_style(text)
    if column == "college":
        return str(text).strip()
    labels = {
        "hand": (HANDS, "hand"), "body": (BODIES, "body"), "helmet": (HELMETS, "helmet"),
        "face_shield": (FACE_SHIELDS, "visor"), "dreads": (YES_NO, "dreads"),
        "eye_black": (YES_NO, "eye black"), "mouthpiece": (YES_NO, "mouthpiece"),
        "skin": (SKINS, "skin"), "face_mask": (FACE_MASKS, "face mask"),
        "left_glove": (GLOVES, "glove"), "right_glove": (GLOVES, "glove"),
        "left_wrist": (WRISTS, "wrist"), "right_wrist": (WRISTS, "wrist"),
        "left_elbow": (ELBOWS, "elbow"), "right_elbow": (ELBOWS, "elbow"),
        "sleeves": (SLEEVES, "sleeves"), "turtleneck": (TURTLENECKS, "turtleneck"),
        "neck_roll": (NECK_ROLLS, "neck roll"),
    }
    if column == "face":
        return _nfl2k5tool_face(text)
    if column == "left_shoe":
        return _nfl2k5tool_shoe(text)
    if column == "right_shoe":
        return _nfl2k5tool_shoe(text)
    if column in labels:
        table, name = labels[column]
        return _nfl2k5tool_label(text, table, name)
    return _nfl2k5tool_number(text)


def _nfl2k5tool_header(text: str) -> tuple[list[str], str, int]:
    lines = text.lstrip("\ufeff").splitlines()
    header_index = next((index for index, line in enumerate(lines) if line.strip()), None)
    if header_index is None:
        raise RosterRecordError("The player CSV is empty.")
    first = lines[header_index].strip()
    delimiter = ";" if first.count(";") > first.count(",") else ","
    try:
        fields = next(csv.reader([first], delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise RosterRecordError(f"Malformed NFL2K5Tool CSV header: {exc}.") from exc
    if fields:
        head = fields[0].lstrip()
        if head.casefold().startswith("key="):
            fields[0] = head[4:]
        elif head.startswith("#"):
            fields[0] = head[1:]
    while fields and not fields[-1].strip():
        fields.pop()
    names = [NFL2K5TOOL_HEADER_ALIASES.get(_csv_key(field), _csv_key(field)) for field in fields]
    return names, delimiter, header_index


def _is_nfl2k5tool_csv(text: str) -> bool:
    try:
        names, _delimiter, _index = _nfl2k5tool_header(text)
    except RosterRecordError:
        return False
    if "fname" in names and "lname" in names:
        return True
    lines = [line for line in text.lstrip("\ufeff").splitlines() if line.strip()]
    if not lines:
        return False
    head = lines[0].strip()
    marked = head.startswith("#") or head.casefold().startswith("key=")
    return marked and any(name in NFL2K5TOOL_COLUMNS for name in names)


def detect_csv_format(text: str) -> str:
    """Return ``studio``, ``nfl2k5tool`` or ``unknown`` for a player CSV."""

    if _is_nfl2k5tool_csv(text):
        return NFL2K5TOOL_CSV
    try:
        names, _delimiter, _index = _nfl2k5tool_header(text)
    except RosterRecordError:
        return "unknown"
    return STUDIO_CSV if "pool" in names and "index" in names else "unknown"


def _nfl2k5tool_rows(text: str) -> list[tuple[int, str | None, dict[str, str] | None, str]]:
    names, delimiter, header_index = _nfl2k5tool_header(text)
    if len(names) != len(set(names)):
        raise RosterRecordError("Duplicate NFL2K5Tool CSV column; keep each header once.")
    if "fname" not in names or "lname" not in names:
        raise RosterRecordError("NFL2K5Tool CSV needs fname and lname columns to match players.")
    for name in names:
        if name in NFL2K5TOOL_UNSUPPORTED_COLUMNS:
            raise RosterRecordError(
                f"NFL2K5Tool column {name!r}: {NFL2K5TOOL_UNSUPPORTED_COLUMNS[name]}; remove it and try again.")
        if name not in NFL2K5TOOL_COLUMNS and name not in NFL2K5TOOL_IDENTITY_COLUMNS:
            raise RosterRecordError(
                f"NFL2K5Tool CSV column {name!r} is not recognized; use the tool's own key names.")
    lines = text.lstrip("\ufeff").splitlines()
    body = "\n".join(lines[header_index + 1:])
    rows: list[tuple[int, str | None, dict[str, str] | None, str]] = []
    team: str | None = None
    try:
        reader = csv.reader(io.StringIO(body, newline=""), delimiter=delimiter, strict=True)
        for values in reader:
            line = header_index + 1 + reader.line_num
            if not any(value.strip() for value in values):
                continue
            first = values[0].strip() if values else ""
            section = re.match(r"^#?\s*Team\s*=\s*([^\s(]+)", first, re.IGNORECASE)
            if section:
                team = section.group(1)
                continue
            if first.startswith("#") or first.startswith(";"):
                continue
            if len(values) <= 2 and first.casefold() in {"kr1", "kr2", "pr", "ls"}:
                continue
            if len(values) > len(names):
                extra = [value for value in values[len(names):] if value.strip()]
                if extra:
                    rows.append((line, team, None, "row width differs from header"))
                    continue
                values = values[:len(names)]
            values += [""] * (len(names) - len(values))
            rows.append((line, team, dict(zip(names, values)), ""))
    except csv.Error as exc:
        raise RosterRecordError(
            f"Malformed NFL2K5Tool CSV: {exc}. Correct the quoting and try again.") from exc
    return rows


def _nfl2k5tool_name(value: Any) -> str:
    return " ".join(str(value).replace("\u2019", "'").casefold().split())


def _nfl2k5tool_team(document: RosterDocument, token: str) -> tuple[list[Player], str, str]:
    key = _csv_key(token)
    if key in ("freeagents", "freeagent", "fa"):
        players = [document.by_offset[offset] for offset in document.free_agents
                   if offset in document.by_offset]
        return players, "Free Agents", ""
    if key in ("draftclass", "draft"):
        return [], "Draft Class", ("DraftClass rows are refused; the draft class is never imported "
                                   "or auto-created")
    matches = []
    for team in document.teams:
        tokens = {team.abbreviation, team.city, team.nickname, team.display}
        if key and key in {_csv_key(item) for item in tokens if item}:
            matches.append(team)
    if not matches:
        return [], token, f"team {token!r} is not in this loaded roster"
    if len(matches) > 1:
        names = ", ".join(team.display for team in matches)
        return [], token, f"team {token!r} matches more than one team ({names})"
    team = matches[0]
    players = [document.by_offset[offset] for offset in team.slots if offset in document.by_offset]
    return players, team.display, ""


def _nfl2k5tool_match(row: Mapping[str, str], section_team: str | None,
                      document: RosterDocument) -> tuple[Player | None, str, str]:
    token = (row.get("team") or section_team or "").strip()
    if not token:
        return None, "", "row is not inside a Team = section"
    players, label, reason = _nfl2k5tool_team(document, token)
    if reason:
        return None, label, reason
    first = str(row.get("fname", "")).strip()
    last = str(row.get("lname", "")).strip()
    if not first or not last:
        return None, label, "row needs both a first and a last name"
    candidates = [player for player in players
                  if _nfl2k5tool_name(player.first) == _nfl2k5tool_name(first)
                  and _nfl2k5tool_name(player.last) == _nfl2k5tool_name(last)]
    if not candidates:
        return None, label, f"no {label} player named {first} {last}"
    if len(candidates) > 1 and str(row.get("position", "")).strip():
        try:
            code = position_code(str(row["position"]).strip())
        except RosterRecordError:
            code = None
        if code is not None:
            narrowed = [player for player in candidates if player.record.position_code == code]
            if narrowed:
                candidates = narrowed
    if len(candidates) > 1 and str(row.get("jerseynumber", "")).strip():
        try:
            jersey = int(str(row["jerseynumber"]).strip())
        except ValueError:
            jersey = None
        if jersey is not None:
            narrowed = [player for player in candidates
                        if player.record.values["jersey"] == jersey]
            if narrowed:
                candidates = narrowed
    if len(candidates) == 1:
        return candidates[0], label, ""
    examples = ", ".join(
        f"{player.first} {player.last} ({player.record.position_name} #{player.record.values['jersey']})"
        for player in candidates[:6])
    return None, label, (f"ambiguous: {len(candidates)} {label} players named {first} {last} "
                         f"match; add Position or JerseyNumber to choose: {examples}")


def _nfl2k5tool_cells(row: Mapping[str, str], document: RosterDocument, *,
                      include_appearance: bool = True) -> dict[str, str]:
    cells: dict[str, str] = {}
    for name, text in row.items():
        column = NFL2K5TOOL_COLUMNS.get(name)
        if column is None or not str(text).strip():
            continue
        if not include_appearance and name not in NFL2K5TOOL_RATING_COLUMNS:
            continue
        try:
            value = _nfl2k5tool_cell(column, str(text), document)
        except (RosterRecordError, ValueError) as exc:
            raise ValueError(f"{name}: {exc}") from exc
        if value is not None:
            cells[column] = value
    return cells


def preview_nfl2k5tool_csv(document: RosterDocument, text: str, *,
                           normalise_commentary: bool = True,
                           include_appearance: bool = False,
                           _full_checkpoints: bool = False) -> CsvPreview:
    """Stage a Bad_AL NFL2K5Tool export, matching players by team and name only.

    Position and jersey number only break a name tie.  Unmatched, ambiguous and duplicate rows
    are listed and refused; no player is ever created.  By default only the 27 rating columns
    are applied; position, jersey, college, dates, ids, body and equipment are ignored and
    counted in ``receipt["ignored_columns"]`` unless ``include_appearance`` is true.
    """

    text = text.lstrip("\ufeff")
    _require(len(text.encode("utf-8")) <= CSV_MAX_BYTES,
             "Player CSV exceeds 16 MiB; export a smaller list and try again.")
    names, _delimiter, _header_index = _nfl2k5tool_header(text)
    records = _nfl2k5tool_rows(text)
    ignored_columns = ([] if include_appearance else
                       list(dict.fromkeys(name for name in names
                                          if name in NFL2K5TOOL_NON_RATING_COLUMNS)))
    matched: list[tuple[int, Player, dict[str, str], str]] = []
    refused: list[dict[str, Any]] = []
    for line, section_team, row, reason in records:
        if row is None:
            refused.append({"row": line, "pool": "", "index": "", "label": "",
                            "reason": reason})
            continue
        player, label, reason = _nfl2k5tool_match(row, section_team, document)
        who = f"{str(row.get('fname', '')).strip()} {str(row.get('lname', '')).strip()}".strip()
        row_label = f"{label} / {who}" if label and who else who
        if reason or player is None:
            refused.append({"row": line, "pool": "", "index": "", "label": row_label,
                            "reason": reason})
            continue
        try:
            cells = _nfl2k5tool_cells(row, document, include_appearance=include_appearance)
        except ValueError as exc:
            refused.append({"row": line, "pool": player.pool, "index": player.index,
                            "label": row_label, "reason": str(exc)})
            continue
        matched.append((line, player, cells, row_label))
    counts: dict[tuple[str, int], int] = {}
    for _line, player, _cells, _label in matched:
        key = (player.pool, player.index)
        counts[key] = counts.get(key, 0) + 1
    kept = []
    for line, player, cells, row_label in matched:
        if counts[(player.pool, player.index)] > 1:
            refused.append({"row": line, "pool": player.pool, "index": player.index,
                            "label": row_label,
                            "reason": "duplicate player in this CSV; every occurrence refused"})
        else:
            kept.append((line, player, cells, row_label))
    used = {column for _line, _player, cells, _label in kept for column in cells}
    columns = [column for column in CSV_COLUMNS if column in used]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["pool", "index"] + columns,
                            lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    by_key: dict[tuple[str, int], Player] = {}
    lines: dict[tuple[str, int], int] = {}
    labels: dict[tuple[str, int], str] = {}
    for line, player, cells, row_label in kept:
        key = (player.pool, player.index)
        by_key[key], lines[key], labels[key] = player, line, row_label
        initial = _csv_row(document, player)
        out: dict[str, Any] = {"pool": player.pool, "index": player.index}
        for column in columns:
            value = cells.get(column, initial[column])
            out[column] = _csv_protect(value) if column in CSV_TEXT_COLUMNS else value
        writer.writerow(out)
    # b779 rv1: with the box ticked, one appearance or bio value the roster cannot take (a retired
    # position code, a college it does not carry) skips just that column; the ratings still import.
    optional = (frozenset(NFL2K5TOOL_COLUMNS[name] for name in NFL2K5TOOL_NON_RATING_COLUMNS)
                if include_appearance else frozenset())
    preview = preview_csv(document, stream.getvalue(), delimiter=",",
                          normalise_commentary=normalise_commentary,
                          _full_checkpoints=_full_checkpoints, _optional_columns=optional)
    receipt = preview.receipt
    for change in receipt["changes"]:
        key = (change["pool"], change["index"])
        if key in lines:
            change["row"], change["label"] = lines[key], labels[key]
        else:
            player = by_key.get(key)
            change["row"] = "related player"
            change["label"] = (f"{player.display} (related)" if player is not None else "")
    for refusal in receipt["refused"]:
        key = (refusal.get("pool"), refusal.get("index"))
        if key in lines:
            refusal["row"], refusal["label"] = lines[key], labels[key]
    for item in receipt.get("skipped", ()):
        key = (item["pool"], item["index"])
        if key in lines:
            item["row"], item["label"] = lines[key], labels[key]
    receipt["refused"] = sorted(refused + receipt["refused"],
                                key=lambda item: item["row"] if isinstance(item["row"], int) else 10 ** 9)
    receipt["log"] = [f"row {item['row']}: {item['reason']}" for item in receipt["refused"]]
    receipt["log"] += [f"row {item['row']}: skipped {item['field']} ({item['reason']}); the rest of the row was imported"
                       for item in receipt.get("skipped", ())]
    receipt["format"] = NFL2K5TOOL_CSV
    receipt["rating_only"] = not include_appearance
    receipt["ignored_columns"] = ignored_columns
    return CsvPreview(preview.before, preview.after, preview.scheme, preview.reference_year,
                      receipt, preview.normalise_commentary)


@dataclass(frozen=True)
class CsvPreview:
    before: bytes
    after: bytes
    scheme: str
    reference_year: int | None
    receipt: dict[str, Any]
    normalise_commentary: bool = True


def preview_csv(document: RosterDocument, text: str, *, delimiter: str | None = None,
                normalise_commentary: bool = True,
                include_appearance: bool = False,
                _full_checkpoints: bool = False,
                _optional_columns: frozenset = frozenset()) -> CsvPreview:
    """Stage valid rows on a private document; a refused row contributes no edits.

    Duplicate identities are ALL refused, including the first occurrence. Unknown
    headers and malformed CSV refuse the sheet. A Bad_AL NFL2K5Tool export is
    detected here and matched by team and name; the Studio sheet stays keyed by
    pool + index. The tool export is ratings-only by default; ``include_appearance``
    also takes its position, jersey, appearance and bio columns. Unchanged cells
    preserve existing out-of-editor-range values byte for byte. Field-scoped native
    writers can defer commentary to the final full save.

    A row that changes only scalar fields and the college is rolled back from a few saved
    values; a row that can touch names, teams or depth locks still takes a full document
    checkpoint (b779 rv1: a deep copy per college row took 0.32 s each on a 4,164-record
    roster). ``_full_checkpoints`` forces the old full checkpoint for every complex row; the
    tests use it as the reference the faster path must match byte for byte.
    """
    _require(isinstance(text, str) and len(text.encode("utf-8")) <= CSV_MAX_BYTES,
             "Player CSV exceeds 16 MiB; export a smaller list and try again.")
    text = text.lstrip("\ufeff")
    if _is_nfl2k5tool_csv(text):
        return preview_nfl2k5tool_csv(document, text, normalise_commentary=normalise_commentary,
                                      include_appearance=include_appearance,
                                      _full_checkpoints=_full_checkpoints)
    sample = text.splitlines()[0] if text.strip() else ""
    delimiter = delimiter or (";" if sample.count(";") > sample.count(",") else ",")
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        columns = reader.fieldnames or []
        _require(len(columns) == len(set(columns)), "Duplicate CSV column; keep each header once.")
        _require(CSV_READ_ONLY <= set(columns), "CSV needs pool + index columns; export players from this roster first.")
        _require(set(columns) <= set(CSV_COLUMNS),
                 "Unknown CSV columns: " + ", ".join(sorted(set(columns) - set(CSV_COLUMNS))))
        rows = []
        for row in reader:
            _require(len(rows) < 100000, "CSV exceeds 100,000 rows; export a smaller list.")
            rows.append((reader.line_num, row))
    except csv.Error as exc:
        raise RosterRecordError(f"Malformed player CSV: {exc}. Correct the quoting and try again.") from exc
    before = document.to_body(normalise_commentary=normalise_commentary)
    working = copy.deepcopy(document)
    by_key = {(p.pool, p.index): p for p in working.players}
    identities = []
    counts: dict[tuple[str, int], int] = {}
    for _, row in rows:
        pool, index = row.get("pool"), row.get("index")
        key = (pool, int(index)) if pool in POOLS and index and len(index) <= 10 and index.isascii() and index.isdecimal() else None
        identities.append(key)
        if key is not None:
            counts[key] = counts.get(key, 0) + 1
    changes, refused, skipped, matched = [], [], [], 0
    depth_requests: dict[tuple[str, int], dict[str, tuple[int, bool]]] = {}
    for (number, row), key in zip(rows, identities):
        reason = ("row width differs from header" if None in row or None in row.values() else
                  "invalid pool + index; identity is never matched by name" if key is None else
                  "duplicate pool + index; every occurrence refused" if counts[key] > 1 else
                  "no roster record matches pool + index" if key not in by_key else "")
        if reason:
            refused.append({"row": number, "pool": row.get("pool"), "index": row.get("index"), "reason": reason})
            continue
        matched += 1
        player = by_key[key]
        old = _csv_row(working, player)
        clean = {k: _csv_unprotect(v) if k in CSV_TEXT_COLUMNS else v for k, v in row.items()}
        # An untouched later row must not undo a prior row's membership/lock
        # effects. User edits are relative to the initial import snapshot.
        initial = _csv_row(document, document.by_offset[player.offset])
        edits = {k: v for k, v in clean.items() if k not in CSV_READ_ONLY and v != str(initial[k])}
        if not edits:
            continue
        # b779 rv1: with ``_optional_columns`` (the tool's position, college, dates, ids, body and
        # equipment), a value the roster cannot take skips only that column and the rest of the row
        # still imports; a hard failure or a skipped column that was the row's only edit refuses it.
        row_edits = dict(edits)
        row_skipped: list[tuple[str, str]] = []
        while True:
            edits = row_edits
            # Scalar-only rows need only a record copy. Pool/membership operations can
            # affect other players; use a complete checkpoint for those rows.
            complex_row = any(k in {"first", "last", "college", "team"} or k in CSV_LOCK_COLUMNS for k in edits)
            # b779 rv1: a college edit only touches the player's college pointer (four body bytes, the
            # record value and the two cached college fields), so it is undone from those, not from a
            # whole-document copy. Anything that can touch names, teams or locks still gets the copy.
            college_only = (complex_row and not _full_checkpoints and
                            not any(k in {"first", "last", "team"} or k in CSV_LOCK_COLUMNS for k in edits))
            checkpoint = copy.deepcopy(working) if complex_row and not college_only else None
            saved_college = None
            if college_only:
                pointer_at = player.offset + FIELD_BY_NAME["college_pointer"].offset
                saved_college = (pointer_at, bytes(working.body[pointer_at: pointer_at + 4]),
                                 player.college_index, player.college)
            original_record = player.record
            player.record = original_record.copy()
            try:
                expected = {}
                for column, value in edits.items():
                    _apply_csv_cell(working, player, column, value, normalise_commentary=normalise_commentary)
                    expected[column] = _csv_row(working, player)[column]
                new = _csv_row(working, player)
                _require(all(new[k] == v for k, v in expected.items()),
                         "conflicting raw and derived fields; edit one style/date view at a time")
                fields = [{"field": k, "before": old[k], "after": new[k]}
                          for k in CSV_COLUMNS if old[k] != new[k]]
                if fields:
                    changes.append({"row": number, "pool": key[0], "index": key[1], "changes": fields})
                for name in DEPTH_FIELDS:              # b81 R4: settled with the club's chart after every row
                    # (a row that also moves the player to another team keeps its raw rows: the move seats him)
                    if name in edits and "team" not in edits:
                        depth_requests.setdefault(key, {})[name] = (int(new[name]), f"lock_{name[6:]}" in edits)
                for skipped_column, reason in row_skipped:
                    skipped.append({"row": number, "pool": key[0], "index": key[1],
                                    "field": skipped_column, "reason": reason})
                break
            except (RosterRecordError, ValueError, OverflowError) as exc:
                if checkpoint is not None:
                    working = checkpoint
                    by_key = {(p.pool, p.index): p for p in working.players}
                    player = by_key[key]
                else:
                    player.record = original_record
                    if saved_college is not None:
                        pointer_at, pointer_bytes, player.college_index, player.college = saved_college
                        working.body[pointer_at: pointer_at + 4] = pointer_bytes
                if column in _optional_columns and column in row_edits and len(row_edits) > 1:
                    row_skipped.append((column, str(exc)))
                    row_edits = {k: v for k, v in row_edits.items() if k != column}
                    continue
                refused.append({"row": number, "pool": key[0], "index": key[1], "reason": f"{column}: {exc}"})
                break
    _settle_csv_depth(working, depth_requests)
    # Include changes to peers when a returner lock transfers to another player.
    source_rows = {key: number for (number, _), key in zip(rows, identities) if key is not None}
    final_changes = []
    for old_player, new_player in zip(document.players, working.players):
        old, new = _csv_row(document, old_player), _csv_row(working, new_player)
        fields = [{"field": k, "before": old[k], "after": new[k]}
                  for k in CSV_COLUMNS if old[k] != new[k]]
        if fields:
            key = (new_player.pool, new_player.index)
            final_changes.append({"row": source_rows.get(key, "related player"),
                                  "pool": key[0], "index": key[1], "changes": fields})
    changes = final_changes
    after = working.to_body(normalise_commentary=normalise_commentary) if changes else before
    # Reparse the candidate and verify the canonical sheet, including side effects
    # of team moves/locks. This is a writer/readback check, never source I/O.
    verified = copy.deepcopy(document)
    if changes:
        verified.adopt_body(after)
        _require([_csv_row(working, p) for p in working.players] ==
                 [_csv_row(verified, p) for p in verified.players], "CSV candidate failed roster readback")
    receipt = {"rows": matched, "changed": len(changes),
               "fields": sum(len(row["changes"]) for row in changes), "changes": changes,
               "refused": refused, "log": [f"row {r['row']}: {r['reason']}" for r in refused]}
    if skipped:
        receipt["skipped"] = skipped
        receipt["log"] += [f"row {item['row']}: skipped {item['field']} ({item['reason']}); the rest of the row was imported"
                           for item in skipped]
    return CsvPreview(before, after, document.scheme, document.reference_year, receipt, normalise_commentary)


def apply_csv_preview(document: RosterDocument, preview: CsvPreview) -> dict[str, Any]:
    _require(document.scheme == preview.scheme and document.reference_year == preview.reference_year and
             document.to_body(normalise_commentary=preview.normalise_commentary) == preview.before,
             "The roster changed after the CSV preview; preview the CSV again before applying it.")
    if preview.before != preview.after:
        document.adopt_body(preview.after)
    return copy.deepcopy(preview.receipt)


def import_csv(document: RosterDocument, text: str, *, delimiter: str | None = None,
               normalise_commentary: bool = True,
               include_appearance: bool = False) -> dict[str, Any]:
    """Apply a validated CSV as one candidate. The GUI displays preview_csv first."""
    return apply_csv_preview(document, preview_csv(document, text, delimiter=delimiter,
                                                   normalise_commentary=normalise_commentary,
                                                   include_appearance=include_appearance))


def _settle_csv_depth(document: RosterDocument, requests: Mapping[tuple[str, int], Mapping[str, tuple[int, bool]]]) -> None:
    """b81 R4: a CSV that changes depth_rank or depth_side seats those players at their rows in their club's chart the
    way the Rosters arrows do (unique, gap-free rows, the others in their order, moved players locked). A lock column
    the same row sets wins over the automatic lock. Free agents and reserves keep the raw values (no chart)."""

    by_key = {(p.pool, p.index): p for p in document.players}
    groups: dict[tuple[int, int, str], dict[int, int]] = {}
    explicit: dict[int, set[str]] = {}
    for key, fields in requests.items():
        player = by_key.get(key)
        if player is None or key in document.reserve_owner:
            continue
        club = document.club_of(player)
        if club is None or player.offset not in document.teams[club].slots:
            continue
        code = player.record.values["position"]
        for name, (row, has_lock_column) in fields.items():
            if name == "depth_side" and code not in PAIRED_DEPTH_CODES:
                continue
            groups.setdefault((club, code, name), {})[player.offset] = row
            if has_lock_column:
                explicit.setdefault(player.offset, set()).add(name)
    for (club, code, name), pinned in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1],
                                                                                 DEPTH_FIELDS.index(item[0][2]))):
        kept = {offset: document.by_offset[offset].record.values["unknown_52"] for offset in explicit}
        document.settle_depth(club, code, name, pinned)
        for offset, flags in kept.items():
            values = document.by_offset[offset].record.values
            for field in explicit[offset]:
                bit = DEPTH_LOCK_BITS[field]
                values["unknown_52"] = (values["unknown_52"] & ~bit) | (flags & bit)


def _apply_csv_cell(document: RosterDocument, player: Player, column: str,
                    value: str, *, normalise_commentary: bool = True) -> tuple[int, str]:
    """Apply one cell.  Returns ``(fields written, note)``; the note goes in the receipt's log."""

    record = player.record
    if column == "team":
        if value == _csv_row(document, player)["team"]:
            return 0, ""
        return _apply_csv_team(document, player, value)
    if column in ("first", "last"):
        if value == getattr(player, column):
            return 0, ""
        document.set_name(player, column, value)
        return 1, ""
    if column == "college":
        if value == player.college:
            return 0, ""
        _require(value in document.colleges, f"{value!r} is not one of the roster's {len(document.colleges)} colleges")
        document.set_college(player, document.colleges.index(value))
        return 1, ""
    if column == "birth_date":
        date = dt.date.fromisoformat(value.strip())
        if record.birth_date == date:
            return 0, ""
        record.birth_date = date
        return 1, ""
    if column in CSV_LOCK_COLUMNS:
        _require(value in ("0", "1"), f"{column} accepts 0 or 1")
        document.set_depth_lock(player, column[5:], value == "1")
        return 1, ""
    if column == "position":
        labels = position_names(document.scheme)
        _require(value.upper() in labels,
                 f"Position {value!r} is not in the loaded {document.scheme} scheme: {', '.join(labels)}")
        new = labels.index(value.upper())
        check_position_code(new, document.scheme)
    else:
        new = _enum_value(column, value) if column in ENUMS else int(value)
        low, high = csv_field_limits(column, record)
        _require(low <= new <= high, f"{column} accepts {low}..{high}, got {value}")
    if record.get(column) == new:
        return 0, ""
    record.set(column, new, normalise_commentary=normalise_commentary)
    return 1, ""


def csv_field_limits(name: str, record: PlayerRecord) -> tuple[int, int]:
    """The page's card bounds plus the underlying record/century validator."""
    if name in RATING_BYTE_ORDER:
        return 0, RATING_MAX_LARGE
    if name in ABILITY_BITS or name == "throw_style":
        return 0, 1
    if name == "power_run_style_bucket":
        return 0, len(POWER_RUN_STYLES) - 1
    if name in ENUMS:
        return 0, len(ENUMS[name]) - 1
    return NUMERIC_LIMITS.get(name, (0, 255))


def _apply_csv_team(document: RosterDocument, player: Player, value: str) -> tuple[int, str]:
    """The ``team`` column: a club abbreviation signs or moves the player, ``free_agent`` releases
    him.  ``draft_class`` / ``pool`` are where the roster keeps him, not somewhere he can be sent."""

    wanted = value.strip()
    folded = wanted.casefold()
    current_team = document.team_of(player)
    current_text = document.teams[current_team].abbreviation if current_team is not None else player.group
    if folded == current_text.casefold():
        return 0, ""
    if folded in FREE_AGENT_CSV_WORDS:
        if document.is_free_agent(player) and current_team is None:
            return 0, ""
        document.release(player)
        return 1, "released to free agency"
    if folded in ("draft_class", "draft class", "pool", "other pools"):
        raise MembershipRefused(f"{MSG_DRAFT_CLASS} a player cannot be sent to {wanted!r}; {DRAFT_CLASS_WHY}")
    target = _resolve_team(document, {"team": wanted})
    if target is None:
        raise RosterRecordError(f"{wanted!r} is not one of this roster's team abbreviations")
    if target in player.teams:
        return 0, ""
    if current_team is None or document.club_of(player) is None:
        document.sign(player, target)
        return 1, f"signed to {document.teams[target].abbreviation}"
    document.transfer(player, target)
    return 1, f"moved {current_text} -> {document.teams[target].abbreviation}"


# -------------------------------------------------------------------------------------------- pickers
# The play-by-play id (+0x04) and the portrait id (+0x06) are indexes into two banks the disc carries
# but never labels in the roster.  Finn shipped ENFNameIndex.txt (10,158 names) and ENFPhotoIndex.txt
# from his install; the studio builds what it can from the disc's own data instead:
#
# * **Play-by-play**: the loaded roster's own records (id -> the name(s) that carry it; 2,479 real
#   players in retail), the 485-entry recorded surname bank (9300 + i = RETAIL_LASTS[i], proved by
#   the class generator's ``add edx,0x2454`` at 0x2BE7B8), the jersey call-outs 9000..9099 (the
#   create-player path at 0x343C00 writes ``9000 + jersey % 100`` for any id >= 9000).  9100 has
#   six recorded "double zero" cues; 9101 is absent and invokes the native live-number fallback.
#   Ids the roster does not use stay typeable; the wider audio bank
#   index (Finn's 10,158 rows) lives in the commentary AUSB descriptors and is not decoded here.
# * **Portraits**: the disc's portrait bank is catalogued in ``reports/assets/nfl2k5_player_portrait_
#   compatibility.json`` (shipped): 4,303 P8 portraits named by their 4-digit id, plus the roster
#   records of every ROST resource that select them.  When the report is present the picker lists
#   every id that has a portrait with the retail owner's name; when it is absent the spin box stays
#   and the reason is stated.
PORTRAIT_REPORT = ROOT / "reports" / "assets" / "nfl2k5_player_portrait_compatibility.json"
PBP_NUMBER_BASE = 9000               # 9000 + NN: the jersey-number call-outs
PBP_NUMBER_FALLBACK = 9101           # absent SPCI cue: resolver reads the live +0x20 jersey bits
PBP_DOUBLE_ZERO = 9100               # a real cue, never an automatic jersey-number fallback
# These retail record selections have no SPCI cue. Nine occur on 28 v0.4 players;
# the final two are the absent entries at the end of the generic surname bank.
PBP_UNRECORDED_NAMES = frozenset((971, 2634, 3787, 4903, 4906, 5221, 6711, 6734, 6735, 9783, 9784))


def number_commentary_id(jersey: int) -> int:
    """An explicit call of the stored uniform number, including the legitimate number zero."""
    _require(type(jersey) is int and 0 <= jersey <= 99, "commentary jersey must be 0..99")
    return PBP_NUMBER_BASE + jersey


def commentary_surname(last: str) -> str:
    """Exact spelling, ignoring case and a separate generational suffix only (Jr., Sr., II, III, IV, V)."""
    import re
    return re.sub(r"\s+(?:jr|sr|ii|iii|iv|v)\.?$", "", last.strip(), flags=re.IGNORECASE).casefold()


def recorded_surname_ids() -> dict[str, int]:
    """Unambiguous, recorded generic surname cues, without another player's first-name inserts.

    Retail SPCI type 3 contains 483 of the 485 indexed surnames.  Zdyrko and Navarro (9783/9784)
    have no cue.  Keep punctuation: e.g. McBride is never inferred from Mc-Bride.
    """
    from .nfl2k5_prospect_names import RETAIL_AUDIO_BASE, RETAIL_LASTS
    candidates: dict[str, list[int]] = {}
    for index, last in enumerate(RETAIL_LASTS):
        cue = RETAIL_AUDIO_BASE + index
        if cue not in (9783, 9784):
            candidates.setdefault(commentary_surname(last), []).append(cue)
    return {last: ids[0] for last, ids in candidates.items() if len(ids) == 1}


# beta 77 (job c2): the ids that mean "no usable recorded call yet" -- zero, the legacy double-zero cue, the absent
# live-number sentinel and the retail selections without a recorded clip.  commentary_id() replaces exactly these.
PBP_REPLACED = frozenset({0, PBP_DOUBLE_ZERO, PBP_NUMBER_FALLBACK}) | PBP_UNRECORDED_NAMES


# b778 rd1 (a game of 10/21: Berman called Jonathan Taylor "Chester Taylor"): a retail full-name cue is the recording of one
# person's first AND last name. Roster generators that matched a new player to "a retail player with the same surname"
# left 673 players on the wrong first name. data/nfl2k5_retail_name_cues.json is the retail table (cue -> the one retail
# player who carries it, tools/b77/rd1_name_cues.py); a cue that names somebody with this surname but another first
# name is replaced by the player's own recording, else the recorded surname, else his number.
NAME_CUES_PATH = ROOT / "data" / "nfl2k5_retail_name_cues.json"


def retail_name_cues() -> dict[int, tuple[str, str]]:
    """cue -> (first, last) of the retail player it records; empty when the pinned table is absent."""
    global _RETAIL_NAME_CUES
    if _RETAIL_NAME_CUES is None:
        table: dict[int, tuple[str, str]] = {}
        try:
            document = json.loads(NAME_CUES_PATH.read_text(encoding="utf-8"))
            table = {int(cue): (str(row[0]), str(row[1])) for cue, row in document["cues"].items()}
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            table = {}
        _RETAIL_NAME_CUES = table
    return _RETAIL_NAME_CUES


_RETAIL_NAME_CUES: dict[int, tuple[str, str]] | None = None


def _first_key(first: str) -> str:
    return " ".join(str(first).split()).casefold()


def is_wrong_name_cue(cue: int, first: str, last: str) -> bool:
    """True when ``cue`` is a retail full-name call of somebody who shares this surname but not this first name."""
    owner = retail_name_cues().get(cue)
    return (owner is not None and commentary_surname(owner[1]) == commentary_surname(last)
            and _first_key(owner[0]) != _first_key(first))


def exact_name_cue(first: str, last: str) -> int | None:
    """The one retail full-name cue that records exactly this first and last name, when there is one."""
    wanted = (_first_key(first), commentary_surname(last))
    hits = {cue for cue, (f, l) in retail_name_cues().items() if (_first_key(f), commentary_surname(l)) == wanted}
    return next(iter(hits)) if len(hits) == 1 else None


def commentary_id(last: str, jersey: int, current: int, *, surname_ids: Mapping[str, int] | None = None,
                  sync_numbers: bool = True, first: str | None = None) -> int:
    """The play-by-play id a populated record should carry: c1's rules as one pure function.

    * ``current`` in PBP_REPLACED (0, 9100 "double zero", 9101, the unrecorded retail names) becomes the exact
      recorded generic surname cue when the surname has one, else the explicit number call 9000 + jersey;
    * with ``sync_numbers`` an explicit number call (9000..9099) follows the stored uniform number;
    * every other selection (a recorded retail name, a surname-bank cue) is kept.

    The jersey must be 0..99: a real #0 player is called by the recorded "zero" clip 9000, never "double zero".
    """
    if first is not None and is_wrong_name_cue(current, first, last):
        # b778 rd1: the call names another player; his own recording if retail has one, else surname, else number
        own = exact_name_cue(first, last)
        if own is not None:
            return own
        current = PBP_NUMBER_FALLBACK
    if current in PBP_REPLACED:
        bank = recorded_surname_ids() if surname_ids is None else surname_ids
        found = bank.get(commentary_surname(last))
        return found if found is not None else number_commentary_id(jersey)
    if sync_numbers and PBP_NUMBER_BASE <= current < PBP_NUMBER_BASE + 100:
        return number_commentary_id(jersey)
    return current


def normalise_player_commentary(player: Player, surname_ids: Mapping[str, int] | None = None, *,
                               sync_numbers: bool = False) -> bool:
    """Repair only pbp_id, for populated player records; preserve explicit name selections.

    Unused CAP buffers and unnamed draft/template records must remain blank.  Zero, the legacy
    double-zero ID, and the absent fallback ID are resolved after identity and jersey edits.
    Jersey edits synchronize explicit number cues in PlayerRecord.set. An explicit repair can
    also synchronize old numeric cues; ordinary serialization preserves retail's stored choices.
    """
    if not (player.first or player.last) or "*" in player.first + player.last:
        return False
    old = player.record.values["pbp_id"]
    if (old in PBP_REPLACED or is_wrong_name_cue(old, player.first, player.last)
            or (sync_numbers and PBP_NUMBER_BASE <= old < PBP_NUMBER_BASE + 100)):
        new = commentary_id(player.last, player.record.values["jersey"], old,
                            surname_ids=surname_ids, sync_numbers=sync_numbers, first=player.first)
    else:
        return False
    player.record.set("pbp_id", new)
    return old != new


def repair_commentary_body(body: bytes, *, base: int = 0,
                           reference_year: int | None = None) -> tuple[bytes, dict[str, Any]]:
    """Composable native repair: only the little-endian u16 at each player record +0x04.

    Accepts the current records and membership, including added free agents and roster-arena
    records.  It never reserializes team lists, pointers, names, appearance, or uniform numbers.
    """
    document = RosterDocument(body, base=base, reference_year=reference_year)
    out = bytearray(body)
    bank = recorded_surname_ids()
    edits = []
    for player in document.players:
        before = player.record.values["pbp_id"]
        if normalise_player_commentary(player, bank, sync_numbers=True):
            after = player.record.values["pbp_id"]
            offset = player.offset + FIELD_BY_NAME["pbp_id"].offset
            struct.pack_into("<H", out, offset, after)
            edits.append({"pool": player.pool, "index": player.index, "name": player.display,
                          "offset": offset, "before": before, "after": after,
                          "jersey": player.record.values["jersey"]})
    scope = {i for edit in edits for i in range(edit["offset"], edit["offset"] + 2)}
    _require(all(a == b or i in scope for i, (a, b) in enumerate(zip(body, out))),
             "commentary repair changed bytes outside pbp_id")
    return bytes(out), {"before_sha256": hashlib.sha256(body).hexdigest(),
                        "after_sha256": hashlib.sha256(out).hexdigest(),
                        "field": "pbp_id", "record_offset": 4, "field_bytes": 2,
                        "players_changed": len(edits), "edits": edits,
                        "outside_scope_identical": True}


def repair_commentary_resource(resource: bytes) -> tuple[bytes, dict[str, Any]]:
    """repair_commentary_body() for a complete ROST resource: the 0x20-byte wrapper is kept byte for byte.

    This is the final commentary pass for the one-team historic and Anniversary rosters (beta 77, job c2): their writers
    own names, jerseys and appearance, and defer the play-by-play word, which then never met a final pass.  Only the
    little-endian u16 at record +0x04 of populated players can change; the size and every other byte are identical.
    """
    _require(len(resource) > RESOURCE_HEADER_SIZE and resource[:4] == b"ROST", "not a ROST resource")
    body, receipt = repair_commentary_body(resource[RESOURCE_HEADER_SIZE:])
    return resource[:RESOURCE_HEADER_SIZE] + body, receipt


def pbp_name_index(document: RosterDocument | None = None) -> dict[int, str]:
    """play-by-play id -> label, from the roster's own records plus the two proved id ranges."""

    from .nfl2k5_prospect_names import RETAIL_AUDIO_BASE, RETAIL_LASTS

    out: dict[int, str] = {}
    if document is not None:
        names: dict[int, list[str]] = {}
        for player in document.players:
            if player.pool != "primary" or not (player.first or player.last):
                continue
            label = f"{player.last}, {player.first}".strip(", ")
            bucket = names.setdefault(player.record.values["pbp_id"], [])
            if label not in bucket:
                bucket.append(label)
        for pbp, labels in names.items():
            out[pbp] = " / ".join(labels[:4]) + (f" (+{len(labels) - 4})" if len(labels) > 4 else "")
    # b81 R43 (B3): the retail roster's own cues name 1,927 more recordings (id -> the one retail player who carries it,
    # data/nfl2k5_retail_name_cues.json); Finn's list names them the same way (lane receipt RE_FACTS.md section 9)
    for pbp, (first, last) in retail_name_cues().items():
        out.setdefault(pbp, f"{last}, {first} (retail recording)".replace(", ,", ","))
    for number in range(100):
        out.setdefault(PBP_NUMBER_BASE + number, f"#{number:02d} (jersey-number call-out)")
    out[PBP_DOUBLE_ZERO] = "Double zero (recorded 00 clip; SOFTDRINK builds retire it: the live number is called)"
    out.setdefault(PBP_NUMBER_FALLBACK, "(announce the jersey number)")
    for index, surname in enumerate(RETAIL_LASTS):
        out.setdefault(RETAIL_AUDIO_BASE + index, f"{surname} (recorded surname bank)")
    return dict(sorted(out.items()))


def pbp_last_only_state(record: "PlayerRecord") -> tuple[bool, bool, str]:
    """(checked, can_change, tooltip) for Finn's "PBP Last Only" box, read from the word at +0x08.

    Finn's setter acts only when the word is 4 or 5, so any other word leaves the box disabled."""

    word = record.player_type_word
    if word in (PBP_FULL_NAME_WORD, PBP_LAST_ONLY_WORD):
        return word == PBP_LAST_ONLY_WORD, True, (
            "Finn's play-by-play setting. Checked writes 5 into the player type word at +0x08, unchecked writes 4, "
            "nothing else changes. The player stays an NFL player. The game then asks for a different recording "
            "of his name in the commentary (variation 4 instead of 1). What the two recordings actually say has "
            "not been heard, so this does not promise that the announcer says only his last name.")
    return False, False, (
        f"Unavailable: this player's type word is {word} (0x{word:04X}). Finn's box only works when the word is 4 "
        "or 5, and the Studio does the same so it never overwrites a value it does not understand. "
        "Change Player Type on the Identity tab if you mean to.")


def portrait_confirmation(document: RosterDocument, player: Player,
                          report_path: Path | str | None = None) -> str:
    """Confirm the stored selector without claiming art has been written or played."""
    photo = player.record.values["photo_id"]
    if photo == PHOTO_CLEARED:
        return (f"{player.display}: Photo 65535 is Finn's Clear Photo value. The game finds no portrait under it "
                "and shows its own \"no photo\" picture.")
    entries, meta = portrait_index(document, report_path)
    prefix = f"{player.display}: Photo {photo:04d} is staged in the roster. "
    if meta["reason"]:
        return prefix + "The portrait catalog is unavailable, so this ID could not be checked. " + meta["reason"]
    if photo not in entries:
        return prefix + "This ID has no cataloged portrait. Choose an existing Photo ID to avoid the no-photo image."
    return (prefix + f"Replace Portrait {photo:04d} with your 128x128 PNG, then include both the portrait "
            "project and roster edits in the same disc build. Renaming a player does not replace the picture. "
            "An existing in-game save keeps its own Photo ID; edit that save too if you use it.")


def portrait_index(document: RosterDocument | None = None,
                   report_path: Path | str | None = None) -> tuple[dict[int, str], dict[str, Any]]:
    """portrait id -> owner label for every portrait on the disc, and how the list was built.

    Returns ``({}, meta)`` with ``meta["reason"]`` when the shipped portrait report is absent."""

    path = Path(report_path) if report_path is not None else PORTRAIT_REPORT
    meta: dict[str, Any] = {"source": str(path), "count": 0, "reason": ""}
    if not path.is_file():
        meta["reason"] = (f"the portrait catalogue {path.name} is not present, so the bank cannot be "
                          "listed; type the id")
        return {}, meta
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        targets = report.get("targets") or []
        rows = report.get("roster_selector_mapping") or []
        _require(isinstance(targets, list) and isinstance(rows, list), "unexpected report shape")
    except (OSError, ValueError, RosterRecordError) as exc:
        meta["reason"] = f"the portrait catalogue could not be read ({type(exc).__name__}: {exc}); type the id"
        return {}, meta
    owners: dict[int, list[str]] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("portrait_present") is not True:
            continue
        name = str(row.get("portrait_resource_name", ""))
        if not name.isdigit():
            continue
        label = " ".join(str(row.get(key, "") or "").strip() for key in ("first_name", "last_name")).strip()
        if label and label not in owners.setdefault(int(name), []):
            owners[int(name)].append(label)
    out: dict[int, str] = {}
    for target in targets:
        name = str(target.get("name", "")) if isinstance(target, dict) else ""
        if name.isdigit():
            who = owners.get(int(name), [])
            out[int(name)] = " / ".join(who[:3]) + (f" (+{len(who) - 3})" if len(who) > 3 else "") if who else "(no roster record selects it)"
    if document is not None:
        for player in document.players:
            photo = player.record.values["photo_id"]
            if photo in out and player.display and player.display not in out[photo]:
                out[photo] = (out[photo] + f" · {player.display}") if not out[photo].startswith("(no") else player.display
    meta["count"] = len(out)
    return dict(sorted(out.items())), meta


# ------------------------------------------------------------------------------------------ templates
@dataclass(frozen=True)
class CreatePlayerTemplate:
    """One of the game's create-a-player templates: a label and 28 slot values in table order."""

    index: int
    label: str
    slots: tuple[int, ...]

    @property
    def position_code(self) -> int:
        return self.index // CREATE_PLAYER_TEMPLATE_VARIANTS

    @property
    def variant(self) -> int:
        return self.index % CREATE_PLAYER_TEMPLATE_VARIANTS

    @property
    def position_name(self) -> str:
        return position_name(self.position_code)

    def ratings(self) -> dict[str, int]:
        """What the game writes for each rating: -1 becomes 75, everything else is clamped 0..100."""

        out: dict[str, int] = {}
        for slot, value in enumerate(self.slots):
            name = CREATE_PLAYER_TEMPLATE_SLOTS[slot]
            if value == -1:
                out[name] = CREATE_PLAYER_TEMPLATE_DEFAULT
            else:
                out[name] = max(0, min(CREATE_PLAYER_TEMPLATE_MAX, int(value)))
        return out


def create_player_templates(scheme: str = "retail") -> tuple[CreatePlayerTemplate, ...]:
    """The retail table, as the game applies it."""

    table = [CreatePlayerTemplate(index, label, tuple(slots))
             for index, (label, slots) in enumerate(RETAIL_CREATE_PLAYER_TEMPLATES)]
    if normalise_scheme(scheme) == "one_pool":
        # Retain the native 3*position+variant indexing. DE's power rusher and
        # OLB's faster coverage/rush body are the two EDGE archetypes; their
        # balanced variants supply the third. No player position byte changes.
        for variant, source in enumerate((49, 31, None)):
            slots = (table[source].slots if source is not None else
                     tuple((a + b) // 2 for a, b in zip(table[50].slots, table[32].slots)))
            table[48 + variant] = CreatePlayerTemplate(
                48 + variant, ("Power EDGE", "Speed EDGE", "Balanced EDGE")[variant], slots)
        for i in range(33, 36):
            table[i] = CreatePlayerTemplate(i, table[i].label.replace("ILB", "LB"), table[i].slots)
    return tuple(table)


def read_templates(payload: bytes) -> tuple[CreatePlayerTemplate, ...]:
    """The same table read out of a ``default.xbe`` (a modded executable may carry other values)."""

    from .nfl2k5_rdata_sites import offset_of

    out = []
    for index in range(CREATE_PLAYER_TEMPLATE_COUNT):
        offset = offset_of(payload, CREATE_PLAYER_TEMPLATES_RDATA + index * CREATE_PLAYER_TEMPLATE_STRIDE)
        _require(offset + CREATE_PLAYER_TEMPLATE_STRIDE <= len(payload), "the template table runs past the file")
        label_va = struct.unpack_from("<I", payload, offset)[0]
        slots = struct.unpack_from("<28i", payload, offset + 4)
        label_off = offset_of(payload, label_va)
        end = label_off
        while end + 1 < len(payload) and payload[end: end + 2] != b"\0\0":
            end += 2
        label = payload[label_off:end].decode("utf-16-le", "replace")
        out.append(CreatePlayerTemplate(index, label, tuple(slots)))
    return tuple(out)


def templates_for_position(code: int, templates: Sequence[CreatePlayerTemplate] | None = None, *,
                           scheme: str = "retail") -> tuple[CreatePlayerTemplate, ...]:
    """The three native templates for any valid position; scheme selects pooled EDGE ratings."""

    table = templates if templates is not None else create_player_templates(scheme)
    if not 0 <= int(code) < CREATE_PLAYER_TEMPLATE_POSITIONS:
        return ()
    return tuple(t for t in table if t.position_code == int(code))


def apply_template(record: PlayerRecord, template: CreatePlayerTemplate) -> dict[str, tuple[int, int]]:
    """Write a template onto a record exactly as FUN_00343460 does.  Returns the fields that changed."""

    changes: dict[str, tuple[int, int]] = {}
    for name, value in template.ratings().items():
        before = record.values[name]
        if before != value:
            record.values[name] = value
            changes[name] = (before, value)
    return changes


# ---------------------------------------------------------------------------------------- .PlayerData
# Finn's Backup / Restore container (§15.1 of the RE report): a flat array of 150-byte entries, one
# per primary record -- the raw 0x54 record verbatim (its pointers are stale on restore, so the
# tool matches by name + play-by-play index instead), first name (16, NUL-padded ASCII), last name
# (16), college (32) and a constant u16 7.  Community backups exist in this shape; the studio reads
# and writes it, and restores under its own identity rules: names are the match key and are never
# overwritten, the college is looked up by name in the roster's own table, pointers never travel,
# and the star tag (the studio's own bit) stays as it is.
PLAYER_DATA_ENTRY_SIZE = 150
PLAYER_DATA_TRAILER = 7
PLAYER_DATA_NAME_SIZE = 16
PLAYER_DATA_COLLEGE_SIZE = 32
PLAYER_DATA_EXCLUDED = frozenset(POINTER_FIELDS) | {"star_tag"}



@dataclass
class PlayerDataEntry:
    index: int
    raw: bytes
    first: str
    last: str
    college: str
    trailer: int

    @property
    def values(self) -> dict[str, int]:
        return decode_record(self.raw)

    @property
    def pbp_id(self) -> int:
        return int.from_bytes(self.raw[4:6], "little")

    @property
    def display(self) -> str:
        return f"{self.first} {self.last}".strip() or f"#{self.index}"


def _fixed_ascii(text: str, size: int) -> bytes:
    raw = text.encode("ascii", "replace")[: size - 1]
    return raw + bytes(size - len(raw))


def _read_fixed_ascii(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("ascii", "replace").strip()


def export_player_data(document: RosterDocument, players: Sequence[Player] | None = None) -> bytes:
    """Finn's Export Player Data: the primary pool (or ``players``) as 150-byte entries."""

    out = bytearray()
    for player in (players if players is not None else document.by_pool("primary")):
        out += player.record.encode()
        out += _fixed_ascii(player.first, PLAYER_DATA_NAME_SIZE)
        out += _fixed_ascii(player.last, PLAYER_DATA_NAME_SIZE)
        out += _fixed_ascii(player.college, PLAYER_DATA_COLLEGE_SIZE)
        out += struct.pack("<H", PLAYER_DATA_TRAILER)
    return bytes(out)


def read_player_data(data: bytes) -> list[PlayerDataEntry]:
    """Parse a ``.PlayerData`` file; refuses a size that is not whole entries or a bad trailer."""

    _require(len(data) > 0 and len(data) % PLAYER_DATA_ENTRY_SIZE == 0,
             f"a .PlayerData file is whole {PLAYER_DATA_ENTRY_SIZE}-byte entries; this one is {len(data)} bytes")
    entries: list[PlayerDataEntry] = []
    for index in range(len(data) // PLAYER_DATA_ENTRY_SIZE):
        chunk = data[index * PLAYER_DATA_ENTRY_SIZE: (index + 1) * PLAYER_DATA_ENTRY_SIZE]
        trailer = struct.unpack_from("<H", chunk, 0x94)[0]
        _require(trailer == PLAYER_DATA_TRAILER,
                 f"entry {index}: trailer word is {trailer}, not {PLAYER_DATA_TRAILER}; not a .PlayerData file")
        entries.append(PlayerDataEntry(
            index=index, raw=bytes(chunk[:PLAYER_SIZE]),
            first=_read_fixed_ascii(chunk[0x54:0x64]), last=_read_fixed_ascii(chunk[0x64:0x74]),
            college=_read_fixed_ascii(chunk[0x74:0x94]), trailer=trailer))
    return entries


def _player_data_plan(groups: Sequence[str]) -> tuple[tuple[str, ...], dict[str, int], bool]:
    """``(whole fields, {field: mask}, college)`` for a set of restore groups."""

    unknown = [name for name in groups if name not in PLAYER_DATA_GROUPS]
    _require(not unknown, f"unknown .PlayerData group(s): {', '.join(map(str, unknown))}")
    masks: dict[str, int] = {}
    whole: list[str] = []
    for name in groups:
        group_masks = _PLAYER_DATA_MASKS.get(name, {})
        for field in PLAYER_DATA_GROUPS[name]:
            if field in group_masks:
                masks[field] = masks.get(field, 0) | group_masks[field]
            elif field not in whole:
                whole.append(field)
    if set(groups) >= set(PLAYER_DATA_DEFAULT_GROUPS):
        # every byte no group names (Finn's unnamed fields) comes back with a full restore, as it did before
        named = {field for fields in PLAYER_DATA_GROUPS.values() for field in fields} | PLAYER_DATA_EXCLUDED
        whole += [f.name for f in FIELDS if f.name not in named and f.name not in whole]
    return tuple(whole), masks, "college" in groups


def import_player_data(document: RosterDocument, data: bytes, *, mode: str = "all",
                       players: Sequence[Player] | None = None,
                       groups: Sequence[str] | None = None) -> dict[str, Any]:
    """Finn's Restore Player Data, under the studio's identity rules.

    Each entry is matched to a roster record by **last + first name and the play-by-play index**;
    a name that is unique on the roster still matches when the index differs (logged), a name
    that matches several records is skipped rather than guessed.  ``mode`` is ``all`` or ``attributes``
    (the 28 rating bytes only); ``groups`` (b81 R15, Finn's restore checklist) picks field groups from
    ``PLAYER_DATA_GROUPS`` instead. ``all`` is every group but ``spot``: the roster slot state (depth rows, locks,
    injury and IR, player kind, pool) stays as the roster has it unless ``spot`` is asked for, and the studio's star
    tag never comes back. A restored position goes through ``change_position``. Returns a receipt: entries, matched,
    changed, fields, log."""

    _require(mode in ("all", "attributes"), "mode must be all or attributes")
    if groups is None:
        groups = ("ratings",) if mode == "attributes" else PLAYER_DATA_DEFAULT_GROUPS
    whole, masks, with_college = _player_data_plan(tuple(groups))
    entries = read_player_data(data)
    scope = list(players) if players is not None else list(document.players)
    by_name: dict[tuple[str, str], list[Player]] = {}
    for player in scope:
        by_name.setdefault((player.last.casefold(), player.first.casefold()), []).append(player)
    log: list[str] = []
    matched = changed_players = fields_written = 0
    for entry in entries:
        candidates = by_name.get((entry.last.casefold(), entry.first.casefold()), [])
        if not candidates:
            log.append(f"entry {entry.index} {entry.display}: no roster record has this name")
            continue
        exact = [p for p in candidates if p.record.values["pbp_id"] == entry.pbp_id]
        if len(exact) == 1:
            player = exact[0]
        elif len(candidates) == 1:
            player = candidates[0]
            log.append(f"entry {entry.index} {entry.display}: play-by-play index {entry.pbp_id} differs from "
                       f"the roster's {player.record.values['pbp_id']}; matched by name alone")
        else:
            log.append(f"entry {entry.index} {entry.display}: {len(candidates)} records carry this name and "
                       f"none has play-by-play index {entry.pbp_id}; skipped")
            continue
        matched += 1
        values = entry.values
        touched = 0
        for name in whole:
            if name == "position":
                continue
            if player.record.values[name] != values[name]:
                player.record.values[name] = values[name]
                touched += 1
        for name, mask in masks.items():
            merged = (player.record.values[name] & ~mask) | (values[name] & mask)
            if merged != player.record.values[name]:
                player.record.values[name] = merged
                touched += 1
        if "position" in whole and values["position"] != player.record.values["position"]:
            try:
                if "spot" in groups:            # the exact old slot was asked for: no re-rank
                    check_position_code(values["position"], document.scheme)
                    player.record.values["position"] = values["position"]
                else:
                    document.change_position(player, values["position"])
                touched += 1
            except RosterRecordError as exc:
                log.append(f"entry {entry.index} {entry.display}: position not restored ({exc})")
        if with_college and entry.college and entry.college != player.college:
            if entry.college in document.colleges:
                document.set_college(player, document.colleges.index(entry.college))
                touched += 1
            else:
                log.append(f"entry {entry.index} {entry.display}: college {entry.college!r} is not in this "
                           f"roster's table; left as {player.college!r}")
        fields_written += touched
        changed_players += 1 if touched else 0
    return {"entries": len(entries), "matched": matched, "changed": changed_players,
            "fields": fields_written, "log": log}


# --------------------------------------------------------------------------------------------- global
WHERE_OPERATORS = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


def global_edit_preview(document: RosterDocument, *, attribute: str, mode: str, value: float,
                        positions: Sequence[str] = (), teams: Sequence[int] = (),
                        rookies_only: bool = False, minimum: int = 0, maximum: int = RATING_MAX,
                        where: tuple[str, str, int] | None = None,
                        players: Sequence[Player] | None = None) -> list[dict[str, Any]]:
    """Finn's Global Attribute Editor: what "Set Attribute" would do, before it does it.

    ``mode`` is ``equal`` (set to value), ``add`` (+/- value) or ``percent`` (scale by value %).
    ``where`` is an optional ``(attribute, operator, value)`` condition, which is what turns this into
    "every QB with Speed >= 80 -> throw style B" or "every HB with Break Tackle >= 75 -> Power".

    ``positions`` are matched by the **code** they resolve to, in any scheme's names, so ``["DE"]``
    and ``["EDGE"]`` select the same players and a condition written on a retail disc still runs on
    a one-pool one."""

    _require(attribute in ABILITY_BITS or attribute in FIELD_BY_NAME or attribute in COMPOSITE_FIELDS or attribute in VIRTUAL_FIELDS,
             f"no roster field named {attribute!r}")
    _require(mode in ("equal", "add", "percent"), "mode must be equal, add or percent")
    if attribute == "position":
        # a sweep that moves people between positions has to land on a code the scheme still fills
        _require(mode == "equal", "a global position change must be 'set equal to' a position code")
        check_position_code(int(round(value)), document.scheme)
    condition = None
    if where is not None:
        key, operator, threshold = where
        _require(key in FIELD_BY_NAME or key in COMPOSITE_FIELDS or key in VIRTUAL_FIELDS,
                 f"no roster field named {key!r}")
        _require(operator in WHERE_OPERATORS,
                 f"unknown comparison {operator!r}; use one of {sorted(WHERE_OPERATORS)}")
        condition = (key, WHERE_OPERATORS[operator], int(threshold))
    wanted_positions = {position_code(p, document.scheme) for p in positions}
    wanted_teams = set(teams)
    out: list[dict[str, Any]] = []
    for player in (players if players is not None else document.players):
        if wanted_positions and player.record.values["position"] not in wanted_positions:
            continue
        # a club's reserves are part of the club here (b81): Finn had no reserve list, a SOFTDRINK club does
        if wanted_teams and not (wanted_teams.intersection(player.teams)
                                 or document.reserve_owner.get((player.pool, player.index)) in wanted_teams):
            continue
        if rookies_only and not is_rookie_years_pro(player.record.values["years_pro"]):
            continue
        if condition is not None and not condition[1](player.record.get(condition[0]), condition[2]):
            continue
        before = player.record.get(attribute)
        if mode == "equal":
            after = int(round(value))
        elif mode == "add":
            after = before + int(round(value))
        else:
            after = int(round(before * (1.0 + value / 100.0)))
        ceiling = 1 if attribute in ABILITY_BITS else len(ENUMS[attribute]) - 1 if attribute in VIRTUAL_FIELDS else maximum
        after = max(minimum, min(ceiling, after))
        if after != before:
            out.append({"pool": player.pool, "index": player.index, "name": player.display,
                        "position": player.record.position_name, "before": before, "after": after})
    return out


def global_edit_preview_many(document: RosterDocument, *, attributes: Sequence[str], **settings: Any) -> list[dict[str, Any]]:
    """Finn's Global Attribute Editor with several attributes ticked (b81 R12): the same rule and scope for each.

    Every attribute is previewed against the roster as it is now, so a condition on one of them is judged before any
    of them changes. Rows carry ``attribute``; ``global_edit_apply`` takes them as one pass."""

    names = list(dict.fromkeys(str(name) for name in attributes))
    _require(bool(names), "choose at least one attribute")
    out: list[dict[str, Any]] = []
    for name in names:
        for row in global_edit_preview(document, attribute=name, **settings):
            out.append({**row, "attribute": name})
    return out


def global_edit_apply(document: RosterDocument, preview: Sequence[Mapping[str, Any]], attribute: str = "") -> int:
    """Apply a preview; a row's own ``attribute`` (several-attribute pass) wins over ``attribute``. A position goes
    through ``change_position`` (bottom of the new chain, unlocked), the rule every other position edit follows."""

    by_key = {(p.pool, p.index): p for p in document.players}
    count = 0
    for row in preview:
        player = by_key.get((str(row["pool"]), int(row["index"])))
        if player is None:
            continue
        name = str(row.get("attribute") or attribute)
        _require(bool(name), "the preview row names no attribute")
        if name == "position":
            document.change_position(player, int(row["after"]))
        else:
            player.record.set(name, int(row["after"]))
        count += 1
    return count


# --------------------------------------------------------------------------------------------- passes
def advance_years_pro(document: RosterDocument, players: Sequence[Player] | None = None) -> int:
    """Finn's Tools > Auto-update > Advance year: +1 years pro, the same step the game's Postseason rollover takes
    (a rookie, stored 1, becomes 2).  Career-stat history is untouched."""

    field = FIELD_BY_NAME["years_pro"]
    count = 0
    for player in (players if players is not None else document.players):
        current = player.record.values["years_pro"]
        if current < field.maximum:
            player.record.values["years_pro"] = current + 1
            count += 1
    return count


# b81 R10: Finn's Tools > Auto-update > Body type from weight / from BMI, with the thresholds of his
# ENFAutoBodyType.txt (Skinny|Normal|Large|Extra Large boundaries). A value at a boundary takes the bigger body.
BODY_TYPE_THRESHOLDS = {"weight": (200, 270, 300), "bmi": (26.0, 30.0, 35.0)}


def body_mass_index(record: PlayerRecord) -> float | None:
    """Finn's hint: BMI = weight (lb) * 703 / height (in) squared. None without a height."""

    height = record.values["height"]
    return round(record.weight * 703 / (height * height), 1) if height else None


def body_type_preview(document: RosterDocument, method: str, players: Sequence[Player] | None = None,
                      thresholds: Sequence[float] | None = None) -> list[dict[str, Any]]:
    """What Body type from weight (``method="weight"``) or from BMI (``"bmi"``) would change, before it changes it.

    Only named players are considered (unused draft and capacity records keep their bytes). Rows:
    pool, index, name, position, weight, height, bmi, before, after (body codes, see ``BODIES``)."""

    _require(method in BODY_TYPE_THRESHOLDS, "method must be weight or bmi")
    limits = tuple(thresholds) if thresholds is not None else BODY_TYPE_THRESHOLDS[method]
    _require(len(limits) == 3 and list(limits) == sorted(limits), "three thresholds, lowest first")
    rows: list[dict[str, Any]] = []
    for player in (players if players is not None else document.players):
        if not (player.first or player.last):
            continue
        record = player.record
        bmi = body_mass_index(record)
        measure = record.weight if method == "weight" else bmi
        if measure is None:
            continue
        after = sum(1 for limit in limits if measure >= limit)
        before = record.values["body"]
        if after != before:
            rows.append({"pool": player.pool, "index": player.index, "name": player.display,
                         "position": record.position_name, "weight": record.weight,
                         "height": record.values["height"], "bmi": bmi, "before": before, "after": after})
    return rows


def body_type_apply(document: RosterDocument, rows: Sequence[Mapping[str, Any]]) -> int:
    return global_edit_apply(document, [{**row, "attribute": "body"} for row in rows])


def contract_years_change(record: PlayerRecord, name: str, value: int) -> dict[str, int]:
    """b81 R16, Finn's "Years remaining cannot be greater than contract length" (his spelling fixed): the values
    the contract length and years remaining take when ``name`` is set to ``value``. A remaining above the length is
    refused; a length below the remaining takes the remaining down with it."""

    _require(name in ("contract_length", "contract_remaining"), "only the contract years are checked here")
    length = record.values["contract_length"]
    remaining = record.values["contract_remaining"]
    if name == "contract_remaining":
        _require(int(value) <= length, f"Years remaining cannot be greater than the contract length ({length})")
        return {"contract_remaining": int(value)}
    out = {"contract_length": int(value)}
    if remaining > int(value):
        out["contract_remaining"] = int(value)
    return out


def restore_measurements(document: RosterDocument, retail: RosterDocument,
                         players: Sequence[Player] | None = None) -> int:
    """Finn's Restore Weight/Height (+DOB): put the shipped values back from a retail document."""

    index = {(p.pool, p.index): p for p in retail.players}
    keys = ("weight_raw", "height", "birth_month", "birth_day", "birth_year_low", "birth_year_high")
    count = 0
    for player in (players if players is not None else document.players):
        original = index.get((player.pool, player.index))
        if original is None:
            continue
        if any(player.record.values[key] != original.record.values[key] for key in keys):
            for key in keys:
                player.record.values[key] = original.record.values[key]
            count += 1
    return count


COPY_MODES = ("all", "exact", "attributes", "photo")
EXACT_EXTRA_FIELDS = ("pbp_id", "photo_id")        # what Paste Player-Exact Copy adds to Paste in the record (+0x04, +0x06)
COPY_EXCLUDED = frozenset({"college_pointer", "first_name_pointer", "last_name_pointer",
                           "history_pointer", "pbp_id", "photo_id"})

# b81 R7 (Finn parity audit, section 4 T5).  A record also says which roster SLOT it holds, and on a
# SOFTDRINK roster that state is team-unique: KR1, KR2 and PR locks may have one owner per club, a
# locked depth row one owner per position, the IR marker must agree with the club's IR block, and
# +0x08 says NFL player, draft prospect, unused slot or MyCareer class.  Finn's Paste predates all of
# it (his record map calls +0x52/+0x53 padding), and the game's own field-by-field player clone
# (0xC16CD..0xC1DDB) never copies +0x52 or +0x53 either.  So a Paste keeps the target's slot state;
# abilities and their tier travel only when the user asks; the Guardian cap is gear and travels.
#
# b81 finn-r2: the injury state is the whole of it, not only +0x28.  The game's weeks-left and injured bit (+0x22/+0x23,
# Studio field unknown_20_high) and the injury status nibble (+0x27 high, unknown_27_high) belong to the same injury as
# the id at +0x28 (RE_FACTS section 2), so a Paste that kept the id but copied the other player's weeks would leave a
# healthy target "injured" for the source's weeks, or an injured one healthy with an injury id.
PASTE_KEEPS_TARGET = ("player_type", "injured_reserve", "unknown_29_low", "unknown_20_high", "unknown_27_high",
                      "depth_rank", "depth_side", "pool_kind", "star_tag")
PASTE_LOCK_MASK = 0x1F           # unknown_52 bits 0..4: rank, side, KR1, KR2, PR locks (nfl2k5_depth_locks)
PASTE_ABILITY_MASKS = {"unknown_52": 0xE0,         # Speedster, Right-Stick Moves, Juke
                       "unknown_53_high": 0x6F}    # Spin, Truck, Hurdle, Stiff-Arm and the two tier bits
PASTE_GEAR_MASKS = {"unknown_53_high": 0x10}       # the Guardian cap overlay
PASTE_KEPT_TEXT = ("his depth place and locks (rank, side, KR1, KR2, PR), injury and IR state, "
                   "player kind, pool and star tag")

# b81 R15: Finn's Restore Player Data options as field groups. The "spot" group is the roster slot state a Paste also
# keeps (R7): a backup made at another time, or on another save, would put back an old team's depth rows, a returner
# lock another player now holds, or an IR marker with no IR slot, so it is restored only when asked.
PLAYER_DATA_GROUPS: dict[str, tuple[str, ...]] = {
    "ratings": RATING_BYTE_ORDER,
    "abilities": ("unknown_52", "unknown_53_high"),                  # masked: PASTE_ABILITY_MASKS
    "appearance": ("skin_low", "skin_high", "face", "body", "dreads", "hair_style", "eye_black", "helmet",
                   "face_mask", "face_shield", "mouthpiece", "turtleneck", "sleeves", "unknown_0e", "neck_roll", "left_glove_low",
                   "left_glove_high", "right_glove", "left_wrist_low", "left_wrist_high", "right_wrist",
                   "left_elbow_low", "left_elbow_high", "right_elbow", "left_shoe", "right_shoe", "headless",
                   "unknown_53_high"),                                  # masked: the Guardian cap only
    "body": ("height", "weight_raw", "hand", "birth_month", "birth_day", "birth_year_low", "birth_year_high"),
    "contract": ("contract_value", "contract_type", "contract_bonus", "contract_length", "contract_remaining"),
    "identity": ("jersey", "years_pro", "position"),
    "commentary_photo": ("pbp_id", "photo_id"),
    "college": (),
    "spot": PASTE_KEEPS_TARGET + ("unknown_52",),                       # masked: the lock bits; star_tag never
}
PLAYER_DATA_GROUP_LABELS = {
    "ratings": "Ratings (all 28 bytes)", "abilities": "Abilities and their tier",
    "appearance": "Appearance and gear", "body": "Height, weight, hand and birth date",
    "contract": "Contract", "identity": "Number, years pro and position",
    "commentary_photo": "Play-by-play name and photo id", "college": "College (by name)",
    "spot": "Roster spot: depth rank and side, depth and returner locks, injury and IR state, player kind, pool",
}
PLAYER_DATA_DEFAULT_GROUPS = tuple(name for name in PLAYER_DATA_GROUPS if name != "spot")
_PLAYER_DATA_MASKS = {"abilities": PASTE_ABILITY_MASKS, "appearance": PASTE_GEAR_MASKS,
                      "spot": {"unknown_52": PASTE_LOCK_MASK}}


def copy_player(source: PlayerRecord, target: PlayerRecord, *, mode: str = "all",
                abilities: bool = False) -> int:
    """Finn's Paste / Paste-Attributes-Only / Paste-Photo, tailored to a SOFTDRINK roster.

    ``all`` copies everything except college, names, PBP and photo (his own rule) and except the slot
    state in ``PASTE_KEEPS_TARGET`` and the lock bits (b81 R7); ``exact`` (Finn's Paste Player-Exact Copy) is
    ``all`` plus the play-by-play id and the photo id here, with the names and the college sent through the
    document by ``RosterDocument.paste_player``; ``attributes`` copies the 28 rating
    bytes only; ``photo`` copies the portrait id only.  ``abilities`` adds the ability flags and their
    tier (never the locks) to ``all`` or ``attributes``.  Returns how many fields changed.

    This is the raw record copy; on a document use ``RosterDocument.paste_player``, which also sends a
    position change through ``change_position`` (bottom of the new chain, unlocked)."""

    _require(mode in COPY_MODES, "mode must be all, exact, attributes or photo")
    _require(isinstance(abilities, bool), "abilities must be a boolean")
    masks: dict[str, int] = {}
    if mode == "photo":
        keys: Sequence[str] = ("photo_id",)
    elif mode == "attributes":
        keys = RATING_BYTE_ORDER
    else:
        skip = COPY_EXCLUDED | set(PASTE_KEEPS_TARGET) | set(PASTE_ABILITY_MASKS)
        if mode == "exact":
            skip -= set(EXACT_EXTRA_FIELDS)
        keys = tuple(name for name in (f.name for f in FIELDS) if name not in skip)
        masks = dict(PASTE_GEAR_MASKS)
    if abilities and mode != "photo":
        for name, mask in PASTE_ABILITY_MASKS.items():
            masks[name] = masks.get(name, 0) | mask
    count = 0
    for key in keys:
        if target.values[key] != source.values[key]:
            target.values[key] = source.values[key]
            count += 1
    for key, mask in masks.items():
        merged = (target.values[key] & ~mask) | (source.values[key] & mask)
        if merged != target.values[key]:
            target.values[key] = merged
            count += 1
    return count


# ------------------------------------------------------------------------------------------- find (b81 R1)
FIND_LIST_KINDS = ("team", "reserve", "free_agent", "draft_class", "pool")


def player_location(document: RosterDocument, player: Player) -> tuple[str, int]:
    """Which list on the Rosters page shows ``player``: ``("team", club)``, ``("reserve", club)``,
    ``("team", squad)`` for someone only on an extra squad, else ``("free_agent" | "draft_class" | "pool", -1)``.

    A club wins over the all-star and all-time squads that may also list him; a reserve is shown under
    his club's Reserves row; a draft slot or unused capacity record has no list of its own."""

    owner = document.reserve_owner.get((player.pool, player.index))
    if owner is not None:
        return ("reserve", owner)
    club = document.club_of(player)
    if club is not None:
        return ("team", club)
    if player.teams:
        return ("team", min(player.teams))
    if player.group in ("free_agent", "draft_class", "pool"):
        return (player.group, -1)
    return ("", -1)


def find_players(document: RosterDocument, text: str = "", *, positions: Sequence[int] = (),
                 years_pro: int | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    """Finn's Search > Find Player(s), over the whole league rather than the open list.

    ``text`` matches first name, last name, the full name, ``Last, First`` (Finn's order) or the college,
    ignoring case; every word must match somewhere.  ``positions`` keeps those position codes (empty = all);
    ``years_pro`` keeps one stored value (1 = rookie).  Players with no name at all (unused draft and
    capacity records) are never returned.  Rows are ``{"player", "where", "location"}``, last-name prefix
    hits first, then by last and first name; ``where`` is the membership text the header card prints."""

    needle = " ".join(str(text or "").replace(",", " ").split()).casefold()
    words = needle.split()
    wanted = {int(code) for code in positions}
    hits: list[Player] = []
    for player in document.players:
        if not (player.first or player.last):
            continue
        values = player.record.values
        if wanted and values["position"] not in wanted:
            continue
        if years_pro is not None and values["years_pro"] != int(years_pro):
            continue
        if words:
            haystack = f"{player.first} {player.last} {player.college}".casefold()
            if not all(word in haystack for word in words):
                continue
        if player_location(document, player)[0] == "":
            continue
        hits.append(player)
    first = words[0] if words else ""
    hits.sort(key=lambda p: (not p.last.casefold().startswith(first), p.last.casefold(), p.first.casefold(),
                             p.pool, p.index))
    if limit is not None:
        hits = hits[:max(0, int(limit))]
    where = document._membership_map({t.index: t.slots for t in document.teams}, document.free_agents,
                                     document.reserves) if hits else {}
    return [{"player": p, "where": where.get(p.offset, ""), "location": player_location(document, p)} for p in hits]


# -------------------------------------------------------------------------------------------- repairs
# Finn's editor repairs one thing silently on load and reports it afterwards ("Repaired N headless
# players. Be sure to save file if everything looks OK."): a set +0x0C bit 7, which renders the model
# without a head (§14.3 of the RE report; the retail disc itself ships one, Carlos Joseph, T, a free
# agent, +0x0C = 0xB6).  The studio plans every mechanical repair it can prove, shows the list, and
# applies it only when asked -- never silently -- with a receipt and an undo.
REPAIR_KINDS = ("headless", "retired_position", "team_count", "duplicate_slot", "duplicate_free_agent")


def plan_repairs(document: RosterDocument) -> list[dict[str, Any]]:
    """What Check & repair would change, as data.  Nothing is touched."""

    plans: list[dict[str, Any]] = []
    for player in document.players:
        record = player.record
        if record.values["headless"]:
            byte = document.body[player.offset + 0x0C]
            plans.append({"kind": "headless", "pool": player.pool, "index": player.index,
                          "player": player.display,
                          "detail": f"{player.display}: +0x0C bit 7 is set (0x{byte:02X}); clear it so the "
                                    f"model renders with a head (0x{byte & 0x7F:02X})"})
        code = record.values["position"]
        if player.pool == "primary" and is_retired_position(code, document.scheme):
            instead = replacement_position_code(code, document.scheme)
            plans.append({"kind": "retired_position", "pool": player.pool, "index": player.index,
                          "player": player.display, "from": code, "to": instead,
                          "detail": f"{player.display}: carries {position_name(code, 'retail')} (code {code}), "
                                    f"retired on this {SCHEME_TITLES[document.scheme]} roster; move him to "
                                    f"{position_name(instead, document.scheme)} (code {instead})"})
    for team in document.teams:
        if not team.clean_parse:
            plans.append({"kind": "team_count", "team_index": team.index, "team": team.display,
                          "count": team.player_count, "resolved": len(team.slots),
                          "detail": f"{team.display}: the count byte says {team.player_count} but only "
                                    f"{len(team.slots)} pointers resolve; set the count to {len(team.slots)} and "
                                    f"zero the rest of the list"})
        seen: set[int] = set()
        duplicates = []
        for offset in team.slots:
            if offset in seen:
                duplicates.append(document.by_offset[offset].display)
            seen.add(offset)
        if duplicates:
            plans.append({"kind": "duplicate_slot", "team_index": team.index, "team": team.display,
                          "players": duplicates,
                          "detail": f"{team.display}: listed twice: {', '.join(duplicates)}; keep the first "
                                    f"entry and compact the list"})
    seen = set()
    duplicates = []
    for offset in document.free_agents:
        if offset in seen:
            duplicates.append(document.by_offset[offset].display)
        seen.add(offset)
    if duplicates:
        plans.append({"kind": "duplicate_free_agent", "players": duplicates,
                      "detail": f"free-agent list: listed twice: {', '.join(duplicates)}; keep the first entry"})
    return plans


def apply_repairs(document: RosterDocument, plans: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Apply the planned repairs and say exactly what was done (Finn's notice, itemised)."""

    chosen = list(plans) if plans is not None else plan_repairs(document)
    by_key = {(p.pool, p.index): p for p in document.players}
    counts: dict[str, int] = {kind: 0 for kind in REPAIR_KINDS}
    lines: list[str] = []
    lists_touched = False
    for plan in chosen:
        kind = str(plan.get("kind"))
        _require(kind in REPAIR_KINDS, f"unknown repair {kind!r}")
        if kind in ("headless", "retired_position"):
            player = by_key.get((str(plan.get("pool")), int(plan.get("index", -1))))
            if player is None:
                lines.append(f"skipped: no record {plan.get('pool')} #{plan.get('index')}")
                continue
            if kind == "headless":
                if not player.record.values["headless"]:
                    continue
                player.record.values["headless"] = 0
            else:
                player.record.values["position"] = int(plan["to"])
        elif kind == "team_count":
            team = document.teams[int(plan["team_index"])]
            team.player_count = len(team.slots)
            team.clean_parse = True
            team.repaired = True
            lists_touched = True
        elif kind == "duplicate_slot":
            team = document.teams[int(plan["team_index"])]
            kept: list[int] = []
            for offset in team.slots:
                if offset not in kept:
                    kept.append(offset)
            team.slots = kept
            lists_touched = True
        elif kind == "duplicate_free_agent":
            kept = []
            for offset in document.free_agents:
                if offset not in kept:
                    kept.append(offset)
            document.free_agents = kept
            lists_touched = True
        counts[kind] += 1
        lines.append(str(plan.get("detail", kind)))
    if lists_touched:
        document._reindex_membership()
    summary = []
    if counts["headless"]:
        summary.append(f"Repaired {counts['headless']} headless player{'s' if counts['headless'] != 1 else ''}")
    if counts["retired_position"]:
        summary.append(f"moved {counts['retired_position']} player(s) off a retired position code")
    if counts["team_count"]:
        summary.append(f"fixed {counts['team_count']} team count byte(s)")
    if counts["duplicate_slot"] or counts["duplicate_free_agent"]:
        summary.append(f"removed {counts['duplicate_slot'] + counts['duplicate_free_agent']} duplicate list entr"
                       f"{'y' if counts['duplicate_slot'] + counts['duplicate_free_agent'] == 1 else 'ies'}")
    return {"applied": sum(counts.values()), "counts": counts, "lines": lines,
            "summary": ("; ".join(summary) + ". Check the roster before you write it.") if summary else "Nothing to repair."}


# --------------------------------------------------------------------------------------------- checks
# Keyed by the CODE, not the label: the number a position is allowed to wear follows the pool the
# record is in, so a one-pool EDGE (16) keeps the defensive-end range and a one-pool LB (11) keeps
# the linebacker range whatever the disc prints.  The name-keyed table is the retail view of the
# same numbers and stays for callers that already import it.
JERSEY_RANGES_BY_CODE: dict[int, tuple[int, int]] = {
    0: (1, 19), 1: (1, 19), 2: (1, 19), 3: (10, 89), 9: (40, 89),
    7: (20, 49), 8: (20, 49), 4: (20, 49), 5: (20, 49), 6: (20, 49),
    12: (50, 79), 13: (50, 79), 14: (50, 79), 15: (50, 99), 16: (50, 99),
    10: (40, 59), 11: (40, 59),
}
JERSEY_RANGES: dict[str, tuple[int, int]] = {
    POSITIONS[code]: span for code, span in sorted(JERSEY_RANGES_BY_CODE.items())
}


def jersey_range(code: int) -> tuple[int, int]:
    return JERSEY_RANGES_BY_CODE.get(int(code), (0, 99))


def jersey_ranges(code: int, year: int, scheme: str = "retail") -> tuple[tuple[int, int], ...]:
    """Rule 5-1-2 numbering under the 2021 expansion and the 2023 adoption of zero."""
    if year < 2021:
        return (jersey_range(code),)
    low = 0 if year >= 2023 else 1
    if code == 0 or code in (1, 2) and year < 2023:
        return ((low, 19),)
    if code in (1, 2):
        return ((low, 49), (90, 99))
    if code in (3, 7, 8, 9):
        return ((low, 49), (80, 89))
    if code in (4, 5, 6):
        return ((low, 49),)
    if code in (10, 11):
        return ((low, 59), (90, 99))
    if code in (12, 13, 14):
        return ((50, 79),)
    if code in (15, 16):
        # The merged EDGE pool includes players registered as outside linebackers.
        return ((low if code == 16 and scheme == "one_pool" else 50, 79), (90, 99))
    return ((0, 99),)


def validate(document: RosterDocument, players: Sequence[Player] | None = None) -> list[dict[str, Any]]:
    """The validation cards: jersey ranges per position, rating bounds, pool budget, measurements."""

    findings: list[dict[str, Any]] = []
    season = document.reference_year or document.base_year
    # The game stores designated long snappers in other position pools (usually C). The NFL permits
    # special positions to request other numbers (Rule 5-1-2); the club's actual LS slot is authoritative.
    snappers = {t.slots[slot] for t in document.teams[:CLUB_TEAM_COUNT]
                for slot in [document._specialists(t)[4]] if slot < len(t.slots)}
    for player in (players if players is not None else document.players):
        record = player.record
        position = record.position_name
        ranges = (((0, 99),) if season >= 2021 and player.offset in snappers
                  else jersey_ranges(record.values["position"], season, document.scheme))
        number = record.values["jersey"]
        if player.group not in ("draft_slot", "draft_capacity") and not any(lo <= number <= hi for lo, hi in ranges):
            valid = " or ".join(f"{lo}-{hi}" for lo, hi in ranges)
            findings.append({"level": "warning", "player": player.display, "check": "jersey",
                             "detail": f"#{number} is outside the NFL range {valid} for a {position}"})
        if is_retired_position(record.values["position"], document.scheme):
            instead = replacement_position_code(record.values["position"], document.scheme)
            findings.append({"level": "warning", "player": player.display, "check": "position",
                             "detail": f"carries {position_name(record.values['position'], 'retail')} "
                                       f"(code {record.values['position']}), which this roster's "
                                       f"{SCHEME_TITLES[document.scheme]} scheme retired; the game "
                                       f"lists him under a filter row no team fills. Move him to "
                                       f"{position_name(instead, document.scheme)}"})
        for name in RATING_BYTE_ORDER:
            if record.values[name] > RATING_MAX:
                findings.append({"level": "warning", "player": player.display, "check": "rating",
                                 "detail": f"{RATING_LABELS[name]} = {record.values[name]} is above 99 "
                                           "(the game clamps on import; Finn's Large Attributes allows it)"})
        if record.values["height"] and not 60 <= record.values["height"] <= 84:
            findings.append({"level": "error", "player": player.display, "check": "height",
                             "detail": f"{record.values['height']} inches is outside 5'0\"-7'0\""})
        if record.birth_date is None and record.values["birth_month"]:
            findings.append({"level": "warning", "player": player.display, "check": "birth date",
                             "detail": "the stored month/day/year is not a real date"})
        if (record.birth_date is not None and document.reference_year is not None
                and player.pool == "primary" and record.values["player_type"] & FLAG_NFL_PLAYER):
            from .nfl2k5_roster_ages import age_on_september_1, MIN_AGE, MAX_AGE
            age = age_on_september_1(record.birth_date, document.reference_year)
            if not MIN_AGE <= age <= MAX_AGE:
                findings.append({"level": "warning", "player": player.display, "check": "season age",
                                 "detail": f"age {age} on September 1, {document.reference_year} is outside "
                                           f"{MIN_AGE}..{MAX_AGE}; review the birth date and source season"})
        if (record.values["years_pro"] == 0 and player.pool == "primary" and record.values["player_type"] & FLAG_NFL_PLAYER
                and (player.offset in document.free_agents
                     or any(document.teams[t].is_club for t in player.teams))):
            findings.append({"level": "warning", "player": player.display, "check": "years pro",
                             "detail": "0 years pro prints as 0 on the card; the game's rookie is 1 (it prints R) and "
                                       "retail never stores 0 on a club or free agent. nflverse years_exp counts "
                                       "completed seasons: add 1 (years_pro_from_years_exp)"})
        if (record.values["contract_remaining"] > record.values["contract_length"] and player.pool == "primary"
                and record.values["player_type"] & FLAG_NFL_PLAYER):
            findings.append({"level": "warning", "player": player.display, "check": "contract",
                             "detail": f"{record.values['contract_remaining']} years remaining on a "
                                       f"{record.values['contract_length']}-year contract (Finn refused this)"})
        if record.values["headless"]:
            findings.append({"level": "error", "player": player.display, "check": "headless",
                             "detail": "+0x0C bit 7 is set; this model renders without a head "
                                       "(Finn's editor clears it on load)"})
    findings.extend(validate_membership(document))
    free = document.names.free_bytes
    findings.append({"level": "info", "player": "", "check": "name pool",
                     "detail": f"{document.names.capacity_bytes} bytes hold {len(document.names.blocks)} "
                               f"strings; {free} bytes free"})
    return findings


def validate_membership(document: RosterDocument) -> list[dict[str, Any]]:
    """The team-list checks: Finn's 42 / 54, duplicate pointers, a player on two clubs, an unclean
    count byte, and how full the free-agent list is."""

    findings: list[dict[str, Any]] = []
    for team in document.teams:
        if team.is_club and document.modern_ir:
            numbers: dict[int, list[Player]] = {}
            off_roster = document.projected_ir_players(team.index)
            for offset in team.slots:
                if offset not in off_roster:
                    p = document.by_offset[offset]
                    numbers.setdefault(p.record.values["jersey"], []).append(p)
            for number, duplicates in numbers.items():
                if len(duplicates) > 1:
                    findings.append({"level": "warning", "player": team.display, "check": "duplicate jersey",
                                     "detail": f"#{number} is shared by active players " +
                                               ", ".join(p.display for p in duplicates)})
        if not team.clean_parse:
            findings.append({"level": "error", "player": team.display, "check": "team list",
                             "detail": f"the count byte says {team.player_count} players but only "
                                       f"{len(team.slots)} pointers resolve"})
        if len(set(team.slots)) != len(team.slots):
            findings.append({"level": "error", "player": team.display, "check": "team list",
                             "detail": "the same player record is listed twice"})
        active = document.active_count(team.index)
        maximum = document.active_limit(team.index)
        if team.is_club and 0 < active < TEAM_MIN_PLAYERS:
            findings.append({"level": "warning", "player": team.display, "check": "roster size",
                             "detail": f"{active} players on the active roster; Finn's editor keeps every club at "
                                       f"{TEAM_MIN_PLAYERS} or more"})
        if active > maximum:
            findings.append({"level": "warning", "player": team.display, "check": "roster size",
                             "detail": f"{active} active players, above the {maximum}-man cap "
                                       "(the game carries up to 65 through the offseason and trims "
                                       "the tail at the season gate)"})
    for player in document.players:
        if len([t for t in player.teams if document.teams[t].is_club]) > 1:
            findings.append({"level": "error", "player": player.display, "check": "team list",
                             "detail": "listed on two clubs: "
                                       + ", ".join(document.teams[t].abbreviation for t in player.teams)})
    findings.append({"level": "info", "player": "", "check": "free agents",
                     "detail": f"{len(document.free_agents)} of {document.free_agent_capacity} pointer slots used"})
    return findings


__all__ = [
    "ATTRIBUTE_CARDS", "BODIES", "CONTRACT_BONUSES", "CONTRACT_TYPES", "CSV_COLUMNS", "EDITS_SCHEMA",
    "ELBOWS", "ENUMS", "FACE_SHIELDS", "FIELDS", "FIELD_BY_NAME", "GLOVES", "HANDS", "HELMETS",
    "JERSEY_RANGES", "JERSEY_RANGES_BY_CODE", "KICKING_STYLE_PRESETS", "NECK_ROLLS", "POSITIONS",
    "POSITION_ALIASES", "POSITION_CODE_BY_TEXT", "POSITION_GROUPS", "POSITION_LONG_NAMES",
    "POSITION_SCHEMES", "OVERALL_WEIGHTS", "OVERALL_WEIGHTS_BY_CODE", "RATING_PROFILE_BY_CODE",
    "FRONT_CODES", "RETAIL_PRIMARY_POSITION_CENSUS", "SCHEME_CHIP_ORDER", "SCHEME_GROUP_CODES",
    "SCHEME_PATCH_NAMES",
    "SCHEME_POSITION_LONG_NAMES", "SCHEME_POSITION_NAMES", "SCHEME_RETIRED_CODES",
    "SCHEME_RETIRED_REPLACEMENT", "SCHEME_TITLES", "ENUM_OLB", "ENUM_ILB", "ENUM_DT", "ENUM_DE",
    "check_position_code", "chip_order", "detect_scheme", "detect_scheme_from_data",
    "detect_scheme_from_states", "inspect_states", "is_retired_position", "jersey_range",
    "key_ratings", "live_position_codes", "normalise_scheme", "position_code", "position_groups",
    "position_long_name", "position_name", "position_names", "rating_profile",
    "replacement_position_code", "retired_position_codes",
    "POWER_RUN_STYLES", "POWER_RUN_STYLE_THRESHOLDS", "POWER_RUN_STYLE_VALUES",
    "RATING_BYTE_ORDER", "RATING_LABELS", "RATING_MAX", "RATING_MAX_LARGE", "RATING_UI_ORDER",
    "RETAIL_BODY_SHA256", "SCRAMBLE_AGILITY_THRESHOLD", "SCRAMBLE_PRESETS", "STYLE_RATINGS",
    "THROW_STYLES", "VIRTUAL_FIELDS", "WHERE_OPERATORS",
    "SHOES", "SIG_KEY", "XBASED_SIG_KEY", "SAVE_SIGNERS", "signing_key", "signer_name", "SLEEVES", "TURTLENECKS", "WRISTS", "YES_NO", "Allocation", "Field",
    "Player", "PlayerRecord", "RosterDocument", "RosterPoolFull", "RosterRecordError",
    "SaveContainer", "StringPool", "TeamRecord", "MembershipRefused", "TEAM_MIN_PLAYERS",
    "TEAM_MAX_PLAYERS", "TEAM_SLOTS", "CLUB_TEAM_COUNT", "FLAG_PROSPECT", "FLAG_NFL_PLAYER", "finn_ir_marker",
    "MSG_DRAFT_CLASS", "MSG_FREE_AGENT_IR", "MSG_RELEASE_MAX_FREE_AGENTS", "MSG_RELEASE_MINIMUM",
    "MSG_SIGN_MAX_PLAYERS", "DRAFT_CLASS_WHY", "FREE_AGENT_LIST_CAP", "replay_moves", "validate_membership",
    "REPAIR_KINDS", "plan_repairs", "apply_repairs", "PLAYER_DATA_ENTRY_SIZE", "PLAYER_DATA_TRAILER",
    "PlayerDataEntry", "export_player_data", "import_player_data", "read_player_data",
    "CreatePlayerTemplate", "CREATE_PLAYER_TEMPLATE_SLOTS", "CREATE_PLAYER_TEMPLATE_SLOT_OFFSETS",
    "CREATE_PLAYER_TEMPLATE_DEFAULT", "CREATE_PLAYER_TEMPLATE_MAX", "RETAIL_CREATE_PLAYER_TEMPLATES",
    "apply_template", "create_player_templates", "read_templates", "templates_for_position",
    "PORTRAIT_REPORT", "PBP_NUMBER_BASE", "PBP_NUMBER_FALLBACK", "pbp_name_index", "portrait_index",
    "ROOKIE_YEARS_PRO", "YEARS_PRO_MAX", "accrued_seasons", "is_rookie_years_pro", "years_pro_for_season",
    "years_pro_from_years_exp", "years_pro_label",
    "advance_years_pro", "apply", "apply_body",
    "body_mass_index", "body_type_apply", "body_type_preview", "changed_ranges", "contract_years_change", "copy_player",
    "ranges_touch", "neutral_history", "HISTORY_CLEAR_WORDS", "HISTORY_CLEAR_FIELDS", "HISTORY_END_BIT",
    "HISTORY_POSTSEASON_BIT",
    "depth_slot_names", "DEPTH_FIELDS", "DEPTH_LOCK_BITS", "PAIRED_DEPTH_CODES",
    "find_players", "global_edit_preview_many", "player_location", "decode_record", "edits_document", "encode_record", "encoded_size",
    "export_csv", "field_coverage", "find_block_base", "global_edit_apply", "global_edit_preview",
    "import_csv", "load_body", "load_image", "load_save", "read_edits", "read_utf16z",
    "resource_status", "restore_measurements", "save_document", "sign_save", "status",
    "validate", "validate_name", "verify_extra",
    "PBP_REPLACED", "commentary_id", "repair_commentary_body", "repair_commentary_resource",
]
