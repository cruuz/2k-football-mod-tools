"""Main-heap budget at game setup for the 64 MB and 128 MB targets (b780-m64a). MODELLED, anchored on measurements.

Why (2026-11-03): SOFTDRINK should also play on 64 MB machines: the original Xbox and hakuX on Android
(which reimplements the Xbox kernel instead of running the real one). The full 128 MB build stays the main product;
the Studio's 64 MB option uses this module to say what fits, what must be off and what to trim. Pure Python: no
disc reads, no native code; every number below was measured or derived offline and is pinned by
``tests/mod_editor/test_nfl2k5_memory_budget.py``.

What decides a game (read from the XBE code: MEM1, BK 2026-10-01, K1 2026-09-23)
-------------------------------------------------------------------------------
* The arena init (0x326E0) takes the largest contiguous block below 64 MiB less 2 MiB ([0xA6D324]) and builds the
  main heap over it (0x3908D). The executable's boot-loaded pages come out of the same 64 MiB first, so every
  resident page is one page less main heap. K128's late form adds the upper 64 MB only after this, so the main heap
  is the same at 64 MB and at 128 MB (retail 33,039,360 B; the v0.9 RC 32,662,400 B); only the early form grows it.
* The loading mode loads the stadium bundle and the two kit packages (and gamedata.iff) into the main heap; game
  setup's in-game block (0x84EB0) then takes the main heap's largest free block ("the room") less 0x20000 and carves
  at most 0x180000 of it: a 0x2E0 header, the match roster export (about 14 KB), heap A = min(0x148000, the rest) and
  heap B = what is left, where the pregame intro director DIR_INTRO needs 73,856 B. With K128's roster heap and the
  >64 MB region the block is capped at 0x180000 (the freed room stays free); at 64 MB it is not capped.
* Heap B too small: DIR_INTRO's load gets NULL (the resource load guard catches it) and the pregame stadium shots loop
  until A is pressed. Heap A short of 0x148000: the pregame and intro helmet loads fail too. So the verdict here asks
  for heap B >= 73,856 B plus a safety margin at the hardest matchup, which leaves heap A whole.

The model
---------
room(plan) = the v0.9 RC's measured room (EMU1 H1R2: 1,495,936 B, Texans at Ravens, M&T Bank afternoon clear, 128 MiB,
K128 late + roster heap), moved by what the plan does differently from that RC:
  + the executable's resident pages (page model of the allocator: the v3 scale-out runs, the v4 pool, the SPECIAL
    .XTLID storage), measured per owner on the RC's own default.xbe;
  + the disc resources the options add to the main heap (gamedata.iff, global.iff; disc inventory RC vs retail);
  - the roster block when it is in the main heap (always at 64 MB; 0xCA080 B with the capacity arena, 0x91080 retail);
  - the stadium bundle and the two kit packages of the matchup against the anchor's (every bundle of the RC disc);
  + K128's early form (128 MB only: the graphics arena grows 46.7 -> 61.6 MiB).
Measured numbers reproduce exactly (RC and v0.8 heaps at 128 MiB); the 64 MB numbers are MODELLED: no 64 MB run of
these builds exists yet. Known gap: retail at 64 MB (K1 lab, Patriots v Redskins) has about 386-401 KB more room
than this accounting explains from the RC's content; the model keeps that unattributed use (conservative), so a
plan far from the RC (a near-retail build) is predicted tighter than it may be. The U2 lab series (eight venues)
scatters about +-54 KB around the stadium term; the 64 KiB safety margin covers that.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import zlib
from dataclasses import fields as _dc_fields, is_dataclass

from . import nfl2k5_history_screen as history_screen
from . import nfl2k5_pass_rush_stats as pass_rush_stats
from . import nfl2k5_xbe_space as space
from . import nfl2k5_practice_places as practice_places  # b81: two late pool owners (code, state)
from . import nfl2k5_practice_club_lock as practice_club_lock  # b81: one late pool owner (code)
from . import nfl2k5_two_minute_drill as two_minute_drill  # b81: two late pool owners (code, state)
from . import nfl2k5_broadcast_look as broadcast_look  # b81: four late pool owners (code, two of them with data)
from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus, a late pool owner each (code, state)
from . import nfl2k5_new_league as new_league  # b82: two late pool owners (code, state)
from . import nfl2k5_majestic13_rig as majestic_rig  # b82 7c: the venue's own light rig (one late pool owner)

EVIDENCE = "MODELLED"
TARGETS = (64, 128)

# --- the engine (XBE code) ------------------------------------------------------------------------------------------
PAGE = 0x1000
UNIT = 128                       # the game's heap works in 128-byte units; an allocation costs align128(request + 128)
ARENA_RESERVE = 0x200000         # [0xA6D324], kept back by the arena init
INGAME_RESERVE = 0x20000         # 0x84EB0 leaves 128 KB of the largest free block
INGAME_CAP = 0x180000            # the most the in-game block ever carves (and K128's cap)
BLOCK_HEADER = 0x2E0
HEAP_A_SIZE = 0x148000
DIR_INTRO_BYTES = 73_856         # DIR_INTRO.IFF: 73,680 B of payload, 73,856 B charged in heap B (R4, BK)
EARLY_ARENA_GAIN = int((61.6 - 46.7) * 1024 * 1024) & ~0xFFF   # K128 early form, lab (K1, MEM1): 15,622,144 B
COMMAND_LIST_GROWTH = 2 * (0x340000 - 0x2A0000)   # two sets of a frame's commands, 3.25 MB each (nfl2k5_display_list_stability.apply_room)
NEEDS_128_ENTRY = ("guardian_overlay", "reserves_16", "created_teams_extra", "roster_capacity", "sim_qb_injuries")   # throw_tuning.k128_requires_128
SAFETY_MARGIN = 65_536           # heap B bytes kept above DIR_INTRO at the hardest matchup
EXPORT_MARGIN = 512              # match exports measured 13,724..14,176 B; other matchups may be a little larger

# --- measurements ---------------------------------------------------------------------------------------------------
# EMU1 H1R2 (2026-11-03): the v0.9 RC disc 93c889e4 (default.xbe 1a476d94...), 128 MiB, K128 late + roster heap + the
# 128 MB stop, Texans at Ravens, M&T Bank Stadium (s02, afternoon clear), live reads of the running guest.
ANCHOR = {"room": 1_495_936, "block": 1_364_864, "left": 1_349_952, "export": 14_176, "heap_a": 1_343_360,
          "heap_b": 6_400, "dir_intro": "NULL", "venue": "s02ad", "home_kit": "02h0", "away_kit": "37a0",
          "main_heap": 32_662_400, "resident": 15_896_576, "source": "EMU1 H1R2, 2026-11-03"}
# EMU1 H1V8B: the v0.8 disc (default.xbe 5f987568...), same setup and matchup.
V08 = {"room": 1_555_456, "block": 1_424_384, "heap_b": 66_304, "resident": 15_835_136,
       "dir_intro": "NULL", "source": "EMU1 H1V8B, 2026-11-03"}
# K1 k1b (2026-09-23): retail plus K128's stub at 128 MiB with the roster in the main heap (the 64 MB layout),
# Patriots v Redskins: in-game block 2,115,456 B, export 13,968 B, heap B 214,656 B, 126,464 B free at the coin toss.
RETAIL = {"room": 2_115_456 + INGAME_RESERVE, "block": 2_115_456, "export": 13_968, "heap_b": 214_656,
          "main_heap": 33_039_360, "resident": 15_527_936, "venue": "s16", "home_kit": "16h0", "away_kit": "29a0",
          "source": "K1 k1b-retail-late-stub, 2026-09-23"}
UNATTRIBUTED_RC = (385_792, 401_024)   # RC main-heap use at setup this accounting does not explain (dd / ad variant)

# --- the executable's resident pages (the RC's own default.xbe, nfl2k5_xbe_space.layout) -------------------------------
RETAIL_RESIDENT = 15_527_936
XTLID_PRELOAD = 81_920           # SPECIAL depth-chart rows: .XTLID grown to 0xEE3CF0 and preloaded (20 pages)
LEGACY_SPACE = 3 * PAGE          # .AS0000 .. .AS0002
SCALEOUT_V3 = 0x18000 + 0x14000 + 0x5000   # .AS0003 .. .AS0005: 96 KiB RX, 80 KiB RW, 20 KiB RO (200,704 B)
POOL_DOC = PAGE                  # the v4 pool's directory document page
OUTER_TOP_GROWTH = 8_320         # the RC's main heap is 376,960 B below retail's: 368,640 B of pages and this
CODE_V3_CAP, RO_V3_CAP, DATA_V3_CAP = 106_852 + 64, 17_316 + 624, 86_016
# Without the scale-out the allocator keeps two legacy pages (+8,192 B; a third, code2, compresses the directory) and
# its header directory, a JSON document of the requests and the boot logo's, must fit 444 bytes: about seven small
# owners as plain text, over thirty compressed (b81: a list too long as plain text is compressed on two pages as well).
# Past that, or with any SCALEOUT_FIELDS option, it takes the scale-out (+212,992 B with the legacy pages).
# MEASURED offline (nfl2k5_xbe_space.apply on the retail XBE, 1 to 36 owners, 2026-11-03).
LEGACY_DIRECTORY_BYTES = 444     # HEADER_LOGO_OFFSET - DIRECTORY
LOGO_REQUEST = ("nfl2k5_boot_logo", "code", 690, 16)
LEGACY_REQUESTS = {"widescreen_menus": (("code", 128, 16),), "period_goalposts": (("code", 176, 16), ("read_only", 32, 4)), "team_logo_swap": (("read_only", 64, 4),), "abilities_runtime": (('code', 1344, 16),), "accelerated_clock": (('code', 1024, 16), ('data', 4, 4), ('read_only', 8, 4)), "audible_legend": (('code', 1280, 16),), "ball_carrier_ai": (('code', 176, 16),), "calendar": (('code', 1024, 16), ('read_only', 2048, 16)), "camera": (('code', 864, 16), ('read_only', 320, 16)), "catch_snap_limit": (('code', 224, 16),), "classic_teams": (('read_only', 288, 16),), "clock_led": (('code', 576, 16),), "coach_carousel": (('code', 4096, 16),), "coin_defer": (('code', 384, 16), ('data', 4, 4), ('read_only', 128, 4)), "contract_college_guard": (('code', 32, 16),), "coverage_slider": (('code', 16, 16),), "coverage_trail": (('code', 640, 16),), "cpu_clock2": (('code', 1152, 16),), "cpu_money_downs": (('code', 2048, 16),), "cpu_money_downs_late": (('code', 400, 16),), "cpu_money_downs_late_state": (('data', 8, 4),), "cpu_passer_iq": (('code', 256, 16), ('data', 16, 16)), "cpu_qb_reads": (('code', 1280, 16), ('data', 192, 16)), "cpu_scrambles": (('code', 128, 16), ('read_only', 4, 4)), "cpu_third_down": (('code', 192, 16),), "db_ball_play": (('code', 256, 16),), "decided_clock": (('code', 384, 16), ('read_only', 8, 4)), "deep_zone": (('code', 2048, 16), ('data', 256, 16)), "dive_window": (('code', 352, 16),), "draft_clock": (('code', 608, 16),), "dynamic_kickoff_relocated": (('code', 1939, 16), ('data', 10, 4)), "espn25_more_moments": (('code', 2560, 16), ('data', 16, 16)), "force_out": (('code', 96, 16),), "front_office_delegation": (("code", 832, 16), ("data", 16, 16)), "formation_art_spacing": (('code', 1024, 16),), "franchise_autosave": (('code', 1536, 16), ('data', 128, 16), ('read_only', 512, 16)), "franchise_edit_player": (('read_only', 704, 16),), "guardian_overlay": (('code', 496, 16),), "hair_styles": (('code', 768, 16),), "historic_teams_quick_game": (('code', 1280, 16), ('data', 16, 16)), "human_tap_burst_spill": (('code', 512, 16),), "k128": (('code', 1536, 16),), "letter_grades": (('code', 160, 16), ('read_only', 240, 16)), "letter_grades_progress": (('code', 16, 16),), "module_loader": (('code', 256, 16), ('data', 32, 16)), "moment_coaches": (('code', 512, 16), ('data', 512, 16)), "momentum": (('code', 1408, 16), ('data', 2064, 16)), "music_playlist": (('code', 2048, 16), ('data', 512, 16), ('read_only', 1024, 16)), "pass_protection": (('code', 352, 16),), "play_art_routes": (('code', 576, 16),), "practice_injuries": (('code', 48, 16),), "preseason_warning": (('data', 16, 16),), "protection_calls": (('code', 288, 16), ('data', 16, 16)), "qb_accuracy": (('code', 448, 16),), "qb_spy": (('code', 2048, 16), ('data', 768, 16), ('read_only', 512, 16)), "read_option_runtime": (('code', 2048, 16), ('data', 256, 16), ('read_only', 88, 16)), "return_coverage": (('code', 192, 16),), "roster_storage": (('code', 82, 16),), "run_blocking": (('code', 160, 16),), "runner_vision": (('code', 1664, 16),), "scramble_blocking": (('code', 816, 16), ('data', 16, 16)), "scramble_tuning": (('code', 160, 16),), "screen_hooks": (('code', 640, 16),), "sim_cb_tackles": (('code', 256, 16),), "sim_rb_injuries": (('code', 640, 16),), "sim_realism": (('code', 896, 16), ('data', 16, 4)), "standings_records": (('code', 2304, 16), ('data', 16, 16)), "star_retention": (('code', 64, 16),), "stock_books": (('code', 1536, 16),), "team_number_scale": (('code', 624, 16),), "helmet_side_numbers": (('code', 4096, 4096),), "classic_crowd": (('code', 4096, 4096),), "weekly_prep": (('code', 1536, 16),), "weekly_progression": (('code', 608, 16),), "zone_drop": (('code', 80, 16),), "awards": (('code', 4096, 4096),)}

# owner: (code in v3, code in the pool, read-only in v3, read-only in the pool, data), bytes in the RC
OWNER_BYTES = {
    "history_screen": (0, 18432, 0, 36864, 64), "player_progress_screen": (0, 4096, 0, 0, 34336),
    "my_career": (20480, 0, 0, 0, 4096), "roster_arena_growth": (8192, 0, 0, 0, 0),
    "pass_rush_stats": (0, 3328, 3584, 0, 1152), "star_career": (2080, 0, 0, 0, 4096),
    "defensive_try_stats": (2048, 0, 4096, 0, 0), "scorebug_runtime": (5920, 0, 0, 0, 128),
    "champions": (5632, 0, 0, 0, 0), "coach_ai": (5120, 0, 0, 0, 128), "xbe_space_directory": (0, 0, 1104, 0, 0),
    "practice_squad_screen": (4096, 0, 0, 0, 256), "anniversary_kickoff": (3584, 0, 0, 0, 736),
    "era_rules": (2048, 0, 2176, 0, 16), "my_career_m3": (0, 0, 0, 0, 4096), "music_playlist": (2048, 0, 1024, 0, 512),
    "momentum": (1408, 0, 0, 0, 2064), "qb_spy": (2048, 0, 512, 0, 768), "calendar": (1024, 0, 2048, 0, 0),
    "espn25_more_moments": (2560, 0, 0, 0, 16), "honors": (2560, 0, 0, 0, 16), "defensive_try": (1440, 0, 0, 0, 1040),
    "standings_records": (0, 2304, 0, 0, 16), "deep_zone": (2048, 0, 0, 0, 256), "moment_venues": (2304, 0, 0, 0, 0),
    "franchise_autosave": (1536, 0, 512, 0, 128), "cpu_money_downs": (2048, 0, 0, 0, 0), "stock_books": (1536, 0, 0, 0, 0),
    "weekly_prep": (1536, 0, 0, 0, 0), "k128": (1536, 0, 0, 0, 0), "cpu_qb_reads": (1280, 0, 0, 0, 192),
    "abilities_runtime": (1344, 0, 0, 0, 0), "historic_teams_quick_game": (1280, 0, 0, 0, 16),
    "audible_legend": (0, 1280, 0, 0, 0), "camera": (864, 0, 320, 0, 0), "cpu_clock2": (0, 1152, 0, 0, 0),
    "accelerated_clock": (1024, 0, 8, 0, 4), "moment_coaches": (512, 0, 0, 0, 512),
    "formation_art_spacing": (1024, 0, 0, 0, 0), "hback_spill": (1024, 0, 0, 0, 0), "sim_realism": (896, 0, 0, 0, 16),
    "team_ratings_spill": (448, 0, 464, 0, 0), "hair_styles": (768, 0, 0, 0, 0), "franchise_edit_player": (0, 0, 704, 0, 0),
    "boot_logo": (690, 0, 0, 0, 0), "coverage_trail": (640, 0, 0, 0, 0), "screen_hooks": (640, 0, 0, 0, 0),
    "sim_rb_injuries": (640, 0, 0, 0, 0), "team_number_scale": (624, 0, 0, 0, 0), "draft_clock": (608, 0, 0, 0, 0),
    "weekly_progression": (608, 0, 0, 0, 0), "play_art_routes": (576, 0, 0, 0, 0), "clock_led": (576, 0, 0, 0, 0),
    "draft_picks_spill": (544, 0, 0, 0, 0), "coin_defer": (384, 0, 128, 0, 4), "human_tap_burst_spill": (512, 0, 0, 0, 0),
    "qb_accuracy": (448, 0, 0, 0, 0), "letter_grades": (160, 0, 240, 0, 0), "cpu_money_downs_late": (400, 0, 0, 0, 0),
    "decided_clock": (384, 0, 8, 0, 0), "pass_protection": (352, 0, 0, 0, 0), "protection_calls": (0, 288, 0, 0, 16),
    "classic_teams": (0, 0, 288, 0, 0), "module_loader": (256, 0, 0, 0, 32), "cpu_passer_iq": (256, 0, 0, 0, 16),
    "db_ball_play": (256, 0, 0, 0, 0), "sim_cb_tackles": (256, 0, 0, 0, 0), "period_goalposts": (176, 0, 32, 0, 0),
    "cpu_third_down": (192, 0, 0, 0, 0), "return_coverage": (192, 0, 0, 0, 0), "ball_carrier_ai": (176, 0, 0, 0, 0),
    "scramble_tuning": (160, 0, 0, 0, 0), "run_blocking": (160, 0, 0, 0, 0), "cpu_scrambles": (128, 0, 4, 0, 0),
    "widescreen_menus": (128, 0, 0, 0, 0), "force_out": (96, 0, 0, 0, 0), "front_office_delegation": (832, 0, 0, 0, 16),
    "roster_storage": (82, 0, 0, 0, 0),
    "zone_drop": (80, 0, 0, 0, 0), "team_logo_swap": (0, 0, 64, 0, 0), "star_retention": (64, 0, 0, 0, 0),
    "practice_injuries": (48, 0, 0, 0, 0), "contract_college_guard": (32, 0, 0, 0, 0), "coverage_slider": (16, 0, 0, 0, 0),
    "letter_grades_progress": (16, 0, 0, 0, 0), "preseason_warning": (0, 0, 0, 0, 16), "moment_context": (0, 0, 0, 0, 16),
    "cpu_money_downs_late_state": (0, 0, 0, 0, 8),
    # not in the RC (their own REQUESTS; placed where the model puts them: v3 first, the pool for the overflow)
    "franchise_footer": (4096, 0, 0, 0, 64), "coach_carousel": (4096, 0, 0, 0, 0), "runner_vision": (1664, 0, 0, 0, 0),
    "dive_window": (352, 0, 0, 0, 0), "catch_snap_limit": (224, 0, 0, 0, 0), "speed_threshold": (1024, 0, 0, 0, 0),
    "rookie_caps": (1088, 0, 0, 0, 0),  # b81
    "line_play": (320, 0, 0, 0, 0), "scramble_blocking": (816, 0, 0, 0, 16), "read_option_runtime": (2048, 0, 88, 0, 256),
    "playbook_pair": (8192, 0, 4096, 0, 512), "senior_bowl": (4096, 0, 0, 0, 65536),
    "franchise_2026": (5120, 0, 0, 0, 4096), "dynamic_kickoff_relocated": (1939, 0, 0, 0, 10),
    "guardian_overlay": (496, 0, 0, 0, 0),
    "stadium_sound": (0, 0, 0, 0, 160),     # b81: real stadium sounds, 0x154F000 (RX) and 160 bytes of state
    "classic_crowd": (space.CLASSIC_CROWD_SIZE, 0, 0, 0, 0),  # b81-seamen: the Seamen's crowd redirect, one fixed page
    "helmet_side_numbers": (space.HELMET_SIDES_SIZE, 0, 0, 0, 0),  # b81 helmet sides: route 5 -> set E, one fixed page
    "rain_snow": (5184, 0, 0, 0, 352),  # b81 rain and snow: code 3,392 + tables 1,792; the drops are heap (see REQUIRES_128)
    "snow_ground": (2048, 0, 0, 0, 0),  # b81 snow on the field: code only, the depth picture is the game's own
    "sportscenter_news": (space.SPORTSCENTER_NEWS_SIZE, 0, 0, 0, 0),  # b81 sportscenter: one fixed page (128 MB)
    "awards": (space.AWARDS_SIZE, 0, 0, 0, 0),  # b81 awards: the season vote and All-Pro team, one fixed page
    "franchise_ownership": (space.FRANCHISE_OWNERSHIP_SIZE, 0, 0, 0, 0),
    "injured_reserve": (6144, 0, 0, 0, 5312),  # Modern IR, franchise ownership checks and the 32-club IR store.
    "sim_outcomes": (space.SIM_OUTCOMES_SIZE, 0, 0, 0, 0),  # b81 game outcomes: one fixed page, with Simulated realism
    "team_building_pace": (space.TEAM_BUILDING_PACE_SIZE, 0, 0, 0, 0),  # b81 #45: team building's pace pages (fixed)
    # merge round 3 (sim-int-tail note b): fixed pages above the quarterback span that the model did not count.
    # Fixed-page owners never advance the pool cursor (nfl2k5_xbe_space.FIXED_PAGE_OWNERS), so no v3 or overflow
    # bytes: they cost only the pool extent up to their page (FIXED_PAGES below).
    "play_calling": (0, 0, 0, 0, space.PLAY_CALLING_STATE_SIZE),  # b81-playbooks: 0x154C000, with the CPU coaches
    "coach_pick": (0, space.COACH_PICK_SIZE, 0, 0, space.COACH_PICK_STATE_SIZE),  # b81-playbooks: with the play calling page
    "sim_int_tail": (0, 0, 0, 0, 0),        # b81 I40: the simulated interception roll, 0x1550000, with sim realism
    "injured_reserve_screen": (0, 0, 0, 0, space.IR_SCREEN_STATE_SIZE),  # b81 ir-screen: 0x1542000, with modern injured reserve
    "alt_fields": (0, 0, 0, 0, 0),          # b81 W3 stream-art: alternate field art, 0x1544000
    "captain_patches": (0, 0, 0, 0, 0),     # b81 W2 stream-art: captain patches, 0x1545000
    "equipment_pieces": (1152, 0, 0, 0, 0),  # b81 equipment: sleeves on one arm, white gloves, after the guardian cap (128 MB)
    "hair_pieces": (2048, 0, 0, 0, 0),  # b81 hair: draws the new hair models and headbands, after both (128 MB)
    "guardian_cap_nxt": (1024, 0, 0, 0, 0),  # b81 helmets: with the added player pieces (128 MB)
    "helmet_types": (704, 0, 0, 0, 0),  # b81 helmets: the SpeedFlex, after the hair pieces (128 MB)
    "super_bowl_patch": (768, 0, 0, 0, 0),  # b81: with the added player pieces, after every other owner (128 MB)
    "mynfl_captains": (0, 0, 0, 0, 0),      # b81 MyNFL captains, 0x154D000, with the captain patches
    "comp_picks": (0, 0, 0, 0, 0),          # b81 W1: compensatory picks, 0x1546000 (RX) + 0x1547000 (RW)
}

# Keep the calibrated release layout for comparisons against the actual RC executable.
BUILD_OWNER_BYTES = {**OWNER_BYTES, "backfield_cards": (space.BACKFIELD_REQUEST[2], 0, 0, 0, 0),
                     "sim_qb_injuries": (4 * PAGE, 0, 0, 0, 0),
                     "qb_room": (space.QB_ROOM_SIZE, 0, 0, 0, 0),  # b81 qb34: the fixed quarterback room pages
                     "cpu_trades": (space.CPU_TRADES_SIZE, 0, 0, 0, 0),  # b81 trades-all: the two fixed CPU trades pages
                     "gadget_reservation": (space.GADGET_REQUESTS[0][2], 0, space.GADGET_REQUESTS[1][2], 0, 0),
                     "pass_rush_stats": (
    0, pass_rush_stats.CODE_SIZE, pass_rush_stats.READ_ONLY_SIZE, 0, pass_rush_stats.DATA_SIZE),
                     "history_screen": (
    0, history_screen.CODE_SIZE, 0, history_screen.RO_SIZE, history_screen.DATA_SIZE)}

FRANCHISE_STATIC_BODY = 98_352 - 64    # without the 128 MB roster heap the franchise history body is XBE data
# the scale-out's own owners (counted only with the scale-out; the legacy layout carries the boot logo itself)
INFRASTRUCTURE = ("xbe_space_directory", "boot_logo", "moment_context")


def _modern(value):
    return value not in (None, False, "", "retail", 0)


# b81 game outcomes: one fixed page at space.SIM_OUTCOMES_VA (after the modern jersey numbers page)
LEGACY_REQUESTS["sim_outcomes"] = (("code", 4096, 4096),)
# b81 #45 (sim speed): seven fixed pages at space.TEAM_BUILDING_PACE_VA (the code page and the day state; after the
# simulated-outcomes page), with team building
LEGACY_REQUESTS["team_building_pace"] = (("code", space.TEAM_BUILDING_PACE_SIZE, 4096),)

# owner -> the plan fields that install it (any of them); INFRASTRUCTURE rides with any space owner
# b81 modern numbers: one fixed page at space.MODERN_NUMBERS_VA (after the CPU trades lane's two pages)
LEGACY_REQUESTS["modern_numbers"] = (("code", 4096, 4096),)
BUILD_OWNER_BYTES["modern_numbers"] = (space.MODERN_NUMBERS_SIZE, 0, 0, 0, 0)
# b81 CPU quarterbacks 2026: a late pool owner behind every other one (never at 64 MB)
BUILD_OWNER_BYTES["cpu_passer_rules"] = (0, 1600, 0, 0, 16)
BUILD_OWNER_BYTES["carrier_burst"] = (0, 144, 0, 0, 0)  # b81: the computer's ball carrier's sprint limit, likewise
BUILD_OWNER_BYTES["person_runs"] = (0, 384, 0, 0, 0)  # b81: easier running for a person, likewise
# b82 Majestic 13 (HANDOFF_B82 7c): the venue's own light rig, code and its three tables in one late pool owner
BUILD_OWNER_BYTES["super_bowl_sites"] = (0, 1824, 0, 0, 0)  # b81: franchise Super Bowls LXVI to LXX (128 MB)
BUILD_OWNER_BYTES["majestic13_rig"] = (0, majestic_rig.CODE_SIZE, 0, 0, 0)
BUILD_OWNER_BYTES["practice_places"] = (0, practice_places.CODE_SIZE, 0, 0, practice_places.STATE_SIZE)   # b81
BUILD_OWNER_BYTES["practice_club_lock"] = (0, practice_club_lock.CODE_SIZE, 0, 0, 0)   # b81
BUILD_OWNER_BYTES["two_minute_drill"] = (0, two_minute_drill.CODE_SIZE, 0, 0, two_minute_drill.STATE_SIZE)   # b81
for _piece in broadcast_look.PIECES:   # b81: the broadcast look, a late pool owner each
    BUILD_OWNER_BYTES[_piece] = (0, *(sum(row[2] for row in broadcast_look.requests(_piece) if row[1] == kind)
                                      for kind in ("code",)), 0, 0,
                                 sum(row[2] for row in broadcast_look.requests(_piece) if row[1] == "data"))
for _area in menu_areas.AREAS:   # b82: the areas of the menus, likewise
    if _area.program:
        BUILD_OWNER_BYTES[_area.key] = (0, sum(row[2] for row in _area.module.REQUESTS if row[1] == "code"), 0,
                                        sum(row[2] for row in _area.module.REQUESTS if row[1] == "read_only"),
                                        sum(row[2] for row in _area.module.REQUESTS if row[1] == "data"))
BUILD_OWNER_BYTES["new_league"] = (0, new_league.CODE_SIZE, 0, 0, new_league.STATE_SIZE)   # b82

OWNER_FIELDS = {
    "sim_qb_injuries": ("sim_qb_injuries",),
    "backfield_cards": ("backfield_cards",),
    "gadget_reservation": ("backfield_cards",),
    "history_screen": ("history_screen",), "player_progress_screen": ("player_progress",), "my_career": ("my_career",),
    "my_career_m3": ("my_career",), "roster_arena_growth": ("reserves_16", "created_teams_extra", "roster_capacity"),
    "pass_rush_stats": ("pass_rush_stats",), "star_career": ("star_career",), "defensive_try_stats": ("defensive_try",),
    "defensive_try": ("defensive_try",), "scorebug_runtime": ("scorebug_runtime",), "champions": ("honors_page",),
    "honors": ("honors_page",), "coach_ai": ("coach_ai",), "practice_squad_screen": ("practice_squad_screen", "reserves_16"),
    "anniversary_kickoff": ("dynamic_kickoff",), "era_rules": ("espn25_era_rules",), "music_playlist": ("music_shuffle",),
    "momentum": ("momentum", "momentum_contact", "momentum_collisions"), "qb_spy": ("qb_spy",),
    "calendar": ("calendar_engine",), "espn25_more_moments": ("espn25_more_moments",),
    "moment_coaches": ("espn25_more_moments",), "standings_records": ("standings_records",),
    "deep_zone": ("deep_zone_facing", "deep_zone_bail"), "moment_venues": ("espn25_named_previews",),
    "franchise_autosave": ("franchise_autosave",), "cpu_money_downs": ("cpu_money_downs", "coach_ai"),
    "cpu_third_down": ("cpu_money_downs", "coach_ai"), "cpu_money_downs_late": ("cpu_money_downs_modern2",),
    "cpu_money_downs_late_state": ("cpu_money_downs_modern2",), "stock_books": ("historic_stock_books",),
    "weekly_prep": ("weekly_prep", "weekly_prep_cpu", "weekly_prep_remember"), "k128": ("k128_memory",),
    "cpu_qb_reads": ("cpu_qb_zone_windows", "cpu_qb_recheck", "cpu_qb_tiers"), "abilities_runtime": ("abilities",),
    "historic_teams_quick_game": ("historic_teams_quick_game",), "audible_legend": ("audible_legend",),
    "camera": ("camera",), "cpu_clock2": ("cpu_clock2",), "accelerated_clock": ("accelerated_clock",),
    "formation_art_spacing": ("play_art_routes",), "play_art_routes": ("play_art_routes",),
    "sim_realism": ("sim_realism",), "hair_styles": ("hair_styles",),
    "franchise_edit_player": ("franchise_edit_player",), "coverage_trail": ("coverage_trail", "coverage_hitch_brake"),
    "screen_hooks": ("screen_hooks",), "sim_rb_injuries": ("sim_rb_injuries",), "team_number_scale": ("team_number_scale",), "helmet_side_numbers": ("helmet_side_numbers",),
    "guardian_cap_nxt": ("guardian_caps_2026",),
    "super_bowl_patch": ("super_bowl_patches",),
    "classic_crowd": ("classic_crowd",), "stadium_sound": ("stadium_sounds",), "practice_places": ("practice_places",),
    "two_minute_drill": ("two_minute_drill",),
    "rain_snow": ("rain_snow",), "snow_ground": ("snow_ground",),
    "play_call_look": ("play_call_look",), "last_play_look": ("last_play_look",),   # b81 broadcast look
    "pause_menu_look": ("pause_menu_look",), "field_art_look": ("field_art_look",), "field_message_look": ("field_message_look",),
    "player_marker_look": ("player_marker_look",),
    "audible_panel_look": ("audible_panel_look",),
    "menu_look": ("menu_look", "main_menu_film"), **{_area.key: (_area.key,) for _area in menu_areas.AREAS if _area.program},   # b82
    "draft_clock": ("franchise_draft_clock",), "weekly_progression": ("weekly_progression",),
    "clock_led": ("modern_clock_led",), "coin_defer": ("coin_defer",), "qb_accuracy": ("qb_accuracy",),
    "letter_grades": ("letter_grades",), "letter_grades_progress": ("letter_grades",),
    "decided_clock": ("decided_clock",), "pass_protection": ("pass_protection",), "protection_calls": ("protection_calls",),
    "classic_teams": ("classic_teams",), "module_loader": ("module_loader",), "cpu_passer_iq": ("cpu_passer_iq",),
    "cpu_passer_rules": ("cpu_passer_rules",), "carrier_burst": ("cpu_return_burst", "cpu_catch_burst", "cpu_run_burst"), "person_runs": ("easier_running",),
    "db_ball_play": ("db_ball_play",), "sim_cb_tackles": ("sim_cb_tackles",), "return_coverage": ("return_coverage",),
    "ball_carrier_ai": ("cpu_ball_carriers",), "scramble_tuning": ("scramble_tuning",), "run_blocking": ("run_blocking",),
    "cpu_scrambles": ("cpu_scrambles",), "force_out": ("modern_force_out",), "front_office_delegation": ("front_office_delegation",), "roster_storage": ("all_stadiums",),
    "zone_drop": ("zone_drop_cap",), "star_retention": ("star_retention",), "practice_injuries": ("practice_injuries",),
    "contract_college_guard": ("contract_college_guard",), "coverage_slider": ("coverage_slider",),
    "franchise_footer": ("franchise_history",), "coach_carousel": ("coach_carousel",),
    "runner_vision": ("cpu_runner_vision",), "dive_window": ("db_dive_window",), "catch_snap_limit": ("catch_snap_limit",),
    "speed_threshold": ("speed_threshold",), "scramble_blocking": ("scramble_blocking",),
    "line_play": ("charged_rush", "line_reach"),   # b81: one owner, either option installs it
    "rookie_caps": ("rookie_caps",),  # b81
    "new_league": ("new_league_settings",),  # b82
    "read_option_runtime": ("read_option_runtime",), "playbook_pair": ("playbook_pair",), "senior_bowl": ("senior_bowl",),
    "franchise_2026": ("franchise_2026_rules",), "dynamic_kickoff_relocated": ("kickoff_relocated",),
    "guardian_overlay": ("guardian_overlay",), "human_tap_burst_spill": ("abilities",),
    "injured_reserve": ("modern_injured_reserve",),   # b780 IR1 (the Pro Bowl guard alone is in place: no bytes)
    "team_ratings_spill": ("team_ratings",), "preseason_warning": ("franchise_economy",),
    # small owners the build adds from other options on a disc image (mod_build _widescreen_menus_wanted,
    # _period_goalposts_wanted, _team_logo_swap_wanted; the economy's preseason warning flag)
    "widescreen_menus": ("widescreen",), "period_goalposts": ("modern_goalposts",),
    "team_logo_swap": ("modern_practice_field_team_logo",),
    # the roster edits' own XBE steps: draft-pick ownership and H-back role labels install directory spills that
    # always take the scale-out (nfl2k5_draft_picks / nfl2k5_hback apply with scaleout=True)
    "draft_picks_spill": ("roster_draft_pick_ownership",), "hback_spill": ("roster_hback_roles",),
}
# the plan fields that need the scale-out sections (nfl2k5_throw_tuning._xbe_space_adapter)
SCALEOUT_FIELDS = ("camera", "franchise_autosave", "weekly_prep", "weekly_prep_cpu", "weekly_prep_remember", "coach_ai",
                   "playbook_pair", "deep_zone_facing", "deep_zone_bail", "momentum_collisions", "accelerated_clock",
                   "coin_defer", "decided_clock", "cpu_scrambles", "sim_rb_injuries", "sim_realism", "coach_carousel",
                   "standings_records", "history_screen", "franchise_history", "speed_threshold", "cpu_clock2",
                   "cpu_runner_vision", "catch_snap_limit", "scramble_blocking", "audible_legend", "team_ratings",
                   "roster_draft_pick_ownership", "roster_hback_roles", "modern_injured_reserve", "backfield_cards",
                   "cpu_passer_rules", "cpu_return_burst", "cpu_catch_burst", "cpu_run_burst", "easier_running", "charged_rush", "line_reach",
                   "rookie_caps", "new_league_settings",
                   "rain_snow", "snow_ground")  # b81 weather

# --- disc resources the options add to the main heap (inventory of the RC disc against retail, decoded charges) ------
RESOURCE_BYTES = {
    # b81 rain and snow: the drops of a snow game at full strength, 6,995 of them, three corners of 4 bytes each (rain
    # 3,800; computed, not measured in the game). Counted in every plan with the option: any outdoor game may have snow.
    "rain_snow": 84_096,
    # b81-seamen: + the classic Seamen's panel sbSEh0 (5,280 B -> 5,376 B of heap), appended with every sprite scorebug
    # (nfl2k5_scorebug_sprite.appendix loops over CLASSIC_PANELS): 35 TXTR, sprite.appendix(...)["native_heap_bytes"]
    "scorebug_runtime": 337_920,   # gamedata.iff: 35 appended TXTR and the grown HUD scene (BK: 331,264 + 1,280 + 5,376)
    "scorebug": 67_584,            # global.iff: five appended TXTR (the HUD fonts; attribution INFERRED)
    # b81 helmet-sides: the growth also carries helmet number set E (hi_head +2,176, lo_body +2,560; receipt of
    # nfl2k5_hair_styles.grow_scene on the USA scenes)
    # b81 I35 (d3eb953b1, hair tops): long_flow and mullet also draw the locs scalp top (TOP_OF_MESH): hi_head +768
    "hair_styles": 90_240,         # global.iff: hi_head +29,440, lo_body +12,416, nine 64x64 hair textures 48,384
    "kick_meter_2026": 6_784,      # gamedata.iff: the kick meter FONT
}
#: what the measured RC disc (ANCHOR) carried where it differs from today's charge: its hair growth had no set E
#: and the legacy scalp tops (LEGACY_TOP_OF_MESH)
#: (and its scorebug appendix had 34 TXTR: no Seamen panel)
ANCHOR_RESOURCE_BYTES = {"hair_styles": 84_736, "scorebug_runtime": 332_544}

# --- the roster block ---------------------------------------------------------------------------------------------------
ROSTER_RETAIL = 0x91000 + 0x80       # 594,048 B in the main heap (BK, K1 lab)
ROSTER_GROWN = 0x92000 + 0x80        # 16 reserves or two extra created teams
ROSTER_CAPACITY = 0xCA000 + 0x80     # the capacity arena (4,096 records) the pack's roster edits ask for

# --- stadiums and kits (every bundle of the RC disc and of retail; largest of the nine time/weather variants) --------
# venue: (2026 name, RC charge, retail charge, the field that changes it in the RC)
VENUES = {
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,617,664 B against 1,555,328 B in beta 80
    "s00": ("State Farm Stadium", 2_759_040, 2_643_328, "modern_state_farm"),
    # b81 stream-stadium: the model's decoded scene grew by 147,072 B (the towers' outlines, facades and landmark tops;
    # 1,708,544 B decoded against retail's 1,742,720 B), still under retail
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,788,416 B against 1,708,544 B in beta 80
    "s01": ("Mercedes-Benz Stadium", 2_786_944, 2_619_008, "modern_mercedes_benz"),
    "s02": ("M&T Bank Stadium", 2_806_016, 2_808_832, "modern_venues_2026"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,829,120 B against 1,518,208 B in beta 80
    "s03": ("Highmark Stadium", 2_841_728, 2_726_400, "modern_highmark"),
    "s04": ("Bank of America Stadium", 2_667_392, 2_676_224, "modern_venues_2026"),
    "s05": ("Soldier Field", 2_692_992, 2_692_992, "modern_venues_2026"),
    "s06": ("Paycor Stadium", 2_672_384, 2_681_600, "modern_venues_2026"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,788,672 B against 1,511,424 B in beta 80 (77 KB of it the ring of
    # honour with all its names)
    "s07": ("AT&T Stadium", 2_810_880, 2_533_888, "modern_att"),
    "s08": ("Empower Field at Mile High", 2_627_712, 2_551_552, "modern_venues_2026"),
    "s09": ("Ford Field", 2_787_968, 2_655_232, "modern_venues_2026"),
    "s10": ("Lambeau Field", 2_672_512, 2_672_512, "modern_lambeau"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,829,632 B against 1,511,680 B in beta 80
    "s11": ("Lucas Oil Stadium", 2_839_808, 2_535_680, "modern_lucas_oil"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,413,888 B against 1,212,672 B in beta 80
    "s12": ("EverBank Stadium", 2_640_768, 2_718_720, "modern_everbank"),
    "s13": ("GEHA Field at Arrowhead", 2_524_672, 2_536_064, "modern_venues_2026"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,615,872 B against 1,328,256 B in beta 80
    "s14": ("Hard Rock Stadium", 2_723_328, 2_705_792, "modern_hard_rock"),
    # b81 stream-stadium: the rebuilt interior, its real pictures and the plaza add 151,680 B to the decoded scene
    # (1,856,896 B against 1,705,216 B in beta 80); still under the RC's largest venue (s37); the fans on the table
    # terraces (late_sign_terrace) add 3,200 B
    "s15": ("U.S. Bank Stadium", 2_735_232, 2_523_136, "modern_usbank"),
    "s16": ("Gillette Stadium", 2_151_552, 2_731_008, "modern_gillette"),
    "s17": ("Caesars Superdome", 2_743_680, 2_758_656, "modern_venues_2026"),
    "s18": ("MetLife Stadium (Giants)", 2_723_328, 2_735_232, "modern_metlife"),
    "s19": ("MetLife Stadium (Jets)", 2_697_600, 2_806_400, "modern_metlife_model"),
    # b81 stream-stadium: the measured bowl and window pictures add 45,184 B to the decoded scene (1,492,864 B against 1,447,680 B in beta 80)
    "s20": ("Allegiant Stadium", 2_815_488, 2_701_952, "modern_allegiant"),
    "s21": ("Lincoln Financial Field", 2_743_168, 2_752_896, "modern_venues_2026"),
    "s22": ("Acrisure Stadium", 2_801_536, 2_726_400, "modern_venues_2026"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,680,384 B against 1,705,216 B in beta 80
    "s23": ("SoFi Stadium (Rams)", 2_694_016, 2_592_384, "modern_sofi"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,471,872 B against 1,496,832 B in beta 80
    "s24": ("SoFi Stadium (Chargers)", 2_693_632, 2_709_760, "modern_sofi"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,577,984 B against 1,293,952 B in beta 80
    "s25": ("Levi's Stadium", 2_774_528, 2_678_912, "modern_levis"),
    "s26": ("Lumen Field", 2_710_400, 2_720_640, "modern_venues_2026"),
    "s27": ("Raymond James Stadium", 2_724_480, 2_737_152, "modern_venues_2026"),
    "s28": ("Nissan Stadium", 2_680_576, 2_680_576, "modern_venues_2026"),
    "s29": ("Northwest Stadium", 2_686_208, 2_695_936, "modern_venues_2026"),
    "s30": ("Huntington Bank Field", 2_727_168, 2_594_688, "modern_venues_2026"),
    "s31": ("venue s31", 2_628_480, 2_628_480, "modern_venues_2026"),
    "s36": ("venue s36", 2_606_592, 2_606_592, None),
    "s37": ("NRG Stadium", 2_853_888, 2_727_936, "modern_venues_2026"),
    "s39": ("venue s39", 2_667_392, 2_667_392, "modern_venues_2026"),
    # b81 stream-stadium: rebuilt from photographs, decoded scene 1,393,536 B against 1,418,240 B in beta 80
    "s40": ("SoFi Stadium (event)", 2_487_040, 2_468_864, "modern_sofi"),
    "s41": ("venue s41", 2_481_152, 2_481_152, None), "s42": ("venue s42", 2_487_040, 2_487_040, None),
    "s43": ("venue s43", 2_532_480, 2_532_480, None), "s44": ("venue s44", 2_514_944, 2_514_944, None),
    "s45": ("venue s45", 2_534_528, 2_534_528, None),
    # b82: Majestic 13's own nine bundles (nfl2k5_majestic13_venue; the afternoon dry bundle is the largest: day
    # 2,801,920, night 2,758,656). Without the option the disc has no s49 venue, so it charges nothing.
    "s49": ("Majestic 13", 2_828_672, 0, "majestic13"),
}
PRACTICE_VENUE = ("s32", 1_855_488, 2_091_520, "modern_practice_field")   # practice only; no pregame intro
KIT = 2_729_728                  # every retail kit package, and the RC's primaries
# the RC's larger kit packages: BAL style 1 (a 2026 alternate) and the CHI, CLE and WAS sets; the CPU always wears
# style 0, a player can pick any offered style (nfl2k5_uniform_slots)
KITS_RETAIL = {"03h4": 2_770_688, "03a4": 2_770_688, "24h5": 2_770_688, "24a5": 2_770_688}
KITS_RC = {**KITS_RETAIL, "02h1": 2_859_648, "02a1": 2_859_648, "05h0": 2_740_736, "05a0": 2_740_736,
           "05h4": 2_740_736, "05a4": 2_740_736, "29a0": 2_740_736, "30h0": 2_740_736, "30a0": 2_740_736,
           "30h4": 2_740_736, "30a4": 2_740_736}
TEAMS = tuple(range(31)) + (37,)  # kit and venue numbers of the 32 clubs (s37 / 37: Houston)
# b780 m64kits: BAL style 1 in the RC is the composed Anniversary era kit (nfl2k5_era_kits G3, 2008-2025). Its donor is
# the Ravens' historic spare style, which the historic team styles step makes only with ESPN Anniversary more moments;
# without it the step leaves the slot's retail package (ship10's 64 MB disc 9c85db35: 02H1/02A1 donor_absent, retail
# size). The heavier charge counts only when the plan composes the kit.
ERA_KIT_NEEDS = {"02h1": "espn25_more_moments", "02a1": "espn25_more_moments"}
ANCHOR_VENUE_CHARGE = 2_806_016  # s02ad in the RC (the anchor's own bundle)

# --- the SOFTDRINK 2K28 v0.9 pack plan the anchor was measured on (experimental preset + recipe_v09 overrides) ------
RC_ON = frozenset("""
abilities abilities_charge_stars_only abilities_lock_speedster abilities_right_stick_stars_only accelerated_clock
alien_prospect all_stadiums arc_by_distance audible_legend calendar_engine camera catch_slider chop_block_toggle
classic_teams coach_ai coach_career_fix coin_defer contract_college_guard coverage_hitch_brake coverage_slider
coverage_trail cpu_ball_carriers cpu_clock2 cpu_passer_iq cpu_qb_recheck cpu_qb_tiers cpu_qb_zone_windows crib_reclaim
crib_trophy_room db_ball_play decided_clock deep_zone_bail deep_zone_facing defensive_try depth_chart_rows depth_locks
depth_roles draft_ai dynamic_kickoff edge_rename elbow_options espn25_era_rules espn25_more_moments
espn25_named_previews espn25_rosters espn_marks_2026 espn_wipes_boards_2026 franchise_autosave franchise_draft_clock
franchise_economy franchise_edit_player franchise_practice hair_styles historic_rosters_2026 historic_stock_books
historic_teams_quick_game history_screen honors_page inbox_standings k128_memory k128_roster_heap kick_laces
kick_meter_2026 kick_rules kickoff_alignment letter_grades loader_wakeup_fix modern_allegiant modern_att
modern_board_kit modern_clock_led modern_coaches modern_color modern_everbank modern_everbank_construction modern_fans
modern_force_out modern_gillette modern_goalposts modern_hard_rock modern_helmets modern_highmark modern_levis
modern_lucas_oil modern_mercedes_benz modern_metlife modern_metlife_model modern_naming modern_officials
modern_practice_field modern_practice_field_team_logo modern_sofi modern_state_farm modern_surfaces modern_usbank
module_loader momentum_collisions momentum_contact music_shuffle music_unlock music_userlist my_career my_career_home
name_keyboard number_kerning option_defaults overtime pass_protection pass_rush_stats play_art_routes player_progress
player_progress_visible player_star position_pools position_row practice_injuries practice_squad practice_squad_screen
probowl_order progression protection_calls punter_holder qb_accuracy qb_spy quick_long_release rb_rename
realistic_flight resource_load_guard return_coverage returner_fix rookie_faces run_blocking scheme_labels scorebug
scorebug_runtime scramble_tuning screen_hooks season_2026 season_cap sim_cb_tackles sim_rb_injuries sim_realism
sim_stats sportscenter_lineup standings_records star_career star_retention team_column team_names_2026 team_ratings
team_sleeves the1wam_lineman_rating throw trophy_room weather_haze weekly_prep weekly_prep_cpu weekly_prep_remember
weekly_progression widescreen xemu_display_list_fix zone_drop_cap""".split())
RC_VALUES = {"momentum": 50, "momentum_collision_level": 50, "cpu_money_downs": "modern2", "cpu_scrambles": "modern",
             "team_number_scale": {"13A0": 1.1, "13H0": 1.1}, "modern_venues_2026": "2026 venue art",
             "roster_capacity": True, "roster_draft_pick_ownership": True, "roster_hback_roles": True,
             # b81 game outcomes: the RC predates the simulated-outcomes page that now rides with sim_realism (a pseudo
             # field: a plan without it, a Studio build of this release, gets the page with Simulated season realism)
             "sim_outcomes_page": False}
RC_VALUES["modern_numbers"] = False   # b81 modern numbers: the v0.9 pack had none (its season_2026 would select it)
RC_VALUES["award_vote"] = False   # b81 awards: the v0.9 pack had no award vote (its honors page installs it from beta 81)
# b81 awards (review M1): the Studio's v0.9 update installs the award vote on the released v0.9 executable (honors.apply);
# its fixed page at 0x1531000 carries the v4 pool from 0x1520000 to 0x1532000: 73,728 bytes more file and boot-loaded
# image, measured on the released default.xbe (d78088f9). RC_VALUES above stays the measured anchor; v09_update_plan() is
# the pack as the update leaves it, which this model charges at least V09_UPDATE_GROWTH more.
# merge round 3: the RC predates the stream-art pages, compensatory picks and the interception roll (pseudo fields,
# as sim_outcomes_page: a plan without them, a Studio build of this release, gets each page where its step installs it)
RC_VALUES.update({"alt_fields_page": False, "captain_patches_page": False, "comp_picks_page": False,
                  "sim_int_tail_page": False, "injured_reserve_screen_page": False,
                  "super_bowl_sites_page": False,
                  "play_calling_page": False,   # b81-playbooks
                  "player_pieces": False})   # b81 helmets: the RC's player models had no added pieces
V09_UPDATE_VALUES = {"award_vote": True,
                     # the update's expected chain adds compensatory picks (128 MB scale-out) and, with sim realism,
                     # the interception roll (mod_build _comp_picks_upgrade, _sim_int_tail_with_realism)
                     "comp_picks_page": True, "sim_int_tail_page": True, "play_calling_page": True,
                     # b81 v09-update: every update adds modern jersey numbers (fixed page 0x1530000, below the award
                     # page, so no file growth)
                     "modern_numbers": True}
V09_UPDATE_GROWTH = 73_728

# Options a 64 MB build cannot have. A plan field, except roster_capacity: roster edits whose document asks for the
# capacity arena (free_agent_capacity; see roster_capacity_records).
REQUIRES_128 = {
    "sim_qb_injuries": "The updated simulated quarterback injuries and passing model require 128 MB.",
    "backfield_cards": "This option is available in the standard preset. The compact preset keeps the original display.",
    "gadget_play": "The gadget player is a SPECIAL depth chart row, which only the standard 128 MB preset installs.",
    "k128_memory": "It teaches the Xbox's 4627 kernel to use 128 MB at start-up. A 64 MB console has nothing to add, "
                   "hakuX has no real kernel to patch, and with the 128 MB start-up check the disc refuses to start "
                   "below 128 MB.",
    "k128_roster_heap": "It moves the roster into the memory above 64 MB, which a 64 MB machine does not have.",
    "k128_early": "It adds the upper 64 MB before the graphics memory is built: xemu at 128 MB only.",
    "roster_capacity": "These roster edits ask for the bigger roster (4,096 records, about 228 KB more), which the "
                       "build allows only with the 128 MB option. Use the retail-capacity roster edits.",
    "reserves_16": "The build pairs 16 reserves with the 128 MB start-up check: the lab's 64 MB bisect failed the "
                   "pregame intro with them.",
    "created_teams_extra": "The build pairs the extra created teams with the 128 MB start-up check: the lab's 64 MB "
                           "bisect failed the pregame intro with them.",
    "guardian_overlay": "Its main-heap cost needs the room the 128 MB roster heap frees; at 64 MB the pregame intro "
                        "failed in the lab.",
    "hires_pack": "2x textures cost 0.25 MB (one helmet) to 2.3 MB (both kits) per match; only K128's early form at "
                  "128 MB has that room.",
    "modern_injured_reserve": "Modern injured reserve keeps its code and its list of every club's injured players in "
                              "the extra executable sections (the scale-out), and the 64 MB profile is the legacy "
                              "layout, which has no room left for it. A 64 MB build keeps the 2004 injured reserve "
                              "(5 a club, season-ending) with the Pro Bowl guard.",
    # b81 modern numbers (review M1): its fixed page sits in the scale-out pool, which the 64 MB legacy layout has not
    "modern_numbers": "Modern jersey numbers keep their rules on a page of the extra executable sections (the "
                      "scale-out), and the 64 MB profile is the legacy layout, which has no room left for it. A 64 MB "
                      "build keeps the game's own jersey numbers.",
    # b81 #43: two fixed pages at the top of the scale-out pool. Mapping the pool up to
    # them costs a 64 MB build about 356 KB at NRG Stadium (s37), more than it has; v0.9's 64 MB build had neither.
    "helmet_side_numbers": "Helmet side numbers keep their code on a fixed page at the top of the extra executable "
                           "sections, and a 64 MB build has no room to map the sections up to it. A 64 MB build keeps "
                           "the original helmets.",
    "stadium_sounds": "Real stadium sounds keep their code on a fixed page at the top of the extra executable sections, "
                      "and a 64 MB build has no room to map the sections up to it. A 64 MB build keeps the game's own "
                      "stadium music and crowd.",
    "guardian_caps_2026": "Guardian Caps are added to the model of every player on the field, about 0.8 MB of main "
                          "memory. A 64 MB build has no room for that and keeps the original helmets.",
    "two_minute_drill": "The 2-Minute Drill keeps its code in the extra executable sections of the 128 MB build.",
    "new_league_settings": "The Existing Injuries setting keeps its code in the extra executable sections of the 128 MB build. On "
                           "a 64 MB build a new MyNFL starts with the roster's injuries, and Auto Save starts Off.",
    "trade_slots": "Trades with six pieces a side keep their code in the extra executable sections, and their page is the new "
                   "player tables' of the 128 MB build. A 64 MB build keeps the original three a side.",
    **{piece: broadcast_look.LEFT_OUT_64 for piece in broadcast_look.PIECES},   # b81
    **{_key: menu_areas.LEFT_OUT_64 for _key in (*(_area.key for _area in menu_areas.AREAS), "main_menu_film")},   # b82
    "practice_places": "The indoor practice hall and the rain keep their code in the extra executable sections of the "
                       "128 MB build. A 64 MB build keeps practice outdoors in dry weather.",
    "super_bowl_patches": "The Super Bowl logos and their shapes on the jerseys take about 0.6 MB of main memory. A 64 MB "
                          "build has no room for that and shows no patch.",
    "rain_snow": "Finer rain and snow keep their code in the extra executable sections and take up to 82 KB for the drops "
                 "in a rain or snow game, which a 64 MB build has no room for. A 64 MB build keeps the original rain and snow.",
    "snow_ground": "Snow that builds up on the field keeps its code in the extra executable sections, which a 64 MB build has no "
                   "room for. A 64 MB build keeps the original snow on the field.",
    "classic_crowd": "The classic Seamen's crowd keeps its code on a fixed page at the top of the extra executable "
                     "sections, and a 64 MB build has no room to map the sections up to it. A 64 MB build keeps the "
                     "stadium's own crowd.",
    # b81 #45 re-review (REVIEW_45 F1): with the sim-speed pace, team building keeps seven resident pages
    # (0x1535000..0x153BFFF) at the top of the scale-out pool; a 64 MB build has neither the room nor an open image.
    "team_building": "CPU team building keeps its code and its resident tables on seven pages at the top of the extra "
                     "executable sections, which a 64 MB build has no room to map. A 64 MB build has the repaired draft, but "
                     "its computer teams do not draft and sign for their own weakest positions.",
    "cpu_return_burst": "The sprint limit for the computer's ball carrier sits behind the 2026 quarterback rules on the 128 MB "
                        "build's code pages. A 64 MB build keeps the original sprint.",
    "cpu_catch_burst": "The sprint limit for the computer's ball carrier sits behind the 2026 quarterback rules on the 128 MB "
                       "build's code pages. A 64 MB build keeps the original sprint.",
    "cpu_run_burst": "The sprint limit for the computer's ball carrier sits behind the 2026 quarterback rules on the 128 MB "
                     "build's code pages. A 64 MB build keeps the original sprint.",
    "easier_running": "Easier running for you sits behind the 2026 quarterback rules on the 128 MB build's code pages. A 64 MB "
                      "build keeps the run blocking of beta 80.",
    "charged_rush": "The line play code sits behind the 2026 quarterback rules on the 128 MB build's code pages, which take "
                    "about 200 KB more. A 64 MB build keeps the original charged rush.",
    "line_reach": "The line play code sits behind the 2026 quarterback rules on the 128 MB build's code pages, which take "
                  "about 200 KB more. A 64 MB build keeps the original pass blocking.",
    "rookie_caps": "The rookie rating caps sit behind the 2026 quarterback rules on the 128 MB build's code pages, which "
                   "take about 200 KB more. A 64 MB build leaves rookie ratings without caps.",
    "cpu_passer_rules": "The 2026 quarterback rules need about 1.6 KB more code than the 64 MB build's code pages have left. A "
                        "64 MB build keeps the CPU quarterbacks of beta 80.",
    "franchise_history": "Live franchise history stores its 96 KB record body in the upper 64 MB memory heap and keeps "
                         "its capture code in the extra executable sections. A 64 MB build has no room for either.",
    # merge round 3 (12/7): stream-franchise I18's 832-byte owner no longer fits the 64 MB legacy layout's two code
    # pages, so it would force the scale-out layout: +200,704 resident bytes, and the v0.9/v0.10 64 MB recipes went from
    # 31,680 B spare to 169,024 B over at NRG Stadium (s37). 64 MB stays the v0.9 feature set (11/18).
    "front_office_delegation": "Letting the Front Office handle signings adds a small owner that no longer fits the 64 MB "
                               "build's own code pages, and the larger layout it would need does not fit in 64 MB. A 64 MB "
                               "build keeps the game's own Front Office handling.",
}

# A field and the sub-options that only matter with it; a suggestion turns the whole group off.
GROUPS = {"momentum": ("momentum_contact", "momentum_collisions"), "weekly_prep": ("weekly_prep_cpu", "weekly_prep_remember"),
          "deep_zone_facing": ("deep_zone_bail",), "cpu_qb_zone_windows": ("cpu_qb_recheck", "cpu_qb_tiers"),
          "coverage_trail": ("coverage_hitch_brake",), "my_career": ("my_career_home",),
          "player_progress": ("player_progress_visible",), "scorebug": ("scorebug_runtime",)}
# b780 m64prof: each value is the BuildPlan's own off value (the build refuses None for modern_venues_2026 and
# team_number_scale: "Jersey number sizes must be an object of kit: scale").
OFF_VALUES = {"cpu_money_downs": "retail", "sim_qb_injuries": None, "cpu_scrambles": "retail", "momentum": 0, "created_teams_extra": 0,
              "speed_threshold": 0, "modern_venues_2026": "", "team_number_scale": {}, "momentum_collision_level": 0}


def off_value(field: str):
    """The value that turns ``field`` off in a BuildPlan (a fresh copy for a mutable one)."""
    value = OFF_VALUES.get(field, False)
    return dict(value) if isinstance(value, dict) else value
# these never become suggestions: they cost room when off (the on-demand loader) or are required off already
NOT_SUGGESTED = frozenset(("module_loader", "resource_load_guard")) | frozenset(REQUIRES_128)


def rc_plan() -> dict:
    """The v0.9 pack's effective options (what the anchor measured), as a flat {field: value} dict."""
    return {**{f: True for f in RC_ON}, **RC_VALUES}


def v09_update_plan() -> dict:
    """The v0.9 pack as the Studio's v0.9 update leaves it (b81: plus the award vote's fixed page)."""
    return {**rc_plan(), **V09_UPDATE_VALUES}


_ROSTER_CACHE: dict = {}


def roster_edits_summary(path) -> dict:
    """What a roster-edits document asks of memory: {"capacity_records": free_agent_capacity records (0: retail
    capacity, as mod_build reads it), "draft_pick_ownership": bool, "hback_roles": bool} (both XBE steps take the
    scale-out). Read once per file version."""
    empty = {"capacity_records": 0, "draft_pick_ownership": False, "hback_roles": False}
    if not path:
        return dict(empty)
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return dict(empty)
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _ROSTER_CACHE:
        got = dict(empty)
        try:
            with open(path, encoding="utf-8-sig") as handle:   # b780-uxfix: a Notepad BOM is fine
                document = json.load(handle)
            if isinstance(document, dict):
                request = document.get("free_agent_capacity")
                value = request.get("records", 0) if isinstance(request, dict) else 0
                got["capacity_records"] = value if type(value) is int and value > 0 else 0
                got["draft_pick_ownership"] = document.get("draft_pick_ownership") is not None
                got["hback_roles"] = document.get("hback_roles") is not None
        except (OSError, ValueError):
            pass
        _ROSTER_CACHE[key] = got
    return dict(_ROSTER_CACHE[key])


def roster_capacity_records(path) -> int:
    """Records a roster-edits document's free_agent_capacity asks for (0: retail capacity), as mod_build reads it."""
    return roster_edits_summary(path)["capacity_records"]


def _preset(name) -> dict:
    if not name:
        return {}
    try:
        from . import mod_build
    except ImportError:
        return {}
    return dict(mod_build.PRESETS.get(name, {}))


def options(plan=None) -> dict:
    """A BuildPlan, a recipe ({"preset", "overrides"}) or a flat {field: value} dict as one flat dict; None: the pack."""
    if plan is None:
        return rc_plan()
    if is_dataclass(plan) and not isinstance(plan, type):
        out = {f.name: getattr(plan, f.name) for f in _dc_fields(plan)}
        out.setdefault("sportscenter_news", True)
    elif isinstance(plan, dict):
        if isinstance(plan.get("overrides"), dict):
            out = _preset(plan.get("preset"))
            out.update(plan["overrides"])
            out.setdefault("sportscenter_news", True)
        else:
            out = dict(plan)
    else:
        raise TypeError("plan must be a BuildPlan, a recipe dict or a {field: value} dict")
    if not {"roster_capacity", "roster_draft_pick_ownership", "roster_hback_roles"} <= set(out):
        summary = roster_edits_summary(out.get("roster_edits"))
        out.setdefault("roster_capacity", summary["capacity_records"] > 0)
        out.setdefault("roster_draft_pick_ownership", summary["draft_pick_ownership"])
        out.setdefault("roster_hback_roles", summary["hback_roles"])
    return out


def on(opts: dict, field: str) -> bool:
    value = opts.get(field)
    if field == "cpu_money_downs_modern2":
        return opts.get("cpu_money_downs") == "modern2"
    if field == "cpu_scrambles":
        return value == "modern"
    if field == "cpu_money_downs":
        return value not in (None, "", "retail")
    if field == "momentum":
        return type(value) in (int, float) and value > 0
    if field == "momentum_collisions":
        return bool(value) and bool(opts.get("momentum_collision_level"))
    return bool(value) and value != "retail"


def forced_off(plan=None, target_mb: int = 64) -> list:
    """The fields on in the plan that the target cannot have (REQUIRES_128 at 64 MB; nothing at 128 MB)."""
    _target(target_mb)
    opts = options(plan)
    return [f for f in REQUIRES_128 if target_mb == 64 and on(opts, f)]


def _target(target_mb):
    if target_mb not in TARGETS:
        raise ValueError("target_mb must be 64 or 128")


def _turn_off(opts: dict, fields) -> dict:
    out = dict(opts)
    for f in fields:
        out[f] = off_value(f)
    return out


def _roster_heap(opts, target_mb) -> bool:
    return target_mb == 128 and on(opts, "k128_memory") and on(opts, "k128_roster_heap")


def owners(opts: dict, target_mb: int = 64) -> list:
    out = [o for o, fs in OWNER_FIELDS.items() if any(on(opts, f) for f in fs)]
    if target_mb == 128 and (on(opts, "injured_reserve_guard") or on(opts, "modern_injured_reserve")):
        out.append("franchise_ownership")
    from .nfl2k5_build_settings import qb_room_level, qb_room_needs_met  # b81 qb34
    from . import nfl2k5_qb_room as room
    # The floor whenever quarterback injuries are above zero (project rule); piece 3's handed-over bits where
    # named or where their needs are in the plan (DESIGN_CHANGES C1).
    injuries = (opts.get("sim_qb_injuries") == "realistic"
                or (opts.get("sim_qb_injuries") == "custom" and opts.get("sim_qb_injury_rate", 0.310) > 0))
    piece3 = (room.REALISTIC_STAGES & room.PIECE3_BITS
              and qb_room_level(opts.get("qb_room"), opts.get("sim_qb_injuries")) == "realistic"
              and (opts.get("qb_room") is not None or (target_mb == 128 and qb_room_needs_met(opts.get))))
    if (target_mb == 128 and injuries) or piece3:
        out.append("qb_room")
    value = opts.get("modern_numbers")   # b81 modern numbers: None follows season_2026; True or "modern" installs it
    if target_mb == 128 and (value in (True, "modern") or (value is None and on(opts, "season_2026"))):
        out.append("modern_numbers")
    # b81 trades-all (R6): computer trades' two fixed pages where the plan installs them: named Realistic, or unnamed with
    # the quarterback trades wanted (injuries above zero with the room's who-starts rules), and their needs in the plan
    # (a full build adds the floor's economy, practice squad and modern IR whenever injuries are above zero).
    from .nfl2k5_build_settings import cpu_trades_needs_met
    named = opts.get("cpu_trades")
    wanted = (injuries and qb_room_level(opts.get("qb_room"), opts.get("sim_qb_injuries")) == "realistic"
              and (opts.get("qb_room") is not None or not room.REALISTIC_STAGES & room.PIECE3_BITS
                   or qb_room_needs_met(opts.get)))
    floor = ("franchise_economy", "practice_squad", "modern_injured_reserve") if injuries else ()
    if (target_mb == 128 and (named == "realistic" or (named is None and wanted))
            and cpu_trades_needs_met(lambda name: name in floor or opts.get(name))):
        out.append("cpu_trades")
    # b81 sportscenter: this release's builder installs SportsCenter news on every 128 MB scale-out build with the 2026
    # season or modern injured reserve (mod_build._apply_sportscenter_news; no option of its own). options() marks a
    # BuildPlan or a recipe with "sportscenter_news"; a flat {field: value} dict is a measured build's effective options
    # (the RC and v0.8 anchors had no news page) and counts it only when it says so.
    if (target_mb == 128 and on(opts, "sportscenter_news")
            and (on(opts, "season_2026") or on(opts, "modern_injured_reserve"))
            and any(on(opts, f) for f in SCALEOUT_FIELDS)):
        out.append("sportscenter_news")
    # b81 club lock: rides with the franchise Practice row on this release's 128 MB scale-out builds, told the same way
    if (target_mb == 128 and on(opts, "sportscenter_news") and on(opts, "franchise_practice")
            and any(on(opts, f) for f in SCALEOUT_FIELDS)):
        out.append("practice_club_lock")
    # b81 awards: the award vote's fixed page rides with the honors page (None follows it); the v0.9 pack had none
    value = opts.get("award_vote")
    if value is True or (value is None and on(opts, "honors_page")):
        out.append("awards")
    # b81 game outcomes: the simulated-outcomes page rides with Simulated season realism (not on the v0.9 RC or v0.8,
    # whose anchors predate it: their plans carry sim_outcomes_page False)
    if on(opts, "sim_realism") and opts.get("sim_outcomes_page", True) is not False:
        out.append("sim_outcomes")
    # b81 #45 (sim speed): team building's pace page rides with CPU team building (the v0.9 RC and v0.8 had neither)
    if on(opts, "team_building"):
        out.append("team_building_pace")
    # merge round 3 (sim-int-tail note b): the pages mod_build installs without an owner field of their own.
    # The interception roll rides with Simulated season realism (mod_build._sim_int_tail_with_realism, any memory size);
    # alternate field art and captain patches with the 2026 season at 128 MB (_apply_alt_fields, _apply_captain_patches:
    # not with the guardian overlay); compensatory picks at 128 MB with the 2026 season, the economy or the draft clock.
    def page(field):
        return opts.get(field, True) is not False
    if on(opts, "sim_realism") and page("sim_int_tail_page"):
        out.append("sim_int_tail")
    if target_mb == 128 and on(opts, "modern_injured_reserve") and page("injured_reserve_screen_page"):
        out.append("injured_reserve_screen")
    if target_mb == 128 and on(opts, "coach_ai") and page("play_calling_page"):
        out.append("play_calling")
        out.append("coach_pick")
    if target_mb == 128 and on(opts, "season_2026") and page("alt_fields_page"):
        out.append("alt_fields")
    if (target_mb == 128 and on(opts, "season_2026") and not on(opts, "guardian_overlay")
            and page("captain_patches_page")):
        out += ["captain_patches", "mynfl_captains"]
    if _player_pieces(opts, target_mb) and on(opts, "guardian_caps_2026"):
        out.append("guardian_cap_nxt")
    if _player_pieces(opts, target_mb):      # comes with Hair styles, with or without the caps
        from . import nfl2k5_equipment_pieces as equipment_pieces
        if equipment_pieces.available():
            out.append("equipment_pieces")
        from . import nfl2k5_hair_pieces as hair_pieces
        if hair_pieces.available():
            out.append("hair_pieces")
        from . import nfl2k5_helmet_types as helmet_types
        if helmet_types.available():
            out.append("helmet_types")
        if on(opts, "super_bowl_patches"):
            out.append("super_bowl_patch")
    if (target_mb == 128 and any(on(opts, f) for f in ("season_2026", "franchise_economy", "franchise_draft_clock"))
            and page("comp_picks_page")):
        out.append("comp_picks")
    # b81: the season switch for Super Bowls LXVI to LXX rides with the 2026 season at 128 MB on a scale-out executable
    # (mod_build._apply_super_bowl_sites)
    if (target_mb == 128 and on(opts, "season_2026") and page("super_bowl_sites_page")
            and any(on(opts, f) for f in SCALEOUT_FIELDS)):
        out.append("super_bowl_sites")
    # b82 Majestic 13 (HANDOFF_B82 7c): the venue's own light rig, appended by the venue step to a scale-out executable
    # (nfl2k5_majestic13_venue.executable_edits); without the scale-out the venue goes without it and nothing is added
    if on(opts, "majestic13") and any(on(opts, f) for f in SCALEOUT_FIELDS):
        out.append("majestic13_rig")
    return out + list(INFRASTRUCTURE) if out else out


def _player_pieces(opts: dict, target_mb: int) -> bool:
    """b81 helmets: the pieces of nfl2k5_player_scenes (new hair, equipment, guardian cap) go in with Hair styles on
    128 MB builds (mod_build._write_player_scenes); the v0.9 RC had none (player_pieces False)."""
    return target_mb == 128 and on(opts, "hair_styles") and opts.get("player_pieces", True) is not False


def xbe_resident(plan=None, target_mb: int = 64) -> int:
    """Boot-loaded bytes of the plan's executable (pages), by the allocator's layout rules."""
    opts = options(plan) if not isinstance(plan, dict) or "overrides" in plan else plan
    extra = XTLID_PRELOAD if on(opts, "depth_chart_rows") else 0
    if on(opts, "my_career") and on(opts, "my_career_home") and not on(opts, "module_loader"):
        from .nfl2k5_my_career_home import SIZE as home_size
        extra += home_size                     # Career Home's section is preloaded without the on-demand loader
    found = owners(opts, target_mb)
    if not found:
        return RETAIL_RESIDENT + extra
    code = sum(BUILD_OWNER_BYTES[o][0] + BUILD_OWNER_BYTES[o][1] for o in found)
    read_only = sum(BUILD_OWNER_BYTES[o][2] + BUILD_OWNER_BYTES[o][3] for o in found)
    data = sum(BUILD_OWNER_BYTES[o][4] for o in found)
    if "franchise_footer" in found and not _roster_heap(opts, target_mb):
        data += FRANCHISE_STATIC_BODY
    if not any(on(opts, f) for f in SCALEOUT_FIELDS):
        pages = _legacy_pages([o for o in found if o not in INFRASTRUCTURE])
        if pages:
            return RETAIL_RESIDENT + pages + extra
    overflow = max(0, code - CODE_V3_CAP) + max(0, read_only - RO_V3_CAP) + max(0, data - DATA_V3_CAP)
    pool = POOL_DOC + math.ceil(overflow / PAGE) * PAGE if overflow else 0
    if "backfield_cards" in found or "sim_qb_injuries" in found:
        last = space.BACKFIELD_VA + space.BACKFIELD_REQUEST[2] - space.POOL_VA
        pool = max(pool, math.ceil(last / PAGE) * PAGE)
        if "sim_qb_injuries" in found:
            pool = max(pool, math.ceil(last / PAGE) * PAGE + BUILD_OWNER_BYTES["sim_qb_injuries"][0])
    # merge round 3 (sim-int-tail note b): every fixed page an installed owner claims, the W^X state pages with
    # their owners included (stream-yards moved each lane's state onto its own page at 0x153D000..0x1541FFF)
    for owner in found:
        for va, size in FIXED_PAGES.get(owner, ()):
            pool = max(pool, math.ceil((va + size - space.POOL_VA) / PAGE) * PAGE)
    # Late pool owners step over every fixed page whether or not it is installed (nfl2k5_xbe_space._post_span_pages_at,
    # the quarterback span and, with its owner, the ownership page), so the pool's overflow ends past every reserved
    # range it reaches: sim-int-tail's page at 0x1550000 moves the owner that sat at 0x1548000 to 0x1551000.
    if overflow:
        pool = max(pool, math.ceil(_late_cursor_end(overflow, "franchise_ownership" in found) / PAGE) * PAGE)
    return RETAIL_RESIDENT + LEGACY_SPACE + SCALEOUT_V3 + pool + extra


# merge round 3 (sim-int-tail note b): owner -> the fixed pages it claims ((va, size), nfl2k5_xbe_space)
FIXED_PAGES = {
    "franchise_ownership": ((space.FRANCHISE_OWNERSHIP_VA, space.FRANCHISE_OWNERSHIP_SIZE),),
    "qb_room": ((space.QB_ROOM_VA, space.QB_ROOM_SIZE), (space.QB_ROOM_TAIL_VA, space.QB_ROOM_TAIL_SIZE)),
    "modern_numbers": ((space.MODERN_NUMBERS_VA, space.MODERN_NUMBERS_SIZE),),
    "helmet_side_numbers": ((space.HELMET_SIDES_VA, space.HELMET_SIDES_SIZE),
                            (space.HELMET_SIDES_STATE_VA, space.HELMET_SIDES_STATE_SIZE)),
    "classic_crowd": ((space.CLASSIC_CROWD_VA, space.CLASSIC_CROWD_SIZE),),
    "cpu_trades": ((space.CPU_TRADES_VA, space.CPU_TRADES_SIZE), (space.CPU_TRADES_STATE_VA, space.CPU_TRADES_STATE_SIZE)),
    "sportscenter_news": ((space.SPORTSCENTER_NEWS_VA, space.SPORTSCENTER_NEWS_SIZE),),
    "awards": ((space.AWARDS_VA, space.AWARDS_SIZE),),
    "sim_outcomes": ((space.SIM_OUTCOMES_VA, space.SIM_OUTCOMES_SIZE),
                     (space.SIM_OUTCOMES_STATE_VA, space.SIM_OUTCOMES_STATE_SIZE)),
    "team_building_pace": ((space.TEAM_BUILDING_PACE_VA, space.TEAM_BUILDING_PACE_SIZE),),
    "gadget_reservation": ((space.GADGET_STATE_VA, space.GADGET_STATE_SIZE),),
    "alt_fields": ((space.ALT_FIELD_VA, space.ALT_FIELD_SIZE),),
    "captain_patches": ((space.CAPTAIN_PATCH_VA, space.CAPTAIN_PATCH_SIZE),),
    "mynfl_captains": ((space.MYNFL_CAPTAINS_VA, space.MYNFL_CAPTAINS_SIZE),),
    "comp_picks": ((space.COMP_PICKS_VA, space.COMP_PICKS_SIZE), (space.COMP_PICKS_STATE_VA, space.COMP_PICKS_STATE_SIZE)),
    "play_calling": ((space.PLAY_CALLING_VA, space.PLAY_CALLING_SIZE),),
    "sim_int_tail": ((space.SIM_INT_TAIL_VA, space.SIM_INT_TAIL_SIZE),),
    "injured_reserve_screen": ((space.IR_SCREEN_VA, space.IR_SCREEN_SIZE),
                               (space.PRACTICE_SQUAD_PAGE_VA, space.PRACTICE_SQUAD_PAGE_SIZE)),
    "stadium_sound": ((space.STADIUM_SOUND_VA, space.STADIUM_SOUND_SIZE),),
}


def _late_cursor_end(overflow: int, ownership: bool) -> int:
    """Pool offset where ``overflow`` bytes of pool owners end when they fill the pool from its directory page and step
    over every reserved range (the quarterback span, every POST_SPAN_PAGES page and, with its owner, the ownership page),
    as to_pool places them. Per-owner alignment and splitting are not modelled (owners are packed)."""
    reserved = [(space.QB_ROOM_VA, space.FIXED_SPAN_END)] + [(va, va + size) for _o, va, size in space.POST_SPAN_PAGES]
    if ownership:
        reserved.append((space.FRANCHISE_OWNERSHIP_VA, space.FRANCHISE_OWNERSHIP_VA + space.FRANCHISE_OWNERSHIP_SIZE))
    at, left = POOL_DOC, overflow
    for lo, hi in sorted((lo - space.POOL_VA, hi - space.POOL_VA) for lo, hi in reserved):
        if hi <= at:
            continue
        room = max(0, lo - at)
        if left <= room:
            break
        left -= room
        at = max(at, hi)
    return at + left


LEGACY_OWNERS = frozenset(("nfl2k5_boot_logo", "nfl2k5_dynamic_kickoff_relocated", "nfl2k5_scorebug_runtime",
                           "nfl2k5_defensive_try", "nfl2k5_momentum", "nfl2k5_zone_drop"))   # the beta-62 owners


def _legacy_pages(features) -> int:
    """Resident bytes of the legacy layout for these owners, or 0 when they need the scale-out: the allocator's own
    rules (nfl2k5_xbe_space _needs_scaleout, _legacy_allocations, _directory), replayed."""
    if any(o not in LEGACY_REQUESTS for o in features):
        return 0
    requests = sorted([LOGO_REQUEST] + [(f"nfl2k5_{o}", k, n, a) for o in features for k, n, a in LEGACY_REQUESTS[o]])
    names = {r[0] for r in requests}
    if names - LEGACY_OWNERS and names & (LEGACY_OWNERS - {LOGO_REQUEST[0]}):
        return 0                          # a beta-62 owner with a newer one: the scale-out
    if any(k == "read_only" for _o, k, _n, _a in requests):
        return 0                          # the legacy pages are code and data only
    cursors, extended = {"code": 0, "data": 0}, False
    new_owners = {"nfl2k5_defensive_try", "nfl2k5_momentum", "nfl2k5_zone_drop"}
    for _owner, kind, size, align in sorted(requests, key=lambda r: (r[0] in new_owners, r)):
        offset = (cursors[kind] + align - 1) & -align
        if offset // PAGE != (offset + size - 1) // PAGE:
            offset = (offset + PAGE - 1) & -PAGE       # a request never straddles a page
        if offset + size > PAGE * (2 if kind == "code" else 1):
            return 0
        extended |= kind == "code" and offset >= PAGE
        cursors[kind] = offset + size
    digest = hashlib.sha256(repr(requests).encode()).hexdigest()   # stands in for the code's SHA-256
    raw = json.dumps({"requests": requests, "code_sha256": digest}, sort_keys=True, separators=(",", ":")).encode()
    if extended or 12 + len(raw) > LEGACY_DIRECTORY_BYTES:
        raw = zlib.compress(raw, 9)       # the code2 page, or a list too long as plain text: stored compressed
    if 12 + len(raw) > LEGACY_DIRECTORY_BYTES:
        return 0
    return 3 * PAGE if extended else 2 * PAGE


def roster_block(opts: dict, target_mb: int) -> int:
    """Main-heap bytes of the roster block (0 when K128's roster heap holds it at 128 MB)."""
    if _roster_heap(opts, target_mb):
        return 0
    if on(opts, "roster_capacity"):
        return ROSTER_CAPACITY
    if on(opts, "reserves_16") or on(opts, "created_teams_extra"):
        return ROSTER_GROWN
    return ROSTER_RETAIL


def venue_charge(opts: dict, venue: str) -> int:
    _name, rc, retail, field = VENUES[venue]
    return rc if field is None or on(opts, field) else retail


def _era_kits(opts=None) -> frozenset:
    """The era kit packages the plan composes (all of them for no plan: the RC)."""
    return frozenset(c for c, field in ERA_KIT_NEEDS.items() if opts is None or on(opts, field))


def _kit(code: str, composed: frozenset = None) -> int:
    if code in ERA_KIT_NEEDS and composed is not None and code not in composed:
        return KITS_RETAIL.get(code, KIT)
    return KITS_RC.get(code, KIT)


def _club_kit(team: int, side: str, uniforms: str, composed: frozenset = None):
    styles = (0,) if uniforms == "primary" else range(6)
    return max((_kit(f"{team:02d}{side}{s}", composed), -s, f"{team:02d}{side}{s}")
               for s in styles)[::2]   # ties: lowest style


_KIT_TABLES: dict = {}


def _kit_tables(uniforms: str, composed: frozenset = None):
    """(best home kit per club, away kits best first) for the era kits the plan composes."""
    key = (uniforms, composed)
    if key not in _KIT_TABLES:
        home = {t: _club_kit(t, "h", uniforms, composed) for t in TEAMS}
        away = sorted(((_club_kit(t, "a", uniforms, composed), t) for t in TEAMS), key=lambda x: (-x[0][0], x[1]))
        _KIT_TABLES[key] = (home, away)
    return _KIT_TABLES[key]


def hardest_matchup(plan=None, uniforms: str = "any") -> dict:
    """The heaviest stadium plus kits of any game (uniforms "any": a player may pick any offered style; "primary":
    style 0, what the CPU wears). Delta: main-heap bytes beyond the anchor's M&T Bank, BAL home and HOU away."""
    if uniforms not in ("any", "primary"):
        raise ValueError('uniforms must be "any" or "primary"')
    opts = options(plan) if not isinstance(plan, dict) or "overrides" in plan else plan
    composed = _era_kits(opts)
    home_kits, away_kits = _kit_tables(uniforms, composed)
    best = None
    for venue in VENUES:
        charge = venue_charge(opts, venue)
        number = int(venue[1:])
        for home in ((number,) if number in TEAMS else TEAMS):
            home_kit = home_kits[home]
            away_kit = next(kit for kit, team in away_kits if team != home)
            total = charge + home_kit[0] + away_kit[0]
            if best is None or total > best[0]:
                best = (total, venue, home_kit[1], away_kit[1])
    total, venue, home_kit, away_kit = best
    return {"venue": venue, "name": VENUES[venue][0], "home_kit": home_kit, "away_kit": away_kit,
            "venue_bytes": venue_charge(opts, venue), "kit_bytes": _kit(home_kit, composed) + _kit(away_kit, composed),
            "delta": total - (ANCHOR_VENUE_CHARGE + 2 * KIT)}


def heaps(room: int, export: int = ANCHOR["export"], *, capped: bool = False) -> dict:
    """0x84EB0 and 0x125700 for a main heap whose largest free block at setup is ``room``."""
    block = max(0, room - INGAME_RESERVE)
    if capped:
        block = min(block, INGAME_CAP)
    left = min(block, INGAME_CAP) - BLOCK_HEADER - export
    heap_a = max(0, min(HEAP_A_SIZE, left))
    rest = left - HEAP_A_SIZE
    heap_b = rest // UNIT * UNIT if rest >= UNIT else 0
    return {"room": room, "block": block, "left": left, "heap_a": heap_a, "heap_a_short": HEAP_A_SIZE - heap_a,
            "heap_b": heap_b, "dir_intro_fits": heap_b >= DIR_INTRO_BYTES}


def needed_room(export: int = ANCHOR["export"] + EXPORT_MARGIN, safety: int = SAFETY_MARGIN) -> int:
    """The smallest room at which heap B holds DIR_INTRO plus ``safety`` (no cap: 64 MB)."""
    return INGAME_RESERVE + BLOCK_HEADER + export + HEAP_A_SIZE + DIR_INTRO_BYTES + safety


def room(plan=None, target_mb: int = 64, matchup="hardest") -> tuple:
    """(room, matchup): the main heap's largest free block at game setup. matchup "hardest" (any uniform), "primary"
    (style 0 kits) or "anchor" (the measured Texans at Ravens, M&T Bank afternoon clear)."""
    _target(target_mb)
    opts = options(plan) if not isinstance(plan, dict) or "overrides" in plan else plan
    rc = rc_plan()
    value = ANCHOR["room"] + ANCHOR["resident"] - xbe_resident(opts, target_mb)
    for field, size in RESOURCE_BYTES.items():
        value += int(on(rc, field)) * ANCHOR_RESOURCE_BYTES.get(field, size) - int(on(opts, field)) * size
    if _player_pieces(opts, target_mb):
        from . import nfl2k5_player_scenes as player_scenes
        value -= player_scenes.memory_estimate(
            player_scenes.owners(player_scenes.chosen(lambda option: on(opts, option)))[0])
    value -= roster_block(opts, target_mb)
    if target_mb == 128 and on(opts, "k128_memory") and on(opts, "k128_early"):
        value += EARLY_ARENA_GAIN
        if any(on(opts, f) for f in NEEDS_128_ENTRY):
            value -= COMMAND_LIST_GROWTH
    if matchup == "anchor":
        game = {"venue": "s02", "name": VENUES["s02"][0], "home_kit": ANCHOR["home_kit"], "away_kit": ANCHOR["away_kit"],
                "venue_bytes": venue_charge(opts, "s02"), "kit_bytes": 2 * KIT,
                "delta": venue_charge(opts, "s02") - ANCHOR_VENUE_CHARGE}
    else:
        game = hardest_matchup(opts, "any" if matchup == "hardest" else matchup)
    return value - game["delta"], game


def _costed_fields(opts: dict) -> list:
    fields = {f for fs in OWNER_FIELDS.values() for f in fs} | set(RESOURCE_BYTES) | {"depth_chart_rows"}
    fields |= {v[3] for v in VENUES.values() if v[3]}
    fields.discard("cpu_money_downs_modern2")
    dependents = {d for ds in GROUPS.values() for d in ds}
    return sorted(f for f in fields - NOT_SUGGESTED - dependents if on(opts, f))


def option_costs(plan=None, target_mb: int = 64) -> dict:
    """{field: bytes}: the room at game setup each option on in the plan takes at the target, alone (turning it and
    its sub-options off, everything else kept; the hardest matchup is re-found each time). None: the v0.9 pack plan.
    Fields that cost nothing are left out. At 64 MB the plan's REQUIRES_128 fields are taken as off first."""
    _target(target_mb)
    opts = _turn_off(options(plan), forced_off(plan, target_mb))
    base, _ = room(opts, target_mb)
    out = {}
    for field in _costed_fields(opts):
        saved = room(_turn_off(opts, (field,) + GROUPS.get(field, ())), target_mb)[0] - base
        if saved > 0:
            out[field] = saved
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _fits_room(opts: dict, target_mb: int, export: int, need: int, capped: bool) -> bool:
    """Whether ``opts`` fits at its hardest matchup by predict's own rule."""
    value = room(opts, target_mb, "hardest")[0]
    if capped:
        return heaps(value, export, capped=True)["heap_b"] - DIR_INTRO_BYTES >= SAFETY_MARGIN
    return value >= need


def _fitting_set(opts: dict, chosen: list, target_mb: int, export: int, need: int, capped: bool):
    """b81 #43 (project rule 2): the changes to name when a plan does not fit, computed, not guessed. The greedy
    suggestions measure each option after the ones before it are off (two fixed pages at the top of the pool free
    nothing apart and 356 KB together), so the set is checked as a whole, then each option is dropped again while the
    rest still fits. Returns the option groups (each a tuple: the option and the sub-options that go with it) that,
    turned off together, make the plan fit, or None when even all of them do not."""
    if not chosen or not _fits_room(_turn_off(opts, [f for g in chosen for f in g]), target_mb, export, need, capped):
        return None
    kept = list(chosen)
    for group in sorted(chosen, key=lambda g: room(_turn_off(opts, g), target_mb)[0]):
        rest = [g for g in kept if g is not group]
        if rest and _fits_room(_turn_off(opts, [f for g in rest for f in g]), target_mb, export, need, capped):
            kept = rest
    return [tuple(f for f in group if f == group[0] or on(opts, f)) for group in kept]


def predict(plan=None, target_mb: int = 64) -> dict:
    """Fits verdict for the plan at the target at its hardest matchup. Keys: fits, spare_bytes, over_bytes, hardest,
    suggestions [(field, bytes)], plus target_mb, room, block, heap_a, heap_b, dir_intro_bytes, margin, needed_room,
    primary_uniforms {...}, forced_off [fields], evidence, notes. At 64 MB the numbers are for the plan with its
    forced_off fields off (the build cannot have them); fits stays False while any of them is still on."""
    _target(target_mb)
    given = options(plan)
    forced = forced_off(given, target_mb)
    opts = _turn_off(given, forced)
    capped = _roster_heap(opts, target_mb)
    export = ANCHOR["export"] + EXPORT_MARGIN
    value, game = room(opts, target_mb, "hardest")
    got = heaps(value, export, capped=capped)
    need = needed_room(export)
    if capped:   # the block stops at 0x180000: heap B is at most what the cap leaves
        ok = got["heap_b"] - DIR_INTRO_BYTES >= SAFETY_MARGIN
        spare = max(0, got["heap_b"] - DIR_INTRO_BYTES - SAFETY_MARGIN)
        over = max(0, DIR_INTRO_BYTES + SAFETY_MARGIN - got["heap_b"])
    else:
        ok, spare, over = value >= need, max(0, value - need), max(0, need - value)
    suggestions, trial, left, chosen = [], dict(opts), over, []
    while left > 0:
        base = room(trial, target_mb)[0]
        best = None
        for field in _costed_fields(trial):
            group = (field,) + GROUPS.get(field, ())
            saved = room(_turn_off(trial, group), target_mb)[0] - base
            if saved > 0 and (best is None or saved > best[1]):
                best = (group, saved)
        if best is None:
            break
        group, saved = best
        suggestions.append((group[0], saved))
        suggestions.extend((g, 0) for g in group[1:] if on(trial, g))
        chosen.append(group)
        trial = _turn_off(trial, group)
        left -= saved
    fitting_set = _fitting_set(opts, chosen, target_mb, export, need, capped) if over else []
    primary_value, primary_game = room(opts, target_mb, "primary")
    primary = heaps(primary_value, export, capped=capped)
    notes = [f"MODELLED, anchored on EMU1's measured v0.9 RC heaps (Texans at Ravens, 128 MiB); no {target_mb} MB run "
             "of this plan exists.", f"Hardest game: {game['name']} ({game['venue']}), kits {game['home_kit']} "
             f"and {game['away_kit']}; the CPU's own uniforms (style 0) give heap B {primary['heap_b']:,} B."]
    if forced:
        notes.append("Off for this target first: " + ", ".join(forced) + ".")
    if target_mb == 64:
        notes.append("Unproven on a console and on hakuX; xemu at 128 MB is the recommended full experience.")
    return {"fits": bool(ok and not forced), "spare_bytes": spare, "over_bytes": over,
            "hardest": f"{game['name']} ({game['venue']})", "suggestions": suggestions, "fitting_set": fitting_set,
            "target_mb": target_mb, "room": value, "block": got["block"], "heap_a": got["heap_a"],
            "heap_a_short": got["heap_a_short"], "heap_b": got["heap_b"], "dir_intro_bytes": DIR_INTRO_BYTES,
            "margin": got["heap_b"] - DIR_INTRO_BYTES, "needed_room": need, "safety_bytes": SAFETY_MARGIN,
            "matchup": game, "primary_uniforms": {"room": primary_value, "heap_b": primary["heap_b"],
                                                   "margin": primary["heap_b"] - DIR_INTRO_BYTES,
                                                   "hardest": f"{primary_game['name']} ({primary_game['venue']})"},
            "forced_off": forced, "evidence": EVIDENCE, "notes": notes}


# --- the recommended 64 MB profile ------------------------------------------------------------------------------------
# The allocator's legacy layout holds small code/data owners in two pages (+8,192 B), or three (+12,288 B) once the
# code spills into the third page, which also compresses its directory; anything more, any read-only request, a
# beta-62 owner mixed with newer ones or any SCALEOUT_FIELDS option takes the scale-out (+212,992 B). MEASURED:
# these 21 fields are 25 requests and +12,288 B (nfl2k5_xbe_space.apply on the retail XBE, 2026-11-03); one more
# owner (all_stadiums would fit instead of protection_calls, not with it) takes the scale-out.
# b81: cpu_qb_zone_windows, cpu_qb_recheck and cpu_qb_tiers are listed because they fit when somebody ticks them. No preset
# turns them on and neither does this set: in 65 full games the stricter covered-window curve (which the skill tiers turn on
# as well) gave the CPU quarterbacks 4 more sacks and 5 more scrambles per 100 pass plays and nothing in return.
PROFILE_64_PATCHES = ("contract_college_guard", "widescreen", "franchise_economy", "qb_accuracy", "pass_protection",
                      "run_blocking", "cpu_ball_carriers", "abilities", "cpu_qb_zone_windows", "cpu_qb_recheck",
                      "cpu_qb_tiers", "return_coverage", "practice_injuries", "star_retention", "modern_force_out",
                      "db_ball_play", "sim_cb_tackles", "cpu_passer_iq", "scramble_tuning", "weekly_progression",
                      "franchise_draft_clock", "coverage_slider", "protection_calls")
# trimmed beyond the space owners: the heavy disc resources and the SPECIAL rows' 80 KB .XTLID storage
PROFILE_64_TRIM = ("scorebug", "scorebug_runtime", "hair_styles", "kick_meter_2026", "depth_chart_rows",
                   "my_career_home", "module_loader",
                   # b82: Majestic 13 has not been run at 64 MB (the standing rule: 64 MB gets a later, chosen selection).
                   # Off in the set; still tickable by hand when the model says it fits (its
                   # heaviest bundle, 2,828,672 B, is under NRG Stadium's with the 2026 venue art).
                   "majestic13",
                   # b81: the small c of Mc names is for the 128 MB set. It allocates nothing, so it stays
                   # tickable by hand.
                   "name_small_c")
# b780 hist1: in-place 2004 bug fixes the profile turns ON when a plan has them off (no allocation, no section: they
# cost nothing at 64 MB). The career history pool fix keeps a long franchise's totals whole and its pool collecting in
# 6,000-word chunks (nfl2k5_history_pool: six sites inside the history engine's own bytes).
# b780 mc1: the Franchise load user-team guard (three in-place sites, a retail crash path on a save with no human club).
# beta 81 review M1: the save messages that keep a player from deleting a franchise saved by the 128 MB edition
# (nfl2k5_edition_save_notes: two strings in place). Only this profile turns it on; the presets leave it off.
# b81 ot-crash: the show block guard (five in-place sites, a retail crash path after an overtime score; no allocation).
# hotfix 81.1: overturned rulings booked to the reviewed play (nfl2k5_overturn_log), a 2004 bug that changed saved results. The
# build adds it only to an executable that already has the scale-out sections (112 code bytes and 16 of state, first fit in their space: the
# v0.10 LITE took no new page), so the model charges nothing for it.
PROFILE_64_ON = ("history_pool", "load_user_team_guard", "save_list_type_guard", "substitution_limit", "edition_save_notes", "show_block_guard",
                 "overturn_log", "suggested_call", "fantasy_pool", "coin_toss")   # hotfix 81.2: the same reasoning, 128 and 288 code bytes, 528 of state (the v0.10.1 LITE took no new page)
PSEUDO_FIELDS = frozenset(("roster_capacity", "roster_draft_pick_ownership", "roster_hback_roles",
                           "cpu_money_downs_modern2", "sim_outcomes_page"))
PROFILE_64_ROSTER = ("roster edits at retail capacity without the draft_pick_ownership and hback_roles sections: "
                     "tools/nfl2k5_roster_retail_fit.py fit --drop-xbe-sections")


def recommended_64_profile(plan=None) -> dict:
    """{BuildPlan field: value} to set on the plan (None: the v0.9 pack) for the 64 MB profile: every REQUIRES_128
    field off, the heavy disc resources off, every space owner off except PROFILE_64_PATCHES, and the in-place 2004 fixes of
    PROFILE_64_ON on. In place features stay
    (2026 rosters, names, ratings, faces, coaches, uniforms, helmets, fans, officials, ESPN marks and wipes, the
    stadium models and the 2026 venue art, rules, sim and AI edits that need no allocation). The roster edits must be
    the retail-capacity file without the two XBE sections (PROFILE_64_ROSTER); that is a file, not a field."""
    opts = options(plan)
    keep = set(PROFILE_64_PATCHES)
    fields = set(REQUIRES_128) | {f for fs in OWNER_FIELDS.values() for f in fs} | set(SCALEOUT_FIELDS)
    fields |= set(PROFILE_64_TRIM) | {d for ds in GROUPS.values() for d in ds}
    out = {}
    for field in sorted(fields - keep - PSEUDO_FIELDS):
        if on(opts, field):
            out[field] = off_value(field)
    for field in PROFILE_64_ON:
        if not on(opts, field):
            out[field] = True
    return _close_dependencies(opts, out)


def _close_dependencies(opts: dict, out: dict) -> dict:
    """``out`` plus every option whose parent it leaves off, turned off too, until nothing changes (b780 m64prof).

    The rules are the build's own (nfl2k5_build_settings.build_requires: the Studio's option table and the value
    rules), so an option the build refuses without its parent never stays on after the profile turns the parent
    off: 64 MB build 1 (11/04) stopped on "a collision level requires momentum_collisions" and "Historic season
    rosters require historic local Team Select"."""
    from .nfl2k5_build_settings import build_requires
    rules = build_requires()
    plan = {**opts, **out}
    changed = True
    while changed:
        changed = False
        for child in sorted(rules):
            if on(plan, child) and not all(on(plan, parent) for parent in rules[child]):
                out[child] = plan[child] = off_value(child)
                changed = True
    return out


def profile_64_plan(plan=None, *, roster_ready: bool = True) -> dict:
    """The plan with the 64 MB profile applied, as a flat dict; roster_ready: its roster edits are the retail-capacity
    file without the XBE sections (else the plan's own roster edits decide)."""
    out = {**options(plan), **recommended_64_profile(plan)}
    if roster_ready:
        out.update(roster_capacity=False, roster_draft_pick_ownership=False, roster_hback_roles=False)
    return out


def _main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="SOFTDRINK 64 / 128 MB budget at game setup (MODELLED)")
    parser.add_argument("recipe", nargs="?", help="a recipe or {field: value} JSON (default: the v0.9 pack plan)")
    parser.add_argument("--target", type=int, default=64, choices=TARGETS)
    parser.add_argument("--profile", action="store_true", help="apply the recommended 64 MB profile first")
    args = parser.parse_args(argv)
    plan = json.loads(open(args.recipe, encoding="utf-8-sig").read()) if args.recipe else None
    if args.profile:
        plan = profile_64_plan(plan)
    got = predict(plan, args.target)
    print(json.dumps({**got, "option_costs": option_costs(plan, args.target)}, indent=1, default=str))
    return 0 if got["fits"] else 1


if __name__ == "__main__":
    raise SystemExit(_main())
