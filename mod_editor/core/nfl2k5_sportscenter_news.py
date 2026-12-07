"""SportsCenter news with modern injured reserve, and the news windows across a save and load (b81 sportscenter / sn5).

How SportsCenter finds its stories (static reading of the USA executable): the weekly show never reads a player's
injury fields. It reads the franchise news ledger, a 600-row ring
at 0xE3F070 (writer 0x2BFDF0, next-write cursor 0xE3F06C) that the game saves with the franchise. Two window starts
split it: 0xE3F064 ("this window", set by the rollover 0x2BFDD0 at the start of each weekly advance) and 0xE3F068 (the
window before). The injury segment's begin 0x21E2E0 builds its pages from:
  * kind-12 rows of this window (placed on injured reserve): the Injured Reserve page (list 0xC13C90, top five);
  * kind-10 rows of the last two windows (injuries, posted by the end-of-game merge through 0x247160): skipped when
    0x247110 finds the player in the retail 5-slot IR table 0xE421E0, otherwise filed under the club the segment finds
    by walking every club's active list (0x21E444..0x21E483) in the AFC, NFC and NFL lists or as the Major Injury.
Wingo's lines are event 181 of the wrapup director (dir_wrapup.iff); every recorded line of the Injured Reserve page
says the player is done for the season (lines.bin 3215-3231), because retail injured reserve was season-ending.

What breaks with modern injured reserve (nfl2k5_injured_reserve: up to 20 a club, a 4-game minimum, returns), and the
fix (R2 + SN5, installed only when modern injured reserve is on, the owner's mode bit 0):
  R2a The IR page took every placement of the week, so a 4-week stint was called "done for the year". At 0x21E37D the
      kind-12 loop's score call (0x21DAF0) goes through a cave that keeps the game's score only when the game's own
      duration class 0x21DA50 is 2 or more (out for the playoffs, the season, or career); otherwise it returns the
      score the game gives an excluded player (-FLT_MAX, [0x4FA0B8]). Only season-ending placements reach that page.
  R2b The kind-10 loop's IR skip asked the 5-slot mirror only, so most modern IR players came back on the injury lists
      and a short stint never showed with its weeks. At 0x21E3FC the skip asks instead whether the player is on this
      week's IR page (list 0xC13C90, built just before); every other injured man is listed with his weeks out.
  R2c The IR owner takes a player off his club, so the club walk found nobody and left the last club walked in the
      entry (the wrong club and conference). At 0x21E47C, when the walk runs out, the cave puts back the row's own
      club (dword 2 of the kind-10 row, which 0x247160 always fills).
  SN5 Modern-IR store awareness (review N2, SCNEWS2): an internal helper reads the IR owner's private store (pinned to
      store magic "62IR" and version 1 at ``nfl2k5_injured_reserve.store_va``):
      * if a player is on modern IR and either ``entry.flags & F_SEASON`` or ``club.returns >= 8``, he stays out for
        the season: ``0x21DA5C`` (inside ``0x21DA50``) forces his duration class to season-ending (3 in regular season,
        2 in playoffs; 4 kept if career-ending), so R2a puts him on the IR page, R2b keeps him off the regular lists,
        the cards and rows show "Out for Season" / "season", and Wingo's duration variables match;
      * if a player is on modern IR with fewer than ``4 - games_missed`` weeks left (4-game IR minimum, ``base``
        compared against the club's played cells in the schedule grid ``0xE57C40`` when ``stage >= 8``), his effective
        weeks out is floored to ``4 - games_missed`` at ``0x21DA5C`` (duration class), ``0x21DC9C`` (list row "%d"),
        ``0x21DE04`` (Major / single card "Out %d week%s"), ``0x21E0E4`` (featured list card "Out %d week%s"), and
        ``0x21ED04`` (Wingo variable 49 "for N weeks").
And, always (R3 + SC3):
  * R3 (0x2D0EE3, inside front-office reader 0x2D0CE0): the franchise loader restores the ledger cursor only, never
    the two window starts it saved (F+0x3324, F+0x3328, written by 0x2D0938). After a cold load both are 0, so the
    windows ran from slot 0; loading a second franchise kept the first one's. At 0x2D0EE3 the cave restores the cursor
    as before and both window starts when each is a ring slot (below 600); anything else keeps retail's behaviour.
  * Trade-segment NULL-player badge guard (SCNEWS3, 0x0006C0B0): the SportsCenter Trade segment renderer 0x21B5F0 calls
    0x6C0B0(badge_kind=ecx, player=edx, team, matrix, alpha) for 6 floating prism tiles (team logo ecx=0, jersey ecx=1,
    position ecx=2 on each side) using each side's best_player ([0xC12F74] / [0xC12FA4]) without checking for NULL.
    Any player-for-pick or pick-for-pick trade (every beta 81 CPU/QB trade) leaves at least one side's best_player NULL;
    0x6C0B0 then dereferences [NULL+0x20] at 0x6C367 (ecx=1) or [NULL+0x35] at 0x6C241 (ecx=2), faulting the console
    into KeBugCheckEx(0x1E) and freezing SportsCenter on the preceding box score. At 0x6C0B0 the cave returns cleanly
    (ret 0xC) whenever ecx != 0 and edx == 0, while keeping team logos (ecx=0) and valid player badges untouched.
  * News-ledger ring-wrap termination (SCNEWS3, 0x002BFF00 and 0x002BFF80): in the ledger iterators 0x2BFED0 (first)
    and 0x2BFF40 (next), wrapping slot 600 -> 0 did not compare against the end cursor (edx / esi); when LEDGER_CURSOR
    landed on 0 with THIS_WINDOW != 0 (~1 in 600 weeks), both iterators looped forever. Both wrap sites now compare
    0 against the end cursor and return NULL on match.
  * Multi-trade temp-buffer reset (SCNEWS3, 0x0021B3C3): in the trade segment's begin 0x21B1F0, when a trade group
    scored <= best_score, 75 52 (jne 0x21B417) jumped past the temp-buffer reset at 0x21B3F8, leaving the losing
    trade's teams in temp[0..1] and corrupting or dropping any later trade in the same week. Changed to 75 33
    (jne 0x21B3F8).

One fixed page at 0x1533000 (nfl2k5_xbe_space.SPORTSCENTER_NEWS_VA, with its own step-over like the modern numbers and
awards pages), placed like the quarterback pages: at its absolute address, never advancing the pool cursor, so the owner
can be added in place after every other owner and an owner a disc lacks can still be added after it. No new save field:
the ledger, its cursor and both window starts are already in every franchise save. States: retail, previous (SCNEWS1,
SCNEWS2), applied (either mode), foreign; ``apply`` upgrades SCNEWS1/SCNEWS2 or switches the mode in place (the same
bytes a fresh install of that mode writes).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

OWNER = "nfl2k5_sportscenter_news"
BUILD_KEY = "sportscenter_news"
BUILD_CAPTION = "SportsCenter news"
HELP_TEXT = ("SportsCenter's injury report knows modern injured reserve: only season-ending moves (including clubs with "
             "no returns left) go on its Injured Reserve page, every other injured man is listed under his own club "
             "with at least the 4-game IR minimum, and the week's news survives saving and loading the franchise.")
CODE_SIZE = 0x1000                                   # one fixed page (nfl2k5_xbe_space.SPORTSCENTER_NEWS_VA)
REQUESTS = ((OWNER, "code", CODE_SIZE, CODE_SIZE),)  # = nfl2k5_xbe_space.SPORTSCENTER_NEWS_REQUEST
MARKER = b"SCNEWS3\0"
PREVIOUS_MARKER = b"SCNEWS1\0"                       # b81 sportscenter preview (before SN5 IR-store awareness)
PREVIOUS_MARKER_V2 = b"SCNEWS2\0"                    # b81 preview 9ae8a19c9 (before trade-segment NULL badge & ledger wrap fixes)
MODE_IR = 1                                          # bit 0: R2 + SN5 (modern injured reserve) installed

# Pinned layout of nfl2k5_injured_reserve's struct store (tools/injured_reserve/runtime.c).
IR_STORE_MAGIC = 0x52493236                          # "62IR"
IR_STORE_VERSION = 1
IR_CLUBS = 32
IR_CAP = 20
IR_CLUBS_OFFSET = 0x40
IR_CLUB_STRIDE = 0xA4                                # 4-byte header (n, returns, pad[2]) + 20 * 8-byte entries
IR_ENTRY_STRIDE = 8                                  # {u32 p, i16 base, u8 flags, u8 how}
IR_MIN_GAMES = 4
IR_RETURNS_LIMIT = 8
IR_F_SEASON = 1

# The page: marker + mode + pinned IR store header at 0..0x18, then the caves.
OFF_MODE = 8
OFF_STORE_VA = 0x0C
OFF_STORE_MAGIC = 0x10
OFF_STORE_VERSION = 0x14
OFF_RELOAD = 0x20
OFF_IR_PAGE = 0x80
OFF_IR_SKIP = 0xC0
OFF_CLUB = 0x100
OFF_IR_INFO = 0x140
OFF_DUR_WEEKS = 0x240
OFF_ROW_WEEKS = 0x280
OFF_CARD_WEEKS = 0x2C0
OFF_VOICE_WEEKS = 0x300
OFF_BADGE_GUARD = 0x340
OFF_LEDGER_FIRST = 0x380
OFF_LEDGER_NEXT = 0x3C0

# --- the game's own code and data the caves use ---------------------------------------------------------------------
LEDGER_CURSOR, THIS_WINDOW, LAST_WINDOW = 0xE3F06C, 0xE3F064, 0xE3F068
SAVED_THIS_WINDOW, SAVED_LAST_WINDOW, SAVED_CURSOR = 0x3324, 0x3328, 0x332C   # front-office block offsets
RING = 600
FN_SCORE = 0x0021DAF0          # stdcall(club) with esi = player: st0 = list score, or -FLT_MAX when excluded
FN_DURATION_CLASS = 0x0021DA50  # stdcall(player): 0 weeks, 1 rest of regular season, 2 playoffs, 3 season, 4 career
EXCLUDED_SCORE = 0x004FA0B8    # -FLT_MAX, what 0x21DAF0 itself returns for an excluded player (0x21DC1F)
SEASON_ENDING_CLASS = 2
IR_PAGE_LIST, LIST_ENTRY, LIST_ENTRIES = 0x00C13C90, 12, 5
FN_TEAM_COUNT = 0x000C6430
FN_STAGE_GET = 0x000C4BB0      # mov eax, [0xE576A4]; ret
GRID_VA = 0x00E57C40           # schedule grid: 374 cells x 8 bytes (cell[0] == 3 played, cell[1]/cell[2] clubs)
GRID_CELLS = 374
GRID_PLAYED = 3
WEEKS_SINGULAR_VA = 0x00E87664  # ""
WEEKS_PLURAL_VA = 0x00E87668    # "s"

# --- the sites (va, retail bytes) ------------------------------------------------------------------------------------
RELOAD_VA = 0x002D0EE3          # mov eax, [ebp+0x332C]; mov [0xE3F06C], eax
RELOAD_RETAIL = bytes.fromhex("8b852c330000a36cf0e300")
RELOAD_RESUME = RELOAD_VA + len(RELOAD_RETAIL)
IR_PAGE_VA = 0x0021E37D         # call 0x21DAF0 (the kind-12 loop's score)
IR_PAGE_RETAIL = bytes.fromhex("e86ef7ffff")
IR_SKIP_VA = 0x0021E3FC         # call 0x247110 (the kind-10 loop's IR skip; ecx = player)
IR_SKIP_RETAIL = bytes.fromhex("e80f8d0200")
CLUB_VA = 0x0021E47C            # call 0xC6430; cmp esi, eax  (the end of the club walk; then jl 0x21E450)
CLUB_RETAIL = bytes.fromhex("e8af7feaff3bf0")
CLUB_JL = (0x0021E483, bytes.fromhex("7ccb"))  # jl 0x21E450, kept
DUR_WEEKS_VA = 0x0021DA5C       # mov esi, [ebx+0x20]; shr esi, 0x16; and esi, 0xff (inside 0x21DA50)
DUR_WEEKS_RETAIL = bytes.fromhex("8b7320c1ee1681e6ff000000")
ROW_WEEKS_VA = 0x0021DC9C       # mov ecx, [eax+0x20]; shr ecx, 0x16; and ecx, 0xff (inside 0x21DC80)
ROW_WEEKS_RETAIL = bytes.fromhex("8b4820c1e91681e1ff000000")
MAJOR_WEEKS_VA = 0x0021DE04     # mov ecx, [eax+0x20]; and ecx, 0x3fc00000 (inside 0x21DD10; jumps to 0x21DE31)
MAJOR_WEEKS_RETAIL = bytes.fromhex("8b482081e10000c03f")
CARD_WEEKS_VA = 0x0021E0E4      # mov ecx, [eax+0x20]; and ecx, 0x3fc00000 (inside 0x21E0A0; jumps to 0x21E111)
CARD_WEEKS_RETAIL = bytes.fromhex("8b482081e10000c03f")
VOICE_WEEKS_VA = 0x0021ED04     # mov eax, [eax+0x20]; shr eax, 0x16; and eax, 0xff (inside 0x21ECF0)
VOICE_WEEKS_RETAIL = bytes.fromhex("8b4020c1e81625ff000000")
BADGE_NULL_VA = 0x0006C0B0      # push ebp; mov ebp, esp; and esp, -16 (SportsCenter 3D prism badge renderer)
BADGE_NULL_RETAIL = bytes.fromhex("558bec83e4f0")
BADGE_NULL_RESUME = BADGE_NULL_VA + len(BADGE_NULL_RETAIL)
LEDGER_FIRST_WRAP_VA = 0x002BFF00  # cmp eax, 0x258; jne +2; xor eax, eax (inside 0x2BFED0)
LEDGER_FIRST_WRAP_RETAIL = bytes.fromhex("3d58020000750233c0")
LEDGER_FIRST_RESUME = LEDGER_FIRST_WRAP_VA + len(LEDGER_FIRST_WRAP_RETAIL)
LEDGER_FIRST_EXIT = 0x002BFF22     # xor eax, eax; pop esi; ret
LEDGER_NEXT_WRAP_VA = 0x002BFF80   # cmp eax, 0x258; jne +2; xor eax, eax (inside 0x2BFF40)
LEDGER_NEXT_WRAP_RETAIL = bytes.fromhex("3d58020000750233c0")
LEDGER_NEXT_RESUME = LEDGER_NEXT_WRAP_VA + len(LEDGER_NEXT_WRAP_RETAIL)
LEDGER_NEXT_EXIT = 0x002BFFA2      # xor eax, eax; pop esi; ret
TRADE_RESET_VA = 0x0021B3C3        # jne 0x21B417 -> jne 0x21B3F8 (reset temp buffers for lower-scored trade)
TRADE_RESET_RETAIL = bytes.fromhex("7552")
TRADE_RESET_APPLIED = bytes.fromhex("7533")

#: (va, size, sha256) of the retail code the caves rely on (outside our sites); a different executable is refused
GUARDS = (
    (0x2D0EC0, 0x7F, "2d9c80cacee10c109b93cd98e1da45c15b09abf2ccf90603fb432ddda2d08e43"),   # loader: rows, cursor, rows
    (0x2D0938, 0x23, "07df9e9b9f02ac6d2ab12ea8a4480512d37544df122b14a97d0a2a17953bce3d"),   # saver: windows + cursor
    (0x2BFDD0, 0x17, "62734e6ca077c3ce595eaff1bb094e8e98710ec99ef2cdf77c25f9c985cf937f"),   # window rollover
    (0x2BFDF0, 0x73, "478f3d0a472078f333ab503f12d7733659d8a678385a41759072d9744c04dd0a"),   # ledger writer
    (0x2BFED0, 0xE2, "a0f1669ac9bec95601db6e4fe4c629a1b2f728bc0306245b2be418e58e70ec6c"),   # ledger iterators first/next
    (0x06C0B0, 0x492, "1088bdb9f056d70039a066a00244d08ade6246a809ed9e2db3b6ba7dbb7be309"),  # prism badge renderer
    (0x21B1F0, 0x25A, "03f145a07a0335be5deb17348a0ce66929d7f206825b0ad6f74604ef579c46cf"),  # trade segment begin
    (0x21E2E0, 0x36C, "dd02dc5ba38cf9bc14095fff8022219497c40fce1400340fb948ed44830951e8"),  # injury segment begin
    (0x21DAF0, 0x13C, "ac7489d4b4d04873bb32cac10ed2b554689413938afb21531acbd6585cc7bba3"),  # list score
    (0x21DA50, 0x57, "163ec5a50d477238a25a33169b2b50091dff813d3d4bfe70f129d899ea6ab6ba"),   # duration class, to its
    # calendar compares (0x21DAA7.., which the 18-week season owner changes); its return boundary 0x21DA99 and
    # preseason offset 0x21DA75 are judged at retail's 22 and -5 (the season owner's repair_injury_season_end writes
    # 23 and -4 for the 2026 calendar)
    (0x15EE40, 0xBD, "0fb9a09ac2ec0ed0d0042735d87c26908c90602fe81fc3e7b6f419fe2e5351d6"),   # list init / insert
    (0x21DC80, 0x71, "8ed58d33cbf864067000969c189c7e8765e553d52f3c93b581aec0bc840604d4"),   # row duration formatter
    (0x21DD10, 0x140, "d0dc1a91e212aff7bdcc930dc66b5fae3560f789b073ef62377b0ef96d001c75"),  # Major / single card
    (0x21E0A0, 0x90, "3f4ead1a1b344783bf0f3d5a366871d19b4e0e1e05fc69bb8ef37ac5dbca0039"),   # featured list card
    (0x21ECF0, 0x29, "70ac29986edcf16e41f7dadeec28a6d951d7a4be0e8169f14725901f9b5208d5"),   # Wingo var 49 (weeks out)
)
#: integration round 3: the EDGE badge (nfl2k5_edge_badge, stream-edge-badge) rewrites 0x6C245..0x6C321 inside the prism
#: badge renderer above with its own same-size block. The renderer's guard hash with exactly that block in place (the
#: retail renderer with CHIP_BLOCK at CHIP_VA; generated from the pinned retail executable, never from user input) is
#: accepted for that one guard when the chip reads applied; any other change to the renderer is still foreign.
EDGE_BADGE_GUARDS = {0x06C0B0: "bff18530a1a6bea7e8aa128920da8c9139138656eb9e20a4e86f8ca784ef6128"}
#: nfl2k5_season_length.repair_injury_season_end's bytes in the duration class: (va, 2026 value, retail value): the
#: return boundary (22 -> 23 with 18 weeks) and the preseason offset (-5 -> -4 with 4 preseason weeks)
RETURN_BOUNDARY_VA = 0x0021DA99
PRESEASON_OFFSET_VA = 0x0021DA75
CALENDAR_BYTES = ((RETURN_BOUNDARY_VA, 23, 22), (PRESEASON_OFFSET_VA, 0xFC, 0xFB))
_FAILURES = (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError, UnicodeError)


class SportsCenterNewsError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise SportsCenterNewsError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _p32(value):
    return struct.pack("<I", value & 0xFFFFFFFF).hex()


# ------------------------------------------------------------------------------------------------ the caves

def _reload(a):
    """R3. Entry from 0x2D0EE3 by jmp; ebp = the saved front-office block. eax, ecx and edx are dead here (the rows loop
    after the site writes each before it reads it); every other register is kept."""
    a.b("8b85" + _p32(SAVED_CURSOR))                 # mov eax, [ebp+0x332C]      (the displaced retail pair)
    a.b("a3" + _p32(LEDGER_CURSOR))                  # mov [0xE3F06C], eax
    a.b("8b8d" + _p32(SAVED_THIS_WINDOW))            # mov ecx, [ebp+0x3324]      this window's start, as saved
    a.b("8b95" + _p32(SAVED_LAST_WINDOW))            # mov edx, [ebp+0x3328]      the window before
    a.b("81f9" + _p32(RING))                         # cmp ecx, 600
    a.j8("73", "keep")                               # jae keep                   not a ring slot: retail behaviour
    a.b("81fa" + _p32(RING))                         # cmp edx, 600
    a.j8("73", "keep")
    a.b("890d" + _p32(THIS_WINDOW))                  # mov [0xE3F064], ecx
    a.b("8915" + _p32(LAST_WINDOW))                  # mov [0xE3F068], edx
    a.label("keep")
    a.jmp_abs(RELOAD_RESUME)


def _ir_page(a):
    """R2a. Called from 0x21E37D in place of 0x21DAF0 (stdcall, one argument, esi = the player, edi set by the caller)."""
    a.b("ff742404")                                  # push dword [esp+4]         the caller's argument
    a.call(FN_SCORE)                                 # st0 = the game's score
    a.b("56")                                        # push esi
    a.call(FN_DURATION_CLASS)                        # eax = the duration class (keeps ebx, esi, edi)
    a.b("83f8" + bytes([SEASON_ENDING_CLASS]).hex())  # cmp eax, 2
    a.j8("73", "keep")                               # jae keep                   season-ending: the IR page
    a.b("ddd8")                                      # fstp st(0)
    a.b("d905" + _p32(EXCLUDED_SCORE))               # fld dword [0x4FA0B8]       excluded, like 0x21DAF0's own
    a.label("keep")
    a.b("c20400")                                    # ret 4


def _ir_skip(a):
    """R2b. Called from 0x21E3FC in place of 0x247110 (ecx = the player): nonzero = skip him."""
    a.b("b8" + _p32(IR_PAGE_LIST))                   # mov eax, 0xC13C90          the IR page's list
    a.label("loop")
    a.b("3908")                                      # cmp [eax], ecx
    a.j8("74", "skip")
    a.b("83c0" + bytes([LIST_ENTRY]).hex())          # add eax, 12
    a.b("3d" + _p32(IR_PAGE_LIST + LIST_ENTRY * LIST_ENTRIES))  # cmp eax, 0xC13CCC
    a.j8("72", "loop")
    a.b("33c0")                                      # xor eax, eax               listed with his weeks out
    a.b("c3")                                        # ret
    a.label("skip")
    a.b("b801000000")                                # mov eax, 1                 on this week's IR page
    a.b("c3")                                        # ret


def _club(a):
    """R2c. Called from 0x21E47C in place of "call 0xC6430; cmp esi, eax": the same compare for the jl after it, and when
    the walk has run out ([esi] = club count) the row's own club ([row + 8]) instead of the last club walked. In the
    caller's frame [esp+0x10] is the entry's club and [esp+0x18] the row: here they are +4."""
    a.call(FN_TEAM_COUNT)                            # eax = club count
    a.b("3bf0")                                      # cmp esi, eax
    a.j8("7c", "done")                               # jl done                    still walking
    a.b("8b44241c")                                  # mov eax, [esp+0x1C]        the kind-10 row
    a.b("8b4008")                                    # mov eax, [eax+8]           its club
    a.b("85c0")                                      # test eax, eax
    a.j8("74", "flags")                              # no club on the row: retail (the last club walked)
    a.b("89442414")                                  # mov [esp+0x14], eax
    a.label("flags")
    a.b("3bf6")                                      # cmp esi, esi               "not less": the caller's jl falls out
    a.label("done")
    a.b("c3")                                        # ret


def _ir_info(a, store_va: int):
    """SN5 helper. Input: eax = player. Output: eax = effective weeks out (max of raw weeks and remaining 4-game IR
    minimum), edx = 1 iff player is on modern IR with F_SEASON or club returns >= 8 (else 0). Preserves ebx, ecx, esi,
    edi, ebp. Falls back to (raw_weeks, 0) if the store magic/version does not match or player is not on IR."""
    a.b("5351565755")                                # push ebx; push ecx; push esi; push edi; push ebp
    a.b("89c5")                                      # mov ebp, eax               ebp = player
    a.b("31d2")                                      # xor edx, edx               is_season_out = 0
    a.b("85ed")                                      # test ebp, ebp
    a.j32("0f84", "ret_zero")
    a.b("8b5d20")                                    # mov ebx, [ebp+0x20]
    a.b("c1eb16")                                    # shr ebx, 22
    a.b("81e3ff000000")                              # and ebx, 0xff              ebx = raw_weeks
    a.b("be" + _p32(store_va))                       # mov esi, store_va
    a.b("85f6")                                      # test esi, esi
    a.j32("0f84", "done")
    a.b("813e" + _p32(IR_STORE_MAGIC))               # cmp dword [esi], "62IR"
    a.j32("0f85", "done")
    a.b("837e04" + bytes([IR_STORE_VERSION]).hex())  # cmp dword [esi+4], 1
    a.j32("0f85", "done")
    a.b("83c6" + bytes([IR_CLUBS_OFFSET]).hex())     # add esi, 0x40              &S->c[0]
    a.b("31c9")                                      # xor ecx, ecx               c = 0
    a.label("club_loop")
    a.b("0fb606")                                    # movzx eax, byte [esi]      k->n
    a.b("83f8" + bytes([IR_CAP]).hex())              # cmp eax, 20
    a.j8("76", "n_ok")
    a.b("b8" + _p32(IR_CAP))                         # mov eax, 20
    a.label("n_ok")
    a.b("85c0")                                      # test eax, eax
    a.j8("74", "next_club")
    a.b("8d7e04")                                    # lea edi, [esi+4]           &k->e[0]
    a.label("entry_loop")
    a.b("392f")                                      # cmp [edi], ebp             e->p == player?
    a.j8("74", "found")
    a.b("83c7" + bytes([IR_ENTRY_STRIDE]).hex())     # add edi, 8
    a.b("48")                                        # dec eax
    a.j8("75", "entry_loop")
    a.label("next_club")
    a.b("81c6" + _p32(IR_CLUB_STRIDE))               # add esi, 0xA4
    a.b("41")                                        # inc ecx
    a.b("83f9" + bytes([IR_CLUBS]).hex())            # cmp ecx, 32
    a.j8("72", "club_loop")
    a.j32("e9", "done")
    a.label("found")
    a.b("f64706" + bytes([IR_F_SEASON]).hex())       # test byte [edi+6], F_SEASON
    a.j8("75", "season_out")
    a.b("807e01" + bytes([IR_RETURNS_LIMIT]).hex())  # cmp byte [esi+1], 8        k->returns >= 8?
    a.j8("72", "check_min")
    a.label("season_out")
    a.b("ba01000000")                                # mov edx, 1                 is_season_out = 1
    a.label("check_min")
    a.b("5152")                                      # push ecx; push edx
    a.call(FN_STAGE_GET)                             # eax = stage
    a.b("5a59")                                      # pop edx; pop ecx
    a.b("31f6")                                      # xor esi, esi               played = 0
    a.b("83f808")                                    # cmp eax, 8
    a.j8("72", "have_played")                        # stage < 8 (preseason): played = 0
    a.b("b8" + _p32(GRID_VA))                        # mov eax, GRID_VA
    a.b("bd" + _p32(GRID_CELLS))                     # mov ebp, 374
    a.label("grid_loop")
    a.b("8038" + bytes([GRID_PLAYED]).hex())         # cmp byte [eax], PLAYED (3)
    a.j8("75", "grid_next")
    a.b("384801")                                    # cmp [eax+1], cl
    a.j8("74", "grid_hit")
    a.b("384802")                                    # cmp [eax+2], cl
    a.j8("75", "grid_next")
    a.label("grid_hit")
    a.b("46")                                        # inc esi
    a.label("grid_next")
    a.b("83c008")                                    # add eax, 8
    a.b("4d")                                        # dec ebp
    a.j8("75", "grid_loop")
    a.label("have_played")
    a.b("0fbf4704")                                  # movsx eax, word [edi+4]    e->base (CARRY = -100)
    a.b("29c6")                                      # sub esi, eax               games_missed = played - base
    a.j8("79", "gm_nonneg")
    a.b("31f6")                                      # xor esi, esi               clamp < 0 to 0
    a.label("gm_nonneg")
    a.b("b8" + _p32(IR_MIN_GAMES))                   # mov eax, 4
    a.b("29f0")                                      # sub eax, esi               min_rem = 4 - games_missed
    a.j8("7e", "done")                               # <= 0: keep raw_weeks
    a.b("39d8")                                      # cmp eax, ebx
    a.j8("76", "done")                               # min_rem <= raw_weeks: keep raw_weeks
    a.b("89c3")                                      # mov ebx, eax               eff_weeks = min_rem
    a.label("done")
    a.b("89d8")                                      # mov eax, ebx
    a.b("5d5f5e595bc3")                              # pop ebp; pop edi; pop esi; pop ecx; pop ebx; ret
    a.label("ret_zero")
    a.b("31c0")                                      # xor eax, eax
    a.b("5d5f5e595bc3")                              # pop ebp; pop edi; pop esi; pop ecx; pop ebx; ret


def _dur_weeks(a, ir_info_va: int):
    """SN5: called from 0x21DA5C inside 0x21DA50 (eax = stage preserved, ebx = player). Returns esi = 0xFF if
    season-ending on modern IR (so 0x21DA97 routes to 0x21DACE -> class 3/2 after career check), else eff_weeks."""
    a.b("5052")                                      # push eax; push edx
    a.b("89d8")                                      # mov eax, ebx
    a.call(ir_info_va)                               # eax = eff_weeks, edx = is_season_out
    a.b("85d2")                                      # test edx, edx
    a.j8("74", "not_season")
    a.b("b8ff000000")                                # mov eax, 0xFF
    a.label("not_season")
    a.b("89c6")                                      # mov esi, eax
    a.b("5a58c3")                                    # pop edx; pop eax; ret


def _row_weeks(a, ir_info_va: int):
    """SN5: called from 0x21DC9C inside 0x21DC80 (eax = player -> ecx = eff_weeks)."""
    a.b("52")                                        # push edx
    a.call(ir_info_va)
    a.b("89c1")                                      # mov ecx, eax
    a.b("5ac3")                                      # pop edx; ret


def _card_weeks(a, ir_info_va: int):
    """SN5: called from 0x21DE04 (0x21DD10) and 0x21E0E4 (0x21E0A0). Input: eax = player. Outputs: edx = eff_weeks,
    caller's [esp+8] ([esp+0xC] here) = singular '' or plural 's' string VA."""
    a.call(ir_info_va)                               # eax = eff_weeks
    a.b("89c2")                                      # mov edx, eax
    a.b("83f801")                                    # cmp eax, 1
    a.j8("74", "singular")
    a.b("c744240c" + _p32(WEEKS_PLURAL_VA))          # mov dword [esp+0xC], WEEKS_PLURAL_VA
    a.b("c3")
    a.label("singular")
    a.b("c744240c" + _p32(WEEKS_SINGULAR_VA))        # mov dword [esp+0xC], WEEKS_SINGULAR_VA
    a.b("c3")


def _voice_weeks(a, ir_info_va: int):
    """SN5: called from 0x21ED04 inside 0x21ECF0 (eax = player -> eax = eff_weeks)."""
    a.b("52")                                        # push edx
    a.call(ir_info_va)
    a.b("5ac3")                                      # pop edx; ret


def _badge_null_guard(a):
    """SCNEWS3: entry from 0x0006C0B0 by jmp (__fastcall, ecx = badge_kind, edx = player, 3 stack args -> ret 0xC).
    Team logo (ecx == 0) never touches player. Jersey (1) and position (2) dereference edx without a NULL check; skip
    cleanly when ecx != 0 and edx == 0 (e.g. a pick-only side in SportsCenter's trade segment)."""
    a.b("85c9")                                      # test ecx, ecx
    a.j8("74", "ok")                                 # jz ok                      team logo (ecx == 0)
    a.b("85d2")                                      # test edx, edx
    a.j8("75", "ok")                                 # jnz ok                     valid player pointer
    a.b("c20c00")                                    # ret 0xC                    clean __fastcall exit
    a.label("ok")
    a.b("558bec83e4f0")                              # push ebp; mov ebp, esp; and esp, -16
    a.jmp_abs(BADGE_NULL_RESUME)


def _ledger_first_wrap(a):
    """SCNEWS3: entry from 0x002BFF00 inside 0x2BFED0 (eax = slot, edx = end cursor). When wrapping 600 -> 0, stop and
    return NULL if end cursor == 0 instead of looping past 0 forever."""
    a.b("3d" + _p32(RING))                           # cmp eax, 600
    a.j8("72", "ok")                                 # jb ok
    a.b("33c0")                                      # xor eax, eax               wrap 600 -> 0
    a.b("3bc2")                                      # cmp eax, edx               reached end cursor == 0?
    a.j8("75", "ok")                                 # jne ok
    a.jmp_abs(LEDGER_FIRST_EXIT)
    a.label("ok")
    a.jmp_abs(LEDGER_FIRST_RESUME)


def _ledger_next_wrap(a):
    """SCNEWS3: entry from 0x002BFF80 inside 0x2BFF40 (eax = slot, esi = end cursor). When wrapping 600 -> 0, stop and
    return NULL if end cursor == 0 instead of looping past 0 forever."""
    a.b("3d" + _p32(RING))                           # cmp eax, 600
    a.j8("72", "ok")                                 # jb ok
    a.b("33c0")                                      # xor eax, eax               wrap 600 -> 0
    a.b("3bc6")                                      # cmp eax, esi               reached end cursor == 0?
    a.j8("75", "ok")                                 # jne ok
    a.jmp_abs(LEDGER_NEXT_EXIT)
    a.label("ok")
    a.jmp_abs(LEDGER_NEXT_RESUME)


def _code_for_v2(code_va: int, mode: int, store_va: int = 0) -> bytes:
    """Frozen SCNEWS2 page (b81 preview 9ae8a19c9, before trade-segment NULL badge & ledger wrap fixes)."""
    from .nfl2k5_draft_ai import _Asm
    _require(type(code_va) is int and code_va % CODE_SIZE == 0, "the SportsCenter news page must be page-aligned")
    _require(mode in (0, MODE_IR), "unknown SportsCenter news mode")
    _require(type(store_va) is int and 0 <= store_va <= 0xFFFFFFFF, "invalid IR store address")
    if not (mode & MODE_IR):
        store_va = 0
    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:8] = PREVIOUS_MARKER_V2
    page[OFF_MODE:OFF_MODE + 4] = struct.pack("<I", mode)
    page[OFF_STORE_VA:OFF_STORE_VA + 4] = struct.pack("<I", store_va)
    page[OFF_STORE_MAGIC:OFF_STORE_MAGIC + 4] = struct.pack("<I", IR_STORE_MAGIC if (mode & MODE_IR) else 0)
    page[OFF_STORE_VERSION:OFF_STORE_VERSION + 4] = struct.pack("<I", IR_STORE_VERSION if (mode & MODE_IR) else 0)
    pieces = [(OFF_RELOAD, _reload, OFF_IR_PAGE)]
    if mode & MODE_IR:
        ir_info_va = code_va + OFF_IR_INFO
        pieces += [
            (OFF_IR_PAGE, _ir_page, OFF_IR_SKIP),
            (OFF_IR_SKIP, _ir_skip, OFF_CLUB),
            (OFF_CLUB, _club, OFF_IR_INFO),
            (OFF_IR_INFO, lambda a: _ir_info(a, store_va), OFF_DUR_WEEKS),
            (OFF_DUR_WEEKS, lambda a: _dur_weeks(a, ir_info_va), OFF_ROW_WEEKS),
            (OFF_ROW_WEEKS, lambda a: _row_weeks(a, ir_info_va), OFF_CARD_WEEKS),
            (OFF_CARD_WEEKS, lambda a: _card_weeks(a, ir_info_va), OFF_VOICE_WEEKS),
            (OFF_VOICE_WEEKS, lambda a: _voice_weeks(a, ir_info_va), 0x340),
        ]
    for offset, build, limit in pieces:
        a = _Asm(code_va + offset)
        build(a)
        blob = a.assemble()
        _require(offset + len(blob) <= limit, f"SportsCenter news v2 cave at +{offset:#x} outgrew its slot")
        page[offset:offset + len(blob)] = blob
    return bytes(page)


def _sites_v2(code_va: int, mode: int) -> list[tuple[str, int, bytes, bytes]]:
    out = [("news_windows_on_load", RELOAD_VA, RELOAD_RETAIL,
            b"\xe9" + struct.pack("<i", code_va + OFF_RELOAD - RELOAD_VA - 5) + b"\x90" * 6)]
    if mode & MODE_IR:
        call = lambda va, offset: b"\xe8" + struct.pack("<i", code_va + offset - va - 5)
        out += [
            ("ir_page_season_ending", IR_PAGE_VA, IR_PAGE_RETAIL, call(IR_PAGE_VA, OFF_IR_PAGE)),
            ("injury_list_ir_skip", IR_SKIP_VA, IR_SKIP_RETAIL, call(IR_SKIP_VA, OFF_IR_SKIP)),
            ("injury_list_row_club", CLUB_VA, CLUB_RETAIL, call(CLUB_VA, OFF_CLUB) + b"\x90\x90"),
            ("duration_class_ir_store", DUR_WEEKS_VA, DUR_WEEKS_RETAIL, call(DUR_WEEKS_VA, OFF_DUR_WEEKS) + b"\x90" * 7),
            ("row_weeks_ir_min", ROW_WEEKS_VA, ROW_WEEKS_RETAIL, call(ROW_WEEKS_VA, OFF_ROW_WEEKS) + b"\x90" * 7),
            ("major_card_weeks_ir_min", MAJOR_WEEKS_VA, MAJOR_WEEKS_RETAIL,
             call(MAJOR_WEEKS_VA, OFF_CARD_WEEKS) + b"\xeb\x26\x90\x90"),
            ("list_card_weeks_ir_min", CARD_WEEKS_VA, CARD_WEEKS_RETAIL,
             call(CARD_WEEKS_VA, OFF_CARD_WEEKS) + b"\xeb\x26\x90\x90"),
            ("voice_weeks_ir_min", VOICE_WEEKS_VA, VOICE_WEEKS_RETAIL,
             call(VOICE_WEEKS_VA, OFF_VOICE_WEEKS) + b"\x90" * 6),
        ]
    return out


def _code_for_v1(code_va: int, mode: int) -> bytes:
    """Frozen SCNEWS1 page (b81 sportscenter preview, before SN5)."""
    from .nfl2k5_draft_ai import _Asm
    _require(type(code_va) is int and code_va % CODE_SIZE == 0, "the SportsCenter news page must be page-aligned")
    _require(mode in (0, MODE_IR), "unknown SportsCenter news mode")
    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:8] = PREVIOUS_MARKER
    page[OFF_MODE:OFF_MODE + 4] = struct.pack("<I", mode)
    pieces = [(OFF_RELOAD, _reload, OFF_IR_PAGE)]
    if mode & MODE_IR:
        pieces += [(OFF_IR_PAGE, _ir_page, OFF_IR_SKIP), (OFF_IR_SKIP, _ir_skip, OFF_CLUB), (OFF_CLUB, _club, 0x140)]
    for offset, build, limit in pieces:
        a = _Asm(code_va + offset)
        build(a)
        blob = a.assemble()
        _require(offset + len(blob) <= limit, f"SportsCenter news v1 cave at +{offset:#x} outgrew its slot")
        page[offset:offset + len(blob)] = blob
    return bytes(page)


def _sites_v1(code_va: int, mode: int) -> list[tuple[str, int, bytes, bytes]]:
    out = [("news_windows_on_load", RELOAD_VA, RELOAD_RETAIL,
            b"\xe9" + struct.pack("<i", code_va + OFF_RELOAD - RELOAD_VA - 5) + b"\x90" * 6)]
    if mode & MODE_IR:
        call = lambda va, offset: b"\xe8" + struct.pack("<i", code_va + offset - va - 5)
        out += [("ir_page_season_ending", IR_PAGE_VA, IR_PAGE_RETAIL, call(IR_PAGE_VA, OFF_IR_PAGE)),
                ("injury_list_ir_skip", IR_SKIP_VA, IR_SKIP_RETAIL, call(IR_SKIP_VA, OFF_IR_SKIP)),
                ("injury_list_row_club", CLUB_VA, CLUB_RETAIL, call(CLUB_VA, OFF_CLUB) + b"\x90\x90")]
    return out


def code_for(code_va: int, mode: int, store_va: int = 0) -> bytes:
    """The owned page (CODE_SIZE bytes, int3-padded) for this mode (bit 0: modern injured reserve) and IR store VA."""
    from .nfl2k5_draft_ai import _Asm
    _require(type(code_va) is int and code_va % CODE_SIZE == 0, "the SportsCenter news page must be page-aligned")
    _require(mode in (0, MODE_IR), "unknown SportsCenter news mode")
    _require(type(store_va) is int and 0 <= store_va <= 0xFFFFFFFF, "invalid IR store address")
    if not (mode & MODE_IR):
        store_va = 0
    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:8] = MARKER
    page[OFF_MODE:OFF_MODE + 4] = struct.pack("<I", mode)
    page[OFF_STORE_VA:OFF_STORE_VA + 4] = struct.pack("<I", store_va)
    page[OFF_STORE_MAGIC:OFF_STORE_MAGIC + 4] = struct.pack("<I", IR_STORE_MAGIC if (mode & MODE_IR) else 0)
    page[OFF_STORE_VERSION:OFF_STORE_VERSION + 4] = struct.pack("<I", IR_STORE_VERSION if (mode & MODE_IR) else 0)
    pieces = [
        (OFF_RELOAD, _reload, OFF_IR_PAGE),
        (OFF_BADGE_GUARD, _badge_null_guard, OFF_LEDGER_FIRST),
        (OFF_LEDGER_FIRST, _ledger_first_wrap, OFF_LEDGER_NEXT),
        (OFF_LEDGER_NEXT, _ledger_next_wrap, 0x400),
    ]
    if mode & MODE_IR:
        ir_info_va = code_va + OFF_IR_INFO
        pieces += [
            (OFF_IR_PAGE, _ir_page, OFF_IR_SKIP),
            (OFF_IR_SKIP, _ir_skip, OFF_CLUB),
            (OFF_CLUB, _club, OFF_IR_INFO),
            (OFF_IR_INFO, lambda a: _ir_info(a, store_va), OFF_DUR_WEEKS),
            (OFF_DUR_WEEKS, lambda a: _dur_weeks(a, ir_info_va), OFF_ROW_WEEKS),
            (OFF_ROW_WEEKS, lambda a: _row_weeks(a, ir_info_va), OFF_CARD_WEEKS),
            (OFF_CARD_WEEKS, lambda a: _card_weeks(a, ir_info_va), OFF_VOICE_WEEKS),
            (OFF_VOICE_WEEKS, lambda a: _voice_weeks(a, ir_info_va), OFF_BADGE_GUARD),
        ]
    for offset, build, limit in pieces:
        a = _Asm(code_va + offset)
        build(a)
        blob = a.assemble()
        _require(offset + len(blob) <= limit, f"SportsCenter news cave at +{offset:#x} outgrew its slot")
        page[offset:offset + len(blob)] = blob
    return bytes(page)


def sites(code_va: int, mode: int) -> list[tuple[str, int, bytes, bytes]]:
    """(label, va, retail, applied) for every site this mode writes."""
    jmp = lambda va, offset: b"\xe9" + struct.pack("<i", code_va + offset - va - 5)
    out = [
        ("news_windows_on_load", RELOAD_VA, RELOAD_RETAIL, jmp(RELOAD_VA, OFF_RELOAD) + b"\x90" * 6),
        ("trade_badge_null_guard", BADGE_NULL_VA, BADGE_NULL_RETAIL, jmp(BADGE_NULL_VA, OFF_BADGE_GUARD) + b"\x90"),
        ("ledger_first_wrap_guard", LEDGER_FIRST_WRAP_VA, LEDGER_FIRST_WRAP_RETAIL,
         jmp(LEDGER_FIRST_WRAP_VA, OFF_LEDGER_FIRST) + b"\x90" * 4),
        ("ledger_next_wrap_guard", LEDGER_NEXT_WRAP_VA, LEDGER_NEXT_WRAP_RETAIL,
         jmp(LEDGER_NEXT_WRAP_VA, OFF_LEDGER_NEXT) + b"\x90" * 4),
        ("trade_segment_temp_reset", TRADE_RESET_VA, TRADE_RESET_RETAIL, TRADE_RESET_APPLIED),
    ]
    if mode & MODE_IR:
        call = lambda va, offset: b"\xe8" + struct.pack("<i", code_va + offset - va - 5)
        out += [
            ("ir_page_season_ending", IR_PAGE_VA, IR_PAGE_RETAIL, call(IR_PAGE_VA, OFF_IR_PAGE)),
            ("injury_list_ir_skip", IR_SKIP_VA, IR_SKIP_RETAIL, call(IR_SKIP_VA, OFF_IR_SKIP)),
            ("injury_list_row_club", CLUB_VA, CLUB_RETAIL, call(CLUB_VA, OFF_CLUB) + b"\x90\x90"),
            ("duration_class_ir_store", DUR_WEEKS_VA, DUR_WEEKS_RETAIL, call(DUR_WEEKS_VA, OFF_DUR_WEEKS) + b"\x90" * 7),
            ("row_weeks_ir_min", ROW_WEEKS_VA, ROW_WEEKS_RETAIL, call(ROW_WEEKS_VA, OFF_ROW_WEEKS) + b"\x90" * 7),
            ("major_card_weeks_ir_min", MAJOR_WEEKS_VA, MAJOR_WEEKS_RETAIL,
             call(MAJOR_WEEKS_VA, OFF_CARD_WEEKS) + b"\xeb\x26\x90\x90"),
            ("list_card_weeks_ir_min", CARD_WEEKS_VA, CARD_WEEKS_RETAIL,
             call(CARD_WEEKS_VA, OFF_CARD_WEEKS) + b"\xeb\x26\x90\x90"),
            ("voice_weeks_ir_min", VOICE_WEEKS_VA, VOICE_WEEKS_RETAIL,
             call(VOICE_WEEKS_VA, OFF_VOICE_WEEKS) + b"\x90" * 6),
        ]
    return out


ALL_SITES = (
    (RELOAD_VA, RELOAD_RETAIL),
    (BADGE_NULL_VA, BADGE_NULL_RETAIL),
    (LEDGER_FIRST_WRAP_VA, LEDGER_FIRST_WRAP_RETAIL),
    (LEDGER_NEXT_WRAP_VA, LEDGER_NEXT_WRAP_RETAIL),
    (TRADE_RESET_VA, TRADE_RESET_RETAIL),
    (IR_PAGE_VA, IR_PAGE_RETAIL),
    (IR_SKIP_VA, IR_SKIP_RETAIL),
    (CLUB_VA, CLUB_RETAIL),
    (DUR_WEEKS_VA, DUR_WEEKS_RETAIL),
    (ROW_WEEKS_VA, ROW_WEEKS_RETAIL),
    (MAJOR_WEEKS_VA, MAJOR_WEEKS_RETAIL),
    (CARD_WEEKS_VA, CARD_WEEKS_RETAIL),
    (VOICE_WEEKS_VA, VOICE_WEEKS_RETAIL),
)


# ------------------------------------------------------------------------------------------------ owner state

def _space():
    from . import nfl2k5_xbe_space as space
    return space


def modern_injured_reserve(payload: bytes) -> bool:
    """True when the executable carries modern injured reserve (the IR owner applied, or an earlier revision of it)."""
    from . import nfl2k5_injured_reserve as injured_reserve
    try:
        return injured_reserve.status(payload) in ("applied", "previous")
    except _FAILURES:
        return False


def _ir_store_va(payload: bytes) -> int:
    from . import nfl2k5_injured_reserve as injured_reserve
    va = injured_reserve.store_va(payload)
    _require(va is not None and va != 0, "modern injured reserve store allocation is missing")
    return va


def allocation(payload: bytes) -> dict | None:
    space = _space()
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    _require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE
             and rows[0]["va"] == space.SPORTSCENTER_NEWS_VA, "foreign SportsCenter news allocation")
    return rows[0]


def _companion_sites(payload: bytes) -> list[tuple[int, bytes, bytes]]:
    """(va, retail, installed) of other owners' exact edits inside our guarded retail code. b81 stream-franchise I12:
    the Front Office owner's ledger jump at the writer's first instruction (0x2BFDF0), recognised only as that owner's
    own jump into its own allocation."""
    try:
        from . import nfl2k5_front_office_delegation as front_office
    except ImportError:
        return []
    site = front_office.ledger_site(payload)
    return [site] if site is not None else []


def _edge_badge_chip_applied(payload: bytes) -> bool:
    """True when the EDGE badge's condensed chip block sits in the prism badge renderer (its own exact bytes)."""
    try:
        from . import nfl2k5_edge_badge as edge_badge
        return edge_badge._chip_state(payload) == "applied"
    except (ImportError, *_FAILURES):
        return False


def _guards(payload: bytes) -> None:
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    companions = _companion_sites(payload)
    chip_applied = _edge_badge_chip_applied(payload)
    for va, size, digest in GUARDS:
        if chip_applied and va in EDGE_BADGE_GUARDS:
            digest = EDGE_BADGE_GUARDS[va]
        blob = bytearray(image.read(va, size))
        for site, retail, installed in companions:
            if va <= site and site + len(retail) <= va + size and bytes(blob[site - va:site - va + len(retail)]) == installed:
                blob[site - va:site - va + len(retail)] = retail      # judge the writer with retail's first instruction
        for site, retail in ALL_SITES:
            if va <= site and site + len(retail) <= va + size and bytes(blob[site - va:site - va + len(retail)]) != retail:
                blob[site - va:site - va + len(retail)] = retail      # judge the retail code around our own sites
        for at, calendar, retail in CALENDAR_BYTES:                   # the calendar owner's 2026 values
            if va <= at < va + size and blob[at - va] == calendar:
                blob[at - va] = retail
        _require(_sha(bytes(blob)) == digest, f"foreign SportsCenter news prerequisite at {va:#x}")


def _site_states(payload: bytes, code_va: int | None, site_list=None) -> dict[int, str]:
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    if site_list is None:
        applied = {va: after for _l, va, _b, after in sites(code_va, MODE_IR)} if code_va is not None else {}
    else:
        applied = {va: after for _l, va, _b, after in site_list}
    out = {}
    for va, retail in ALL_SITES:
        raw = image.read(va, len(retail))
        out[va] = "retail" if raw == retail else "applied" if raw == applied.get(va) else "foreign"
    return out


def _state(payload: bytes) -> tuple[str, int | None, dict | None]:
    """(state, mode, allocation): state is retail / previous / applied / foreign."""
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    _guards(payload)
    found = allocation(payload)
    if found is None or XbeImage(payload).read(found["va"], CODE_SIZE) == b"\xcc" * CODE_SIZE:
        states = _site_states(payload, found["va"] if found else None)
        _require(set(states.values()) == {"retail"}, "SportsCenter news sites changed without the owner's code")
        return "retail", None, found
    code_va = found["va"]
    page = XbeImage(payload).read(code_va, CODE_SIZE)
    if page[:8] == PREVIOUS_MARKER:
        mode = struct.unpack_from("<I", page, OFF_MODE)[0]
        _require(mode in (0, MODE_IR) and page == _code_for_v1(code_va, mode), "foreign SportsCenter news v1 code")
        v1_sites = _sites_v1(code_va, mode)
        states = _site_states(payload, code_va, v1_sites)
        want = {va for _l, va, _b, _a in v1_sites}
        for va, state in states.items():
            _require(state == ("applied" if va in want else "retail"), "mixed SportsCenter news v1 sites")
        return "previous", mode, found
    if page[:8] == PREVIOUS_MARKER_V2:
        mode = struct.unpack_from("<I", page, OFF_MODE)[0]
        embedded_store = struct.unpack_from("<I", page, OFF_STORE_VA)[0]
        _require(mode in (0, MODE_IR), "foreign SportsCenter news v2 mode")
        if mode & MODE_IR:
            _require(embedded_store != 0, "SportsCenter news v2 IR mode missing store address")
            if modern_injured_reserve(payload):
                _require(embedded_store == _ir_store_va(payload), "SportsCenter news v2 IR store address mismatch")
        else:
            _require(embedded_store == 0, "unexpected IR store address in v2 mode 0")
        _require(page == _code_for_v2(code_va, mode, store_va=embedded_store), "foreign SportsCenter news v2 code")
        v2_sites = _sites_v2(code_va, mode)
        states = _site_states(payload, code_va, v2_sites)
        want = {va for _l, va, _b, _a in v2_sites}
        for va, state in states.items():
            _require(state == ("applied" if va in want else "retail"), "mixed SportsCenter news v2 sites")
        return "previous", mode, found
    _require(page[:8] == MARKER, "foreign SportsCenter news page")
    mode = struct.unpack_from("<I", page, OFF_MODE)[0]
    embedded_store = struct.unpack_from("<I", page, OFF_STORE_VA)[0]
    _require(mode in (0, MODE_IR), "foreign SportsCenter news mode")
    if mode & MODE_IR:
        _require(embedded_store != 0, "SportsCenter news IR mode missing store address")
        if modern_injured_reserve(payload):
            _require(embedded_store == _ir_store_va(payload), "SportsCenter news IR store address mismatch")
    else:
        _require(embedded_store == 0, "unexpected IR store address in mode 0")
    _require(page == code_for(code_va, mode, store_va=embedded_store), "foreign SportsCenter news code")
    states = _site_states(payload, code_va)
    want = {va for _l, va, _b, _a in sites(code_va, mode)}
    for va, state in states.items():
        _require(state == ("applied" if va in want else "retail"), "mixed SportsCenter news sites")
    return "applied", mode, found


def status(payload: bytes) -> str:
    """retail / previous / applied / foreign for default.xbe."""
    try:
        return _state(payload)[0]
    except _FAILURES:
        return "foreign"


def read_settings(payload: bytes) -> dict:
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state, mode, found = _state(payload)
    except _FAILURES:
        return {"status": "foreign"}
    out = {"status": state}
    if state in ("applied", "previous"):
        out.update(mode=mode, modern_injured_reserve=bool(mode & MODE_IR), code_va=hex(found["va"]))
        if state == "applied" and (mode & MODE_IR):
            store_va = struct.unpack_from("<I", XbeImage(payload).read(found["va"] + OFF_STORE_VA, 4), 0)[0]
            out["ir_store_va"] = hex(store_va)
    return out


def wanted_mode(payload: bytes) -> int:
    return MODE_IR if modern_injured_reserve(payload) else 0


def reservations(payload: bytes) -> list[dict]:
    rows = [r for r in _space().reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(retail)), size=len(retail),
                        basis="pinned live SportsCenter news site; not a cave") for va, retail in ALL_SITES]


def _installed_sites(payload: bytes, state: str, code_va: int, mode: int) -> list[tuple[str, int, bytes, bytes]]:
    from .nfl2k5_cave_oracle import XbeImage
    if state != "previous":
        return sites(code_va, mode)
    marker = XbeImage(payload).read(code_va, 8)
    return _sites_v1(code_va, mode) if marker == PREVIOUS_MARKER else _sites_v2(code_va, mode)


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the owner (a fixed page, any install order) in the mode the executable calls for: R3 + SCNEWS3 trade/wrap
    fixes always, R2 + SN5 when modern injured reserve is on. A previous SCNEWS1/SCNEWS2 install or the other mode is
    upgraded/switched in place."""
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    state, mode, found = _state(payload)
    want = wanted_mode(payload)
    want_store = _ir_store_va(payload) if (want & MODE_IR) else 0
    common = {"owner": OWNER, "mode": want, "modern_injured_reserve": bool(want & MODE_IR),
              "experimental": True, "runtime_witnessed": False}
    if state == "applied" and mode == want:
        return payload, {**common, "status": "applied", "already_applied": True, "changed_bytes": 0, "edits": []}
    before = payload
    if state in ("applied", "previous"):
        code_va = found["va"]
        old_sites = _installed_sites(payload, state, code_va, mode)
        back = [(label, va, after, retail) for label, va, retail, after in old_sites]
        payload, _ = rdata.apply(payload, back, OWNER + (" upgrade" if state == "previous" else " mode switch"))
        payload, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE,
                                        previous=XbeImage(payload).read(code_va, CODE_SIZE))
    if found is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, REQUESTS)
        found = allocation(payload)
    _require(found is not None, "reserve the SportsCenter news allocation first")
    code_va = found["va"]
    with_code, code_receipt = space.install_code(payload, OWNER, code_for(code_va, want, store_va=want_store))
    result, site_receipt = rdata.apply(with_code, sites(code_va, want), OWNER)
    _require(status(result) == "applied" and _state(result)[1] == want, "SportsCenter news postcondition failed")
    return result, {**common, **site_receipt, "status": "applied", "already_applied": False,
                    "upgraded_from": "previous" if state == "previous" else None,
                    "switched_from_mode": mode if state == "applied" else None,
                    "code_install": code_receipt, "code_va": hex(code_va),
                    "ir_store_va": hex(want_store) if want_store else None,
                    "changed_bytes": space.count_differing_bytes(before, result) + abs(len(result) - len(before)),
                    "before_sha256": _sha(before), "after_sha256": _sha(result)}


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """The sites back to retail and the page back to its int3 fill (the reservation stays; nothing moves)."""
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    state, mode, found = _state(payload)
    if state == "retail":
        return payload, {"owner": OWNER, "status": "retail", "already_retail": True, "changed_bytes": 0}
    before = payload
    code_va = found["va"]
    cur_sites = _installed_sites(payload, state, code_va, mode)
    back = [(label, va, after, retail) for label, va, retail, after in cur_sites]
    payload, _ = rdata.apply(payload, back, OWNER + " removal")
    payload, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE,
                                    previous=XbeImage(payload).read(code_va, CODE_SIZE))
    _require(status(payload) == "retail", "SportsCenter news did not come off cleanly")
    return payload, {"owner": OWNER, "status": "retail", "already_retail": False,
                     "changed_bytes": space.count_differing_bytes(before, payload)}


__all__ = ["OWNER", "BUILD_KEY", "BUILD_CAPTION", "HELP_TEXT", "CODE_SIZE", "REQUESTS", "MARKER", "PREVIOUS_MARKER",
           "PREVIOUS_MARKER_V2", "MODE_IR", "IR_STORE_MAGIC", "IR_STORE_VERSION", "GUARDS", "SportsCenterNewsError",
           "code_for", "sites", "allocation", "status", "read_settings", "wanted_mode", "modern_injured_reserve",
           "reservations", "apply", "remove"]
