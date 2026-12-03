"""EXPERIMENTAL / UNWITNESSED 2026 Monday Night Football scorebug owner in owned RX/RW pages.

Beta 71 revision 10 selects the sprite engine for an appended SPR5 scene.
The PNG/JSON compiler supplies every quad and glyph; production resources
contain no appended FONT. Historical resource probes retain their ABI fallback.
The larger RX owner is promoted by the allocator; all mutable state remains RW.
Beta 76 revision 11 adds the Franchise team records (counted once at setup with
the retail per-week counters, regular-season rows only), their tabs, the
possession arrow and the used-timeout states; CODE_SIZE 4096 -> 4608 for them.
Beta 76 sb revision 12 draws the 2026 ESPN bar's remaining states: the black ESPN
wordmark plate with no down (kick and point-after phases, pregame, the half, the
overtime toss, and in place of the hang-time, ball-on and FUMBLE plates), the
interim "3rd Down" label, ":54" under a minute, HALFTIME, the TIMEOUT tab and the
red play clock at 5 seconds and under; CODE_SIZE 4608 -> 5376 for them, and the
update now hands the frame time FC9C0 receives to the engine.
b780 pres2 revision 17 draws the 2026 bar on the pause screen: the Paused menu's backdrop (0x6BEF0 -> 0x64FE0) draws the
frozen game and the retail play-call panel (0x8CA00, which this owner keeps off) but never the HUD draw, so no score showed
while paused. One owned hook takes the backdrop's call to 0x8CA00 (0x65092), and the engine draws the bar there, moved into
the band above the menu so the PAUSED banner and the menu stay untouched; CODE_SIZE 5920 -> 6336 for it.
Revision 18 runs the overlay after the native backdrop only when the actual top menu is the root Paused descriptor.
The shared Game Plan, Options and Quit backdrops show their native titles without the overlaid score.

Private textures are resolved in GAMEDATA, the resident HUD collection.
Reserve the union of REQUESTS and other owners before applying either patch.
"""
from __future__ import annotations

import struct

from . import nfl2k5_xbe_space as space
from . import nfl2k5_scorebug_fonts as fonts  # noqa: F401 - the historical beta 61 emitter test runs old code in this namespace
from . import nfl2k5_scorebug_ingame as scene
from . import nfl2k5_playcall_layout as playcall_layout
from .nfl2k5_draft_ai import _Asm
from .nfl2k5_bump_strength import _sections, section_digest

OWNER = "nfl2k5_scorebug_runtime"
CODE_SIZE, DATA_SIZE = 6336, 128  # b780 pres2: +416 for the pause-screen bar (the 5,920-byte allocation held 16 spare bytes; the body is 6,314); b780 p2: +544 for the ball spot and the page strip fit; beta 76 s15: +512 for records, tabs, arrow; sb: +768 for the broadcast states; the owner is placed last in the scale-out RX pool
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
HOOKS = {"setup": (0xFCE56, bytes.fromhex("e845f3ffff")),
         "update": (0xFCFA2, bytes.fromhex("e819faffff"))}
# Beta 76 sb B1 (play calling): the per-frame hide in FUN_0008bea0 calls the owner, which keeps the bar while the
# retail play-call bar's mode is on; the retail play-call bar's draw (0x8CA00) takes its own "mode off" exit, and the
# engine reads that jump (0x8CA18) as the build's guard. Build with NFL2K5_SCOREBUG_PLAYCALL=retail to keep retail play
# calling (the retail top bar, our bar hidden).
PLAYCALL_HOOK = ("sprite_playcall_hide", 0x8BEA0, bytes.fromhex("e80b080700"))
PLAYCALL_EDITS = ((0x8CA18, bytes.fromhex("0f8421050000"), bytes.fromhex("e92205000090"), "sb play-call bar off (0x8CA00)"),)
# b81 I17b: a second play-call hide, 0xACAC3 is a tail jmp to the retail hide 0xFC6B0. Point it at the same owner
# function as 0x8BEA0 so the bar is not hidden (and the field not squeezed) while play calling; with the mode off the
# owner calls 0xFC6B0 and returns to 0xACAC3's caller exactly as the retail jmp did. New bytes depend on the owner's VA.
PLAYCALL_TAIL = (0xACAC3, bytes.fromhex("e9e8fb0400"), "sprite_playcall_hide", "sb play-call hide (0xACAC0)")
# b81 I16: 0xFB980 is called only from the scorebug's down/distance formatter (0xFC915). It scaled both yard-line
# endpoints with field-units*0.010936+49.9, truncated, then added 1 whenever a fraction remained: a 11.4-yard gap
# printed as 12 while the penalty graphic (0x117AD0) rounds to 11. Add 0.5 to the shared field offset and clear both
# +1 corrections, so the scorebug truncates x+50.4, i.e. rounds to the nearest yard, matching the penalty formatter.
DISTANCE_ROUND_SITES = (
    (0xFB9BE, bytes.fromhex("8d5101"), bytes.fromhex("8d5100"), "down distance first-endpoint ceil"),
    (0xFBA24, bytes.fromhex("8d4101"), bytes.fromhex("8d4100"), "down distance second-endpoint ceil"),
    (0x4EEAAC, bytes.fromhex("9a994742"), bytes.fromhex("9a994942"), "down distance field offset +0.5"),
)
# b780 gc1: beta 76 to beta 80 also turned 0x8C450 off (0x8C465 je -> jmp), taking it for a second play-call bar draw.
# It is the franchise Gamecast's score panel: its one caller is 0xEC555 in 0xEC550, the draw event of the
# visualsimulatormenu event table (0x51C3E0 slot 8, named by the menu descriptor at 0x51C460), and it fills the
# franchise IFF's "scorepanel" (teams, scores, quarter, clock, down and distance, ball spot) from the simulator's
# state. With it off the Gamecast showed no score or time (v0.8 and the v0.9 RC). Every build now leaves it retail.
GAMECAST_PANEL_GATE = (0x8C465, bytes.fromhex("0f8417050000"))
# b780 pres2: the paused backdrop 0x64FE0 (the in-game menu backdrop 0x6BEF0 calls it while the pause counter [0xA83A14] is
# above zero and [0xA83F14] is 1) ends with one call to the retail play-call panel draw 0x8CA00. The owner's stub makes that call
# (the 0x8CA18 jump above still turns the panel off) and then draws the 2026 bar through the engine (sprite_pause_draw).
PAUSE_HOOK_NAME = "sprite_pause_hook"
PAUSE_HOOK_R17 = (0x65092, bytes.fromhex("e869790200"))   # call 0x8CA00
# At this tail jump the retail dispatcher still has the actual manager (ECX) and its current stack
# index (EAX). The background is shared by the root pause menu, Options, Game Plan and the quit submenu.
PAUSE_HOOK = (0x6C096, bytes.fromhex("e935ffffff"))       # jmp 0x6BFD0
ROOT_PAUSE_MENU = 0x4E9078
# b780 pres2: earlier revisions that sat in a 5,920-byte allocation (15: b780 p2, 16: b780 gc1) read "previous": this
# release's body is larger, so an install of either cannot be updated in place. Their engines are frozen in
# nfl2k5_scorebug_sprite_code_r15 and _r16. Revision 15 also had the Gamecast panel jump (0x8C465) in place.
EARLIER_CODE_SIZE, EARLIER_REVISIONS = 5920, (18, 17, 16, 15)
# b81-seamen: revision 19 names the classic Seamen's own panel (identity 230 -> "sbSEh0") in the engine's logo(); its body
# grows 1 byte (logo() rewritten compactly) inside the same 6,336-byte allocation: 6,327 used, 9 spare (revision 18:
# 6,326). Revisions 18 and 17 sit in that allocation with the
# frozen revision 18 engine (nfl2k5_scorebug_sprite_code_r18) and read "previous", as 16 and 15 do.
FULL_SIZE_REVISIONS = (None, 18, 17)
GAMECAST_PANEL_OFF_R15 = (0x8C465, GAMECAST_PANEL_GATE[1], bytes.fromhex("e91805000090"), "sb play-call bar off (0x8C450)")


def playcall():
    """True unless the build asks for retail play calling (NFL2K5_SCOREBUG_PLAYCALL=retail)."""
    import os
    return os.environ.get("NFL2K5_SCOREBUG_PLAYCALL", "sprite") != "retail"


def hooks(earlier=None):
    """Setup/update plus sprite play-call visibility and layout initialization (and the pause-screen bar, b780 pres2;
    ``earlier`` names an earlier revision, which had no such hook)."""
    rows = dict(HOOKS)
    if playcall():
        rows[PLAYCALL_HOOK[0]] = PLAYCALL_HOOK[1:]
        rows[playcall_layout.HOOK_NAME] = playcall_layout.HOOK
        rows[playcall_layout.STRIP_HOOK_NAME] = playcall_layout.STRIP_HOOK  # b780 p2: the page strip fits long menus
        rows[playcall_layout.STRIP_ENTRY_HOOK_NAME] = playcall_layout.STRIP_ENTRY_HOOK
        if earlier in FULL_SIZE_REVISIONS:
            rows[PAUSE_HOOK_NAME] = PAUSE_HOOK_R17 if earlier == 17 else PAUSE_HOOK
    return rows
REVISION = 19  # b81-seamen: the Seamen's own panel. 18: the root Paused screen draws the bar; every child screen has its own unobstructed title.
# State (128 bytes): scene, populated, two wing materials, the plate material,
# two wing textures, two scores, two flash timers, down, possession, ball/line,
# phase, red cell, wing colours and plate colours. All state stays in the owned RW page.
# The sprite engine's State (tools/scorebug_sprite/runtime.c) uses 124 of the 128 bytes (b780 pres2: the pause shift word at 120;
# 124 is the play-call strip flag):
# ten words of scene/logo/colour state, the kick-phase capture (40, 44), the two
# cached UTF-16 records at 48 (home) and 72 (away), 12 units each, and (sb) the last
# down (96), the interim and TIMEOUT-tab timers (100, 108; float bits), the packed
# timeouts left (104), the tab side (112) and the red play-clock flag (116). The legacy map
# above only applies to the historical resource probes, which never run with it.
SCENE, POPULATED, MATERIALS, PLATE, TEXTURES = 0, 4, 8, 16, 20
SCORES, FLASH, DOWN, POSSESSION, BALL, LINE, PHASE = 32, 40, 48, 52, 56, 60, 64
HOME_CONTEXT, AWAY_CONTEXT = 0xB30864, 0xB30A58
SCORE_POINTERS = (0xE5FC28, 0xE5FC68)
TEAM_OBJECTS = (0xE5FC20, 0xE5FC60)  # home, away team objects; 0xE60280 holds the one with possession
SCORE_COLORS = (0xA95958, 0xA95990)
CITY_CALLBACKS = (0xA95884, 0xA958AC)  # home, away text records: retail binds 0xA95884 to 0xFC010 (getter 0x61C50 = context 0xB30864, whose +0x108 is the HOME abbreviation) and 0xA958AC to 0xFC030 (0x61C60 = 0xB30A58, away); same order as SCORE_POINTERS
PLATE_MATERIAL_NAME = 0xE6C5D4
CLOCK_FONT_NAME_VA = 0xE6B490   # UTF-16 "FirstPersonComic", the retail tenth boot font name: the clock font
QUARTER_FONT_NAME_VA = 0xE6C79A  # UTF-16 "core_bug" inside the retail "score_bug" literal: the quarter label's smaller font
CLOCK_FONT_RECORDS = (0xA95918, 0xA95940, 0xA95A80, 0xA95968, 0xA959A0, 0xA958A0, 0xA958C8, 0xA95A10)  # game clocks, play clock, scores, ticks, down text; resolved descriptors
QUARTER_FONT_RECORDS = (0xA958F0,)                   # the quarter record's resolved descriptor (+0x1C); the +4/+8 slot indices stay retail for the native init
FONT_TAG = 0x544E4F46           # 'FONT' as the lookup tag word (TXTR is 0x52545854)        # UTF-16 "dscore_buga"
WHITE, ACCENT = 0xFFFFFFFF, 0xFFFFD166
ESPN_RED, CAPSULE_INK = 0xFFD70033, 0xFF000000
PLAY_CLOCK_CELL = 0xFFD70033
SCORE_CALLBACKS = (0xA9594C, 0xA95984)
SCORE_DIGIT_BASE = 0x80
SCORE_COMPACT_BASE = 0x90
CLOCK_CELL_MATERIAL = 68
CLOCK_CELL_NAME = 0xE6C6E8  # UTF-16 score_buga, formerly the spare mark
PLAY_CLOCK_NORMAL = WHITE
RED, DARK = ESPN_RED, CAPSULE_INK  # names kept for the existing suites
# Beta 61..69 state names, kept only so the pinned historical emitter still evaluates in this namespace.
FONT_SCORE, FONT_COMPACT = 84, 88
SCORE_FONTS = (0xA95968, 0xA959A0)
HUD_COLLECTION_NAME = 0xE614B8  # UTF-16 GAMEDATA, used by the retail loader.
# The loader at 6310E opens gamedata.iff into B33D5C with ordinary context
# fields. Pin its call, both names and the named-context lookup dependency.
LOOKUP_GUARDS = (
    (0x6310E, 30, "92cf59f757d1dd7ae9d4881e2111c386dc28224035aafa39a1daa7fa0ffd8483"),
    (HUD_COLLECTION_NAME, 18, "64bf5caa58cd2d97b65e1fd6ebe6ea773d2613e0b83a109a24db9e6f94d91660"),
    (0xE614CC, 26, "9b1d922215249ee1a24d32042b258442536b1312d420248e595b44414ce698da"),
    (0x42F50, 44, "9193d3ee49c7eabfc4646ffbae6c3e12a76e43a051e890a4f8971b2dba4fc81b"),
    (0x43F50, 606, "9bf8b19d176dc9169c8d7b13af5887ce474ed202990d91f77b5601baccd21b71"),
)
# Static text-record fields this owner overrides on top of the static v3 layer
# (font slot, alignment and colours of the repurposed team-name records, the
# capsule text colours, the plate text). Recognized by nfl2k5_scorebug_ingame.
STATIC_OVERRIDES = {
    0xA95888: 7, 0xA958B0: 7,            # native fallback slot; setup binds the private tick font
    0xA9588C: 3, 0xA958B4: 3,            # centred under the scores
    0xA95894: 0xFFF6F6F6, 0xA958BC: 0xFFF6F6F6,    # bright white timeout ticks
    0xA95898: 0xFFF6F6F6, 0xA958C0: 0xFFF6F6F6,    # no possession yellow on the dashes
    0xA958E4: 0xFF1E1E1E, 0xA958E8: 0xFF1E1E1E,   # quarter
    0xA9590C: CAPSULE_INK, 0xA95910: CAPSULE_INK,   # game clock
    0xA95934: CAPSULE_INK, 0xA95938: CAPSULE_INK,   # game clock (second record)
    0xA95A48: CAPSULE_INK,                          # play clock (rewritten per frame)
    0xA95904: 3, 0xA9592C: 3,                       # game clock centred in its capsule cell (retail: right-aligned)
}
LITERALS = {0xE6C404: ("Goal", "GOAL"),          # the down plate reads "1st & GOAL" like the broadcast
            0xE6C464: ("FLAG", "\0\0\0\0")}  # the sprite FLAG plate carries its own dark label; the retail white text is blanked


def _u(value):
    return struct.pack("<I", value).hex()


def _save(a):
    # EBP anchors the saved GPR frame. FXSAVE covers x87/MMX/SSE/MXCSR.
    a.b("9c 60 8bec 81ec20020000 83e4f0 0fae0424 dbe3 fc")


def _restore(a):
    a.b("0fae0c24 8be5 61 9d")


def _legacy_code_for(code_va, data_va):
    a = _Asm(code_va)
    def b(s): a.b(s)
    def absop(op, va): b(op + _u(va))
    def store(va, value): b("c705" + _u(va) + _u(value))
    def jump(op, label): a.j32(op, label)
    def call(label): a.j32("e8", label)
    a.label("setup")
    a.call(0xFC1A0)  # displaced native call, exactly once, original ABI
    _save(a)
    b("31c0 bf" + _u(data_va) + " 6a" + f"{DATA_SIZE // 4:02x}" + " 59 f3ab")
    absop("a1", 0xA95528); absop("a3", data_va + SCENE)
    b("85c0"); jump("0f84", "setup_done")
    # Shared binder keeps v3 within the existing legacy RX reservation.
    for side, context, name in ((0, HOME_CONTEXT, 0xE6C638), (1, AWAY_CONTEXT, 0xE6C734)):
        b("be" + _u(context) + " bf" + _u(data_va + TEXTURES + side * 4))
        b("ba" + _u(ord("h")) + " b8" + _u(name))
        call("setup_side")
    # The down plate material takes the possessing team's colour every frame.
    absop("8b35", 0xA95528); b("68" + _u(PLATE_MATERIAL_NAME)); a.call(0xFBC70)
    absop("a3", data_va + PLATE)
    absop("8b35", 0xA95528); b("68" + _u(CLOCK_CELL_NAME)); a.call(0xFBC70)
    absop("a3", data_va + CLOCK_CELL_MATERIAL)
    absop("a3", 0xA95A7C)  # native play-clock visibility now owns the red cell
    absop("8b35",0xA95528);b("68"+_u(0xe6c604));a.call(0xfbc70)
    b("85c0");a.j8("74","static_body_done");b("836008fe")
    a.label("static_body_done")
    # The ESPN clock font: after the native init resolved every record's slot index into a
    # descriptor, look the appended FONT up in the HUD collection and overwrite the quarter,
    # game clock and play clock descriptors (the beta 69 owner bound its fonts the same way; a
    # missing font leaves the retail descriptors alone).
    for label, name_va, records in (("clock", CLOCK_FONT_NAME_VA, CLOCK_FONT_RECORDS), ("quarter", QUARTER_FONT_NAME_VA, QUARTER_FONT_RECORDS)):
        b("68" + _u(name_va) + " ba" + _u(FONT_TAG) + " b9" + _u(HUD_COLLECTION_NAME))
        a.call(0x449E0)
        b("85c0"); jump("0f84", f"{label}_font_done")
        for va in records:
            absop("a3", va)
        if label == "clock":
            for side in (0, 1):
                a.label(f"score_callback{side}"); store(SCORE_CALLBACKS[side], 0)
            # Private-codepoint callbacks require a successful slot-9 lookup.
            a.label("play_callback"); store(0xA95A3C, 0)
            for side,va in enumerate((0xA958FC,0xA95924)):
                a.label(f"clock_callback{side}");store(va,0)
        a.label(f"{label}_font_done")
    # Hang time retains its native text and visibility, on the spare event slab
    # instead of the home-wing material that v2 had to disable.
    absop("8b35", 0xA95528); b("68" + _u(0xE6C74C)); a.call(0xFBC70)
    absop("a3", 0xA95AEC)
    # The retail team-name callbacks become the timeout marks (dashes).
    for side in (0, 1):
        a.label(f"dash_callback{side}"); store(CITY_CALLBACKS[side], 0)
    a.label("setup_done"); _restore(a); b("c3")

    # A real stdcall call site: forward its float argument, native RET 4 consumes
    # the copy; our RET 4 consumes the original. Save AFTER native side effects.
    a.label("update")
    b("ff742404"); a.call(0xFC9C0)
    _save(a)
    absop("a1", 0xA95528); b("85c0"); jump("0f84", "update_done")
    absop("3b05", data_va + SCENE); jump("0f85", "update_done")
    absop("833d", 0xA95520); b("00"); jump("0f84", "update_done")
    # Positive, finite dt <= 1 second only. Integer compare also rejects NaNs.
    b("8b4528 3d0000803f"); jump("0f86", "dt_ok")
    b("31c0")
    a.label("dt_ok")
    # Frame dt scratch belongs in the private aligned stack, not the saved frame.
    b("89842410020000")
    for side, score_ptr in enumerate(SCORE_POINTERS):
        absop("a1", score_ptr)
        b("bf" + _u(data_va + side*4) + " be" + _u(SCORE_COLORS[side]))
        call("update_side")
    # The native formatter reads down and both line/ball Z positions from this
    # same state; compare all bits plus possession and phase once per update.
    absop("a1", 0xE602EC); b("85c0"); jump("0f84", "plate")
    b("31d2")
    for off, state in ((4, DOWN), (0x18, BALL), (0x28, LINE)):
        b("8b48" + f"{off:02x}")
        absop("3b0d", data_va + state); b("0f95c3 08da")
        absop("890d", data_va + state)
    for ptr, state in ((0xE60280, POSSESSION), (0xE602B4, PHASE)):
        absop("8b0d", ptr); absop("3b0d", data_va + state); b("0f95c3 08da")
        absop("890d", data_va + state)
    b("84d2"); jump("0f84", "plate")
    absop("833d", data_va + POPULATED); b("00"); jump("0f84", "plate")
    absop("833d", 0xA95A00); b("00"); jump("0f84", "plate")
    # Native ramp already ran, and visibility was just written by FC9C0. Reset
    # to 1/30 open (visible, 0.2 HUD units); next updates finish the 0.2 s ramp.
    store(0xA95A04, 0x3F800000)
    # Down plate: the possessing team's colour. The possession word names one of the
    # two team objects; the colour comes from that side's context (the same validated
    # asset-code path load_side uses), so an unexpected word tints nothing.
    a.label("plate")
    absop("8b0d", data_va + PLATE); b("85c9"); jump("0f84", "clock")
    absop("a1", 0xE60280); b("85c0"); jump("0f84", "clock")
    b("be" + _u(data_va+80))
    b("3d" + _u(TEAM_OBJECTS[0])); jump("0f84", "plate_side")
    absop("3b05", SCORE_POINTERS[0]); jump("0f84", "plate_side")
    b("be" + _u(data_va+84))
    b("3d" + _u(TEAM_OBJECTS[1])); jump("0f84", "plate_side")
    absop("3b05", SCORE_POINTERS[1]); jump("0f85", "clock")
    a.label("plate_side")
    b("8b06 894118")  # plate colour cached from this side's resolved logo descriptor
    a.label("clock")
    store(0xA95A48, PLAY_CLOCK_NORMAL)
    absop("8b0d",data_va+CLOCK_CELL_MATERIAL)
    b("85c9"); jump("0f84","populated")
    b("c74118"+_u(PLAY_CLOCK_CELL))
    absop("a1", 0xE60294); b("85c0"); jump("0f84", "populated")
    b("f6401806"); jump("0f85", "populated")
    absop("833d", 0xA95A70); b("00"); jump("0f84", "populated")
    b("8b4010 3d0000a040"); jump("0f83", "populated")
    # unsigned < 5.0 accepts +0 and positive finite seconds; -0 is harmless.
    # A red pulse lives on the cell, preserving the white digit's contrast.
    b("c74118"+_u(0xfff00c3e)+" a900002000"); jump("0f85","populated")
    b("c74118"+_u(ESPN_RED))
    a.label("populated"); store(data_va + POPULATED, 1)
    a.label("update_done"); _restore(a); b("c20400")

    a.label("update_side")
    b("85c0"); a.j8("74", "side_done")
    b("8b4f08 85c9"); a.j8("74", "no_material")
    b("8b5714 895130 85d2"); a.j8("74", "hide")
    b("836108fe"); a.j8("eb", "no_material")
    a.label("hide"); b("83490801")
    a.label("no_material"); b("8b10")
    absop("833d",data_va+POPULATED); b("00"); a.j8("74", "seed")
    b("3b5720"); a.j8("74", "seed")
    b("c74728"+_u(0x3E3851EC))  # 0.18 seconds
    a.label("seed"); b("895720 c706"+_u(0xffe1e1e1))
    b("8b4728 85c0"); a.j8("7e", "side_done")
    b("c706"+_u(ACCENT)+" d94728 d8a42414020000 d95f28")
    a.label("side_done"); b("c3")

    a.label("setup_side")
    b("56 52 50")
    absop("8b35", 0xA95528); a.call(0xFBC70)
    b("5a 5e 8947f4")
    call("load_side")
    b("8b4ff4 85c9"); a.j8("74", "setup_side_end")
    b("8b07 894130 85c0"); a.j8("74", "setup_hide")
    b("836108fe"); a.j8("eb", "setup_mask")
    a.label("setup_hide"); b("83490801")
    a.label("setup_mask")
    # Both former frame materials now carry the independent wing masks.
    b("b8"+_u(0xe6c700)+" 81ff"+_u(data_va+TEXTURES))
    a.j8("74","mask_name"); b("b8"+_u(0xe6c71c))
    a.label("mask_name"); b("50")
    absop("8b35",0xa95528);a.call(0xfbc70)
    b("85c0");a.j8("74","setup_side_end")
    b("8b5734 895018 836008fe")
    a.label("setup_side_end"); b("c3")

    # Preserve the native score formatter (including its score-state rules), then
    # translate its UTF-16 digits into the private large-digit cells, U+0080 through U+0089.
    for side, callback in ((0, 0xFC050), (1, 0xFC070)):
        a.label(f"score_text{side}"); b("b8" + _u(callback))
        if side == 0: a.j8("eb", "score_common")
    a.label("score_common"); b("51 ffd0 59")
    b("ba50000000 6683790200"); a.j8("74", "score_loop")
    b("b260")  # two or more digits use the narrow, equal-height metrics
    a.label("score_loop"); b("66833900"); a.j8("74", "score_end")
    b("660111 4141"); a.j8("eb", "score_loop")
    a.label("score_end"); b("c3")

    # One HUD-scoped TXTR lookup for this side at setup. The UTF-16 name is built
    # on the stack. Validate two numeric asset-code chars and reject created-team kinds.
    a.label("load_side")
    b("c74734"+_u(0xff4a4e58)+" c7473c"+_u(0xff3a3f48))
    b("83ec10 c7042473006200 c74424042d002d00 6689542408 c744240a30000000")
    b("83be2801000002"); jump("0f84", "neutral")
    b("83be2801000004"); jump("0f84", "neutral")
    b("8b860c010000 85c0"); jump("0f84", "neutral")
    b("6683780400"); jump("0f85", "neutral")
    b("0fb708 83e930 83f903"); jump("0f87", "neutral")
    b("0fb75002 83ea30 83fa09"); jump("0f87", "neutral")
    b("6bc90a 03ca 83f91e"); jump("0f86", "identity_ok")
    b("83f925"); jump("0f85", "neutral")
    a.label("identity_ok"); b("8b00 89442404")
    a.label("neutral")
    b("8d0424 50 ba54585452 b9" + _u(HUD_COLLECTION_NAME))
    a.call(0x449E0)
    # Retry neutral for a missing team texture, retaining orientation.
    b("85c0"); jump("0f85", "texture_found")
    b("817c24042d002d00"); jump("0f84", "texture_found")
    b("c74424042d002d00 8d0424 50 ba54585452 b9" + _u(HUD_COLLECTION_NAME))
    a.call(0x449E0)
    a.label("texture_found"); b("8907 85c0");a.j8("74","color_done")
    b("8b50fc 895734 8b50f8 89573c")
    a.label("color_done");b("83c410 c3")
    a.label("play_text")
    b("51"); a.call(0xFBE30); b("59 66833930")
    a.j8("75", "play_text_done")
    b("8b4102 8901")  # leading 0 in 04 becomes a single 4, including its NUL
    a.label("play_text_done"); b("ba90000000");a.j8("eb","clock_digit_loop")
    for side,callback in enumerate((0xFC100,0xFC150)):
        a.label(f"clock_text{side}");b("b8"+_u(callback))
        if side==0:a.j8("eb","clock_common")
    a.label("clock_common");b("51 ffd0 59 ba80000000")
    a.label("clock_digit_loop");b("66833900");a.j8("74","clock_digit_end")
    b("0fb701 83e830 83f809");a.j8("77","clock_digit_next")
    b("660111")
    a.label("clock_digit_next");b("4141");a.j8("eb","clock_digit_loop")
    a.label("clock_digit_end");b("c3")

    # Timeout marks: the team-name callbacks receive ECX = the caller's UTF-16
    # buffer. Write "~ ~ ~" trimmed to the remaining timeouts (0..3), then NUL.
    # One shared writer; each side's callback entry loads its score object (EAX) and joins it.
    a.label("dash_text0"); absop("a1", SCORE_POINTERS[0]); a.j8("eb", "dash_common")
    a.label("dash_text1"); absop("a1", SCORE_POINTERS[1])
    a.label("dash_common")
    b("31d2 85c0"); a.j8("74", "dash_write")
    b("8b5004 83fa03"); a.j8("76", "dash_write")
    b("31d2")
    a.label("dash_write")
    b("85d2"); a.j8("74", "dash_end")
    a.label("dash_loop")
    b("66c7017e00 83c102 4a"); a.j8("74", "dash_end")
    b("66c7012000 83c102"); a.j8("eb", "dash_loop")
    a.label("dash_end"); b("66c7010000 c3")
    # Shorten only local branches whose whole displacement already fits.
    # Every target and external call is reassembled after each shrinking pass.
    while True:
        a.assemble()
        changed, offset = False, 0
        for index, item in enumerate(a.items):
            size = a._size(item)
            if isinstance(item, tuple) and item[0] == "j32":
                opcode, label = item[1:]
                delta = a.labels[label] - offset - size
                short = (b"\xeb" if opcode == b"\xe9" else
                         bytes((opcode[1] - 0x10,)) if len(opcode) == 2 and opcode[0] == 0x0f else None)
                if short is not None and -128 <= delta <= 127:
                    a.items[index] = ("j8", short, label)
                    changed = True
            offset += size
        if not changed: break
    content = bytearray(a.assemble())
    for side in (0, 1):
        struct.pack_into("<I", content, a.labels[f"dash_callback{side}"] + 6, code_va + a.labels[f"dash_text{side}"])
    for side in (0, 1):
        struct.pack_into("<I", content, a.labels[f"score_callback{side}"] + 6, code_va + a.labels[f"score_text{side}"])
    struct.pack_into("<I", content, a.labels["play_callback"] + 6, code_va + a.labels["play_text"])
    for side in (0,1):
        struct.pack_into("<I",content,a.labels[f"clock_callback{side}"]+6,code_va+a.labels[f"clock_text{side}"])
    if len(content) > 1408:
        raise ValueError(f"scorebug code exceeds its named allocation: {len(content)}")
    return bytes(content).ljust(1408, b"\xcc"), {k: code_va + v for k, v in a.labels.items()}


def _pause_code_for(start, data_va, draw_va, earlier=None):
    """Keep the retail background and overlay the root pause score. Revision 17 hooked the shared panel draw."""
    a = _Asm(start)
    if earlier == 17:
        a.call(0x8CA00)
    else:
        # The native target's first instruction is SUB ESP, 0x10, which sets the condition flags.
        a.b("813cc1" + _u(ROOT_PAUSE_MENU))          # cmp dword [ecx+eax*8], Paused
        a.j8("74", "root_pause")
        a.jmp_abs(0x6BFD0)                          # other menus: native background and return
        a.label("root_pause")
        a.call(0x6BFD0)                             # native background first, before the menu title and rows
    _save(a)
    a.b('68' + _u(data_va))
    a.call(draw_va)
    a.b('83c404' if earlier == 17 else '59')         # discard State*; _restore restores ECX
    _restore(a)
    a.b('c3')
    return a.assemble()


def code_for(code_va, data_va, earlier=None):
    """Sprite dispatch plus the sealed historical resource fallback.

    Only a scene carrying the compiler's SPR5 marker selects the quad engine.
    The old resource probes keep their original callback ABI and font behavior.
    Production builds append the sprite scene and no FONT resources.
    ``earlier`` (16 or 15) rebuilds an earlier revision's body from its frozen engine (b780 pres2, recognition only).
    """
    if earlier == 16:
        from . import nfl2k5_scorebug_sprite_code_r16 as engine
    elif earlier == 15:
        from . import nfl2k5_scorebug_sprite_code_r15 as engine
    elif earlier in (18, 17):
        from . import nfl2k5_scorebug_sprite_code_r18 as engine     # b81-seamen: before the Seamen's own panel
    else:
        space._require(earlier is None, "unknown scorebug revision")
        from . import nfl2k5_scorebug_sprite_code as engine
    legacy, labels = _legacy_code_for(code_va, data_va)
    engine_va = code_va + len(legacy)
    content = bytearray(engine.CODE)
    for offset, kind, name, value in engine.RELOCATIONS:
        if name != 'code':
            raise ValueError('foreign sprite engine relocation')
        addend = struct.unpack_from('<I', content, offset)[0]
        value = addend + value + (engine_va if kind == 1 else -offset)
        struct.pack_into('<I', content, offset, value & 0xffffffff)
    start = engine_va + len(content)
    a = _Asm(start)
    for name, native in (('setup', 0xfc1a0), ('update', 0xfc9c0)):
        a.label(name)
        a.b('9c 50 a1' + _u(0xa95528) + ' 85c0')
        a.j8('74', name+'_legacy')
        a.b('81b860ffffff' + _u(0x35525053))
        a.j8('75', name+'_legacy')
        a.b('58 9d')
        if name == 'update': a.b('ff742404')
        a.call(native)
        if name == 'update':
            # Only the SPR5 dispatch reaches here. The existing widescreen
            # pixel-HUD stamp preserves the projection/glyph scale but keeps
            # the full clip and cull bounds. Refresh after native update so
            # camera rebuilds cannot leave the watermark clipped at x=630.
            # Retail 4:3 does not consume this spare camera pad.
            from . import nfl2k5_widescreen as wide
            a.b('c705'+_u(0xa95530+wide.STAMP_OFFSET)+_u(wide.STAMP_PIXELS))
        _save(a)
        # sb: the update also passes FC9C0's frame time ([EBP+0x28] after _save) to the engine's timers.
        if name == 'update': a.b('ff7528')
        a.b('68'+_u(data_va))
        a.call(engine_va + engine.LABELS['sprite_'+name])
        a.b('83c408' if name == 'update' else '83c404')
        _restore(a)
        a.b('c3' if name=='setup' else 'c20400')
        a.label(name+'_legacy'); a.b('58 9d')
        a.b('e9'+struct.pack('<i', labels[name]-(start+sum(a._size(i) for i in a.items))-5).hex())
    dispatch=a.assemble()
    result=legacy+bytes(content)+dispatch
    if playcall():
        labels[playcall_layout.HOOK_NAME] = code_va + len(result)
        result += playcall_layout.code_for(code_va + len(result))
        labels[playcall_layout.STRIP_ENTRY_HOOK_NAME] = code_va + len(result)
        result += playcall_layout.strip_entry_code_for(code_va + len(result), data_va)
        labels[playcall_layout.STRIP_HOOK_NAME] = code_va + len(result)
        result += playcall_layout.strip_code_for(code_va + len(result), data_va)
        if earlier in FULL_SIZE_REVISIONS:
            labels[PAUSE_HOOK_NAME] = code_va + len(result)
            result += _pause_code_for(code_va + len(result), data_va, engine_va + engine.LABELS['sprite_pause_draw'], earlier)
    size = CODE_SIZE if earlier in FULL_SIZE_REVISIONS else EARLIER_CODE_SIZE
    if len(result)>size:
        raise ValueError('sprite owner exceeds its named RX allocation: '+str(len(result)))
    labels.update({name:start+offset for name,offset in a.labels.items()})
    labels.update({name:engine_va+offset for name,offset in engine.LABELS.items()})
    return result.ljust(size,b'\xcc'),labels


def sites(payload, earlier=None):
    owned = {a["kind"]: a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER}
    space._require(set(owned) == {"code", "data"}, "missing scorebug allocations; reserve the owner union first")
    for kind, size, align in (("code", CODE_SIZE if earlier in FULL_SIZE_REVISIONS else EARLIER_CODE_SIZE, 16), ("data", DATA_SIZE, 16)):
        space._require((owned[kind]["size"], owned[kind]["align"]) == (size, align), "foreign scorebug allocation")
    return owned["code"], owned["data"]


def hook_bytes(name, labels, earlier=None):
    va, original = hooks(earlier)[name]
    opcode = b"\xe9" if name == PAUSE_HOOK_NAME and earlier in (None, 18) else b"\xe8"
    return opcode + struct.pack("<i", labels[name] - va - 5)


def tail_bytes(labels):
    """I17b: the 0xACAC3 tail jmp, retargeted at the sprite play-call hide in this install."""
    va, _original, label, _description = PLAYCALL_TAIL
    return b"\xe9" + struct.pack("<i", labels[label] - va - 5)


def override_edits(earlier=None):
    """(va, static bytes, owner bytes, label) for the text-record overrides and literals."""
    from . import nfl2k5_scorebug_exact as exact
    static = {va: new for va, _old, new, _ in exact.xbe_specs(scene.xbe_specs(baseline_v8=True))}
    rows = [(va, static.get(va), struct.pack("<I", value), "mnf text record") for va, value in STATIC_OVERRIDES.items()]
    for va, (old, new) in LITERALS.items():
        rows.append((va, (old + "\0").encode("utf-16le"), (new + "\0").encode("utf-16le"), "mnf literal"))
    if playcall():
        rows.extend(PLAYCALL_EDITS)
        if earlier == 15:
            rows.append(GAMECAST_PANEL_OFF_R15)   # revision 15 still turned the Gamecast panel off
        rows.extend(playcall_layout.edits())
    return rows


class _Earlier:
    """An earlier revision of this owner shaped like the module nfl2k5_scorebug_ingame reads an installed owner through
    (recognition only, b780 pres2): its sites, body, setup/update hooks and static overrides."""
    HOOKS = HOOKS

    def __init__(self, revision):
        self.revision = revision

    def sites(self, payload):
        return sites(payload, self.revision)

    def code_for(self, code_va, data_va):
        return code_for(code_va, data_va, self.revision)

    def hook_bytes(self, name, labels):
        return hook_bytes(name, labels, self.revision)

    def override_edits(self):
        return override_edits(self.revision)


def earlier_revision(revision):
    """The module-shaped recognizer of revision 18, 17, 16 or 15 (see EARLIER_REVISIONS)."""
    space._require(revision in EARLIER_REVISIONS, "unknown scorebug revision")
    return _Earlier(revision)


def _abi_valid(payload):
    from .nfl2k5_scorebug_resources import RUNTIME_ABI_GUARDS
    for va, callback in zip(CITY_CALLBACKS, (0xfc010, 0xfc030)):
        off = scene.layout.sbpos.va_to_off(payload, va)
        if payload[off:off+4] != struct.pack('<I', callback):
            return False
    normal = [(va, old) for va, old, _, _ in scene.xbe_specs()]
    normal += list(HOOKS.values())
    for va, size, sha in (*RUNTIME_ABI_GUARDS, *LOOKUP_GUARDS):
        off = scene.layout.sbpos.va_to_off(payload, va)
        body = bytearray(payload[off:off + size])
        for address, old in normal:
            if va <= address and address + len(old) <= va + size:
                body[address-va:address-va+len(old)] = old
        if scene.digest(body) != sha:
            return False
    return True


# b780 n6: beta-79 / SOFTDRINK 2K28 v0.8 carries the 5,376-byte revision (no ball spot, no page strip fit). Its exact
# install, as e8c1de3a8's recognizer reads it (frozen in nfl2k5_scorebug_runtime_b779 with its play-call layout and sprite
# engine), reads "previous"; this release's code does not fit that allocation, so apply() refuses to update it in place.
PREVIOUS_REVISION = "beta-79"
# b780 pres2: the same holds for the beta-80 test builds before the pause screen (revisions 15 and 16, 5,920 bytes).
PREVIOUS_REFUSAL = ("The scorebug effects on this disc are from beta 79, beta 80 or an earlier beta 81 build. "
                    "The native menu hook cannot be updated in place. Rebuild from your retail game.")


def status(payload):
    state = _status(payload)
    if state != "foreign":
        return state
    for revision in EARLIER_REVISIONS:   # b780 pres2: exact revision 16 / 15 installs
        if _status(payload, revision) == "applied":
            return "previous"
    try:
        from . import nfl2k5_scorebug_runtime_b779 as previous
        return "previous" if previous.status(payload) == "applied" else "foreign"
    except (ValueError, KeyError, IndexError, struct.error, SystemExit, ImportError):
        return "foreign"


def _status(payload, earlier=None):
    """The exact state of this release's install, or (``earlier`` 16 or 15) of that earlier revision's: it differs by the
    body (its own engine, its own size), the pause hook and, for 15, the Gamecast panel jump."""
    try:
        ss = space.status(payload)
        if ss == "foreign" or scene.xbe_status(payload) == "foreign" or not _abi_valid(payload):
            return "foreign"
        size = CODE_SIZE if earlier in FULL_SIZE_REVISIONS else EARLIER_CODE_SIZE
        expected = {name: original for name, (_, original) in hooks(earlier).items()}
        code_state = "retail"
        if ss == "applied" and any(a["owner"] == OWNER for a in space.layout(payload)["allocations"]):
            code, data = sites(payload, earlier)
            content, labels = code_for(code["va"], data["va"], earlier)
            have = payload[code["raw"]:code["raw"] + size]
            if have == content:
                code_state = "applied"
                expected = {n: hook_bytes(n, labels, earlier) for n in hooks(earlier)}
            elif have != b"\xcc" * size:
                return "foreign"
        for name, (va, original) in hooks(earlier).items():
            off = scene.layout.sbpos.va_to_off(payload, va)
            if payload[off:off + len(original)] != expected[name]:
                return "foreign"
        for va, original in (PAUSE_HOOK_R17, PAUSE_HOOK):
            if (va, original) != hooks(earlier).get(PAUSE_HOOK_NAME):
                off = scene.layout.sbpos.va_to_off(payload, va)
                if payload[off:off + len(original)] != original:
                    return "foreign"
        if not playcall_layout.valid(payload, applied=code_state == "applied" and playcall()):
            return "foreign"
        if not playcall():
            for va, old in (playcall_layout.HOOK, playcall_layout.STRIP_HOOK, playcall_layout.STRIP_ENTRY_HOOK):
                off = scene.layout.sbpos.va_to_off(payload, va)
                if payload[off:off + len(old)] != old:
                    return "foreign"
        if code_state == "applied" and scene.xbe_status(payload, scorebug_folder=None) != "applied":
            return "foreign"
        if code_state == "applied":
            for va, _old, new, _ in override_edits(earlier):
                off = scene.layout.sbpos.va_to_off(payload, va)
                if payload[off:off + len(new)] != new:
                    return "foreign"
            if earlier is None:
                # b81 I17b: this release retargets the 0xACAC3 hide; a retail-play-calling build leaves it retail.
                va, original, _label, _description = PLAYCALL_TAIL
                wanted = tail_bytes(labels) if playcall() else original
                off = scene.layout.sbpos.va_to_off(payload, va)
                if payload[off:off + 5] != wanted:
                    return "foreign"
                # b81 I16: this release rounds the down/distance endpoints like the penalty graphic.
                for va, _old, new, _label in DISTANCE_ROUND_SITES:
                    off = scene.layout.sbpos.va_to_off(payload, va)
                    if payload[off:off + len(new)] != new:
                        return "foreign"
            if not playcall():
                # A retail-play-calling build keeps both B1 sites retail; a B1 build reads as foreign here.
                for va, old in [PLAYCALL_HOOK[1:]] + [(va, old) for va, old, _new, _ in PLAYCALL_EDITS]:
                    off = scene.layout.sbpos.va_to_off(payload, va)
                    if payload[off:off + len(old)] != old:
                        return "foreign"
            # b780 gc1: every build leaves the franchise Gamecast's score panel draw retail (revision 15 turned it off).
            va, old = GAMECAST_PANEL_GATE
            if earlier == 15 and playcall():
                old = GAMECAST_PANEL_OFF_R15[2]
            off = scene.layout.sbpos.va_to_off(payload, va)
            if payload[off:off + len(old)] != old:
                return "foreign"
        return code_state
    except (ValueError, KeyError, IndexError, struct.error, SystemExit):
        return "foreign"


def apply(payload):
    before = status(payload)
    space._require(before != "foreign", "foreign/mixed scorebug runtime; rebuild from supported base")
    space._require(before != "previous", PREVIOUS_REFUSAL)   # b780 n6
    if before == "applied":
        return payload, {"status": "already_applied", "changed_bytes": 0,
                         "experimental": True, "runtime_witnessed": False}
    prepared, sr = scene.apply_xbe(payload)
    if space.status(prepared) == "retail":
        prepared, ar = space.apply(prepared, REQUESTS)
    else:
        ar = {}
    code, data = sites(prepared)
    content, labels = code_for(code["va"], data["va"])
    installed, ir = space.install_code(prepared, OWNER, content)
    buf = bytearray(installed)
    edits = []
    for name, (va, original) in hooks().items():
        off = scene.layout.sbpos.va_to_off(installed, va)
        after = hook_bytes(name, labels)
        buf[off:off + 5] = after
        edits.append(dict(label=name, va=hex(va), size=5, before=original.hex(), after=after.hex()))
    if playcall():
        va, original, _label, description = PLAYCALL_TAIL
        off = scene.layout.sbpos.va_to_off(installed, va)
        after = tail_bytes(labels)
        buf[off:off + 5] = after
        edits.append(dict(label=description, va=hex(va), size=5, before=original.hex(), after=after.hex()))
    # Build-time descriptor defaults on top of the static layer: the repurposed
    # team-name records, the capsule text colours and the GOAL literal.
    for va, _old, new, label in override_edits():
        off = scene.layout.sbpos.va_to_off(installed, va)
        edits.append(dict(label=label, va=hex(va), size=len(new), before=bytes(buf[off:off+len(new)]).hex(), after=new.hex()))
        buf[off:off+len(new)] = new
    # b81 I16: round the scorebug's down/distance endpoints to the nearest yard.
    for va, _old, new, label in DISTANCE_ROUND_SITES:
        off = scene.layout.sbpos.va_to_off(installed, va)
        edits.append(dict(label=label, va=hex(va), size=len(new), before=bytes(buf[off:off+len(new)]).hex(), after=new.hex()))
        buf[off:off+len(new)] = new
    for s in _sections(buf):
        buf[s.header_offset + 36:s.header_offset + 56] = section_digest(buf, s)
    result = bytes(buf)
    space._require(status(result) == "applied", "scorebug runtime postcondition failed")
    return result, dict(status="applied", experimental=True, runtime_witnessed=False,
                        changed_bytes=space.count_differing_bytes(payload, result) + len(result) - len(payload),
                        code_va=hex(code["va"]), data_va=hex(data["va"]), edits=edits,
                        binding_collection="GAMEDATA", binding_revision=REVISION,
                        allocation=ar, installation=ir, scorebug=sr,
                        reservations=space.reservations(result),
                        requires_resources="scorebug-sprite-v1; XBE alone does not install the PNG, layout or logos")
