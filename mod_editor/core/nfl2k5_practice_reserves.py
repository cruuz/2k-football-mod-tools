"""Include reserves in Franchise Free Practice's disposable game roster.

Replace the complete retail staging function at 0x61730 in place. ECX/EDX
are the two source teams; 0xB30864/0xB30A58 are the two 500-byte game copies.
Each side already has capacity for 65 84-byte player copies. Only the copies
get active+reserve counts, and only for league type 2 (Franchise), game modes 0..2.
Mode 3 (training) and every game-day mode retain the retail active-only view.

b780 modes2 (Q27): league type 2 is Franchise (a new franchise calls 0xC7570 with 2 at 0x13EE19; the Tournament
setups 0x2C5349 / 0x2C5479 pass 1). Revisions before this tested type 1, so Franchise Free Practice never included the
practice-squad reserves (a Tournament has none). The staging now tests 2; the roster arena growth runtime's own
staging (tools/roster_arena/lifecycle.h, arena_stage) is corrected the same way. A staging routine with the earlier
test reads "previous" and apply() upgrades it in place (one byte).

b81 freeze: MyCareer Practice hung on the loading screen. 0x136E00 clears a table with one
8-byte entry per loaded man (0xBB8590, 130 entries: two rosters of 65) and sets each entry's second word, but the retail
loop steps to the next entry before it writes. The 130th man's write lands on 0xBB89A4, the word after the table, which
0x136D40 hands out as a player: 0x18B4C6 then reads [1+0x18] and the console stops on LOADING. Retail never loads 130
men; Practice with this patch does as soon as both clubs carry 53 + 12. The same three instructions now write first and
step afterwards, so every man's entry is set and nothing behind the table is. A disc without it reads "previous".

No cave, new runtime flag, source-roster mutation, or save-format change.
Requires the practice-squad runtime and Franchise Practice patch first.
This is bounded-function verified; controller/rendering acceptance is manual.
"""
from __future__ import annotations

import struct

from . import nfl2k5_franchise_practice as fp
from . import nfl2k5_practice_squad as ps
from . import nfl2k5_rdata_sites as rdata
from .nfl2k5_draft_ai import _Asm

STAGE_VA = 0x61730
STAGE_SIZE = 0xAB
TEAM_COPIES = (0xB30864, 0xB30A58)
PLAYER_COPIES = (0xB30C4C, 0xB321A0)
COPY_PLAYERS_VA = 0xC3C60
LEAGUE_VA = 0xE576A0
LEAGUE_FRANCHISE = 2               # 0xC7570: 0 none, 1 Tournament, 2 Franchise
PREVIOUS_LEAGUE = 1                # beta-61 .. v0.9 RC tested Tournament by mistake
MODE_VA = 0xE5FF80
UPGRADES_PREVIOUS = True
RETAIL_STAGE = bytes.fromhex(
    "b86408b3002bc8568b3401893083c0043d580ab30072f1b8580ab3008bca2bc88b1401"
    "891083c0043d4c0cb30072f1ba4c0cb300b96408b300e8f22406008a0d8009b30033c0"
    "84c97620b94c0cb300b201890c856408b3008851340fb6358009b3004083c1543bc67ce7"
    "baa021b300b9580ab300e8b72406008a0d740bb30033c084c97624b9a021b300b2028d64"
    "2400890c85580ab3008851340fb635740bb3004083c1543bc67ce75ec3")
TABLE_VA = 0x136EFB
RETAIL_TABLE = bytes.fromhex("83c608 8bc8 c70601000000")     # add esi,8; mov ecx,eax; mov [esi],1
TABLE = bytes.fromhex("c70601000000 83c608 8bc8")
RETAIL_COPY_PLAYERS = bytes.fromhex(
    "8a811c0100005333db84c076365556578d7a543bd78b34998bc273128d6424008b2e"
    "892883c00483c6043bc772f20fb6811c01000083c25483c754433bd87cd35f5e5d5bc3")


class PracticeReservesError(ValueError):
    """Unsupported staging bytes or absent prerequisites."""


def code(league: int = LEAGUE_FRANCHISE, capped: bool = True) -> bytes:
    """``capped`` (b81): a club count past the 65 player copies, only possible in a damaged save, is staged as 65."""
    a = _Asm(STAGE_VA)
    a.b("53 56 57 55 52")                    # save nonvolatiles and home source
    a.b("8bf1 bf6408b300 b97d000000 f3a5")    # copy away's 125 dwords
    a.b("5e b97d000000 f3a5")                # copy home to the following team
    a.b("bb6408b300 bf4c0cb300 bd01000000")   # team, players, side tag
    a.label("side")
    a.b("833da076e500" + f"{league:02x}")     # league == Franchise (2; revision 1 compared 1, the Tournament)
    a.j8("75", "copy")
    a.b("833d80ffe50002")                    # unsigned mode <= 2
    a.j8("77", "copy")
    # GCC's private static helper uses EAX=team (observed machine ABI).
    # ps.status pins the entire generated runtime before accepting this call.
    a.b("8bc3")
    a.call(ps.SYMBOLS["reserve_count"])
    a.b("85c0")
    a.j8("7e", "copy")                      # zero or invalid: retain active view
    a.b("00831c010000")                      # expand only the game copy
    a.b("c6839b01000000 66c783f20100000000")  # game copy has no hidden reserve tail
    a.label("copy")
    if capped:
        a.b("80bb1c01000041")                # cmp byte [ebx+0x11c],65
        a.j8("76", "fits")
        a.b("c6831c01000041")
        a.label("fits")
    a.b("8bcb 8bd7")
    a.call(COPY_PLAYERS_VA)
    a.b("0fb68b1c010000 33f6 85c9")
    a.j8("74", "next")
    a.label("player")
    a.b("893cb3 8bc5 884734 83c754 46 3bf1") # repoint copy, set side, next slot
    a.j8("72", "player")
    a.label("next")
    a.b("45 81c3f4010000 bfa021b300 83fd03")
    a.j8("75", "side")
    a.b("5d 5f 5e 5b c3")
    result = a.assemble()
    if len(result) > STAGE_SIZE:
        raise PracticeReservesError("staging replacement exceeds the retail routine")
    return result


def stage_sites(league: int = LEAGUE_FRANCHISE, capped: bool = True) -> list[tuple[str, int, bytes, bytes]]:
    return [("practice_reserve_staging", STAGE_VA, RETAIL_STAGE,
             code(league, capped).ljust(STAGE_SIZE, b"\x90"))]


#: earlier stagings, each upgraded in place: beta 80 (Franchise, no cap) and beta 61 .. v0.9 RC (Tournament by mistake)
EARLIER = ((LEAGUE_FRANCHISE, False), (PREVIOUS_LEAGUE, False))


def _earlier(payload: bytes):
    return next((stage_sites(*form) for form in EARLIER if rdata.status(payload, stage_sites(*form)) == "applied"), None)


def table_sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("loaded_men_table", TABLE_VA, RETAIL_TABLE, TABLE)]


def sites(league: int = LEAGUE_FRANCHISE) -> list[tuple[str, int, bytes, bytes]]:
    return stage_sites(league) + table_sites()


def status(payload: bytes) -> str:
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    try:
        from . import nfl2k5_roster_arena_growth as growth
        normalized = growth.project(payload)
        at = rdata.offset_of(payload, COPY_PLAYERS_VA)
        actual = payload[at:at + len(RETAIL_COPY_PLAYERS)]
        if actual != RETAIL_COPY_PLAYERS:
            # MyCareer delegates only this helper's six-byte entry. Accept it
            # only with its complete sealed allocation and exact hook set.
            from . import nfl2k5_my_career as career
            if (actual[6:] != RETAIL_COPY_PLAYERS[6:] or
                    career.status(payload) not in ("applied", "previous")):   # b780 n6: the beta-79 MyCareer too
                return "foreign"
        # the grown roster arena projects its overflow block away before the retail-site check
        state = rdata.status(normalized, stage_sites())
        if state == "foreign" and _earlier(normalized):
            state = "previous"
        table = rdata.status(payload, table_sites())
        if table == "foreign" or (table == "applied" and state == "retail"):
            return "foreign"
        if table == "retail" and state == "applied":     # through beta 81's previews: the loop writes past the table
            state = "previous"
        if state in ("applied", "previous") and (ps.status(payload) != "applied" or fp.status(payload) != "applied"):
            return "foreign"
        return state
    except (ValueError, struct.error, IndexError):
        return "foreign"


def apply(payload: bytes) -> tuple[bytes, dict[str, object]]:
    if ps.status(payload) != "applied" or fp.status(payload) != "applied":
        raise PracticeReservesError("apply practice squads and Franchise Practice first")
    if status(payload) == "foreign":
        raise PracticeReservesError("foreign practice staging routine or player-copy helper")
    from . import nfl2k5_roster_arena_growth as growth
    grown = growth.status(payload) in ('applied', 'previous')      # its own staging replaces the one here
    try:
        edits = [] if rdata.status(payload, table_sites()) == "applied" else table_sites()
        if not grown and rdata.status(payload, stage_sites()) != "applied":
            old = _earlier(payload)
            if old:                                  # an earlier staging becomes this one in place
                edits += [(name, va, was[3], new) for (name, va, _b, new), was in zip(stage_sites(), old)]
            else:
                edits += stage_sites()
        if not edits:
            return payload, {"already_applied": True, "changed_bytes": 0, "edits": [], "overflow_projection": grown}
        patched, receipt = rdata.apply(payload, edits, "Practice reserves")
    except rdata.RdataSiteError as exc:
        raise PracticeReservesError(str(exc)) from exc
    return patched, {**receipt, "runtime_verified": False, "league_type": LEAGUE_FRANCHISE,
                     "practice_modes": [0, 1, 2], "game_day_active_only": True,
                     "source_roster_mutated": False, "new_cave_bytes": 0,
                     "code_bytes": len(code()), "in_game_management": False}
