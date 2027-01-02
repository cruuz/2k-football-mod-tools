"""Throw distance and pass-arc tuning for the NFL 2K5 retail XBE.

What the game does (reverse-engineered 2026-09-02, witnessed in xemu with gdb):

* A human throw is targeted by ``FUN_002da8e0`` and launched by ``FUN_001cbdb0``
  as an exact ballistic solve from the target point and a flight time.  Nothing
  caps the ball's velocity.
* The target is clamped to a maximum distance that is a piecewise-linear
  function of the passer's *effective* arm strength (0..1).  Two curves exist:
  ``bullet`` (button held past half) and ``lob``.  Every throw past 20 yards is
  forced to a lob, and the accuracy pass (``FUN_002d9700``) then re-clamps the
  final target to ``max(bullet_curve, lob_curve / 2)``.  With retail tables that
  makes the **bullet** curve the real deep ceiling: 55 yards at arm 1.0.
* Flight time is distance divided by a speed that is itself a curve of distance
  (``lobspeed`` for lobs, blended toward ``bulletspeed`` by hold).  The lob speed
  is flat at 20 yd/s past 40 yards, so a longer throw is not a taller one.

All five curves are plain ``u32 count; (float x, float y) * count`` tables in
``.rdata`` (x and y in centimetres where they are distances; 1 yd = 91.44 cm)
read through one shared interpolator (``FUN_001b0ae0``: clamp at both ends,
linear between).  This module finds the tables by their exact retail bytes
cross-checked against the section table, rewrites point values on a COPY of the
XBE (or of a disc image, patching ``default.xbe`` in place inside the copy),
recomputes the touched section digest, and verifies by read-back and byte diff.
In-place tables never grow or change their point count. Arc by distance uses
the fixed eight-point header slot and two reader repoints documented below.

Two "sliders" sit on top of the raw curves:

* ``max_deep_yards`` (55 = retail .. 100): the deep-ball ceiling at arm 1.0.  The
  bullet curve is re-spaced as a scale (mid-league arms gain a few yards, only
  elite arms reach the ceiling) and the lob curve is kept at or above it so the
  bullet curve stays the one that decides.
* ``arc`` (0 = retail .. 1): lowers the lob speed at the ceiling distance so
  long balls hang longer and climb higher.  0 leaves the retail speed table
  untouched.

Patched output is xemu-only (the RSA signature stays stale), exactly like the
bump-strength route.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import tempfile
import math
import os
from pathlib import Path
import stat
import struct
from typing import Callable, Iterable, Mapping, Sequence

from . import platform_compat
from . import nfl2k5_catch_slider as catch_slider_patch
from . import nfl2k5_accel_ramp as accel_ramp_patch
from . import nfl2k5_draft_ai as draft_ai_patch
from . import nfl2k5_draft_class as draft_class_patch  # b780 b1-draft: the class half of the draft fixes
from . import nfl2k5_edge_rename as edge_rename_patch
from . import nfl2k5_edge_badge as edge_badge_patch  # b81 stream-edge-badge: EDGE inside the position badge
from . import nfl2k5_b81_text_fit as b81_text_fit  # b81: fixed text that retail boxes clip
from . import nfl2k5_returner_fix as returner_fix_patch
from . import nfl2k5_progression as progression_patch
from . import nfl2k5_franchise_economy as franchise_economy_patch
from . import nfl2k5_resign_speech as resign_speech_patch  # b81 I13: Wingo reads the economy's dollars
from . import nfl2k5_modern_positions as scheme_labels_patch
from . import nfl2k5_camera as camera_patch
from . import nfl2k5_kick_rules as kick_rules_patch
from . import nfl2k5_cpu_kick_aim as cpu_kick_aim_patch  # b81 scoring: CPU place-kick aim, with the kicking fixes
from . import nfl2k5_dynamic_kickoff as dynamic_kickoff_patch
from . import nfl2k5_depth_chart_rows as depth_chart_rows_patch
from . import nfl2k5_depth_chart_storage as depth_chart_storage
from . import nfl2k5_practice_squad as practice_squad_patch
from . import nfl2k5_practice_reserves as practice_reserves_patch
from . import nfl2k5_music_playlist as music_playlist_patch
from . import nfl2k5_practice_squad_screen as practice_squad_screen_patch
from . import nfl2k5_abilities_runtime as abilities_patch
from . import nfl2k5_qb_spy_runtime as qb_spy_patch
from . import nfl2k5_calendar_engine as calendar_engine_patch
from . import nfl2k5_later_schedule as later_schedule_patch  # b780-season1: later seasons keep the template's weekdays, kickoffs and Thanksgiving hosts (with the calendar)
from . import nfl2k5_read_option_runtime as read_option_patch
from . import nfl2k5_franchise_2026 as franchise_2026_patch
from . import nfl2k5_senior_bowl as senior_bowl_patch
from . import nfl2k5_guardian_overlay as guardian_overlay_patch
from . import nfl2k5_guardian_resources as guardian_resources
from . import nfl2k5_my_career as my_career_patch
from . import nfl2k5_my_career_mode as my_career_mode_patch
from . import nfl2k5_my_career_home as my_career_home_patch
from . import nfl2k5_franchise_autosave as franchise_autosave_patch
from . import nfl2k5_espn25_rosters as espn25_rosters_patch
from . import nfl2k5_position_pools as position_pools_patch
from . import nfl2k5_crib_reclaim as crib_reclaim_patch
from . import nfl2k5_screen_hooks as screen_hooks_patch
from . import nfl2k5_coverage_trail as coverage_trail_patch
from . import nfl2k5_franchise_edit_player as franchise_edit_player_patch
from . import nfl2k5_cpu_money_downs as cpu_money_downs_patch
from . import nfl2k5_accelerated_clock as accelerated_clock_patch
from . import nfl2k5_coin_defer as coin_defer_patch
from . import nfl2k5_decided_clock as decided_clock_patch
from . import nfl2k5_cpu_scrambles as cpu_scrambles_patch
from . import nfl2k5_weekly_prep as weekly_prep_patch
from . import nfl2k5_coach_ai as coach_ai_patch
from . import nfl2k5_cpu_third_down as third_down_patch
from . import nfl2k5_playbook_pair as playbook_pair_patch
from . import nfl2k5_deep_zone as deep_zone_patch
from . import nfl2k5_modern_naming as modern_naming_patch
from . import nfl2k5_roster_arena_growth as roster_arena_patch
from . import nfl2k5_roster_arena_image as roster_arena_image
from . import nfl2k5_depth_locks as depth_locks_patch
from . import nfl2k5_season_cap as season_cap_patch
from . import nfl2k5_xbe_space as xbe_space_patch
from . import nfl2k5_momentum as momentum_patch
from . import nfl2k5_defensive_try as defensive_try_patch
from . import nfl2k5_zone_drop as zone_drop_patch
from . import nfl2k5_roster_storage as roster_storage_patch
from . import nfl2k5_coverage_slider as coverage_slider_patch
from . import nfl2k5_scramble_tuning as scramble_tuning_patch
from . import nfl2k5_throw_arc as flatter_flight_patch
from . import nfl2k5_dynamic_kickoff_relocated as kickoff_relocated_patch
from . import nfl2k5_scorebug_runtime as scorebug_runtime_patch
from . import nfl2k5_scorebug_ingame as scorebug_reference
from . import nfl2k5_music_policy as music_policy_patch
from . import nfl2k5_music_metadata as music_metadata_patch
from . import nfl2k5_music_storage as music_storage
from . import nfl2k5_playoff_picture as playoff_picture_patch
from . import nfl2k5_trade_deadline as trade_deadline_patch  # b778-tr1: in-place Week 9 trade deadline (2026 season step)


def _kick_power_status(payload: bytes) -> str:
    """Status of the power-only kicking fix: retail / applied (power-only OR the full patch, which includes it) / foreign."""
    state = kick_rules_patch.status(payload)
    return "applied" if state in ("power_only", "applied") else state
from . import nfl2k5_widescreen as widescreen_patch
from . import nfl2k5_overtime as overtime_patch
from . import nfl2k5_team_column as team_column_patch
from . import nfl2k5_position_row as position_row_patch
from . import nfl2k5_probowl_order as probowl_order_patch
from . import nfl2k5_elbow_options as elbow_options_patch
from . import nfl2k5_historic_teams_quick_game as historic_quick_game_patch
from . import nfl2k5_espn25_more_moments as more_moments_patch
from . import nfl2k5_moment_venues as moment_venues_patch
from . import nfl2k5_stock_books as stock_books_patch
from . import nfl2k5_era_rules as era_rules_patch
from . import nfl2k5_anniversary_kickoff as anniversary_kickoff_patch  # b76-vb3
from . import nfl2k5_widescreen_menus as widescreen_menus_patch  # b76-vb3 D2
from . import nfl2k5_team_logo_swap as team_logo_swap_patch  # b76-pf P1
from . import nfl2k5_period_goalposts as period_goalposts_patch  # b77-v1b
from . import nfl2k5_k128 as k128_patch  # b76-k1
from . import nfl2k5_letter_grades as letter_grades_patch  # b77-f4
from . import nfl2k5_honors as honors_patch  # b77-f5
from . import nfl2k5_cpu_qb_reads as cpu_qb_reads_patch  # noqa: F401  b776-ai2: late owner installed by the cpu_ai build step; imported so the cave manifest recorder observes it
from . import nfl2k5_db_ball_play as db_ball_play_patch  # noqa: F401  b776-ai2: late owner, same
from . import nfl2k5_run_blocking as run_blocking_patch  # noqa: F401  b777-ol1: late owner, same
from . import nfl2k5_pass_protection as pass_protection_patch  # noqa: F401  b778-pr1: late owner (pass protection); imported so the cave manifest recorder observes it
from . import nfl2k5_pass_rush_stats as pass_rush_stats_patch  # noqa: F401  b779-st1: late owner (pass rush stats)
from . import nfl2k5_qb_accuracy as qb_accuracy_patch  # noqa: F401  b777-qb3: late owner, same
from . import nfl2k5_hair_styles as hair_styles_patch  # noqa: F401  b775-hs1: its late owner is installed by the hair_styles image step; imported here so the cave manifest recorder observes it
from . import nfl2k5_helmet_side_numbers as helmet_side_numbers_patch  # noqa: F401  b81 helmet-sides: the last late owner, installed by its image step; imported so the cave manifest recorder observes it
from . import nfl2k5_modern_numbers as modern_numbers_patch  # noqa: F401  b81 modern numbers: its fixed-page owner; imported so the cave manifest recorder observes it
from . import nfl2k5_classic_crowd as classic_crowd_patch  # noqa: F401  b81-seamen: its fixed page, installed by its image step; imported so the cave manifest recorder observes it
from . import nfl2k5_play_art_routes as play_art_routes_patch  # noqa: F401  b776-pa2: late owner installed by the play_art_routes step; imported so the cave manifest recorder observes it
from . import nfl2k5_formation_art_spacing as formation_art_spacing_patch  # noqa: F401  b777-tp1: late owner installed with play_art_routes; imported so the cave manifest recorder observes it
from . import nfl2k5_ball_carrier_ai as ball_carrier_patch  # noqa: F401  b778-ai5: late owner (CPU ball carriers); imported so the cave manifest recorder observes it
from . import nfl2k5_return_coverage as return_coverage_patch  # noqa: F401  b778-kr1: late owner (return coverage pursuit angles); imported so the cave manifest recorder observes it
from . import nfl2k5_star_retention as star_retention_patch  # noqa: F401  b778-fa1: late owner (CPU clubs keep their stars); imported so the cave manifest recorder observes it
from . import nfl2k5_weekly_progression as weekly_progression_patch  # noqa: F401  b778-pg1: late owner (weekly progression); imported so the cave manifest recorder observes it
from . import nfl2k5_force_out as force_out_patch  # noqa: F401  b778-fo1: late owner (modern sideline catches); imported so the cave manifest recorder observes it
from . import nfl2k5_front_office_delegation as front_office_delegation_patch  # noqa: F401  b81 I18/I12: late owner (Front Office fixes); imported so the provider bundle and the cave manifest recorder carry it
from . import nfl2k5_practice_injuries as practice_injuries_patch  # noqa: F401  b778-pi1: late owner (franchise practice injuries); imported so the cave manifest recorder observes it
from . import nfl2k5_star_career as star_career_patch  # noqa: F401  b778-st2: late owner (rookie/career stars); imported so the cave manifest recorder observes it
from . import nfl2k5_draft_clock as draft_clock_patch  # noqa: F401  b778-dr1: late owner (franchise draft clock); imported so the cave manifest recorder observes it
from . import nfl2k5_player_progress_screen as player_progress_patch  # noqa: F401  b778-pg2: late owner; imported so the cave manifest recorder observes it
from . import nfl2k5_sim_cb_tackles as sim_cb_tackles_patch  # noqa: F401  b778-cb1: late owner (cornerback tackle credit); imported so the cave manifest recorder observes it
from . import nfl2k5_sim_stats as sim_stats_patch  # noqa: F401  b778-sim1: in-place simulated-game pace fix; imported so the pinned closure records it
from . import nfl2k5_quick_long_release as quick_long_release_patch  # noqa: F401  b780-c-release: in-place quicker deep and rollout throws; imported so the pinned closure records it
from . import nfl2k5_option_defaults as option_defaults_patch  # noqa: F401  b779-df1: in-place fresh-profile default options; imported so the pinned closure records it
from . import nfl2k5_slider_default as slider_default_patch  # noqa: F401  b81: in-place Custom slider default; imported so the pinned closure records it
from . import nfl2k5_forward_pass_line as forward_pass_line_patch  # noqa: F401  b81: in-place illegal forward pass ruling; imported so the pinned closure records it
from . import nfl2k5_smooth_names as smooth_names_patch  # noqa: F401  b81: in-place level offset of the name materials; imported so the pinned closure records it
from . import nfl2k5_full_picture as full_picture_patch  # noqa: F401  b81: camera window in place; imported so the pinned closure records it
from . import nfl2k5_heavy_neck as heavy_neck_patch  # noqa: F401  b81: in-place neck values of the weight table; imported so the pinned closure records it
from . import nfl2k5_start_screen_code as start_screen_patch  # noqa: F401  b81: the start screen's draw routine, in place; for the closure
from . import nfl2k5_title_any_button as title_any_button_patch  # noqa: F401  b81: the start screen's button loop, in place; for the closure
from . import nfl2k5_name_small_c as name_small_c_patch  # noqa: F401  b81: in-place small c of Mc names; imported so the pinned closure records it
from . import nfl2k5_sim_rb_injuries as sim_rb_injuries_patch  # noqa: F401  b779-sim2: late owner (weekly RB injury roll and simulated-game carrier guard); imported so the cave manifest recorder observes it
from . import nfl2k5_sim_realism as sim_realism_patch  # noqa: F401  b779-sim2 r4: scheduled-sim season realism (late owner)
from . import nfl2k5_coach_carousel as coach_carousel_patch  # noqa: F401  b780-c6: coaching carousel (late owner, last)
from . import nfl2k5_standings_records as standings_records_patch  # noqa: F401  b780-j1: Team Standings records (late owner)
from . import nfl2k5_history_screen as history_screen_patch  # noqa: F401  b780-int: History screen, reserved in the first space pass
from . import nfl2k5_franchise_footer as franchise_footer_patch  # noqa: F401  b780-int: franchise footer host, reserved in the first space pass
from . import nfl2k5_history as franchise_history_capture_patch  # noqa: F401  b780-int: history capture, reserved in the first space pass
from . import nfl2k5_runner_vision as runner_vision_patch  # noqa: F401  b780 cv2-runner: CPU ball carrier vision (late owner); imported so the cave manifest recorder observes it
from . import nfl2k5_dive_window as dive_window_patch  # noqa: F401  b780-cv3: defenders leap only for balls they can reach (late owner)
from . import nfl2k5_catch_snap_limit as catch_snap_limit_patch  # noqa: F401  b780-cv4: defender catch snap limit (late owner); imported so the cave manifest recorder observes it
from . import nfl2k5_speed_threshold as speed_threshold_patch  # noqa: F401  b780-cv5: late owner (speed separation); imported so the cave manifest recorder observes it and the presets read its SOFTDRINK strength
from . import nfl2k5_scramble_blocking as scramble_blocking_patch  # noqa: F401  b780-cv7: late owner (scramble blocking); imported so the cave manifest recorder observes it
from . import nfl2k5_audible_legend as audible_legend_patch  # noqa: F401  b780-p3: audible panel lift + legend (late owner)
from . import nfl2k5_lineup_roles as lineup_roles_patch  # noqa: F401  b780 sub1: SPECIAL third-down back + FB fallback (late owner)
from . import nfl2k5_intro_autoskip as intro_autoskip_patch  # noqa: F401  b780-mem1: the intro skips itself when its director could not load (late tail owner)
from . import nfl2k5_injured_reserve as injured_reserve_patch  # noqa: F401  b780 IR1: modern injured reserve (late owner)
from . import nfl2k5_load_user_team_guard as load_user_team_guard_patch  # noqa: F401  b780 mc1: Franchise load guard (in-place sites); imported so the cave manifest recorder observes it
from . import nfl2k5_save_list_type_guard as save_list_type_guard_patch  # noqa: F401  b780 mc1: boot save-list guard (in-place sites); imported so the cave manifest recorder observes it
from . import nfl2k5_coin_toss as coin_toss_patch  # noqa: F401  hotfix 81.2: the coin toss's words (in-place sites); imported so the cave manifest recorder observes it
from . import nfl2k5_substitution_limit as substitution_limit_patch  # noqa: F401  hotfix 81.2: at most 50 saved substitutions (one in-place site); imported so the cave manifest recorder observes it
from . import nfl2k5_show_block_guard as show_block_guard_patch  # noqa: F401  b81 ot-crash: show block guard (in-place sites); imported so the cave manifest recorder observes it
from . import nfl2k5_play_clips as play_clips_patch  # noqa: F401  the shows' recordings (in-place sites); imported so the cave manifest recorder observes it
from . import nfl2k5_edition_save_notes as edition_save_notes_patch  # noqa: F401  beta 81 review M1: 64 MB save messages (in-place text); imported so the cave manifest recorder observes it
from . import nfl2k5_preseason_warning as preseason_warning_patch  # noqa: F401  b779-int1: rc1's warned flag joins the union (LATE_OWNERS before the sim owners)
from . import nfl2k5_cpu_passer_iq as cpu_passer_iq_patch  # noqa: F401  b780 a-passer: late owner (CPU quarterbacks throw on time); imported so the cave manifest recorder observes it
from . import nfl2k5_cpu_clock2 as cpu_clock2_patch  # noqa: F401  b780 b-clock: late owner (modern CPU clock management)
from . import nfl2k5_protection_calls as protection_calls_patch  # noqa: F401  b780 p1-slide: late owner (the user's slide call at the line); joins the union like pass protection
from . import nfl2k5_clock_led as clock_led_patch  # noqa: F401  b778-sd4: late owner (modern LED clock digits); imported so the cave manifest recorder observes it
from . import nfl2k5_team_number_scale as team_number_scale_patch  # noqa: F401  b776-ns1: its late owner is reserved with the first space pass
from . import nfl2k5_contract_college_guard as contract_college_guard_patch  # noqa: F401  b778-cr1: late owner
from . import nfl2k5_coach_career_fix as coach_career_fix_patch  # noqa: F401  b780 c1: in-place site; imported so the cave manifest recorder observes it
from . import nfl2k5_history_pool as history_pool_patch  # noqa: F401  b780 hist1: in-place sites; imported so the cave manifest recorder observes it
from . import nfl2k5_module_loader as module_loader_patch  # noqa: F401  b778-xs1: late owner
from . import nfl2k5_classic_teams as classic_teams_patch  # noqa: F401  b775-ct1: late owner
from . import nfl2k5_lineman_rating as lineman_rating_patch
from . import nfl2k5_display_list_stability as display_list_patch
from . import nfl2k5_resource_load_guard as resource_load_guard_patch  # b76-dn
from . import nfl2k5_loader_wakeup as loader_wakeup_patch  # b777-st1
from . import nfl2k5_rb_rename as rb_rename_patch  # b777-rb2
from . import nfl2k5_trophy_room as trophy_room_patch  # b778-pg2
from . import nfl2k5_name_keyboard as name_keyboard_patch  # b77-k1
from . import nfl2k5_penalties as penalties_patch
from . import nfl2k5_uniform_choice as uniform_choice_patch
from . import nfl2k5_kick_laces as kick_laces_patch
from . import nfl2k5_punter_holder as punter_holder_patch
from . import nfl2k5_franchise_practice as franchise_practice_patch
from . import nfl2k5_prospect_names as prospect_names_patch
from . import nfl2k5_player_star as player_star_patch
from . import nfl2k5_seven_on_seven as seven_on_seven_patch
from . import nfl2k5_boot_logo as boot_logo
from .nfl2k5_bump_strength import (
    RETAIL_XBE_SHA256,
    _Section,
    _sections,
    _section_for_offset,
    section_digest,
)

READ_SCHEMA = "nfl2k5_throw_tuning_read/v1"
WRITE_SCHEMA = "nfl2k5_throw_tuning_write/v1"

YD_CM = 91.44
GRAVITY_YD_S2 = 980.664 / YD_CM  # the game's own constant (cm/s^2) in yards

RETAIL_MAX_DEEP_YARDS = 55.0
MIN_MAX_DEEP_YARDS = 55.0
MAX_MAX_DEEP_YARDS = 100.0
RETAIL_LOB_SPEED_YD_S = 20.0
MIN_ARC_LOB_SPEED_YD_S = 10.0
# Deep balls as elite NFL arms actually throw them: ~60 mph release, 3.2-3.9 s hang for
# 60-80 air yards, apex 13-20 yd. Retail's flat 20 yd/s past 40 yd was already close;
# this keeps the short game retail and slightly lengthens the very deep ball.
REALISTIC_LOBSPEED = ((6.0, 6.0), (10.0, 12.0), (20.0, 16.0), (45.0, 19.0), (80.0, 21.0))
# Arc by distance (b77 db1, 2026-10-17): keep the owner's retail short-game rule through 40 yd,
# never fly a deep lob slower than retail's 20 yd/s, and keep 76.2's flatter 80-yard bomb.
# The same eight-point header slot and FUN_002d8970 reader operands stay in use.
# At 45/60/80 yd: hang 2.25/2.93/3.81 s, modeled apex 6.8/11.5/19.5 yd (retail 2.25/3.00/4.00 s).
# Why not slower (76.2 flew 45 yd at 17.5 and 60 yd at 18.75 yd/s): the target solver
# FUN_002da8e0 leads the receiver by the hang and times the throw for the LOB ceiling, then
# the accuracy pass FUN_002d9700 pulls the point back to the bullet ceiling without retiming.
# A longer hang leads the receiver past that ceiling, so mid-arm deep balls came down 3-8 yd
# short of a receiver in stride, and the CPU's target grid (hold 0.75 speed estimate) judged
# deep men open for a ball 0.5 s quicker than the real lob. Native model: tools/b77/db1_deep_ball_probe.py.
# Hang never decreases through the deep band. Retail itself decreases from 6..10 yd;
# preserving those bytes takes precedence over globally monotonic hang.
ARC_BY_DISTANCE_LOBSPEED = ((6.0, 6.0), (10.0, 12.0), (20.0, 16.0), (35.0, 18.0), (40.0, 20.0),
                            (45.0, 20.0), (60.0, 20.5), (80.0, 21.0))

# The native Challenges branch can deliberately miscall a forward outlet as a
# lateral. Fall through to the existing velocity-sign test instead. This does
# not change targets, arcs, actual backward passes, or other challenge types.
FORWARD_PASS_RULING_VA = 0x2368DF
FORWARD_PASS_RULING_BEFORE = bytes.fromhex("751c")
FORWARD_PASS_RULING_AFTER = bytes.fromhex("9090")
FORWARD_PASS_RULING_GUARDS = (
    (0x236810, 0x18B, "d907cef815db3b6dd62ada313e7048a2ebf5f7abe0296137e6e46fd16d4138be"),
    (0xB7450, 0xBB, "328418a0bd1f9e7713bc1185148c79c26d471c41d014d37a8c729eaed4da3ac4"),
)


def forward_pass_ruling_status(payload: bytes) -> str:
    """Recognize the complete native classifier and its exact two-byte repair."""
    from .nfl2k5_cave_oracle import XbeImage
    try:
        image = XbeImage(payload)
        got = image.read(FORWARD_PASS_RULING_VA, 2)
        if got not in (FORWARD_PASS_RULING_BEFORE, FORWARD_PASS_RULING_AFTER):
            return "foreign"
        for va, size, digest in FORWARD_PASS_RULING_GUARDS:
            content = bytearray(image.read(va, size))
            if va <= FORWARD_PASS_RULING_VA < va + size:
                at = FORWARD_PASS_RULING_VA - va
                content[at:at + 2] = FORWARD_PASS_RULING_BEFORE
            if hashlib.sha256(content).hexdigest() != digest:
                return "foreign"
        section = image.section(FORWARD_PASS_RULING_VA, 2)
        native_section = next(s for s in _sections(payload) if s.raw_offset == section.raw)
        if payload[section.header + 36:section.header + 56] != section_digest(payload, native_section):
            return "foreign"
        return "retail" if got == FORWARD_PASS_RULING_BEFORE else "applied"
    except (ValueError, TypeError, IndexError, StopIteration, struct.error):
        return "foreign"


def apply_forward_pass_ruling(payload: bytes) -> tuple[bytes, dict[str, object]]:
    """Keep legal forward outlets forward; preserve the native backward branch."""
    from .nfl2k5_cave_oracle import XbeImage
    state = forward_pass_ruling_status(payload)
    if state == "foreign":
        raise ValueError("Foreign forward-pass classifier or section digest")
    image = XbeImage(payload)
    off = image.offset(FORWARD_PASS_RULING_VA, 2)
    section = image.section(FORWARD_PASS_RULING_VA, 2)
    digest_at = section.header + 36
    result = bytearray(payload)
    if state == "retail":
        result[off:off + 2] = FORWARD_PASS_RULING_AFTER
        native_section = next(s for s in _sections(payload) if s.raw_offset == section.raw)
        result[digest_at:digest_at + 20] = section_digest(result, native_section)
    result = bytes(result)
    if forward_pass_ruling_status(result) != "applied":
        raise ValueError("Forward-pass ruling postcondition failed")
    scopes = [(digest_at, digest_at + 20, ".text section SHA1"),
              (off, off + 2, "forward-pass Challenges branch")]
    outside = hashlib.sha256()
    cursor = 0
    edits = []
    for start, end, label in sorted(scopes):
        if payload[cursor:start] != result[cursor:start]:
            raise ValueError("Unexpected byte outside forward-pass repair scope")
        outside.update(payload[cursor:start])
        edits.append(dict(label=label, file_offset=hex(start), size=end - start,
                          before=payload[start:end].hex(), after=result[start:end].hex()))
        cursor = end
    if payload[cursor:] != result[cursor:] or len(payload) != len(result):
        raise ValueError("Unexpected byte outside forward-pass repair scope")
    outside.update(payload[cursor:])
    return result, dict(owner="nfl2k5_throw_tuning", label="forward-pass ruling",
                        source_sha256=hashlib.sha256(payload).hexdigest(),
                        patched_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        already_applied=state == "applied", edits=edits,
                        outside_scope_identical=True, outside_scope_sha256=outside.hexdigest(),
                        reservations=[dict(owner="nfl2k5_throw_tuning", start=hex(FORWARD_PASS_RULING_VA),
                                           end=hex(FORWARD_PASS_RULING_VA + 2), size=2,
                                           basis="pinned native forward-pass ruling; not a cave")])
# Historical profiles are recognised on read and upgraded on apply, never newly written.
HIGH_ARC_BAND_SPEED_YD_S = 12.0
HIGH_ARC_20260903_LOBSPEED = ((6.0, 6.0), (10.0, 12.0), (20.0, 16.0), (35.0, 18.0), (40.0, 20.0),
                            (45.0, HIGH_ARC_BAND_SPEED_YD_S), (60.0, HIGH_ARC_BAND_SPEED_YD_S), (63.0, 21.0))
# Beta 76.2 .. SOFTDRINK v0.6.1 (2026-10-02): slower 45..60 yd band; deep balls led past the
# arm ceiling (b77 db1). Recognised on read and upgraded on apply, never newly written.
TOUCH_BAND_20261002_LOBSPEED = ((6.0, 6.0), (10.0, 12.0), (20.0, 16.0), (35.0, 18.0), (40.0, 20.0),
                                (45.0, 17.5), (60.0, 18.75), (80.0, 21.0))
LEGACY_RELOCATED_LOBSPEEDS = {
    "2026-09-03 high arc": HIGH_ARC_20260903_LOBSPEED,
    "2026-10-02 touch band": TOUCH_BAND_20261002_LOBSPEED,
}
# The superseded five-point in-place profile (discs p..y of 9/3); recognised on read, never written.
LEGACY_ARC_BY_DISTANCE_LOBSPEED = ((6.0, 6.0), (20.0, 16.0), (45.0, HIGH_ARC_BAND_SPEED_YD_S),
                                   (60.0, HIGH_ARC_BAND_SPEED_YD_S), (63.0, 21.0))
IMAGE_BASE = 0x10000
# Relocated lob-speed table: 4 + 8 * 8 = 68 bytes at the tail of the certificate's
# AlternateSignatureKeys block (0x10254..0x10354, header page, mapped 1:1 at 0x10000, kernel-only
# at launch).  The widescreen cave owns 0x10254..0x102C4; nothing else in the tree touches the block.
ARC_TABLE_VA = 0x00010310
ARC_TABLE_END_VA = 0x00010354
# FUN_002d8970 (lob speed by distance, the table's ONLY reader; 9 callers, human and CPU alike):
LOBSPEED_COUNT_SITE_VA = 0x002D898B     # 8B 15 B8 BC 50 00   mov edx, dword ptr [0x50BCB8]
LOBSPEED_PAIRS_SITE_VA = 0x002D8992     # B9 BC BC 50 00      mov ecx, 0x50BCBC
# Retail certificate bytes at 0x10310..0x10354 (the pattern that must match before writing).
RETAIL_ARC_TABLE_SLOT = bytes.fromhex(
    "c09cbb6a33852f02452921d764c3eded0c779b160e924109bea4df8c738d157c7f7ee92d71ec2122d72bc761cb35a365b87f6eda0d2028c6db35afce174764ef0cb25c7c"
)
assert len(RETAIL_ARC_TABLE_SLOT) == ARC_TABLE_END_VA - ARC_TABLE_VA
assert RETAIL_ARC_TABLE_SLOT == widescreen_patch.RETAIL_ALT_KEYS[ARC_TABLE_VA - widescreen_patch.CAVE_VA:]
assert ARC_TABLE_VA >= widescreen_patch.CAVE_VA + len(widescreen_patch.cave_bytes())   # never overlap the widescreen cave

EXPECTED_XBE_SIZE = 11_948_032

ProgressSink = Callable[[str, int, int], None]


class ThrowTuningError(ValueError):
    """The requested throw-tuning operation is unsafe or impossible."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ThrowTuningError(message)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


# --------------------------------------------------------------------------
# Curve tables
@dataclass(frozen=True)
class Curve:
    name: str
    va: int                                     # VA of the count dword
    retail: tuple[tuple[float, float], ...]     # (x, y) in the units below
    x_unit: str                                  # "arm" (raw 0..1) or "yd"
    y_unit: str                                  # "yd" or "yd/s" (both cm-scaled)
    role: str

    @property
    def count(self) -> int:
        return len(self.retail)

    @property
    def size(self) -> int:
        return 4 + 8 * self.count

    @property
    def x_scale(self) -> float:
        return YD_CM if self.x_unit == "yd" else 1.0

    def encode(self, pairs: Sequence[tuple[float, float]]) -> bytes:
        _require(len(pairs) == self.count,
                 f"{self.name}: {len(pairs)} points given, table holds {self.count}")
        out = struct.pack("<I", self.count)
        for x, y in pairs:
            out += struct.pack("<ff", float(x) * self.x_scale, float(y) * YD_CM)
        return out

    def decode(self, blob: bytes) -> tuple[tuple[float, float], ...]:
        _require(len(blob) >= self.size, f"{self.name}: short table")
        count = struct.unpack_from("<I", blob, 0)[0]
        _require(count == self.count,
                 f"{self.name}: count word {count} != {self.count}")
        # float32 holds yards*91.44 to ~1e-4 yd; round to what the game can
        # distinguish so a decode(encode(x)) round trip is the identity.
        x_digits = 6 if self.x_unit == "arm" else 3
        return tuple(
            (
                round(struct.unpack_from("<f", blob, 4 + 8 * i)[0] / self.x_scale, x_digits),
                round(struct.unpack_from("<f", blob, 8 + 8 * i)[0] / YD_CM, 3),
            )
            for i in range(count)
        )

    @property
    def retail_bytes(self) -> bytes:
        return self.encode(self.retail)


CURVES: dict[str, Curve] = {
    "bullet": Curve(
        "bullet", 0x50BDC0,
        ((0.0, 25.0), (0.65, 35.0), (0.85, 45.0), (0.95, 50.0), (1.0, 55.0)),
        "arm", "yd", "max target distance, button held (and the deep re-clamp)",
    ),
    "lob": Curve(
        "lob", 0x50BD8C,
        ((0.0, 20.0), (0.5, 35.0), (0.65, 50.0), (0.85, 60.0), (0.95, 65.0), (1.0, 75.0)),
        "arm", "yd", "max target distance, lob",
    ),
    "anim": Curve(
        "anim", 0x50BD58,
        ((0.0, 20.0), (0.2, 30.0), (0.3, 50.0), (0.5, 60.0), (0.9, 70.0), (1.0, 80.0)),
        "arm", "yd", "throw-animation selector threshold (not edited)",
    ),
    "lobspeed": Curve(
        "lobspeed", 0x50BCB8,
        ((6.0, 6.0), (10.0, 12.0), (20.0, 16.0), (35.0, 18.0), (40.0, 20.0)),
        "yd", "yd/s", "horizontal ball speed by distance, lob",
    ),
    "bulletspeed": Curve(
        "bulletspeed", 0x50BC8C,
        ((4.0, 13.0), (10.0, 18.0), (15.0, 24.0), (25.0, 28.0), (35.0, 30.0)),
        "yd", "yd/s", "horizontal ball speed by distance, full hold (not edited)",
    ),
}
EDITABLE_CURVES = ("bullet", "lob", "lobspeed")


def interpolate(pairs: Sequence[tuple[float, float]], x: float) -> float:
    """The game's lookup: clamp at both ends, linear between points."""

    _require(len(pairs) >= 1, "empty curve")
    if x <= pairs[0][0]:
        return float(pairs[0][1])
    if x >= pairs[-1][0]:
        return float(pairs[-1][1])
    for (xa, ya), (xb, yb) in zip(pairs, pairs[1:]):
        if xa <= x <= xb:
            if xb == xa:
                return float(yb)
            return float(ya) + (float(yb) - float(ya)) * (x - xa) / (xb - xa)
    return float(pairs[-1][1])


def validate_pairs(curve: Curve, pairs: Sequence[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    _require(len(pairs) == curve.count,
             f"{curve.name}: table holds {curve.count} points, {len(pairs)} given; "
             "tables cannot grow or shrink in place")
    out: list[tuple[float, float]] = []
    for x, y in pairs:
        x = float(x)
        y = float(y)
        _require(x == x and y == y and abs(x) != float("inf") and abs(y) != float("inf"),
                 f"{curve.name}: non-finite point")
        if curve.x_unit == "arm":
            _require(0.0 <= x <= 1.0, f"{curve.name}: x {x} outside 0..1")
        else:
            _require(0.0 < x <= 150.0, f"{curve.name}: x {x} yd is not sane")
        _require(0.0 < y <= 150.0, f"{curve.name}: {y} {curve.y_unit} is not sane")
        out.append((x, y))
    for (xa, _ya), (xb, _yb) in zip(out, out[1:]):
        _require(xa < xb, f"{curve.name}: x must be strictly ascending")
    return tuple(out)


# --------------------------------------------------------------------------
# Slider model
@dataclass(frozen=True)
class TuningSettings:
    max_deep_yards: float = RETAIL_MAX_DEEP_YARDS
    arc: float = 0.0
    realistic_flight: bool = False
    # Retail through 40 yd, realistic deep flight with extra touch (overrides arc and realistic_flight for the
    # lob-speed table only; the distance ceiling still comes from ``max_deep_yards``)
    arc_by_distance: bool = False

    def validated(self) -> "TuningSettings":
        _require(MIN_MAX_DEEP_YARDS <= self.max_deep_yards <= MAX_MAX_DEEP_YARDS,
                 f"max deep distance {self.max_deep_yards} outside "
                 f"{MIN_MAX_DEEP_YARDS:g}..{MAX_MAX_DEEP_YARDS:g} yards")
        _require(0.0 <= self.arc <= 1.0, f"arc {self.arc} outside 0..1")
        return self


_BULLET_AT_80 = (25.0, 38.0, 52.0, 66.0, 80.0)
_LOB_AT_80 = (20.0, 35.0, 50.0, 60.0, 72.0, 80.0)


def curves_for(settings: TuningSettings) -> dict[str, tuple[tuple[float, float], ...]]:
    """Map the two sliders onto the three editable curves.

    The shape between retail (55) and the witnessed 80-yard scale is linear in
    the ceiling and extrapolates the same way to 100.  The lob curve is held at
    or above the bullet curve at every shared x so the bullet curve remains the
    deciding deep clamp (``FUN_002d9700`` takes ``max(bullet, lob/2)`` after
    ``FUN_002da8e0`` clamps to lob for forced-lob deep throws).
    """

    settings = settings.validated()
    t = (settings.max_deep_yards - RETAIL_MAX_DEEP_YARDS) / (80.0 - RETAIL_MAX_DEEP_YARDS)
    bullet_retail = CURVES["bullet"].retail
    bullet = tuple(
        (x, round(y + (y80 - y) * t, 3))
        for (x, y), y80 in zip(bullet_retail, _BULLET_AT_80)
    )
    lob_retail = CURVES["lob"].retail
    lob_scaled = [
        (x, round(y + (y80 - y) * t, 3))
        for (x, y), y80 in zip(lob_retail, _LOB_AT_80)
    ]
    lob: list[tuple[float, float]] = []
    for x, y in lob_scaled:
        # Retail already keeps lob >= bullet from arm 0.5 upward (the only
        # region a real passer occupies); hold that invariant there against the
        # interpolated bullet value, and leave the arm-0 point alone so retail
        # settings reproduce retail bytes.
        if x >= 0.5:
            y = max(y, math.ceil(interpolate(bullet, x) * 1000.0) / 1000.0)
        lob.append((x, round(y, 3)))
    # The very top of the lob curve must be the ceiling itself.
    lob[-1] = (lob[-1][0], max(lob[-1][1], settings.max_deep_yards))
    # ``arc_by_distance`` is not an in-place table: it relocates the reader to the eight-point
    # ARC_BY_DISTANCE_LOBSPEED (see apply_arc_table); the .rdata table then keeps whatever the other
    # flags say (unused by the game once relocated, but it round-trips the settings on read-back).
    if settings.realistic_flight:
        lobspeed = REALISTIC_LOBSPEED
    elif settings.arc <= 0.0:
        lobspeed = CURVES["lobspeed"].retail
    else:
        knee = max(40.0, settings.max_deep_yards - 25.0)
        end_speed = RETAIL_LOB_SPEED_YD_S - (RETAIL_LOB_SPEED_YD_S - MIN_ARC_LOB_SPEED_YD_S) * settings.arc
        lobspeed = (
            (6.0, 6.0), (10.0, 12.0), (20.0, 16.0),
            (knee, RETAIL_LOB_SPEED_YD_S),
            (settings.max_deep_yards, round(end_speed, 3)),
        )
    result = {
        "bullet": validate_pairs(CURVES["bullet"], bullet),
        "lob": validate_pairs(CURVES["lob"], tuple(lob)),
        "lobspeed": validate_pairs(CURVES["lobspeed"], lobspeed),
    }
    for x_b, y_b in result["bullet"]:
        if x_b >= 0.5:
            _require(interpolate(result["lob"], x_b) >= y_b - 1e-6,
                     "internal: lob curve fell below the bullet curve")
    return result


def effective_lobspeed(settings: TuningSettings,
                       curves: Mapping[str, Sequence[tuple[float, float]]] | None = None) -> tuple[tuple[float, float], ...]:
    """The lob-speed table the game actually reads for ``settings``: the relocated eight-point
    profile with ``arc_by_distance``, otherwise the in-place table."""

    if settings.arc_by_distance:
        return ARC_BY_DISTANCE_LOBSPEED
    return tuple((curves or curves_for(settings))["lobspeed"])


@dataclass(frozen=True)
class PreviewRow:
    arm: float
    deep_cap_yards: float
    hang_seconds: float
    apex_yards: float


PREVIEW_ARMS = (0.70, 0.80, 0.85, 0.90, 0.95, 0.99, 1.00)


def preview(curves: Mapping[str, Sequence[tuple[float, float]]],
            arms: Iterable[float] = PREVIEW_ARMS) -> tuple[PreviewRow, ...]:
    """Deep-ball ceiling, hang time and apex height per effective arm.

    Deep throws are forced lobs, so the ceiling is ``max(bullet, lob/2)`` with
    ``lob >= bullet`` in every curve set this module writes; the flight time is
    ``distance / lobspeed(distance)`` and the launch is ballistic, so the apex
    is ``g * t^2 / 8``.
    """

    rows = []
    for arm in arms:
        cap = max(interpolate(curves["bullet"], arm), interpolate(curves["lob"], arm) / 2.0)
        cap = min(cap, interpolate(curves["lob"], arm))
        speed = interpolate(curves["lobspeed"], cap)
        hang = cap / speed if speed > 0 else 0.0
        apex = GRAVITY_YD_S2 * hang * hang / 8.0
        rows.append(PreviewRow(arm, round(cap, 2), round(hang, 2), round(apex, 1)))
    return tuple(rows)


# --------------------------------------------------------------------------
# Locating and reading
def _regular_non_link(path: Path) -> os.stat_result:
    info = path.lstat()
    _require(not stat.S_ISLNK(info.st_mode), f"refusing a symlink: {path}")
    _require(stat.S_ISREG(info.st_mode), f"not a regular file: {path}")
    return info


def _resolve_source(path: Path | str) -> Path:
    """Refuse symlinks on the path as given, then resolve it."""

    given = Path(path).expanduser()
    _require(given.exists(), f"source does not exist: {given}")
    _regular_non_link(given)
    return given.resolve(strict=True)


def locate_curve(payload: bytes, curve: Curve) -> int:
    """File offset of ``curve``: its exact retail bytes must sit where the section
    table says the VA lives; an already-edited table is accepted only at that
    same offset and only if the count word still matches."""

    sections = _sections(payload)
    expected: int | None = None
    for section in sections:
        if section.virtual_address <= curve.va < section.virtual_address + section.raw_size:
            expected = section.raw_offset + (curve.va - section.virtual_address)
            break
    _require(expected is not None, f"{curve.name}: VA 0x{curve.va:x} is in no section")
    _require(expected + curve.size <= len(payload), f"{curve.name}: table runs past the file")
    hits: list[int] = []
    start = payload.find(curve.retail_bytes)
    while start >= 0:
        hits.append(start)
        start = payload.find(curve.retail_bytes, start + 1)
    if hits:
        _require(hits == [expected],
                 f"{curve.name}: retail bytes found at {[hex(h) for h in hits]} but the "
                 f"section table places the table at 0x{expected:x}")
    else:
        count = struct.unpack_from("<I", payload, expected)[0]
        _require(count == curve.count,
                 f"{curve.name}: table at 0x{expected:x} is neither retail nor a "
                 "same-count edit; refusing to guess")
    return expected


def read_curves(payload: bytes) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for name, curve in CURVES.items():
        offset = locate_curve(payload, curve)
        blob = payload[offset: offset + curve.size]
        out[name] = {
            "va": f"0x{curve.va:x}",
            "file_offset": f"0x{offset:x}",
            "retail": blob == curve.retail_bytes,
            "points": curve.decode(blob),
            "x_unit": curve.x_unit,
            "y_unit": curve.y_unit,
            "role": curve.role,
            "editable": name in EDITABLE_CURVES,
        }
    return out


def infer_settings(curves: Mapping[str, Mapping[str, object]], arc_table: str | None = None) -> TuningSettings:
    """Best-effort slider positions for a set of read curves (for display).

    ``arc_table`` is :func:`arc_table_status` of the same executable ("applied" or
    "legacy_high_arc" = a relocated eight-point profile is live); the five-point profile also reads as
    ``arc_by_distance`` so older discs and packs keep their label."""

    bullet = curves["bullet"]["points"]  # type: ignore[index]
    ceiling = float(bullet[-1][1])  # type: ignore[index]
    ceiling = min(max(ceiling, MIN_MAX_DEEP_YARDS), MAX_MAX_DEEP_YARDS)
    speed = curves["lobspeed"]["points"]  # type: ignore[index]
    realistic = tuple(speed) == tuple((x, y) for x, y in REALISTIC_LOBSPEED)
    legacy = tuple(speed) == tuple((x, y) for x, y in LEGACY_ARC_BY_DISTANCE_LOBSPEED)
    by_distance = arc_table in ("applied", "legacy_high_arc") or legacy
    end_speed = float(speed[-1][1])  # type: ignore[index]
    if realistic or legacy or end_speed >= RETAIL_LOB_SPEED_YD_S - 1e-6:
        arc = 0.0
    else:
        arc = (RETAIL_LOB_SPEED_YD_S - end_speed) / (RETAIL_LOB_SPEED_YD_S - MIN_ARC_LOB_SPEED_YD_S)
        arc = min(max(arc, 0.0), 1.0)
    return TuningSettings(round(ceiling, 2), round(arc, 3), realistic, by_distance)


# --------------------------------------------------------------------------
# Arc by distance: the relocated lob-speed table (header) + the two operand repoints (.text)
ARC_TABLE_CURVE = Curve("lobspeed_relocated", ARC_TABLE_VA, ARC_BY_DISTANCE_LOBSPEED, "yd", "yd/s",
                        "horizontal ball speed by distance, lob (relocated eight-point profile)")
RETAIL_COUNT_OPERAND = b"\x8b\x15" + struct.pack("<I", CURVES["lobspeed"].va)
PATCHED_COUNT_OPERAND = b"\x8b\x15" + struct.pack("<I", ARC_TABLE_VA)
RETAIL_PAIRS_OPERAND = b"\xb9" + struct.pack("<I", CURVES["lobspeed"].va + 4)
PATCHED_PAIRS_OPERAND = b"\xb9" + struct.pack("<I", ARC_TABLE_VA + 4)


def _header_offset(payload: bytes, va: int) -> int:
    header_size = struct.unpack_from("<I", payload, 0x108)[0]
    _require(IMAGE_BASE <= va < IMAGE_BASE + header_size, f"VA 0x{va:x} is not inside the XBE header")
    return va - IMAGE_BASE


def _text_offset(payload: bytes, va: int) -> tuple[int, _Section]:
    for section in _sections(payload):
        if section.virtual_address <= va < section.virtual_address + section.raw_size:
            return section.raw_offset + (va - section.virtual_address), section
    raise ThrowTuningError(f"VA 0x{va:x} is in no section")


def _arc_table_sites(payload: bytes) -> list[tuple[str, int, bytes, bytes, int | None]]:
    table = ARC_TABLE_CURVE.encode(ARC_BY_DISTANCE_LOBSPEED)
    _require(len(table) == len(RETAIL_ARC_TABLE_SLOT), "relocated table does not fill its slot exactly")
    count_off, count_section = _text_offset(payload, LOBSPEED_COUNT_SITE_VA)
    pairs_off, pairs_section = _text_offset(payload, LOBSPEED_PAIRS_SITE_VA)
    return [
        ("arc_table", _header_offset(payload, ARC_TABLE_VA), RETAIL_ARC_TABLE_SLOT, table, None),
        ("lobspeed_count_operand", count_off, RETAIL_COUNT_OPERAND, PATCHED_COUNT_OPERAND, count_section.index),
        ("lobspeed_pairs_operand", pairs_off, RETAIL_PAIRS_OPERAND, PATCHED_PAIRS_OPERAND, pairs_section.index),
    ]


def _legacy_relocated_label(blob: bytes) -> str | None:
    for label, points in LEGACY_RELOCATED_LOBSPEEDS.items():
        if blob == ARC_TABLE_CURVE.encode(points):
            return label
    return None


def arc_table_status(payload: bytes) -> str:
    """'retail', 'applied', 'legacy_high_arc' (an older relocated profile: 2026-09-03 high arc
    or the 2026-10-02 touch band, both upgraded on apply), or 'foreign'."""

    try:
        sites = _arc_table_sites(payload)
    except (ThrowTuningError, ValueError, struct.error, IndexError):
        return "foreign"
    states = set()
    for label, off, before, after, _section in sites:
        got = payload[off: off + len(before)]
        if label == "arc_table" and _legacy_relocated_label(got) is not None:
            states.add("legacy_high_arc")
        else:
            states.add("retail" if got == before else "applied" if got == after else "foreign")
    if states == {"retail"}:
        return "retail"
    if states == {"applied"}:
        return "applied"
    if states == {"applied", "legacy_high_arc"}:
        return "legacy_high_arc"
    return "foreign"


def read_arc_table(payload: bytes) -> dict[str, object]:
    state = arc_table_status(payload)
    points = None
    label = {"retail": "retail lob speed", "applied": "arc by distance (realistic deep flight)",
             "legacy_high_arc": "arc by distance (2026-09-03 high arc)",
             "foreign": "unrecognised arc table"}[state]
    upgrade_required = state == "legacy_high_arc"
    if state in ("applied", "legacy_high_arc"):
        off = _header_offset(payload, ARC_TABLE_VA)
        points = ARC_TABLE_CURVE.decode(payload[off: off + ARC_TABLE_CURVE.size])
        legacy = _legacy_relocated_label(payload[off: off + ARC_TABLE_CURVE.size])
        if state == "legacy_high_arc" and legacy is not None:
            label = f"arc by distance ({legacy})"
    elif state == "retail":
        curve = CURVES["lobspeed"]
        off = locate_curve(payload, curve)
        if payload[off: off + curve.size] == curve.encode(LEGACY_ARC_BY_DISTANCE_LOBSPEED):
            label = "arc by distance (legacy five-point high arc)"
            upgrade_required = True
    return {"state": state, "label": label, "upgrade_required": upgrade_required,
            "va": f"0x{ARC_TABLE_VA:x}", "points": points,
            "reader": {"count_operand": f"0x{LOBSPEED_COUNT_SITE_VA:x}", "pairs_operand": f"0x{LOBSPEED_PAIRS_SITE_VA:x}"}}


def apply_arc_table(payload: bytes) -> tuple[bytes, dict[str, object]]:
    """Write the eight-point table into the header slot and repoint FUN_002d8970's two operands."""

    state = arc_table_status(payload)
    _require(state in ("retail", "legacy_high_arc"), f"arc-by-distance sites are {state}, not retail or upgradeable")
    buf = bytearray(payload)
    sections = _sections(payload)
    touched: set[int] = set()
    edits = []
    digest_edits = []
    for label, off, before, after, section_index in _arc_table_sites(payload):
        before = payload[off: off + len(after)]
        buf[off: off + len(after)] = after
        if section_index is not None:
            touched.add(section_index)
        edits.append({"label": label, "file_offset": f"0x{off:x}", "before": before.hex(), "after": after.hex()})
    for section in sections:
        if section.index in touched:
            d = section.header_offset + 36
            buf[d: d + 20] = section_digest(bytes(buf), section)
            digest_edits.append({"section": section.index, "file_offset": f"0x{d:x}",
                                 "before": payload[d:d + 20].hex(), "after": bytes(buf[d:d + 20]).hex()})
    patched = bytes(buf)
    _require(arc_table_status(patched) == "applied", "post-apply verification failed")
    changed = sum(1 for a, b in zip(payload, patched) if a != b)
    return patched, {"edits": edits, "changed_bytes": changed, "sections_repinned": sorted(touched),
                     "digest_edits": digest_edits,
                     "source_state": state, "source_sha256": _digest(payload), "patched_sha256": _digest(patched),
                     "points": list(ARC_BY_DISTANCE_LOBSPEED)}


def revert_arc_table(payload: bytes, receipt: Mapping[str, object]) -> bytes:
    """Restore the exact pre-apply bytes, including an old high-arc table on upgrade."""
    _require(_digest(payload) == receipt.get("patched_sha256"), "arc revert source does not match receipt")
    buf = bytearray(payload)
    sites = _arc_table_sites(payload)
    edits = receipt.get("edits", [])
    _require(isinstance(edits, list) and len(edits) == len(sites), "invalid arc revert receipt")
    for edit, (label, off, before, after, _section) in zip(edits, sites):
        _require(edit["label"] == label and edit["file_offset"] == f"0x{off:x}", "arc revert site mismatch")
        original = bytes.fromhex(edit["before"])
        _require(len(original) == len(before) and edit["after"] == after.hex()
                 and payload[off: off + len(after)] == after, "arc revert bytes mismatch")
        buf[off: off + len(original)] = original
    sections = [s for s in _sections(payload) if s.index in {site[4] for site in sites if site[4] is not None}]
    digests = receipt.get("digest_edits", [])
    _require(isinstance(digests, list) and len(digests) == len(sections), "invalid arc revert digests")
    for edit, section in zip(digests, sections):
        d = section.header_offset + 36
        original = bytes.fromhex(edit["before"])
        _require(edit["section"] == section.index and edit["file_offset"] == f"0x{d:x}"
                 and len(original) == 20 and edit["after"] == payload[d:d + 20].hex(), "arc revert digest mismatch")
        buf[d:d + 20] = original
    restored = bytes(buf)
    _require(_digest(restored) == receipt.get("source_sha256"), "arc revert verification failed")
    return restored


def _guardian_image_status(path: Path) -> str:
    # Resource compiler stays lazy for standalone executable readers.
    try:
        from . import nfl2k5_guardian_cap as cap
        return cap.image_status(path)
    except Exception:  # noqa: BLE001 - an unreadable resource is never an applied patch
        return "foreign"


def _espn25_rosters_image_status(path: Path) -> str:
    # The historic moment rosters live in the archive, never in the executable: retail / applied / foreign.
    try:
        return espn25_rosters_patch.image_status(path)
    except Exception:  # noqa: BLE001 - an unreadable resource is never an applied patch
        return "foreign"


def read_xbe(xbe_path: Path | str) -> dict[str, object]:
    path = _resolve_source(xbe_path)
    payload = path.read_bytes()
    curves = read_curves(payload)
    arc_table = read_arc_table(payload)
    return {
        "schema": READ_SCHEMA,
        "container": "xbe",
        "arc_table": arc_table,
        "catch_slider": catch_slider_patch.status(payload),
        "accel_ramp": accel_ramp_patch.status(payload),
        "draft_ai": draft_ai_patch.status(payload),
        "draft_class": draft_class_patch.status(payload),
        "edge_rename": edge_rename_patch.status(payload),
        "returner_fix": returner_fix_patch.status(payload),
        "franchise_economy": franchise_economy_patch.status(payload),
        "progression": progression_patch.status(payload),
        "scheme_labels": scheme_labels_patch.status(payload),
        "camera": camera_patch.status(payload),
        "kick_rules": kick_rules_patch.status(payload),
        "cpu_kick_aim": cpu_kick_aim_patch.status(payload),
        "dynamic_kickoff": dynamic_kickoff_patch.status(payload),
        "dynamic_kickoff_settings": dynamic_kickoff_patch.read_settings(payload),
        "depth_chart_rows": depth_chart_rows_patch.status(payload),
        "practice_squad": practice_squad_patch.status(payload),
        "practice_reserves": practice_reserves_patch.status(payload),
        "depth_locks": depth_locks_patch.status(payload),
        "screen_timing": "n/a",
        "guardian_cap": "n/a",
        "season_cap": season_cap_patch.status(payload),
        **_grown_status_fields(payload),
        "xbe_space": xbe_space_patch.status(payload),
        "kickoff_relocated": kickoff_relocated_patch.status(payload),
        "scorebug_runtime": scorebug_runtime_patch.status(payload),
        "scorebug_xbe": scorebug_reference.xbe_status(payload),
        "espn25_rosters": "n/a",
        "music_metadata_patch": music_metadata_patch.status(payload),
        **_music_status(payload),
        "kickoff_relocated_settings": kickoff_relocated_patch.read_settings(payload),
        "playoff_picture": playoff_picture_patch.status(payload),
        "kick_power": _kick_power_status(payload),
        "widescreen": widescreen_patch.status(payload),
        "overtime": overtime_patch.status(payload),
        "team_column": team_column_patch.status(payload),
        "seven_on_seven": seven_on_seven_patch.status(payload),
        "position_row": position_row_patch.status(payload),
        "probowl_order": probowl_order_patch.status(payload),
        "elbow_options": elbow_options_patch.status(payload),
        "the1wam_lineman_rating": lineman_rating_patch.status(payload),
        "xemu_display_list_fix": display_list_patch.status(payload),
        "resource_load_guard": resource_load_guard_patch.status(payload),
        "loader_wakeup_fix": loader_wakeup_patch.status(payload),
        "rb_rename": rb_rename_patch.status(payload),
        "trophy_room": trophy_room_patch.status(payload),
        "name_keyboard": name_keyboard_patch.status(payload),
        "penalties": penalties_patch.status(payload),
        "uniform_choice": uniform_choice_patch.status(payload),
        "uniform_choice_mode": uniform_choice_patch.applied_mode(payload),
        "kick_laces": kick_laces_patch.status(payload),
        "punter_holder": punter_holder_patch.build_status(payload),
        "franchise_practice": franchise_practice_patch.status(payload),
        "prospect_names": prospect_names_patch.xbe_status(payload),
        "player_star": player_star_patch.status(payload),
        "boot_logo": boot_logo.status(payload),
        "path": str(path),
        "xbe_sha256": _digest(payload),
        "matches_retail_sha256": _digest(payload) == RETAIL_XBE_SHA256,
        "curves": curves,
        "settings": infer_settings(curves, str(arc_table["state"])),
    }


# --------------------------------------------------------------------------
# Disc images: find default.xbe inside an XDVDFS image
def _xdvdfs_module():
    """The proven XDVDFS reader lives in tools/; import it lazily so the core
    module has no import-time dependency on the tools directory layout."""

    try:
        import nfl_uniform_color_xiso_direct_patch as xc  # type: ignore
        return xc
    except ImportError:
        import sys
        tools = Path(__file__).resolve().parents[2] / "tools"
        if str(tools) not in sys.path:
            sys.path.insert(0, str(tools))
        import nfl_uniform_color_xiso_direct_patch as xc  # type: ignore
        return xc


def _open_binary(path: Path, flags: int) -> int:
    return os.open(
        path,
        flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_BINARY", 0),
    )


def image_xbe_extent(descriptor: int, size: int) -> tuple[int, int]:
    """(byte offset, size) of default.xbe inside an XDVDFS image.

    Resolved through the image's directory (whatever the game partition's base
    and wherever the file was placed), never assumed from the retail rip."""

    xc = _xdvdfs_module()
    try:
        offset, length = xc.xbe_extent(descriptor, size)
    except xc.PatchError as exc:
        raise ThrowTuningError(f"disc image has no default.xbe: {exc}") from exc
    if length != EXPECTED_XBE_SIZE:
        _require(length in (depth_chart_storage.FILE_SIZE, *xbe_space_patch.accepted_file_sizes()),
                 f"default.xbe inside the image is {length} bytes, not the retail size or a recognised grown size")
        candidate = platform_compat.pread(descriptor, length, offset)
        _require(len(candidate) == length
                 and depth_chart_storage.recognized_grown_xbe(candidate),
                 "larger default.xbe has a foreign or incomplete grown layout")
    return int(offset), int(length)


def _edge_disc_status(descriptor: int, size: int) -> dict[str, object]:
    """Status of the EDGE-rename disc sites (historic-roster names, trivia) in an open image."""

    entries, _directory = _xdvdfs_module().parse_xdvdfs(descriptor, size)
    try:
        return edge_rename_patch.disc_status(descriptor, entries)
    except edge_rename_patch.EdgeRenameError as exc:
        return {"status": "foreign", "reason": str(exc)}


def read_image(image_path: Path | str) -> dict[str, object]:
    path = _resolve_source(image_path)
    descriptor = _open_binary(path, os.O_RDONLY)
    try:
        size = os.fstat(descriptor).st_size
        offset, length = image_xbe_extent(descriptor, size)
        payload = platform_compat.pread(descriptor, length, offset)
        disc_status = _edge_disc_status(descriptor, size)
    finally:
        os.close(descriptor)
    _require(len(payload) == length, "short read of default.xbe from the image")
    curves = read_curves(payload)
    arc_table = read_arc_table(payload)
    return {
        "schema": READ_SCHEMA,
        "container": "xiso",
        "arc_table": arc_table,
        "catch_slider": catch_slider_patch.status(payload),
        "accel_ramp": accel_ramp_patch.status(payload),
        "draft_ai": draft_ai_patch.status(payload),
        "draft_class": draft_class_patch.status(payload),
        "edge_rename": edge_rename_patch.status(payload),
        "edge_rename_disc": disc_status,
        "returner_fix": returner_fix_patch.status(payload),
        "franchise_economy": franchise_economy_patch.status(payload),
        "progression": progression_patch.status(payload),
        "scheme_labels": scheme_labels_patch.status(payload),
        "camera": camera_patch.status(payload),
        "kick_rules": kick_rules_patch.status(payload),
        "cpu_kick_aim": cpu_kick_aim_patch.status(payload),
        "dynamic_kickoff": dynamic_kickoff_patch.status(payload),
        "dynamic_kickoff_settings": dynamic_kickoff_patch.read_settings(payload),
        "depth_chart_rows": depth_chart_rows_patch.status(payload),
        "practice_squad": practice_squad_patch.status(payload),
        "practice_reserves": practice_reserves_patch.status(payload),
        "depth_locks": depth_locks_patch.status(payload),
        "screen_timing": "unchecked",
        "guardian_cap": _guardian_image_status(path),
        "espn25_rosters": _espn25_rosters_image_status(path),
        "guardian_overlay_resources": guardian_resources.image_status(path),
        "roster_arena_resource": roster_arena_image.image_status(path),
        "scorebug_runtime_resources": scorebug_reference.runtime_image_status(path),
        "season_cap": season_cap_patch.status(payload),
        **_grown_status_fields(payload),
        "xbe_space": xbe_space_patch.status(payload),
        "kickoff_relocated": kickoff_relocated_patch.status(payload),
        "scorebug_runtime": scorebug_runtime_patch.status(payload),
        "scorebug_xbe": scorebug_reference.xbe_status(payload),
        "music_metadata_patch": music_metadata_patch.status(payload),
        **_music_status(payload),
        "kickoff_relocated_settings": kickoff_relocated_patch.read_settings(payload),
        "playoff_picture": playoff_picture_patch.status(payload),
        "kick_power": _kick_power_status(payload),
        "widescreen": widescreen_patch.status(payload),
        "overtime": overtime_patch.status(payload),
        "team_column": team_column_patch.status(payload),
        "seven_on_seven": seven_on_seven_patch.status(payload),
        "position_row": position_row_patch.status(payload),
        "probowl_order": probowl_order_patch.status(payload),
        "elbow_options": elbow_options_patch.status(payload),
        "the1wam_lineman_rating": lineman_rating_patch.status(payload),
        "xemu_display_list_fix": display_list_patch.status(payload),
        "resource_load_guard": resource_load_guard_patch.status(payload),
        "loader_wakeup_fix": loader_wakeup_patch.status(payload),
        "rb_rename": rb_rename_patch.status(payload),
        "trophy_room": trophy_room_patch.status(payload),
        "name_keyboard": name_keyboard_patch.status(payload),
        "penalties": penalties_patch.status(payload),
        "uniform_choice": uniform_choice_patch.status(payload),
        "uniform_choice_mode": uniform_choice_patch.applied_mode(payload),
        "kick_laces": kick_laces_patch.status(payload),
        "punter_holder": punter_holder_patch.build_status(payload),
        "franchise_practice": franchise_practice_patch.status(payload),
        "prospect_names": prospect_names_patch.xbe_status(payload),
        "player_star": player_star_patch.status(payload),
        "boot_logo": boot_logo.status(payload),
        "path": str(path),
        "xbe_byte_offset": offset,
        "xbe_sha256": _digest(payload),
        "matches_retail_sha256": _digest(payload) == RETAIL_XBE_SHA256,
        "curves": curves,
        "settings": infer_settings(curves, str(arc_table["state"])),
    }


def is_disc_image(path: Path | str) -> bool:
    """True when the file looks like an XDVDFS image rather than an XBE.

    The filesystem header is at 0x10000 of the GAME PARTITION, which is byte 0
    of an extracted .xiso but sits 0x18300000 / 0x0FD90000 / 0x02080000 further
    in on a raw disc read.  Checking file offset 0x10000 alone called every raw
    dump "not a disc", so the partition is located the same way every reader
    of the image locates it."""

    path = Path(path)
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except OSError:
        return False
    try:
        if platform_compat.pread(descriptor, 4, 0) == b"XBEH":
            return False
        xc = _xdvdfs_module()
        try:
            xc.locate_xdvdfs_base(descriptor, os.fstat(descriptor).st_size, require_entry=None)
        except xc.PatchError:
            return False
        return True
    except OSError:
        return False
    finally:
        os.close(descriptor)


def read_any(path: Path | str) -> dict[str, object]:
    return read_image(path) if is_disc_image(path) else read_xbe(path)


def read_scheme_states(path: Path | str) -> dict[str, object]:
    """The container and the three executable-side states the Rosters page reads to name a disc's position scheme
    (``edge_rename``, ``edge_rename_disc`` for an image, ``scheme_labels``), without ``read_any``'s other ~150 status functions.

    ``read_any`` is the whole Build read: 50 s on a retail disc and over 3 minutes on a SOFTDRINK one, and the Rosters page ran it
    on the window's own thread to learn these. The values are the ones ``read_xbe`` and ``read_image`` report (b780 studio1)."""

    resolved = _resolve_source(path)
    if not is_disc_image(resolved):
        payload = resolved.read_bytes()
        return {"container": "xbe", "edge_rename": edge_rename_patch.status(payload),
                "scheme_labels": scheme_labels_patch.status(payload)}
    descriptor = _open_binary(resolved, os.O_RDONLY)
    try:
        size = os.fstat(descriptor).st_size
        offset, length = image_xbe_extent(descriptor, size)
        payload = platform_compat.pread(descriptor, length, offset)
        disc_status = _edge_disc_status(descriptor, size)
    finally:
        os.close(descriptor)
    _require(len(payload) == length, "short read of default.xbe from the image")
    return {"container": "xiso", "edge_rename": edge_rename_patch.status(payload),
            "edge_rename_disc": disc_status, "scheme_labels": scheme_labels_patch.status(payload)}


# --------------------------------------------------------------------------
# Patching
def plan_patch(payload: bytes, wanted: Mapping[str, Sequence[tuple[float, float]]]) -> tuple[bytes, dict[str, object]]:
    """Apply ``wanted`` curves to ``payload`` (an XBE) and return the patched
    bytes plus a receipt.  Curves already equal to the request are skipped; if
    nothing changes the request is refused."""

    _require(bool(wanted), "no curve changes were requested")
    for name in wanted:
        _require(name in EDITABLE_CURVES,
                 f"{name} is not an editable curve ({', '.join(EDITABLE_CURVES)})")
    buf = bytearray(payload)
    sections = _sections(payload)
    changes: list[dict[str, object]] = []
    touched: set[int] = set()
    expected_changed: set[int] = set()
    for name, pairs in wanted.items():
        curve = CURVES[name]
        pairs = validate_pairs(curve, pairs)
        offset = locate_curve(payload, curve)
        before = payload[offset: offset + curve.size]
        after = curve.encode(pairs)
        _require(before[:4] == after[:4], f"{name}: count word would change")
        if before == after:
            continue
        buf[offset: offset + curve.size] = after
        section = _section_for_offset(sections, offset)
        touched.add(section.index)
        expected_changed.update(offset + i for i, (a, b) in enumerate(zip(before, after)) if a != b)
        changes.append({
            "curve": name,
            "va": f"0x{curve.va:x}",
            "file_offset": f"0x{offset:x}",
            "before": curve.decode(before),
            "after": curve.decode(after),
            "before_hex": before.hex(),
            "after_hex": after.hex(),
        })
    _require(bool(changes), "the requested curves already match the file")
    digests: list[dict[str, object]] = []
    for section in sections:
        if section.index not in touched:
            continue
        digest_offset = section.header_offset + 36
        old = bytes(buf[digest_offset: digest_offset + 20])
        new = section_digest(bytes(buf), section)
        buf[digest_offset: digest_offset + 20] = new
        expected_changed.update(digest_offset + i for i, (a, b) in enumerate(zip(old, new)) if a != b)
        digests.append({
            "section_index": section.index,
            "digest_offset": f"0x{digest_offset:x}",
            "before": old.hex(),
            "after": new.hex(),
        })
    patched = bytes(buf)
    actual_changed = {i for i, (a, b) in enumerate(zip(payload, patched)) if a != b}
    _require(len(patched) == len(payload), "patched XBE changed size")
    _require(actual_changed == expected_changed,
             "patched XBE differs outside the requested tables and their section digests")
    receipt = {
        "changes": changes,
        "section_digests": digests,
        "changed_byte_count": len(actual_changed),
    }
    return patched, receipt


def _verify_written(payload: bytes, wanted: Mapping[str, Sequence[tuple[float, float]]]) -> dict[str, object]:
    curves = read_curves(payload)
    for name, pairs in wanted.items():
        got = CURVES[name].decode(CURVES[name].encode(validate_pairs(CURVES[name], pairs)))
        _require(curves[name]["points"] == got, f"post-write read-back disagrees for {name}")
    sections = _sections(payload)
    for section in sections:
        if section.raw_size and any(
            section.raw_offset <= locate_curve(payload, CURVES[n]) < section.raw_offset + section.raw_size
            for n in wanted
        ):
            _require(section_digest(payload, section) == section.stored_digest,
                     f"section {section.index} digest does not match after patching")
    return {name: curves[name]["points"] for name in CURVES}


def _resolve_wanted(settings: TuningSettings | None,
                    curves: Mapping[str, Sequence[tuple[float, float]]] | None) -> dict[str, tuple[tuple[float, float], ...]]:
    _require((settings is None) != (curves is None), "pass exactly one of settings or curves")
    if settings is not None:
        return curves_for(settings)
    assert curves is not None
    return {name: validate_pairs(CURVES[name], pairs) for name, pairs in curves.items()}


def _prepare_target(source: Path, target: Path, overwrite: bool) -> None:
    if target.exists():
        _require(overwrite, f"target already exists; pass overwrite=True to replace it: {target}")
        info = target.lstat()
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                 f"target is not a regular file: {target}")
        source_info = source.stat()
        _require((source_info.st_dev, source_info.st_ino) != (info.st_dev, info.st_ino),
                 "source and target are the same file; the target must be a copy")
        target.unlink()
    _require(str(source) != str(target.resolve()), "source and target are the same path")


def _curves_differ(payload: bytes, wanted: Mapping[str, Sequence[tuple[float, float]]]) -> bool:
    for name, pairs in wanted.items():
        curve = CURVES[name]
        offset = locate_curve(payload, curve)
        if payload[offset: offset + curve.size] != curve.encode(validate_pairs(curve, pairs)):
            return True
    return False


class _penalties_adapter:
    """``status``/``apply`` of the penalties patch bound to a profile name (``""`` = off, ``"nfl"`` = the
    estimated NFL-rate profile, or a user .json profile path), so it fits the one-flag-one-module loop."""

    def __init__(self, profile: str) -> None:
        self.profile = profile or penalties_patch.DEFAULT_PROFILE

    def status(self, payload: bytes) -> str:
        return penalties_patch.status(payload, self.profile)

    def apply(self, payload: bytes):
        return penalties_patch.apply(payload, self.profile)


class _prospect_names_adapter:
    """``status``/``apply`` of the prospect-names cave bound to a name source (``""`` = off, ``"modern"`` =
    the shipped CSV, or a user CSV path).  The cave bakes in the boundary of that CSV's pool layout, so an
    executable already carrying the cave with another boundary reads ``foreign`` here (the pool pass
    would refuse it anyway); the boundary is resolved lazily so an idle adapter loads nothing."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._boundary: int | None = None

    def boundary(self) -> int:
        if self._boundary is None:
            self._boundary = prospect_names_patch.layout_for(self.source or "modern").boundary
        return self._boundary

    def status(self, payload: bytes) -> str:
        state = prospect_names_patch.xbe_status(payload)
        if state == "applied" and prospect_names_patch.xbe_boundary(payload) != self.boundary():
            return "foreign"
        return state

    def apply(self, payload: bytes):
        return prospect_names_patch.xbe_apply(payload, self.boundary())


class _dynamic_kickoff_adapter:
    """The dynamic-kickoff module takes four settings; the loop below only knows flag/module pairs.

    Re-applying an already-applied payload validates the requested settings (a mismatch raises rather
    than silently keeping the old ones)."""

    def __init__(self, settings: Mapping[str, object] | None) -> None:
        self.settings = dict(settings or {})

    def status(self, payload: bytes) -> str:
        state = dynamic_kickoff_patch.status(payload)
        if state == "applied":
            dynamic_kickoff_patch.apply(payload, **self.settings)
        return state

    def apply(self, payload: bytes):
        return dynamic_kickoff_patch.apply(payload, **self.settings)


class _anniversary_kickoff_adapter:
    """b76-vb3: the 25th Anniversary gate takes the disc's retail special-teams tables; the loop only knows
    flag/module pairs. Replaying an installed copy checks the tables (a different disc refuses). ``blocking`` is
    E1, the kickoff return blocking rule the gate can carry (Build option kickoff_return_blocking)."""

    def __init__(self, tables, blocking=False) -> None:
        self.tables = tables
        self.blocking = bool(blocking)

    def status(self, payload: bytes) -> str:
        return anniversary_kickoff_patch.status(payload)

    def apply(self, payload: bytes):
        return anniversary_kickoff_patch.apply(payload, self.tables, blocking=self.blocking)


# Shared keys keep byte writers and paired image allocation on the same union.
# Retained until the protected mod_build refusal is removed through WIRING.md.
R62_SPACE_KEYS = ('momentum_collisions', 'momentum_collision_level', 'read_option_runtime', 'franchise_2026_rules', 'senior_bowl', 'guardian_overlay', 'my_career', 'screen_hooks', 'reserves_16', 'created_teams_extra', 'franchise_autosave', 'coverage_trail', 'franchise_edit_player', 'cpu_money_downs', 'accelerated_clock', 'weekly_prep', 'coach_ai', 'playbook_pair', 'deep_zone_facing', 'deep_zone_bail')
R62_RUNTIME_KEYS = ('momentum_collisions', 'momentum_collision_level', 'read_option_runtime', 'franchise_2026_rules', 'senior_bowl', 'guardian_overlay', 'my_career', 'screen_hooks', 'reserves_16', 'created_teams_extra', 'read_option_intent_table', 'guardian_everyone_practice', 'my_career_setup', 'crib_reclaim', 'modern_naming', 'franchise_autosave', 'coverage_trail', 'franchise_edit_player', 'cpu_money_downs', 'accelerated_clock', 'accelerated_clock_minimum_seconds', 'weekly_prep', 'weekly_prep_cpu', 'weekly_prep_remember', 'coach_ai', 'playbook_pair', 'deep_zone_facing', 'deep_zone_bail')


R62_SPACE_KEYS += ("coin_defer", "decided_clock", "cpu_scrambles")
R62_RUNTIME_KEYS += ("coin_defer", "decided_clock", "decided_clock_margin",
                     "decided_clock_seconds", "cpu_scrambles")
# b76-h1: historic teams in Quick Game Team Select (an allocator owner: code plus 16 bytes of state).
R62_SPACE_KEYS += ("historic_teams_quick_game",)
R62_RUNTIME_KEYS += ("historic_teams_quick_game",)
# b76-m1: 25 more ESPN 25th Anniversary moments (an allocator owner: hooks, the moment team table, 16 bytes of state).
R62_SPACE_KEYS += ("espn25_more_moments", "espn25_named_previews", "historic_stock_books", "espn25_era_rules")
R62_RUNTIME_KEYS += ("espn25_more_moments", "espn25_named_previews", "historic_stock_books", "espn25_era_rules")
# b76-vb3: the 25th Anniversary moments keep the retail kickoff (an allocator owner that rides with the dynamic
# kickoff on disc images; None = decide from the plan, the tables are the disc's retail special-teams data).
R62_SPACE_KEYS += ("anniversary_kickoff",)
R62_RUNTIME_KEYS += ("anniversary_kickoff", "anniversary_kickoff_tables")
# b76-vb3 D2: widescreen menus stay 4:3 (an allocator owner that rides with widescreen on disc images; None = decide
# from the plan).
R62_SPACE_KEYS += ("widescreen_menus",)
R62_RUNTIME_KEYS += ("widescreen_menus",)
# b76-pf P1: the practicing team's logo at the practice field's midfield (an allocator owner that rides with the
# practice facility's team-logo sub-option on disc images; None = decide from the plan).
R62_SPACE_KEYS += ("team_logo_swap",)
R62_RUNTIME_KEYS += ("team_logo_swap",)
# b77-v1b: the period goalposts (30 ft uprights for pre-2014 moments), an allocator owner that rides with the modern goalposts
# on disc images (None = decide from the plan).
R62_SPACE_KEYS += ("period_goalposts",)
R62_RUNTIME_KEYS += ("period_goalposts",)
# b76-vb3 E1: the kickoff return blocking rule, carried by the 25th Anniversary gate (no allocation of its own).
R62_RUNTIME_KEYS += ("kickoff_return_blocking",)
# b76-k1: 128 MB memory on stock xemu (K128) and the roster block in the extra heap (an allocator owner).
R62_SPACE_KEYS += ("k128_memory", "k128_roster_heap", "k128_early")
R62_RUNTIME_KEYS += ("k128_memory", "k128_roster_heap", "k128_early")
# b77-f4: letter grades in Franchise (an allocator owner, placed after K128).
R62_SPACE_KEYS += ("letter_grades",)
R62_RUNTIME_KEYS += ("letter_grades",)
# b77-f5: Player Card honors page (an allocator owner, placed after the letter grades).
R62_SPACE_KEYS += ("honors_page",)
R62_RUNTIME_KEYS += ("honors_page",)
# ui1: MyCareer Career Home (optional extra section; applied after MyCareer and every late owner)
R62_SPACE_KEYS += ("my_career_home",)
R62_RUNTIME_KEYS += ("my_career_home",)
# b778 fa4: reserve the existing arena-growth owner for the capacity-grown roster without enabling reserves.
R62_SPACE_KEYS += ("roster_capacity",)
R62_RUNTIME_KEYS += ("roster_capacity", "sim_qb_standard")
R62_SPACE_KEYS += ("sim_qb_standard",)
# b780 cv1: coverage_trail's moving arrival brake (the man-coverage spin fix) reuses that owner's reservation: no space key.
R62_RUNTIME_KEYS += ("coverage_hitch_brake",)

def _r62_options(values):
    return {key: (values.get(key, False) if key in ("roster_capacity", "sim_qb_standard") else values[key])
            for key in R62_RUNTIME_KEYS}


def _r62_space_options(values):
    return {key: values.get(key, False) if key == "sim_qb_standard" else values[key] for key in R62_SPACE_KEYS}


def _modern_naming_digest():
    return _digest(json.dumps(modern_naming_patch.manifest(), sort_keys=True, separators=(",", ":")).encode())


def _naming_source_preflight(source, enabled):
    if not enabled:
        # The executable inspection is bounded; only named sources need the paired check.
        with source.open("rb") as stream:
            try:
                offset, length = image_xbe_extent(stream.fileno(), os.fstat(stream.fileno()).st_size)
            except ThrowTuningError:
                # Normal image validation owns malformed sources. There is no
                # identifiable naming patch to retain when no XBE is present.
                return None
            payload = platform_compat.pread(stream.fileno(), length, offset)
        if modern_naming_patch.status(payload) == "applied":
            raise ValueError("Choose the original source to restore retail mode names")
        return None
    digest = _modern_naming_digest()
    _require(modern_naming_patch.image_status(source) in ("retail", "applied"),
             "Modern mode names need the original source or the complete matching naming patch")
    return digest


def _finish_naming_image(target, expected_digest, progress):
    _require(_modern_naming_digest() == expected_digest, "Modern naming manifest changed during Build")
    receipt = modern_naming_patch.apply_to_image(
        target, include_xbe=False, progress=lambda message: progress(message, 0, 0))
    _require(_modern_naming_digest() == expected_digest, "Modern naming manifest changed during Build")
    _require(modern_naming_patch.image_status(target) == "applied", "Modern naming XBE and text-bank halves disagree")
    return receipt


def _finish_roster_arena_image(target, reserves_16, created_teams_extra, progress, capacity_records=0):
    with tempfile.TemporaryDirectory(prefix=".roster-arena-", dir=target.parent) as folder:
        paired = Path(folder).resolve() / target.name
        receipt = roster_arena_image.build_image(
            target, paired, reserves_16=reserves_16,
            created_teams_extra=created_teams_extra, capacity_records=capacity_records, progress=progress)
        os.replace(paired, target)
    return receipt


def _finish_crib_image(target, progress):
    preview = crib_reclaim_patch.plan(target)
    with tempfile.TemporaryDirectory(prefix=".crib-cut-", dir=target.parent) as folder:
        paired = Path(folder).resolve() / target.name
        receipt = crib_reclaim_patch.rebuild(target, paired, expected_plan=preview, progress=progress)
        os.replace(paired, target)
    return receipt


def _deferred_r62_options(values, defer):
    if not defer:
        return values
    return {**values, **{key: False for key in R62_SPACE_KEYS if key != "created_teams_extra"},
            "cpu_scrambles": "retail",
            "momentum_collision_level": 0, "created_teams_extra": 0, "cpu_money_downs": "retail", "weekly_prep_cpu": False, "weekly_prep_remember": False,
            "read_option_intent_table": None, "my_career_setup": None, "kickoff_return_blocking": False,
            "coverage_hitch_brake": False}


def _validate_r62_options(*, momentum_collisions=False, momentum_collision_level=0, read_option_runtime=False, franchise_2026_rules=False, senior_bowl=False, guardian_overlay=False, my_career=False, screen_hooks=False, coverage_trail=False, coverage_hitch_brake=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, accelerated_clock_minimum_seconds=20, coin_defer=False, decided_clock=False, decided_clock_margin=17, decided_clock_seconds=60, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False, reserves_16=False, created_teams_extra=0, read_option_intent_table=None, guardian_everyone_practice=True, my_career_setup=None, crib_reclaim=False, modern_naming=False, franchise_autosave=False, historic_teams_quick_game=False, espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False, anniversary_kickoff=None, anniversary_kickoff_tables=None, widescreen_menus=None, team_logo_swap=None, period_goalposts=None, k128_memory=False, k128_roster_heap=False, k128_early=False, letter_grades=False, honors_page=False, kickoff_return_blocking=False, my_career_home=False, roster_capacity=False, sim_qb_standard=False):
    _validate_lever_flags(momentum_collisions, read_option_runtime, franchise_2026_rules,
                          senior_bowl, guardian_overlay, guardian_everyone_practice,
                          my_career, crib_reclaim, screen_hooks, modern_naming, reserves_16, franchise_autosave, coverage_trail, franchise_edit_player,
                          weekly_prep, weekly_prep_cpu, weekly_prep_remember, coach_ai, playbook_pair,
                          deep_zone_facing, deep_zone_bail, coverage_hitch_brake)
    _require(not coverage_hitch_brake or coverage_trail,
             "Stop man-coverage spins needs Close pursuit recovery: turn both on, or both off")
    momentum_patch._settings(0, False, momentum_collisions, momentum_collision_level)
    accelerated_clock_patch.encode_options(enabled=accelerated_clock, minimum_seconds=accelerated_clock_minimum_seconds)
    _validate_lever_flags(coin_defer, decided_clock, historic_teams_quick_game, espn25_more_moments, espn25_named_previews, historic_stock_books, espn25_era_rules)
    _require(not espn25_named_previews or espn25_more_moments, "named previews need all 50 moments")
    _require(anniversary_kickoff is None or type(anniversary_kickoff) is bool, "anniversary_kickoff must be boolean or None")
    _require(anniversary_kickoff_tables is None or isinstance(anniversary_kickoff_tables, anniversary_kickoff_patch.DiscTables),
             "anniversary_kickoff_tables must be the disc's retail special-teams tables or None")
    _require(widescreen_menus is None or type(widescreen_menus) is bool, "widescreen_menus must be boolean or None")
    _require(team_logo_swap is None or type(team_logo_swap) is bool, "team_logo_swap must be boolean or None")
    _require(period_goalposts is None or type(period_goalposts) is bool, "period_goalposts must be boolean or None")
    _require(type(kickoff_return_blocking) is bool, "kickoff_return_blocking must be boolean")
    # E1 rides with the 25th Anniversary gate (None: the build decides the gate later, from the source)
    _require(not kickoff_return_blocking or anniversary_kickoff is not False,
             "Return blockers claiming distinct men need the NFL Moments kickoff gate (dynamic kickoff, disc image)")
    _require(type(roster_capacity) is bool, "roster_capacity must be a boolean")
    _require(type(sim_qb_standard) is bool, "sim_qb_standard must be a boolean")
    # b81 squads (PS5): the capacity layout carries 16 reserves (and every club's international 17th) and composes with the
    # two extra created teams (nfl2k5_roster_arena.capacity_layout)
    _validate_lever_flags(k128_memory, k128_roster_heap, k128_early)
    _require(k128_memory or not k128_roster_heap, "The roster heap needs the 128 MB memory option (K128)")
    _require(k128_memory or not k128_early, "The bigger graphics memory needs the 128 MB memory option (K128)")
    _validate_lever_flags(letter_grades)  # b77-f4
    _validate_lever_flags(honors_page)  # b77-f5
    _require(type(my_career_home) is bool, "Career Home must be on or off")  # ui1
    decided_clock_patch.encode_options(margin=decided_clock_margin,
                                       seconds=decided_clock_seconds)
    _require(type(cpu_scrambles) is str and cpu_scrambles in ("retail", "modern"),
             "CPU QB scrambles must be retail or modern")
    _require(type(cpu_money_downs) is str and cpu_money_downs in cpu_money_downs_patch.LEVELS,
             f"cpu_money_downs must be one of {cpu_money_downs_patch.LEVELS}")
    _require(type(created_teams_extra) is int and created_teams_extra in (0, 2),
             "created_teams_extra must be the integer 0 or 2")
    if reserves_16 or created_teams_extra:
        roster_arena_patch.options(reserves_16, created_teams_extra)
    if franchise_2026_rules:
        franchise_2026_patch.require_runtime_ready()
    if senior_bowl and not senior_bowl_patch.NATIVE_EVENT_AVAILABLE:
        raise ValueError(senior_bowl_patch.NATIVE_BLOCKER)
    _require(read_option_intent_table is None or type(read_option_intent_table) is bytes,
             "read_option_intent_table must be bytes")
    _require(read_option_runtime or read_option_intent_table is None,
             "a read-option lookup table needs read_option_runtime")
    if read_option_intent_table is not None:
        read_option_patch.validate_intent_table(read_option_intent_table)
    _require(my_career or my_career_setup is None, "MyCareer setup needs my_career")
    if my_career and my_career_setup is not None:
        my_career_patch.read_setup(my_career_setup)   # legacy prepared-save route; None = generic in-game creation


def _selected_space_requests(with_kickoff=False, runtime=False, momentum=0, defensive_try=False, zone_drop_cap=False, all_stadiums=False, coverage_slider=False, scramble_tuning=False, music_shuffle=False, practice_squad_screen=False, abilities=False, qb_spy=False, calendar_engine=False, *, momentum_collisions=False, momentum_collision_level=0, read_option_runtime=False, franchise_2026_rules=False, senior_bowl=False, guardian_overlay=False, my_career=False, screen_hooks=False, coverage_trail=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, coin_defer=False, decided_clock=False, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False, reserves_16=False, created_teams_extra=0, camera=False, franchise_autosave=False, historic_teams_quick_game=False, espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False, anniversary_kickoff=None, widescreen_menus=None, team_logo_swap=None, period_goalposts=None, k128_memory=False, k128_roster_heap=False, k128_early=False, letter_grades=False, honors_page=False, my_career_home=False, roster_capacity=False, hair_styles=False, cpu_qb_reads=False, db_ball_play=False, play_art_routes=False, team_number_scale=False, run_blocking=False, pass_protection=False, pass_rush_stats=False, qb_accuracy=False, modern_force_out=False, practice_injuries=False, cpu_ball_carriers=False, return_coverage=False, star_retention=False, star_career=False, franchise_draft_clock=False, weekly_progression=False, player_progress=False, contract_college_guard=False, sim_cb_tackles=False, modern_clock_led=False, module_loader=False, classic_teams=False, sim_rb_injuries=False, sim_realism=False, preseason_warning=False, coach_carousel=False, standings_records=False, cpu_passer_iq=False, cpu_clock2=False, cpu_runner_vision=False, db_dive_window=False, catch_snap_limit=False, scramble_blocking=False, protection_calls=False, audible_legend=False, lineup_roles=False, intro_autoskip=False, injured_reserve=False, ownership_guard=False, history_screen=False, franchise_history=False, franchise_history_static_body=True, speed_threshold=0, sim_qb_standard=False, front_office_delegation=False):
    _validate_r62_options(momentum_collisions=momentum_collisions, momentum_collision_level=momentum_collision_level, read_option_runtime=read_option_runtime, franchise_2026_rules=franchise_2026_rules, senior_bowl=senior_bowl, guardian_overlay=guardian_overlay, my_career=my_career, screen_hooks=screen_hooks, coverage_trail=coverage_trail, franchise_edit_player=franchise_edit_player, cpu_money_downs=cpu_money_downs, accelerated_clock=accelerated_clock, coin_defer=coin_defer, decided_clock=decided_clock, cpu_scrambles=cpu_scrambles, weekly_prep=weekly_prep, weekly_prep_cpu=weekly_prep_cpu, weekly_prep_remember=weekly_prep_remember, coach_ai=coach_ai, playbook_pair=playbook_pair, deep_zone_facing=deep_zone_facing, deep_zone_bail=deep_zone_bail, reserves_16=reserves_16, created_teams_extra=created_teams_extra, franchise_autosave=franchise_autosave, historic_teams_quick_game=historic_teams_quick_game, espn25_more_moments=espn25_more_moments, espn25_named_previews=espn25_named_previews, historic_stock_books=historic_stock_books, espn25_era_rules=espn25_era_rules, anniversary_kickoff=anniversary_kickoff, widescreen_menus=widescreen_menus, team_logo_swap=team_logo_swap, period_goalposts=period_goalposts, k128_memory=k128_memory, k128_roster_heap=k128_roster_heap, k128_early=k128_early, letter_grades=letter_grades, honors_page=honors_page, my_career_home=my_career_home, roster_capacity=roster_capacity, sim_qb_standard=sim_qb_standard)
    return (
        (kickoff_relocated_patch.REQUESTS if with_kickoff else ())
        + (scorebug_runtime_patch.REQUESTS if runtime else ())
        + (momentum_patch.REQUESTS if momentum > 0 or (momentum_collisions and momentum_collision_level > 0) else ())
        + (defensive_try_patch.REQUESTS if defensive_try else ())
        + (zone_drop_patch.REQUESTS if zone_drop_cap else ())
        + (roster_storage_patch.REQUESTS if all_stadiums else ())
        + (coverage_slider_patch.REQUESTS if coverage_slider else ())
        + (scramble_tuning_patch.REQUESTS if scramble_tuning else ())
        + (music_playlist_patch.REQUESTS if music_shuffle else ())
        + (practice_squad_screen_patch.REQUESTS if practice_squad_screen or reserves_16 else ())
        + (abilities_patch.REQUESTS if abilities else ())
        + (qb_spy_patch.REQUESTS if qb_spy else ())
        + (calendar_engine_patch.REQUESTS if calendar_engine else ())
        + (read_option_patch.REQUESTS if read_option_runtime else ())
        + (franchise_2026_patch.REQUESTS if franchise_2026_rules else ())
        + (senior_bowl_patch.REQUESTS if senior_bowl else ())
        + (guardian_overlay_patch.REQUESTS if guardian_overlay else ())
        + (my_career_mode_patch.REQUESTS if my_career else ())  # M3: code 20480, state 4096 and the fixed M3 state page; harmless for a legacy setup
        + (screen_hooks_patch.REQUESTS if screen_hooks else ())
        + (coverage_trail_patch.REQUESTS if coverage_trail else ())
        + (franchise_edit_player_patch.REQUESTS if franchise_edit_player else ())
        + (cpu_money_downs_patch.REQUESTS if cpu_money_downs != "retail" or coach_ai else ())
        + (cpu_money_downs_patch.LATE_REQUESTS if cpu_money_downs == "modern2" else ())
        + (third_down_patch.REQUESTS if cpu_money_downs != "retail" or coach_ai else ())
        + (accelerated_clock_patch.REQUESTS if accelerated_clock else ())
        + (coin_defer_patch.REQUESTS if coin_defer else ())
        + (decided_clock_patch.REQUESTS if decided_clock else ())
        + (cpu_scrambles_patch.REQUESTS if cpu_scrambles == "modern" else ())
        + (weekly_prep_patch.REQUESTS if (weekly_prep or weekly_prep_cpu or weekly_prep_remember) else ())
        + (coach_ai_patch.REQUESTS if coach_ai else ())
        + (playbook_pair_patch.REQUESTS if playbook_pair else ())
        + (deep_zone_patch.REQUESTS if (deep_zone_facing or deep_zone_bail) else ())
        + (roster_arena_patch.REQUESTS if reserves_16 or created_teams_extra or roster_capacity else ())
        + (hair_styles_patch.REQUESTS if hair_styles else ())
        + (cpu_qb_reads_patch.REQUESTS if cpu_qb_reads else ())
        + (db_ball_play_patch.REQUESTS if db_ball_play else ())
        + (play_art_routes_patch.REQUESTS if play_art_routes else ())
        + (team_number_scale_patch.REQUESTS if team_number_scale else ())
        + (run_blocking_patch.REQUESTS if run_blocking else ())
        + (pass_protection_patch.REQUESTS if pass_protection else ())
        + (pass_rush_stats_patch.REQUESTS if pass_rush_stats else ())  # b779-st1
        + (qb_accuracy_patch.REQUESTS if qb_accuracy else ())
        + (formation_art_spacing_patch.REQUESTS if play_art_routes else ())
        + (force_out_patch.REQUESTS if modern_force_out else ())
        + (front_office_delegation_patch.REQUESTS if front_office_delegation else ())  # b81 I18: a late owner after force-out, in the first pass (merge round 3: appended later it would move every owner after it)
        + (practice_injuries_patch.REQUESTS if practice_injuries else ())
        + (ball_carrier_patch.REQUESTS if cpu_ball_carriers else ())
        + (return_coverage_patch.REQUESTS if return_coverage else ())
        + (star_retention_patch.REQUESTS if star_retention else ())
        + (star_career_patch.REQUESTS if star_career else ())
        + (draft_clock_patch.REQUESTS if franchise_draft_clock else ())
        + (weekly_progression_patch.REQUESTS if weekly_progression else ())
        + (player_progress_patch.REQUESTS if player_progress else ())
        + (contract_college_guard_patch.REQUESTS if contract_college_guard else ())
        + (sim_cb_tackles_patch.REQUESTS if sim_cb_tackles else ())
        + (preseason_warning_patch.REQUESTS if preseason_warning else ())   # b779-int1: before the sim owners
        + (sim_rb_injuries_patch.REQUESTS if sim_rb_injuries else ())
        + (sim_realism_patch.REQUESTS if sim_realism else ())
        + ((xbe_space_patch.QB_INJURY_REQUEST,) if sim_qb_standard else ())
        + (coach_carousel_patch.REQUESTS if coach_carousel else ())   # b780-c6: the last late owner
        + (standings_records_patch.REQUESTS if standings_records else ())  # b780-j1
        # b780-int: the owners that used to append themselves when applied are reserved here too, in LATE_OWNERS order,
        # so appending one never moves a later owner this pass already placed ("appending the owner would move an
        # existing allocation" stopped the Experimental build at the History screen)
        + (franchise_footer_patch.requests(static_body=franchise_history_static_body) if franchise_history else ())
        + (franchise_history_capture_patch.REQUESTS if franchise_history else ())
        + (history_screen_patch.REQUESTS if history_screen else ())
        + (speed_threshold_patch.REQUESTS if speed_threshold else ())
        + (cpu_passer_iq_patch.REQUESTS if cpu_passer_iq else ())  # b780 a-passer: the last late owner
        + (cpu_clock2_patch.REQUESTS if cpu_clock2 else ())  # b780 b-clock
        + (runner_vision_patch.REQUESTS if cpu_runner_vision else ())  # b780 cv2-runner: after the b779 late owners
        + (dive_window_patch.REQUESTS if db_dive_window else ())  # b780-cv3
        + (catch_snap_limit_patch.REQUESTS if catch_snap_limit else ())  # b780-cv4: last, LATE_OWNERS order
        + (scramble_blocking_patch.REQUESTS if scramble_blocking else ())  # b780-cv7 (late owner: LATE_OWNERS order)
        + (protection_calls_patch.REQUESTS if protection_calls else ())  # b780 p1-slide: last (LATE_OWNERS order)
        + (audible_legend_patch.REQUESTS if audible_legend else ())   # b780-p3: audible panel lift / legend (late owner)
        + (lineup_roles_patch.REQUESTS if lineup_roles else ())   # b780 sub1: the last late owner (LATE_OWNERS order)
        + (intro_autoskip_patch.REQUESTS if intro_autoskip else ())   # b780-mem1: intro auto-skip (late tail owner)
        + (injured_reserve_patch.REQUESTS if injured_reserve else
           injured_reserve_patch.ownership.REQUESTS if ownership_guard else ())   # b780 IR1: modern injured reserve (late owner, last)
        + (clock_led_patch.REQUESTS if modern_clock_led else ())
        + (classic_teams_patch.REQUESTS if classic_teams else ())
        + (module_loader_patch.REQUESTS if module_loader else ())
        + (camera_patch.REQUESTS if camera else ())
        + (franchise_autosave_patch.REQUESTS if franchise_autosave else ())
        + (historic_quick_game_patch.REQUESTS if historic_teams_quick_game else ())
        + (more_moments_patch.REQUESTS if espn25_more_moments else ())
        + (moment_venues_patch.REQUESTS if espn25_named_previews else ())
        + (stock_books_patch.REQUESTS if historic_stock_books else ())
        + (era_rules_patch.REQUESTS if espn25_era_rules else ())
        + (anniversary_kickoff_patch.REQUESTS if anniversary_kickoff else ())
        + (widescreen_menus_patch.REQUESTS if widescreen_menus else ())
        + (team_logo_swap_patch.REQUESTS if team_logo_swap else ())
        + (period_goalposts_patch.REQUESTS if period_goalposts else ())
        + (k128_patch.REQUESTS if k128_memory else ())
        + (letter_grades_patch.REQUESTS if letter_grades else ())  # b77-f4: late, after K128
        + (honors_patch.REQUESTS if honors_page else ())  # b77-f5: late, after the letter grades
        + (_moment_coaches_requests() if espn25_more_moments and not my_career else ())
    )


def _moment_coaches_requests():
    """fx1 (review pr67 #1): the historical Anniversary coaches owner, reserved with the first space pass.

    Its code is a GAP owner (placed in the promoted MyCareer footprint) only when MyCareer is on. Without MyCareer it
    takes the ordinary late run, where it sits before tap burst, team ratings, classic teams, hair styles, the CPU AI
    owners and play art routes (nfl2k5_xbe_space.LATE_OWNERS). The build installs it after all of those, so
    appending it then would move them and extend_scaleout refused the build at the very end (a fresh Advanced build
    with 25 more Anniversary moments). Reserved here, nfl2k5_moment_coaches.apply finds its rows and only installs
    the code. With MyCareer on nothing changes: this returns nothing for that request set.
    """
    from . import nfl2k5_moment_coaches as moment_coaches_patch
    return moment_coaches_patch.REQUESTS


class _xbe_space_adapter:
    def __init__(self, with_kickoff=False, runtime=False, momentum=0, defensive_try=False, zone_drop_cap=False, all_stadiums=False, coverage_slider=False, scramble_tuning=False, music_shuffle=False, practice_squad_screen=False, abilities=False, qb_spy=False, calendar_engine=False, *, momentum_collisions=False, momentum_collision_level=0, read_option_runtime=False, franchise_2026_rules=False, senior_bowl=False, guardian_overlay=False, my_career=False, screen_hooks=False, coverage_trail=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, coin_defer=False, decided_clock=False, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False, reserves_16=False, created_teams_extra=0, camera=False, franchise_autosave=False, historic_teams_quick_game=False, espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False, anniversary_kickoff=None, widescreen_menus=None, team_logo_swap=None, period_goalposts=None, k128_memory=False, k128_roster_heap=False, k128_early=False, letter_grades=False, honors_page=False, my_career_home=False, roster_capacity=False, hair_styles=False, cpu_qb_reads=False, db_ball_play=False, play_art_routes=False, team_number_scale=False, run_blocking=False, pass_protection=False, pass_rush_stats=False, qb_accuracy=False, modern_force_out=False, practice_injuries=False, cpu_ball_carriers=False, return_coverage=False, star_retention=False, star_career=False, franchise_draft_clock=False, weekly_progression=False, player_progress=False, contract_college_guard=False, sim_cb_tackles=False, modern_clock_led=False, module_loader=False, classic_teams=False, sim_rb_injuries=False, sim_realism=False, preseason_warning=False, coach_carousel=False, standings_records=False, cpu_passer_iq=False, cpu_clock2=False, cpu_runner_vision=False, db_dive_window=False, catch_snap_limit=False, scramble_blocking=False, protection_calls=False, audible_legend=False, lineup_roles=False, intro_autoskip=False, injured_reserve=False, ownership_guard=False, history_screen=False, franchise_history=False, franchise_history_static_body=True, speed_threshold=0, sim_qb_standard=False, front_office_delegation=False):
        self.scaleout = bool(camera or franchise_autosave or weekly_prep or weekly_prep_cpu or weekly_prep_remember or coach_ai or playbook_pair or deep_zone_facing or deep_zone_bail
                             or (momentum_collisions and momentum_collision_level > 0) or accelerated_clock or coin_defer or decided_clock or cpu_scrambles == "modern"
                             or bool(team_logo_swap) or bool(period_goalposts) or sim_rb_injuries or sim_realism or preseason_warning or coach_carousel or standings_records or history_screen or franchise_history or bool(speed_threshold) or cpu_clock2 or cpu_runner_vision or catch_snap_limit or scramble_blocking or audible_legend or lineup_roles or injured_reserve or ownership_guard)  # b76-pf P1: read-only space needs the scale-out; b77-v1b: the late owner needs it too
        self.requests = _selected_space_requests(
            with_kickoff, runtime, momentum, defensive_try, zone_drop_cap, all_stadiums, coverage_slider, scramble_tuning, music_shuffle, practice_squad_screen, abilities, qb_spy, calendar_engine,
            momentum_collisions=momentum_collisions, momentum_collision_level=momentum_collision_level, read_option_runtime=read_option_runtime, franchise_2026_rules=franchise_2026_rules, senior_bowl=senior_bowl, guardian_overlay=guardian_overlay, my_career=my_career, screen_hooks=screen_hooks, coverage_trail=coverage_trail, franchise_edit_player=franchise_edit_player, cpu_money_downs=cpu_money_downs, accelerated_clock=accelerated_clock, coin_defer=coin_defer, decided_clock=decided_clock, cpu_scrambles=cpu_scrambles, weekly_prep=weekly_prep, weekly_prep_cpu=weekly_prep_cpu, weekly_prep_remember=weekly_prep_remember, coach_ai=coach_ai, playbook_pair=playbook_pair, deep_zone_facing=deep_zone_facing, deep_zone_bail=deep_zone_bail, reserves_16=reserves_16, created_teams_extra=created_teams_extra, camera=camera, franchise_autosave=franchise_autosave, historic_teams_quick_game=historic_teams_quick_game, espn25_more_moments=espn25_more_moments, espn25_named_previews=espn25_named_previews, historic_stock_books=historic_stock_books, espn25_era_rules=espn25_era_rules, anniversary_kickoff=anniversary_kickoff, widescreen_menus=widescreen_menus, team_logo_swap=team_logo_swap, period_goalposts=period_goalposts, k128_memory=k128_memory, k128_roster_heap=k128_roster_heap, k128_early=k128_early, letter_grades=letter_grades, honors_page=honors_page, my_career_home=my_career_home, roster_capacity=roster_capacity, sim_qb_standard=sim_qb_standard, hair_styles=hair_styles, cpu_qb_reads=cpu_qb_reads, db_ball_play=db_ball_play, play_art_routes=play_art_routes, team_number_scale=team_number_scale, run_blocking=run_blocking, pass_protection=pass_protection, pass_rush_stats=pass_rush_stats, qb_accuracy=qb_accuracy, modern_force_out=modern_force_out, practice_injuries=practice_injuries, cpu_ball_carriers=cpu_ball_carriers, return_coverage=return_coverage, star_retention=star_retention, star_career=star_career, franchise_draft_clock=franchise_draft_clock, weekly_progression=weekly_progression, player_progress=player_progress, contract_college_guard=contract_college_guard, sim_cb_tackles=sim_cb_tackles, modern_clock_led=modern_clock_led, module_loader=module_loader, classic_teams=classic_teams, sim_rb_injuries=sim_rb_injuries, sim_realism=sim_realism, preseason_warning=preseason_warning, coach_carousel=coach_carousel, standings_records=standings_records, history_screen=history_screen, franchise_history=franchise_history, franchise_history_static_body=franchise_history_static_body, speed_threshold=speed_threshold, cpu_passer_iq=cpu_passer_iq, cpu_clock2=cpu_clock2, cpu_runner_vision=cpu_runner_vision, db_dive_window=db_dive_window, catch_snap_limit=catch_snap_limit, scramble_blocking=scramble_blocking, protection_calls=protection_calls, audible_legend=audible_legend, lineup_roles=lineup_roles, intro_autoskip=intro_autoskip, injured_reserve=injured_reserve, ownership_guard=ownership_guard, front_office_delegation=front_office_delegation)

    def status(self, payload):
        state = xbe_space_patch.status(payload)
        if state == "applied":
            self.apply_allocation(payload)
        return state

    def apply_allocation(self, payload):
        return xbe_space_patch.apply(payload, self.requests, scaleout=self.scaleout)

    def apply(self, payload):
        return self.apply_allocation(payload)


class _defensive_try_adapter(_xbe_space_adapter):
    def status(self, payload):
        return defensive_try_patch.status(payload)

    def apply(self, payload):
        grown, allocation = self.apply_allocation(payload)
        result, receipt = defensive_try_patch.apply(grown)
        return result, {**receipt, "allocation": allocation,
                        "changed_bytes": sum(a != b for a, b in zip(payload, result)) + len(result) - len(payload)}


class _momentum_adapter:
    def __init__(self, level, contact, collisions=False, collision_level=0):
        self.settings = dict(momentum=level, momentum_contact=contact,
                             momentum_collisions=collisions, momentum_collision_level=collision_level)

    def status(self, payload):
        return momentum_patch.status(payload)

    def apply(self, payload):
        return momentum_patch.apply(payload, **self.settings)


class _read_option_adapter:
    def __init__(self, table):
        self.table = table

    status = staticmethod(read_option_patch.status)

    def apply(self, payload):
        return read_option_patch.apply(payload, intent_table=self.table)


class _guardian_overlay_adapter:
    def __init__(self, everyone_practice):
        self.everyone_practice = everyone_practice

    status = staticmethod(guardian_overlay_patch.status)

    def apply(self, payload):
        return guardian_overlay_patch.apply(payload, guardian_everyone_practice=self.everyone_practice)


class _my_career_adapter:
    """MyCareer owner dispatch: no setup selects the generic in-game creation format (mode 2/3); an explicit
    prepared-save setup keeps the legacy route. The legacy status recognizes the generic tag and delegates
    complete validation, so one status covers both formats."""

    PREVIOUS_REFUSAL = my_career_mode_patch.PREVIOUS_REFUSAL   # b780 n6: a beta-79 MyCareer is a rebuild from retail
    #: b81.2: v0.10 and v0.10.1 are brought up to date in place (build_choices.CAREER_CAMERA); apply() refuses the older two
    UPGRADES_PREVIOUS = my_career_mode_patch.UPGRADES_PREVIOUS

    def __init__(self, setup):
        self.setup = None if setup is None else my_career_patch.read_setup(setup)

    status = staticmethod(my_career_patch.status)

    def apply(self, payload):
        if self.setup is None:
            return my_career_mode_patch.apply(payload)
        return my_career_patch.apply(payload, setup=self.setup)


def _has_qb_reservation(payload):
    if not xbe_space_patch.is_scaleout(payload):
        return False
    request = getattr(xbe_space_patch, "QB_INJURY_REQUEST", None)
    if request is None:
        return False
    owners = xbe_space_patch.layout(payload)["allocations"]
    return any(tuple(row[key] for key in ("owner", "kind", "size", "align")) == request for row in owners)


class _k128_adapter:
    """b76-k1: K128 (the late form, or the early form for the bigger graphics memory) plus, optionally, the roster
    block in the extra heap."""

    def __init__(self, roster_heap, early=False, require=False):
        self.roster_heap, self.early, self.require = bool(roster_heap), bool(early), bool(require)

    UPGRADES_PREVIOUS = True   # b780 n6: the beta-79 128 MB entry reads "previous"; k128_patch.apply upgrades it

    def status(self, payload):
        state = k128_patch.status(payload)
        if state in ("applied", "previous"):
            settings = k128_patch.read_settings(payload)
            _require((settings["roster_heap"], settings["early"], settings["require_128"])
                     == (self.roster_heap, self.early, self.require or (settings["require_128"] and _has_qb_reservation(payload))),
                     "Different 128 MB memory options are installed on this executable; rebuild from a verified base")
            if state == "applied" and settings["require_128"] and settings["early"] and (
                    display_list_patch.room_status(payload) in ("retail", "previous") or display_list_patch.page_reload_status(payload) == "retail"):
                return "previous"      # b81: a build from before the larger command list or the page reload, or a test disc with 4 MB
        return state

    def apply(self, payload):
        require = self.require or (k128_patch.read_settings(payload)["require_128"] and _has_qb_reservation(payload))
        out, receipt = k128_patch.apply(payload, roster_heap=self.roster_heap, early=self.early, require=require)
        if require and self.early:     # b81: the frame's command list takes 3.25 MB where the early form makes the main heap larger
            out, room = display_list_patch.apply_room(out)
            receipt = {**receipt, "command_list": room}
            if display_list_patch.page_reload_status(out) == "retail":      # b82: the scorebar's cure, where the xemu fix is on
                out, reload = display_list_patch.apply_page_reload(out)
                receipt["page_reload"] = reload
        return out, receipt


def k128_requires_128(guardian_overlay=False, reserves_16=False, created_teams_extra=0, roster_capacity=False, sim_qb_standard=False):
    """b76-k1: with K128 on, these options use the room the extra memory makes; at 64 MB a disc with them fails at
    the pregame intro (the lab's v4 bisect), so K128's entry stops such a disc at startup with a message instead."""
    return bool(guardian_overlay or reserves_16 or created_teams_extra or roster_capacity or sim_qb_standard)


class _roster_arena_adapter:
    UPGRADES_PREVIOUS = True   # b780 modes2: a beta-78 .. v0.9 RC runtime (practice staging league 1) upgrades in place

    def __init__(self, reserves_16, created_teams_extra, capacity=False):
        self.kwargs = dict(reserves_16=reserves_16, created_teams_extra=created_teams_extra,
                           capacity=capacity)

    status = staticmethod(roster_arena_patch.status)

    def apply(self, payload):
        return roster_arena_patch.apply(payload, **self.kwargs)


class _franchise_2026_adapter:
    @staticmethod
    def status(payload):
        return "unavailable"

    @staticmethod
    def apply(payload):
        franchise_2026_patch.require_runtime_ready()
        return franchise_2026_patch.apply(payload)


class _senior_bowl_adapter:
    status = staticmethod(senior_bowl_patch.status)

    @staticmethod
    def apply(payload):
        if not senior_bowl_patch.NATIVE_EVENT_AVAILABLE:
            raise ValueError(senior_bowl_patch.NATIVE_BLOCKER)
        return senior_bowl_patch.apply(payload)


class _deep_zone_adapter:
    def __init__(self, facing, bail):
        self.settings = dict(facing=facing, bail=bail)

    def status(self, payload):
        state = deep_zone_patch.status(payload)
        if state == "applied":
            have = deep_zone_patch.read_settings(payload)
            if any(have[k] != v for k, v in self.settings.items()):
                raise ValueError("Different deep-zone tiers are installed on this executable; rebuild from a verified base")
        return state

    def apply(self, payload):
        return deep_zone_patch.apply(payload, **self.settings)


class _coverage_trail_adapter:
    """b780 cv1: Close pursuit recovery with or without its moving arrival brake (one owner, one reservation)."""
    status = staticmethod(coverage_trail_patch.status)

    def __init__(self, moving_arrival_brake):
        self.moving_arrival_brake = moving_arrival_brake

    def apply(self, payload):
        return coverage_trail_patch.apply(payload, moving_arrival_brake=self.moving_arrival_brake)


class _weekly_prep_adapter:
    status = staticmethod(weekly_prep_patch.status)

    def __init__(self, cpu, remember):
        self.cpu, self.remember = cpu, remember

    def apply(self, payload):
        return weekly_prep_patch.apply(payload, cpu=self.cpu, remember=self.remember)


class _decided_clock_adapter:
    status = staticmethod(decided_clock_patch.status)

    def __init__(self, margin, seconds):
        self.margin, self.seconds = margin, seconds

    def apply(self, payload):
        return decided_clock_patch.apply(payload, margin=self.margin,
                                          seconds=self.seconds)


def _b69_rules_status(payload):
    result = {}
    for key, module in (("coin_defer", coin_defer_patch),
                        ("decided_clock", decided_clock_patch),
                        ("cpu_scrambles", cpu_scrambles_patch)):
        state = module.status(payload)
        result[key] = state
        result[key + "_settings"] = (module.verify(payload)
                                      if state != "foreign" else None)
    return result

class _accelerated_clock_adapter:
    UPGRADES_PREVIOUS = True   # hf812: a beta 65 to 81.1 install is upgraded in place
    status = staticmethod(accelerated_clock_patch.status)

    def __init__(self, minimum_seconds):
        self.minimum_seconds = minimum_seconds

    def apply(self, payload):
        return accelerated_clock_patch.apply(payload, enabled=True, minimum_seconds=self.minimum_seconds)


class _cpu_money_downs_adapter:
    def __init__(self, level):
        self.level = level
    status = staticmethod(cpu_money_downs_patch.status)
    def apply(self, payload):
        return cpu_money_downs_patch.apply(payload, level=self.level)


class _abilities_adapter:
    def __init__(self, off_week, lock_right_stick=False, lock_special_moves=False, lock_speedster=True,
                 right_stick_stars_only=False, button_moves_stars_only=False,
                 charge_stars_only=False, star_access=abilities_patch.DEFAULT_STAR_ACCESS):
        self.off_week = off_week
        self.settings = dict(abilities_off_week=off_week, lock_right_stick=lock_right_stick,
                             lock_special_moves=lock_special_moves, lock_speedster=lock_speedster,
                             right_stick_stars_only=right_stick_stars_only,
                             button_moves_stars_only=button_moves_stars_only,
                             charge_stars_only=charge_stars_only, star_access=tuple(star_access))

    @staticmethod
    def status(payload):
        return abilities_patch.status(payload)

    def apply(self, payload):
        return abilities_patch.apply_shared(payload, **self.settings)


class _qb_spy_adapter:
    def __init__(self, table):
        self.table = table

    @staticmethod
    def status(payload):
        return qb_spy_patch.status(payload)

    def apply(self, payload):
        return qb_spy_patch.apply(payload, intent_table=self.table)


def _validate_lever_flags(*values):
    _require(all(type(value) is bool for value in values), "experimental switches must be boolean")


def _validate_wave_a_flags(music_shuffle, music_shuffle_selection, practice_squad_screen, abilities, abilities_off_week,
                           qb_spy, qb_spy_intent_table, calendar_engine):
    _validate_lever_flags(music_shuffle, practice_squad_screen, abilities, qb_spy, calendar_engine)
    _require(music_shuffle_selection is None or isinstance(music_shuffle_selection, music_playlist_patch.Selection),
             "music_shuffle_selection must be a playlist Selection")
    _require(music_shuffle or music_shuffle_selection is None, "a playlist selection needs music_shuffle")
    abilities_patch._week(abilities_off_week)
    _require(abilities or abilities_off_week is None, "abilities_off_week needs abilities")
    _require(qb_spy_intent_table is None or isinstance(qb_spy_intent_table, (bytes, bytearray)), "qb_spy_intent_table must be bytes")
    _require(qb_spy or qb_spy_intent_table is None, "a QB spy lookup table needs qb_spy")


class _chop_block_adapter:
    status = staticmethod(penalties_patch.chop_block_status)
    apply = staticmethod(penalties_patch.apply_chop_block)


def _flat_distance_curves(payload, wanted, arc_table=False):
    _require(not arc_table, "Flatter flight must be selected on its own; choose one flight option")
    _require(flatter_flight_patch.status(payload) in ("retail", "applied"),
             "Flatter flight needs the original source or this exact flight patch")
    if wanted and "lobspeed" in wanted:
        speed = tuple(tuple(point) for point in wanted["lobspeed"])
        _require(speed in (CURVES["lobspeed"].retail, flatter_flight_patch.FLAT_LOBSPEED),
                 "Flatter flight must be selected on its own; choose one flight option")
    return {key: value for key, value in (wanted or {}).items() if key != "lobspeed"}


def _grown_status_fields(payload):
    trail_settings = coverage_trail_patch.read_settings(payload)  # b780 cv1: one recognition for both templates
    prep = weekly_prep_patch.read_settings(payload)
    deep_zone_state = deep_zone_patch.status(payload)
    deep_zone_settings = ({"status": "foreign"} if deep_zone_state == "foreign" else
                          {"status": deep_zone_state, **(deep_zone_patch.read_settings(payload) if deep_zone_state == "applied" else {})})

    def deep_zone_component(key):
        return ("foreign" if deep_zone_state == "foreign" else
                "applied" if deep_zone_state == "applied" and deep_zone_settings.get(key) else "retail")

    def prep_component(key):
        return ("foreign" if prep["status"] == "foreign" else
                prep["status"] if prep["status"] in ("applied", "previous") and prep.get(key) else "retail")
    state = momentum_patch.status(payload)
    settings = momentum_patch.read_settings(payload)
    contact = ("foreign" if state == "foreign" else "applied"
               if state == "applied" and settings.get("momentum_contact") else "retail")
    def component(enabled):
        return "foreign" if state == "foreign" else ("applied" if state == "applied" and enabled else "retail")
    arena = roster_arena_patch.read_settings(payload)
    k128_settings = k128_patch.read_settings(payload)  # b76-k1
    letter_grades_settings = letter_grades_patch.read_settings(payload)  # b77-f4
    honors_settings = honors_patch.read_settings(payload)  # b77-f5
    clock_state = accelerated_clock_patch.status(payload)
    clock_settings = accelerated_clock_patch.verify(payload) if clock_state != "foreign" else None
    return {"momentum": component(settings.get("momentum", 0) > 0), "momentum_settings": settings, "momentum_contact": contact,
            "momentum_collisions": component(settings.get("momentum_collisions", False) and settings.get("momentum_collision_level", 0) > 0),
            "camera": camera_patch.status(payload),
            "read_option_runtime": read_option_patch.status(payload),
            "read_option_runtime_settings": read_option_patch.read_settings(payload),
            "screen_hooks": screen_hooks_patch.status(payload),
            "screen_hooks_settings": screen_hooks_patch.read_settings(payload),
            "coverage_trail": trail_settings["status"],
            "coverage_hitch_brake": ("foreign" if trail_settings["status"] == "foreign" else
                                     "applied" if trail_settings["moving_arrival_brake"] else "retail"),
            "franchise_edit_player": franchise_edit_player_patch.status(payload),
            "cpu_money_downs": cpu_money_downs_patch.status(payload),
            "cpu_money_downs_settings": cpu_money_downs_patch.read_settings(payload),
            "accelerated_clock": clock_state,
            "accelerated_clock_settings": clock_settings,
            **_b69_rules_status(payload),
            "weekly_prep": prep["status"],
            "weekly_prep_cpu": prep_component("cpu"),
            "weekly_prep_remember": prep_component("remember"),
            "weekly_prep_settings": prep,
            "coach_ai": coach_ai_patch.status(payload),
            "playbook_pair": playbook_pair_patch.status(payload),
            "deep_zone_facing": deep_zone_component("facing"),
            "deep_zone_bail": deep_zone_component("bail"),
            "deep_zone_settings": deep_zone_settings,
            "guardian_overlay": guardian_overlay_patch.status(payload),
            "guardian_overlay_settings": guardian_overlay_patch.read_settings(payload),
            "franchise_2026_rules": "unavailable", "franchise_2026_kernel": franchise_2026_patch.status(payload),
            "franchise_2026_runtime_enforced": False,
            "senior_bowl": senior_bowl_patch.status(payload),
            "senior_bowl_native_available": senior_bowl_patch.NATIVE_EVENT_AVAILABLE,
            "my_career": my_career_patch.status(payload), "crib_reclaim": crib_reclaim_patch.status(payload),
            "my_career_home": my_career_home_patch.status(payload),  # ui1
            "franchise_autosave": franchise_autosave_patch.status(payload),
            "historic_teams_quick_game": historic_quick_game_patch.status(payload),
            "espn25_more_moments": more_moments_patch.status(payload),
            "espn25_named_previews": moment_venues_patch.status(payload),
            "historic_stock_books": stock_books_patch.status(payload),
            "espn25_era_rules": era_rules_patch.status(payload),
            "anniversary_kickoff": anniversary_kickoff_patch.status(payload),
            "widescreen_menus": widescreen_menus_patch.status(payload),
            "team_logo_swap": team_logo_swap_patch.status(payload),
            "period_goalposts": period_goalposts_patch.status(payload),
            "kickoff_return_blocking": ("applied" if anniversary_kickoff_patch.installed_blocking(payload) else "retail"),
            # b76-k1: rows named after the BuildPlan fields, so a build summary reads them back directly
            "k128_memory": k128_settings["status"], "k128_settings": k128_settings,
            "letter_grades": letter_grades_settings["status"], "letter_grades_settings": letter_grades_settings,  # b77-f4
            "honors_page": honors_settings["status"], "honors_page_settings": honors_settings,  # b77-f5
            "k128_roster_heap": ("foreign" if k128_settings["status"] == "foreign"
                                 else "applied" if k128_settings["roster_heap"] else "retail"),
            "k128_early": ("foreign" if k128_settings["status"] == "foreign"
                           else "applied" if k128_settings["early"] else "retail"),
            "position_pools": position_pools_patch.status(payload),
            "position_pool_lineup": position_pools_patch.lineup_status(payload),
            "position_pool_filters": position_pools_patch.filter_list_status(payload),
            "modern_naming": modern_naming_patch.status(payload),
            "roster_arena_growth": arena["status"], "roster_arena_settings": arena,
            **{key: "foreign" if arena["status"] == "foreign" else "applied" if arena[key] else "retail"
               for key in ("reserves_16", "created_teams_extra")},
            "defensive_try": defensive_try_patch.status(payload),
            "zone_drop_cap": zone_drop_patch.status(payload),
            "all_stadiums": roster_storage_patch.status(payload),
            "coverage_slider": coverage_slider_patch.status(payload),
            "scramble_tuning": scramble_tuning_patch.status(payload),
            "flatter_deep_ball": flatter_flight_patch.status(payload),
            "chop_block_toggle": penalties_patch.chop_block_status(payload),
            "chop_block_evidence": penalties_patch.chop_block_evidence(payload),
            "music_shuffle": music_playlist_patch.status(payload),
            "music_shuffle_state": music_playlist_patch.read_settings(payload),
            "practice_squad_screen": practice_squad_screen_patch.status(payload),
            "abilities": abilities_patch.status(payload),
            "abilities_settings": abilities_patch.read_settings(payload),
            "qb_spy": qb_spy_patch.status(payload),
            "calendar_engine": calendar_engine_patch.status(payload),
            "later_schedule": later_schedule_patch.status(payload),
            "zone_drop_settings": zone_drop_patch.read_settings(payload)}


class _music_metadata_adapter:
    def __init__(self, records):
        self.records = records

    def status(self, payload):
        state = music_metadata_patch.status(payload)
        if state == "applied":
            music_metadata_patch.apply(payload, self.records)
        return state

    def apply(self, payload):
        return music_metadata_patch.apply(payload, self.records)


def _music_status(payload):
    state = music_policy_patch.read_any(payload)
    return {**{key: state.get(key, "foreign") for key in
               ("music_policy", "music_unlock", "music_userlist")},
            "music_state": state["status"]}


def _check_installed_runtime_settings(payload, options):
    """Validate the complete selected plan before any deferred writer pass.

    An intermediate pass does not express removal. Public/final application
    still rejects changing or disabling any already installed runtime setting.
    """
    trail_settings = coverage_trail_patch.read_settings(payload)
    if trail_settings.get("moving_arrival_brake"):  # b780 cv1
        _require(options.get("coverage_trail") and options.get("coverage_hitch_brake"),
                 "Stop man-coverage spins is already installed on this executable; rebuild from a verified base to turn it off")
    accelerated_clock = options["accelerated_clock"]
    accelerated_clock_minimum_seconds = options["accelerated_clock_minimum_seconds"]
    coin_defer = options["coin_defer"]
    decided_clock = options["decided_clock"]
    decided_clock_margin = options["decided_clock_margin"]
    decided_clock_seconds = options["decided_clock_seconds"]
    cpu_scrambles = options["cpu_scrambles"]
    cpu_money_downs = options["cpu_money_downs"]
    clock_state = accelerated_clock_patch.status(payload)
    # Synthetic or partial images (test fixtures, foreign discs) report "foreign";
    # that only matters when the clock is actually requested or already installed.
    if accelerated_clock:
        _require(clock_state != "foreign", "Accelerated-clock prerequisites are foreign")
    if clock_state in ("applied", "previous"):   # hf812: a beta 65 to 81.1 install reads "previous"; apply() upgrades it in place
        installed_clock = accelerated_clock_patch.verify(payload)
        _require(installed_clock["enabled"] == accelerated_clock
                 and accelerated_clock_patch.offered_minimum(installed_clock["minimum_seconds"])
                 == accelerated_clock_patch.offered_minimum(accelerated_clock_minimum_seconds),
                 "Accelerated-clock options differ; rebuild from a verified base")
    for selected, module in ((coin_defer, coin_defer_patch),
                             (decided_clock, decided_clock_patch),
                             (cpu_scrambles == "modern", cpu_scrambles_patch),
                             (bool(options.get("historic_teams_quick_game")), historic_quick_game_patch),
                             (bool(options.get("espn25_more_moments")), more_moments_patch),
                             (bool(options.get("espn25_named_previews")), moment_venues_patch),
                             (bool(options.get("historic_stock_books")), stock_books_patch),
                             (bool(options.get("espn25_era_rules")), era_rules_patch),
                             (bool(options.get("anniversary_kickoff")), anniversary_kickoff_patch),
                             (bool(options.get("widescreen_menus")), widescreen_menus_patch),
                             (bool(options.get("team_logo_swap")), team_logo_swap_patch),
                             (bool(options.get("period_goalposts")), period_goalposts_patch),
                             (bool(options.get("k128_memory")), k128_patch),
                             (bool(options.get("letter_grades")), letter_grades_patch),
                             (bool(options.get("honors_page")), honors_patch),
                             (bool(options.get("my_career")) and bool(options.get("my_career_home")), my_career_home_patch),
                             (bool(options.get("coach_ai")), coach_ai_patch)):
        state = module.status(payload)
        if selected:
            _require(state != "foreign", f"{module.BUILD_CAPTION}: foreign prerequisites")
        # b780 n6: a beta-79 install reads "previous" (its apply upgrades it in place); it is installed all the same
        if state == "applied" or (state == "previous" and getattr(module, "UPGRADES_PREVIOUS", False)):
            _require(selected, f"{module.BUILD_CAPTION} is installed; rebuild from a verified base to turn it off")
            if module is decided_clock_patch:
                module.verify(payload, margin=decided_clock_margin,
                              seconds=decided_clock_seconds)
            if module is k128_patch:   # applied or previous: the options are read the same way
                installed = k128_patch.read_settings(payload)
                _require((installed["roster_heap"], installed["early"], installed["require_128"])
                         == (bool(options.get("k128_roster_heap")), bool(options.get("k128_early")),
                             k128_requires_128(options.get("guardian_overlay"), options.get("reserves_16"),
                                               options.get("created_teams_extra"),
                                               options.get("roster_capacity"), options.get("sim_qb_standard"))
                             or (installed["require_128"] and _has_qb_reservation(payload))),
                         "128 MB memory options differ; rebuild from a verified base")
    installed_blocking = anniversary_kickoff_patch.installed_blocking(payload)
    if installed_blocking is not None and bool(options.get("anniversary_kickoff")):
        _require(installed_blocking is bool(options.get("kickoff_return_blocking")),
                 "Return blockers claiming distinct men (kickoff_return_blocking) differ from the installed 25th "
                 "NFL Moments kickoff gate; rebuild from a verified base")
    installed_money_downs = cpu_money_downs_patch.read_settings(payload)
    if installed_money_downs is not None and installed_money_downs["level"] != cpu_money_downs:
        raise ValueError(f"CPU fourth downs level {installed_money_downs['level']!r} is already installed on this executable; "
                         f"rebuild from a verified base to select {cpu_money_downs!r}")


def _apply_all(payload: bytes, wanted: Mapping[str, Sequence[tuple[float, float]]] | None,
               catch_slider: bool, accel_ramp: bool = False, draft_ai: bool = False,
               edge_rename: bool = False, returner_fix: bool = False,
               progression: bool = False, scheme_labels: bool = False,
               camera: bool = False, kick_rules: bool = False,
               widescreen: bool = False, overtime: bool = False,
               arc_table: bool = False, kick_power: bool = False,
               forward_pass_ruling: bool = False,
               team_column: bool = False,
               seven_on_seven: bool = False, position_row: bool = False,
               probowl_order: bool = False, elbow_options: bool = False,
               the1wam_lineman_rating: bool = False,
               xemu_display_list_fix: bool = False, resource_load_guard: bool = False, loader_wakeup_fix: bool = False, rb_rename: bool = False, trophy_room: bool = False, name_keyboard: bool = False,
               franchise_economy: bool = False,
               penalties: str = "", uniform_choice: str = "",
               kick_laces: bool = False, punter_holder: bool = False, franchise_practice: bool = False,
               prospect_names: str = "", player_star: bool = False,
               dynamic_kickoff: bool = False,
               dynamic_kickoff_settings: Mapping[str, object] | None = None,
               depth_chart_rows: bool = False, practice_squad: bool = False,
               depth_locks: bool = False, season_cap: bool = False,
               xbe_space: bool = False, kickoff_relocated: bool = False,
               momentum: int = 0, momentum_contact: bool = False,
               defensive_try: bool = False, zone_drop_cap: bool = False,
               scorebug_runtime: bool = False, music_policy: str = "retail",
               music_unlock: bool = False, music_userlist: bool = False,
               music_metadata=None, all_stadiums: bool = False,
               coverage_slider: bool = False, scramble_tuning: bool = False,
               flatter_deep_ball: bool = False, chop_block_toggle: bool = False,
               music_shuffle: bool = False, music_shuffle_selection=None,
               practice_squad_screen: bool = False,
               abilities: bool = False, abilities_off_week: int | None = None,
               abilities_lock_right_stick: bool = False, abilities_lock_special_moves: bool = False, abilities_lock_speedster: bool = True,
               abilities_right_stick_stars_only: bool = False, abilities_button_moves_stars_only: bool = False,
               abilities_charge_stars_only: bool = False, abilities_star_access: Sequence[str] = abilities_patch.DEFAULT_STAR_ACCESS,
               qb_spy: bool = False, qb_spy_intent_table: bytes | None = None,
               calendar_engine: bool = False,
    momentum_collisions=False,
    momentum_collision_level=0,
    read_option_runtime=False,
    franchise_2026_rules=False,
    senior_bowl=False,
    guardian_overlay=False,
    my_career=False,
    screen_hooks=False, coverage_trail=False, coverage_hitch_brake=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, accelerated_clock_minimum_seconds=20, coin_defer=False, decided_clock=False, decided_clock_margin=17, decided_clock_seconds=60, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False,
    reserves_16=False,
    created_teams_extra=0,
    franchise_autosave=False,
    historic_teams_quick_game=False,
    espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False,
    anniversary_kickoff=None,
    anniversary_kickoff_tables=None,
    widescreen_menus=None,
    team_logo_swap=None,
    period_goalposts=None,
    kickoff_return_blocking=False,
    k128_memory=False,
    k128_roster_heap=False,
    k128_early=False,
    letter_grades=False,
    honors_page=False,
    my_career_home=False,
    read_option_intent_table=None,
    guardian_everyone_practice=True,
    my_career_setup=None,
    crib_reclaim=False,
    modern_naming=False,
    _defer_runtime_settings=False,
    roster_capacity=False,
    hair_styles=False, cpu_qb_reads=False, db_ball_play=False, play_art_routes=False, team_number_scale=False, run_blocking=False, pass_protection=False, pass_rush_stats=False, qb_accuracy=False, modern_force_out=False, practice_injuries=False, cpu_ball_carriers=False, return_coverage=False, star_retention=False, star_career=False, franchise_draft_clock=False, weekly_progression=False, player_progress=False, contract_college_guard=False, sim_cb_tackles=False, modern_clock_led=False, module_loader=False, classic_teams=False, sim_rb_injuries=False, sim_realism=False, preseason_warning=False, coach_carousel=False, standings_records=False, history_screen=False, franchise_history=False, franchise_history_static_body=True, speed_threshold=0, cpu_passer_iq=False, cpu_clock2=False, cpu_runner_vision=False, db_dive_window=False, catch_snap_limit=False, scramble_blocking=False, protection_calls=False, audible_legend=False, lineup_roles=False, intro_autoskip=False, injured_reserve=False, ownership_guard=False,
    sim_qb_standard=False,
    front_office_delegation=False,
) -> tuple[bytes, dict[str, object]]:
    """Curves (if any), the relocated arc-by-distance table (if asked), then the catch-slider,
    acceleration-ramp, draft-AI, EDGE-rename, returner and progression patches (if asked)."""

    if coach_ai:
        cpu_money_downs = "modern2"
    if k128_memory and not sim_qb_standard:
        # Switching this option to Retail leaves its verified reservation in the installed directory.
        sim_qb_standard = _has_qb_reservation(payload)
    r62 = _r62_options(locals())
    _validate_r62_options(**r62)
    _require(not kickoff_return_blocking or (bool(anniversary_kickoff) and anniversary_kickoff_tables is not None),
             "Return blockers claiming distinct men are installed with the NFL Moments kickoff gate; select it")
    momentum_patch._settings(momentum, momentum_contact, momentum_collisions, momentum_collision_level)
    weekly_prep = r62["weekly_prep"] = bool(weekly_prep or weekly_prep_cpu or weekly_prep_remember)
    if my_career and my_career_setup is None:
        draft_ai = True  # M3's draft reuses the draft-AI ratings/need implementation and receipt
    if not _defer_runtime_settings:
        _check_installed_runtime_settings(payload, r62)
    if my_career and my_career_setup is not None:
        my_career_setup = r62["my_career_setup"] = my_career_patch.read_setup(my_career_setup)
    if reserves_16 or created_teams_extra:
        practice_squad, franchise_practice = True, True
        practice_squad_screen = practice_squad_screen or reserves_16
    momentum_on = momentum > 0 or (momentum_collisions and momentum_collision_level > 0)
    _validate_lever_flags(coverage_slider, scramble_tuning, flatter_deep_ball, chop_block_toggle, all_stadiums, defensive_try, zone_drop_cap)
    abilities_patch._locks(lock_right_stick=abilities_lock_right_stick, lock_special_moves=abilities_lock_special_moves, lock_speedster=abilities_lock_speedster)
    abilities_patch._stars(right_stick_stars_only=abilities_right_stick_stars_only, button_moves_stars_only=abilities_button_moves_stars_only,
                           charge_stars_only=abilities_charge_stars_only, star_access=abilities_star_access)
    _validate_wave_a_flags(music_shuffle, music_shuffle_selection, practice_squad_screen, abilities, abilities_off_week, qb_spy, qb_spy_intent_table, calendar_engine)
    if practice_squad_screen:
        practice_squad, franchise_practice = True, True  # the screen needs the transaction and Coach's Desk row
    momentum_patch._settings(momentum, momentum_contact, momentum_collisions, momentum_collision_level)
    legacy_disabled = momentum_on and accel_ramp
    if momentum_on:
        accel_ramp = False
    if kickoff_relocated:
        dynamic_kickoff, xbe_space = True, True
    if dynamic_kickoff:
        # the hold / landing-zone patch sits on the modern kick spots and never on the power-only variant
        kick_rules, kick_power = True, False
    receipt: dict[str, object] = {"changes": [], "section_digests": [], "changed_byte_count": 0}
    receipt["legacy_accel_ramp_disabled_by_momentum_profile"] = legacy_disabled
    patched = payload
    if flatter_deep_ball:
        wanted = _flat_distance_curves(payload, wanted, arc_table)
    if wanted and _curves_differ(payload, wanted):
        patched, receipt = plan_patch(patched, wanted)
    _require(type(forward_pass_ruling) is bool, "forward_pass_ruling must be boolean")
    if forward_pass_ruling:
        patched, ruling_receipt = apply_forward_pass_ruling(patched)
        receipt = {**receipt, "forward_pass_ruling_patch": ruling_receipt,
                   "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(ruling_receipt["changed_bytes"])}
    if arc_table:
        state = arc_table_status(patched)
        if state in ("retail", "legacy_high_arc"):
            patched, arc_receipt = apply_arc_table(patched)
            receipt = {**receipt, "arc_table_patch": arc_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(arc_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"arc-by-distance sites are {state}; refusing to patch")
            receipt = {**receipt, "arc_table_patch": {"already_applied": True}}
    if catch_slider:
        state = catch_slider_patch.status(patched)
        if state in ("retail", "previous"):          # b780 b5-sim: "previous" = the beta-79 revision (K = 2.0)
            patched, catch_receipt = catch_slider_patch.apply(patched)
            receipt = {**receipt, "catch_slider_patch": catch_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(catch_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"catch-slider sites are {state}; refusing to patch")
            receipt = {**receipt, "catch_slider_patch": {"already_applied": True}}
    if accel_ramp:
        state = accel_ramp_patch.status(patched)
        if state == "retail":
            patched, accel_receipt = accel_ramp_patch.apply(patched)
            receipt = {**receipt, "accel_ramp_patch": accel_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(accel_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"acceleration-ramp sites are {state}; refusing to patch")
            receipt = {**receipt, "accel_ramp_patch": {"already_applied": True}}
    if draft_ai:
        state = draft_ai_patch.status(patched)
        if state in ("retail", "legacy"):   # b780 b1-draft: a beta-78/79 head is upgraded in place
            patched, draft_receipt = draft_ai_patch.apply(patched)
            receipt = {**receipt, "draft_ai_patch": draft_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(draft_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"draft-AI sites are {state}; refusing to patch")
            receipt = {**receipt, "draft_ai_patch": {"already_applied": True}}
    if edge_rename:
        state = edge_rename_patch.status(patched)
        if state == "retail":
            patched, edge_receipt = edge_rename_patch.apply(patched)
            receipt = {**receipt, "edge_rename_patch": edge_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(edge_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"EDGE-rename sites are {state}; refusing to patch")
            receipt = {**receipt, "edge_rename_patch": {"already_applied": True}}
        # b81 stream-edge-badge: EDGE inside the position badge chip, and the badge tables on EDGE
        state = edge_badge_patch.status(patched)
        _require(state in ("retail", "applied", "absent"), f"EDGE badge sites are {state}; refusing to patch")
        if state == "absent":       # a reduced synthetic image without the chip renderer: nothing to condense
            receipt = {**receipt, "edge_badge_patch": {"status": "absent", "changed_bytes": 0}}
        else:
            patched, badge_receipt = edge_badge_patch.apply(patched)
            receipt = {**receipt, "edge_badge_patch": {k: v for k, v in badge_receipt.items() if k != "reservations"},
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(badge_receipt["changed_bytes"])}
    if kick_rules or kick_power:
        _require(not (kick_rules and kick_power), "kick_rules and kick_power are exclusive: modern spots (which include the power fix) or power only")
        state = kick_rules_patch.status(patched)
        if kick_power:
            if state == "retail":
                patched, sub_receipt = kick_rules_patch.apply(patched, spots=False)
                receipt = {**receipt, "kick_rules_patch": sub_receipt,
                           "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
            else:
                _require(state == "power_only", f"kick-rules sites are {state}; refusing to patch")
                receipt = {**receipt, "kick_rules_patch": {"already_applied": True, "mode": "power_only"}}
        else:
            if state in ("retail", "power_only"):      # apply() upgrades a power-only image to the full patch
                patched, sub_receipt = kick_rules_patch.apply(patched)
                receipt = {**receipt, "kick_rules_patch": sub_receipt,
                           "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
            else:
                _require(state == "applied", f"kick-rules sites are {state}; refusing to patch")
                # a disc of an earlier release: LAST PLAY on a two-point try counts from the 2 there too
                patched, try_receipt = kick_rules_patch.refresh_try_spot(patched)
                receipt = {**receipt, "kick_rules_patch": {"already_applied": True, "try_spot": try_receipt["status"]},
                           "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(try_receipt["changed_bytes"])}
        # b81 scoring: the kicking fixes ask CPU kickers for 32-yard extra points and longer field goals that the
        # 2004 aim error misses wide; the CPU aim repair travels with them (person-controlled kicks are untouched).
        aim_state = cpu_kick_aim_patch.status(patched)
        if aim_state == "retail":
            patched, aim_receipt = cpu_kick_aim_patch.apply(patched)
            receipt = {**receipt, "cpu_kick_aim_patch": aim_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(aim_receipt["changed_bytes"])}
        else:
            _require(aim_state == "applied", f"CPU kick aim sites are {aim_state}; refusing to patch")
            receipt = {**receipt, "cpu_kick_aim_patch": {"already_applied": True}}
    if punter_holder or punter_holder_patch.build_status(patched) == "previous":
        patched, holder_receipt = punter_holder_patch.use_stored_holder(patched)
        receipt = {**receipt, "punter_holder_patch": holder_receipt,
                   "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + holder_receipt["changed_bytes"]}
    for flag, module, key, label in ((returner_fix, returner_fix_patch, "returner_fix_patch", "returner"),
                                     (progression, progression_patch, "progression_patch", "progression"),
                                     (franchise_economy, franchise_economy_patch, "franchise_economy_patch", franchise_economy_patch.BUILD_CAPTION),
                                     (scheme_labels, scheme_labels_patch, "scheme_labels_patch", "scheme-label"),
                                     (widescreen, widescreen_patch, "widescreen_patch", "widescreen"),
                                     (modern_naming, modern_naming_patch, "modern_naming_patch", "modern 2K mode names"),
                                     (overtime, overtime_patch, "overtime_patch", "overtime"),
                                     (team_column, team_column_patch, "team_column_patch", "TEAM-column"),
                                     (seven_on_seven, seven_on_seven_patch, "seven_on_seven_patch", "7-on-7 practice"),
                                     (position_row or franchise_edit_player, position_row_patch, "position_row_patch", "Position row"),
                                     (probowl_order, probowl_order_patch, "probowl_order_patch", "Pro Bowl order"),
                                     (elbow_options, elbow_options_patch, "elbow_options_patch", elbow_options_patch.BUILD_CAPTION),
                                     (the1wam_lineman_rating, lineman_rating_patch, "the1wam_lineman_rating_patch", lineman_rating_patch.BUILD_CAPTION),
                                     (xemu_display_list_fix, display_list_patch, "xemu_display_list_fix_patch", display_list_patch.BUILD_CAPTION),
                                     (resource_load_guard, resource_load_guard_patch, "resource_load_guard_patch", resource_load_guard_patch.BUILD_CAPTION),
                                     (loader_wakeup_fix, loader_wakeup_patch, "loader_wakeup_fix_patch", loader_wakeup_patch.BUILD_CAPTION),
                                     (rb_rename, rb_rename_patch, "rb_rename_patch", "RB rename"),
                                     (trophy_room, trophy_room_patch, "trophy_room_patch", "Trophy Room rename"),
                                     (name_keyboard, name_keyboard_patch, "name_keyboard_patch", name_keyboard_patch.BUILD_CAPTION),
                                     (bool(penalties), _penalties_adapter(penalties), "penalties_patch", "penalties"),
                                     (chop_block_toggle, _chop_block_adapter, "chop_block_toggle_patch", "experimental Chop Block toggle repair"),
                                     (flatter_deep_ball, flatter_flight_patch, "flatter_deep_ball_patch", "experimental flatter deep flight"),
                                     (kick_laces, kick_laces_patch, "kick_laces_patch", "kick-laces"),
                                     (franchise_practice, franchise_practice_patch, "franchise_practice_patch", "Franchise-practice"),
                                     (bool(prospect_names), _prospect_names_adapter(prospect_names), "prospect_names_patch", "prospect-names"),
                                     (player_star, player_star_patch, "player_star_patch", "player-star"),
                                     (dynamic_kickoff, _dynamic_kickoff_adapter(dynamic_kickoff_settings), "dynamic_kickoff_patch", "dynamic-kickoff"),
                                     (depth_chart_rows, depth_chart_rows_patch, "depth_chart_rows_patch", "SPECIAL tab"),
                                     (practice_squad, practice_squad_patch, "practice_squad_patch", "practice squad"),
                                     (depth_locks, depth_locks_patch, "depth_locks_patch", "depth locks"),
                                     (season_cap, season_cap_patch, "season_cap_patch", "season cap"),
                                     (music_policy != "retail" or music_unlock or music_userlist,
                                      music_policy_patch.Selection(music_policy, music_unlock, music_userlist),
                                      "music_policy_patch", "music policy")) :
        if not flag:
            continue
        state = module.retirement_status(patched) if module is practice_squad_patch else module.status(patched)
        # the star patch knows a "legacy" state (the beta-58..60 gate-only version) and upgrades it in place;
        # so do depth locks (revision 1, the b775/b776 discs, before the b777 hole fix);
        # so does the franchise economy (revision 1, before the b778 veteran-cut surplus fix);
        # Reserve compatibility also accepts the old automatic-cut installation;
        # replay its guarded writer so an upgrade actually restores native cuts.
        # b778-pg1: so does progression (the beta-77 curves-only patch gains the NFL career layer in place)
        # b780 sub1: a previous SPECIAL role table (revision 1 or 2) reads "previous"; apply rewrites its role records
        # b780 st1: so does the returner fix (beta-79 and older: the loop only; the KR/PR getter gains its slot check)
        if state == "retail" or (state == "legacy" and key in ("player_star_patch", "depth_locks_patch", "franchise_economy_patch", "progression_patch", "returner_fix_patch", "the1wam_lineman_rating_patch")) or (state == "applied" and key == "team_column_patch" and module.revision(patched) == 1) or (state == "applied" and key in ("practice_squad_patch", "chop_block_toggle_patch", "flatter_deep_ball_patch", "widescreen_patch", "modern_naming_patch", "seven_on_seven_patch", "prospect_names_patch")) or (state == "previous" and key in ("depth_chart_rows_patch", "overtime_patch")):
            patched, sub_receipt = module.apply(patched)
            if state in ("legacy", "previous"):
                sub_receipt = {**sub_receipt, "upgraded_from": sub_receipt.get("upgraded_from") or state}
            receipt = {**receipt, key: sub_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"{label} sites are {state}; refusing to patch")
            receipt = {**receipt, key: {"already_applied": True}}
    if franchise_economy:
        # b81 I13: the economy shows four times the units the speech getters read; scale them so Wingo says $146.8M
        state = resign_speech_patch.status(patched)
        if state == "retail":
            patched, speech_receipt = resign_speech_patch.apply(patched)
            receipt = {**receipt, "resign_speech_patch": speech_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(speech_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"re-signing speech sites are {state}; refusing to patch")
            receipt = {**receipt, "resign_speech_patch": {"already_applied": True}}
    if draft_ai:
        # b780 b1-draft (row B1): the class half of the draft fixes, economy revision 4's class sites (create vacancies
        # kept, every class from the position mix). With the economy on, the economy installed the same bytes above.
        # It never refuses the build: on an executable whose class sites hold other bytes (a foreign patch, a synthetic
        # test image) the draft AI still installs, and the receipt and the report say the class fix is not there.
        state = draft_class_patch.status(patched)
        if state in ("retail", "legacy"):   # b81 economy revision 10: a 9-kicker/9-punter class window is upgraded in place
            patched, class_receipt = draft_class_patch.apply(patched)
            if state == "legacy":
                class_receipt = {**class_receipt, "upgraded_from": "legacy"}
            receipt = {**receipt, "draft_class_patch": class_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(class_receipt["changed_bytes"])}
        elif state == "applied":
            receipt = {**receipt, "draft_class_patch": {"already_applied": True}}
        else:
            receipt = {**receipt, "draft_class_patch": {"skipped": True, "status": state,
                                                        "reason": "the draft class sites hold other bytes"}}
    if practice_squad and franchise_practice:
        # practice-only reserve staging (beta 61): reserves join the disposable practice roster; needs both patches above
        state = practice_reserves_patch.status(patched)
        if state in ("retail", "previous"):   # b780 modes2: a previous staging (league 1) is upgraded in place
            patched, sub_receipt = practice_reserves_patch.apply(patched)
            receipt = {**receipt, "practice_reserves_patch": sub_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"practice-reserves sites are {state}; refusing to patch")
            receipt = {**receipt, "practice_reserves_patch": {"already_applied": True}}
    if practice_squad:
        # e1 (2026-09-23): the practice squad's import guard (ps_import, hooked at C1030) refuses a team whose unused
        # pointer slots are not empty, and the retail release C2300 leaves a released team's 53 player pointers behind.
        # The ESPN 25th Anniversary's second moment in a session therefore failed both imports and 20CB30 published
        # the previous moment's team for both sides (Ice Bowl then Wide Right gave two Cowboys teams). The existing
        # historic-team release repair (12 bytes at C2319, owner nfl2k5_espn25_rosters) clears each released pointer,
        # so it is installed with the practice squad (and so with the arena growth, which implies it). Same owner and
        # span as before; no cave or allocation. Idempotent: a copy that already has it reads "applied".
        state = espn25_rosters_patch.xbe_status(patched)
        if state == "retail":
            patched, sub_receipt = espn25_rosters_patch.apply_xbe(patched)
            receipt = {**receipt, "historic_release_fix": sub_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
        else:
            _require(state == "applied", f"historic team release sites are {state}; refusing to patch")
            receipt = {**receipt, "historic_release_fix": {"already_applied": True}}
    if uniform_choice:
        _require(uniform_choice in uniform_choice_patch.MODES, f"uniform_choice must be one of {uniform_choice_patch.MODES}, not {uniform_choice!r}")
        state = uniform_choice_patch.status(patched)
        if state == "retail":
            patched, sub_receipt = uniform_choice_patch.apply(patched, uniform_choice)
            receipt = {**receipt, "uniform_choice_patch": sub_receipt,
                       "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])}
        else:
            have = uniform_choice_patch.applied_mode(patched)
            _require(state == "applied" and have == uniform_choice,
                     f"uniform sites are {state}" + (f" ({have} form)" if have else "") + f"; refusing to patch the {uniform_choice} form")
            receipt = {**receipt, "uniform_choice_patch": {"already_applied": True, "mode": uniform_choice}}
    # Caves in the boot-logo bitmap: keep the kernel's logo decodable by pointing the header at a pristine copy
    if boot_logo.needed(patched):
        patched, logo_receipt = boot_logo.apply(patched)
        receipt["boot_logo"] = logo_receipt
    else:
        receipt["boot_logo"] = {"status": boot_logo.status(patched)}
    late_space = dict(hair_styles=hair_styles, cpu_qb_reads=cpu_qb_reads, db_ball_play=db_ball_play,
                      play_art_routes=play_art_routes, team_number_scale=team_number_scale,
                      run_blocking=run_blocking, pass_protection=pass_protection, pass_rush_stats=pass_rush_stats, qb_accuracy=qb_accuracy, modern_force_out=modern_force_out,
                      practice_injuries=practice_injuries, cpu_ball_carriers=cpu_ball_carriers,
                      return_coverage=return_coverage,
                      star_retention=star_retention, star_career=star_career,
                      franchise_draft_clock=franchise_draft_clock, weekly_progression=weekly_progression,
                      player_progress=player_progress, contract_college_guard=contract_college_guard,
                      sim_cb_tackles=sim_cb_tackles, modern_clock_led=modern_clock_led,
                      module_loader=module_loader, classic_teams=classic_teams, sim_rb_injuries=sim_rb_injuries, sim_realism=sim_realism, preseason_warning=preseason_warning, coach_carousel=coach_carousel, standings_records=standings_records, history_screen=history_screen, franchise_history=franchise_history, franchise_history_static_body=franchise_history_static_body, speed_threshold=speed_threshold, cpu_passer_iq=cpu_passer_iq, cpu_clock2=cpu_clock2, cpu_runner_vision=cpu_runner_vision, db_dive_window=db_dive_window, catch_snap_limit=catch_snap_limit, scramble_blocking=scramble_blocking, protection_calls=protection_calls, audible_legend=audible_legend, lineup_roles=lineup_roles, intro_autoskip=intro_autoskip, injured_reserve=injured_reserve, ownership_guard=ownership_guard,
                      front_office_delegation=front_office_delegation)  # b81 I18 (merge round 3): the same first-pass set as mod_build's all_requests
    # Final owners: choose the complete allocation set before the first growth.
    # Selecting reserve compatibility must also retire an installed legacy
    # screen, even when the old screen recipe key is off. Do not add a request
    # or install screen code for an absent/prepared owner. Validate any existing
    # owner completely; corrupt code must not be mistaken for an absent screen.
    retire_installed_practice_screen = False
    if practice_squad:
        if any(a["owner"] == practice_squad_screen_patch.OWNER
               for a in xbe_space_patch.layout(patched)["allocations"]):
            screen_state = practice_squad_screen_patch.retirement_status(patched)
            _require(screen_state in ("retail", "applied"),
                     "installed Practice Squad screen is foreign; refusing")
            retire_installed_practice_screen = screen_state == "applied"
    for flag, module, key, label in (
        (defensive_try, _defensive_try_adapter(kickoff_relocated, scorebug_runtime, momentum, defensive_try, zone_drop_cap, all_stadiums, coverage_slider, scramble_tuning,
                                               music_shuffle, practice_squad_screen, abilities, qb_spy, calendar_engine, camera=camera, **_r62_space_options(r62), **late_space),
         "defensive_try_patch", "experimental defensive try"),
        (xbe_space or kickoff_relocated or scorebug_runtime or momentum > 0 or defensive_try or zone_drop_cap or all_stadiums or coverage_slider or scramble_tuning
         or music_shuffle or practice_squad_screen or abilities or qb_spy or calendar_engine
         or momentum_on or read_option_runtime or franchise_2026_rules or senior_bowl or guardian_overlay or my_career or screen_hooks or coverage_trail or franchise_edit_player or cpu_money_downs != "retail" or accelerated_clock or coin_defer or decided_clock or cpu_scrambles == "modern" or weekly_prep or weekly_prep_cpu or weekly_prep_remember or coach_ai or playbook_pair or deep_zone_facing or deep_zone_bail or reserves_16 or created_teams_extra or camera or franchise_autosave or historic_teams_quick_game or espn25_more_moments or historic_stock_books or espn25_era_rules
         or (anniversary_kickoff and anniversary_kickoff_tables is not None) or bool(widescreen_menus) or bool(team_logo_swap) or bool(period_goalposts)
         or k128_memory or letter_grades or honors_page or roster_capacity,
         _xbe_space_adapter(kickoff_relocated, scorebug_runtime, momentum, defensive_try, zone_drop_cap, all_stadiums, coverage_slider, scramble_tuning,
                            music_shuffle, practice_squad_screen, abilities, qb_spy, calendar_engine, **_r62_space_options(r62), camera=camera, **late_space),
         "xbe_space_patch", "experimental executable space"),
        (franchise_autosave, franchise_autosave_patch, "franchise_autosave_patch", "Franchise Auto Save (experimental)"),
        (camera, camera_patch, "camera_patch", "camera"),
        (coverage_slider, coverage_slider_patch, "coverage_slider_patch", "experimental Coverage slider response"),
        (scramble_tuning, scramble_tuning_patch, "scramble_tuning_patch", "experimental slow-QB acceleration"),
        (all_stadiums, roster_storage_patch, "all_stadiums_patch", "all 82 Create a Team stadiums (experimental)"),
        (calendar_engine, calendar_engine_patch, "calendar_engine_patch", "128-season calendar (experimental)"),
        # b780-season1: rides with the calendar (its date helpers); no allocation, the code sits in four helpers only the old tail called
        (calendar_engine, later_schedule_patch, "later_schedule_patch", later_schedule_patch.BUILD_CAPTION),
        (abilities, _abilities_adapter(abilities_off_week, abilities_lock_right_stick, abilities_lock_special_moves, abilities_lock_speedster,
                            abilities_right_stick_stars_only, abilities_button_moves_stars_only,
                            abilities_charge_stars_only, abilities_star_access),
         "abilities_patch", "experimental player abilities rules v2"),
        (qb_spy, _qb_spy_adapter(qb_spy_intent_table), "qb_spy_patch", "QB spy for zone, man and rush (experimental)"),
        (music_shuffle, music_shuffle_selection or (music_playlist_patch.default_selection(payload) if music_shuffle else None), "music_shuffle_patch", "experimental music playlist"),
        (practice_squad_screen or retire_installed_practice_screen, practice_squad_screen_patch,
         "practice_squad_screen_patch", "retired Practice Squad screen compatibility"),
        (kickoff_relocated, kickoff_relocated_patch,
         "kickoff_relocated_patch", "experimental relocated kickoff"),
        (scorebug_runtime, scorebug_runtime_patch, "scorebug_runtime_patch", "experimental scorebug effects"),
        (momentum_on, _momentum_adapter(momentum, momentum_contact, momentum_collisions, momentum_collision_level), "momentum_patch", "experimental player momentum"),
        (read_option_runtime, _read_option_adapter(read_option_intent_table), "read_option_runtime_patch", "read option mesh controls (experimental)"),
        (screen_hooks, screen_hooks_patch, "screen_hooks_patch", "screen pass timing hooks (second experiment)"),
        (coverage_trail, _coverage_trail_adapter(coverage_hitch_brake), "coverage_trail_patch", "Close pursuit recovery (experimental)"),
        (franchise_edit_player, franchise_edit_player_patch, "franchise_edit_player_patch", "Franchise Edit Player (experimental)"),
        (cpu_money_downs != "retail", _cpu_money_downs_adapter(cpu_money_downs), "cpu_money_downs_patch", cpu_money_downs_patch.BUILD_CAPTION),
        (accelerated_clock, _accelerated_clock_adapter(accelerated_clock_minimum_seconds), "accelerated_clock_patch", accelerated_clock_patch.BUILD_CAPTION),
        (coin_defer, coin_defer_patch, "coin_defer_patch", coin_defer_patch.BUILD_CAPTION),
        (decided_clock, _decided_clock_adapter(decided_clock_margin, decided_clock_seconds),
         "decided_clock_patch", decided_clock_patch.BUILD_CAPTION),
        (cpu_scrambles == "modern", cpu_scrambles_patch,
         "cpu_scrambles_patch", cpu_scrambles_patch.BUILD_CAPTION),
        (historic_teams_quick_game, historic_quick_game_patch,
         "historic_teams_quick_game_patch", historic_quick_game_patch.BUILD_CAPTION),
        (espn25_more_moments, more_moments_patch, "espn25_more_moments_patch", more_moments_patch.BUILD_CAPTION),
        (espn25_named_previews, moment_venues_patch, "espn25_venue_names_patch", moment_venues_patch.BUILD_CAPTION),
        (historic_stock_books, stock_books_patch, "historic_stock_books_patch", stock_books_patch.BUILD_CAPTION),
        (k128_memory, _k128_adapter(k128_roster_heap, k128_early,
                                    k128_requires_128(guardian_overlay, reserves_16, created_teams_extra, roster_capacity, sim_qb_standard)),
         "k128_patch", k128_patch.BUILD_CAPTION),
        # b77-f4: late owner, after K128 (display only: no gameplay data)
        (letter_grades, letter_grades_patch, "letter_grades_patch", letter_grades_patch.BUILD_CAPTION),
        # b77-f5: late owner, after the letter grades (Player Card page + the game's own award commits)
        (honors_page, honors_patch, "honors_patch", honors_patch.BUILD_CAPTION),
        (weekly_prep, _weekly_prep_adapter(weekly_prep_cpu, weekly_prep_remember), "weekly_prep_patch", "Weekly preparation (experimental, unwitnessed)"),
        (coach_ai, coach_ai_patch, "coach_ai_patch", coach_ai_patch.BUILD_CAPTION),
        (cpu_money_downs != "retail" or coach_ai, third_down_patch, "cpu_third_down_patch", third_down_patch.BUILD_CAPTION),
        (playbook_pair, playbook_pair_patch, "playbook_pair_patch", "Separate offensive and defensive playbooks (experimental)"),
        (deep_zone_facing or deep_zone_bail, _deep_zone_adapter(deep_zone_facing, deep_zone_bail), "deep_zone_patch", "deep-zone corner tiers (experimental)"),
        (guardian_overlay, _guardian_overlay_adapter(guardian_everyone_practice), "guardian_overlay_patch", "experimental Guardian cap overlay"),
        (my_career, _my_career_adapter(my_career_setup), "my_career_patch", "MyCareer (experimental)"),
        (crib_reclaim, crib_reclaim_patch, "crib_reclaim_patch", "Crib movie cut (experimental)"),
        (reserves_16 or created_teams_extra or roster_capacity, _roster_arena_adapter(reserves_16, created_teams_extra, roster_capacity), "roster_arena_growth", "experimental larger roster capacity arena"),
        (franchise_2026_rules, _franchise_2026_adapter(), "franchise_2026_rules_patch", "2026 franchise rules (unavailable)"),
        (senior_bowl, _senior_bowl_adapter(), "senior_bowl_patch", "Senior Bowl native event (unavailable)"),
        (zone_drop_cap, zone_drop_patch, "zone_drop_patch", "experimental initial corner deep-zone cap"),
        (music_metadata is not None, _music_metadata_adapter(music_metadata),
         "music_metadata_patch", "music library titles"),
        # b76-vb3: last, after the kickoff (legacy or relocated) and the kick rules it gates; it needs the disc's tables.
        (bool(anniversary_kickoff) and anniversary_kickoff_tables is not None, _anniversary_kickoff_adapter(anniversary_kickoff_tables, kickoff_return_blocking),
         "anniversary_kickoff_patch", anniversary_kickoff_patch.BUILD_CAPTION),
        # b76-vb3 D2: after widescreen (installed in the first owner loop); it enters the camera activation call first.
        (bool(widescreen_menus), widescreen_menus_patch, "widescreen_menus_patch", widescreen_menus_patch.BUILD_CAPTION),
        # b76-pf P1: the eighth field swap pair (a read-only table and the loop's two bounds); nothing else touches them.
        (bool(team_logo_swap), team_logo_swap_patch, "team_logo_swap_patch", team_logo_swap_patch.BUILD_CAPTION),
        # b77-v1b: last of the executable owners; the four goalpost sites and its 304-byte cave (the retail sites are accepted)
        (bool(period_goalposts), period_goalposts_patch, "period_goalposts_patch", period_goalposts_patch.BUILD_CAPTION),
        (espn25_era_rules, era_rules_patch, "espn25_era_rules_patch", era_rules_patch.BUILD_CAPTION),
        # ui1: last. Career Home re-points MyCareer's Apartment (after letter grades) and takes the extra section slot,
        # which a jukebox music library also needs: with music titles the Classic Apartment stays (receipt says so).
        (my_career and my_career_home and my_career_setup is None and music_metadata is None,
         my_career_home_patch, "my_career_home_patch",
         my_career_home_patch.BUILD_CAPTION),
    ):
        if not flag:
            continue
        state = module.retirement_status(patched) if module is practice_squad_screen_patch else module.status(patched)
        accepted = ("retail", "applied", "needs_fix") if module is stock_books_patch else ("retail", "applied")
        if getattr(module, "UPGRADES_PREVIOUS", False):
            accepted += ("previous",)   # b780 n6: a beta-79 install (honors + champions, camera v7, K128), upgraded in place
        # b780 n6: a beta-79 install that cannot be updated in place says so in plain words
        _require(state in accepted, getattr(module, "PREVIOUS_REFUSAL", None) if state == "previous"
                 and getattr(module, "PREVIOUS_REFUSAL", None) else f"{label} is {state}; refusing")
        patched, sub_receipt = module.apply(patched)
        receipt[key] = sub_receipt
        receipt["changed_byte_count"] = int(receipt.get("changed_byte_count", 0)) + int(sub_receipt["changed_bytes"])
    patched, text_fit_receipt = b81_text_fit.apply(patched)
    receipt["b81_text_fit_patch"] = text_fit_receipt
    receipt["changed_byte_count"] = int(receipt.get("changed_byte_count", 0)) + int(text_fit_receipt["changed_bytes"])
    receipt["legacy_accel_ramp_disabled_by_momentum_profile"] = bool(legacy_disabled)
    if my_career and my_career_home and music_metadata is not None:
        receipt["my_career_home_skipped"] = "the jukebox music library uses the extra section slot"
    return patched, receipt


def write_xbe_copy(
    source_xbe: Path | str,
    target_xbe: Path | str,
    *,
    settings: TuningSettings | None = None,
    curves: Mapping[str, Sequence[tuple[float, float]]] | None = None,
    overwrite: bool = False,
    catch_slider: bool = False,
    forward_pass_ruling: bool = False,
    accel_ramp: bool = False,
    draft_ai: bool = False,
    edge_rename: bool = False,
    returner_fix: bool = False,
    progression: bool = False,
    scheme_labels: bool = False,
    camera: bool = False,
    kick_rules: bool = False,
    widescreen: bool = False,
    overtime: bool = False,
    kick_power: bool = False,
    team_column: bool = False,
    seven_on_seven: bool = False,
    position_row: bool = False,
    probowl_order: bool = False,
    elbow_options: bool = False,
    the1wam_lineman_rating: bool = False,
    xemu_display_list_fix: bool = False, resource_load_guard: bool = False, loader_wakeup_fix: bool = False, rb_rename: bool = False, trophy_room: bool = False, name_keyboard: bool = False,
    franchise_economy: bool = False,
    penalties: str = "",
    uniform_choice: str = "",
    kick_laces: bool = False,
    punter_holder: bool = False,
    franchise_practice: bool = False,
    prospect_names: str = "",
    player_star: bool = False,
    dynamic_kickoff: bool = False,
    dynamic_kickoff_settings: Mapping[str, object] | None = None,
    depth_chart_rows: bool = False,
    practice_squad: bool = False,
    depth_locks: bool = False,
    season_cap: bool = False,
    xbe_space: bool = False,
    kickoff_relocated: bool = False,
    momentum: int = 0, momentum_contact: bool = False,
    defensive_try: bool = False, zone_drop_cap: bool = False,
    scorebug_runtime: bool = False,
    music_policy: str = "retail",
    music_unlock: bool = False,
    music_userlist: bool = False,
    music_metadata=None,
    all_stadiums: bool = False,
    coverage_slider: bool = False, scramble_tuning: bool = False,
    flatter_deep_ball: bool = False, chop_block_toggle: bool = False,
    music_shuffle: bool = False, music_shuffle_selection=None,
    practice_squad_screen: bool = False,
    abilities: bool = False, abilities_off_week: int | None = None,
               abilities_lock_right_stick: bool = False, abilities_lock_special_moves: bool = False, abilities_lock_speedster: bool = True,
               abilities_right_stick_stars_only: bool = False, abilities_button_moves_stars_only: bool = False,
               abilities_charge_stars_only: bool = False, abilities_star_access: Sequence[str] = abilities_patch.DEFAULT_STAR_ACCESS,
    qb_spy: bool = False, qb_spy_intent_table: bytes | None = None,
    calendar_engine: bool = False,
    momentum_collisions=False,
    momentum_collision_level=0,
    read_option_runtime=False,
    franchise_2026_rules=False,
    senior_bowl=False,
    guardian_overlay=False,
    my_career=False,
    screen_hooks=False, coverage_trail=False, coverage_hitch_brake=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, accelerated_clock_minimum_seconds=20, coin_defer=False, decided_clock=False, decided_clock_margin=17, decided_clock_seconds=60, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False,
    reserves_16=False,
    created_teams_extra=0,
    franchise_autosave=False,
    historic_teams_quick_game=False,
    espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False,
    anniversary_kickoff=None,
    anniversary_kickoff_tables=None,
    widescreen_menus=None,
    team_logo_swap=None,
    period_goalposts=None,
    kickoff_return_blocking=False,
    k128_memory=False,
    k128_roster_heap=False,
    k128_early=False,
    letter_grades=False,
    honors_page=False,
    my_career_home=False,
    read_option_intent_table=None,
    guardian_everyone_practice=True,
    my_career_setup=None,
    crib_reclaim=False,
    modern_naming=False,
    espn25_rosters=False,
    sim_qb_standard=False,
) -> dict[str, object]:
    """Write a patched COPY of ``source_xbe`` to ``target_xbe``."""

    _require(not coach_ai, "Automatic coach AI requires a disc image to pair all 32 playbooks")
    r62 = _r62_options(locals())
    _validate_r62_options(**r62)
    momentum_patch._settings(momentum, momentum_contact, momentum_collisions, momentum_collision_level)
    if my_career and my_career_setup is not None:
        my_career_setup = r62["my_career_setup"] = my_career_patch.read_setup(my_career_setup)
    if reserves_16 or created_teams_extra:
        practice_squad, franchise_practice = True, True
        practice_squad_screen = practice_squad_screen or reserves_16
    momentum_on = momentum > 0 or (momentum_collisions and momentum_collision_level > 0)
    _validate_lever_flags(coverage_slider, scramble_tuning, flatter_deep_ball, chop_block_toggle, all_stadiums, defensive_try, zone_drop_cap)
    abilities_patch._locks(lock_right_stick=abilities_lock_right_stick, lock_special_moves=abilities_lock_special_moves, lock_speedster=abilities_lock_speedster)
    abilities_patch._stars(right_stick_stars_only=abilities_right_stick_stars_only, button_moves_stars_only=abilities_button_moves_stars_only,
                           charge_stars_only=abilities_charge_stars_only, star_access=abilities_star_access)
    _validate_wave_a_flags(music_shuffle, music_shuffle_selection, practice_squad_screen, abilities, abilities_off_week, qb_spy, qb_spy_intent_table, calendar_engine)
    _require(type(espn25_rosters) is bool, "espn25_rosters must be boolean")
    _require(not espn25_rosters, "Historic moment rosters need a disc image")
    _require(not espn25_more_moments, "25 more NFL Moments need a disc image")
    if flatter_deep_ball and settings is not None:
        flatter_flight_patch.curves_for(settings)  # refuse conflicting flight choices before copying
    wanted = _resolve_wanted(settings, curves) if (settings is not None or curves is not None) else None
    _require(wanted is not None or forward_pass_ruling or catch_slider or accel_ramp or draft_ai or edge_rename or returner_fix or progression or scheme_labels or camera or kick_rules or kick_power or widescreen or overtime or team_column or seven_on_seven or position_row or probowl_order or elbow_options or the1wam_lineman_rating or xemu_display_list_fix or resource_load_guard or loader_wakeup_fix or rb_rename or trophy_room or name_keyboard or franchise_economy or penalties or uniform_choice or kick_laces or punter_holder or franchise_practice or bool(prospect_names) or player_star or dynamic_kickoff or depth_chart_rows or practice_squad or depth_locks or season_cap or xbe_space or kickoff_relocated or scorebug_runtime or momentum > 0 or momentum_contact or defensive_try or zone_drop_cap or all_stadiums or coverage_slider or scramble_tuning or flatter_deep_ball or chop_block_toggle or music_policy != "retail" or music_unlock or music_userlist or music_metadata is not None
             or music_shuffle or practice_squad_screen or abilities or qb_spy or calendar_engine
         or momentum_collisions or read_option_runtime or franchise_2026_rules or senior_bowl or guardian_overlay or my_career or screen_hooks or coverage_trail or franchise_edit_player or cpu_money_downs != "retail" or accelerated_clock or coin_defer or decided_clock or cpu_scrambles == "modern" or weekly_prep or weekly_prep_cpu or weekly_prep_remember or coach_ai or playbook_pair or deep_zone_facing or deep_zone_bail or reserves_16 or created_teams_extra or crib_reclaim or modern_naming or franchise_autosave or historic_teams_quick_game or espn25_more_moments or historic_stock_books or espn25_era_rules or k128_memory or letter_grades or honors_page or espn25_rosters,
             "nothing requested")
    source = _resolve_source(source_xbe)
    target = Path(target_xbe).expanduser()
    original = source.read_bytes()
    arc_table = settings is not None and settings.arc_by_distance
    patched, receipt = _apply_all(original, wanted, catch_slider, accel_ramp, draft_ai, edge_rename, returner_fix, progression, scheme_labels, camera, kick_rules, widescreen, overtime, arc_table=arc_table, forward_pass_ruling=forward_pass_ruling, flatter_deep_ball=flatter_deep_ball, chop_block_toggle=chop_block_toggle, kick_power=kick_power, team_column=team_column, seven_on_seven=seven_on_seven, position_row=position_row, probowl_order=probowl_order, elbow_options=elbow_options, the1wam_lineman_rating=the1wam_lineman_rating, xemu_display_list_fix=xemu_display_list_fix, resource_load_guard=resource_load_guard, loader_wakeup_fix=loader_wakeup_fix, rb_rename=rb_rename, trophy_room=trophy_room, name_keyboard=name_keyboard, franchise_economy=franchise_economy, penalties=penalties, uniform_choice=uniform_choice, kick_laces=kick_laces, punter_holder=punter_holder, franchise_practice=franchise_practice, prospect_names=prospect_names, player_star=player_star, dynamic_kickoff=dynamic_kickoff, dynamic_kickoff_settings=dynamic_kickoff_settings, depth_chart_rows=depth_chart_rows, practice_squad=practice_squad, depth_locks=depth_locks, season_cap=season_cap, xbe_space=xbe_space, kickoff_relocated=kickoff_relocated, scorebug_runtime=scorebug_runtime, momentum=momentum, momentum_contact=momentum_contact, defensive_try=defensive_try, zone_drop_cap=zone_drop_cap, all_stadiums=all_stadiums, coverage_slider=coverage_slider, scramble_tuning=scramble_tuning, music_policy=music_policy, music_unlock=music_unlock, music_userlist=music_userlist, music_metadata=music_metadata, music_shuffle=music_shuffle, music_shuffle_selection=music_shuffle_selection, practice_squad_screen=practice_squad_screen, abilities=abilities, abilities_off_week=abilities_off_week, abilities_lock_right_stick=abilities_lock_right_stick, abilities_lock_special_moves=abilities_lock_special_moves, abilities_lock_speedster=abilities_lock_speedster, abilities_right_stick_stars_only=abilities_right_stick_stars_only, abilities_button_moves_stars_only=abilities_button_moves_stars_only, abilities_charge_stars_only=abilities_charge_stars_only, abilities_star_access=abilities_star_access, qb_spy=qb_spy, qb_spy_intent_table=qb_spy_intent_table, calendar_engine=calendar_engine, **r62)
    _require(punter_holder or patched != original, "nothing to write: the requested curves and patches already match the file")
    _prepare_target(source, target, overwrite)
    descriptor = _open_binary(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    try:
        view = memoryview(patched)
        written = 0
        while written < len(patched):
            written += os.write(descriptor, view[written:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    result = target.read_bytes()
    _require(result == patched, "target read-back differs from the patched bytes")
    if flatter_deep_ball:
        wanted = {**(wanted or {}), "lobspeed": flatter_flight_patch.FLAT_LOBSPEED}
    verified = _verify_written(result, wanted or {})
    arc_state = arc_table_status(result)
    if arc_table:
        _require(arc_state == "applied", "arc-by-distance table did not read back as applied")
    preview_curves = {n: verified[n] for n in EDITABLE_CURVES}
    if arc_state in ("applied", "legacy_high_arc"):
        preview_curves["lobspeed"] = read_arc_table(result)["points"]
    return {
        "schema": WRITE_SCHEMA,
        "container": "xbe",
        "arc_table": arc_state,
        "catch_slider": catch_slider_patch.status(result),
        "accel_ramp": accel_ramp_patch.status(result),
        "draft_ai": draft_ai_patch.status(result),
        "draft_class": draft_class_patch.status(result),
        "edge_rename": edge_rename_patch.status(result),
        "returner_fix": returner_fix_patch.status(result),
        "progression": progression_patch.status(result),
        "franchise_economy": franchise_economy_patch.status(result),
        "scheme_labels": scheme_labels_patch.status(result),
        "camera": camera_patch.status(result),
        "kick_rules": kick_rules_patch.status(result),
        "cpu_kick_aim": cpu_kick_aim_patch.status(result),
        "dynamic_kickoff": dynamic_kickoff_patch.status(result),
        "dynamic_kickoff_settings": dynamic_kickoff_patch.read_settings(result),
        "depth_chart_rows": depth_chart_rows_patch.status(result),
        "practice_squad": practice_squad_patch.status(result),
        "practice_reserves": practice_reserves_patch.status(result),
        "depth_locks": depth_locks_patch.status(result),
        "screen_timing": "n/a",
        "guardian_cap": "n/a",
        "season_cap": season_cap_patch.status(result),
        **_grown_status_fields(result),
        "xbe_space": xbe_space_patch.status(result),
        "kickoff_relocated": kickoff_relocated_patch.status(result),
        "scorebug_runtime": scorebug_runtime_patch.status(result),
        "scorebug_xbe": scorebug_reference.xbe_status(result),
        "espn25_rosters": "n/a",
        "music_metadata_patch": music_metadata_patch.status(result),
        **_music_status(result),
        "kickoff_relocated_settings": kickoff_relocated_patch.read_settings(result),
        "playoff_picture": playoff_picture_patch.status(result),
        "kick_power": _kick_power_status(result),
        "widescreen": widescreen_patch.status(result),
        "overtime": overtime_patch.status(result),
        "team_column": team_column_patch.status(result),
        "seven_on_seven": seven_on_seven_patch.status(result),
        "position_row": position_row_patch.status(result),
        "probowl_order": probowl_order_patch.status(result),
        "elbow_options": elbow_options_patch.status(result),
        "the1wam_lineman_rating": lineman_rating_patch.status(result),
        "xemu_display_list_fix": display_list_patch.status(result),
        "resource_load_guard": resource_load_guard_patch.status(result),
        "loader_wakeup_fix": loader_wakeup_patch.status(result),
        "rb_rename": rb_rename_patch.status(result),
        "trophy_room": trophy_room_patch.status(result),
        "name_keyboard": name_keyboard_patch.status(result),
        "penalties": penalties_patch.status(result),
        "uniform_choice": uniform_choice_patch.status(result),
        "kick_laces": kick_laces_patch.status(result),
        "punter_holder": punter_holder_patch.build_status(result),
        "franchise_practice": franchise_practice_patch.status(result),
        "prospect_names": prospect_names_patch.xbe_status(result),
        "player_star": player_star_patch.status(result),
        "boot_logo": boot_logo.status(result),
        "source": {"path": str(source), "sha256": _digest(original),
                   "matches_retail_sha256": _digest(original) == RETAIL_XBE_SHA256},
        "target": {"path": str(target), "sha256": _digest(result)},
        "settings": None if settings is None else {"max_deep_yards": settings.max_deep_yards, "arc": settings.arc, "realistic_flight": settings.realistic_flight, "arc_by_distance": settings.arc_by_distance},
        "curves_requested": {name: list(pairs) for name, pairs in (wanted or {}).items()},
        **receipt,
        "verified_curves": verified,
        "preview": [row.__dict__ for row in preview(preview_curves)],
        "signature_status": (
            "RSA signature left stale; patched XBE is xemu-only (xemu enforces no "
            "XBE integrity). Real hardware needs a resign this tool cannot produce."
        ),
    }


_COPY_CHUNK = 32 * 1024 * 1024


def _transactional_image_writer(writer):
    from functools import wraps
    import tempfile

    @wraps(writer)
    def write(source_image, target_image, **kwargs):
        source = Path(source_image).resolve(strict=True)
        target = Path(target_image).absolute()
        _require(not target.is_symlink(), "target is not a regular file")
        _require(source != target.resolve() and not (target.exists() and os.path.samefile(source, target)),
                 "source and target are the same file")
        from .image_use import check_image_destination, publish_image
        previous_target = check_image_destination(target, overwrite=kwargs.get("overwrite", False))
        with tempfile.TemporaryDirectory(prefix=".xbe-disc-", dir=target.parent) as folder:
            stage = Path(folder) / target.name
            receipt = writer(source, stage, **{**kwargs, "overwrite": False})
            publish_image(stage, target, previous_target)
            receipt["target"]["path"] = str(target)
            return receipt
    return write


@_transactional_image_writer
def write_image_copy(
    source_image: Path | str,
    target_image: Path | str,
    *,
    settings: TuningSettings | None = None,
    curves: Mapping[str, Sequence[tuple[float, float]]] | None = None,
    overwrite: bool = False,
    progress: ProgressSink | None = None,
    catch_slider: bool = False,
    forward_pass_ruling: bool = False,
    accel_ramp: bool = False,
    draft_ai: bool = False,
    edge_rename: bool = False,
    returner_fix: bool = False,
    progression: bool = False,
    scheme_labels: bool = False,
    camera: bool = False,
    kick_rules: bool = False,
    widescreen: bool = False,
    overtime: bool = False,
    kick_power: bool = False,
    team_column: bool = False,
    seven_on_seven: bool = False,
    position_row: bool = False,
    probowl_order: bool = False,
    elbow_options: bool = False,
    the1wam_lineman_rating: bool = False,
    xemu_display_list_fix: bool = False, resource_load_guard: bool = False, loader_wakeup_fix: bool = False, rb_rename: bool = False, trophy_room: bool = False, name_keyboard: bool = False,
    franchise_economy: bool = False,
    penalties: str = "",
    uniform_choice: str = "",
    kick_laces: bool = False,
    punter_holder: bool = False,
    franchise_practice: bool = False,
    prospect_names: str = "",
    player_star: bool = False,
    dynamic_kickoff: bool = False,
    dynamic_kickoff_settings: Mapping[str, object] | None = None,
    depth_chart_rows: bool = False,
    practice_squad: bool = False,
    depth_locks: bool = False,
    season_cap: bool = False,
    xbe_space: bool = False,
    kickoff_relocated: bool = False,
    momentum: int = 0, momentum_contact: bool = False,
    defensive_try: bool = False, zone_drop_cap: bool = False,
    scorebug_runtime: bool = False,
    music_policy: str = "retail",
    music_unlock: bool = False,
    music_userlist: bool = False,
    music_metadata=None,
    all_stadiums: bool = False,
    coverage_slider: bool = False, scramble_tuning: bool = False,
    flatter_deep_ball: bool = False, chop_block_toggle: bool = False,
    music_shuffle: bool = False, music_shuffle_selection=None,
    practice_squad_screen: bool = False,
    abilities: bool = False, abilities_off_week: int | None = None,
               abilities_lock_right_stick: bool = False, abilities_lock_special_moves: bool = False, abilities_lock_speedster: bool = True,
               abilities_right_stick_stars_only: bool = False, abilities_button_moves_stars_only: bool = False,
               abilities_charge_stars_only: bool = False, abilities_star_access: Sequence[str] = abilities_patch.DEFAULT_STAR_ACCESS,
    qb_spy: bool = False, qb_spy_intent_table: bytes | None = None,
    calendar_engine: bool = False,
    momentum_collisions=False,
    momentum_collision_level=0,
    read_option_runtime=False,
    franchise_2026_rules=False,
    senior_bowl=False,
    guardian_overlay=False,
    my_career=False,
    screen_hooks=False, coverage_trail=False, coverage_hitch_brake=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, accelerated_clock_minimum_seconds=20, coin_defer=False, decided_clock=False, decided_clock_margin=17, decided_clock_seconds=60, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False,
    reserves_16=False,
    created_teams_extra=0,
    franchise_autosave=False,
    historic_teams_quick_game=False,
    espn25_more_moments=False, espn25_named_previews=False, historic_stock_books=False, espn25_era_rules=False,
    anniversary_kickoff=None,
    anniversary_kickoff_tables=None,
    widescreen_menus=None,
    team_logo_swap=None,
    period_goalposts=None,
    kickoff_return_blocking=False,
    k128_memory=False,
    k128_roster_heap=False,
    k128_early=False,
    letter_grades=False,
    honors_page=False,
    my_career_home=False,
    read_option_intent_table=None,
    guardian_everyone_practice=True,
    my_career_setup=None,
    crib_reclaim=False,
    modern_naming=False,
    guardian_players=None,
    _defer_image_resources=False,
    _consume_source=False,
    espn25_rosters=False,
    sim_qb_standard=False,
) -> dict[str, object]:
    """Copy a disc image and patch ``default.xbe`` inside the COPY.

    The source is opened read-only and never written.  The copy is byte-exact
    except for the curve tables and the touched section digest of the embedded
    XBE; the receipt lists every changed range.
    """

    if coach_ai:
        cpu_money_downs = "modern2"
    r62 = _r62_options(locals())
    # This image-copy API does not take the late allocator owners (they are installed by mod_build's own steps);
    # keep the runtime reservation honest for the owners it can see.
    late_space = {}
    _validate_r62_options(**r62)
    momentum_patch._settings(momentum, momentum_contact, momentum_collisions, momentum_collision_level)
    if my_career and my_career_setup is not None:
        my_career_setup = r62["my_career_setup"] = my_career_patch.read_setup(my_career_setup)
    if reserves_16 or created_teams_extra:
        practice_squad, franchise_practice = True, True
        practice_squad_screen = practice_squad_screen or reserves_16
    momentum_on = momentum > 0 or (momentum_collisions and momentum_collision_level > 0)
    _require(guardian_overlay or guardian_players is None, "Guardian player selections need guardian_overlay")
    # mod_build preflights its complete plan before invoking its deliberately
    # partial first pass. Standalone image writes validate their own full plan.
    defer_grown = scorebug_runtime or guardian_overlay or franchise_autosave
    momentum_patch._settings(momentum, momentum_contact, momentum_collisions, momentum_collision_level)
    legacy_disabled = momentum_on and accel_ramp
    if momentum_on:
        accel_ramp = False
    _validate_lever_flags(coverage_slider, scramble_tuning, flatter_deep_ball, chop_block_toggle, all_stadiums, defensive_try, zone_drop_cap)
    abilities_patch._locks(lock_right_stick=abilities_lock_right_stick, lock_special_moves=abilities_lock_special_moves, lock_speedster=abilities_lock_speedster)
    abilities_patch._stars(right_stick_stars_only=abilities_right_stick_stars_only, button_moves_stars_only=abilities_button_moves_stars_only,
                           charge_stars_only=abilities_charge_stars_only, star_access=abilities_star_access)
    _validate_wave_a_flags(music_shuffle, music_shuffle_selection, practice_squad_screen, abilities, abilities_off_week, qb_spy, qb_spy_intent_table, calendar_engine)
    _require(type(espn25_rosters) is bool, "espn25_rosters must be boolean")
    if flatter_deep_ball and settings is not None:
        flatter_flight_patch.curves_for(settings)  # refuse conflicting flight choices before copying
    wanted = _resolve_wanted(settings, curves) if (settings is not None or curves is not None) else None
    _require(wanted is not None or forward_pass_ruling or catch_slider or accel_ramp or draft_ai or edge_rename or returner_fix or progression or scheme_labels or camera or kick_rules or kick_power or widescreen or overtime or team_column or seven_on_seven or position_row or probowl_order or elbow_options or the1wam_lineman_rating or xemu_display_list_fix or resource_load_guard or loader_wakeup_fix or rb_rename or trophy_room or name_keyboard or franchise_economy or penalties or uniform_choice or kick_laces or punter_holder or franchise_practice or bool(prospect_names) or player_star or dynamic_kickoff or depth_chart_rows or practice_squad or depth_locks or season_cap or xbe_space or kickoff_relocated or scorebug_runtime or momentum > 0 or momentum_contact or defensive_try or zone_drop_cap or all_stadiums or coverage_slider or scramble_tuning or flatter_deep_ball or chop_block_toggle or music_policy != "retail" or music_unlock or music_userlist or music_metadata is not None
             or music_shuffle or practice_squad_screen or abilities or qb_spy or calendar_engine
         or momentum_collisions or read_option_runtime or franchise_2026_rules or senior_bowl or guardian_overlay or my_career or screen_hooks or coverage_trail or franchise_edit_player or cpu_money_downs != "retail" or accelerated_clock or coin_defer or decided_clock or cpu_scrambles == "modern" or weekly_prep or weekly_prep_cpu or weekly_prep_remember or coach_ai or playbook_pair or deep_zone_facing or deep_zone_bail or reserves_16 or created_teams_extra or crib_reclaim or modern_naming or franchise_autosave or historic_teams_quick_game or espn25_more_moments or historic_stock_books or espn25_era_rules or k128_memory or letter_grades or honors_page or espn25_rosters,
             "nothing requested")
    source = _resolve_source(source_image)
    target = Path(target_image).expanduser()
    report: ProgressSink = progress or (lambda stage, done, total: None)

    holder_defaults = None
    if punter_holder and not _defer_image_resources:
        from . import nfl2k5_roster_records
        holder_defaults = punter_holder_patch.inherited_holder_ids(nfl2k5_roster_records.load_image(source))
    naming_digest = _naming_source_preflight(source, modern_naming)
    if espn25_rosters:
        # compile every historic moment roster against the source before copying anything
        espn25_rosters_patch.apply(espn25_rosters_patch.read_resources(source))
    if crib_reclaim:
        crib_reclaim_patch.plan(source)  # includes the free-space refusal before copying
    src = _open_binary(source, os.O_RDONLY)
    try:
        size = os.fstat(src).st_size
        offset, length = image_xbe_extent(src, size)
        original = platform_compat.pread(src, length, offset)
        _require(len(original) == length, "short read of default.xbe from the source image")
        arc_table = settings is not None and settings.arc_by_distance
        report("Preparing default.xbe patches", 0, 0)
        if not _defer_image_resources:
            _check_installed_runtime_settings(original, r62)
        patched, receipt = _apply_all(original, wanted, catch_slider, accel_ramp, draft_ai, edge_rename, returner_fix, progression, scheme_labels, camera and not defer_grown, kick_rules, widescreen, overtime, arc_table=arc_table, forward_pass_ruling=forward_pass_ruling, flatter_deep_ball=flatter_deep_ball, chop_block_toggle=chop_block_toggle, kick_power=kick_power, team_column=team_column, seven_on_seven=seven_on_seven, position_row=position_row, probowl_order=probowl_order, elbow_options=elbow_options, the1wam_lineman_rating=the1wam_lineman_rating, xemu_display_list_fix=xemu_display_list_fix, resource_load_guard=resource_load_guard, loader_wakeup_fix=loader_wakeup_fix, rb_rename=rb_rename, trophy_room=trophy_room, name_keyboard=name_keyboard, franchise_economy=franchise_economy, penalties=penalties, uniform_choice=uniform_choice, kick_laces=kick_laces, punter_holder=punter_holder, franchise_practice=franchise_practice, prospect_names=prospect_names, player_star=player_star, dynamic_kickoff=dynamic_kickoff, dynamic_kickoff_settings=dynamic_kickoff_settings, depth_chart_rows=depth_chart_rows, practice_squad=practice_squad, depth_locks=depth_locks, season_cap=season_cap, xbe_space=xbe_space and not defer_grown, kickoff_relocated=kickoff_relocated and not defer_grown, scorebug_runtime=False, momentum=0 if defer_grown else momentum, momentum_contact=False if defer_grown else momentum_contact, defensive_try=defensive_try and not defer_grown, zone_drop_cap=zone_drop_cap and not defer_grown, all_stadiums=all_stadiums and not defer_grown, coverage_slider=coverage_slider and not defer_grown, scramble_tuning=scramble_tuning and not defer_grown, music_policy=music_policy, music_unlock=music_unlock, music_userlist=music_userlist, music_metadata=None if defer_grown else music_metadata, music_shuffle=music_shuffle and not defer_grown, music_shuffle_selection=None if defer_grown else music_shuffle_selection, practice_squad_screen=practice_squad_screen and not defer_grown, abilities=abilities and not defer_grown, abilities_off_week=None if defer_grown else abilities_off_week, abilities_lock_right_stick=abilities_lock_right_stick, abilities_lock_special_moves=abilities_lock_special_moves, abilities_lock_speedster=abilities_lock_speedster, abilities_right_stick_stars_only=abilities_right_stick_stars_only, abilities_button_moves_stars_only=abilities_button_moves_stars_only, abilities_charge_stars_only=abilities_charge_stars_only, abilities_star_access=abilities_star_access, qb_spy=qb_spy and not defer_grown, qb_spy_intent_table=None if defer_grown else qb_spy_intent_table, calendar_engine=calendar_engine and not defer_grown, _defer_runtime_settings=bool(_defer_image_resources or defer_grown), **_deferred_r62_options(r62, defer_grown))
        disc_before: dict[str, object] = {}
        # The file table is read for every build: the text fit's pack 0 sites (always on) are found through it, not only
        # the EDGE rename's (integration round 3: it was read only with the rename, so a build without it told a real
        # disc "disc image has no vc_53450030/0").
        entries, _directory = _xdvdfs_module().parse_xdvdfs(src, size)
        if edge_rename:
            disc_before = edge_rename_patch.disc_status(src, entries)
        # A private build pass can be byte-identical while the final resource
        # pass still has work. Its complete settings were checked before copy.
        _require(_defer_image_resources or holder_defaults is not None or defer_grown or reserves_16 or created_teams_extra or crib_reclaim or modern_naming or patched != original or disc_before.get("status") == "retail",
                 "nothing to write: the requested curves and patches already match the image")
        _prepare_target(source, target, overwrite)
        if _consume_source:
            # Only mod_build's owned, verified private intermediate uses this.
            # Close the source handle before moving it (Windows sharing rules).
            _require(os.fstat(src).st_nlink == 1, "staged image must not have hard links")
            os.close(src)
            src = None
            os.replace(source, target)
            dst = _open_binary(target, os.O_RDWR)
        else:
            dst = _open_binary(target, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        source_hasher = None
        try:
            if not _consume_source:
                from .build_io import copy_descriptors
                import hashlib
                # The source is hashed as it is copied, so the build's measured
                # outcome never reads it again (beta 74).
                source_hasher = hashlib.sha256()
                copy_descriptors(src, dst, size, report, source_hasher)
            report("Writing default.xbe changes", 0, 0)
            ranges: list[tuple[int, int]] = []
            i = 0
            while i < len(original):
                if original[i] != patched[i]:
                    j = i
                    while j < len(original) and original[j] != patched[j]:
                        j += 1
                    ranges.append((i, j))
                    i = j
                else:
                    i += 1
            xbe_relocation: dict[str, object] | None = None
            if len(patched) != EXPECTED_XBE_SIZE:
                # Validate recognized growth and transactional same-size replays.
                xbe_relocation = depth_chart_storage.write_image_xbe(dst, patched)
            else:
                for a, b in ranges:
                    written = platform_compat.pwrite(dst, patched[a:b], offset + a)
                    _require(written == b - a, "short write while patching the copy")
            disc_receipt: dict[str, object] | None = None
            if edge_rename:
                report("Renaming Def End players and trivia text in the copy", 0, 0)
                disc_receipt = edge_rename_patch.apply_disc(dst, entries, platform_compat.pwrite)
            report("Fitting clipped text in the copy", 0, 0)
            text_fit_disc = b81_text_fit.apply_disc(dst, entries, platform_compat.pwrite)
            os.fsync(dst)
        finally:
            os.close(dst)
    finally:
        if src is not None:
            os.close(src)
    report("Verifying the patched copy", 0, 0)
    check = _open_binary(target, os.O_RDONLY)
    try:
        grown = int(xbe_relocation["image_growth"]) if xbe_relocation else 0
        actual_size = os.fstat(check).st_size
        _require(actual_size == size + grown, "copied image has the wrong size")
        after_offset, after_length = image_xbe_extent(check, actual_size)
        after = platform_compat.pread(check, after_length, after_offset)
    finally:
        os.close(check)
    _require(after == patched, "patched default.xbe read-back differs inside the copy")
    if xbe_relocation is not None:
        receipt = {**receipt, "xbe_relocation": xbe_relocation}
    if disc_receipt is not None:
        check = _open_binary(target, os.O_RDONLY)
        try:
            disc_after = edge_rename_patch.disc_status(check, entries)
        finally:
            os.close(check)
        _require(disc_after == disc_receipt["after"], "EDGE disc sites read back differently inside the copy")
        receipt = {**receipt, "edge_rename_disc_patch": disc_receipt,
                   "changed_byte_count": int(receipt.get("changed_byte_count", 0)) + int(disc_receipt["changed_bytes"])}
    check = _open_binary(target, os.O_RDONLY)
    try:
        text_fit_after = b81_text_fit.disc_status(check, entries)
    finally:
        os.close(check)
    _require(text_fit_after == text_fit_disc["after"], "text-fit disc sites read back differently inside the copy")
    receipt["b81_text_fit_disc_patch"] = text_fit_disc
    receipt["changed_byte_count"] = int(receipt.get("changed_byte_count", 0)) + int(text_fit_disc["changed_bytes"])
    if scorebug_runtime:
        runtime_receipt = scorebug_reference.runtime_apply_in_place(target, with_kickoff=kickoff_relocated,
            extra_requests=_selected_space_requests(momentum=momentum, defensive_try=defensive_try, zone_drop_cap=zone_drop_cap, all_stadiums=all_stadiums, coverage_slider=coverage_slider, scramble_tuning=scramble_tuning,
                                                    music_shuffle=music_shuffle, practice_squad_screen=practice_squad_screen, abilities=abilities, qb_spy=qb_spy, calendar_engine=calendar_engine, **_r62_space_options(r62), camera=camera, **late_space))
        receipt["scorebug_runtime_patch"] = runtime_receipt
    if guardian_overlay:
        requests = _selected_space_requests(
            with_kickoff=kickoff_relocated, runtime=scorebug_runtime, momentum=momentum,
            defensive_try=defensive_try, zone_drop_cap=zone_drop_cap, all_stadiums=all_stadiums,
            coverage_slider=coverage_slider, scramble_tuning=scramble_tuning,
            music_shuffle=music_shuffle, practice_squad_screen=practice_squad_screen,
            abilities=abilities, qb_spy=qb_spy, calendar_engine=calendar_engine,
            **_r62_space_options(r62), camera=camera, **late_space)
        receipt["guardian_overlay_resources_patch"] = guardian_resources.apply_to_image(
            target, guardian_everyone_practice=guardian_everyone_practice, guardian_players=guardian_players,
            extra_requests=tuple(row for row in requests if row[0] != guardian_overlay_patch.OWNER))
    if defer_grown:
        with target.open("r+b") as stream:
            fd = stream.fileno()
            off, size = _xdvdfs_module().xbe_extent(fd, os.fstat(fd).st_size)
            from . import platform_compat as io, nfl2k5_depth_chart_storage as storage
            final, extra = _apply_all(io.pread(fd, size, off), None, False,
                xbe_space=True, kickoff_relocated=kickoff_relocated, scorebug_runtime=scorebug_runtime,
                momentum=momentum, momentum_contact=momentum_contact, defensive_try=defensive_try,
                zone_drop_cap=zone_drop_cap, all_stadiums=all_stadiums, coverage_slider=coverage_slider, scramble_tuning=scramble_tuning, music_metadata=music_metadata,
                music_shuffle=music_shuffle, music_shuffle_selection=music_shuffle_selection, practice_squad_screen=practice_squad_screen,
                abilities=abilities, abilities_off_week=abilities_off_week, abilities_lock_right_stick=abilities_lock_right_stick, abilities_lock_special_moves=abilities_lock_special_moves, abilities_lock_speedster=abilities_lock_speedster, abilities_right_stick_stars_only=abilities_right_stick_stars_only, abilities_button_moves_stars_only=abilities_button_moves_stars_only, abilities_charge_stars_only=abilities_charge_stars_only, abilities_star_access=abilities_star_access, qb_spy=qb_spy, qb_spy_intent_table=qb_spy_intent_table, calendar_engine=calendar_engine, camera=camera, **r62, **late_space)
            storage.write_image_xbe(fd, final)
        receipt.update({key: value for key, value in extra.items() if key != "scorebug_runtime_patch"})
        check = _open_binary(target, os.O_RDONLY)
        try:
            actual_size = os.fstat(check).st_size
            after_offset, after_length = image_xbe_extent(check, actual_size)
            after = platform_compat.pread(check, after_length, after_offset)
        finally:
            os.close(check)
    receipt["legacy_accel_ramp_disabled_by_momentum_profile"] = bool(legacy_disabled)
    if modern_naming and not _defer_image_resources:
        receipt["modern_naming_resources_patch"] = _finish_naming_image(target, naming_digest, report)
    if espn25_rosters:
        # data-only pass on the private copy, after every executable and relocation pass
        receipt["espn25_rosters_patch"] = espn25_rosters_patch.apply_to_image(target)
    if reserves_16 or created_teams_extra:
        receipt["roster_arena_resource_patch"] = _finish_roster_arena_image(target, reserves_16, created_teams_extra, report)
    if crib_reclaim and not _defer_image_resources:
        receipt["crib_reclaim_image_patch"] = _finish_crib_image(target, report)
    if modern_naming or reserves_16 or created_teams_extra or crib_reclaim:
        with target.open("rb") as stream:
            actual_size = os.fstat(stream.fileno()).st_size
            after_offset, after_length = image_xbe_extent(stream.fileno(), actual_size)
            after = platform_compat.pread(stream.fileno(), after_length, after_offset)
    if holder_defaults is not None:
        defaults = punter_holder_patch.apply_roster_defaults(target, holder_defaults, set())
        receipt["holder_defaults"] = defaults
        receipt["changed_byte_count"] += len(defaults["changed"])
        for note in defaults["user_notes"]:
            report(note, 0, 0)
    if coach_ai and not _defer_image_resources:
        receipt["coach_ai_resources_patch"] = coach_ai_patch.apply_profiles_to_image(
            target, progress=lambda message: report(message, 0, 0))
    if espn25_more_moments:
        # b76-m1: the moments' resources after every relocating pass; One-pool builds reclassify the new files
        with target.open("rb") as stream:
            actual_size = os.fstat(stream.fileno()).st_size
            xbe_offset, xbe_length = image_xbe_extent(stream.fileno(), actual_size)
            final_xbe = platform_compat.pread(stream.fileno(), xbe_length, xbe_offset)
        receipt["espn25_more_moments_resources"] = more_moments_patch.apply_to_image(
            target, one_pool=position_pools_patch.status(final_xbe) in ("applied", "needs_fix"), named=espn25_named_previews)
    if flatter_deep_ball:
        wanted = {**(wanted or {}), "lobspeed": flatter_flight_patch.FLAT_LOBSPEED}
    verified = _verify_written(after, wanted or {})
    arc_state = arc_table_status(after)
    if arc_table:
        _require(arc_state == "applied", "arc-by-distance table did not read back as applied inside the copy")
    preview_curves = {n: verified[n] for n in EDITABLE_CURVES}
    if arc_state in ("applied", "legacy_high_arc"):
        preview_curves["lobspeed"] = read_arc_table(after)["points"]
    return {
        "schema": WRITE_SCHEMA,
        "container": "xiso",
        # The SHA-256 of the source as the copy pass read it, or None when the
        # staged image was consumed in place (beta 74).
        "source_sha256": source_hasher.hexdigest() if source_hasher is not None else None,
        "arc_table": arc_state,
        "catch_slider": catch_slider_patch.status(after),
        "accel_ramp": accel_ramp_patch.status(after),
        "draft_ai": draft_ai_patch.status(after),
        "draft_class": draft_class_patch.status(after),
        "edge_rename": edge_rename_patch.status(after),
        "edge_rename_disc": disc_receipt["after"] if disc_receipt is not None else disc_before or None,
        "returner_fix": returner_fix_patch.status(after),
        "progression": progression_patch.status(after),
        "franchise_economy": franchise_economy_patch.status(after),
        "scheme_labels": scheme_labels_patch.status(after),
        "camera": camera_patch.status(after),
        "kick_rules": kick_rules_patch.status(after),
        "cpu_kick_aim": cpu_kick_aim_patch.status(after),
        "dynamic_kickoff": dynamic_kickoff_patch.status(after),
        "dynamic_kickoff_settings": dynamic_kickoff_patch.read_settings(after),
        "depth_chart_rows": depth_chart_rows_patch.status(after),
        "practice_squad": practice_squad_patch.status(after),
        "practice_reserves": practice_reserves_patch.status(after),
        "depth_locks": depth_locks_patch.status(after),
        "screen_timing": "unchecked",
        "guardian_cap": _guardian_image_status(target),
        "espn25_rosters": _espn25_rosters_image_status(target),
        "guardian_overlay_resources": guardian_resources.image_status(target),
        "roster_arena_resource": roster_arena_image.image_status(target),
        "scorebug_runtime_resources": scorebug_reference.runtime_image_status(target),
        "season_cap": season_cap_patch.status(after),
        **_grown_status_fields(after),
        "xbe_space": xbe_space_patch.status(after),
        "kickoff_relocated": kickoff_relocated_patch.status(after),
        "scorebug_runtime": scorebug_runtime_patch.status(after),
        "scorebug_xbe": scorebug_reference.xbe_status(after),
        "music_metadata_patch": music_metadata_patch.status(after),
        **_music_status(after),
        "kickoff_relocated_settings": kickoff_relocated_patch.read_settings(after),
        "playoff_picture": playoff_picture_patch.status(after),
        "kick_power": _kick_power_status(after),
        "widescreen": widescreen_patch.status(after),
        "overtime": overtime_patch.status(after),
        "team_column": team_column_patch.status(after),
        "seven_on_seven": seven_on_seven_patch.status(after),
        "position_row": position_row_patch.status(after),
        "probowl_order": probowl_order_patch.status(after),
        "elbow_options": elbow_options_patch.status(after),
        "the1wam_lineman_rating": lineman_rating_patch.status(after),
        "xemu_display_list_fix": display_list_patch.status(after),
        "resource_load_guard": resource_load_guard_patch.status(after),
        "loader_wakeup_fix": loader_wakeup_patch.status(after),
        "rb_rename": rb_rename_patch.status(after),
        "trophy_room": trophy_room_patch.status(after),
        "name_keyboard": name_keyboard_patch.status(after),
        "penalties": penalties_patch.status(after),
        "uniform_choice": uniform_choice_patch.status(after),
        "kick_laces": kick_laces_patch.status(after),
        "punter_holder": punter_holder_patch.build_status(after),
        "franchise_practice": franchise_practice_patch.status(after),
        "prospect_names": prospect_names_patch.xbe_status(after),
        "player_star": player_star_patch.status(after),
        "boot_logo": boot_logo.status(after),
        "source": {"path": str(source), "size": size, "xbe_sha256": _digest(original),
                   "xbe_matches_retail_sha256": _digest(original) == RETAIL_XBE_SHA256},
        "target": {"path": str(target), "size": actual_size, "xbe_sha256": _digest(after)},
        "xbe_byte_offset": offset,
        "written_ranges": [{"xbe_offset": f"0x{a:x}", "image_offset": f"0x{offset + a:x}", "length": b - a}
                           for a, b in ranges],
        "settings": None if settings is None else {"max_deep_yards": settings.max_deep_yards, "arc": settings.arc, "realistic_flight": settings.realistic_flight, "arc_by_distance": settings.arc_by_distance},
        "curves_requested": {name: list(pairs) for name, pairs in (wanted or {}).items()},
        **receipt,
        "verified_curves": verified,
        "preview": [row.__dict__ for row in preview(preview_curves)],
        "signature_status": (
            "RSA signature left stale; the patched image is xemu-only (xemu enforces "
            "no XBE integrity). Real hardware needs a resign this tool cannot produce."
        ),
    }


def write_copy(source: Path | str, target: Path | str, **kwargs) -> dict[str, object]:
    """Dispatch on the source container (XBE or disc image)."""

    if is_disc_image(source):
        return write_image_copy(source, target, **kwargs)
    kwargs.pop("_defer_image_resources", None)
    kwargs.pop("progress", None)
    return write_xbe_copy(source, target, **kwargs)


__all__ = [
    "ARC_BY_DISTANCE_LOBSPEED",
    "ARC_TABLE_CURVE",
    "ARC_TABLE_VA",
    "CURVES",
    "Curve",
    "EDITABLE_CURVES",
    "LEGACY_ARC_BY_DISTANCE_LOBSPEED",
    "HIGH_ARC_20260903_LOBSPEED",
    "TOUCH_BAND_20261002_LOBSPEED",
    "LEGACY_RELOCATED_LOBSPEEDS",
    "LOBSPEED_COUNT_SITE_VA",
    "LOBSPEED_PAIRS_SITE_VA",
    "RETAIL_ARC_TABLE_SLOT",
    "apply_arc_table",
    "arc_table_status",
    "effective_lobspeed",
    "read_arc_table",
    "revert_arc_table",
    "EXPECTED_XBE_SIZE",
    "GRAVITY_YD_S2",
    "MAX_MAX_DEEP_YARDS",
    "MIN_MAX_DEEP_YARDS",
    "PREVIEW_ARMS",
    "PreviewRow",
    "REALISTIC_LOBSPEED",
    "READ_SCHEMA",
    "RETAIL_MAX_DEEP_YARDS",
    "RETAIL_XBE_SHA256",
    "ThrowTuningError",
    "TuningSettings",
    "WRITE_SCHEMA",
    "YD_CM",
    "curves_for",
    "infer_settings",
    "interpolate",
    "is_disc_image",
    "locate_curve",
    "plan_patch",
    "preview",
    "read_any",
    "read_curves",
    "read_image",
    "read_xbe",
    "validate_pairs",
    "write_copy",
    "write_image_copy",
    "write_xbe_copy",
]
