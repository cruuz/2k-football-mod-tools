"""Generic in-game MyCareer owner. EXPERIMENTAL / UNWITNESSED.

Uses 20480 RX and two separately owned 4096-byte RW blocks. Legacy prepared-save installs
and this format are mutually exclusive; rebuild from the original executable.
"""
from __future__ import annotations

import functools
import hashlib
import struct

from . import nfl2k5_my_career as legacy
from . import build_choices
from . import nfl2k5_my_career_mode_code as assembly
from . import nfl2k5_my_career_mode_code_b779 as assembly_b779
from . import nfl2k5_my_career_mode_code_b780 as assembly_b780
from . import nfl2k5_my_career_mode_code_b81 as assembly_b81
from . import nfl2k5_xbe_space as space
from . import nfl2k5_rdata_sites as rdata
from .nfl2k5_cave_oracle import XbeImage

OWNER = legacy.OWNER
EXTRA_OWNER = space.MYCAREER_M3_STATE_OWNER
EXTRA_VA = space.MYCAREER_M3_STATE_VA
REQUESTS = legacy.REQUESTS + ((EXTRA_OWNER, "data", 4096, 16),)
CODE_SIZE, DATA_SIZE = legacy.CODE_SIZE, legacy.DATA_SIZE
TAG = b"MC-INLINE-M003\0\0\0"
TAG_OFFSET = CODE_SIZE - len(TAG)
POOLED = frozenset(("m3_progress_note", "m3_draft_note", "m3_settings_note", "m3_unsigned_text", "m3_bench_text"))
# mc2: a second pool in M3 RW past its menus (<= 256 + 1900) and before the text scratch buffer. b780 b8: the
# scratch buffer moved from +2700 to +3200 and the 25 Upgrades attribute names joined this pool (one RX byte per
# character instead of two), which paid for the draft need gate (club_needs, m3_starters in runtime.c).
POOLED2 = frozenset(("m3_prep_note", "m3_prospect_error", "m3_sign_cut_text", "m3_unavailable_text",
                     "m3_confirm_text", "m3_drafted_format",
                     # b780 n2: the Supersim ticker's wait line is drawn only in a game, long after init_menus.
                     "m3_ff_wait_text"))
# b780-int: b8 (the 25 Upgrades names) and n2 (the ticker's wait line) together need 1,088 bytes of this pool (to
# +3248): the scratch buffer moved from +3200 to +3248 and its formatted line is capped at 176 characters (it ends at
# +3600, where LEAGUE_MENU starts); every format it holds is one on-screen line, far shorter.
# b81: the draft notice now names the round and the pick. Four format strings joined this pool to pay for it, the buffer
# moved to +3400 and its line is capped at 100 characters (it still ends at +3600; the longest line has about 60).
POOL2_END = 3400
POOL2_START = 1744
# b81 ("PLAYNEXTGAME" runs together): the native rows and titles draw the first word heavy and the rest light and
# give a space no width, so a label of three words or more ran together. The fonts draw 0x7F as an empty glyph with a
# normal space's width: menu_label puts it between the later words (PLAY|NEXT GAME). Two-word labels keep the retail look.
GAP = "\x7f"
GAPPED = frozenset(("draft_text", "udfa_text", "quit_text", "play_text", "sim_appearance_text", "m3_prep_text",
                    "m3_begin_text", "m3_buy_text", "m3_fpf_off_text", "m3_fpf_on_text",
                    "m3_supersim_skip_text", "m3_supersim_fast_text", "m3_star_off_text", "m3_star_on_text",
                    "m3_stat_on_text", "m3_stat_off_text", "m3_call_every_text", "m3_call_coach_text",
                    "m3_prospect_0", "m3_prospect_1", "m3_prospect_2", "m3_prospect_3", "m3_prospect_4"))


def menu_label(text):
    first, *rest = text.split(" ")
    return first + " " + GAP.join(rest) if rest else first


# Native type-7 controls from Game Options (0x501CA8) and Franchise Settings (0x52BD70).
# These read the active career's own option block and format the current number in minutes.
PLAYED_QUARTER_ROW = (7, "m3_quarter_played", 0, 0x149180, 0x149190, 0x149170, 0x149120, 0x149140,
                      0x14C490, 0x1491A0, 0, 0, 0)
SIM_QUARTER_ROW = (7, 0xE9CCF0, 0, 0x2C6F70, 0x2C6F80, 0x2C6F60, 0x2C6F00, 0x2C6F30,
                   0x2C74E0, 0x2C6F90, 0, 0, 0)
# Franchise's type-0 rows push these spreadsheet descriptors through the native menu stack.
# The franchise variant initializes the current league and omits the front-end Roster Manager's
# event-10 "Save Roster" prompt. Both retail variants use the same roster spreadsheet and tabs.
TEAM_ROSTERS = 0x5557C0
LEAGUE_LEADERS = 0x54A910
LEAGUE_ROWS = ((0, 0xEABA98, TEAM_ROSTERS), (0, 0xEA9CC8, LEAGUE_LEADERS))
POOLED_81 = frozenset(("m3_fpf_off_text", "m3_fpf_on_text", "m3_supersim_off_text", "m3_supersim_skip_text",
                       "m3_supersim_fast_text", "m3_star_off_text", "m3_star_on_text", "m3_quarter_played",
                       "m3_quarter_title",
                       # b81: room for the round and pick in the draft notice (all are drawn long after init_menus)
                       "m3_upgrade_format", "m3_pick_format", "m3_calendar_format", "m3_ff_format"))
CAREER_POOL_81 = frozenset(("m3_call_every_text", "m3_call_position_text", "m3_call_coach_text"))
# b780 n6: beta-79 / SOFTDRINK 2K28 v0.8 carries the previous runtime (nfl2k5_my_career_mode_code_b779; the 25 rating
# names were still RX strings and the second pool ended at +2700). code_for/sites(previous=True) build that exact
# install so it reads "previous" (status) instead of foreign, and every companion that validates MyCareer can see it.
# apply() does not rewrite it in place: Career Home, Player Progress, the franchise footers and the other companions
# link to its labels, so the update is a rebuild from the retail game (PREVIOUS_REFUSAL).
PREVIOUS_REVISION = "beta-79"
PREVIOUS_POOL2_END = 2700
# b780-int: hooks this release added after beta-79 (n1's defensive camera read); a beta-79 install has none of them
PREVIOUS_ABSENT_HOOKS = frozenset(("mode_camera_dir",))
#: b81 hooks no released revision (beta 79, beta 80 = v0.9) carries: I26's save-label hook
B81_HOOKS = frozenset(("mode_save_label",))
# b81.2 careercam: v0.10 and v0.10.1 ("beta-81") carry this release's menus, pools and hooks with the older program and without
# the turn hook. Every label that another owner links to (Career Home, the franchise footer's host) keeps its address, so
# apply() brings such a disc up to this release in place; beta 79 and beta 80 stay a rebuild.
RELEASED_81 = "beta-81"
B812_HOOKS = frozenset(("mode_camera_turn",))
RELEASED_JUMPS = frozenset(("mode_camera_pick",))      # every release before this one: a jump there and back, now a call
#: the builders accept "previous" (nfl2k5_throw_tuning); apply() itself refuses the older two
UPGRADES_PREVIOUS = build_choices.CAREER_CAMERA


def _form(previous):
    """The revision to write or compare. With build_choices.CAREER_CAMERA off this release writes v0.10.1's own program and
    hooks, so a v0.10.1 disc reads "applied" and nothing is brought up to date."""
    return previous or (False if build_choices.CAREER_CAMERA else RELEASED_81)


# b780-int: beta-79's own second pool (n2 later pooled the ticker's wait line, which beta-79 kept in RX)
PREVIOUS_POOLED2 = frozenset(("m3_prep_note", "m3_prospect_error", "m3_sign_cut_text", "m3_unavailable_text",
                              "m3_confirm_text", "m3_drafted_format"))
PREVIOUS_REFUSAL = ("MyCareer on this disc is a beta 79 or beta 80 revision. Career Home, Player Progress and the franchise "
                    "screens are linked to it, so this release cannot update it in place. Rebuild from your retail "
                    "game to get this release's MyCareer.")
COMMON = frozenset(("attach", "copy", "reset", "assign", "automatic", "team_reset", "manual", "transfer",
                    "slot_generation", "sim", "navigation", "cpu_management", "camera", "camera_focus"))
# b81 SuperSim: field sounds are not started during 8x (state+2716). Muted, but started eight times as often, they held
# the emulator's sound thread behind real time for good on a slow PC. Both field callers of the sound start 0x3E7C0 ask
# FIELD_SOUND first: during 8x they get its "no channel free" answer (0), which both already skip; otherwise the call goes
# on with ECX, EDX and its two arguments untouched. The MyCareer block is full, so the 15 bytes lie in the alignment NOPs
# behind a retail "xor eax,eax / ret 8" at 0x303C8C (the end of a point-in-box test), which also gives the 0.
FIELD_SOUND_START, FIELD_SOUND_END = 0x303C8C, 0x303CA0
FIELD_SOUND = FIELD_SOUND_START + 5
FIELD_SOUND_BEFORE = bytes.fromhex("33c0c20800") + b"\x90" * 15
FIELD_SOUND_CALLS = ((0x123D2C, "e88faaf1ff"), (0x1243EB, "e8d0a3f1ff"))
SOUND_START = 0x3E7C0
RESERVE_2004, RESERVE_2004_END = 0x247012, 0x24702E
PENALTY_CARD, PENALTY_CARD_END = 0x118335, 0x118353
PENALTY_TEAM_TEST = 0x117BFA                          # cmp eax,edi of 0x117BF0, which only 0x118342 calls
SAVE_TYPE, SAVE_TYPE_END, SAVE_TYPE_NONE = 0x16B1C0, 0x16B210, 0x16B19C   # the save list's column TYPE; "" for a row that isn't there
KICK_METER, KICK_METER_END = 0xBA90B, 0xBA931         # inside 0xBA8F0, "is the kick meter drawn"
SAVE_HOOKS = (
    ("inline_size", 0x16AA26, "e8555d1600", 0xE8),
    ("inline_admission", 0x16ABB5, "e856feffffeb13", 0xE9),
    ("inline_save", 0x16E50D, "e87e221600", 0xE8),
    ("inline_load_begin", 0x16E5CE, "e89dc5ffff", 0xE8),
    ("inline_read", 0x16E6D3, "e8a8e1ffff", 0xE8),
    ("inline_roster_size", 0x16E7E5, "e86616f5ff", 0xE8),
    ("inline_load_end", 0x16E815, "e8661f1600", 0xE8),
)
MODE_HOOKS = (
    ("mode_stage", 0x617F3, "e838ffffff", 0xE8),
    ("mode_hud_frame", 0x74879, "e8d2560100", 0xE8),
    ("mode_ff_frame", 0x747CC, "e8cf9effff", 0xE8),
    ("mode_ff_audio", 0x3E94D, "e86ef2ffff", 0xE8),
    ("mode_ff_dialog", 0x14E070, "558bec83e4f883ec1c", 0xE9),
    ("mode_ff_qb_snap", 0x2D37E0, "568bf18b460c", 0xE9),
    ("mode_ff_other_snap", 0x2ED020, "83ec0c5657", 0xE9),
    ("mode_skip_tick", 0x64D27, "e814520200", 0xE8),
    ("mode_skip_buttons", 0x13856, "e8b5d10500", 0xE8),
    ("mode_skip_buttons", 0x112DD9, "e832dcf5ff", 0xE8),
    ("mode_camera_pick", 0x8970B, "a150fce50085c0", 0xE8),
    ("mode_camera_dir", 0x883FF, "d9056017b600", 0xE9),
    ("mode_camera_turn", 0x88480, "e91bd60100", 0xE9),
    ("mode_camera_turn", 0x88505, "e996d50100", 0xE9),
    ("mode_art_input", 0x1212A5, "e876f7ffff", 0xE8),
    ("mode_result", 0xC5D60, "e80beef9ff", 0xE8),
    ("mode_result", 0xC5D69, "e802eef9ff", 0xE8),
    ("mode_result", 0xC74E3, "e888d6f9ff", 0xE8),
    ("mode_result", 0xC74EC, "e87fd6f9ff", 0xE8),
    ("mode_visuals", 0x11A8F5, "e896b4f5ff", 0xE8),
    ("mode_stats_commit", 0xC5D9E, "e89de30600", 0xE8),
    ("human_esi", 0x1891DE, "8b463085c0", 0xE8),
    ("human_ecx", 0xA1412, "8b413085c0", 0xE8),
    ("human_eax", 0xA2ABA, "8b483085c9", 0xE8),
    ("human_ecx", 0xA2E7B, "8b413085c0", 0xE8),
    ("human_ecx", 0xA2EBA, "8b413085c0", 0xE8),
    ("human_esi", 0xA30FE, "8b463085c0", 0xE8),
    ("human_esi", 0x189D9B, "8b463085c0", 0xE8),
    ("mode_row_text", 0x2C8790, "e81b83d6ff", 0xE8),
    ("human_eax", 0x1530B9, "8b483085c9", 0xE8),
    ("human_esi", 0x1531D5, "8b463085c0", 0xE8),
    ("human_defense", 0xA342C, "395e30537511", 0xE9),
    ("mode_cap_template", 0x343460, "8b15148bcb00", 0xE9),
    ("mode_dispatch", 0x6E390, "568bf183be0001000020", 0xE9),
    ("mode_creation_done", 0x346D4F, "e9fc76d2ff", 0xE9),
    ("mode_creation_done", 0x346D80, "e9cb76d2ff", 0xE9),
    ("mode_practice_return", 0x2C0E83, "e8c8d5daff", 0xE8),
    ("mode_loaded_replace", 0x16DDE0, "e9fb04f0ff", 0xE9),
    # b81 I26: the save flow's file label reads MyCareer while a career is active.
    ("mode_save_label", 0x16E479, "8b0cbdd033aa00", 0xE8),
)
GUARDS = (
    # Offensive arrival flags and the streamed-clip prefetch gate.
    (0x1feb20, 0x7c, "b6b6cdd4ab5eeed24dfe1c5972a48acd34c9ac08be4a313087a6432079d0efeb"),
    (0x1ff2d0, 0xe2, "ddc7d47e21c94f2e1f09b82cb26140f2758f53ae6d6ff33bc41cf66884ba012f"),
    (0x1ff920, 0x20, "6033bba345b727c5b52ac1ac07e5b2dce326b4bf1d2101d74cd0cc169fdef43e"),
    (0x9fbe0, 0x41, "c00bfff2b13dd91660707a54bbae6d5d792f750928f56b3dd4e925abfe51621b"),
    (0xacb90, 0x17, "9b2a5dc083a819159900424bbdadfaf7e001024da8f0202e969e8c4bc878606e"),
    (0xaca80, 0x48, "74f13a622b24bf44572181b9f6ff4500667004426695de90e31b10dd89fdf92e"),
    (0xac480, 0x520, "d77fb84a385642b14aca536db9cd7f9e11760ca35e09734376f2fb4cbb939bc6"),
    (0x246060, 0xd81, "6223479d143edda530da44580a0ffb62fe5ed9c8a894c113d3c148d2a5fa3cb4"),
    (0x83940, 0x1f, "818ae4133d0f5530eab6a475fb255da53c4f6fc4a365710688edb7f1233bbe5c"),
    (0x49410, 0x2f, "c9967c0bfbe41418d22b8d5b085d0510b0d32e1283cdc009e6ce24004be5b700"),
    (0x493e0, 0x27, "877d0a907ecec38e656c6473c23c71d50c0419586c3765d4c4d33487f94aae78"),
    (0x47420, 0x65, "9139e722cbec6eb58e5e61fb29acb28121c4840149ed5d52b4a314633c27cb71"),
    (0x46df0, 0xd9, "950e82b183bd9a16e89762f4d50dd6007d5e2a71b91258e7898e62e04677cb02"),
    (0x24df60, 0x1a00, "6362e748c3407fec96f32d83ef374123df2336ba4e27ed35868936395b186a5d"),
    (0x74790, 0x10f, "fed5c5a895c4a03be8ad78685c1b27c6bbda867673d0e3674cff7a76d75326bc"),
    (0x89f50, 0x1, "ae3f4619b0413d70d3004b9131c3752153074e45725be13b9a148978895e359e"),
    (0xc9510, 0x9c, "23b43a0db261da889300954bd2f167efa61fc9a7e5f1344138235a48e307bf5e"),
    (0xc96b0, 0x6, "522c87ae0f5f352bdee133f549f9c4ed7052047c1134b1f6b08c7378bd225a30"),
    (0xca470, 0x43, "7f47f5c6b15545973baf6611442d148fbefc7a2ccdbc915b6d1e6efc9904b248"),
    (0xcb240, 0x81, "f98d0fcdba98107cf3d3ad9435decd99a3a3916c105c06b7092939d439373535"),
    (0xcb0c0, 0x173, "6401c2f9e312656e11406bdf00a5f2221fb5b740759f08944797dd5fb941fe47"),
    (0xa8a50c, 0x1404, "1763fee56025f60ba08994138a7c4ed9fa6081b091f9df40f70ef8434afc0f8c"),
    (0xa8b910, 0x138, "90cbe2d1b696a920a93d9224d396ed4c2052f6eaac5a544a2dd7d0d9704810a2"),
    (0x500b24, 0x34, "9e7ff0531fda6217550ff709cf03ac524b8b83e87c07b0be740f8caa4e6cfe9e"),
    (0x147e60, 0x90, "102121001c2959a8e7892fe8d4f18a315d2eea554c4cecd8342600d0dd913973"),
    (0x148960, 0xd, "07435c92b02d685b30d2ee71b1f267a6ed8722299cdc9dbf0ed2c664c038da6a"),
    (0x627c0, 0x37, "9d3a6914d421ca163aa63e8c1f272fd1673f10f1d5d9717acf97ad65ecd7ef17"),
    (0x64530, 0x54, "6e1511894f1fedc41031ddbeb081c32eac950d270e07dc98319b4d4e1eb39045"),
    (0x2c1fec, 0x1e, "cd7f04bc79981d35c76a371ee21756892bb141c577cc38355d559ab5025255ce"),
    (0x4ed994, 8, "9b2756c8bf5c8853bb5a5c059dca323c92f4d993eebfe7c72fc118953772580b"),
    (0xa2120, 0x34d, "fa7705cc735d0ddf6186eaded03e9281f3b5751ae4f03d2cab622f3963edbf14"),
    (0xa2470, 0x40, "f8774cb4ec62f16e68669b95a7147094d4f47f1cbf5167d7b9040af6f0616b8c"),
    (0x89780, 0x43, "7a685071a3336ccfc0797f3813532a3503bfa0f072b5eeea862c99ec797ad4fc"),
    (0xb8db0, 0xc0, "93f7feb691e2eb96a2ee074f672d32357fa374198a94b1ac38202223a8b3e7b9"),
    (0x13610, 0x580, "063a5aa1794b2e4f1e49d1adb72bb7015462269bb93254a4845bbd93da93e003"),
    (0x1124e0, 0xa17, "d8052dbccdb3494a6fc178075280a50fadfbd359ff19da8570738c73432fd28c"),
    (0x2bf9a0, 0xf5, "2f271dc4e9289b21f483b18b1f2f9b25af2d582bce1ea95f060aaa5a1c0ea4d9"),
    (0x2484c9, 0xa8, "f367f540e739efc16676dd44bb80ccbb2d707da3e77f32b8ffee6aecafc31d85"),
    (0x3254d0, 0x20, "77a2842feb19a62d33dbd0cc986949386b11989aec4bc855b9a9b555c62dd8ac"),
    (0x325a30, 0x33, "d3b095e220724aaf931d2e173c2d16a5f40911c8ba68488668f2649dab31aa84"),
    (0x325b50, 0x1ae, "e5c5699cecd4899a0761a654ddfccfc874a032ca718cdf1e4f0a4fdebdae1210"),
    (0x325d00, 0x1b, "65a4ae4d9be2137bba947842bc09419cabb2663c7018b7a3436fb6bf83b440ac"),
    (0x31e430, 0x66, "6029f602cbd3832ba4d93dceb64962f56551161e2f78dab73d8283cd6a1262c7"),
    (0x14e540, 0x21, "fde4d8743dcc8e2f0c5b0a9ca78a9481ae4137a87a4048721788de512edf0585"),
    (0x1211E0, 0xD0, "cdf04ccd4ba54547e9f51089891248244ccbd893c2d15d6e694827f2f1c2137c"),
    (0xa88460, 0x50, "0ce3ab700261bc38b8597990ecfbc72eb8cc9dcfd007138dcebc2ddd0c04ec83"),
    (0x896e9, 0x8d, "33f20f68556e2ebb244f5e45ccb4cb5d7f62cd629a9547327a77dda4c15adf29"),
    # b780 n1: the camera facing getter (states 5..27 -> B61760, else 1.0); mode_camera_dir replaces its read.
    (0x883f0, 0x1d, "5dffaa7b82c48d43bf371875e5ad786405884149e2f4bf6a25bd06a8aad61f96"),
    # b81.2: the offense's field direction. 88410 (the turnover itself) and 88490 (every frame) keep B61760; mode_camera_turn
    # replaces their jumps to A5AA0, the camera's swing.
    (0x88410, 0x77, "23191aec1b6e02b1428cc8dffe63ee8a0b0b971afd0a5ae6b28e7c600cc5996b"),
    (0x88490, 0x7c, "fc598464a82f698898d777f8a73fd29b38230a56912addb1f87365e8e11ad2ce"),
    (0xa5aa0, 0x2f, "024b70b794b454b21fcb3515b77f6f197e255143ad5ebef29f16c17ab5b659e3"),
    (0xa4650, 0x17a, "637ec6cc6060f3e6873bc773a648918cdc66e3007b75d41b8e5e5de7d16726f3"),
    (0x6bc30, 0x23d, "f7ee67e89a1f031057d6ff3d7ee46ac59a76558bf0269862aaf0ecef4a53ee7e"),
    (0x46920, 0x90, "eb1885e56619b0b7e653fa72af949e5ada2e8452bf19b1867dcc8591b267e7d7"),
    (0xef850, 0x9, "abfc77963bcc467afc49221d7f61ae661e915fe5710ebd7b9be44d1c6a88c5f9"),
    (0x75d40, 0x50, "2da6c72df0c1539de0b9f6fd2034f7930f0abaecbb883a691356ae94088eb3a1"),
    (0x75d90, 0x6ed, "348a220b359012d8fd386cc8e1ea8258fa2b02412e7ea1a918a16cd8aebfb65f"),
    (0x120a20, 0x775, "17308ced725f4ca7d221cc803adc4b254d6903bfe90cc3a98a0417c645f25f2c"),
    (0x49f00, 0x4d9, "908d559d09574449caa7b433d83fbd92ea17718ab1d728f5824406c309a4f790"),
    (0xf3e90, 0xed, "ec3b1d1e23628198be072193dcf9959fbbe68c218226c7e17eec07ecea427077"),
    (0xf3cd0, 0x87, "c6a26b2780164a3e75395d59ef13abaa13f1fc42a43b290ac27712748f7a2ec0"),
    (0xf37e0, 0x18f, "82f21e664aa9c26b883bfdb3fd4e56f2ae0db841f6f09b558f737947ec769f7a"),
    (0x143ea0, 0xec, "4c96e5f3bba073c4217d5743a214bcaaa57509717a093de0594387146a36cf5a"),
    (0x143450, 0xb7, "c3f4054fd3db4b8272cba5c054d7414576784c3f08999e47ae8e30f7e07c0cde"),
    (0x2c8730, 0x6b, "f7b29a4dfa6927f593f3d9a2cfd4937bafe1ce4dcee37c097a2db932fe5ec559"),
    (0x2c8810, 0x5c, "f0051c31c6c26ca1728dd52e413bbdb00ac1110d33486579a548933267a05dba"),
    (0x150260, 0x94, "b92b5c935f2c864568e123dc9e925663e413613bfa77882a9fc7e7cfec2586de"),
    (0x14ff80, 0xa0, "b9caaad84cde3c36bcce67af26a1a2e943756591e160f25abb916021a9f36a2e"),
    (0x4f03f8, 0xe8, "414cd90aad9ac27f35fac2eb5b0b45f03e622550d7599f9d07075e30b2ebf6e1"),
    (0x247D40, 0x1C, "bf2327b23418946929186e588ffb7fd28b68712d3e92fe29a7a4f154bbb9013f"),
    (0x2480B0, 0x1C, "f0fa650aa4f5631ef3b4cf8168809000b1ab2c320621fad9d2647b00b9c1104d"),
    (0xC79F0, 0x30, "25618da8e8095b83651e33f72e6c4432c559109c15ff59332db6b079e2afe074"),
    (0xC73B0, 0x12B, "07fef36f39b8423857ac0c5cc693363c00752cd7bf06fe92dfefd490e8b83b86"),
    (0xC74E0, 0x43, "bb1906f9f029ea81788d579b295586805684d2a185ca8402e8d31483e27f6cc2"),
    (0xC5D60, 0x49, "57f2d784b1dd7419bab67951363f82a169fa5cb2d9f06529fdf56ea864f03941"),
    (0x1891B0, 0x53, "ee2e72b5f39d739e4e46aa79a71aba77b446b5544599483c8b1e26674c98e1a3"),
    (0x189D10, 0x1EA, "9a4538e1f60aa36b90bb790d388272d5cd5fd5b42c400d730a0b6adcb8556f94"),
    (0xA11F0, 0x299, "c19563b80a731172b11f2df41e94219a87629b124dd48917808c565770ad4d87"),
    (0xA2A60, 0xF9, "d0b86d2a91f1333bf0408ae8aadf09bf31d1c713d9a885c65e56c76c6ef3f99a"),
    (0xA2D40, 0x41E, "6ea576ebdb694d8215b61be72a60c06d865d8aacb1111cf39d550a4d727ba049"),
    (0x1530B0, 0x22, "3c893f6157ef270cab88ba73dfcd58cb415cfc8f983579bc5537e497398c6a9f"),
    (0x153170, 0x7F, "7e2686593d4632a284655585086fa725f212a0b2c7153378280708aebe8aaf29"),
    (0xA31E0, 0x2E5, "207f813e288939ac8a36bef8d97d46e525665fa855f7554815c0efed17919335"),
    (0x3461F0, 0x86, "8c016c8fb8b61b493ae6bfa40e5454e6499e9d33186600618f428217dbaac2c7"),
    (0x346C50, 0x135, "95b8854916829321b25a322e302fca645954d5e8d3f6d7d2dfc27ad0ae6bd255"),
    (0xBFF50, 0x50, "3f53775040e420a012ed20cdf784ba216db304600110131a06e96be37603a256"),
    (0xC0A80, 0xB9, "65e0538d1596a8077ad72612b6cc459c16ab07b0cdcc9b9f86dca2627ba81179"),
    (0x148C60, 0x47, "863f6aa48532459d037f59375ed91bb233cdc1563b638a82901c0a2589fe9f21"),
    (0x10EA10, 0x4E, "f3f93194d04d2f8c165fe8f4f69819bf55929f5426fc6ba168849bdf3a634e23"),
    (0x13EE10, 0x234, "c2a1f6f63153cb3949fcd06a010e66a74d82faf5718570e9967a63adc972e864"),
    (0x13F1B0, 0x13C, "453d1d9b4f7c0b7c7fcf7073c70bb3853e8ddb9548387cbaa4a62d80729de6d9"),
    (0x320E90, 0x27, "6cb719e02510c75c475c7f8644cb22134d142644a8a43d13db997418b28ff965"),
    (0x2C0E70, 0xC, "f48420415bbe66d8c3a4f80a5124073df01f6f493d4184773e265410a2bd2c68"),
    (0x2C0E81, 0x61, "0d02bc5488213e0b8f2bde2a8364a7d8ce00860d668d05eea8394802a9120531"),
    (0x16DDD0, 0x15, "ebc1dac2de06ef688727f132eac6b2c865d250207fedf457071dc80159cd4c33"),
    (0x343460, 0x36, "ac3dff9008975e211bc6025e39447b0abff77f073bcc87e91a3a1f32d825642e"),
    (0x6E450, 0x29, "64e4f5c9fe565afdf4468e893d46e5d6cd0ce9c2430e1a9355f92383f592e080"),
    (0x16AA10, 0x1F, "9593845e7f1ed72c863875db7487e4b2125d722cff22b27214c59da46ff7601c"),
    (0x16AB70, 0x71, "88b837948a533c94bb6af14d995a8a803d1f7bec9f257f081933ff5f87f7a9af"),
    (0x16E3F0, 0x14B, "975bbf703ffeba773e8b34537b4e02e5f28a6ccf3399238177ec035f6bbfb472"),
    (0x16E540, 0x1EF, "a7d4fa760fa0cb4fd797a4dc3b3471093ac2154c420a17ea2f36749938d06212"),
    (0x16E7AE, 0x71, "7d3d3666860a6348daa81b313b5bbe5220d49b6128703a9385aa7b4acf8b5e18"),
    (0x2D0790, 0x54D, "a029a5bda4cee93f703bd091e4c65560ad86f891578bd29821329fc0f5ecce0a"),
    (0x2D0CE0, 0x5BF, "34b056a98ddf75b530720faf510a51db15b44b33ff77ca46ff8839e4153166f6"),
    (0x74790, 0x10f, "fed5c5a895c4a03be8ad78685c1b27c6bbda867673d0e3674cff7a76d75326bc"),
    (0x74730, 0x55, "cf12413b51056f9531bc87129da6eabd081cbbe91c01eb180d13e71a0ed715d4"),
    (0x48b50, 0x38, "ae1c4cc23c4e420827a6ff5ab07a6aebab8b3258db105893eec4af4d12bc8673"),
    (0x6e6a0, 0x38, "d0abdd95f60ad6ec3c2193dea5ed0bf700d19e003b3f937782cf0ad673167572"),
    (0x64cd0, 0x1a4, "d54ed4a52a7b7cb033ef39e435e3a34bf83fb9db35e352e0bd69317c863bcba6"),
    (0x14e070, 0x328, "066c2e166ab419258b2591c8fa913644eec68c2cc283697e8f6a1ad32e67dd30"),
    (0x3e910, 0x94, "b46ea45762f0c1e7eac8b6b05d4c2096d3326e294d4b9ddb05377b85f611a636"),
    (0x3dbc0, 0xbfe, "1c93eb659f2e943f3d639f8eb09b6914c50661ab1016893b0343c4bdbe1602dd"),
    (0x3d810, 0xb0, "c577915cdf1025bf85590778c742e1150cca6e4bcbaadfcda9f00042dfba58e8"),
    (0x1ff940, 0x70, "e0876a85e1d01fe0c9c260a15c0414fec1de99fbff0a16ecd39af8add587744d"),
    (0x158c90, 0x46, "c5292381f46e50089ec53925e82e367329e2b3d9130fb1295c309aa77bc60348"),
    (0x709b0, 0x14, "5fc1b7b5070fa6b814a05291e0df39a5f4cd440da398de2402a21be8c2664582"),
    (0xaf510, 0x18, "c89872b288b627230b0e7905eec311bafb6f42ea532520b3c57ce75758282e55"),
    (0x2d37e0, 0x110, "701fb2595b28f49682418573f971a8eb63fb904ed2486145e821f2426cb2d2e3"),
    (0x2ed020, 0x160, "5d0a946f6bf3938587740490e33b03bd5d6e0462ca35a23969b539ddd3346814"),
    (0x1cf5e0, 0x80, "60be3af009fe10df542fcb2ef2ef8023a6cf89dd5003e1ce59f9fd969119e9be"),
    (0x210f80, 0x100, "0371484574c975fcb0884eb782fcf569e75b020eebc8f18baed917097c0e70d3"),
    (0x150620, 0x24, "63b694d0cb52bd3b33ad202d7c901054dcfe26d8c598de382e2ff9beedb7fa37"),
    (0xbcda0, 0x17a0, "ed78d514e0bac075374838b3088ed5347c1cd648ec89b5256e353ed99700c8c8"),
    (0x49410, 0x80, "a47dba447231b7bcbd939ac39934e0fe8ea48cf40937ec16c2cf2c813a2eb64d"),
    (0x3e7c0, 0x14a, "fff3acc5372da3a7eccde98e3eb7c91090ad3308adb5dd71144a442edcc8873d"),
    (0x3da90, 0x130, "4fa22becdf00ce39929ba994562c059ada8c4ca5faf028309cd35bf4db031109"),
    (0x3cf20, 0x59, "a482b4f07daf4cd2114141ea2fa72c3fd2d49e8169bfecfe7655db7a77fe9efb"),
    # nl1: Franchise Team Select's side permission (its 13EC30 return sites 27B2F4 and 27B306).
    (0x27b2e8, 0x34, "1b5f28761d7dc6b7258eef08c8802ec9554937b163cfc22fa9d312126f8e9e17"),
)


def _encode_menu(source):
    # Bounded LZ: 1..127 literal bytes; 128..255 encode length 3..130 and
    # a little-endian backward distance. Zero ends this immutable template.
    encoded = bytearray()
    literal = bytearray()

    def flush():
        if literal:
            encoded.append(len(literal))
            encoded.extend(literal)
            literal.clear()

    i = 0
    while i < len(source):
        count = distance = 0
        for j in range(i):
            n = 0
            while n < 130 and i + n < len(source) and source[j + n] == source[i + n]:
                n += 1
            if n > count:
                count, distance = n, i - j
        if count >= 4:
            flush()
            encoded.append(128 + count - 3)
            encoded.extend(struct.pack('<H', distance))
            i += count
        else:
            literal.append(source[i])
            i += 1
            if len(literal) == 127:
                flush()
    flush()
    encoded.append(0)
    return bytes(encoded)


class CodeRoom(legacy.MyCareerError):
    """The runtime and its packed menus are longer than the block kept for them."""


@functools.lru_cache(maxsize=64)
def _encode_menu_shortest(source):
    """The same format as _encode_menu in its fewest bytes: from the end back, the cheapest step at every place."""
    size = len(source)
    cost, step = [0] * size + [1], [None] * size
    for i in reversed(range(size)):
        count = distance = 0
        for j in range(i):
            n = 0
            while n < 130 and i + n < size and source[j + n] == source[i + n]:
                n += 1
            if n > count:
                count, distance = n, i - j
        cost[i], step[i] = min([(1 + n + cost[i + n], (n, 0)) for n in range(1, min(127, size - i) + 1)] +
                               [(3 + cost[i + n], (n, distance)) for n in range(3, count + 1)])
    encoded, i = bytearray(), 0
    while i < size:
        count, distance = step[i]
        encoded += (bytes((125 + count,)) + struct.pack("<H", distance) if distance
                    else bytes((count,)) + source[i:i + count])
        i += count
    return bytes(encoded) + b"\0"


def code_for(code_va, data_va, *, letter_grades=False, grade_bands=None, home=None, previous=False):
    """The runtime's bytes and labels at these addresses. The two packed menus hold addresses, so their size depends on
    the other options: where the block would not fit (b82: 2 bytes over with nine owners and no roster table), both
    menus are packed in their shortest form. Every block that fits keeps the bytes it always had."""
    try:
        return _code_for(code_va, data_va, _encode_menu, home=home, previous=previous)
    except CodeRoom:
        if previous and previous != RELEASED_81:
            raise
        return _code_for(code_va, data_va, lambda menu: _encode_menu_shortest(bytes(menu)), home=home, previous=previous)


def _code_for(code_va, data_va, pack, *, home, previous):
    # letter_grades/grade_bands are accepted for older callers. Since lg3 the blob is the same either way: the
    # Upgrades line and prospect tier labels are editing/creation text and stay numeric (2026-10-20).
    # previous (b780 n6): the beta-79 runtime and string pools, exactly as beta-79 built them.
    from . import nfl2k5_franchise_autosave_code as autosave_code
    from . import nfl2k5_my_career_progression as progression
    previous = _form(previous)
    beta79 = previous is True or previous == "beta-79"
    runtime = assembly_b779 if beta79 else assembly_b81 if previous == RELEASED_81 else assembly_b780 if previous else assembly
    previous = previous if previous != RELEASED_81 else False      # everything but the program is this release's
    pool2_start = 2160 if previous else POOL2_START
    pool2_end = PREVIOUS_POOL2_END if beta79 else POOL2_END
    out = bytearray(runtime.CODE)
    labels = {name: code_va + offset for name, offset in runtime.LABELS.items()}
    labels["career_beta"] = 79 if beta79 else 80 if previous else 81
    labels["text2_base"] = EXTRA_VA + pool2_start

    def reserve(name, size, align=4):
        out.extend(bytes((-len(out)) % align))
        at = len(out)
        labels[name] = code_va + at
        out.extend(bytes(size))
        return at

    text_pool = bytearray()
    text_pool2 = bytearray()

    def string(name, value):
        if not previous and name in GAPPED:
            value = menu_label(value)
        if (name in (PREVIOUS_POOLED2 if beta79 else POOLED2) or (name.startswith("m3_rating_") and not beta79)
                or (not previous and name in POOLED_81)):
            labels[name] = labels["text2_base"] + 2 * len(text_pool2)
            text_pool2.extend((value + "\0").encode("ascii"))
            return
        # mc2: these M3 notes are drawn only after init_menus, so they use the
        # RW text pool (one RX byte per character) to make room for the fixes.
        if (name in POOLED or (not previous and name in CAREER_POOL_81)
                or (name not in ("mode_text", "team_text") and not name.startswith("m3_"))):
            labels[name] = data_va + 1408 + 2 * len(text_pool)
            text_pool.extend((value + "\0").encode("ascii"))
            return
        content = (value + "\0").encode("utf-16le")
        at = reserve(name, len(content), align=2)
        out[at:at + len(content)] = content

    for name, value in (
        ("mode_text", "MyCareer"), ("apartment_text", "Apartment"),
        ("draft_text", "Enter the draft"), ("udfa_text", "Undrafted free agent"),
        ("load_text", "Load career"), ("quit_text", "Quit to main menu"),
        ("team_text", "Choose team"), ("sign_text", "Sign"),
        ("play_text", "Play next game"), ("sim_appearance_text", "Sim to next appearance"),
        ("card_text", "MyPlayer"), ("save_text", "Save"),
        ("start_text", "Start MyPlayer"),
        ("advance_notice", "No game pending. Advancing."),
        ("watch_text", "Off field: CPU plays"),
        ("fixture_text", "%s at %s. %s"),
        ("draft_notice", "Draft preparation failed. Quit and try again."),
        ("refusal_notice", "Roster is full."),
        # b82: a league picked in LOAD CAREER ends here too, not only a damaged career; true for both, and as long as the old
        # line, because this pool is full. The released revisions keep theirs.
        ("load_notice", "Career load failed." if previous else "Not a valid career."),
    ):
        string(name, value)
    for name, value in (
        ("m3_progress_text", "Preparing the prior season"),
        ("m3_progress_note", "The league is playing the year before your rookie season."),
        ("m3_prep_text", "Senior Bowl preparation"),
        ("m3_prep_note", "MyPlayer is selected. The game is not available yet."),
        ("m3_begin_text", "Continue to the draft"),
        ("m3_draft_text", "NFL Draft"),
        ("m3_draft_note", "Teams choose by ratings and need. Selection is not guaranteed." if previous
         else "Teams draft by ratings and need."),
        ("m3_upgrade_text", "Upgrades"), ("m3_prev_text", "Previous attribute"),
        ("m3_next_text", "Next attribute"), ("m3_buy_text", "Buy one point"),
        ("m3_back_text", "Back"),
        # lg3 (10/20): buying a point edits an attribute, so it stays numeric with letter grades on.
        # b81 I27c: the table's bottom line; a released revision (beta 79/80) keeps its own line, byte for byte.
        ("m3_upgrade_format", "%s: %u. Cap %u. Cost %u XP. Balance %u XP." if previous
         else "%s %u/%u. %u XP. %u XP left."),
        # b81 I27c: one table row (name and current value) beside the menu (this release only, see below).
        ("m3_row_format", "%s %u"),
        ("m3_calendar_format", "Week %u. %u/%u/%u at %02u:%02u"),
        ("m3_pick_format", "Round %u, pick %u"),
        ("m3_confirm_text", "Buy one attribute point?"),
        ("m3_unavailable_text", "This point cannot be bought."),
        ("m3_unsigned_text", "Undrafted. Choose a club and sign." if previous
         else "Undrafted. Choose a team and sign."),
        ("m3_sign_text", "Sign with this club?" if previous
         else "Sign with this team?"),
        ("m3_sign_cut_text", "Sign with this club and allow roster cuts?" if previous
         else "Sign with this team and allow roster cuts?"),
        ("m3_settings_text", "Settings"),
        ("m3_fpf_off_text", "First Person Football: Off"),
        ("m3_fpf_on_text", "First Person Football: On"),
        ("m3_settings_note", "Supersim runs while you wait. B returns to Apartment." if previous
         else "Supersim to your snaps. Save at home."),
        ("m3_supersim_off_text", "Supersim: Off"),
        ("m3_supersim_skip_text", "Supersim: Skip presentation"),
        ("m3_supersim_fast_text", "Supersim: Fast forward"),
        ("m3_ff_format", "%u - %u   Q%u %u:%02u   8x   B: Cancel"),
        ("m3_ff_wait_text", "Waiting for the next play"),
        ("m3_star_off_text", "MyPlayer star: Off"),
        ("m3_star_on_text", "MyPlayer star: On"),
        ("m3_stat_on_text", "MyPlayer stat line: On"),
        ("m3_stat_off_text", "MyPlayer stat line: Off"),
        ("m3_call_every_text", "You call every play"),
        ("m3_call_position_text", "By position"),
        ("m3_call_coach_text", "Coach calls the plays"),
        ("m3_prospect_0", "Prospect: Original creation"),
        ("m3_prospect_1", "Prospect: 1st Day (74)"),
        ("m3_prospect_2", "Prospect: 2nd Day (70)"),
        ("m3_prospect_3", "Prospect: 3rd Day (64)"),
        ("m3_prospect_4", "Prospect: Undrafted (59)"),
        ("m3_prospect_error", "Overall unavailable. Change style or prospect tier."),
        ("m3_bench_text", "MyPlayer is a backup. Yes: start him. No: Supersim to his snaps."),
        # nl1: the notice after the draft places MyPlayer (city, nickname).
        ("m3_drafted_format", "You were drafted by the %s %s." if previous
         else "You were drafted by the %s %s in round %u, pick %u."),
    ):
        if previous and name == "m3_row_format":
            continue                    # released revisions have no Upgrades table
        string(name, value)
    if not previous:
        string("m3_quarter_played", "Played Quarter Length")
        string("m3_quarter_title", "Quarter Lengths")
    at = reserve("m3_prospect_labels", 20)
    struct.pack_into("<5I", out, at, *(labels[f"m3_prospect_{i}"] for i in range(5)))
    names = []
    # b81 I27c: the Upgrades table shows all 25 names in one column, so the
    # long roster-editor labels are shortened here (roster labels unchanged).
    short = {"pass_arm_strength": "Pass Arm", "pass_read_coverage": "Pass Read",
             "pass_blocking": "Pass Block", "run_blocking": "Run Block", "run_coverage": "Run Cover",
             "break_tackle": "Break Tkl", "hold_onto_ball": "Hold Ball", "pass_accuracy": "Pass Acc",
             "kick_accuracy": "Kick Acc", "power_run_style": "Power Run", "scramble": "Scramble",
             "consistency": "Consist.", "aggressiveness": "Aggress."}
    for field, key, label in progression.FIELDS:
        name = "m3_rating_" + key
        string(name, label if previous else short.get(key, label))
        names.append(labels[name])
    at = reserve("m3_rating_names", 4 * len(names))
    struct.pack_into("<" + "I" * len(names), out, at, *names)
    at = reserve("m3_fields", len(progression.FIELDS))
    out[at:at + len(progression.FIELDS)] = bytes(f for f, _, _ in progression.FIELDS)
    if previous:
        at = reserve("m3_caps", 17 * len(progression.FIELDS))
        out[at:at + 17 * len(progression.FIELDS)] = bytes(v for row in progression.CAPS for v in row)
    else:
        # b81 I27c budget: the 425-byte cap table is three values (90 ordinary,
        # 75 specialist, 99 at a specialist position). Store a 17-position hit
        # mask per field plus a specialist bit: 100 bytes, same answers.
        masks = []
        for _, key, _ in progression.FIELDS:
            positions = progression.SPECIALISTS.get(key)
            masks.append(0x80000000 | (0x1FFFF & sum(1 << pos for pos in positions)) if positions is not None else 0)
        at = reserve("m3_capmask", 4 * len(masks))
        struct.pack_into("<" + "I" * len(masks), out, at, *masks)
    legacy.require(2 * len(text_pool) <= 1152, "MyCareer text RW exceeds 1408..2559")
    at = reserve("text_template", len(text_pool), align=2)
    out[at:at + len(text_pool)] = text_pool
    labels["text_bytes"] = len(text_pool)
    legacy.require(pool2_start + 2 * len(text_pool2) <= pool2_end, "MyCareer M3 text overlaps scratch storage")
    at = reserve("text2_template", len(text_pool2), align=2)
    out[at:at + len(text_pool2)] = text_pool2
    labels["text2_bytes"] = len(text_pool2)
    menu = bytearray()
    extra_menu = bytearray()

    def menu_reserve(name, size):
        at = len(menu)
        labels[name] = data_va + 200 + at
        menu.extend(bytes(size))
        return at

    def extra_reserve(name, size):
        at = len(extra_menu)
        labels[name] = EXTRA_VA + 256 + at
        extra_menu.extend(bytes(size))
        return at

    menu_reserve("club_menu", 44)
    for name in ("entry_menu", "apartment", "team_menu", "practice_menu"):
        menu_reserve(name, 44)
    if not previous:
        menu_reserve("quarter_menu", 44)
    for name in ("m3_progress_menu", "m3_prep_menu", "m3_draft_menu", "m3_upgrade_menu", "m3_settings_menu"):
        extra_reserve(name, 44)

    def rows(name, content, extra=False, native=()):
        count = len(content) + len(native)
        # Every native layout scan stops on the first word (kind 3). Keep the old assets byte-exact.
        compact = extra or name in ("team_rows", "m3_upgrade_rows", "quarter_rows")
        terminal = 4 if compact and not previous else 52
        at = (extra_reserve if extra else menu_reserve)(name, 52 * count + terminal)
        target = extra_menu if extra else menu
        for i, (label, action) in enumerate(content):
            struct.pack_into("<13I", target, at + 52 * i, 9,
                             labels[label] if isinstance(label, str) else label,
                             *([0] * 8), labels[action], 0, 0)
        for i, row in enumerate(native, len(content)):
            words = [labels[word] if isinstance(word, str) else word for word in row]
            struct.pack_into("<13I", target, at + 52 * i, *words, *([0] * (13 - len(words))))
        struct.pack_into("<I", target, at + 52 * count, 3)
        return at

    rows("entry_rows", (("draft_text", "mode_draft"), ("udfa_text", "mode_undrafted"),
                        ("load_text", "mode_load"), ("quit_text", "mode_quit"),
                        ("m3_prospect_0", "mode_prospect_toggle")))
    rows("hub_rows", (("play_text", "mode_play_row"), (0xE9C3BC, "mode_practice"),
                      ("card_text", "mode_card"), ("start_text", "mode_start"),
                      ("m3_upgrade_text", "m3_upgrade_open"),
                      ("m3_settings_text", "mode_settings_open"),
                      ("save_text", "mode_save_menu"),
                      ("sim_appearance_text", "mode_sim_appearance"),
                      ("quit_text", "mode_quit")), extra=True, native=() if previous else LEAGUE_ROWS)
    rows("settings_rows", (("m3_fpf_off_text", "mode_settings_toggle"),
                                ("m3_supersim_skip_text", "mode_settings_toggle"),
                                ("m3_star_on_text", "mode_settings_toggle"),
                                ("m3_stat_on_text", "mode_settings_toggle"),
                                ("m3_call_every_text", "mode_settings_toggle")), extra=True,
         native=() if previous else ((0, "m3_quarter_title", labels["quarter_menu"]),))
    rows("team_rows", (("team_text", "mode_team_open"), ("sign_text", "mode_sign")))
    rows("m3_progress_rows", (("quit_text", "mode_quit"),), extra=True)
    rows("m3_draft_rows", (("save_text", "mode_save_menu"), ("quit_text", "mode_quit")), extra=True)
    rows("m3_prep_rows", (("m3_begin_text", "m3_begin_draft"), ("card_text", "mode_card"),
                         ("save_text", "mode_save_menu"), ("quit_text", "mode_quit")), extra=True)
    rows("m3_upgrade_rows", (("m3_prev_text", "m3_upgrade_previous"), ("m3_next_text", "m3_upgrade_next"),
                            ("m3_buy_text", "m3_upgrade_buy"), ("m3_back_text", "m3_back")), extra=bool(previous))
    if not previous:
        # The general navigation handler only supports actions and screen links. The native Game Options handler
        # draws the values and arrows and edits type-7 rows by left/right, using the current loaded option block.
        rows("quarter_rows", (), native=(PLAYED_QUARTER_ROW, SIM_QUARTER_ROW))
        struct.pack_into("<11I", menu, labels["quarter_menu"] - data_va - 200, labels["m3_quarter_title"],
                         0, 0xF3FC0, 0, labels["quarter_rows"], 0, 0xE7E1EC, 0xAC9800,
                         0x02400044, 0x018D0052, 0x15)
    for name, title, table in (("m3_progress_menu", "m3_progress_text", "m3_progress_rows"),
                                ("m3_prep_menu", "m3_prep_text", "m3_prep_rows"),
                                ("m3_draft_menu", "m3_draft_text", "m3_draft_rows"),
                                ("m3_upgrade_menu", "m3_upgrade_text", "m3_upgrade_rows"),
                                ("m3_settings_menu", "m3_settings_text", "settings_rows")):
        struct.pack_into("<11I", extra_menu, labels[name] - EXTRA_VA - 256,
                         labels[title], 0, labels["mode_handler"], 0, labels[table], 0,
                         0xE7F928, 0xAA281C, 0x02400044, 0x018D0052,
                         # ui1: with Career Home, B also leaves Upgrades (native back, flag 0x10).
                         0x13 if name == "m3_settings_menu" or (home is not None and name == "m3_upgrade_menu")
                         else 3)
    legacy.require(256 + len(extra_menu) <= pool2_start, "M3 menus overlap the text pool")
    compressed = pack(extra_menu)
    at = reserve("m3_menu_template", len(compressed), align=2)
    out[at:at + len(compressed)] = compressed
    labels["m3_menu_bytes"] = len(extra_menu)
    # mc2: flag 0x10 lets B reach mode_event (native event 10) on these two.
    for name, title, table, flags in (("entry_menu", "mode_text", "entry_rows", 0x13),
                                      ("apartment", "apartment_text", "hub_rows", 0x13),
                                      ("team_menu", "team_text", "team_rows", 0x13)):
        struct.pack_into("<11I", menu, labels[name] - data_va - 200, labels[title], 0, labels["mode_handler"],
                         0, labels[table], 0, 0xE7F928,
                         0xAA281C, 0x02400044, 0x018D0052, flags)
    if home is not None:
        # ui1 Career Home (nfl2k5_my_career_home): the same Apartment descriptor, so every MyCareer
        # route, B/quit, autosave and hub() check is unchanged; only its title, row table and draw
        # handler name the Career Home section. Its handler forwards every event but the draw here.
        struct.pack_into("<I", menu, labels["apartment"] - data_va - 200, home["title"])
        struct.pack_into("<I", menu, labels["apartment"] - data_va - 200 + 8, home["handler"])
        struct.pack_into("<I", menu, labels["apartment"] - data_va - 200 + 16, home["rows"])
    struct.pack_into("<11I", menu, 0, labels["team_text"], 0, labels["mode_handler"],
                     0, data_va + 432, 0, 0xE7F928, 0xAA281C, 0x02400044, 0x018D0052, 0x13)
    # Own Practice descriptor: native settings, teams, input and Back lifecycle.
    hooks = menu_reserve("practice_hooks", 20)
    # Native 6E578 reads the next command at +0x24. Keep its zero terminator.
    enter = menu_reserve("practice_enter", 40)
    struct.pack_into("<10I", menu, enter, 1, labels["mode_practice_init"], *([0] * 8))
    struct.pack_into("<5I", menu, hooks, 11, 0x5015F8, 1, labels["practice_enter"], 0)
    struct.pack_into("<11I", menu, labels["practice_menu"] - data_va - 200,
                     0xE7D8B0, labels["practice_hooks"], 0xF3FC0, 0,
                     0x5016C8, 0, 0xE7D7E0, 0xAC9800, 0x02400044, 0x018D0052, 0x55)
    legacy.require(len(menu) <= 1080, "MyCareer menu RW exceeds 200..1279")
    encoded = pack(menu)
    at = reserve("menu_template", len(encoded), align=2)
    out[at:at + len(encoded)] = encoded
    labels["menu_bytes"] = len(menu)
    # b81 stream-franchise (FIX-FIRST): an earlier MyCareer runtime was linked against the Auto Save runtime of its own
    # release (v0.9 .. 9ae8a19c9: nfl2k5_franchise_autosave_code_b81_pre_sf), so its blob is rebuilt with that distance.
    if previous:
        from . import nfl2k5_franchise_autosave_code_b81_pre_sf as autosave_code
    symbols = {"code": code_va, "state": data_va, "m3": EXTRA_VA, "": 0,
               "autosave_completion_delta": autosave_code.LABELS["career_complete"] - autosave_code.LABELS["desk"],
               **labels}
    for off, kind, symbol, value in runtime.RELOCATIONS:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    if len(out) > TAG_OFFSET:
        raise CodeRoom(f"generic MyCareer needs {len(out) + len(TAG)} bytes; "
                       f"exceeds its {CODE_SIZE}-byte budget by {len(out) - TAG_OFFSET} bytes")
    labels["content_end"] = code_va + len(out)
    return bytes(out).ljust(TAG_OFFSET, b"\xcc") + TAG, labels


def field_sound_sites(data_va):
    """cmp [state+2716],0 / je SOUND_START / jmp short to the retail xor eax,eax / ret 8 in front of it."""
    code = (FIELD_SOUND_BEFORE[:5] + b"\x83\x3d" + struct.pack("<I", data_va + 2716) + b"\0"
            + b"\x0f\x84" + struct.pack("<i", SOUND_START - (FIELD_SOUND + 13)) + b"\xeb\xec")
    legacy.require(len(code) == len(FIELD_SOUND_BEFORE) == FIELD_SOUND_END - FIELD_SOUND_START, "field sound gate size")
    return [("field_sound_gate", FIELD_SOUND_START, FIELD_SOUND_BEFORE, code)] + [
        ("field_sound_call", va, bytes.fromhex(pin), legacy.branch(va, FIELD_SOUND, 5, 0xE8)) for va, pin in FIELD_SOUND_CALLS]


def reserve_2004_site(data_va):
    """b82: MyPlayer is never put on the injured reserve of 2004 either (a build without the modern one, whose own rule is in
    tools/injured_reserve). Its placing routine 0x246FF0, called by the weekly pass and the front office's button, looks for a
    free place in 28 bytes with six of padding; now "cmp edi, [state+2560] / je" (its own "not placed") stands in front."""
    before = bytes.fromhex("33d28d89e021e4008d9b000000008339007409" "4283c10483fa057cf2")
    code = (b"\x3b\x3d" + struct.pack("<I", data_va + 2560) + b"\x74\xf3" + b"\x33\xd2"      # je 0x24700D; xor edx,edx
            + bytes.fromhex("83b9e021e40000" "7409" "42" "83c104" "83fa05" "7cee"))            # cmp [ecx+0xE421E0],0 / je found / next
    legacy.require(len(code) == len(before) == RESERVE_2004_END - RESERVE_2004, "2004 injured reserve fence size")
    return "reserve_2004", RESERVE_2004, before, code


def penalty_card_sites(data_va):
    """b82: the coach decides a penalty for MyPlayer's team, so the card says what he decided (accepts or declines).
    0x118310 leaves the card out when a controller sits on the team that chooses, because that team was asked before. In a career
    nobody is asked (the hook at 0x156870 leaves the team's human flag clear), and neither question nor card came. In place:
    "cmp [state+2560], eax / jne 0x118353" (EAX is 0 here) shows the card in a career; behind it the test of 2004, whose team
    number now travels in EDX, so EDI keeps the play for the card and need not be read again."""
    before = bytes.fromhex("817b4820fce500" "0f94c0" "40" "8bf8" "e8a9f8ffff" "85c0" "0f857f020000" "8b7c241c")
    code = (b"\x39\x05" + struct.pack("<I", data_va + 2560) + b"\x75\x16"      # career: to 0x118353, the card
            + bytes.fromhex("99" "f6434840" "0f94c2" "42")                       # edx = 2 when the home team fouled, else 1
            + b"\xe8" + struct.pack("<i", 0x117BF0 - (PENALTY_CARD + 22)) + bytes.fromhex("85c0" "0f857b020000"))
    legacy.require(len(code) == len(before) == PENALTY_CARD_END - PENALTY_CARD, "penalty card size")
    return [("penalty_card", PENALTY_CARD, before, code), ("penalty_card_team", PENALTY_TEAM_TEST, b"\x3b\xc7", b"\x3b\xc2")]


def sites(code_va, data_va, *, season_birth_dates=False, previous=False):
    previous = _form(previous)
    labels = code_for(code_va, data_va, previous=previous)[1]
    hooks = [(name, va, pin, handler, op) for name, va, pin, handler, op in legacy.HOOKS if name in COMMON]
    hooks += [(name, va, pin, name, 0xE9 if previous and name in RELEASED_JUMPS else op)
              for name, va, pin, op in (*SAVE_HOOKS, *MODE_HOOKS)
              if not ((previous is True or previous == "beta-79") and name in PREVIOUS_ABSENT_HOOKS)
              and not (previous and previous != RELEASED_81 and name in B81_HOOKS)
              and not (previous and name in B812_HOOKS)]
    previous = previous if previous != RELEASED_81 else False
    edits = [(name, va, bytes.fromhex(pin), legacy.branch(va, labels["mode_camera_focus" if handler == "camera_focus" else handler], len(bytes.fromhex(pin)), op))
             for name, va, pin, handler, op in hooks]
    for name, va, before, after in (("entry_kind", 0x501494, 0, 9),
                                    ("entry_label", 0x501498, 0xE7D5C4, labels["mode_text"]),
                                    ("entry_target", 0x50149C, 0x526948, 0),
                                    ("entry_action", 0x5014BC, 0, labels["mode_entry"]),
                                    ("postgame_resume", 0x4F1994, 0xC74E0, labels["mode_postgame"])):
        edits.append((name, va, struct.pack("<I", before), struct.pack("<I", after)))
    if not previous:
        edits.append(("roster_starting_club", 0x5556A0, struct.pack("<I", 0x2B8020),
                      struct.pack("<I", labels["mode_roster_club"])))
        edits += field_sound_sites(data_va)
        edits.append(reserve_2004_site(data_va))
        edits += penalty_card_sites(data_va)
        edits.append(kick_meter_site())
        edits.append(save_type_site(labels["mode_text"]))
    # Create Player's Birth Year row steps 1954..2008 instead of 1954..1984, so
    # MyPlayer's modern default (runtime.c mode_create) can be stepped. In the
    # 1900-based 7-bit year, the increment's limit (0x343D3A cmp dl,imm8) and the
    # decrement's wrap value (0x343D92/0x343D98 and/or) move from 84 to 108.
    # The season owner now supplies the complete creation-date policy. Keep
    # the existing standalone MyCareer behavior when that owner is absent.
    if not season_birth_dates:
        edits += [("cap_year_up_limit", 0x343D3C, b"\x54", b"\x6c"),
                  ("cap_year_down_wrap_clear", 0x343D94, struct.pack("<I", 0xFA9FFFFF), struct.pack("<I", 0xFD9FFFFF)),
                  ("cap_year_down_wrap_set", 0x343D9A, struct.pack("<I", 0x0A800000), struct.pack("<I", 0x0D800000))]
    return edits


def _season_birth_date_sites(payload):
    """Validate the complete companion policy before deferring shared sites.

    Do not call season.status here: its calendar projection can validate
    MyCareer in turn. These instructions and the base-year immediate are
    unchanged by that projection. A partial/mixed policy always refuses.
    """
    from . import nfl2k5_season_length as season
    image = XbeImage(payload)
    year = struct.unpack("<I", image.read(0x247AC7, 4))[0]
    selected = season.created_player_date_sites(year)
    installed = any(image.read(s.va, s.size) != s.retail for s in selected
                    if s.label not in season.CAP_SHARED_YEAR_LABELS)
    for site in selected:
        if not installed and site.label in season.CAP_SHARED_YEAR_LABELS:
            continue  # checked as this owner's own three legacy edits
        legacy.require(image.read(site.va, site.size) == (site.patched if installed else site.retail),
                       "foreign Create Player date policy")
    return selected if installed else ()


def kick_meter_site():
    """b82: MyPlayer sees the kick meter. 0xBA8F0 answers whether the meter and the wind arrow are drawn, and wanted a team that
    a person runs (the words at +0x30 of the two teams, both 0 in a career) before it asked for the kicker's own controller. In
    place: a kicker with a controller (port at 0xB726E0 >= 0) is asked for its layout alone, 14 = he aims the kick; without one
    the two teams decide, as in 2004. A person's team always has its word set, so only a career's kick answers differently."""
    before = bytes.fromhex("a150fce500" "85c0" "7509" "a190fce500" "85c0" "7414" "8b0de026b700" "85c9" "7c0d" "e8645f0600" "83f80e" "7403")
    code = bytes.fromhex("8b0de026b700" "85c9" "7c0c" "e8765f0600" "83f80e" "7415" "eb10"      # port, layout 14 -> 0xBA934, else 0
                         "a150fce500" "0b0590fce500" "7506" "909090")                           # no port: either team
    legacy.require(len(code) == len(before) == KICK_METER_END - KICK_METER, "kick meter size")
    return "kick_meter", KICK_METER, before, code


def save_type_site(career_text):
    """b82: the save list's column TYPE says "MyCareer" for a career. The three lists (0x504348, 0x527CF8, 0x589DB8) ask 0x16B1C0 for
    the word of a row; it took it from the table 0xAA33D0 by the file's kind, and a career is kind 9 like a league. That table also
    names new files and fills the save and load messages, so it stays as it is. The whole routine is written again in its own 80
    bytes: the same tests, "Damaged" (word 0) and words; then a file of kind 9 whose length has bit 7 clear is a career. 128 bytes
    of career behind a league turn that bit in every length a list admits (franchise_extension: all 32), and a file of kind 9 with
    any other length reads "Damaged" before. Only the word shown changes: nothing is read from or written to a save here."""
    before = bytes.fromhex("a1b8bdbd00" "6bc034" "56" "8bf1" "8b0dbcbdbd00" "03c8" "8b4108" "48" "7406" "48" "7403" "48" "7505" "3b711c" "7207"
                           "b89c1ee800" "5e" "c3" "8bc6" "e87ef9ffff" "85c0" "7407" "b8ac2ce800" "5e" "c3"
                           "8d1476" "8b04d5d4c1bd00" "8b0485d033aa00" "5e" "c3")
    code = (bytes.fromhex("6b05b8bdbd0034" "0305bcbdbd00" "8b5008" "4a" "83fa02")              # the page's row; its kind 1 to 3
            + b"\x77" + struct.pack("b", SAVE_TYPE_NONE - (SAVE_TYPE + 22))                     # ja: ""
            + bytes.fromhex("3b481c") + b"\x73" + struct.pack("b", SAVE_TYPE_NONE - (SAVE_TYPE + 27))     # below its count, else ""
            + bytes.fromhex("56" "8bf1" "8bc1") + b"\xe8" + struct.pack("<i", 0x16AB70 - (SAVE_TYPE + 37))   # is the file damaged
            + bytes.fromhex("33c9" "85c0" "750d" "8d1476" "8d14d5ccc1bd00" "8b4a08"             # word 0, or the file's kind
                            "8b048dd033aa00" "83f909" "750a" "f60280" "7505")                  # the table's word; a career?
            + b"\xb8" + struct.pack("<I", career_text) + b"\x5e\xc3")
    legacy.require(len(code) == len(before) == SAVE_TYPE_END - SAVE_TYPE, "save list type size")
    return "save_list_type", SAVE_TYPE, before, code


def recognized(payload):
    """Cheap dispatch tag. Never substitutes for complete status validation."""
    try:
        code, _ = legacy.allocations(payload)
        return XbeImage(payload).read(code["va"] + TAG_OFFSET, len(TAG)) == TAG
    except (ValueError, IndexError, KeyError, struct.error):
        return False


def check_context(payload, edits, *, installed=False, real=None):
    # b780 n8: ``payload`` is MyCareer's own view (the franchise footer host's and Player Progress's chained sites read as
    # MyCareer's bytes). Each companion owner's status is read on the real executable (``real``): in the view the
    # footer host looks half installed, so its history capture, the champions owner, honors and defensive try (which
    # tolerates the honors fold edit) all read foreign there, and MyCareer then refused itself whenever the franchise
    # footer, honors and defensive try were selected with it.
    companions = payload if real is None else real
    image = XbeImage(payload)
    legacy.check_context(image)
    # Shared enum abbreviations follow the installed EDGE/LB labels. Only
    # the exact retail pointers or fully validated companion labels are valid.
    names = ("QB", "K", "P", "WR", "CB", "FS", "SS", "HB", "FB", "TE", "OLB", "ILB", "C", "G", "T", "DT", "DE")
    pointers = (15113192, 15113200, 15113204, 15113208, 15113216, 15113224, 15113232, 15113240, 15113248, 15113256, 15113300, 15113308, 15113272, 15113276, 15113280, 15113284, 15113292)
    for i, (pointer, name) in enumerate(zip(pointers, names)):
        actual = struct.unpack("<I", image.read(0x4F26D0+4*i, 4))[0]
        if i == 11 and actual == 0xE69C30: name, pointer = "LB", actual
        if i == 16 and actual == 0x10CA2: name, pointer = "EDGE", actual
        if i == 7 and image.read(actual, 6) == "RB\0".encode("utf-16le"): name = "RB"  # b777-rb2 in-place rename
        if i == 8 and actual != pointer:
            from . import nfl2k5_hback as hback
            legacy.require(hback.status(companions) == "applied", "foreign H-back label companion")
            pointer = hback.strings(hback.allocation(payload)["va"])[1]["abbr"]
            name = hback.TEXT["abbr"]
        legacy.require(actual == pointer and image.read(actual,2*(len(name)+1)) == (name+"\0").encode("utf-16le"),
                       "foreign MyPlayer HUD position label")

    from . import nfl2k5_draft_ai as draft_ai
    legacy.require(draft_ai.status(companions) in ("retail", "applied", "legacy"), "foreign draft AI owner")  # b780 b1-draft: beta-78/79 head
    camera_edits = [(s.label, s.va, s.retail, s.patched) for s in _season_birth_date_sites(payload)]
    # hotfix 81.2 (N23): MyCareer's game takes its kickoff hour and weather from the schedule (the end of 0xC79F0, which
    # mode_play calls). Accept that owner's exact bytes, or the ones before them on a disc it has not updated yet.
    # (The bytes stand here and not through an import: nfl2k5_coach_career_fix owns them, test_b812_scheduled_weather compares.)
    camera_edits.append(("scheduled weather", 0xC7A02,
                         bytes.fromhex("6a00890db476e5008915bc76e500e89bf9ffff5bc2040090909090909090"),
                         bytes.fromhex("a1a076e5004850890db476e5008915bc76e500e896f9ffff5bc204009090")))
    # PROVED OFFLINE: the economy changes only the initial cap immediate in
    # this native franchise initializer. Accept its exact instruction only
    # after the complete economy owner validates, then normalize the hash view.
    from . import nfl2k5_franchise_economy as economy
    cap_va = 0x13EF17
    cap_before = bytes.fromhex("c70578c2e300743a0100")
    if image.read(cap_va, len(cap_before)) != cap_before:
        legacy.require(economy.status(companions) in ("applied", "legacy"), "foreign initial-cap economy companion")
        cap_after = next(s.patched for s in economy.sites() if s.va == cap_va)
        camera_edits.append(("economy_initial_cap", cap_va, cap_before, cap_after))
    # b779 ag1: economy revision 4 (rc1) jumps the native cut-down 0x2BF9A0, which MyCareer's signing room calls, to
    # economy_smart_cut (same contract: fastcall team, target). Accept that exact jump only after the complete economy
    # owner validates, then restore the retail first instruction in this hash view.
    cut_before = bytes.fromhex("83ec545556")
    if image.read(economy.SMART_CUT, len(cut_before)) != cut_before:
        legacy.require(economy.status(companions) in ("applied", "legacy"), "foreign cut-down economy companion")
        cut_after = next(s.patched for s in economy.sites() if s.va == economy.SMART_CUT)
        camera_edits.append(("economy_smart_cut", economy.SMART_CUT, cut_before, cut_after))
    # The optional dated pick owner shares this initializer. Normalize only
    # its exact hook after its complete allocation, code and contexts validate.
    # It does not call MyCareer validation, so this introduces no guard cycle.
    from . import nfl2k5_draft_picks as draft_picks
    if image.read(draft_picks.SITE, 5) != draft_picks.ORIGINAL:
        legacy.require(draft_picks.status(companions) == "applied", "foreign draft-pick initializer companion")
        camera_edits.extend(draft_picks.sites(draft_picks.allocation(payload)["va"]))
    from . import nfl2k5_franchise_autosave as autosave
    # Practice and music already validate MyCareer. Avoid a dependency cycle
    # by checking Auto Save on a private retail view of our fully validated
    # installation. Only our exact hooks and code are restored in that copy;
    # every companion hook/body/context still undergoes its complete status.
    # The original payload and allocator directory are never modified.
    companion_payload = payload
    if installed:
        from .nfl2k5_bump_strength import _sections, section_digest
        code, _ = legacy.allocations(payload)
        buf = bytearray(payload)
        for _, va, before, _ in edits:
            at = image.offset(va, len(before))
            buf[at:at + len(before)] = before
        buf[code["raw"]:code["raw"] + CODE_SIZE] = b"\xcc" * CODE_SIZE
        space._seal_scaleout(buf, space._validate(payload)[2])
        for section in _sections(buf):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
        companion_payload = bytes(buf)
    autosave._recognize(companion_payload)
    from . import nfl2k5_practice_squad as practice_squad
    legacy.require(practice_squad.SYMBOLS["ps_limit"] == 0x3ee10c,
                   "Practice Squad capacity entry moved; rebuild the MyCareer runtime")
    # The existing squad owner guards the same native draft capacity, cut and
    # signing boundaries. Validate its complete installation before removing
    # just those exact branches from the native-context hash view.
    squad_sites = [s for s in practice_squad.sites()
                   if s.name in ("capacity_flags", "draft_sign_guard", "ps_cut", "ps_append")]
    if any(image.read(s.va, s.size) != s.retail for s in squad_sites):
        legacy.require(practice_squad.status(companion_payload) == "applied",
                       "foreign draft squad companion")
        camera_edits += [(s.name, s.va, s.retail, s.patched) for s in squad_sites]
    # The player tables sign one's own draft picks at once and hold the last step of the offseason while a pick has no roster
    # spot: calls and jumps in the same functions. Accepted only with their whole program in order.
    from . import nfl2k5_roster_table as player_tables
    camera_edits += player_tables.step_edits(payload, companions)
    # b780 GEN1: Rookie faces passes keep = 1 to the jersey routine in the same draft signing (push 0 -> push 1 at
    # 0x325B61, inside the 0x325B50 context). Accept that exact byte only after Rookie faces' complete status reads
    # applied, then restore the retail push in this hash view. b81 rookie-faces: or previous, the GEN1 revision of the
    # released v0.9 and the beta-81 candidates, which writes the same byte (the older "previous" states keep the retail
    # push and never reach this line).
    from . import nfl2k5_rookie_faces as rookie_faces
    if image.read(rookie_faces.NUMBER_VA, len(rookie_faces.NUMBER_RETAIL)) != rookie_faces.NUMBER_RETAIL:
        legacy.require(rookie_faces.xbe_status(companions) in ("applied", "previous"), "foreign draft number companion")
        camera_edits.append(("rookie_faces_draft_number", rookie_faces.NUMBER_VA, rookie_faces.NUMBER_RETAIL,
                             rookie_faces.NUMBER_PATCHED))
    allocated = any(a["owner"] == autosave.OWNER for a in space.layout(payload)["allocations"])
    if allocated:
        camera_edits += autosave.installed_sites(payload)   # b81 stream-franchise: v0.9's Auto Save reads previous
    from . import nfl2k5_overtime as overtime, nfl2k5_kick_rules as kicks
    # Independently sealed owners change other branches of these functions.
    for module, sentinel, pin, selected in (
        (overtime, overtime.PRED_SITE_VA, overtime.RETAIL_PRED, ("sudden_death_hook",)),
        (kicks, kicks.PAT_STORE_SITE_VA, kicks.RETAIL_CALL_STORE, ("pat_store_hook", "pat_pick_hook")),
    ):
        if image.read(sentinel, len(pin)) != pin:
            # b81 ot-crash review D1: the overtime owner's earlier revision keeps its sudden_death_hook site unchanged
            legacy.require(module.installed(companions) if module is overtime else module.status(companions) == "applied",
                           "foreign play-call companion owner")
            if module is overtime:
                candidates = [(label, off, before, after) for _, label, off, before, after in
                              module._sites(payload, 10, True, True, True)]
            else:
                candidates = module._sites(payload, **{k:v for k,v in module.read_settings(payload).items() if k in ("kickoff_yard", "touchback_yard", "pat_yard", "max_fg_yards", "cpu_fg_range")})
            for name, off, before, after in candidates:
                if name in selected:
                    va = image.va_for_offset(off)
                    camera_edits.append((name, va, before, after))
    # This save-load call is already owned by the camera. Accept its exact
    # installed bytes only after that owner's full template/seal validation.
    if image.read(0x16E7B1, 5) != bytes.fromhex("e86a46f7ff"):
        from . import nfl2k5_camera as camera
        # b780 n6: the beta-79 camera (v7, "previous") owns the same load-select hook bytes
        legacy.require(camera.status(companions) in ("applied", "previous"), "foreign camera/load boundary")
        camera_edits += [(name, camera.HOOKS[name][0], before, after)
                        for name, _, before, after in camera._sites(payload, camera.DEFAULT_PRESET)
                        if name == "franchise_load_select"]
    # Defensive-try stats extend CB240 with one extra selector. Its complete
    # owner must validate before normalizing that exact seven-byte hook;
    # ordinary MyPlayer selectors continue through the native getter.
    from . import nfl2k5_defensive_try as defensive_try
    hook, before, _ = defensive_try.HOOKS["player_stat"]
    before = bytes.fromhex(before)
    if image.read(hook, len(before)) != before:
        legacy.require(defensive_try.installed(companions), "foreign live-stat companion")
        after = defensive_try._hook_bytes("player_stat", defensive_try.assembled(payload)[3])
        camera_edits.append(("defensive_try_player_stat", hook, before, after))
    # b775 mo2: the Anniversary moment context wraps the live call at 0xCB295 (inside the pinned 0xCB240 span).
    # Accept it only after that owner's complete status, then restore the exact call in this hash view.
    from . import nfl2k5_moment_context as moment_context
    for name, va, before, after in moment_context.view_edits(payload):
        if name == "player_stat":
            camera_edits.append(("moment_context_player_stat", va, before, after))
    if image.read(0xCB295, 5) != bytes.fromhex("e8d6f1ffff"):
        legacy.require(moment_context.status(companions) == "applied", "foreign live player-stat companion")
    # Dynamic kickoffs extends this same readiness predicate. Accept only
    # its complete verified legacy or relocated implementation, then restore
    # the exact entry hook in our private native-context hash view.
    from . import nfl2k5_dynamic_kickoff as dynamic
    ready_va, ready_pin = dynamic.HOOKS["ready"]
    if image.read(ready_va, len(ready_pin)) != ready_pin:
        legacy.require(dynamic.status(companions) == "applied", "foreign kickoff readiness owner")
        if dynamic._legacy_status(payload) == "applied":
            _, ready_labels = dynamic._code(dynamic._decode_legacy_settings(payload))
        else:
            from . import nfl2k5_dynamic_kickoff_relocated as relocated
            ready_code, ready_data = relocated._sites(payload)
            _, ready_labels = relocated.code_for(relocated._installed(payload),
                                                  ready_code["va"], ready_data["va"])
        ready_after = dynamic._hook_bytes("ready", ready_labels)
        ready_now = image.read(ready_va, len(ready_pin))
        # b76-vb3: the 25th Anniversary kickoff gate sends this hook through its mode-8 trampoline; accept the
        # trampoline jump only when the gate's recognizer reads it as this exact kickoff hook.
        if ready_now != ready_after and dynamic.gate_views(payload).get(ready_va) == ready_after:
            ready_after = ready_now
        camera_edits.append(("kickoff_ready", ready_va, ready_pin, ready_after))
    for try_hook, try_label in (("try_text", "defensive_try_text"), ("try_return_text", "defensive_try_return_text")):
        try_va, try_hex, _ = defensive_try.HOOKS[try_hook]
        try_pin = bytes.fromhex(try_hex)
        if image.read(try_va, len(try_pin)) != try_pin:
            legacy.require(defensive_try.installed(companions), "foreign try formatter owner")
            try_labels = defensive_try.assembled(payload)[3]
            camera_edits.append((try_label, try_va, try_pin, defensive_try._hook_bytes(try_hook, try_labels)))
    # the1wam's lineman rating retargets the one blend call inside the native
    # overall dispatch (0x246D60), which this player-rating context hashes.
    # Accept only its complete installation (dispatch and cave both applied),
    # then restore that exact dispatch span in our private hash view. The
    # tier sweep calls 0x246D90, so it targets the adjusted overall.
    from . import nfl2k5_lineman_rating as lineman
    if image.read(lineman.HOOK_VA, len(lineman.RETAIL_HOOK)) != lineman.RETAIL_HOOK:
        # "legacy" is the 09-23 rule: the same dispatch bytes over the earlier cave
        legacy.require(lineman.status(companions) in ("applied", "legacy"), "foreign overall-dispatch owner")
        camera_edits.append(("lineman_overall_dispatch", lineman.HOOK_VA,
                             lineman.RETAIL_HOOK, lineman.PATCHED_HOOK))
    # The franchise loader owns two sites inside the pinned front-office deserializer. Its
    # first revision only has the user-team call. Validate the complete owner before masking
    # either site in this private hash view so a partial or foreign install cannot pass.
    from . import nfl2k5_load_user_team_guard as user_team_guard
    load_sites = (user_team_guard.SITES_V1[0], user_team_guard.PLAN_SITE)
    changed_load_sites = [site for site in load_sites if image.read(site[1], len(site[2])) != site[2]]
    if changed_load_sites:
        legacy.require(user_team_guard.status(companions) in ("previous", "applied"), "foreign Franchise load guard")
        camera_edits.extend(changed_load_sites)
    # b780-int (ship10 replay on 8c6b71d41): sub1's situational lineup roles redirect the third auto-depth call
    # (0x24853D, injured_depth_2) inside the season-stage context this check pins (0x2484C9 + 0xA8). Accept its exact
    # hooks only after the lineup roles' complete status (sites, owned code, its own pins) reads applied, then restore
    # the retail calls in this hash view (only that one lies in a MyCareer span). lineup_roles reads only its own bytes.
    from . import nfl2k5_lineup_roles as lineup_roles
    if any(image.read(va, len(before)) != before for _, va, before, _ in lineup_roles.sites(0)):
        legacy.require(lineup_roles.status(companions) == "applied", "foreign situational lineup roles companion")
        camera_edits.extend(lineup_roles.sites(lineup_roles.allocation(payload)["va"], lineup_roles._gate_target(payload)))
    # b780-int (ship10 replay on 8c6b71d41): IR1's modern injured reserve hooks the franchise save (0x2D09FD), load
    # (0x2D0F70) and start (0x13EEDA) inside three contexts this check pins (0x2D0790, 0x2D0CE0, 0x13EE10). Accept its
    # exact hooks only after its complete status (allocation, every hook, owned code, the hooked Pro Bowl guard) reads
    # applied, then restore the retail bytes in this hash view. Its Pro Bowl guard (0x246FF0) lies in no MyCareer span;
    # injured_reserve reads only its own bytes.
    from . import nfl2k5_injured_reserve as injured_reserve
    ir_sites = [site for site in injured_reserve.sites(0) if site[1] != injured_reserve.GUARD_VA]
    if any(image.read(va, len(before)) != before for _, va, before, _ in ir_sites):
        revision = injured_reserve.installed_revision(companions)
        legacy.require(revision is not None, "foreign injured reserve companion")
        ir_code = injured_reserve.allocations(payload)["code"]["va"]
        camera_edits.extend(site for site in injured_reserve.sites(ir_code, revision=revision) if site[1] != injured_reserve.GUARD_VA)
    # b81 ir-screen: the Injured Reserve screen's owner adds the preseason weeks at the franchise start (0x13EEDF, inside the
    # pinned 0x13EE10). Accept its exact call only after its complete status reads applied, then restore the retail load in
    # this hash view. Its other sites (a menu pointer, two texts) lie in no MyCareer span.
    from . import nfl2k5_injured_reserve_screen as ir_screen
    if image.read(ir_screen.START_VA, len(ir_screen.START_RETAIL)) != ir_screen.START_RETAIL:
        legacy.require(ir_screen.status(companions) == "applied", "foreign Injured Reserve screen companion")
        camera_edits.append(next(site for site in ir_screen._sites(ir_screen.space.IR_SCREEN_VA)
                                 if site[1] == ir_screen.START_VA))
    # b81 sportscenter: SportsCenter news restores the news-ledger window starts at the franchise load (0x2D0EE3, inside
    # the pinned front-office deserializer 0x2D0CE0). Accept its exact jump only after its complete status (page, every
    # site of its mode, its own guards) reads applied, then restore the retail pair in this hash view. Its injury-segment
    # sites lie in no MyCareer span.
    from . import nfl2k5_sportscenter_news as sportscenter_news
    if image.read(sportscenter_news.RELOAD_VA, len(sportscenter_news.RELOAD_RETAIL)) != sportscenter_news.RELOAD_RETAIL:
        legacy.require(sportscenter_news.status(companions) in ("applied", "previous"),
                       "foreign SportsCenter news companion")
        news_page = sportscenter_news.allocation(companions)["va"]
        camera_edits.append(next(site for site in sportscenter_news.sites(news_page, 0)
                                 if site[1] == sportscenter_news.RELOAD_VA))
    # b81: I17b retargets the play-call tail at 0xACAC3 inside the pinned 0xACA80 career
    # routine. Accept its exact jump only after the scorebug runtime's complete status reads
    # applied, then restore the retail tail in this hash view.
    from . import nfl2k5_scorebug_runtime as scorebug_runtime
    tail_va, tail_retail, _tail_label, _tail_description = scorebug_runtime.PLAYCALL_TAIL
    tail_current = image.read(tail_va, len(tail_retail))
    if tail_current != tail_retail:
        legacy.require(scorebug_runtime.status(companions) == "applied", "foreign scorebug play-call companion")
        camera_edits.append(("scorebug_playcall_tail", tail_va, tail_retail, tail_current))
    # b82: the Majestic 13 venue's executable owner redirects the per-frame update list's call to the cloud-shadow
    # update (0x64D86, five bytes: call 0x9D580 becomes call 0x9E0C0, which advances the stadium scenes' animation and
    # jumps on to 0x9D580) inside the pinned 0x64CD0 routine. Accept its exact call only after that owner's complete
    # status (all six sites and its own guards) reads applied, then restore the retail call in this hash view. Its
    # other sites lie in no MyCareer span. (Found on the route B trial disc: MyCareer read "foreign" with the venue on.)
    from . import nfl2k5_majestic13_xbe as majestic13
    call_label, call_va, call_retail, call_applied, _call_section = majestic13.SITES[-1]
    if image.read(call_va, len(call_retail)) != call_retail:
        legacy.require(majestic13.status(companions) == "applied", "foreign Majestic 13 companion")
        camera_edits.append((call_label, call_va, call_retail, call_applied))
    # b82: the full screen player card sends the four calls of the card's page picker (0x320B90) to its own page; one of
    # them, 0x320EA5, lies in the pinned 0x320E90 (the card MyCareer opens itself). Accept its exact call only after its
    # complete status reads applied, then restore the retail call in this hash view.
    from . import nfl2k5_player_card as player_card
    card_va, card_retail = player_card.OPENED[2], player_card._call(player_card.OPENED[2], player_card.PICK)
    if image.read(card_va, len(card_retail)) != card_retail:
        legacy.require(player_card.status(companions) == "applied", "foreign player card companion")
        camera_edits.append(("player_card_open", card_va, card_retail,
                             player_card._call(card_va, player_card.installed_labels(companions)["card_way"])))
    # b82: the ESPN pop-ups read a player's sack yards with their sign (0x24EFE8, movzx becomes movsx, inside the pinned
    # 0x24DF60 of the live numbers). Accept that exact instruction only after the pop-ups' complete program reads applied,
    # then restore the retail one in this hash view ("previous": v0.10 and v0.10.1). The club's (0xC9471) lies in no MyCareer span.
    from . import nfl2k5_espn_cards as espn_cards
    if image.read(espn_cards.SACK_YARDS_VA, 4) != espn_cards.SACK_YARDS_RETAIL:
        from . import nfl2k5_espn_panels as espn_panels
        legacy.require(espn_panels.program_status(companions) in ("applied", "previous"), "foreign sack yards companion")
        camera_edits.append(("sack_yards", espn_cards.SACK_YARDS_VA, espn_cards.SACK_YARDS_RETAIL, espn_cards.SACK_YARDS_SIGNED))
    for va, size, digest in GUARDS:
        raw = bytearray(image.read(va, size))
        # nm1 changes only the collector's label decision, not career control.
        # Normalize its exact declared bytes so inspecting/replaying a Studio
        # image after the final indicator pass retains the same strict guard.
        if va == 0x75d90:
            from . import nfl2k5_indicator_names as indicator_names
            raw = bytearray(indicator_names.canonical_context(va, raw))
        if va == 0xF3E90:
            from . import nfl2k5_menu_look as menu_look        # b82: its two places in the list engine
            raw = bytearray(menu_look.canonical_context(companions, va, raw))
        for _, hook, before, after in [*edits, *camera_edits]:
            if va <= hook and hook + len(before) <= va + size:
                at = hook - va
                legacy.require(bytes(raw[at:at + len(before)]) in (before, after), "foreign native career boundary")
                raw[at:at + len(before)] = before
        legacy.require(hashlib.sha256(raw).hexdigest() == digest, f"foreign native career context at {va:#x}")


def _star_career_view(payload, image, va, before):
    """b778 bd3: the star-career owner's class_start hook (0x2BE940, 11 bytes) also rewrites the class loop's jump at
    0x2BE946, which is the legacy MyCareer "generation" site the generic build leaves retail. Accept those bytes only
    as that owner's exact installed hook, after its complete status reads applied."""
    from . import nfl2k5_star_career as star
    return star.canonical_context(payload, va, image.read(va, len(before))) == before


def _player_progress_view(payload, edits):
    """b778 bd3: the Player Progress screen (full) installs after MyCareer and chains its franchise footer hooks over
    MyCareer's inline ones: the size, save and load-end calls go to its code, which calls the displaced MyCareer
    handlers recorded in its trailer, and its admission check (which accepts the MyCareer footer size) replaces
    MyCareer's. Show MyCareer's own bytes at those sites only for that owner's exact complete install whose recorded
    targets are this install's handlers; anything else is left for the checks below to refuse."""
    # b780 j23: the franchise footer host chains MyCareer's size/save/load hooks and replaces its admission (exactly as
    # the full Player Progress owner did); read its five sites as the bytes they displaced first. With the host, Player
    # Progress is installed hosted: no footer site of its own, but the same main hooks inside MyCareer's guards.
    from . import nfl2k5_franchise_footer as footer
    from . import nfl2k5_comp_picks as comp_picks
    payload = comp_picks.underlying_view(footer.underlying_view(payload))
    from . import nfl2k5_player_progress_screen as progress
    chained = progress.chained_footer_sites(payload)
    if not chained and not progress.installed_main_sites(payload):
        return payload
    image = XbeImage(payload)
    view = bytearray(payload)
    # Its other hooks sit in native routines MyCareer's guards hash (the new-season stage call at 0x13EF03 among
    # them); none is a MyCareer site. They read as the retail bytes they replaced.
    own = [(va, len(after)) for _n, va, _b, after in edits]
    for _label, va, before, after in progress.installed_main_sites(payload):
        if any(va < at + size and at < va + len(after) for at, size in own):
            return payload
        off = image.offset(va, len(before))
        view[off:off + len(before)] = before
    for _name, va, _before, after in edits:
        if va not in chained or image.read(va, len(after)) == after:
            continue
        installed, target = chained[va]
        if len(installed) != len(after):
            return payload
        if target is not None and not (after[:1] == b"\xe8" and va + 5 + struct.unpack_from("<i", after, 1)[0] == target):
            return payload
        off = image.offset(va, len(after))
        view[off:off + len(after)] = after
    if bytes(view) == payload:
        return payload
    from .nfl2k5_bump_strength import _sections, section_digest
    for section in _sections(view):        # the private view keeps its own section digests consistent
        view[section.header_offset + 36:section.header_offset + 56] = section_digest(view, section)
    return bytes(view)


def player_progress_view(payload):
    """The payload as MyCareer sees it beside the Player Progress screen (_player_progress_view), for owners whose
    guards hash MyCareer's footer hooks (franchise Auto Save). Unchanged without that exact composition. b780 j23: the
    franchise footer host's sites read as the bytes they displaced, with or without MyCareer."""
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    from . import nfl2k5_franchise_footer as footer
    from . import nfl2k5_comp_picks as comp_picks
    payload = comp_picks.underlying_view(footer.underlying_view(payload))
    try:
        found = any(a["owner"] == OWNER for a in space.layout(payload)["allocations"])
        if not found:
            return payload
        return _player_progress_view(payload, installed_sites(payload))
    except (ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError):
        return payload


def _home_fields(payload, code, data, *, previous=False):
    """ui1: with the Career Home section the Apartment descriptor names it (and only then)."""
    if not space.has_home_section(payload):
        return None
    return _home_fields_at(code["va"], data["va"], previous)


@functools.lru_cache(maxsize=16)
def _home_fields_at(code_va, data_va, previous):
    from . import nfl2k5_my_career_home as career_home
    # All released Career Home variants reserve these same three addresses before their code and tables.
    return {"title": career_home.CONTENT_VA, "handler": career_home.CODE_VA,
            "rows": career_home.CONTENT_VA + career_home.TITLE_ROOM}


@functools.lru_cache(maxsize=16)
def _previous_blob(code_va, data_va, home, revision=True):
    """The exact released owner at these addresses, with or without Career Home."""
    fields = _home_fields_at(code_va, data_va, revision) if home else None
    return code_for(code_va, data_va, home=fields, previous=revision)[0]


def previous_revision(payload):
    """Identify a byte-exact older runtime including its linked Apartment fields. status validates the hooks."""
    try:
        if not any(a["owner"] == OWNER for a in space.layout(payload)["allocations"]):
            return False
        code, data = legacy.allocations(payload)
        blob = XbeImage(payload).read(code["va"], CODE_SIZE)
        for revision in (*((RELEASED_81,) if build_choices.CAREER_CAMERA else ()), "beta-80", "beta-79"):
            if blob == _previous_blob(code["va"], data["va"], space.has_home_section(payload), revision):
                return revision
        return False
    except (ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError):
        return False


def installed_previous(payload) -> bool:
    """A revision no companion of this release may chain to (beta 79, beta 80); v0.10 and v0.10.1 keep every shared address."""
    return previous_revision(payload) not in (False, RELEASED_81)


def installed_labels(payload):
    """The labels of the installed revision (this release's, or beta-79's for a previous install), for companions that
    link to MyCareer entries (Career Home) or normalize its hooks."""
    code, data = legacy.allocations(payload)
    previous = previous_revision(payload)
    return code_for(code["va"], data["va"], home=_home_fields(payload, code, data, previous=previous),
                    previous=previous)[1]


def installed_sites(payload):
    """Every MyCareer edit of the installed revision (sites() with the beta-79 labels for a previous install)."""
    code, data = legacy.allocations(payload)
    return sites(code["va"], data["va"], season_birth_dates=bool(_season_birth_date_sites(payload)),
                 previous=previous_revision(payload))


def _recognize(payload, context=True):
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus change words in our places; read beneath them
    payload = menu_areas.underlying_view(payload)
    from . import nfl2k5_era_rules as era
    original = payload
    payload = era.underlying_view(payload)
    found = any(a["owner"] == OWNER for a in space.layout(payload)["allocations"])
    code, data = legacy.allocations(payload) if found else ({"va": 0}, {"va": 0})
    previous = found and previous_revision(payload)
    edits = sites(code["va"], data["va"], season_birth_dates=bool(_season_birth_date_sites(payload)), previous=previous)
    installed = payload
    payload = _player_progress_view(payload, edits)
    image = XbeImage(payload)
    own_sites = {va for _, va, _, _ in edits}
    legacy.require(all(image.read(va, len(before)) == before or _star_career_view(installed, image, va, before)
                       for _, va, before, _ in legacy.sites(0, 0) if va not in own_sites),
                   "legacy MyCareer hooks in generic build")
    state = "retail"
    if found:
        extra = [a for a in space.layout(payload)["allocations"] if a["owner"] == EXTRA_OWNER]
        legacy.require(len(extra) == 1 and (extra[0]["kind"], extra[0]["va"], extra[0]["size"], extra[0]["align"]) ==
                       ("data", EXTRA_VA, 4096, 16), "reserve MyCareer M3 state; rebuild from base")
        legacy.require(image.read(EXTRA_VA, 4096) == bytes(4096), "foreign initial MyCareer M3 RW")
        legacy.require(image.read(data["va"], DATA_SIZE) == bytes(DATA_SIZE), "foreign initial MyCareer RW")
        blob = image.read(code["va"], CODE_SIZE)
        if previous:
            state = "previous"         # b780 n6: the exact beta-79 blob (installed_previous compared it)
        elif blob != b"\xcc" * CODE_SIZE:
            home = _home_fields(payload, code, data)
            expected = code_for(code["va"], data["va"], home=home)[0]
            if blob != expected:
                from . import nfl2k5_letter_grades as grades
                legacy.require(grades.status(payload) == "applied", "MyCareer grade formatter missing")
                expected = code_for(code["va"], data["va"], letter_grades=True,
                                    grade_bands=grades._owned_state(payload)[2], home=home)[0]
            legacy.require(blob == expected, "mixed generic MyCareer install")
            state = "applied"
    legacy.require(rdata.status(payload, edits) == ("applied" if state == "previous" else state),
                   "mixed generic MyCareer hooks/code")
    if context:
        check_context(payload, edits, installed=state in ("applied", "previous"), real=original)
    return state


def status(payload, context=True):
    """``context=False`` (native repairs of a pinned shipped executable only) skips ``check_context``: the validation of
    every OTHER owner's bytes around this one, which knows only the current template of each neighbour. The owner's own
    allocation, code, state pages and hooks are still validated exactly."""
    try:
        return _recognize(payload, context)
    except (ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError):
        return "foreign"


def _upgrade(payload, common):
    """v0.10 or v0.10.1 to this release in place: the program's own allocation and the hooks that lead to a moved place."""
    code, data = legacy.allocations(payload)
    home = _home_fields(payload, code, data)
    blob, labels = code_for(code["va"], data["va"], home=home)
    dates = bool(_season_birth_date_sites(payload))
    was = {(name, va): after for name, va, _before, after in
           sites(code["va"], data["va"], season_birth_dates=dates, previous=RELEASED_81)}
    edits = [(name, va, was.get((name, va), before), after)
             for name, va, before, after in sites(code["va"], data["va"], season_birth_dates=dates)]
    result, install = space.install_code(payload, OWNER, blob, previous=_previous_blob(
        code["va"], data["va"], space.has_home_section(payload), RELEASED_81))
    result, receipt = rdata.apply(result, [edit for edit in edits if edit[2] != edit[3]], OWNER)
    legacy.require(status(result) == "applied", "generic MyCareer upgrade postcondition failed")
    return result, {**common, **receipt, "already_applied": False, "status": "upgraded", "upgraded_from": RELEASED_81,
                    "code_install": install, "code_bytes": labels["content_end"] - code["va"],
                    "code_spare_bytes": TAG_OFFSET - (labels["content_end"] - code["va"]),
                    "changed_bytes": sum(a != b for a, b in zip(payload, result)), "file_growth": 0,
                    "before_sha256": hashlib.sha256(payload).hexdigest(),
                    "after_sha256": hashlib.sha256(result).hexdigest()}


def apply(payload):
    state = status(payload)
    legacy.require(state != "foreign", "foreign/mixed generic MyCareer; rebuild from original")
    legacy.require(state != "previous" or previous_revision(payload) == RELEASED_81, PREVIOUS_REFUSAL)
    common = {"owner": OWNER, "experimental": True, "runtime_witnessed": False,
              "in_game_mode": True, "inline_save_version": 1, "save_growth": 128,
              "machine_code_bytes": len(assembly.CODE), "code_capacity": CODE_SIZE, "data_capacity": DATA_SIZE + 4096,
              "state_requests": REQUESTS[1:],
              "executable_seed_bytes": 0, "journal_files": 0}
    if state == "previous":
        return _upgrade(payload, common)
    original = payload
    if space.status(payload) == "retail":
        payload, _ = space.apply(payload, REQUESTS, scaleout=True)
    code, data = legacy.allocations(payload)
    from . import nfl2k5_letter_grades as grades
    graded = XbeImage(payload).read(0x541288, 4) == grades.GRADE_FLAGS
    if graded:
        legacy.require(grades.status(payload) == "applied", "MyCareer grade formatter missing")
    blob, labels = code_for(code["va"], data["va"], letter_grades=graded,
                            grade_bands=grades._owned_state(payload)[2] if graded else None)
    common["code_bytes"] = labels["content_end"] - code["va"]
    common["code_spare_bytes"] = TAG_OFFSET - common["code_bytes"]
    if state == "applied":
        return payload, {**common, "already_applied": True, "changed_bytes": 0, "edits": []}
    payload, install = space.install_code(payload, OWNER, blob)
    result, receipt = rdata.apply(payload, sites(code["va"], data["va"],
                                               season_birth_dates=bool(_season_birth_date_sites(payload))), OWNER)
    # b82: his own club never releases MyPlayer. An economy installed after MyCareer writes the same places itself.
    from . import nfl2k5_franchise_economy as economy
    spared = economy.with_career_pick(result)
    if spared != result:
        receipt = {**receipt, "edits": receipt["edits"] + [
            {"label": "economy_spares_my_player", "va": f"0x{va:x}", "bytes": len(after)}
            for va, _before, after in economy.career_pick_sites(data["va"])]}
        result = spared
    legacy.require(status(result) == "applied", "generic MyCareer postcondition failed")
    return result, {**common, **receipt, "already_applied": False, "code_install": install,
                    "changed_bytes": sum(a != b for a, b in zip(original, result)) + len(result) - len(original),
                    "file_growth": len(result) - len(original),
                    "before_sha256": hashlib.sha256(original).hexdigest(),
                    "after_sha256": hashlib.sha256(result).hexdigest()}


def main(argv=None):
    """Bounded generic XBE writer; it never accepts a player recipe."""
    import argparse
    import json
    import os
    from pathlib import Path
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("status", help="verify the complete generic owner")
    inspect.add_argument("input", type=Path)
    patch = sub.add_parser("apply", help="patch a separate default.xbe; EXPERIMENTAL / UNWITNESSED")
    patch.add_argument("input", type=Path)
    patch.add_argument("output", type=Path)
    patch.add_argument("--receipt", type=Path)
    patch.add_argument("--requests", type=Path, help="complete allocator request JSON union")
    args = parser.parse_args(argv)
    try:
        if not 0 < args.input.stat().st_size <= 16 * 1024**2:
            raise ValueError("input XBE must be at most 16 MiB")
        with args.input.open("rb") as stream:
            payload = stream.read(16 * 1024**2 + 1)
        if len(payload) > 16 * 1024**2:
            raise ValueError("input XBE exceeds 16 MiB")
        original = payload
        input_digest = hashlib.sha256(payload).hexdigest()
        if args.command == "status":
            found = status(payload)
            print(json.dumps({"status": found, "experimental": True, "runtime_witnessed": False}))
            return int(found == "foreign")
        if args.input.resolve() == args.output.resolve():
            raise ValueError("input and output must differ")
        if args.output.exists():
            raise ValueError("output already exists")
        if args.receipt and (args.receipt.exists() or args.receipt.resolve() in
                             (args.input.resolve(), args.output.resolve())):
            raise ValueError("receipt must be a separate new file")
        allocation_receipt = None
        if args.requests:
            if args.requests.stat().st_size > 1024**2:
                raise ValueError("allocator request file exceeds 1 MiB")
            with args.requests.open("rb") as stream:
                raw_requests = stream.read(1024**2 + 1)
            if len(raw_requests) > 1024**2:
                raise ValueError("allocator request file exceeds 1 MiB")
            requests = json.loads(raw_requests)
            if isinstance(requests, dict):
                requests = requests["requests"]
            payload, allocation_receipt = space.apply(payload, requests, scaleout=True)
        output, receipt = apply(payload)
        receipt["generic_disc"] = True
        receipt["input_sha256"] = input_digest
        receipt["output_sha256"] = hashlib.sha256(output).hexdigest()
        receipt["input_size"] = len(original)
        receipt["output_size"] = len(output)
        receipt["total_file_growth"] = len(output) - len(original)
        receipt["total_changed_bytes"] = sum(a != b for a, b in zip(original, output)) + len(output) - len(original)
        receipt["allocation"] = allocation_receipt
        receipt["status"] = status(output)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".mycareer-", dir=args.output.parent)
        temporary = Path(temporary).resolve()
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(output)
                stream.flush()
                os.fsync(stream.fileno())
            if status(temporary.read_bytes()) != "applied":
                raise ValueError("written XBE failed verification")
            os.replace(temporary, args.output)
        finally:
            temporary.unlink(missing_ok=True)
        text = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
        if args.receipt:
            args.receipt.write_text(text, encoding="utf-8", newline="\n")
        print(text, end="")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"MyCareer: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
