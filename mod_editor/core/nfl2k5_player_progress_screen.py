"""Franchise Player Progress screen and weekly snapshot capture (native owner, EXPERIMENTAL).

Retail's Front Office **Player Progress** screen (descriptor 0x551800) already knows how to show a
player's attributes as ``Previously`` / ``Currently`` / ``+/- Change``. This owner keeps that screen
and makes it useful all season:

* **Visibility** (0x2C26A0): retail shows the Front Office row only in stages 1..4 (the offseason).
  The cave shows it in stages 1..4 and 7..9 (preseason, regular season, playoffs). The
  visibility-only variant installs this patch alone and never grows a save.
* **Season baseline** (0x247B20 call sites 0x13EF03 and 0x248641, and an old save's load hook): when
  the game enters the regular season (stage 8) or an old save without a footer is loaded, capture
  the user team's roster as the week-0 baseline. The week setter only guarantees this baseline; it
  never invents a weekly entry.
* **Week end** (0x1353FC, the second club's stat merge inside the game-end handler 0x135310): after
  the user team's played or simulated game, append the post-game ratings to the player's 17-week
  ring. The week setter (0xC4E60) runs later, after the week's games, but it is too late for a first
  capture: with no baseline yet it would store the completed week itself as the baseline and lose
  that week's delta. Capturing at the game end and establishing the baseline at load/season entry
  keeps the first completed week. Only the user's club game is captured.
* **Stable slots**: a record slot is found by the player's identity (pbp id, position, jersey), not
  by the roster list index. The depth chart reorders after games; an index would overwrite or lose
  a player's history.
* **Screen values** (0x365B20): the season view returns the stored baseline for ``Previously``, the
  live rating for ``Currently`` and their difference for ``Change``. The view button (below) steps
  the same three rows through the stored weeks.
* **Weekly Prep's Player Results stays retail** (b780 hunt3): retail draws that screen ("Preparation Results",
  descriptor 0x551A40) with the same handler, getter and label site as Player Progress, and tells them apart by
  [0xCC2388] (1 there, 0 here). Beta-78 to the v0.9 RC never read it, so once the season baseline existed the
  practice results showed the season baseline and season change. Both hooks now hand that screen to retail.
* **Weekly views, screen-scoped** (b780-b9, the owner's v0.8 known issue "weekly Player Progress views are not
  reachable"): b779-pp5 found that the old toggle sat on the shared ignored-event slot (0xF4268), a per-frame event
  (event 9), so the label cycled at frame rate with no button involved, and removed it.  The views come back through
  an event wrapper that replaces only this screen's own descriptor pointer (0x551808, the list-screen handler
  0xF40F0): on the per-frame event it reads the pad's held-button word, and each new press of the view button steps
  the third row through the season change, last week, 2 weeks ago ... as many weeks as the record stores (at most
  8), then back to the season.  Every other event is handed to the retail handler by a jump.  The row label names
  the week the numbers show (clamped to the stored weeks, so it never names a week it does not show) and the
  Front Office row list resets the view to the season each time it is built.

The record is the ``PPG3`` v1 history ring and the footer is ``PPGF0001`` in
``nfl2k5_player_progression``. The footer follows the complete native save (and the MyCareer footer
when present); the native save transaction writes and signs it. Old saves have no footer, read as
"no record", and are never changed. The screen never reads the roster-arena tail that froze the
Front Office in b778-pg2.

The owner is a late executable owner. It requests **code 4,096 bytes** and **writable data 34,336
bytes** (16 view and button-state bytes + the 34,320-byte footer). It needs the growable pool from job xs1. It
composes with the generic MyCareer owner by chaining its displaced size/save/load hooks; MyCareer's
runtime also admits the footer sizes (``tools/mycareer_mode/runtime.c``).
"""

from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_player_progression as record
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_draft_ai import _Asm

OWNER = "nfl2k5_player_progress_screen"
BUILD_CAPTION = "Franchise: Player Progress screen with weekly changes"
VISIBLE_CAPTION = "Franchise: Player Progress row every week"
VISIBLE_HELP_TEXT = (
    "The Front Office Player Progress row is available in the preseason, regular season and playoffs; "
    "retail shows it only in the offseason. This safe half changes no save byte and adds no snapshot."
)
HELP_TEXT = (
    "EXPERIMENTAL. The Front Office Player Progress screen is available every week of the regular "
    "season and playoffs. Previously is the season-opening rating, Currently is the live rating and "
    "+/- Change is movement since the season began. Each press of the Black button on the screen goes "
    "one week further back (last week, 2 weeks ago and so on, up to 8 weeks of your games) and the "
    "bottom row names the week shown; the press after the oldest week returns to the season. Old "
    "saves load normally."
)

IMAGE_BASE = 0x10000
RECORD_MAGIC = struct.unpack("<I", record.RECORD_MAGIC)[0]          # "PPG3"
FOOTER_MAGIC0 = struct.unpack("<I", record.FOOTER_MAGIC[:4])[0]     # "PPGF"
FOOTER_MAGIC1 = struct.unpack("<I", record.FOOTER_MAGIC[4:])[0]     # "0001"
FOOTER_SIZE = record.FOOTER_SIZE
RECORD_SIZE = record.RECORD_SIZE
RECORD_OFFSET = 16 + record.FOOTER_HEADER_SIZE                       # 48 from the data base
RECORD_VA_DELTA = RECORD_OFFSET
MAP = record.ROW_MAP
HISTORY_WEEKS = record.HISTORY_WEEKS
SLOT_SIZE = record.SLOT_SIZE
SNAPSHOT_SIZE = record.SNAPSHOT_SIZE
RECORD_HEADER_SIZE = record.RECORD_HEADER_SIZE
MAX_VIEW_WEEKS = 8
# The per-frame event reads this pad word (port 0, sub block 0: the "held buttons" word of the game's pad block, the one
# the held accessor 0x709F0 returns) and this button bit: the Black button.  Measured in the emulator on the v0.8 disc
# (b780 b9, xemu headless, the keys driven through xdotool, the pad block read from guest RAM): with nothing pressed the
# word is 0; held, Y sets 0x800, Black 0x1000 and White 0x2000 (the bits follow the controller's analog button order
# A 0x100, B 0x200, X 0x400, Y 0x800, Black 0x1000, White 0x2000, left trigger 0x4000, right trigger 0x8000, matching
# the A 0x100 and B 0x200 the game's own replay-skip and MyCareer code test).  b779-pp5 held Black on this very screen
# for 120 frames and saw only the per-frame event 9, so the retail handler does nothing with it.
VIEW_PAD_VA = 0x00B37A88
VIEW_PAD_MASK = 0x00001000
VIEW_BUTTON = "Black"
PAD_COUNT = 8                    # the screens poll pads 0..7
PAD_STRIDE = 0x244               # bytes between two pads' blocks

_TEXT_STRIDE = 24
_TEXTS = ("Last Week", "2 Wks Ago", "3 Wks Ago", "4 Wks Ago", "5 Wks Ago", "6 Wks Ago", "7 Wks Ago", "8 Wks Ago")
# every label sits on its own 24-byte stride (the header routine multiplies by it), padded with zero bytes
LAST_WEEK_TEXT = b"".join(text.encode("utf-16-le").ljust(_TEXT_STRIDE, b"\0") for text in _TEXTS).ljust(
    _TEXT_STRIDE * MAX_VIEW_WEEKS, b"\0")

# --- retail routines and globals the cave reads or calls -----------------------------------------
STAGE_VA = 0x00E576A4
WEEK_VA = 0x00E576B4
YEAR_VA = 0x00E576B8
ROSTER_VA = 0x00B72918
FN_TEAM = 0x000C4D70
FN_LIST = 0x000F31B0
FN_LIST_INDEX = 0x00170510
FN_OVERALL = 0x000E6660
FN_STAGE_ENTER = 0x00247B20
FN_STAGE = 0x000C4BB0
FN_LEAGUE = 0x000C4B80
RETAIL_HEADER_TEXT = 0x00EB92D8
# b780 hunt3: the getter (0x365B20) and the label site (0x365E34) are shared. Retail draws Player Progress (descriptor
# 0x551800) and Weekly Prep's Player Results, titled "Preparation Results" (descriptor 0x551A40), with one handler
# (event 8, 0x365CE0). Their event 4 handlers store this word: 0x365F70 stores 0 (Player Progress), 0x365F90 stores 1
# (Preparation Results), and the retail getter takes the practice values when it is 1. Both hooks leave that screen
# retail.
SCREEN_MODE_VA = 0x00CC2388


# --- hook sites ---------------------------------------------------------------------------------
SITE_VISIBILITY = (0x002C26A0, bytes.fromhex("568bf2c746"))
SITE_STAGE_NEW_SEASON = (0x0013EF03, bytes.fromhex("e8188c1000"))
SITE_STAGE_NEXT = (0x00248641, bytes.fromhex("e8daf4ffff"))
SITE_WEEK = (0x000C4E60, bytes.fromhex("890db476e500c3"))
SITE_GAME_END = (0x001353FC, bytes.fromhex("e8cff9ffff"))         # call 0x134dd0 (second club's stat merge)
SITE_VALUE = (0x00365B20, bytes.fromhex("538b5c240c"))
SITE_HEADER = (0x00365E34, bytes.fromhex("bad892eb00"))
SITE_EVENT_POINTER = (0x00551808, struct.pack("<I", 0x000F40F0))   # screen descriptor +8: the list-screen event handler
SITE_TOTAL_SIZE = (0x0016AA26, bytes.fromhex("e8555d1600"))       # call 0x2d0780 (front-office size)
SITE_SAVE_FRONT_OFFICE = (0x0016E50D, bytes.fromhex("e87e221600"))  # call 0x2d0790 (write front office)
SITE_LOAD_END = (0x0016E815, bytes.fromhex("e8661f1600"))          # call 0x2d0780 (after the load)
SITE_ADMISSION = (0x0016ABB5, bytes.fromhex("e856feffffeb13"))     # call 0x16aa10; jmp 0x16abcf

FOOTER_ENTRY_BYTES = (
    (0x0016AA10, bytes.fromhex("56e83affffff")),      # push esi; call 0x16a950
    (0x0016E3F0, bytes.fromhex("81ec24080000")),      # sub esp,0x824
    (0x0016E540, bytes.fromhex("83ec14a1b8bdbd00")),  # sub esp,0x14; mov eax,[0xbdbdb8]
    (0x0016AB70, bytes.fromhex("568d3440c1e603")),    # push esi; lea esi,[eax+eax*2]; shl
)
FOOTER_GUARDS = (
    ("total_size", 0x16AA10, 0x24, "b0e6f1e31f6e6c2e0e5c8a9a4c3a4c0b9c3b6d1f8f6f1a6a7d0b0f2e6b0b7c6d"),
    ("save_front_office", 0x16E3F0, 0x150, "fbafb374865bf17a8d3716f468de28eb31c3119bbccd4282e7a8454dd630fd79"),
    ("load_end", 0x16E540, 0x66, "3fae05e6ebeeeab6f3444b89051944a7cdadeeb3e25e42800f482a936fe747f3"),
    ("admission", 0x16AB70, 0x71, "88b837948a533c94bb6af14d995a8a803d1f7bec9f257f081933ff5f87f7a9af"),
)

GUARDS = (
    ("coached_team", 0x000C4D70, 0x2B, "889b779e28323f3894bf937be5dc6c0f2e7e3d486233f41feee28acd7048fd39"),
    ("overall", 0x000E6660, 0x20, "71dc9b688f7bff8fbb96cac537f87baa864f212b5a9aa376d556ca27de6fb5e3"),
    ("player_list", 0x000F31B0, 0x43, "2a56fd6cd3ee619b21dd97469e8ad38607521aec146a14c0fcaa74b2df969e0a"),
    ("player_list_index", 0x00170510, 0x06, "ef53e39626a1f56685aeea674ccacc10683aa6711268a3ab503b84e311f623aa"),
    ("stage_enter", 0x00247B20, 0x1A, "9c5d1882c1b1254cd4350626a07d48ee6b313812568e9c6479eb4dcf294bced6"),
    ("visibility", 0x002C26A0, 0x30, "d2fdc73119dcd27672d4c6931e48e8db73a44f016b5bb582f98617f159700bd6"),
    ("value_getter", 0x00365B20, 0x14B, "de28b89c34bd93cf45db19b5c0c85e67bb8fb2b209c84d43c0d191781bbb412d"),
    ("value_helper", 0x00365B00, 0x20, "dad1bbfe0d3f155a9df8c341622a44c234916fab956417d50aedf95d0c765f90"),
    ("value_table", 0x00AEFBFC, 0x1A0, "bde9a060b25ade38914a074c95b2081548f543a11374a1ed3823955c02e0cda5"),
    ("header_context", 0x00365E20, 0x40, "6dc7bfaa61f1a2be4c695787a43399bd999f0177c29a22ced3522b6e19c00c2e"),
    ("screen_descriptor", 0x00551800, 0x30, "f0523debaafd92b19ddc1483b39be14ac2219e7b9e8ff514daed9daee45ee166"),
    ("new_season", 0x0013EEF0, 0x20, "bce2d9b67db13d51774a43fe7763853d75bb0b4c2c50d42ec32661f226e078e9"),
    ("next_season", 0x00248628, 0x28, "0f8174c1515f9c934e742a3cc8e14cf872ff9f6a74d399681900641f7fc3d403"),
    ("week_advance", 0x000C5D14, 0x20, "eb8c8b928d15c51927b2be3d9d9be47d125ca6330ddf56f7814e814547e6ce79"),
    ("game_end", 0x001353D0, 0x40, "43aeb9adc0db3244104a928fe684f2915a6c8f34478a62f78828976d92c5f9e6"),
    ("screen_event", 0x000F4268, 0x10, "13e838dff3bb9b334bfccb42574a81b2fb743ca8130dd23f54099eb3d411f08a"),
    ("list_screen_handler", 0x000F40F0, 0x139, "9b8cee178b68ce9a781b5c8e4dc16e1ed8b29f4b3ccaa07a580bdff39bf9478f"),
)
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)

JZ = "0f84"
JE = "0f84"
JNZ = "0f85"
JNE = "0f85"
JAE = "0f83"
JB = "0f82"
JBE = "0f86"
JL = "0f8c"
JLE = "0f8e"
JGE = "0f8d"

CODE_SIZE = 4096
DATA_SIZE = 16 + FOOTER_SIZE
# b780 j23: the footers a save may carry after its native size (nfl2k5_franchise_extension.FOOTER_SIZES x MyCareer).
_EXTENSION_BODY = 0x18000 - 16
_ADMITTED_EXTRAS = tuple(career + footer for footer in (0, FOOTER_SIZE, _EXTENSION_BODY, _EXTENSION_BODY + FOOTER_SIZE)
                         for career in (0, record.MYCAREER_FOOTER_SIZE) if career + footer)
TRAILER_SIZE = 24
TRAILER_MAGIC = 0x47505056          # "VPPG"
VARIANT_VISIBLE, VARIANT_FULL, VARIANT_HOSTED = 1, 2, 3
# b780 j23: HOSTED = the full screen and capture, but the franchise footer host (nfl2k5_franchise_footer) saves
# and loads the 34,320 bytes; this owner installs none of the four save-path sites.
HOSTED_TARGETS = (0x002D0780, 0x002D0790, 0x002D0780)   # retail targets in the unreachable footer hook code
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", (DATA_SIZE + 15) & ~15, 16))


class PlayerProgressScreenError(ValueError):
    """Unsupported executable, foreign installation, or no room for the owner."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PlayerProgressScreenError(message)


def _imm(value: int) -> str:
    return struct.pack("<I", value).hex()


def _rel32(target: int, site: int, size: int = 5) -> bytes:
    return struct.pack("<i", target - (site + size))


def _call_target(image: XbeImage, site: int, before: bytes) -> int:
    raw = image.read(site, len(before))
    if raw == before[:5]:
        if raw[0] != 0xE8:
            _require(raw[0] == 0xE9, f"site 0x{site:x} is not a call")
        return site + 5 + struct.unpack("<i", raw[1:5])[0]
    _require(raw[0] == 0xE8 and len(before) >= 5, f"site 0x{site:x} is not a call")
    return site + 5 + struct.unpack("<i", raw[1:5])[0]


def _assemble(code_va: int, data_va: int, map_va: int, text_va: int,
              capture_baseline_va: int, capture_week_va: int,
              size_target: int, save_target: int, load_target: int,
              visible_only: bool = False) -> tuple[bytes, dict[str, int]]:
    """The cave.  All intra-cave call targets are absolute and supplied by the caller."""
    a = _Asm(code_va)
    record_va = data_va + RECORD_VA_DELTA
    footer_va = data_va + 16

    # ---- visibility: stage 1..4 and 7..9 visible, everything else hidden -----------------------
    a.label("visibility")
    if not visible_only:
        a.b("66c705" + _imm(data_va) + "0000")  # mov word [view,previous],0: the screen opens on the season row
    a.b("a1" + _imm(STAGE_VA))                  # mov eax,[stage]
    a.b("c7420801000000")                       # mov dword [edx+8],1
    a.b("83f804"); a.j8("74", "vis4")           # cmp eax,4 ; je vis4
    a.b("83f801"); a.j8("72", "vis_hide")       # cmp eax,1 ; jb vis_hide
    a.b("83f803"); a.j8("76", "vis_show")       # cmp eax,3 ; jbe vis_show
    a.b("83f807"); a.j8("72", "vis_hide")       # cmp eax,7 ; jb vis_hide
    a.b("83f809"); a.j8("77", "vis_hide")       # cmp eax,9 ; ja vis_hide
    a.label("vis_show")
    a.b("c7420800000000")                       # mov dword [edx+8],0
    a.label("vis_hide")
    a.b("c3")
    a.label("vis4")
    a.b("ba02000000")                           # mov edx,2
    a.jmp_abs(0x0014FCD0)                       # retail stage-4 tail
    if visible_only:
        return a.assemble(), dict(a.labels)

    # ---- the screen's own event wrapper and the row label (b780 b9, D11) ---------------------------
    # b779-pp5 found that the old toggle sat on the shared ignored-event slot (0xF4268), which is the screen's
    # PER-FRAME event (event 9): it incremented the view at frame rate, so the label flickered and no button was
    # involved at all.  The wrapper below is screen-scoped instead: it replaces the screen descriptor's own event
    # pointer (0x551808, the list-screen handler 0xF40F0), so no other screen sees it.  On the per-frame event it
    # reads the pad's held-button word, and one press (not held, then held) steps the view: season, last week, 2
    # weeks ago ... up to the weeks the record stores, then back to the season.  Every other event, and every frame
    # without a new press, is handed to the retail handler by a plain jump, so it sees exactly the arguments the
    # caller passed.  The previous-state byte follows the button on every frame, so a held button steps once.
    a.label("event")
    a.b("83fa09"); a.j8("75", "ev_chain")         # cmp edx,9 ; jne chain (not the per-frame event)
    a.b("9c50")                                   # pushfd ; push eax
    a.b("5351")                                   # push ebx ; push ecx
    # the held-button word of every pad (the game polls eight, 0x244 bytes apart): whichever controller the owner uses
    a.b("31c0")                                   # xor eax,eax
    a.b("bb" + _imm(VIEW_PAD_VA))                 # mov ebx,first pad's held word
    a.b("b9" + _imm(PAD_COUNT))                   # mov ecx,pads
    a.label("ev_pads")
    a.b("0b03")                                   # or eax,[ebx]
    a.b("81c3" + _imm(PAD_STRIDE))                # add ebx,0x244
    a.b("49"); a.j8("75", "ev_pads")              # dec ecx ; jnz
    a.b("25" + _imm(VIEW_PAD_MASK))               # and eax,button mask
    a.b("f7d8" "1bc0" "f7d8")                     # neg eax ; sbb eax,eax ; neg eax -> 1 when the button is down
    a.b("0fb61d" + _imm(data_va + 1))             # movzx ebx,byte [previous]
    a.b("a2" + _imm(data_va + 1))                 # mov [previous],al
    a.b("85c0"); a.j8("74", "ev_done")            # test eax,eax ; jz done (up)
    a.b("85db"); a.j8("75", "ev_done")            # test ebx,ebx ; jnz done (was already down)
    # a new press: next view (0 = season, 1..count = stored weeks, never more than MAX_VIEW_WEEKS)
    a.b("813d" + _imm(record_va) + _imm(RECORD_MAGIC)); a.j8("75", "ev_none")   # cmp [record],magic ; jne none
    a.b("803d" + _imm(record_va + 4) + "01"); a.j8("75", "ev_none")              # cmp byte [version],1 ; jne none
    a.b("f605" + _imm(record_va + 5) + "01"); a.j8("74", "ev_none")              # test byte [flags],1 ; jz none
    a.b("0fb61d" + _imm(record_va + 10))          # movzx ebx,byte [count]
    a.b("83fb" + f"{MAX_VIEW_WEEKS:02x}"); a.j8("76", "ev_count_ok")             # cmp ebx,8 ; jbe
    a.b("b3" + f"{MAX_VIEW_WEEKS:02x}")           # mov bl,8
    a.label("ev_count_ok")
    a.b("0fb605" + _imm(data_va))                 # movzx eax,byte [view]
    a.b("40")                                     # inc eax
    a.b("39d8"); a.j8("76", "ev_store")           # cmp eax,ebx ; jbe store (still inside 0..count)
    a.label("ev_none")
    a.b("31c0")                                   # xor eax,eax (back to the season row)
    a.label("ev_store")
    a.b("a2" + _imm(data_va))                     # mov [view],al
    a.label("ev_done")
    a.b("59")                                     # pop ecx
    a.b("5b589d")                                 # pop ebx ; pop eax ; popfd
    a.label("ev_chain")
    a.jmp_abs(0x000F40F0)                         # the retail list-screen handler, arguments untouched

    # The label of the third row: the retail "+/- Change" for the season view, else the text of the stored week
    # the numbers show.  The view is clamped to the stored weeks exactly like the value getter below, so the label
    # never names a week the numbers do not show (no record, a short record, a stale byte: the retail label).
    # Call site 0x365E34 replaced `mov edx,0xEB92D8`; EAX and ECX are dead there (ECX is reloaded by the next lea).
    a.label("header")
    a.b("ba" + _imm(RETAIL_HEADER_TEXT))          # mov edx,retail "+/- Change"
    a.b("833d" + _imm(SCREEN_MODE_VA) + "00")     # cmp dword [0xCC2388],0 (b780 hunt3)
    a.j8("75", "hdr_done")                        # jne done: Preparation Results keeps the retail label
    a.b("0fb605" + _imm(data_va))                 # movzx eax,byte [view]
    a.b("85c0"); a.j8("74", "hdr_done")           # test eax,eax ; jz done (season)
    a.b("813d" + _imm(record_va) + _imm(RECORD_MAGIC)); a.j8("75", "hdr_done")
    a.b("803d" + _imm(record_va + 4) + "01"); a.j8("75", "hdr_done")
    a.b("f605" + _imm(record_va + 5) + "01"); a.j8("74", "hdr_done")
    a.b("0fb60d" + _imm(record_va + 10))          # movzx ecx,byte [count]
    a.b("39c8"); a.j8("76", "hdr_clamped")        # cmp eax,ecx ; jbe
    a.b("89c8")                                   # mov eax,ecx
    a.label("hdr_clamped")
    a.b("85c0"); a.j8("74", "hdr_done")           # no stored week: the season label
    a.b("48")                                     # dec eax
    a.b("6bc0" + f"{_TEXT_STRIDE:02x}")           # imul eax,eax,24
    a.b("8d90" + _imm(text_va))                   # lea edx,[eax+text]
    a.label("hdr_done")
    a.b("c3")

    # ---- stage-8 call wrapper: enter the stage, then capture the season baseline --------------
    a.label("stage_wrapper")
    a.b("60")                                   # pushad
    a.b("8be9")                                 # mov ebp,ecx (stage)
    a.call(FN_STAGE_ENTER)                      # call 0x247b20
    a.b("83fd08"); a.j8("75", "stage_done")     # cmp ebp,8 ; jne done
    a.call(capture_baseline_va)
    a.label("stage_done")
    a.b("61")                                   # popad
    a.b("c3")

    # ---- weekly advance -----------------------------------------------------------------------
    a.label("week_setter")
    a.b("60")                                   # pushad
    a.b("89cb")                                 # mov ebx,ecx (new week)
    a.b("8b35" + _imm(WEEK_VA))                 # mov esi,[week] (old week)
    a.b("890d" + _imm(WEEK_VA))                 # mov [week],ecx (the displaced setter)
    a.call(FN_STAGE)                            # call 0xc4bb0 (stage)
    a.b("83f808"); a.j8("74", "week_do")        # cmp eax,8 ; je
    a.b("83f809"); a.j8("75", "week_done")      # cmp eax,9 ; jne done
    a.label("week_do")
    a.b("85db"); a.j8("74", "week_done")        # a real week (not the stage-enter reset to 0)
    a.b("83fb11"); a.j8("77", "week_done")      # and not past 17
    a.b("8d5601")                               # lea edx,[esi+1]
    a.b("39d3"); a.j8("75", "week_done")        # cmp ebx,edx ; jne done
    a.call(code_va + _HELPERS.get("capture_ensure", 0))
    a.label("week_done")
    a.b("61")                                   # popad
    a.b("c3")

    # ---- value getter -------------------------------------------------------------------------
    # The game's own 0x365B00 value helper computes every visible attribute (some are sums or
    # tables, not one byte), so the screen asks it for both sides of the comparison.  The stored
    # side is staged into the live player's 28 ratings, read, and restored.
    a.label("value")
    # b780 hunt3: Preparation Results (Weekly Prep's Player Results) shares this getter; it gets the retail getter
    # with ECX, the arguments and the return address exactly as its caller left them.
    a.b("833d" + _imm(SCREEN_MODE_VA) + "00")   # cmp dword [0xCC2388],0
    a.j32(JNE, "value_screen_retail")
    a.b("53565755")                             # push ebx,esi,edi,ebp
    a.b("83ec48")                               # sub esp,0x48
    a.b("8b44245c")                             # mov eax,[esp+0x5c] mode
    a.b("8944242c")                             # [esp+0x2c]=mode
    a.b("8b442460")                             # mov eax,[esp+0x60] row
    a.b("89442428")                             # [esp+0x28]=row
    a.b("894c241c")                             # [esp+0x1c]=ecx (manager)
    a.b("894c2418")                             # [esp+0x18]=ecx, kept for the retail fallback (b778 pp1)
    a.b("8b4c241c"); a.call(FN_LIST)
    a.b("85c0"); a.j32(JZ, "value_retail")
    a.b("8944241c")                             # [esp+0x1c]=list record
    a.b("8bc8"); a.call(FN_LIST_INDEX)
    a.b("8b4c241c")                             # mov ecx,[esp+0x1c]
    a.b("3b81a4000000")                         # cmp eax,[ecx+0xa4]
    a.j32(JAE, "value_retail")
    a.b("8b5140")                               # mov edx,[ecx+0x40]
    a.b("8b0482")                               # mov eax,[edx+eax*4]
    a.b("85c0"); a.j32(JZ, "value_retail")
    a.b("89442420")                             # [esp+0x20]=player
    # record present?  The roster order is not stable across a week, so the slot is found by
    # identity (pbp_id | position << 16 | jersey << 24), never by the current list index.
    a.b("bd" + _imm(record_va))                 # mov ebp,record
    a.b("813d" + _imm(record_va) + _imm(RECORD_MAGIC)); a.j32(JNE, "value_retail")
    a.b("807d0401"); a.j32(JNE, "value_retail")
    a.b("f6450501"); a.j32(JZ, "value_retail")  # header baseline flag
    a.b("8b742420")                             # mov esi,[esp+0x20] (player)
    a.call(code_va + _HELPERS.get("identity", 0))
    a.call(code_va + _HELPERS.get("slot_for_identity", 0))
    a.b("85ff"); a.j32(JZ, "value_retail")
    a.b("897c2440")                             # [esp+0x40]=slot
    # selected column group
    a.b("8b44241c"); a.b("8b4064")              # mov eax,[list+0x64]
    a.b("89442424")                             # [esp+0x24]=group
    # selected view: 0 = season, 1..count = stored week
    a.b("0fb605" + _imm(data_va))               # movzx eax,byte [view]
    a.b("0fb64d0a")                             # movzx ecx,byte [record+10] count
    a.b("39c8"); a.j32(JBE, "view_ok")          # cmp eax,ecx ; jbe
    a.b("89c8")                                 # mov eax,ecx
    a.label("view_ok")
    a.b("89442430")                             # [esp+0x30]=view
    # current/previous staging pointers
    a.b("837c243000"); a.j32(JNE, "view_history")
    a.b("c744243c00000000")                     # season current = live
    a.b("8b442440"); a.b("83c006")              # season previous = slot baseline
    a.b("89442444")
    a.j32("e9", "sources_done")
    a.label("view_history")
    a.b("0fb64d0b")                             # movzx ecx,byte [record+11] head
    a.b("2b4c2430")                             # sub ecx,[esp+0x30] (view)
    a.b("7903")                                 # jns +3
    a.b("83c111")                               # add ecx,HISTORY_WEEKS
    a.b("894c2434")                             # [esp+0x34]=index
    a.b("89c8")                                 # mov eax,ecx
    a.b("6bc01d")                               # imul eax,eax,29
    a.b("03442440")                             # add eax,[esp+0x40] (slot)
    a.b("83c022")                               # add eax,0x22
    a.b("8944243c")                             # [esp+0x3c]=current source
    a.b("8b442430")                             # view
    a.b("0fb64d0a")                             # count
    a.b("39c8"); a.j32(JAE, "hist_base")        # view >= count -> baseline
    a.b("8b4c2434")                             # ecx=index
    a.b("49")                                   # dec ecx
    a.b("7903")
    a.b("83c111")
    a.b("89c8"); a.b("6bc01d"); a.b("03442440"); a.b("83c022")
    a.b("89442444")                             # previous source
    a.j32("e9", "sources_done")
    a.label("hist_base")
    a.b("8b442440"); a.b("83c006")              # previous = slot baseline
    a.b("89442444")
    a.label("sources_done")
    a.b("837c242800"); a.j32(JNE, "value_rating")
    # ---- overall row (stored overall for previous/history, live overall for the season current)
    a.b("837c243000"); a.j32(JNE, "hist_overall")
    a.b("8b4c2420"); a.call(FN_OVERALL)         # mov ecx,player ; call overall
    a.b("89442434")                             # current
    a.b("8b442440"); a.b("0fb64805")            # movzx ecx,byte [slot+5]
    a.b("894c2438")                             # previous
    a.j32("e9", "view_choose")
    a.label("hist_overall")
    a.b("8b44243c"); a.b("0fb6481c")            # current = snapshot overall
    a.b("894c2434")
    a.b("8b442430")                             # view
    a.b("0fb64d0a")                             # count
    a.b("39c8"); a.j8("72", "hist_overall_snap")  # view < count -> previous snapshot
    a.b("8b442440"); a.b("0fb64805")            # view == count -> baseline overall
    a.b("894c2438")
    a.j32("e9", "view_choose")
    a.label("hist_overall_snap")
    a.b("8b442444"); a.b("0fb6481c")            # previous = previous snapshot overall
    a.b("894c2438")
    a.j32("e9", "view_choose")
    # ---- rating row: the game's own helper, with the stored ratings staged in
    a.label("value_rating")
    a.b("8b4c2420")                             # ecx=player
    a.b("8b442424")                             # eax=group
    a.b("8b542428")                             # edx=row
    a.b("8b7c243c")                             # edi=current source
    a.call(code_va + _HELPERS.get("calc_value", 0))
    a.b("89442434")                             # current
    a.b("8b4c2420"); a.b("8b442424"); a.b("8b542428")
    a.b("8b7c2444")                             # edi=previous source
    a.call(code_va + _HELPERS.get("calc_value", 0))
    a.b("89442438")                             # previous
    a.label("view_choose")
    a.b("8b44242c")                             # mode
    a.b("85c0"); a.j32(JZ, "mode_previous")
    a.b("83f801"); a.j32(JE, "mode_current")
    a.b("8b442434"); a.b("2b442438")            # change = current - previous
    a.j32("e9", "mode_store")
    a.label("mode_previous")
    a.b("8b442438")
    a.j32("e9", "mode_store")
    a.label("mode_current")
    a.b("8b442434")
    a.label("mode_store")
    a.b("83c448"); a.b("5d5f5e5b"); a.b("c20c00")
    a.label("value_retail")
    # b778 pp1: the retail getter takes the screen manager in ECX (its first call, 0xF31B0, reads the list
    # through it). [esp+0x1c] holds the list record by now and ECX whatever the last call left, so on a
    # franchise with no record yet the fallback bugchecked at 0xF31B6 (Front Office > Player Progress froze).
    a.b("8b4c2418")                             # mov ecx,[esp+0x18] (the manager)
    a.b("83c448"); a.b("5d5f5e5b")              # restore the caller frame
    a.label("value_screen_retail")              # b780 hunt3: entered untouched for Preparation Results
    a.b("53"); a.b("8b5c240c")                  # replay the retail prologue
    a.jmp_abs(0x00365B25)

    # ---- identity helpers ---------------------------------------------------------------------
    a.label("identity")                         # esi = player -> eax = pbp | position << 16 | jersey << 24
    a.b("0fb74604")                             # movzx eax,word [esi+4]
    a.b("0fb65635")                             # movzx edx,byte [esi+0x35]
    a.b("c1e210"); a.b("09d0")                  # shl edx,16 ; or eax,edx
    a.b("8b5620"); a.b("c1ea03"); a.b("83e27f"); a.b("c1e218"); a.b("09d0")
    a.b("c3")

    a.label("slot_for_identity")                # eax = identity, ebp = record -> edi = slot or 0
    a.b("31c9")                                 # xor ecx,ecx
    a.label("sfi_loop")
    a.b("89ca"); a.b("69d2" + _imm(SLOT_SIZE))  # mov edx,ecx ; imul edx,edx,527
    a.b("8d7c1520")                             # lea edi,[ebp+edx+0x20]
    a.b("3907")                                 # cmp dword [edi],eax
    a.j8("75", "sfi_next")
    a.b("f6470401")                             # test byte [edi+4],1
    a.j8("74", "sfi_next")
    a.b("c3")
    a.label("sfi_next")
    a.b("41"); a.b("83f941"); a.j8("72", "sfi_loop")
    a.b("31ff")                                 # xor edi,edi
    a.b("c3")

    a.label("free_slot")                        # ebp = record -> edi = empty slot or 0
    a.b("31c9")
    a.label("fs_loop")
    a.b("89ca"); a.b("69d2" + _imm(SLOT_SIZE))
    a.b("8d7c1520")
    a.b("833f00")                               # cmp dword [edi],0
    a.j8("74", "fs_done")
    a.b("41"); a.b("83f941"); a.j8("72", "fs_loop")
    a.b("31ff")
    a.label("fs_done")
    a.b("c3")

    a.label("calc_value")                       # ecx=player, eax=group, edx=row, edi=source (0=live)
    a.b("53565755")                             # push ebx,esi,edi,ebp
    a.b("83ec20")                               # sub esp,0x20
    a.b("89ce")                                 # mov esi,ecx (player)
    a.b("89c3")                                 # mov ebx,eax (group)
    a.b("89d5")                                 # mov ebp,edx (row)
    a.b("31c9")
    a.label("cv_save")
    a.b("8a440e36"); a.b("88040c")              # save the live rating
    a.b("41"); a.b("83f91c"); a.j8("72", "cv_save")
    a.b("85ff"); a.j8("74", "cv_call")          # source 0 = live
    a.b("31c9")
    a.label("cv_copy")
    a.b("8a040f"); a.b("88440e36")              # stage the stored rating
    a.b("41"); a.b("83f91c"); a.j8("72", "cv_copy")
    a.label("cv_call")
    a.b("8bce"); a.b("8bc3")                    # ecx=player ; eax=group (ebx)
    a.b("8bd5")                                 # edx=row
    a.call(0x00365B00)                          # the retail per-attribute value helper
    a.b("89c3")                                 # ebx=result
    a.b("31c9")
    a.label("cv_restore")
    a.b("8a040c"); a.b("88440e36")              # restore the live rating
    a.b("41"); a.b("83f91c"); a.j8("72", "cv_restore")
    a.b("8bc3")                                 # mov eax,ebx
    a.b("83c420"); a.b("5d5f5e5b"); a.b("c3")

    # ---- snapshot capture ---------------------------------------------------------------------
    # mode 0: season/load baseline (clear and fill).  mode 1: a completed week's post-game ring
    # entry.  mode 3: ensure a same-year baseline exists without disturbing it.
    a.label("capture_baseline")
    a.b("b800000000"); a.j32("e9", "capture_common")
    a.label("capture_week")
    a.b("b801000000"); a.j32("e9", "capture_common")
    a.label("capture_ensure")
    a.b("b803000000")
    a.label("capture_common")
    a.b("60")                                   # pushad
    a.b("83ec40")                               # sub esp,0x40
    a.b("89442410")                             # [esp+0x10] = mode
    a.b("bd" + _imm(record_va))                 # mov ebp,record
    a.call(FN_LEAGUE)                           # franchise only (league type 2)
    a.b("83f802"); a.j32(JNE, "cap_done")
    a.b("a1" + _imm(ROSTER_VA)); a.b("85c0"); a.j32(JZ, "cap_done")
    a.b("8b401c"); a.b("85c0"); a.j32(JZ, "cap_done")
    # mode 3: a valid same-year baseline already exists -> done
    a.b("837c241003"); a.j32(JNE, "cap_mode1")
    a.b("813d" + _imm(record_va) + _imm(RECORD_MAGIC)); a.j32(JNE, "cap_mode1")
    a.b("807d0401"); a.j32(JNE, "cap_mode1")
    a.b("f6450501"); a.j32(JZ, "cap_mode1")
    a.b("0fb74506"); a.b("0fb715" + _imm(YEAR_VA)); a.b("39d0"); a.j32(JNE, "cap_mode1")
    a.j32("e9", "cap_done")
    a.label("cap_mode1")
    a.b("837c241001"); a.j32(JNE, "cap_baseline_team")   # modes 0/3 -> baseline
    # weekly: only an existing same-year baseline continues; never invent one here
    a.b("813d" + _imm(record_va) + _imm(RECORD_MAGIC)); a.j32(JNE, "cap_done")
    a.b("807d0401"); a.j32(JNE, "cap_done")
    a.b("0fb74506"); a.b("0fb715" + _imm(YEAR_VA)); a.b("39d0"); a.j32(JNE, "cap_done")
    a.b("f6450501"); a.j32(JZ, "cap_done")
    # team from the header index (the controller team can change during simulation)
    a.b("a1" + _imm(ROSTER_VA)); a.b("8b401c")
    a.b("0fb64d08"); a.b("69c9f4010000"); a.b("01c8")
    a.b("890424")                               # [esp]=team
    a.j32("e9", "cap_have_team")
    a.label("cap_baseline_team")
    a.call(FN_TEAM)
    a.b("85c0"); a.j32(JZ, "cap_done")
    a.b("890424")
    # roster readiness: a count and a first player
    a.b("0fb6881c010000")                       # movzx ecx,byte [eax+0x11c]
    a.b("85c9"); a.j32(JZ, "cap_done")
    a.b("833800")                               # cmp dword [eax],0
    a.j32(JZ, "cap_done")
    # clear the record body, then the footer and record headers
    a.b("89ef")                                 # mov edi,ebp
    a.b("31c0")                                 # xor eax,eax
    a.b("b9" + _imm(8568))                      # 34,272 bytes
    a.b("fc"); a.b("f3ab")                      # cld ; rep stosd
    a.b("b90f000000")                           # 15 bytes (record size is 34,287, not a dword multiple)
    a.b("f3aa")                                 # rep stosb
    a.b("bd" + _imm(record_va))                 # mov ebp,record
    a.b("c705" + _imm(footer_va) + _imm(FOOTER_MAGIC0))
    a.b("c705" + _imm(footer_va + 4) + _imm(FOOTER_MAGIC1))
    a.b("66c705" + _imm(footer_va + 8) + "0100")
    a.b("66c705" + _imm(footer_va + 10) + "2000")
    a.b("c705" + _imm(footer_va + 12) + _imm(RECORD_SIZE))
    a.b("c74500" + _imm(RECORD_MAGIC))
    a.b("c6450401")                             # version
    a.b("c6450501")                             # flags baseline
    a.b("66a1" + _imm(YEAR_VA)); a.b("66894506")# year
    a.b("c6450900"); a.b("c6450a00"); a.b("c6450b00")
    a.label("cap_have_team")
    a.b("8b0424")                               # team
    a.b("0fb6881c010000")                       # count
    a.b("83f941"); a.j32(JBE, "cap_count_ok")
    a.b("b941000000")
    a.label("cap_count_ok")
    a.b("894c2414")                             # [esp+0x14]=count
    a.b("31db")                                 # xor ebx,ebx
    a.label("cap_slot")
    a.b("3b5c2414"); a.j32(JAE, "cap_slots_done")
    a.b("8b0424"); a.b("8b3498")                # mov eax,[esp] ; mov esi,[eax+ebx*4]
    a.b("85f6"); a.j32(JZ, "cap_next")
    a.b("8974240c")                             # [esp+0x0c]=player
    a.b("8bce"); a.call(FN_OVERALL)
    a.b("8944241c")                             # [esp+0x1c]=overall
    a.b("8b74240c")                             # esi=player
    a.call(code_va + _HELPERS.get("identity", 0))
    a.b("89442420")                             # [esp+0x20]=identity
    a.b("bd" + _imm(record_va))
    a.call(code_va + _HELPERS.get("slot_for_identity", 0))
    a.b("85ff"); a.j32(JNZ, "cap_found")
    a.b("bd" + _imm(record_va))
    a.call(code_va + _HELPERS.get("free_slot", 0))
    a.b("85ff"); a.j32(JNZ, "cap_new_slot")
    # no free slot: reuse the slot at the current roster index
    a.b("89d8"); a.b("69c0" + _imm(SLOT_SIZE)); a.b("8d7c0520")
    a.label("cap_new_slot")
    # a new player (or a baseline capture): reset this slot to the live values
    a.b("8b74240c")                             # esi=player
    a.b("8b442420"); a.b("8907")                # identity
    a.b("8b44241c"); a.b("884705")              # overall
    a.b("c6470403")                             # identity + baseline
    a.b("31c9")
    a.label("cap_reset_copy")
    a.b("8a540e36"); a.b("88540f06")
    a.b("41"); a.b("83f91c"); a.j32(JB, "cap_reset_copy")
    a.b("31c9")                                 # ecx = snapshot index
    a.label("cap_reset_snap")
    a.b("89c8"); a.b("6bc01d")                  # eax = ecx*29
    a.b("8d540722")                             # edx = edi+eax+0x22
    a.b("31f6")                                 # esi = rating index
    a.label("cap_reset_rat")
    a.b("8a443706"); a.b("880432")              # al=[edi+esi+6]; [edx+esi]=al
    a.b("46"); a.b("83fe1c"); a.j32(JB, "cap_reset_rat")
    a.b("8a4705"); a.b("88421c")                # snapshot overall = baseline overall
    a.b("41"); a.b("83f911"); a.j32(JB, "cap_reset_snap")
    a.j32("e9", "cap_next")
    a.label("cap_found")
    a.b("837c241001"); a.j32(JNE, "cap_new_slot")   # baseline/ensure resets even a known slot
    # weekly capture writes the post-game values to the ring at head
    a.b("bd" + _imm(record_va))
    a.b("0fb6450b")                             # head
    a.b("6bc01d")                               # *29
    a.b("8d540722")                             # lea edx,[edi+eax+0x22]
    a.b("31c9")
    a.label("cap_week_copy")
    a.b("8a440e36"); a.b("88440a00")            # al=player rating; [edx+ecx]=al
    a.b("41"); a.b("83f91c"); a.j32(JB, "cap_week_copy")
    a.b("8b44241c"); a.b("88421c")              # snapshot overall
    a.j32("e9", "cap_next")
    a.label("cap_next")
    a.b("43"); a.j32("e9", "cap_slot")
    a.label("cap_slots_done")
    a.b("837c241001"); a.j32(JNE, "cap_baseline_header")
    # advance the ring and header, labelled with the week just completed (post-game)
    a.b("bd" + _imm(record_va))
    a.b("0fb6450b"); a.b("40"); a.b("83f811"); a.j8("72", "cap_head_ok")
    a.b("31c0")
    a.label("cap_head_ok")
    a.b("88450b")
    a.b("0fb6450a"); a.b("40"); a.b("83f811"); a.j8("76", "cap_count_ok2")
    a.b("b811000000")
    a.label("cap_count_ok2")
    a.b("88450a")
    a.b("804d0502")                             # history flag
    a.b("a1" + _imm(WEEK_VA)); a.b("884509")    # last completed week = the simulated week
    a.j32("e9", "cap_team_index")
    a.label("cap_baseline_header")
    a.b("bd" + _imm(record_va))
    a.b("c6450501"); a.b("c6450900")
    a.b("c605" + _imm(data_va) + "00")          # a new baseline starts on the season view
    a.label("cap_team_index")
    a.b("8b0424")                               # team pointer
    a.b("8b0d" + _imm(ROSTER_VA)); a.b("8b491c")
    a.b("29c8"); a.b("31d2"); a.b("b9f4010000"); a.b("f7f1")
    a.b("884508")                               # team index
    a.label("cap_done")
    a.b("83c440"); a.b("61"); a.b("c3")

    # ---- game end: run the second club's stat merge, then snapshot the user's completed week ----
    a.label("game_end")
    a.b("9c")                                   # pushfd
    a.b("60")                                   # pushad
    a.b("ff74242c")                             # push arg1 (edx) for the displaced merge
    a.b("ff74242c")                             # push arg2 (1)
    a.call(0x00134DD0)                          # retail per-player stat merge (ret 8)
    a.b("8b5c2444")                             # mov ebx,[esp+0x44] (game struct)
    a.b("85db"); a.j32(JZ, "ge_retail")
    a.b("0fb64b01")                             # movzx ecx,byte [ebx+1] (club 1)
    a.b("0fb65302")                             # movzx edx,byte [ebx+2] (club 2)
    a.b("89ce")                                 # mov esi,ecx
    a.b("89d5")                                 # mov ebp,edx
    a.b("a1" + _imm(ROSTER_VA)); a.b("85c0"); a.j32(JZ, "ge_retail")
    a.b("8b781c"); a.b("85ff"); a.j32(JZ, "ge_retail")
    a.call(FN_TEAM)
    a.b("85c0"); a.j32(JZ, "ge_retail")
    a.b("29f8")                                 # sub eax,edi (team - array)
    a.b("31d2")                                 # xor edx,edx
    a.b("b9f4010000")                           # mov ecx,0x1f4
    a.b("f7f1")                                 # div ecx -> eax = team index
    a.b("39f0"); a.j8("74", "ge_stage")         # user is club 1
    a.b("39e8"); a.j8("75", "ge_retail")        # not club 2
    a.label("ge_stage")
    a.call(FN_STAGE)
    a.b("83f808"); a.j8("74", "ge_capture")
    a.b("83f809"); a.j8("75", "ge_retail")
    a.label("ge_capture")
    a.call(capture_week_va)
    a.label("ge_retail")
    a.b("61"); a.b("9d")                        # popad ; popfd
    a.b("c20800")                               # ret 8 (the original merge call's args)

    # ---- footer hooks -------------------------------------------------------------------------
    a.label("size_hook")
    a.call(size_target)
    a.b("05" + _imm(FOOTER_SIZE))               # add eax,FOOTER_SIZE
    a.b("c3")

    a.label("save_hook")
    a.b("51")                                   # push ecx
    a.call(save_target)
    a.b("83c404")                               # add esp,4
    a.b("9c")                                   # pushfd
    a.b("60")                                   # pushad
    a.b("8b5c2410")                             # mov ebx,[esp+0x10] (saved EBX)
    a.b("81fb" + _imm(FOOTER_SIZE)); a.j32(JB, "save_done")
    a.b("8b742404")                             # mov esi,[esp+4] (saved ESI)
    a.b("89f7")                                 # mov edi,esi
    a.b("01df")                                 # add edi,ebx
    a.b("81ef" + _imm(FOOTER_SIZE))
    a.b("be" + _imm(footer_va))                 # mov esi,footer
    a.b("b9" + _imm(FOOTER_SIZE))
    a.b("fc")                                   # cld
    a.b("f3a4")                                 # rep movsb
    a.label("save_done")
    a.b("61"); a.b("9d"); a.b("c3")             # popad ; popfd ; ret

    a.label("load_hook")
    a.call(load_target)
    a.b("9c"); a.b("60")
    a.b("8b85ccc1bd00")                         # mov eax,[ebp+0xbdc1cc] (file size)
    a.b("3d" + _imm(FOOTER_SIZE)); a.j32(JB, "load_clear")
    a.b("89f7")                                 # mov edi,esi (file buffer)
    a.b("01c7")                                 # add edi,eax
    a.b("81ef" + _imm(FOOTER_SIZE))
    a.b("813f" + _imm(FOOTER_MAGIC0)); a.j32(JNE, "load_clear")
    a.b("817f04" + _imm(FOOTER_MAGIC1)); a.j32(JNE, "load_clear")
    a.b("66817f080100"); a.j32(JNE, "load_clear")
    a.b("66817f0a2000"); a.j32(JNE, "load_clear")
    a.b("817f0c" + _imm(RECORD_SIZE)); a.j32(JNE, "load_clear")
    a.b("89fe")                                 # mov esi,edi
    a.b("bf" + _imm(footer_va))                 # mov edi,footer
    a.b("b9" + _imm(FOOTER_SIZE))
    a.b("fc"); a.b("f3a4")
    a.j32("e9", "load_done")
    a.label("load_clear")
    a.b("bf" + _imm(footer_va))
    a.b("31c0")
    a.b("b9" + _imm(FOOTER_SIZE // 4))
    a.b("fc"); a.b("f3ab")                      # rep stosd
    a.call(capture_baseline_va)                 # an old save starts a fresh history here
    a.label("load_done")
    a.b("61"); a.b("9d"); a.b("c3")

    a.label("admission")
    # b779 ag1: admitted franchise sizes, each also with the MyCareer footer, the Player Progress footer or both:
    # retail (720,044), this build's own native size (720,044 + [0xB72808] - 0x91000: 724,140 on the 0x92000 arena,
    # the capacity size on the capacity arena), and on a capacity build larger than beta-78's, beta-78's 847,020
    # save (nfl2k5_roster_arena.LEGACY_CAPACITY_SAVE_SIZE), which loads and migrates.
    a.b("8b8eccc1bd00")                         # mov ecx,[esi+0xbdc1cc] (file size)
    a.b("b8" + _imm(record.RETAIL_SAVE_SIZE)); a.j32("e8", "adm_family"); a.j8("74", "adm_ok")
    a.b("a1" + _imm(0x00B72808))                # mov eax,[0xb72808] (arena size)
    a.b("05" + _imm(record.RETAIL_SAVE_SIZE - 0x91000)); a.j32("e8", "adm_family"); a.j8("74", "adm_ok")
    a.b("3d" + _imm(record.LEGACY_CAPACITY_SAVE_SIZE)); a.j8("76", "adm_bad")
    a.b("b8" + _imm(record.LEGACY_CAPACITY_SAVE_SIZE)); a.j32("e8", "adm_family"); a.j8("74", "adm_ok")
    a.label("adm_bad")
    a.b("b801000000"); a.b("5e"); a.b("c3")     # mov eax,1 ; pop esi ; ret (damaged)
    a.label("adm_ok")
    a.b("31c0"); a.b("5e"); a.b("c3")
    a.label("adm_family")                       # ZF: ecx is eax plus 0, the career block, then any footer
    # b780 j23: one family for every footer (nfl2k5_franchise_extension.admitted_sizes): 0, the Player Progress
    # footer, the extension body, or both, each with or without the MyCareer block.
    a.b("39c1"); a.j8("74", "adm_family_done")
    for extra in _ADMITTED_EXTRAS:
        a.b("8d90" + _imm(extra)); a.b("39d1"); a.j8("74", "adm_family_done")
    a.b("83f9ff")                               # cmp ecx,-1: a file size is never 0xFFFFFFFF, so ZF = 0 here
    a.label("adm_family_done")
    a.b("c3")
    return a.assemble(), dict(a.labels)


def _trailer(variant: int, size_target: int, save_target: int, load_target: int,
             native_admission: bool = True) -> bytes:
    return struct.pack("<IIIIII", TRAILER_MAGIC, variant, size_target, save_target, load_target,
                       int(native_admission))


def _finish(blob: bytes, variant: int, size_target: int, save_target: int, load_target: int,
            native_admission: bool = True) -> bytes:
    _require(len(blob) <= CODE_SIZE - TRAILER_SIZE, "cave does not fit its allocation")
    tail = _trailer(variant, size_target, save_target, load_target, native_admission)
    return blob.ljust(CODE_SIZE - TRAILER_SIZE, b"\xcc") + tail


_HELPERS: dict[str, int] = {}
_TEMPLATE, _LABELS = _assemble(0, 0, 0, 0, 0, 0, 0, 0, 0)
_HELPERS.update({name: _LABELS[name] for name in ("identity", "slot_for_identity", "free_slot", "calc_value", "capture_ensure")})
_MAP_OFFSET = len(_TEMPLATE)
_TEXT_OFFSET = _MAP_OFFSET + len(MAP)
_VISIBLE_TEMPLATE, _VISIBLE_LABELS = _assemble(0, 0, 0, 0, 0, 0, 0, 0, 0, visible_only=True)
_TRAILERS = ()


def labels() -> dict[str, int]:
    return dict(_LABELS)


def _code(visible_only: bool, code_va: int, data_va: int,
          size_target: int, save_target: int, load_target: int,
          use_native_admission: bool = True, hosted: bool = False) -> bytes:
    if visible_only:
        first, labels_now = _assemble(code_va, data_va, 0, 0, 0, 0, 0, 0, 0, visible_only=True)
        _require(len(first) == len(_VISIBLE_TEMPLATE) and labels_now == _VISIBLE_LABELS,
                 "visibility cave assembly drifted")
        return _finish(first, VARIANT_VISIBLE, 0, 0, 0)
    first, labels_now = _assemble(code_va, data_va, 0, 0, 0, 0, 0, 0, 0)
    map_off = len(first)
    text_off = map_off + len(MAP)
    code, again = _assemble(code_va, data_va, code_va + map_off, code_va + text_off,
                            code_va + labels_now["capture_baseline"],
                            code_va + labels_now["capture_week"],
                            size_target, save_target, load_target)
    _require(len(code) == len(first) and again == labels_now, "cave assembly drifted")
    blob = code + MAP + LAST_WEEK_TEXT
    if hosted:
        return _finish(blob, VARIANT_HOSTED, 0, 0, 0, False)
    return _finish(blob, VARIANT_FULL, size_target, save_target, load_target, use_native_admission)


def code_for(code_va: int, data_va: int, targets: tuple[int, int, int] | None = None,
             use_native_admission: bool = True) -> bytes:
    """The full allocation: cave, row map, week labels, int3 padding and the hook trailer."""
    size_target, save_target, load_target = targets or (0x002D0780, 0x002D0790, 0x002D0780)
    return _code(False, code_va, data_va, size_target, save_target, load_target, use_native_admission)


def visible_code_for(code_va: int) -> bytes:
    return _code(True, code_va, 0, 0, 0, 0)


def hosted_code_for(code_va: int, data_va: int) -> bytes:
    """b780 j23: the hosted variant's allocation: the full cave (its footer hooks unreachable), trailer variant 3."""
    return _code(False, code_va, data_va, *HOSTED_TARGETS, use_native_admission=False, hosted=True)


def _sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    """Every executable edit: label, VA, retail bytes, patched bytes."""
    lab = _LABELS
    vis = code_va + lab["visibility"]
    stage = code_va + lab["stage_wrapper"]
    week = code_va + lab["week_setter"]
    value = code_va + lab["value"]
    header = code_va + lab["header"]
    event = code_va + lab["event"]
    return [
        ("visibility", SITE_VISIBILITY[0], SITE_VISIBILITY[1],
         b"\xe9" + _rel32(vis, SITE_VISIBILITY[0])),
        ("stage_new_season", SITE_STAGE_NEW_SEASON[0], SITE_STAGE_NEW_SEASON[1],
         b"\xe8" + _rel32(stage, SITE_STAGE_NEW_SEASON[0])),
        ("stage_next_season", SITE_STAGE_NEXT[0], SITE_STAGE_NEXT[1],
         b"\xe8" + _rel32(stage, SITE_STAGE_NEXT[0])),
        ("week_advance", SITE_WEEK[0], SITE_WEEK[1],
         b"\xe9" + _rel32(week, SITE_WEEK[0]) + b"\x90" * (len(SITE_WEEK[1]) - 5)),
        ("game_end", SITE_GAME_END[0], SITE_GAME_END[1],
         b"\xe8" + _rel32(code_va + lab["game_end"], SITE_GAME_END[0])),
        ("value_getter", SITE_VALUE[0], SITE_VALUE[1],
         b"\xe9" + _rel32(value, SITE_VALUE[0])),
        ("change_header", SITE_HEADER[0], SITE_HEADER[1],
         b"\xe8" + _rel32(header, SITE_HEADER[0])),
        ("event_pointer", SITE_EVENT_POINTER[0], SITE_EVENT_POINTER[1],
         struct.pack("<I", event)),
    ]


def _footer_sites(code_va: int, include_admission: bool = True) -> list[tuple[str, int, bytes, bytes]]:
    lab = _LABELS
    sites = [
        ("total_size", SITE_TOTAL_SIZE[0], SITE_TOTAL_SIZE[1],
         b"\xe8" + _rel32(code_va + lab["size_hook"], SITE_TOTAL_SIZE[0])),
        ("save_front_office", SITE_SAVE_FRONT_OFFICE[0], SITE_SAVE_FRONT_OFFICE[1],
         b"\xe8" + _rel32(code_va + lab["save_hook"], SITE_SAVE_FRONT_OFFICE[0])),
        ("load_end", SITE_LOAD_END[0], SITE_LOAD_END[1],
         b"\xe8" + _rel32(code_va + lab["load_hook"], SITE_LOAD_END[0])),
    ]
    if include_admission:
        sites.append(("admission", SITE_ADMISSION[0], SITE_ADMISSION[1],
                      b"\xe9" + _rel32(code_va + lab["admission"], SITE_ADMISSION[0])
                      + b"\x90" * (len(SITE_ADMISSION[1]) - 5)))
    return sites


def allocation(payload: bytes) -> tuple[dict, dict] | None:
    if space.status(payload) == "foreign":
        return None
    rows = space.layout(payload)["allocations"]
    code = [r for r in rows if r["owner"] == OWNER and r["kind"] == "code"]
    data = [r for r in rows if r["owner"] == OWNER and r["kind"] == "data"]
    if not code and not data:
        return None
    _require(len(code) == 1 and len(data) == 1
             and (code[0]["size"], code[0]["align"]) == (CODE_SIZE, 16)
             and (data[0]["size"], data[0]["align"]) == (REQUESTS[1][2], 16),
             "foreign Player Progress allocation")
    return code[0], data[0]


def _trailer_at(image: XbeImage, code_va: int) -> tuple[int, int, int, int, bool] | None:
    raw = image.read(code_va + CODE_SIZE - TRAILER_SIZE, TRAILER_SIZE)
    magic, variant, size_target, save_target, load_target, native_admission = struct.unpack("<IIIIII", raw)
    if magic != TRAILER_MAGIC or variant not in (VARIANT_VISIBLE, VARIANT_FULL, VARIANT_HOSTED) or native_admission > 1:
        return None
    return variant, size_target, save_target, load_target, bool(native_admission)


#: Companion owners install their hook over the prologue of a shared save routine.
#: A recognized companion is not "foreign" (b778-bd2: a Modern retail build applied
#: franchise Auto Save before this owner and the late apply refused after ~10 min).
_SAVE_PROLOGUE_COMPANIONS = (
    (0x0016E540, "nfl2k5_franchise_autosave"),
    (0x0016E540, "nfl2k5_my_career_mode"),
)

# The shipped v0.6.1 image predates Player Progress. Its Auto Save load hook chains
# with older Practice and MyCareer revisions. A current install still needs current save prerequisites.
_V061_XBE_SHA256 = "9465382bfd617b6d1aeadc5653fefef256678c12a65a5f828705495291e40610"


def _save_prerequisites_ok(image: XbeImage) -> bool:
    for va, expected in FOOTER_ENTRY_BYTES:
        raw = image.read(va, len(expected))
        if raw == expected:
            continue
        if raw[:1] != b"\xe9":
            return False
        for site, module_name in _SAVE_PROLOGUE_COMPANIONS:
            if va != site:
                continue
            try:
                module = __import__("mod_editor.core." + module_name, fromlist=["status"])
                if module.status(image.data) == "applied":
                    break
            except (ImportError, ValueError, TypeError, KeyError, IndexError):
                continue
        else:
            return False
    return True


# b778 bd3: a site inside a guarded native routine that another owner hooks, (VA, retail bytes). The franchise
# economy (revision 3, AFTER_STAGE) redirects the stage getter call at the head of the next-season routine, five
# bytes before this owner's own stage_next_season site. It is accepted only as that owner's exact call into its own
# installed code, with the franchise economy reading back applied; the retail bytes restore the guarded digest.
CO_OWNER_SITES = ((0x00248628, bytes.fromhex("e873f4ffff")),   # call 0x247AA0, the retail stage getter
                  (0x00248632, bytes.fromhex("e809f5ffff")))   # b780-c6: call 0x247B40, the coaching carousel's site


def _co_owner_restore(image: XbeImage, va: int, size: int, content: bytearray) -> None:
    """Put back the retail bytes of another owner's site inside a guarded span when that owner is installed and the bytes
    are exactly its own: the franchise economy's stage getter call (0x248628) and, b780-c6, the coaching carousel's
    rollover call (0x248632)."""
    hooked = [(at, retail) for at, retail in CO_OWNER_SITES if va <= at and at + len(retail) <= va + size
              and bytes(content[at - va:at - va + len(retail)]) != retail]
    if not hooked:
        return
    payload = bytes(image.data)
    patched: dict[int, bytes] = {}
    from . import nfl2k5_franchise_economy as economy
    # b780 n6: a beta-79 economy reads "legacy" (b4: upgraded in place); its stage getter call is the same bytes
    if economy.status(payload) in ("applied", "legacy"):
        patched.update({site.va: site.patched for site in economy.sites()})
    if any(at == 0x00248632 for at, _retail in hooked):
        from . import nfl2k5_coach_carousel as carousel
        if carousel.status(payload) == "applied":
            code = carousel.allocations(payload)["code"]["va"]
            patched.update({at: after for _label, at, _before, after in carousel.sites(code)})
    for at, retail in hooked:
        if patched.get(at) == bytes(content[at - va:at - va + len(retail)]):
            content[at - va:at - va + len(retail)] = retail


def _guards_ok(image: XbeImage, checked_sites) -> bool:
    from . import nfl2k5_menu_look as menu_look            # b82: its places in the list page's handler
    from . import nfl2k5_weekly_prep as weekly_prep        # hf812: its three calls in the value getter (Preparation Results)
    for _name, va, size, digest in GUARDS:
        content = weekly_prep.canonical_context(bytes(image.data), va, image.read(va, size))
        content = bytearray(menu_look.canonical_context(bytes(image.data), va, content))
        for _label, at, before, _after in checked_sites:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        _co_owner_restore(image, va, size, content)
        if hashlib.sha256(content).hexdigest() != digest:
            return False
    return True


def _site_states(image: XbeImage, sites) -> set[str]:
    states = set()
    for _label, va, before, after in sites:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if raw == after else "foreign")
    return states


def _footer_prerequisite_ok(image: XbeImage, site) -> bool:
    """Retail, or the generic MyCareer owner's displaced call/jump at that same site."""
    _label, va, before, after = site
    raw = image.read(va, len(before))
    if raw == before or raw == after:
        return True
    if va == SITE_ADMISSION[0]:
        return raw[0] in (0xE8, 0xE9)
    return raw[0] == 0xE8


# b780 n6: beta-79 / SOFTDRINK 2K28 v0.8 carries the previous revision (frozen generator nfl2k5_player_progress_screen_b779:
# the old event slot 0xF4268 and the older cave). It reads "previous"; MyCareer and the franchise owners see its exact
# hooks through the functions below; apply() refuses to update it in place (MyCareer's beta-79 handlers are its chain
# targets), so the update is a rebuild from the retail game.
PREVIOUS_REVISION = "beta-79"
PREVIOUS_REFUSAL = ("The Player Progress screen on this disc is the beta 79 revision, chained to the beta 79 MyCareer, so "
                    "this release cannot update it in place. Rebuild from your retail game to get this release's screen.")


def _previous_module():
    from . import nfl2k5_player_progress_screen_b779 as previous
    return previous


def _revision(previous: bool):
    """(code_for, _sites, _footer_sites) of this release or of the beta-79 revision."""
    if previous:
        old = _previous_module()
        return old.code_for, old._sites, old._footer_sites
    return code_for, _sites, _footer_sites


def _exact_full_install(payload: bytes):
    """(code_va, displaced targets, previous) of this owner's complete full install without the native admission (its
    code blob, trailer and every main and footer hook exactly as apply() writes them; b780 n6: or exactly as beta-79
    wrote them, previous=True), else None (b778 bd3)."""
    try:
        found = allocation(payload)
        if not found:
            return None
        image = XbeImage(payload)
        code_va, data_va = found[0]["va"], found[1]["va"]
        trailer = _trailer_at(image, code_va)
        if trailer is None or trailer[0] != VARIANT_FULL or trailer[4]:
            return None
        targets = trailer[1:4]
        raw = image.read(code_va, CODE_SIZE)
        for previous in (False, True):
            make_code, make_sites, make_footer = _revision(previous)
            if raw != make_code(code_va, data_va, targets, use_native_admission=False):
                continue
            if all(image.read(va, len(after)) == after
                   for _label, va, _before, after in make_sites(code_va) + make_footer(code_va, include_admission=True)):
                return code_va, targets, previous
            return None
        return None
    except _ERRORS:
        return None


def chained_footer_sites(payload: bytes) -> dict[int, tuple[bytes, int | None]]:
    """b778 bd3: {VA: (this owner's installed bytes, displaced call target or None for the admission)} of the four
    franchise footer sites, for this owner's exact complete full install (_exact_full_install). The size, save and
    load hooks call the displaced targets recorded in the trailer (MyCareer's inline handlers when MyCareer was there
    first); the admission replaces MyCareer's and accepts its footer size too. Empty otherwise, so a caller that owned
    a displaced site (MyCareer) can accept these exact bytes and nothing else."""
    found = _exact_full_install(payload)
    if found is None:
        return {}
    code_va, targets, previous = found
    displaced = dict(zip(("total_size", "save_front_office", "load_end"), targets))
    return {va: (after, displaced.get(label))
            for label, va, _before, after in _revision(previous)[2](code_va, include_admission=True)}


def hosted_addresses(payload: bytes) -> tuple[int, int] | None:
    """b780 j23: (RAM footer VA, capture_baseline VA) of this owner's exact hosted install, else None. The franchise
    footer host saves and loads those 34,320 bytes and calls capture_baseline for a save without a valid footer."""
    try:
        found = allocation(payload)
        if not found or _recognize(payload) != "hosted":
            return None
        code_va, data_va = found[0]["va"], found[1]["va"]
        return data_va + 16, code_va + _LABELS["capture_baseline"]
    except _ERRORS:
        return None


def installed_main_sites(payload: bytes) -> list[tuple[str, int, bytes, bytes]]:
    """(label, VA, retail bytes, installed bytes) of this owner's main hooks, for its exact complete full install
    (_exact_full_install) or its exact hosted install (b780 j23); empty otherwise (b778 bd3, for MyCareer's view of a
    composed image)."""
    found = _exact_full_install(payload)
    if found is None:
        hosted_va = _exact_hosted_install(payload)
        return [] if hosted_va is None else _sites(hosted_va)
    return _revision(found[2])[1](found[0])


def _exact_hosted_install(payload: bytes) -> int | None:
    """b780-int: the code VA of this owner's exact hosted install (trailer variant 3, the hosted code blob and every
    main hook as apply() writes them), else None. Structural only, like _exact_full_install: it never asks the
    franchise save routine's other owners (MyCareer asks this owner from inside its own recognizer, and the full
    _recognize checks the save routine through MyCareer and Auto Save, which looped forever when a pool reserved this
    owner's allocation before its install)."""
    try:
        found = allocation(payload)
        if not found:
            return None
        image = XbeImage(payload)
        code_va, data_va = found[0]["va"], found[1]["va"]
        trailer = _trailer_at(image, code_va)
        if trailer is None or trailer[0] != VARIANT_HOSTED or tuple(trailer[1:]) != (0, 0, 0, False):
            return None
        if image.read(code_va, CODE_SIZE) != hosted_code_for(code_va, data_va):
            return None
        for _label, va, _before, after in _sites(code_va):
            if image.read(va, len(after)) != after:
                return None
        return code_va
    except _ERRORS:
        return None


def _displaced_targets(image: XbeImage) -> tuple[int, int, int]:
    return (_call_target(image, SITE_TOTAL_SIZE[0], SITE_TOTAL_SIZE[1]),
            _call_target(image, SITE_SAVE_FRONT_OFFICE[0], SITE_SAVE_FRONT_OFFICE[1]),
            _call_target(image, SITE_LOAD_END[0], SITE_LOAD_END[1]))


def _recognize(payload: bytes, *, inspect_historical_release: bool = False) -> str:
    _require(space.status(payload) != "foreign", "foreign XBE geometry")
    found = allocation(payload)
    image = XbeImage(payload)
    if not found:
        sites = _sites(0x0014DA000)
        _require(_site_states(image, sites) == {"retail"}, "mixed Player Progress sites without an allocation")
        _require(_guards_ok(image, sites), "foreign Player Progress prerequisite")
        _require(_save_prerequisites_ok(image)
                 or (inspect_historical_release and hashlib.sha256(payload).hexdigest() == _V061_XBE_SHA256),
                 "foreign franchise save routine")
        return "retail"
    code_va, data_va = found[0]["va"], found[1]["va"]
    trailer = _trailer_at(image, code_va)
    if trailer is None:
        _require(_site_states(image, _sites(code_va)) == {"retail"},
                 "mixed Player Progress sites without a trailer")
        _require(all(_footer_prerequisite_ok(image, site) for site in _footer_sites(code_va)),
                 "foreign franchise save hooks without a trailer")
        _require(image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE,
                 "foreign Player Progress code without a trailer")
        _require(_guards_ok(image, _sites(code_va)), "foreign Player Progress prerequisite")
        _require(_save_prerequisites_ok(image), "foreign franchise save routine")
        return "retail"
    variant, size_target, save_target, load_target, native_admission = trailer
    if variant == VARIANT_HOSTED:
        # b780 j23: the main sites are this owner's; the four save-path sites belong to the footer host (or are still
        # retail/MyCareer before it installs). They must never be this owner's own footer hooks.
        states = _site_states(image, _sites(code_va))
        _require(states in ({"retail"}, {"applied"}), "mixed hosted Player Progress sites")
        _require(_site_states(image, _footer_sites(code_va, include_admission=True)) <= {"retail", "foreign"},
                 "a hosted Player Progress build carries its own footer hooks")
        _require((size_target, save_target, load_target, native_admission) == (0, 0, 0, False),
                 "foreign hosted Player Progress trailer")
        _require(image.read(code_va, CODE_SIZE) == hosted_code_for(code_va, data_va), "foreign hosted Player Progress code")
        _require(_guards_ok(image, _sites(code_va)), "foreign Player Progress prerequisite")
        return "hosted" if states == {"applied"} else "retail"
    full_sites = _sites(code_va) + _footer_sites(code_va, include_admission=not native_admission)
    visible = _sites(code_va)[:1]
    if variant == VARIANT_VISIBLE:
        states = _site_states(image, visible)
        _require(states in ({"retail"}, {"applied"}), "mixed visibility sites")
        rest = _site_states(image, _sites(code_va)[1:])
        _require(rest == {"retail"}, "visibility-only build has extra Player Progress edits")
        _require(all(_footer_prerequisite_ok(image, site) for site in _footer_sites(code_va,
                                                                                   include_admission=False)),
                 "visibility-only build has foreign franchise save hooks")
        raw = image.read(code_va, CODE_SIZE)
        expected = visible_code_for(code_va)
        _require(raw == expected, "foreign visibility-only code")
        _require(_guards_ok(image, visible), "foreign Player Progress prerequisite")
        return "visible" if states == {"applied"} else "retail"
    raw = image.read(code_va, CODE_SIZE)
    targets = (size_target, save_target, load_target)
    previous = raw != code_for(code_va, data_va, targets, use_native_admission=native_admission)
    if previous:   # b780 n6: the exact beta-79 full install (code, nine sites and footer hooks) reads "previous"
        old = _previous_module()
        _require(raw == old.code_for(code_va, data_va, targets, use_native_admission=native_admission),
                 "foreign Player Progress code")
        full_sites = old._sites(code_va) + old._footer_sites(code_va, include_admission=not native_admission)
    states = _site_states(image, full_sites)
    _require(states in ({"retail"}, {"applied"}), "mixed Player Progress sites")
    if native_admission:
        _require(image.read(SITE_ADMISSION[0], 1) == b"\xe9",
                 "the native admission hook this build chains to is gone")
    _require(_guards_ok(image, full_sites), "foreign Player Progress prerequisite")
    if previous:
        _require(states == {"applied"}, "a beta-79 Player Progress cave without its hooks")
        return "previous"
    return "applied" if states == {"applied"} else "retail"


def status(payload: bytes) -> str:
    try:
        return _recognize(payload, inspect_historical_release=True)
    except _ERRORS:
        return "foreign"


def variant(payload: bytes) -> str | None:
    try:
        found = allocation(payload)
        if not found:
            return None
        trailer = _trailer_at(XbeImage(payload), found[0]["va"])
        if trailer is None:
            return None
        if trailer[0] == VARIANT_VISIBLE:
            return "visible" if _recognize(payload) == "visible" else None
        if trailer[0] == VARIANT_HOSTED:
            return "hosted" if _recognize(payload) == "hosted" else None
        return "full" if _recognize(payload) == "applied" else None
    except _ERRORS:
        return None


def apply(payload: bytes, *, visible_only: bool = False, hosted: bool = False) -> tuple[bytes, Mapping[str, object]]:
    """Install (or replay) the owner.  Needs the growable pool (xs1).

    b780 j23 ``hosted``: the full screen and capture without the four save-path hooks; install the franchise footer
    host (``nfl2k5_franchise_footer``) afterwards, which saves and loads this owner's footer."""
    _require(not (visible_only and hosted), "the hosted variant is the full screen; visible_only excludes it")
    state = _recognize(payload)
    if state == "hosted" and hosted:
        return payload, {"owner": OWNER, "experimental": True, "status": "already_applied", "changed_bytes": 0,
                         "edits": [], "variant": "hosted", "footer_size": FOOTER_SIZE, "save_growth": FOOTER_SIZE}
    common = {"owner": OWNER, "experimental": True, "code_bytes": CODE_SIZE,
              "data_bytes": REQUESTS[1][2], "record_size": RECORD_SIZE,
              "footer_size": FOOTER_SIZE, "save_growth": 0 if visible_only else FOOTER_SIZE}
    if state == "visible" and visible_only:
        return payload, {**common, "status": "already_applied", "changed_bytes": 0, "edits": []}
    if state == "applied" and not visible_only and not hosted:
        return payload, {**common, "status": "already_applied", "changed_bytes": 0, "edits": []}
    _require(state != "previous", PREVIOUS_REFUSAL)   # b780 n6
    _require(state in ("retail", "visible") and not (hosted and state == "visible"), "foreign Player Progress installation")
    before = payload
    if allocation(payload) is None:
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "Player Progress needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    else:
        allocation_receipt = {}
    code, data = allocation(payload)
    image = XbeImage(payload)
    targets = (0x002D0780, 0x002D0790, 0x002D0780)
    use_native_admission = False
    if not visible_only and not hosted:
        targets = _displaced_targets(image)
    blob = (hosted_code_for(code["va"], data["va"]) if hosted else
            _code(visible_only, code["va"], data["va"], *targets, use_native_admission=use_native_admission))
    payload, _ = space.install_code(payload, OWNER, blob)
    buf = bytearray(payload)
    image = XbeImage(payload)
    edits = (_sites(code["va"])[:1] if visible_only else _sites(code["va"]) if hosted else
             _sites(code["va"]) + _footer_sites(code["va"], include_admission=not use_native_admission))
    for label, va, old, new in edits:
        off = image.offset(va, len(old))
        raw = bytes(buf[off:off + len(old)])
        if label == "visibility" and raw != old:
            _require(raw == new, "visibility site is neither retail nor this owner")
            continue
        if label in ("total_size", "save_front_office", "load_end", "admission") and raw != old:
            _require(_footer_prerequisite_ok(image, next(site for site in _footer_sites(code["va"])
                                                        if site[0] == label)),
                     f"Player Progress site {label} is neither retail nor a MyCareer hook")
        else:
            _require(raw == old, f"Player Progress site {label} is not retail")
        buf[off:off + len(new)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    final_state = "visible" if visible_only else "hosted" if hosted else "applied"
    _require(_recognize(result) == final_state and space.status(result) == "applied",
             "Player Progress postcondition failed")
    return result, {**common, "status": "applied", "variant": final_state, "hosted": hosted,
                    "native_admission": use_native_admission,
                    "code_va": hex(code["va"]), "data_va": hex(data["va"]),
                    "before_sha256": hashlib.sha256(before).hexdigest(),
                    "after_sha256": hashlib.sha256(result).hexdigest(),
                    "changed_bytes": space.count_differing_bytes(before, result),
                    "file_growth": len(result) - len(before), "allocation": allocation_receipt,
                    "edits": [{"label": label, "va": hex(va), "size": len(old)} for label, va, old, _new in edits],
                    "reservations": [r for r in space.reservations(result) if r["owner"] == OWNER],
                    "hooks": {"visibility": hex(SITE_VISIBILITY[0]),
                              "stage8": [hex(SITE_STAGE_NEW_SEASON[0]), hex(SITE_STAGE_NEXT[0])],
                              "week": hex(SITE_WEEK[0]), "value": hex(SITE_VALUE[0]),
                              "header": hex(SITE_HEADER[0]), "event": hex(SITE_EVENT_POINTER[0]),
                              "total_size": hex(SITE_TOTAL_SIZE[0]),
                              "save_front_office": hex(SITE_SAVE_FRONT_OFFICE[0]),
                              "load_end": hex(SITE_LOAD_END[0]), "admission": hex(SITE_ADMISSION[0])},
                    "integration_order": "after nfl2k5_weekly_progression, before nfl2k5_module_loader"}


__all__ = ["OWNER", "BUILD_CAPTION", "HELP_TEXT", "VISIBLE_CAPTION", "VISIBLE_HELP_TEXT", "CODE_SIZE", "DATA_SIZE", "REQUESTS", "GUARDS",
           "SITE_VISIBILITY", "SITE_STAGE_NEW_SEASON", "SITE_STAGE_NEXT", "SITE_WEEK", "SITE_VALUE",
           "SITE_HEADER", "SITE_EVENT_POINTER", "SITE_TOTAL_SIZE", "SITE_SAVE_FRONT_OFFICE",
           "SITE_LOAD_END", "SITE_ADMISSION", "PlayerProgressScreenError", "allocation", "apply",
           "code_for", "hosted_addresses", "hosted_code_for", "labels", "status", "variant", "visible_code_for"]
