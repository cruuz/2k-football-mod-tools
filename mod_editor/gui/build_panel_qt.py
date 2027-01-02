"""Build page: every patch in one place, one source, one copy, one receipt.

Sits under the "Build & Share" navigation entry.  It reads the current state of a default.xbe or
disc image (mod_editor.core.mod_build.inspect), shows every patch as a grouped toggle with its
parameters, and writes one patched copy through mod_editor.core.mod_build.build in a background
thread.  Optional modules that are not present in this build are shown disabled with the reason.
"""

from __future__ import annotations

from mod_editor.core.nfl2k5_source_cache import default_cache_root
from mod_editor.gui.disk_space_qt import DiskSpaceBox
from mod_editor.gui.ux_text import SHUFFLE_BADGE, SHUFFLE_HELP, keep_shuffle_off, plain_error
from mod_editor.core.update_check import BUILD_RELEASE_TAG

from collections.abc import Callable, Mapping
from pathlib import Path

from PyQt5.QtCore import QTimer, QObject, QRunnable, QSize, Qt, QThreadPool, pyqtSignal, pyqtSlot
from mod_editor.gui.task_delivery import READ_WAIT_MS, bound, roomy_pool, writes_in_progress, writing  # b780 CI: 8 MiB worker stacks (macOS)
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import functools
import json
import os
import re
import tempfile
import threading
import time
import traceback
import zipfile
from contextlib import contextmanager
from dataclasses import replace, asdict

from mod_editor.gui import beta62_options as r62_ui
from mod_editor.gui import option_texts
from mod_editor.gui import speed_threshold_ui  # b780-cv5: the Speed separation strength row
from mod_editor.core import build_choices, mod_build, platform_compat
from mod_editor.core import nfl2k5_player_star as player_star
from mod_editor.core import nfl2k5_console_memory as console_memory  # b780-m64b: 128 MB / 64 MB target
from mod_editor.core import nfl2k5_softdrink_roster as softdrink_roster  # hf812: whose roster the disc gets
from mod_editor.core import nfl2k5_throw_tuning as tt
from mod_editor.core.errors import ModEditorError
from mod_editor.core.nfl2k5_project_check import (
    classic_button_words, classic_choice_words, own_plays_problem, pack_file_name, require_original_books,
)
from mod_editor.gui.playbook_pack_dialog_qt import (
    BOOK_SET_EXPLAINER, BookSetTeamsDialog, book_set_status_text, leave_own_plays, own_play_conflicts,
)
from mod_editor.gui.ux_text import (
    KEEP_REDSKINS_FOREIGN_TIP, NOT_TESTED, STUDIO_THEMES, XEMU_LINE, Details, WrappedLabel, WrappingCheckBox,
    build_summary_lines, finished_elsewhere, plain_failure, show_build_failure, show_operation_error, source_captions,
    suggest_copy_name, badge_words, tab_title,
)


def _studio_log_directory():
    """The Studio's log folder (errors.log, builds/), or None outside the running Studio (b791-h3)."""
    try:
        from mod_editor.gui import crash_report
        if not crash_report.reports_enabled("2K5 Mod Studio"):
            return None
        return crash_report.log_directory("2K5 Mod Studio")
    except Exception:  # noqa: BLE001
        return None


#: The narrowest a combo box on the Build page asks to be (see BuildPanel.__init__).
COMBO_FLOOR_WIDTH = 220


def _resolved_build_file(path, what: str) -> Path:
    """Verify the selected file without requiring Windows handle resolution."""
    try:
        selected = platform_compat.io_path(platform_compat.absolute_path(path))
        selected.stat()
        return selected
    except FileNotFoundError as exc:
        raise ValueError(f"{what} is no longer on this computer: {path}. "
                         "It was renamed, moved or deleted after it was chosen.") from exc


SOURCE_FILTER = "NFL 2K5 default.xbe or disc image (default.xbe *.xbe *.xiso *.iso *.img);;All files (*)"
IMAGE_FILTER = "Xbox disc images (*.xiso *.iso *.img);;All files (*)"
XBE_FILTER = "Xbox executables (default.xbe *.xbe);;All files (*)"


# b780-uxfix: one name per preset. The button said "Modern" while the help texts, the FAQ, the release notes, the
# project check and the published "SOFTDRINK patch advanced" all say Advanced.
PRESET_LABELS = {"softdrink_basic": "Basic", "softdrink_advanced": "Advanced", "softdrink_experimental": "Experimental"}
PRESET_BUTTONS = PRESET_LABELS
PRESET_CAPTIONS = {
    "softdrink_basic": ("2004 season and rules. Throw/catching fixes, Franchise draft and free agency, CPU returners, "
                        "kicking power, Player Card team column with real past teams, Edit Player position and Pro Bowl tab order."),
    "softdrink_advanced": ("Basic plus acceleration, progression, position changes, modern rules, 2026 season, "
                           "letter-grade ratings in Franchise, presentation, screen timing and other selected changes. "
                           "Some of it is not seen in the game yet."),
    "softdrink_experimental": ("Advanced plus widescreen, dynamic kickoff alignment, kick laces and, at 128 MB, the new menus and "
                               "call screens. The ESPN cards and the film of the main menu need a SOFTDRINK pack. "
                               "Some of it is not seen in the game yet."),
}
#: One line beside each button; the full text is in the button's tooltip and in Details.
SOFTDRINK_START = "SOFTDRINK 2K28 (recommended)"
SOFTDRINK_START_CAPTION = "Everything in SOFTDRINK 2K28, already checked. Uncheck or change anything."
USE_SOFTDRINK_ROSTER = "Use SOFTDRINK's 2026 roster"
START_LOADED = "SOFTDRINK 2K28 is loaded. Uncheck or change anything below, then press Make my disc."
PRESET_SHORT = {
    "softdrink_basic": "The 2004 season and rules, with fixes.",
    "softdrink_advanced": "Basic plus the 2026 season, modern rules and presentation.",
    "softdrink_experimental": "Advanced plus widescreen and the dynamic kickoff.",
}
SOFTDRINK_START_NOTE = (
    "SOFTDRINK 2K28 opens the release as editable files: its rosters, uniforms, stadiums, art and every option. Nothing is "
    "fixed. Uncheck an option to leave it out, or uncheck \"Include SOFTDRINK league artwork\" to leave out all of its art. "
    "\"Choose SOFTDRINK league artwork\" leaves out single pieces. Making a disc this way uses the full builder and takes "
    "longer than Install SOFTDRINK 2K28 on the Home page.")
# b81: "a few minutes" and then "about two hours" made a good first build look stuck; how long it takes on a player's computer
# is not measured, so no number
LONG_BUILD = ("The first full build can take several hours; later ones are often shorter. Let it run: the progress line names "
              "the step it is working on. ")
#: an option and the ones a build always takes along with it
HELD_BY = {"scorebug_runtime": ("scorebug", "xbe_space"), "depth_chart_rows": ("position_pools", "scheme_labels", "depth_roles")}
BRIEF_CHANGES = 6   # changes named on the first screen of the Make my disc confirmation
# b81 P 12/12: the Hi-res pack's first in-game test (headless xemu, double-size flat-colour art). Shared with the tests.
HIRES_GAME_TESTED = ("Experimental. Tested once in the game (December 12, 2026): with 2x jerseys and numbers, a game with "
                     "one such club played, and a game between two such clubs ran out of memory and went to a black screen "
                     "while loading.")
HIRES_GAME_MEMORY_WARNING = ("Hi-res jerseys and numbers at 2x detail use more game memory. In our test a game between two "
                             "clubs that both had them went to a black screen while loading; a game with one such club played.")
HIRES_GAME_TESTED_FAMILIES = ("helmets", "field_logos", "numbers", "jerseys")   # the families that test carried
HIRES_GAME_MEMORY_FAMILIES = ("jerseys", "numbers")


def hires_game_memory_warning_applies(plan) -> bool:
    """The Make my disc confirmation warns when the plan builds Hi-res jerseys or numbers at 2x detail."""
    families = plan.hires_families if isinstance(plan.hires_families, (tuple, list)) else ()
    return bool(plan.hires_pack and plan.hires_scale == 2 and any(f in families for f in HIRES_GAME_MEMORY_FAMILIES))


PRESET_NOTE = "Review the selected changes below. Unavailable or already-installed changes are listed here."
# Discord, 10/16 (tinpanalley): the Modern preset "doesn't produce a disc with any mods installed".
# These presets are gameplay and franchise options, which are easy to miss in play.
# The SOFTDRINK 2K28 pack (edited rosters, uniforms, stadium art, moments) comes from Share.
PRESET_SCOPE_NOTE = ("Basic, Advanced and Experimental choose gameplay, franchise and presentation changes only. They do not add the "
                     "SOFTDRINK 2K28 pack (its rosters, uniforms, stadiums and moments). For those, start from SOFTDRINK 2K28 "
                     "above, or use Install SOFTDRINK 2K28 on the Home page.")

ANNIVERSARY_OPTIONS = (
    ("espn25_named_previews", "NFL Moments: named previews and period fields",
     "Name the players and Super Bowls, use historic venue names and separate period field reconstructions. "
     "Requires NFL Moments. Later fields and the Unc Bowl are unwitnessed in game."),
    ("historic_stock_books", "Stock playbooks for historic teams",
     "Keep a separate retail playbook bank for historic teams and NFL Moments sides. "
     "Cannot combine with Separate offensive and defensive playbooks. Home-side bindings "
     "were verified in four lab cases; away-side content remains unwitnessed. Moments from 2005 on "
     "use the franchise's current playbook and call shotgun about as often as that team-season did "
     "(nflverse), instead of the engine's fixed 0.05 shotgun weight. In exhibition, season and franchise games each current "
     "franchise calls shotgun about as often as it did in 2025 and 2026 on 1st down, on 2nd down and on 3rd or 4th down, "
     "by yards to go; offline checks only."),
    ("espn25_era_rules", "NFL Moments: rules by season",
     "Use season-specific rules in NFL Moments. Requires NFL Moments, dynamic kickoff, "
     "defensive tries and modern overtime as the base. EXPERIMENTAL / UNWITNESSED in game."),
)
# b776-ai2: the CPU AI options, each its own toggle, off in every preset.
from mod_editor.core import nfl2k5_cpu_qb_reads as _cpu_qb_reads, nfl2k5_db_ball_play as _db_ball_play  # noqa: E402
from mod_editor.core import nfl2k5_run_blocking as _run_blocking  # noqa: E402  b777-ol1
from mod_editor.core import nfl2k5_pass_protection as _pass_protection  # noqa: E402  b778-pr1
from mod_editor.core import nfl2k5_pass_rush_stats as _pass_rush_stats  # noqa: E402  b779-st1
from mod_editor.core import nfl2k5_history_screen as _history_screen  # noqa: E402  b780-j4
from mod_editor.core import nfl2k5_cpu_passer_iq as _cpu_passer_iq  # noqa: E402  b780 a-passer
from mod_editor.core import nfl2k5_cpu_passer_rules as _cpu_passer_rules  # noqa: E402  b81
from mod_editor.core import nfl2k5_carrier_burst as _carrier_burst  # noqa: E402  b81
from mod_editor.core import nfl2k5_person_runs as _person_runs  # noqa: E402  b81
from mod_editor.core import nfl2k5_rookie_caps as _rookie_caps  # noqa: E402  b81
from mod_editor.core import nfl2k5_protection_calls as _protection_calls  # noqa: E402  b780 p1-slide
from mod_editor.core import nfl2k5_intro_autoskip as _intro_autoskip  # noqa: E402  b780-mem1
CPU_AI_OPTIONS = (
    ("cpu_qb_zone_windows", _cpu_qb_reads.BUILD_CAPTION_ZONE, _cpu_qb_reads.HELP_ZONE),
    ("cpu_qb_recheck", _cpu_qb_reads.BUILD_CAPTION_RECHECK, _cpu_qb_reads.HELP_RECHECK),
    ("cpu_qb_tiers", _cpu_qb_reads.BUILD_CAPTION_TIERS, _cpu_qb_reads.HELP_TIERS),  # b779-gp1
    ("cpu_passer_iq", _cpu_passer_iq.BUILD_CAPTION, _cpu_passer_iq.HELP_TEXT),  # b780 a-passer
    ("cpu_passer_rules", _cpu_passer_rules.BUILD_CAPTION, _cpu_passer_rules.HELP_TEXT),  # b81
    ("cpu_return_burst", _carrier_burst.BUILD_CAPTION_RETURNS, _carrier_burst.HELP_RETURNS),  # b81
    ("cpu_catch_burst", _carrier_burst.BUILD_CAPTION_CATCHES, _carrier_burst.HELP_CATCHES),  # b81
    ("cpu_run_burst", _carrier_burst.BUILD_CAPTION_RUNS, _carrier_burst.HELP_RUNS),  # b81
    ("easier_running", _person_runs.BUILD_CAPTION, _person_runs.HELP_TEXT),  # b81
    ("db_ball_play", _db_ball_play.BUILD_CAPTION, _db_ball_play.HELP_TEXT),
)
# b780-cv3: defenders leap only for balls they can reach (off in every preset).
from mod_editor.core import nfl2k5_dive_window as _dive_window  # noqa: E402
CPU_AI_OPTIONS += (("db_dive_window", _dive_window.BUILD_CAPTION, _dive_window.HELP_TEXT),)
# b81-playbooks: the CPU repeats a play less often (off in every preset).
from mod_editor.core import nfl2k5_play_calling as _play_calling  # noqa: E402
CPU_AI_OPTIONS += (("cpu_play_brake", _play_calling.BUILD_CAPTION, _play_calling.HELP_TEXT),)
# b777-qb3: QB accuracy on short and on-the-run throws (on in the experimental preset only).
from mod_editor.core import nfl2k5_qb_accuracy as _qb_accuracy  # noqa: E402
CPU_AI_OPTIONS += (("qb_accuracy", _qb_accuracy.BUILD_CAPTION, _qb_accuracy.HELP_TEXT),)
# b780 b-clock: modern CPU clock management and its overtime window (on in the Advanced and Experimental presets).
from mod_editor.core import nfl2k5_cpu_clock2 as _cpu_clock2  # noqa: E402
CPU_AI_OPTIONS += (("cpu_clock2", _cpu_clock2.BUILD_CAPTION, _cpu_clock2.HELP_TEXT),
                   ("cpu_clock2_overtime", _cpu_clock2.OT_CAPTION, _cpu_clock2.OT_HELP_TEXT))
# b778-fo1: modern sideline catches (no force-out from the 2008 season; on in the Advanced and Experimental presets).
from mod_editor.core import nfl2k5_force_out as _force_out  # noqa: E402
from mod_editor.core import nfl2k5_front_office_delegation as _fo_delegation  # noqa: E402  b81 I18
from mod_editor.core import nfl2k5_module_loader as _module_loader  # noqa: E402  b778-xs1
from mod_editor.core import nfl2k5_crib_trophy_room as _crib_trophy_room  # noqa: E402  b778-xs1
from mod_editor.core import nfl2k5_rookie_faces as _rookie_faces  # noqa: E402
# b778-fa1: CPU clubs keep their stars (franchise veteran cap cut; on in the Advanced and Experimental presets).
# b778-pi1: franchise practice keeps injuries (on with the Coach's Desk Practice row in Advanced and Experimental).
from mod_editor.core import nfl2k5_practice_injuries as _practice_injuries  # noqa: E402
from mod_editor.core import nfl2k5_ball_carrier_ai as _ball_carrier_ai  # noqa: E402
from mod_editor.core import nfl2k5_runner_vision as _runner_vision  # noqa: E402  b780 cv2-runner
# b778-kr1: return coverage takes pursuit angles on kick and punt returns (on in the Advanced and Experimental presets).
from mod_editor.core import nfl2k5_return_coverage as _return_coverage  # noqa: E402
from mod_editor.core import nfl2k5_depth_chart_rows as _special_rows  # noqa: E402
# b780-cv4: CPU defenders cannot slide to the ball for a pick (opt-in, off in every preset).
from mod_editor.core import nfl2k5_catch_snap_limit as _catch_snap_limit  # noqa: E402
# b780-cv7: receivers block for a scrambling QB (off in every preset: a feel test for).
from mod_editor.core import nfl2k5_rookie_caps as _rookie_caps  # noqa: E402  b81
from mod_editor.core import nfl2k5_menu_areas as _menu_areas  # noqa: E402  b82
from mod_editor.core import nfl2k5_new_league as _new_league  # noqa: E402  b82
from mod_editor.core import nfl2k5_line_play as _line_play  # noqa: E402
from mod_editor.core import nfl2k5_scramble_blocking as _scramble_blocking  # noqa: E402
from mod_editor.core import nfl2k5_star_retention as _star_retention  # noqa: E402
from mod_editor.core import nfl2k5_team_building as _team_building  # noqa: E402  b81 team building
from mod_editor.core import nfl2k5_alien_prospect as _alien_prospect  # noqa: E402
from mod_editor.core import nfl2k5_majestic13_venue as _majestic13  # noqa: E402  b82: the Majestic 13 venue
from mod_editor.core import nfl2k5_stadium_sound_library as _stadium_sounds  # noqa: E402  b81
from mod_editor.core import nfl2k5_practice_hall as _practice_hall  # noqa: E402  b81
from mod_editor.core import nfl2k5_two_minute_drill as _two_minute_drill  # noqa: E402  b81
from mod_editor.core import nfl2k5_broadcast_look as _broadcast_look  # noqa: E402  b81
from mod_editor.core import nfl2k5_star_career as _star_career  # noqa: E402  b778-st2
from mod_editor.core import nfl2k5_backfield_cards as _backfield_cards  # noqa: E402
from mod_editor.core import nfl2k5_gadget_play as _gadget_play  # noqa: E402  beta 81 Q62
from mod_editor.core import nfl2k5_sportscenter_lineup as _sportscenter_lineup  # noqa: E402
from mod_editor.core import nfl2k5_inbox_standings as _inbox_standings  # noqa: E402  b778-pc3
from mod_editor.core import nfl2k5_trade_slots as _trade_slots  # noqa: E402  b82
# b778-dr1: the broadcast-paced franchise draft (on in the Advanced and Experimental presets).
from mod_editor.core import nfl2k5_draft_clock as _draft_clock  # noqa: E402
# b778-pg1: franchise in-season weekly progression (off in every preset until the second scale-out).
from mod_editor.core import nfl2k5_weekly_progression as _weekly_progression  # noqa: E402
from mod_editor.core import nfl2k5_player_progress_screen as _player_progress  # noqa: E402
from mod_editor.core import nfl2k5_franchise_footer as _franchise_footer  # noqa: E402  b780 j23
from mod_editor.core import nfl2k5_contract_college_guard as _contract_guard  # noqa: E402
from mod_editor.core import nfl2k5_load_user_team_guard as _load_guard  # noqa: E402  b780 mc1
from mod_editor.core import nfl2k5_save_list_type_guard as _save_list_guard  # noqa: E402  b780 mc1
from mod_editor.core import nfl2k5_coin_toss as _coin_toss  # noqa: E402  hotfix 81.2
from mod_editor.core import nfl2k5_substitution_limit as _substitution_limit  # noqa: E402  hotfix 81.2
from mod_editor.core import nfl2k5_show_block_guard as _show_block_guard  # noqa: E402  b81 ot-crash
from mod_editor.core import nfl2k5_edition_save_notes as _edition_notes  # noqa: E402  beta 81 review M1
from mod_editor.core import nfl2k5_coach_career_fix as _coach_career_fix  # noqa: E402  b780 c1 (wired at b780-int)
from mod_editor.core import nfl2k5_overturn_log as _overturn_log  # noqa: E402  hotfix 81.1
from mod_editor.core import nfl2k5_suggested_call as _suggested_call  # noqa: E402  hotfix 81.2
from mod_editor.core import nfl2k5_fantasy_pool as _fantasy_pool  # noqa: E402  hotfix 81.2
from mod_editor.core import nfl2k5_history_pool as _history_pool  # noqa: E402  b780 hist1
from mod_editor.core import nfl2k5_modern_numbers as _modern_numbers  # noqa: E402  b81 modern numbers
from mod_editor.core import nfl2k5_sim_cb_tackles as _sim_cb_tackles  # noqa: E402
from mod_editor.core import nfl2k5_sim_rb_injuries as _sim_rb_injuries  # noqa: E402  b779-sim2
from mod_editor.core import nfl2k5_sim_realism as _sim_realism  # noqa: E402  b779-sim2 r4
from mod_editor.core import nfl2k5_sim_outcomes as _sim_outcomes  # noqa: E402  b81 game outcomes (same option)
from mod_editor.core import nfl2k5_sim_qb_injuries as _sim_qb_injuries  # noqa: E402  b81 slice 2: installed revision
from mod_editor.core import nfl2k5_coach_carousel as _coach_carousel  # noqa: E402  b780-c6
from mod_editor.core import nfl2k5_standings_records as _standings_records  # noqa: E402  b780-j1
from mod_editor.core import nfl2k5_audible_legend as _audible_legend  # noqa: E402  b780-p3
from mod_editor.core import nfl2k5_injured_reserve as _injured_reserve  # noqa: E402  b780 IR1
from mod_editor.core import nfl2k5_sim_stats as _sim_stats  # noqa: E402
from mod_editor.core import nfl2k5_quick_long_release as _quick_long_release  # noqa: E402  b780-c-release
from mod_editor.core import nfl2k5_option_defaults as _option_defaults  # noqa: E402  b779-df1
from mod_editor.core import nfl2k5_slider_default as _slider_default  # noqa: E402  b81
from mod_editor.core import nfl2k5_forward_pass_line as _forward_pass_line  # noqa: E402  b81
from mod_editor.core import nfl2k5_smooth_names as _smooth_names  # noqa: E402  b81
from mod_editor.core import nfl2k5_full_picture as _full_picture  # noqa: E402  b81
from mod_editor.core import nfl2k5_first_person_helmet as _first_person_helmet  # noqa: E402  b82
from mod_editor.core import nfl2k5_heavy_neck as _heavy_neck  # noqa: E402  b81
from mod_editor.core import nfl2k5_title_any_button as _any_button  # noqa: E402  b81
from mod_editor.core import nfl2k5_name_small_c as _name_small_c  # noqa: E402  b81
from mod_editor.core import nfl2k5_clock_led as _clock_led  # noqa: E402
# b780-b13 (10/28): every preset ticks the Crib cut, and the Basic preset is
# "2004 fixes", so say it where people choose a preset and name the one check box that undoes it (its caption comes from
# the owner module, so the note cannot drift from the box).
PRESET_CRIB_NOTE = ("All three presets and SOFTDRINK 2K28 also cut the Crib down to the Trophy Room (its shops are removed). To keep the whole "
                    f"Crib, untick \"{_crib_trophy_room.BUILD_CAPTION}\" under Gameplay below before you make your disc, and "
                    "\"Crib movie cut\" as well if you want its movies.")
BUILD_OPTIONS = (*r62_ui.OPTIONS, *ANNIVERSARY_OPTIONS,
                 ("team_ratings", "Modern team ratings",
                  "Displays current personnel ratings with slot receivers and nickel corners. Fullbacks are optional. "
                  "Requires modern position pools. Not yet tested in-game."),
                 *CPU_AI_OPTIONS,
                 ("play_art_routes", "Play art: full-length routes",
                  "Draws each route's last segment at its real length in the play-call art, like Madden: go routes run up "
                  "the panel, drags cross the formation, flats and outs reach the sideline. Retail cuts that segment to "
                  "3 yards. Lines stay inside the panel. How plays run is unchanged. Not yet tested in-game."),
                 ("run_blocking", _run_blocking.BUILD_CAPTION, _run_blocking.HELP_TEXT),
                 ("pass_protection", _pass_protection.BUILD_CAPTION, _pass_protection.HELP_TEXT),
                 ("pass_rush_stats", _pass_rush_stats.BUILD_CAPTION, _pass_rush_stats.HELP_TEXT),
                 ("history_screen", _history_screen.BUILD_CAPTION, _history_screen.HELP_TEXT),  # b780-j4
                 ("protection_calls", _protection_calls.BUILD_CAPTION, _protection_calls.HELP_TEXT),  # b780 p1-slide
                 ("intro_autoskip", _intro_autoskip.BUILD_CAPTION, _intro_autoskip.HELP_TEXT),  # b780-mem1
                 ("modern_force_out", _force_out.BUILD_CAPTION, _force_out.HELP_TEXT),  # b778-fo1
                 # b81 I18 (on in every preset). The tab caption stays short (the UX rule is 60 characters); the full wording is
                 # the module help, as for the other franchise owners.
                 ("front_office_delegation", "Front Office: keep Auto Sign flags and trades (experimental)",
                  _fo_delegation.HELP_TEXT),
                 ("module_loader", _module_loader.BUILD_CAPTION, _module_loader.HELP_TEXT),  # b778-xs1
                 ("crib_trophy_room", _crib_trophy_room.BUILD_CAPTION, _crib_trophy_room.HELP_TEXT),  # b778-xs1
                 ("rookie_faces", _rookie_faces.BUILD_CAPTION, _rookie_faces.HELP_TEXT),  # b778-rh1
                 ("rookie_caps", _rookie_caps.BUILD_CAPTION, _rookie_caps.HELP_TEXT),  # b81
                 ("alien_prospect", _alien_prospect.BUILD_CAPTION, _alien_prospect.HELP_TEXT),  # b778-ee1
                 ("majestic13", _majestic13.BUILD_CAPTION, _majestic13.HELP_TEXT),  # b82
                 ("majestic13_super_bowl", _majestic13.SUPER_BOWL_CAPTION, _majestic13.SUPER_BOWL_HELP_TEXT),  # b82
                 ("practice_places", _practice_hall.BUILD_CAPTION, _practice_hall.HELP_TEXT),  # b81
                 ("two_minute_drill", _two_minute_drill.BUILD_CAPTION, _two_minute_drill.HELP_TEXT),  # b81
                 *((piece, _broadcast_look.CAPTIONS[piece], _broadcast_look.HELP_TEXTS[piece]) for piece in _broadcast_look.PIECES),  # b81
                 *((area.key, area.caption, area.help) for area in _menu_areas.AREAS),  # b82
                 ("stadium_sounds", _stadium_sounds.BUILD_CAPTION, _stadium_sounds.HELP_TEXT),  # b81
                 ("stadium_sound_songs", _stadium_sounds.SONGS_CAPTION, _stadium_sounds.SONGS_HELP_TEXT),  # b81
                 ("star_retention", _star_retention.BUILD_CAPTION, _star_retention.HELP_TEXT),  # b778-fa1
                 ("team_building", _team_building.BUILD_CAPTION, _team_building.HELP_TEXT),  # b81 team building
                 ("rookie_caps", _rookie_caps.BUILD_CAPTION, _rookie_caps.HELP_TEXT),  # b81
                 ("new_league_settings", _new_league.BUILD_CAPTION, _new_league.HELP_TEXT),  # b82
                 ("practice_injuries", _practice_injuries.BUILD_CAPTION, _practice_injuries.HELP_TEXT),  # b778-pi1
                 # b778 ci2: the tab caption stays short; the full wording is the module help.
                 ("cpu_ball_carriers", "CPU carriers in bounds; QBs slide past sticks (experimental)",
                  _ball_carrier_ai.HELP_TEXT),  # b778-ai5
                 ("cpu_runner_vision", "CPU carriers see where defenders go: cutbacks (experimental)",
                  _runner_vision.HELP_TEXT),  # b780 cv2-runner: needs cpu_ball_carriers (ANNIVERSARY_DEPENDENCIES)
                 ("return_coverage", _return_coverage.BUILD_CAPTION, _return_coverage.HELP_TEXT),  # b778-kr1
                 ("catch_snap_limit", _catch_snap_limit.BUILD_CAPTION, _catch_snap_limit.HELP_TEXT),  # b780-cv4
                 ("charged_rush", _line_play.BUILD_CAPTIONS["charged_rush"], _line_play.HELP_TEXTS["charged_rush"]),  # b81
                 ("line_reach", _line_play.BUILD_CAPTIONS["line_reach"], _line_play.HELP_TEXTS["line_reach"]),  # b81
                 ("scramble_blocking", _scramble_blocking.BUILD_CAPTION, _scramble_blocking.HELP_TEXT),  # b780-cv7
                 ("star_career", _star_career.BUILD_CAPTION, _star_career.HELP_TEXT),  # b778-st2
                 ("backfield_cards", _backfield_cards.BUILD_CAPTION, _backfield_cards.HELP_TEXT),
                 ("gadget_play", _gadget_play.BUILD_CAPTION, _gadget_play.HELP_TEXT),  # beta 81 Q62
                 ("sportscenter_lineup", _sportscenter_lineup.BUILD_CAPTION, _sportscenter_lineup.HELP_TEXT),  # b778-sc2
                 ("inbox_standings", _inbox_standings.BUILD_CAPTION, _inbox_standings.HELP_TEXT),  # b778-pc3
                 ("trade_slots", _trade_slots.BUILD_CAPTION, _trade_slots.HELP_TEXT),  # b82
                 # b778 ci2: the tab caption stays short; the full wording is the module help.
                 ("franchise_draft_clock", "Franchise draft: 60-second CPU picks (Y next, X next user)",
                  _draft_clock.HELP_TEXT),  # b778-dr1
                 ("weekly_progression", _weekly_progression.BUILD_CAPTION, _weekly_progression.HELP_TEXT),  # b778-pg1
                 ("player_progress", _player_progress.BUILD_CAPTION, _player_progress.HELP_TEXT),  # b778-pg2
                 ("player_progress_visible", _player_progress.VISIBLE_CAPTION,
                  _player_progress.VISIBLE_HELP_TEXT),  # b778-pg3
                 ("franchise_history", _franchise_footer.BUILD_CAPTION, _franchise_footer.HELP_TEXT),  # b780 j23
                 ("contract_college_guard", _contract_guard.BUILD_CAPTION, _contract_guard.HELP_TEXT),  # b778-cr1
                 ("load_user_team_guard", _load_guard.BUILD_CAPTION, _load_guard.HELP_TEXT),  # b780 mc1
                 ("save_list_type_guard", _save_list_guard.BUILD_CAPTION, _save_list_guard.HELP_TEXT),  # b780 mc1
                 ("coin_toss", _coin_toss.BUILD_CAPTION, _coin_toss.HELP_TEXT),  # hotfix 81.2
                 ("substitution_limit", _substitution_limit.BUILD_CAPTION, _substitution_limit.HELP_TEXT),  # hotfix 81.2
                 ("show_block_guard", _show_block_guard.BUILD_CAPTION, _show_block_guard.HELP_TEXT),  # b81 ot-crash
                 ("edition_save_notes", _edition_notes.BUILD_CAPTION, _edition_notes.HELP_TEXT),  # beta 81 review M1
                 ("coach_career_fix", _coach_career_fix.BUILD_CAPTION, _coach_career_fix.HELP_TEXT),  # b780 c1
                 ("overturn_log", _overturn_log.BUILD_CAPTION, _overturn_log.HELP_TEXT),  # hotfix 81.1
                 ("suggested_call", _suggested_call.BUILD_CAPTION, _suggested_call.HELP_TEXT),  # hotfix 81.2
                 ("fantasy_pool", _fantasy_pool.BUILD_CAPTION, _fantasy_pool.HELP_TEXT),  # hotfix 81.2
                 ("history_pool", _history_pool.BUILD_CAPTION, _history_pool.HELP_TEXT),  # b780 hist1
                 ("modern_numbers", _modern_numbers.BUILD_CAPTION, _modern_numbers.HELP_TEXT),  # b81 modern numbers
                 ("sim_cb_tackles", _sim_cb_tackles.BUILD_CAPTION, _sim_cb_tackles.HELP_TEXT),  # b778-cb1
                 ("sim_rb_injuries", _sim_rb_injuries.BUILD_CAPTION, _sim_rb_injuries.HELP_TEXT),  # b779-sim2
                 ("sim_realism", _sim_realism.BUILD_CAPTION, _sim_realism.HELP_TEXT + " " + _sim_outcomes.HELP_TEXT),  # b779-sim2 r4; b81 game outcomes
                 ("coach_carousel", _coach_carousel.BUILD_CAPTION, _coach_carousel.HELP_TEXT),  # b780-c6
                 ("standings_records", _standings_records.BUILD_CAPTION, _standings_records.HELP_TEXT),  # b780-j1
                 ("audible_legend", _audible_legend.BUILD_CAPTION, _audible_legend.HELP_TEXT),  # b780-p3
                 ("modern_injured_reserve", _injured_reserve.BUILD_CAPTION, _injured_reserve.HELP_TEXT),  # b780 IR1
                 ("injured_reserve_guard", _injured_reserve.GUARD_CAPTION, _injured_reserve.GUARD_HELP),  # b780 IR1 (Q66)
                 ("sim_stats", _sim_stats.BUILD_CAPTION, _sim_stats.HELP_TEXT),  # b778-sim1
                 ("quick_long_release", _quick_long_release.BUILD_CAPTION, _quick_long_release.HELP_TEXT),  # b780-c-release
                 ("option_defaults", _option_defaults.BUILD_CAPTION, _option_defaults.HELP_TEXT),  # b779-df1
                 ("custom_slider_default", _slider_default.BUILD_CAPTION, _slider_default.HELP_TEXT),  # b81
                 ("forward_pass_line", _forward_pass_line.BUILD_CAPTION, _forward_pass_line.HELP_TEXT),  # b81
                 ("smooth_names", _smooth_names.BUILD_CAPTION, _smooth_names.HELP_TEXT),  # b81
                 ("heavy_neck", _heavy_neck.BUILD_CAPTION, _heavy_neck.HELP_TEXT),  # b81
                 ("full_picture", _full_picture.BUILD_CAPTION, _full_picture.HELP_TEXT),  # b81
                 ("first_person_helmet", _first_person_helmet.BUILD_CAPTION, _first_person_helmet.HELP_TEXT),  # b82
                 ("title_any_button", _any_button.BUILD_CAPTION, _any_button.HELP_TEXT),  # b81
                 ("name_small_c", _name_small_c.BUILD_CAPTION, _name_small_c.HELP_TEXT),  # b81
                 ("modern_clock_led", _clock_led.BUILD_CAPTION, _clock_led.HELP_TEXT))  # b778-sd4
BUILD_KEYS = tuple(row[0] for row in BUILD_OPTIONS)
# b780 n6: options whose beta-79 install reads "previous" in inspect(); the build upgrades it in place
PREVIOUS_UPGRADE_KEYS = {"punter_holder": "saved field-goal holders", "modern_injured_reserve": "modern injured reserve", "honors_page": "honors page", "camera": "camera", "k128_memory": "128 MB memory",
                         "coin_defer": "opening coin toss", "decided_clock": "late-game clock",
                         "accelerated_clock": "accelerated clock",   # hf812: beta 65 to 81.1, without the count and the in-game switch
                         "load_user_team_guard": "franchise load guard", "save_list_type_guard": "boot save list",
                         "historic_teams_quick_game": "historic teams in Quick Game",
                         # b780 rev1: these two read "previous" on a v0.8 disc too, and the build upgrades them in
                         # place (catch_slider_patch.apply, nfl2k5_sim_cb_tackles.apply); their boxes were greyed out
                         "catch_slider": "catching slider", "sim_cb_tackles": "cornerback tackle credit",
                         # b780 db2: the beta-79 RB injury guard (no fullback rule) is upgraded in place as well
                         "sim_rb_injuries": "simulated RB injuries",
                         # b780 hunt6: revision 1 of the franchise record fixes (the v0.9 release candidates)
                         "coach_career_fix": "coach record and scheduled weather fix" if build_choices.CAREER_WEATHER else "coach record fix",
                         # b81 history-pool: the v0.9 (beta 80) career history pool, upgraded in place
                         "history_pool": "career history pool",
                         # b81 ot-crash review D2: the beta-79 .. v0.9 overtime owner (only ot_expiry's tail differs)
                         # reads "previous"; the owner loop upgrades it in place (nfl2k5_overtime.apply)
                         "overtime": "modern overtime rules"}
PREVIOUS_UPGRADE_KEYS["modern_numbers"] = "modern jersey numbers"  # b81: an earlier page revision is updated in place
PREVIOUS_UPGRADE_KEYS["team_ratings"] = "modern team ratings"  # b81: beta 80 and older rate injured men as injured in Play Now
# hf811 (beta 81.1): v0.10's SportsCenter trades card and score strip read "previous"; the build writes this release's code in place
PREVIOUS_UPGRADE_KEYS["sportscenter_look"] = "SportsCenter in the broadcast look"
PREVIOUS_UPGRADE_KEYS["league_scores_look"] = "scores around the league under the scorebar"
# hotfix 81.1: an earlier build of ours (v0.10 and older) lacks the overturn routine; it reads "previous" and is added in place
PREVIOUS_UPGRADE_KEYS["overturn_log"] = "overturned rulings for the right club"
PREVIOUS_UPGRADE_KEYS["suggested_call"] = "Coach's Pick on defense"   # hotfix 81.2: v0.10.1 and older get it in place
PREVIOUS_UPGRADE_KEYS["fantasy_pool"] = "a fantasy draft that keeps every player"   # hotfix 81.2: v0.10.1 and older get it in place
# hf812: the computer's clock rules and the weekly preparation of beta 81.1 and older read "previous"; the build writes this
# release's code in place. An option and its sub-options go together (UPGRADED_TOGETHER): each owner keeps its settings.
PREVIOUS_UPGRADE_KEYS["cpu_clock2"] = "CPU clock management"
PREVIOUS_UPGRADE_KEYS.update(weekly_prep="weekly preparation", weekly_prep_cpu="weekly preparation of the CPU teams",
                             weekly_prep_remember="remembered weekly preparation")
UPGRADED_TOGETHER = (("weekly_prep", "weekly_prep_cpu", "weekly_prep_remember"),)
# b780 studio1: older revisions that read "legacy" and that the build upgrades in place (progression.apply and
# franchise_economy.apply both accept "retail" or "legacy"). A v0.8 disc reads legacy for both; the boxes were greyed out
# with no badge and no line in the disc summary, so retirement by age and the economy revision could not be added.
# "returner_fix" is dormant until b780 st1 (the KR/PR getter's slot check) is merged: only then does a beta-79 or older disc
# read "legacy" for it, and nfl2k5_returner_fix.apply accepts "retail" or "legacy" the same way.
LEGACY_UPGRADE_KEYS = {"progression": "player growth, decline and retirement", "franchise_economy": "2026 franchise economy",
                       "returner_fix": "CPU kick and punt returner fix",
                       # beta 81: the beta 80 (v0.9) simulated season realism reads "legacy"; sim_realism.apply updates it
                       "sim_realism": "simulated season realism",
                       # beta 81 combined calibration: the v0.8 / v0.9 / beta 80 pass protection (its simulated
                       # pass-pressure centre read a retail float) reads "legacy"; pass_protection.apply updates it
                       "pass_protection": "pass protection",
                       # beta 81: the one weight rule for C, G and T (beta 76 to 80) reads "legacy"
                       "the1wam_lineman_rating": "the1wam lineman rating adjustment"}


# b81 owner pass W1: the words for a part this Studio does not recognize (mod_editor/gui/ux_text.py)
from mod_editor.gui.ux_text import (FINISHED_RELEASE_DISC, RELEASED_DISC_FIXED_PARTS, NOT_RECOGNIZED_BADGE, NOT_RECOGNIZED_ROWS_TIP, NOT_RECOGNIZED_SUMMARY,  # noqa: E402
                                    NOT_RECOGNIZED_TIP, OTHER_VERSION_DISC, OWN_BUILD_BADGE, OWN_BUILD_FIXED_PARTS,
                                    OWN_BUILD_TIP)


def _says_nothing_specific(badge: str) -> bool:
    """b81 owner pass W1: a badge that only says a box cannot be used here (an availability line, the raw state), which
    on a part that reads foreign is replaced by NOT_RECOGNIZED_BADGE. A badge that names its reason stays."""
    return (not badge or badge in ("foreign", "Full supported disc required", NOT_RECOGNIZED_BADGE)
            or badge.startswith(("Needs a supported USA disc image", "Choose a supported USA disc")))


def rebuild_only_reason(state: Mapping[str, object]) -> str:
    """Why this release cannot build on top of the disc the state describes, in plain words, or "" when it can try.

    b780 studio1 (Q69). A disc built by an older release (the released SOFTDRINK 2K28 discs) carries the Modern practice field's
    team logo at midfield, a runtime table in the executable, while its practice facility reads foreign here (or cannot be read: a
    bare executable), so the logo cannot be kept (the engine keeps an installed option only with its parent in the plan) and it
    cannot be turned off in place. A facility that reads retail or applied can be put in the plan with the logo. The
    engine then stops every build at its first check ("Practice field: team logo at midfield (experimental) is installed;
    rebuild from a verified base to turn it off"), and behind that check another waits (the v0.8 plan's next refusal is
    "128 MB memory options differ", the installed heap, early and 128 MB settings not being the page's plan). The page used to
    offer Needs update boxes on such a disc and then let the engine refuse. Both Build and Game Fixes ask this one function."""

    if state.get("v09_standard_update"):
        return ("On this v0.9 standard disc you can select the boot save-list repair, modern injured reserve, starting backfield cards, the gadget player on gadget plays, CPU team building or Simulated injuries (Realistic or Custom also bring the simulated-season realism, the quarterback room and, with injuries above zero, computer trades). "
                "Every update also brings this release's franchise economy, award vote, player development, practice squads of 16, compensatory picks, modern jersey numbers, how often each computer team hurries to the line, and game fixes. "
                "MyCareer stays as it was, except that the team keeps your created player when it cuts its roster. "
                "The playbooks and audibles, Auto Save, the Franchise History and Team History screens, the scorebug effects, pass rush stats, Front Office delegation, the 16:9 picture (players and stadiums a little too wide) and the new rosters, uniforms and art stay as they are on v0.9. "
                "Use your retail disc for those, for other changes or for a league project.")
    if str(state.get("softdrink_release") or "").startswith("SOFTDRINK 2K28 v0.10"):
        # hotfix 81.2: every v0.10 disc, Full and LITE. LITE has no practice field logo, so the page offered over 100 boxes and
        # the engine stopped each of them ("Choose the original source to restore retail mode names").
        return FINISHED_RELEASE_DISC
    if state.get("my_career") == "foreign" and state.get("my_career_home") != "retail":     # no Home page: not a build of ours
        # b82: a beta 81 disc carries a MyCareer this version does not read, and the build would end at that owner's own
        # check ("MyCareer is foreign"). There is no reader for the older form on purpose: people build again.
        return OTHER_VERSION_DISC
    if build_choices.CAREER_CAMERA and state.get("my_career") == "previous" and state.get("own_build_parts") is not None:
        return OTHER_VERSION_DISC        # b81.2: an earlier version's MyCareer that this one reads (v0.10, v0.10.1): the same answer
    if state.get("modern_practice_field_team_logo") == "applied" and state.get("own_build_parts") is not None:
        return OWN_BUILD_FIXED_PARTS     # b81: the facility reads "applied" now, but no build can start from such a disc
    if state.get("modern_practice_field_team_logo") == "applied" and state.get("modern_practice_field") not in ("applied", "retail"):
        # b81 relrev M1: this is also every SOFTDRINK standard disc this release builds (the facility is composed with the
        # disc's colour grade and art, so it never matches the one stored reading), not only a disc an older build made.
        what = "disc" if state.get("container") == "xiso" else "executable"
        return (f"This {what} already has the practice field's team logo at midfield, and this release does not recognise "
                f"its practice field, so it can neither keep the logo nor take it off and cannot build on top of this {what}. "
                f"To change other options, build again from a dump of your own retail disc.")
    return ""
# b780 n6: beta-79 installs this release reads ("previous") but cannot update in place (they grew, or MyCareer and its
# companions are linked together); the option stays off and says to rebuild from the retail game
PREVIOUS_MULTIPLE_RELEASES = {"pass_rush_stats", "history_screen"} | (      # b81.2: and v0.10's and v0.10.1's MyCareer
    {"my_career", "my_career_home"} if build_choices.CAREER_CAMERA else set())
PREVIOUS_REBUILD_KEYS = {"history_screen": "Franchise History", "my_career": "MyCareer", "my_career_home": "MyCareer Hub", "player_progress": "Player Progress",
                         "pass_rush_stats": "pass rush stats", "scorebug_runtime": "scorebug effects",
                         "sim_realism": "simulated season realism",
                         # b780 studio1: the released v0.8 disc reads "previous" for these two as well. A Build cannot
                         # put rookie faces over an earlier release's generator bytes (it starts from retail; b81: only the
                         # in-place v0.9 update and edits upgrade the v0.9 revision), and the Player Progress row belongs
                         # to the screen above; both were greyed out with a generic badge.
                         "rookie_faces": "rookie faces and first names", "player_progress_visible": "Player Progress row"}
# b780 studio1: the plan fields behind the installed runtime options the build will not drop (the modules listed in
# nfl2k5_throw_tuning._check_installed_runtime_settings, and the plan fields their derived switches read:
# widescreen -> 4:3 menus, dynamic kickoff -> the 25th Anniversary kickoff gate, modern goalposts -> period goalposts,
# the practice facility and its team logo -> the logo swap).
KEPT_WHEN_INSTALLED = ("coin_defer", "decided_clock", "accelerated_clock", "historic_teams_quick_game", "espn25_more_moments", "espn25_named_previews",
                       "historic_stock_books", "espn25_era_rules", "dynamic_kickoff", "widescreen", "modern_goalposts",
                       "modern_practice_field", "modern_practice_field_team_logo", "k128_memory", "letter_grades", "honors_page",
                       "coach_ai")
KEPT_NEEDS = {"modern_practice_field_team_logo": "modern_practice_field"}
KEPT_PREVIOUS = frozenset(KEPT_WHEN_INSTALLED).intersection(PREVIOUS_UPGRADE_KEYS)
VENUE_BUILD_KEYS = (
    "modern_sofi", "modern_highmark", "modern_att", "modern_levis", "modern_allegiant",
    "modern_mercedes_benz", "modern_usbank", "modern_lucas_oil", "modern_state_farm",
    "modern_hard_rock", "modern_gillette", "modern_lambeau", "modern_everbank",
    "modern_board_kit", "modern_practice_field", "modern_practice_field_team_logo", "modern_surfaces",
)
# b780 studio1 (Q60): the one table of "this box needs that box" rules, shared with Game Fixes (kept under its old name for callers)
ANNIVERSARY_DEPENDENCIES = r62_ui.REQUIRES


class _Signals(QObject):
    progress = pyqtSignal(str)
    counts = pyqtSignal(int, int)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)


def _release_stopped_work(failure: BaseException) -> None:
    """End what a stopped operation left half done, above all the helper processes of a build step.

    The error stays readable for the failure dialog, and with it the variables of every function it passed through.
    A step that keeps its running results in a variable (nfl2k5_late_steps.ordered_map and stream_map) so kept its
    helpers in memory until the Studio was closed. Only the variables go; the error, its words and its lines stay.
    """
    seen, waiting = set(), [failure]
    while waiting:
        error = waiting.pop()
        if error is None or id(error) in seen:
            continue
        seen.add(id(error))
        traceback.clear_frames(error.__traceback__)
        waiting += (error.__cause__, error.__context__)


class _Task(QRunnable):
    def __init__(self, operation: Callable[[Callable[[str, int, int], None]], object]) -> None:
        super().__init__()
        self.signals = _Signals()
        self._operation = operation
        self.cancelled = threading.Event()
        self.latest_progress = "Preparing the build"
        self.failure: BaseException | None = None
        self.started = time.monotonic()
        self.last_update = self.started
        self._last_emit = 0.0
        # (total, done, started) of the step being reported, so its time estimate counts that step only.
        self._step = (0, 0, self.started)
        self.setAutoDelete(False)

    def run(self) -> None:
        try:
            def progress(message, done, total):
                if self.cancelled.is_set() and not getattr(progress, 'published', False):
                    from mod_editor.core.nfl2k5_project_fit import BuildCancelled
                    raise BuildCancelled("Build cancelled; no output was published. Your project is unchanged.")
                from mod_editor.core.nfl2k5_project_fit import progress_text
                now = time.monotonic()
                # "About N s remaining" is the time spent in THIS step scaled to what is left of it. Counted from the
                # start of the whole build it read "about 3000000 s remaining" on the first block of every step after
                # the first. A new step is a different total, or a count that went back down.
                step_total, step_done, step_started = self._step
                if total != step_total or done < step_done:
                    step_started = now
                self._step = (total, done, step_started)
                message = progress_text(message, done, total, step_started)
                self.latest_progress = message
                self.last_update = now
                if total > 2**31 - 1:  # Qt's int signal is signed 32-bit; discs are larger.
                    self.signals.counts.emit(round(done * 1000 / total), 1000)
                else:
                    self.signals.counts.emit(done, total)
                now = time.monotonic()
                if now - self._last_emit >= 0.1:
                    self._last_emit = now
                    self.signals.progress.emit(message)
            progress.cancelled = self.cancelled
            result = self._operation(progress)
        except BaseException as exc:  # worker failures must always reach Qt
            # b791-h3: the exception itself (its step, resource and the files written for it) stays readable for
            # the failure dialog and Copy summary; the signal still carries the plain sentence.
            self.failure = exc
            _release_stopped_work(exc)      # here, before the page hears of it and can start the next build
            self.signals.failed.emit(plain_error(exc))
        else:
            self.signals.finished.emit(result)


class _Badge(QLabel):
    """The words that qualify an option: on one line when the page has the room, wrapped when it does not."""

    def __init__(self, text: str, parent: QWidget) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        words, line = self.fontMetrics().horizontalAdvance(self.text()), self.heightForWidth(10_000)
        width = next((words + more for more in range(14, 60, 2) if self.heightForWidth(words + more) <= line), words + 60)
        return QSize(width, line)       # the pill's own padding and border differ with the font: measured, not assumed


@functools.lru_cache(maxsize=128)
def _pack_teams(stamp):
    # The full planner validates every play on every pair of books. Only the book targets
    # and the type of offense are needed here, including packs aimed at all teams.
    from mod_editor.core import nfl2k5_playbook_pack as packs
    path, size, _ = stamp
    if size is None or size > packs.MAX_PACK_BYTES:
        return None
    try:
        with path.open(encoding="utf-8") as stream:
            # Studio writes the book first. Skip thousands of plays in a full set.
            head = stream.read(8192)
            match = re.match(r'\s*\{\s*"schema"\s*:\s*"([^"]+)"\s*,\s*"book"\s*:\s*', head)
            try:
                if not match:
                    raise ValueError
                schema, book = match[1], json.JSONDecoder().raw_decode(head, match.end())[0]
            except ValueError:  # longer header or different field order
                doc = json.loads(head + stream.read())
                schema, book = doc["schema"], doc["book"]
        if schema != packs.DEFENSE_SCHEMA:
            return schema == packs.OFFENSE_SCHEMA, packs.PackBook.from_json(book).resolved_targets()
    except (OSError, TypeError, KeyError, ValueError, ModEditorError):
        return None


def _offense_conflict(paths):
    owners = {}
    for path in dict.fromkeys(Path(p) for p in paths):
        pack = _pack_teams(mod_build.input_stamp(path))
        if pack:
            complete, teams = pack
            for team in teams:
                other, full = owners.setdefault(team, (path, complete))
                if other != path and (full or complete):
                    return f"Choose just one offense for {team}, either {other.name} or {path.name}."
    return ""


@functools.lru_cache(maxsize=16)
def _career_problem(stamp):
    try:
        return mod_build.career_rating_problem(tt.my_career_patch.read_setup(stamp[0]))
    except (OSError, ValueError):
        return "Choose a valid MyCareer setup or clear the field to create your player in the game."


@functools.lru_cache(maxsize=16)
def _music_problem(stamp):
    # Same manifest limit as MusicService.load_project. Never extract or encode a song here.
    try:
        with zipfile.ZipFile(stamp[0]) as archive:
            if archive.getinfo("music.json").file_size > 1024**2:
                raise ValueError
            songs = json.loads(archive.read("music.json")).get("songs")
    except (OSError, ValueError, AttributeError, KeyError, RuntimeError, zipfile.BadZipFile):
        return "Choose a valid Music project or turn off Include Music tab replacements."
    if isinstance(songs, list) and songs:
        return ("Turn off Include my music library or Include Music tab replacements "
                "because the Music project already adds songs.")
    return ""


class BuildPanel(QWidget):
    """One-stop build of every patch into a single copy."""

    operation_state_changed = pyqtSignal(bool)
    progress_text_changed = pyqtSignal(str)
    music_library_preview_ready = pyqtSignal(object, object)
    abilities_locks_changed = pyqtSignal(dict)  # rules v2 lock settings (runtime key names) for the Rosters page
    softdrink_requested = pyqtSignal()   # the first starting point; the Studio fetches the files and loads them here
    softdrink_cancelled = pyqtSignal()
    built = pyqtSignal(dict)   # the receipt of the copy just written (Share pre-fills from it)
    book_set_changed = pyqtSignal()   # modern/classic books or pack list edited here; the shell saves it and syncs Playbooks
    memory_locks_changed = pyqtSignal()   # the 64 MB target locked or unlocked options (Game Fixes shows the same locks)

    def __init__(self, facade: object | None = None, parent: QWidget | None = None, *, available=None,
                 theme: str = "dark") -> None:
        super().__init__(parent)
        self._facade = facade
        self._theme = theme if theme in STUDIO_THEMES else "dark"
        self.operation_guard = None
        # b791-h3: the main window says which project the doctor reads after a failed build (saved .2k5mod or session)
        self.doctor_project = None
        self._pool = roomy_pool(QThreadPool(self))
        self._task: _Task | None = None
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(1000)
        self._heartbeat_timer.timeout.connect(self._heartbeat)

        self._state: dict[str, object] | None = None
        self._v09_source_choices = None
        # b81 relrev M2: a saved project's build settings restored on this disc. A project always needs a full build. A
        # click is judged by value instead, wherever the disc cannot take a full build (see _in_place_explicit).
        self._project_settings_restored = False
        self._sim_qb_source_choices = None
        self._sim_qb_other_choice = False
        self._sim_qb_authored = False
        self._preset_applying = False         # fx1: apply_preset holds the child-ticks-parent cascade
        self._replaced_ticks = set()          # b82: older options a new one switched off by itself, given back with it
        self._keep_selection_on_state = False # recovering a vanished build copy keeps the user's ticks
        self._available = mod_build.availability() if available is None else available
        # Named previews use the same shipped moment resources and the venue
        # owner already imported by throw tuning. Keep this UI binding here so
        # release preparation does not change the candidate's build fingerprint.
        self._available = dict(self._available)
        self._available.setdefault("espn25_named_previews", self._available.get("espn25_more_moments", False))
        self._reading = False                 # the shell is inspecting the open disc for us
        self._read_number = 0                 # a disc read that was overtaken by a later one is not shown
        self._source_tasks: list[_Task] = []
        self._read_with: str | None = None    # the logos pack this page's own Choose… read its disc with
        self._target_generated = False        # the target was suggested, not chosen by the user
        # The page hands each finished copy to the next build. These remember
        # that, and what the chain started from, so a renamed or moved copy
        # costs a sentence rather than a build (beta 72.1 tester).
        self._source_is_last_build = False    # the source is a copy this page wrote, not a chosen file
        self._source_before_build: str = ""   # the file the current chain started from
        self._state_before_build: dict[str, object] | None = None
        self.pending_preset: str | None = None  # Getting Started asked for a preset before the disc was read
        # direct inputs the option list edits (initialised before the UI so the first refresh can read them)
        self.commentary: list[mod_build.CommentarySwap] = []
        self.star_players: list[str] = []
        self._star_names: list[str] = []
        self.playbook_packs: list[str] = []
        self._music_shuffle_selection = None  # the Music page's playlist document (schema 1), set by the shell
        self._senior_bowl_options = {}
        self._team_number_scale = {}
        self._my_career_home = mod_build.BuildPlan.my_career_home
        self._head_banks = {"player_heads_bank": "", "prospect_heads_bank": "", "main_menu_film": ""}  # b81: folders a pack or project brings
        self._pack_film = ""            # b82: the main menu's film of the last project loaded, for the Experimental button
        self._guardian_players = None
        self._hires_budget_identity = None
        self._hires_budget_receipt = None
        self._hires_budget_error = ""
        self._hires_budget_tasks = {}
        self._hires_budget_serial = 0
        self._hires_budget_timer = QTimer(self)
        self._hires_budget_timer.setSingleShot(True)
        self._hires_budget_timer.setInterval(200)
        self._hires_budget_timer.timeout.connect(self._preview_hires_budget)
        # b780-m64b: the console memory target. At 64 MB the options that need 128 MB are greyed out; each lock keeps what
        # the box was before (enabled, tooltip, badge) so 128 MB gives it back exactly, and the ticks it took away.
        self._memory_locks: dict[str, tuple[bool, str, str | None]] = {}
        # b81 W4: the boxes the OPEN DISC's state locks on (ticked and disabled by apply_state + _refresh); nothing else is
        # ever treated as installed, whatever the widgets happen to read
        self._locked_on_keys: frozenset[str] = frozenset()
        # the choices of the last saved project that the open disc could not take (a box it disables); carried to the next
        # disc together with the league project, where they are made if that disc allows them
        self._project_wishes: dict[str, object] = {}
        self._preset_waiting: set[str] = set()          # what a preset pressed before any disc could not check yet
        self._start_loading = False
        self._start_recipe: set[str] = set()            # the options of that start, as long as it is what the page works on
        self._start_own_off: set[str] = set()           # those the person took off, with what went off along with them
        self._start_own_on: set[str] = set()            # and those the person put on
        self._ticks_before_press: set[str] = set()
        self._start_source: dict | None = None          # that recipe itself, put on again at the end of every disc read
        self._start_hand: dict[str, object] = {}        # what the person changed since it was loaded
        self._start_roster_file = ""                    # its roster, to go back to after an own one
        self._start_mark: dict[str, object] | None = None
        self._start_art = ("", True)
        self._memory_ticks: set[str] = set()
        # b82: ticks the recommended 64 MB set took from options that are only untested at 64 MB (console_memory.UNTESTED_64)
        self._untested_64_ticks: set[str] = set()
        self._lite_ticks: set[str] = set()   # taken off in LITE though not locked (a locked parent, a preset's rule); back at 128 MB
        self._memory_cost_labels: dict[str, QLabel] = {}
        self._memory_applying = False
        # The memory model can take seconds per plan, so its answer is worked out off the page thread (like the Hi-res
        # budget): the shown line and the refusal are for the plan identity below, never for an older selection.
        self._memory_budget_identity: str | None = None
        self._memory_budget_result = None     # (prediction or None, costs) for that identity
        self._memory_budget_tasks = {}
        self._memory_budget_serial = 0
        self._memory_budget_timer = QTimer(self)
        self._memory_budget_timer.setSingleShot(True)
        self._memory_budget_timer.setInterval(250)
        self._memory_budget_timer.timeout.connect(self._start_memory_budget)
        self._build_ui()
        self.watch_own_clicks(self._boxes().values(), self.momentum_level)
        self._note_build_time_requirements()
        self._fit_narrow_windows()
        self._marks_task = None
        self._marks_modules = dict(self._available)
        self._official_marks_pack_changed()
        self.refresh_book_set()
        self._refresh()
        app = QApplication.instance()
        if app is not None:
            # b81: on quit, no estimate or logos-pack task may outlive the page (a bound QObject method: held weakly).
            app.aboutToQuit.connect(self.shutdown)

    def shutdown(self, timeout_ms: int = -1) -> bool:
        """Stop the two pending estimate timers and wait for this page's pool; True when idle.

        Called on application quit. Tests that build a standalone page call it before deleting the page, so no
        pool thread emits on a task signal object that interpreter shutdown has already destroyed."""
        self._hires_budget_timer.stop()
        self._memory_budget_timer.stop()
        if writes_in_progress(self):
            timeout_ms = -1                 # the logos pack or a build: always waited for
        elif timeout_ms < 0:
            timeout_ms = READ_WAIT_MS       # estimates and checks are reads: waited for briefly
        return bool(self._pool.waitForDone(timeout_ms))

    #: project rule 12/10 (review sweep 6 and 7): requirements the engine checks only when the build starts, said up
    #: front on the box. Each sentence is what the build's own first check tests.
    BUILD_TIME_REQUIREMENTS = {
        "read_option_runtime": "Click SOFTDRINK option to add plays for Read option controls.",
        "coach_carousel": ("Checked when the build starts: the roster must have room for the hiring pool in the coach "
                           "biographies, which a plain retail roster does not have; choose roster edits with that room."),
    }
    COACH_CAROUSEL_RETAIL_ROSTER = ("Turn off Coaching carousel or choose a file with coach or staff changes "
                                    "under Include exported Rosters edits.")

    def _note_build_time_requirements(self) -> None:
        for key, note in self.BUILD_TIME_REQUIREMENTS.items():
            details = self._detail_labels.get(key)
            if details is not None and note not in details.text():
                details.setText((details.text() + " " if details.text() else "") + note)

    #: the widest a Build-page choice box sizes itself, in characters (b780 CI: see _compact_combos)
    COMBO_CHARS = 14

    def _fit_narrow_windows(self) -> None:
        """Nothing on this page sets its width from a long text: choice boxes size to a short label (the current
        choice elides; the drop-down list still shows every choice in full), and row captions ("...:") wrap.

        b780 CI (windows-latest): each box sized itself to its longest choice (the 64 MB memory label is about 100
        characters: 671 px with Linux fonts, about twice that with the Windows runner's), and the one-line caption
        "Speed separation on deep routes (experimental):" set its row's width too, which put a horizontal scroll on
        the Build tab at the 1040-px minimum window."""
        from mod_editor.gui.ux_text import fit_narrow_windows
        fit_narrow_windows(self, self.COMBO_CHARS)

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        """The height the page needs at its own width. The layout's answer is for its narrowest width, about five times
        as high, and the scroll area kept that: after the last option came a long empty stretch."""
        hint = super().minimumSizeHint()
        needed = self.heightForWidth(max(self.width(), hint.width()))
        return QSize(hint.width(), min(hint.height(), needed)) if needed > 0 else hint

    # ------------------------------------------------------- disk space
    def _storage_busy(self) -> str:
        if self._task is not None or self._reading or writes_in_progress(self.window()):   # an installation too
            return "Wait until the Studio has finished its current work."
        return (self.operation_guard() if self.operation_guard is not None else None) or ""

    def _storage_removal(self, running: bool) -> None:
        self.operation_state_changed.emit(running)
        self._refresh()

    def _open_disc_files(self) -> Path | None:
        """The kept game files of the disc that is open: the pages read their pictures from there."""
        opened = getattr(self._facade, "source_sha256", None)
        return default_cache_root() / opened if opened else None

    def _build_folders(self) -> tuple[Path, ...]:
        # the new disc's folder, and the game disc's, where the one button puts its disc unless told otherwise
        texts = (self.target_field.text().strip(), self.source_field.text().strip())
        return tuple(dict.fromkeys(Path(text).expanduser().parent for text in texts if text))

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        intro = WrappedLabel("Choose a starting point, change any option below, then make the disc. Your game file stays as it is.")
        intro.setObjectName("cardBody")
        intro.setWordWrap(True)
        root.addWidget(intro)
        about = Details("About building")
        about.add_text("The build includes the options selected here and every edit of the open project: models, art, text and "
                       "audio. " + XEMU_LINE)
        about.add_text("Equipment keeps the game's existing compressed allocation; larger equipment art is not available. "
                       "Review each import's chosen size and color-loss report.")
        about.add_text("Your disc: ~/2K5 Mod Studio Builds/NFL 2K5 Modded.xiso.iso, unless you choose another place. "
                       "To play again later: open xemu, then Machine > Load Disc. Launch shows the exact file and folder.")
        self.about_building = about
        root.addWidget(about)
        self.softdrink_project_check = WrappingCheckBox("Include SOFTDRINK league artwork")
        self.softdrink_project_check.setAccessibleDescription(
            "Puts the SOFTDRINK league artwork on the disc. Uncheck it to leave out all of its art.")
        self.softdrink_project_check.setToolTip(self.softdrink_project_check.accessibleDescription())
        self.softdrink_project_check.toggled.connect(self._refresh)
        self.softdrink_project_check.hide()
        self.softdrink_project_field = QLineEdit()
        self.softdrink_project_field.textChanged.connect(self._refresh)
        self.softdrink_project_field.setPlaceholderText("Extracted league project JSON; editable before rebuilding")
        self.softdrink_project_field.hide()
        self.softdrink_art_button = QPushButton("Choose SOFTDRINK league artwork…")
        self.softdrink_art_button.clicked.connect(self.choose_softdrink_art)
        self.softdrink_art_button.hide()
        self.own_art_label = WrappedLabel("")
        self.own_art_label.setWordWrap(True)
        self.own_art_label.hide()
        src = QHBoxLayout()
        self.source_caption = QLabel("Game disc (.iso)")
        src.addWidget(self.source_caption)
        self.source_field = QLineEdit()
        self.source_field.setPlaceholderText("Filled in when you open a disc (top right), or choose a disc / default.xbe here")
        self.source_field.setReadOnly(True)
        src.addWidget(self.source_field, 1)
        self.source_button = QPushButton("Choose…")
        self.source_button.clicked.connect(self._choose_source)
        src.addWidget(self.source_button)
        root.addLayout(src)
        self.source_status = WrappedLabel("Open your game disc (top right), or choose a disc / default.xbe here, to read what it already carries.")
        self.source_status.setObjectName("throwMuted")
        self.source_status.setWordWrap(True)
        root.addWidget(self.source_status)

        self.project_includes_box = QWidget()
        includes = QVBoxLayout(self.project_includes_box)
        includes.setContentsMargins(0, 0, 0, 0)
        includes.setSpacing(6)
        self.project_includes_heading = QLabel("Edits from your project")
        self.project_includes_heading.setObjectName("sectionTitle")
        includes.addWidget(self.project_includes_heading)
        self.project_includes_list = QPlainTextEdit()
        self.project_includes_list.setObjectName("buildProjectIncludes")
        self.project_includes_list.setReadOnly(True)
        self.project_includes_list.setMaximumHeight(200)
        self.project_includes_list.setPlaceholderText("No project edits. Selected Build options are listed below.")
        includes.addWidget(self.project_includes_list)
        self.project_includes_note = WrappedLabel(
            "Newest changes in this session first. Older project files do not record original edit times. "
            "The project edit index identifies the edit if a build refuses it.")
        self.project_includes_note.setObjectName("throwMuted")
        self.project_includes_note.setWordWrap(True)
        includes.addWidget(self.project_includes_note)
        root.addWidget(self.project_includes_box)
        self.project_includes_box.hide()
        self.project_includes_list.textChanged.connect(
            lambda: self.project_includes_box.setVisible(bool(self.project_includes_list.toPlainText().strip())))

        # One click to start from a known-good set, then customise below.
        # The checklist IS the product: make every toggle read at a glance (big indicator, accent when ticked).
        presets = QGroupBox("Starting point")
        pr = QVBoxLayout(presets)
        pr.setSpacing(10)
        # b779-ui3: the three preset captions used to sit side by side in one grid row. Their buttons do
        # not wrap, so the row set the page's minimum width (946 px at 100% and 1,322 px at 144 DPI, more
        # on Windows) and the Build tab gained a sideways scrollbar at 1280x720. One preset per row keeps
        # the same buttons, text and fonts; only the arrangement changes.
        self.preset_basic_button = QPushButton(tab_title(PRESET_BUTTONS["softdrink_basic"]))
        self.preset_advanced_button = QPushButton(tab_title(PRESET_BUTTONS["softdrink_advanced"]))
        self.preset_experimental_button = QPushButton(tab_title(PRESET_BUTTONS["softdrink_experimental"]))
        self.preset_captions: dict[str, QLabel] = {}
        choices = QGridLayout()         # the three buttons line up; their captions stand beside them
        choices.setHorizontalSpacing(16)
        choices.setVerticalSpacing(10)
        choices.setColumnStretch(1, 1)
        pr.addLayout(choices)
        self.softdrink_start_button = QPushButton(SOFTDRINK_START)
        self.softdrink_start_button.setObjectName("presetButton")
        self.softdrink_start_button.setToolTip(SOFTDRINK_START_CAPTION)
        self.softdrink_start_button.setAccessibleDescription(SOFTDRINK_START_CAPTION)
        self.softdrink_start_button.clicked.connect(lambda _c=False: self.softdrink_requested.emit())
        choices.addWidget(self.softdrink_start_button, 0, 0, Qt.AlignVCenter)
        start_caption = WrappedLabel(SOFTDRINK_START_CAPTION)
        start_caption.setWordWrap(True)
        choices.addWidget(start_caption, 0, 1, Qt.AlignVCenter)
        for index, (name, button) in enumerate((("softdrink_basic", self.preset_basic_button),
                                                ("softdrink_advanced", self.preset_advanced_button),
                                                ("softdrink_experimental", self.preset_experimental_button))):
            button.setObjectName("presetButton")
            button.setToolTip(PRESET_CAPTIONS[name])
            button.setAccessibleName(f"{PRESET_LABELS[name]} preset")
            button.setAccessibleDescription(PRESET_CAPTIONS[name])
            button.clicked.connect(lambda _c=False, key=name: self.apply_preset(key))
            caption = WrappedLabel(PRESET_SHORT[name])
            caption.setObjectName("throwMuted")
            caption.setWordWrap(True)
            self.preset_captions[name] = caption
            choices.addWidget(button, index + 1, 0, Qt.AlignVCenter)
            choices.addWidget(caption, index + 1, 1, Qt.AlignVCenter)
        self.softdrink_progress = QWidget()
        progress_row = QHBoxLayout(self.softdrink_progress)
        progress_row.setContentsMargins(0, 0, 0, 0)
        self.softdrink_progress_bar = QProgressBar()
        self.softdrink_progress_bar.setTextVisible(False)
        self.softdrink_progress_bar.setRange(0, 1000)
        self.softdrink_progress_bar.setFixedHeight(6)
        self.softdrink_progress_bar.setAccessibleName("Progress of the SOFTDRINK 2K28 files")
        progress_row.addWidget(self.softdrink_progress_bar, 1)
        self.softdrink_cancel_button = QPushButton("Cancel")
        self.softdrink_cancel_button.clicked.connect(lambda _c=False: self.softdrink_cancelled.emit())
        progress_row.addWidget(self.softdrink_cancel_button)
        self.softdrink_progress.hide()
        self.softdrink_status = WrappedLabel("")
        self.softdrink_status.setWordWrap(True)
        self.softdrink_status.hide()
        pr.addWidget(self.softdrink_progress)
        pr.addWidget(self.softdrink_status)
        artwork = QHBoxLayout()
        artwork.addWidget(self.softdrink_project_check, 1)
        artwork.addWidget(self.softdrink_art_button)
        pr.addLayout(artwork)
        pr.addWidget(self.own_art_label)
        self.preset_note = WrappedLabel(PRESET_NOTE)
        self.preset_note.setObjectName("throwMuted")
        self.preset_note.setWordWrap(True)
        pr.addWidget(self.preset_note)
        self.preset_scope_note = WrappedLabel(PRESET_SCOPE_NOTE)
        self.preset_scope_note.setObjectName("throwMuted")
        self.preset_scope_note.setWordWrap(True)
        self.preset_scope_note.setAccessibleName("What the presets do not include")
        pr.addWidget(self.preset_scope_note)
        self.preset_crib_note = WrappedLabel(PRESET_CRIB_NOTE)
        self.preset_crib_note.setObjectName("throwMuted")
        self.preset_crib_note.setWordWrap(True)
        self.preset_crib_note.setAccessibleName("The Crib in the presets")
        more = Details("About the starting points")
        more.add_text(SOFTDRINK_START_NOTE)
        more.add_text("\n\n".join(f"{PRESET_LABELS[name]}: {text}" for name, text in PRESET_CAPTIONS.items()))
        more.content.addWidget(self.preset_crib_note)
        more.content.addWidget(self.softdrink_project_field)
        pr.addWidget(more)
        root.addWidget(presets)

        # The disc, the copy and the button come BEFORE the long option list, so the one
        # thing the first-run path needs is never off-screen (BS-03 / BS-10).
        make = QGroupBox("Make my disc")
        mk = QVBoxLayout(make)
        # b780-m64b: which console memory the disc is made for (128 MB xemu, the default; 64 MB experimental)
        memory_row = QHBoxLayout()
        self.console_memory_caption = QLabel(console_memory.CAPTION)
        memory_row.addWidget(self.console_memory_caption)
        self.console_memory_combo = QComboBox()
        for value in console_memory.CHOICES:
            self.console_memory_combo.addItem(console_memory.LABELS[value], value)
        self.console_memory_combo.setCurrentIndex(self.console_memory_combo.findData(console_memory.DEFAULT))
        self.console_memory_combo.setAccessibleName("Console memory")
        self.console_memory_combo.setToolTip(console_memory.HELP_TEXT)
        self.console_memory_combo.setAccessibleDescription(console_memory.HELP_TEXT)
        self.console_memory_combo.currentIndexChanged.connect(self._console_target_changed)
        self.console_memory_caption.setBuddy(self.console_memory_combo)
        memory_row.addWidget(self.console_memory_combo, 1)
        mk.addLayout(memory_row)
        self.console_memory_note = WrappedLabel(console_memory.NOTE_128)
        self.console_memory_note.setObjectName("throwMuted")
        self.console_memory_note.setWordWrap(True)
        self.console_memory_note.setAccessibleName("About the console memory choice")
        self.console_memory_details = Details("About Full and LITE")
        self.console_memory_details.content.addWidget(self.console_memory_note)
        mk.addWidget(self.console_memory_details)
        self.memory_budget_label = WrappedLabel("")
        self.memory_budget_label.setWordWrap(True)
        self.memory_budget_label.setAccessibleName("64 MB memory budget")
        self.memory_budget_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.memory_budget_label.hide()
        mk.addWidget(self.memory_budget_label)
        memory_actions = QHBoxLayout()
        self.memory_recommended_button = QPushButton(console_memory.RECOMMENDED_BUTTON)
        self.memory_recommended_button.setToolTip(console_memory.RECOMMENDED_HELP)
        self.memory_recommended_button.setAccessibleDescription(console_memory.RECOMMENDED_HELP)
        self.memory_recommended_button.clicked.connect(self._recommended_64_pressed)
        self.memory_recommended_button.hide()
        memory_actions.addWidget(self.memory_recommended_button)
        memory_actions.addStretch(1)
        mk.addLayout(memory_actions)
        self.memory_action_label = WrappedLabel("")
        self.memory_action_label.setObjectName("throwMuted")
        self.memory_action_label.setWordWrap(True)
        self.memory_action_label.hide()
        mk.addWidget(self.memory_action_label)
        # b780-m64b: roster edits that grow the roster file are fitted to the original size at 64 MB; say what goes
        self.memory_roster_label = WrappedLabel("")
        self.memory_roster_label.setObjectName("throwMuted")
        self.memory_roster_label.setWordWrap(True)
        self.memory_roster_label.setAccessibleName("64 MB roster fit")
        self.memory_roster_label.hide()
        mk.addWidget(self.memory_roster_label)
        out = QHBoxLayout()
        self.target_caption = QLabel("Save disc copy as")
        out.addWidget(self.target_caption)
        self.target_field = QLineEdit()
        self.target_field.setPlaceholderText("Where the new disc goes (a new file; suggested beside your disc)")
        out.addWidget(self.target_field, 1)
        self.target_button = QPushButton("Choose…")
        self.target_button.clicked.connect(self._choose_target)
        out.addWidget(self.target_button)
        self.target_field.textEdited.connect(lambda _t: self._user_target())
        self.target_field.textChanged.connect(lambda _t: self._refresh())
        mk.addLayout(out)
        self.summary_label = WrappedLabel("Selected: nothing yet.")
        self.summary_label.setObjectName("throwMuted")
        self.summary_label.setWordWrap(True)
        mk.addWidget(self.summary_label)
        # hf812: one place for a roster, so the page says whose it is, always, not only in the option's own row below
        self.roster_in_use = WrappedLabel("")
        self.roster_in_use.setWordWrap(True)
        self.roster_in_use.setAccessibleName("The roster of this disc")
        mk.addWidget(self.roster_in_use)
        self.synced_note = WrappedLabel("")
        self.synced_note.setObjectName("throwMuted")
        self.synced_note.setWordWrap(True)
        self.synced_note.setAccessibleName("Cloud-synced folder warning")
        self.synced_note.hide()
        mk.addWidget(self.synced_note)
        # b779 rv1: Make my disc, Check my project and Cancel share one row; Copy Build summary and the
        # reason Make my disc is unavailable get a second row. One row of all five was 1,083 px under
        # Windows Python and made the 1280x720 Build tab scroll sideways.
        actions = QHBoxLayout()
        actions_more = QHBoxLayout()
        self.build_button = QPushButton("Make my disc")
        self.build_button.setObjectName("primaryButton")
        self.build_button.clicked.connect(self._build)
        actions.addWidget(self.build_button)
        self.check_button = QPushButton("Check my project")
        self.check_button.setToolTip("A whole check of your project and options before a long build: what Make my disc "
                                     "would refuse or change, every stadium and colour refit tried with your values, the "
                                     "new kits on your own kits, options no release build tried, and your project against "
                                     "every size limit. A few minutes for most projects; up to about half an hour with "
                                     "every stadium option on (the stadium refits are most of it). Save report keeps "
                                     "it all. Nothing is written to your project or disc.")
        self.check_button.setAccessibleDescription(self.check_button.toolTip())
        self.check_button.clicked.connect(self._check_project)
        actions.addWidget(self.check_button)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(lambda: self._task.cancelled.set() if self._task else None)
        actions.addWidget(self.cancel_button)
        actions.addStretch(1)
        self._last_build_summary = ""
        self._last_check_report = None  # b791 h4: the last Check my project report (Save report writes it)
        self._requested_build_summary = ""
        self._requested_build_labels = []
        self.copy_summary_button = QPushButton("Copy Build summary")
        self.copy_summary_button.setToolTip("Copy this build's source, selected changes, result and first error for a help request.")
        self.copy_summary_button.setEnabled(False)
        self.copy_summary_button.clicked.connect(self._copy_build_summary)
        actions_more.addWidget(self.copy_summary_button)
        self.blocker_label = WrappedLabel("")
        self.blocker_label.setObjectName("throwMuted")
        self.blocker_label.setWordWrap(True)
        self.blocker_label.setAccessibleName("Why Make my disc is unavailable")
        actions_more.addWidget(self.blocker_label, 1)
        # Own plays and a 2026 playbook for one club: the build cannot do both, and this one press makes it work.
        self.classic_button = QPushButton("")
        self.classic_button.setObjectName("primaryButton")
        self.classic_button.clicked.connect(self._use_classic)
        self.classic_button.hide()
        actions_more.addWidget(self.classic_button)
        self.softdrink_roster_button = QPushButton(USE_SOFTDRINK_ROSTER)       # the same for a roster that doesn't fit our faces
        self.softdrink_roster_button.setObjectName("primaryButton")
        self.softdrink_roster_button.setToolTip("Puts SOFTDRINK 2K28's own roster back into this build. Your file stays where it is.")
        self.softdrink_roster_button.clicked.connect(self.use_softdrink_roster)
        self.softdrink_roster_button.hide()
        actions_more.addWidget(self.softdrink_roster_button)
        mk.addLayout(actions)
        mk.addLayout(actions_more)
        prog = QHBoxLayout()
        self.progress_label = WrappedLabel("")
        self.progress_label.setObjectName("throwMuted")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.hide()
        prog.addWidget(self.progress_label, 1)
        prog.addWidget(self.progress_bar)
        mk.addLayout(prog)
        self.status_label = WrappedLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        mk.addWidget(self.status_label)
        root.addWidget(make)

        # ---------------------------------------------------------------- the option list
        # Every BuildPlan field is on this page (E4).  Each row is a real QCheckBox (its text is
        # the accessible name, label-click toggles it, Space toggles it) with a one-line helper
        # under it and a small qualifier badge: Full disc required / Already installed / Not yet
        # tested in-game / New franchises only / Not available in this release.  The long
        # technical story sits under Details so the labels never push the page wide.
        self._helpers: dict[str, QLabel] = {}
        self._detail_labels: dict[str, QLabel] = {}
        self._held_notes: dict[str, str] = {}
        self._helper_bases: dict[str, str] = {}   # b81 relrev M3: a helper's own text under a one-line note
        self._badges: dict[str, QLabel] = {}
        self._static_badges: dict[str, str] = {}
        self._needs_image: set[str] = set()
        options = QGroupBox("Choose changes")
        ol = QVBoxLayout(options)
        ol.setSpacing(10)
        self.options_hint = WrappedLabel("A preset ticks a known-good set; untick anything here, or tick more. "
                                   "Badges say when a change needs the full disc, is already on the disc, or nobody has seen it in the game yet.")
        self.options_hint.setObjectName("throwMuted")
        self.options_hint.setWordWrap(True)
        ol.addWidget(self.options_hint)

        # ---- Gameplay
        gameplay = QGroupBox("Gameplay")
        g = QVBoxLayout(gameplay)
        self.throw_check = self._option(g, "throw", "Change throw distance",
                                        "How far the strongest arm can throw; the original maximum at 99 Pass Arm Strength is 55 yards.")
        throw_row = QHBoxLayout()
        throw_row.addSpacing(30)
        throw_row.addWidget(WrappedLabel("Longest throw at 99 Pass Arm Strength"))
        self.ceiling_spin = QSpinBox()
        self.ceiling_spin.setRange(int(tt.MIN_MAX_DEEP_YARDS), int(tt.MAX_MAX_DEEP_YARDS))
        self.ceiling_spin.setValue(80)
        self.ceiling_spin.setSuffix(" yd")
        self.ceiling_spin.setAccessibleName("Longest throw at 99 Pass Arm Strength, in yards")
        throw_row.addWidget(self.ceiling_spin)
        throw_row.addStretch(1)
        g.addLayout(throw_row)
        flight_row = QHBoxLayout()
        flight_row.addSpacing(30)
        self.realistic_check = WrappingCheckBox("Realistic deep-ball flight")
        self.realistic_check.setChecked(True)
        self.realistic_check.setToolTip("The speed table elite NFL arms actually produce: 3.2-3.9 s hang for 60-80 air yards. "
                                        "Overrides the manual arc below.")
        flight_row.addWidget(self.realistic_check)
        self.arc_by_distance_check = WrappingCheckBox("Realistic arc by distance, with deep-ball touch")
        self.arc_by_distance_check.setToolTip("Throws up to 40 yards keep the original speeds. Extra touch at 45-60 yards; "
                                              "60-80 yards hang about 3.2-3.8 seconds, with modeled apex below 20 yards. "
                                              "Discs and SOFTDRINK patches made before beta 76.2 with this option keep "
                                              "punt-height deep balls until rebuilt or reinstalled from an updated patch.")
        flight_row.addWidget(self.arc_by_distance_check)
        flight_row.addStretch(1)
        g.addLayout(flight_row)
        self.throw_details = Details("Throw options")
        arc_row = QHBoxLayout()
        arc_row.addWidget(QLabel("Manual deep-ball arc (%)"))
        self.arc_spin = QSpinBox()
        self.arc_spin.setRange(0, 100)
        self.arc_spin.setValue(0)
        self.arc_spin.setSuffix(" %")
        self.arc_spin.setAccessibleName("Manual deep-ball arc, per cent")
        self.arc_spin.setToolTip("Used only when Realistic deep-ball flight is off: higher values slow the ball past the last "
                                 "25 yards of the ceiling so it hangs longer and climbs higher (the same control as Throw Distance & Arc).")
        arc_row.addWidget(self.arc_spin)
        arc_row.addStretch(1)
        self.throw_details.content.addLayout(arc_row)
        self.throw_details.add_text("Realistic flight overrides the manual arc. The ceiling re-spaces the game's own curve: at 80, "
                                    "a 70 arm throws 41, an 85 arm 52, a 95 arm 66 (original 40 / 45 / 50 / 55).")
        g.addWidget(self.throw_details)
        self.catch_check = self._option(g, "catch_slider", "Fix Catching & Interception sliders",
                                        "Catching controls drops; Interception controls picks.",
                                        details="The catch odds are multiplied by 1.25 x (Human Catching + CPU Catching), the same for both teams (the menu goes to 200), "
                                                "and a defender's roll is divided by twice the Interception slider (0 = no picks, 50 = original, 100 = double).")
        self.accel_check = self._option(g, "accel_ramp", "Legacy acceleration ramp",
            "Adds a rating-based speed envelope to controller-driven players.",
            details="Native movement already accelerates. This legacy profile does not apply equally to CPU players.")
        self.momentum_check = self._option(g, "momentum", "Player momentum (experimental)",
            "Players take wider turns at speed and need more room to stop. Experimental / Unwitnessed.",
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.momentum_level = QComboBox()
        for label, value in (("Off (0)", 0), ("Light (25)", 25), ("Medium (50)", 50), ("Heavy (100)", 100)):
            self.momentum_level.addItem(label, value)
        self._momentum_last_positive = 50
        self.momentum_level.setCurrentIndex(0)
        self.momentum_level.setAccessibleName("Player momentum level")
        g.addWidget(self.momentum_level)
        self.momentum_level.currentIndexChanged.connect(self._momentum_level_changed)
        self.momentum_contact_check = self._option(g, "momentum_contact", "Running start in contact (experimental)",
            "Experimental / Unwitnessed. Requires player momentum.",
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.momentum_contact_note = WrappedLabel("A sustained running start can give the ball carrier a small extra boost through contact.")
        self.momentum_contact_note.setWordWrap(True)
        self.momentum_contact_note.hide()
        self.momentum_check.toggled.connect(self._momentum_toggled)
        g.addWidget(self.momentum_contact_note)
        self.defensive_try_check = self._option(g, "defensive_try", "Defensive two-point returns (experimental)",
            tt.defensive_try_patch.UI_TEXT, badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.zone_drop_cap_check = self._option(g, "zone_drop_cap", 'Initial deep-zone corner drop (experimental)',
            r62_ui.ZONE_HELP,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.coverage_slider_check = self._option(g, "coverage_slider", "Coverage slider response (experimental)",
            tt.coverage_slider_patch.HELP_TEXT, needs_image=True)
        self.scramble_tuning_check = self._option(g, "scramble_tuning", "Slow-QB acceleration (experimental)",
            tt.scramble_tuning_patch.HELP_TEXT, needs_image=True)
        self.flatter_deep_ball_check = self._option(g, "flatter_deep_ball", "Flatter deep flight (experimental)",
            tt.flatter_flight_patch.HELP_TEXT)
        self.chop_block_toggle_check = self._option(g, "chop_block_toggle", "Repair Chop Block toggle (experimental)",
            tt.penalties_patch.CHOP_BLOCK_HELP)
        self.flatter_deep_ball_check.toggled.connect(self._flatter_flight_toggled)
        self.realistic_check.toggled.connect(lambda on: self.flatter_deep_ball_check.setChecked(False) if on else None)
        self.arc_by_distance_check.toggled.connect(lambda on: self.flatter_deep_ball_check.setChecked(False) if on else None)
        self.arc_spin.valueChanged.connect(lambda value: self.flatter_deep_ball_check.setChecked(False) if value else None)
        self.all_stadiums_check = self._option(g, "all_stadiums",
            "All 82 Create a Team stadiums (experimental)", tt.roster_storage_patch.UI_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.music_shuffle_check = self._option(g, "music_shuffle", "Shuffle songs in menus, Crib and games",
            SHUFFLE_HELP, badge=SHUFFLE_BADGE, needs_image=True)
        self.abilities_check = self._option(g, "abilities", "Player abilities rules v2 (experimental)",
            tt.abilities_patch.HELP_TEXT, badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.abilities_week = QComboBox()
        self.abilities_week.addItem("No abilities-off week", None)
        for week in range(1, 19):
            self.abilities_week.addItem(f"Week {week}", week - 1)
        self.abilities_week.setCurrentIndex(0)
        self.abilities_week.setEnabled(False)
        self.abilities_week.setAccessibleName("Week with abilities off")
        self.abilities_week.setToolTip("Use an existing regular-season week. Player ability flags stay saved and return the following week.")
        g.addWidget(self.abilities_week)
        self.abilities_lock_checks = {}
        for key, caption in (("abilities_lock_right_stick", "Lock right-stick moves behind the ability"),
                             ("abilities_lock_special_moves", "Lock special moves behind their abilities"),
                             ("abilities_lock_speedster", "Lock Speedster speed")):
            box = WrappingCheckBox(caption)
            box.setChecked(tt.abilities_patch.DEFAULT_LOCKS[key.removeprefix("abilities_")])
            box.setEnabled(False)
            box.setToolTip("Rules v2 setting of the Player abilities option. Both move locks off restores the original "
                           "charge meter; either one on keeps the restricted charge policy. A rebuilt disc is required.")
            box.toggled.connect(lambda _on: self._abilities_locks_changed())
            g.addWidget(box)
            self.abilities_lock_checks[key] = box
        # b77-g2: who may use which moves. The rules read the roster star tag (the star under the player) and the
        # ability tier; CPU players follow the same rules. Speedster and the tier bonuses are not touched.
        self.abilities_star_checks = {}
        for key, caption, tip in (
                ("abilities_right_stick_stars_only", "Right-stick moves: stars only",
                 "Only starred players can use the right-stick moves: the stick flicks (stutter-step, stop short, "
                 "juke left and right) and the stick-click hurdle. Which of those a star has depends on the access "
                 "level chosen below for the star's ability tier. This is on purpose, not a fault: a player without a star "
                 "makes his moves with the buttons, which everyone keeps. Needs the Player "
                 "abilities option and a rebuilt disc."),
                ("abilities_charge_stars_only", "Charge-ups: stars only",
                 "Only starred players get a charge-up (hold the sprint button to fill the control circle): the "
                 "longer burst and the charged moves, and only if their access level includes charge-ups. A player "
                 "you control without it still sees the circle fill while you hold the button, to three quarters, "
                 "with no charge at the end; computer players without it do not charge. Cannot be combined with "
                 "the two move locks above. Needs the Player abilities option and a rebuilt disc."),
                ("abilities_button_moves_stars_only", "Button moves: stars only",
                 "Only starred players can spin, truck, stiff-arm or use the button jukes. Off in every preset: "
                 "button moves stay open to everyone by default. Needs the Player abilities option and a rebuilt disc.")):
            box = WrappingCheckBox(caption)
            box.setChecked(tt.abilities_patch.DEFAULT_STARS[key.removeprefix("abilities_")])
            box.setEnabled(False)
            box.setToolTip(tip)
            box.toggled.connect(lambda _on: self._refresh())
            g.addWidget(box)
            self.abilities_star_checks[key] = box
        self.abilities_access_combos = []
        for index, caption in enumerate(tt.abilities_patch.STAR_CLASSES):
            combo = QComboBox()
            for name, label in tt.abilities_patch.ACCESS_LABELS.items():
                combo.addItem(label, name)
            combo.setCurrentIndex(combo.findData(tt.abilities_patch.DEFAULT_STAR_ACCESS[index]))
            combo.setEnabled(False)
            combo.setAccessibleName("Star access: " + caption)
            combo.setToolTip(f"What a starred player in this class can do with the right stick and the charge-up. "
                             f"Class: {caption}. A player's class comes from the star tag and the ability tier set on "
                             "the Rosters Abilities page, so each star can be given a different level there.")
            combo.currentIndexChanged.connect(lambda _i: self._refresh())
            row = QHBoxLayout()
            row.addWidget(QLabel(caption + ":"))
            row.addWidget(combo, 1)
            g.addLayout(row)
            self.abilities_access_combos.append(combo)
        self._abilities_lock_sync = False
        self.abilities_check.toggled.connect(self._abilities_toggled)
        self.abilities_week.currentIndexChanged.connect(lambda _index: self._refresh())
        self.qb_spy_check = self._option(g, "qb_spy", "QB spy for zone, man and rush (experimental)",
            tt.qb_spy_patch.HELP_TEXT, badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        for key, caption, help_text in BUILD_OPTIONS:
            setattr(self, key + "_check", self._option(g, key, caption, help_text,
                    badge="EXPERIMENTAL / UNWITNESSED", needs_image=True))
            if key == "sim_realism":
                self._add_sim_qb_injuries(g)
        for parent in (self.sim_realism_check, self.k128_memory_check):
            parent.clicked.connect(self._sim_qb_injury_dependency_changed)
        self.speed_threshold_spin = speed_threshold_ui.add_control(g, self._refresh)  # b780-cv5
        self.cpu_money_downs_level = QComboBox()
        for caption, value in r62_ui.LEVELS["cpu_money_downs"]:
            self.cpu_money_downs_level.addItem(caption, value)
        self.cpu_money_downs_level.setAccessibleName("CPU fourth downs, two-point tries and overtime level")
        self.cpu_money_downs_level.setToolTip("Original game keeps the CPU choices of 2004. Modern adds measured fourth-down attempts and "
                                              "first-down targets. Aggressive goes further. Modern 2 adds a fourth-down table from "
                                              "published analytics that reads score and clock, the modern overtime rules, a modern "
                                              "two-point chart and more varied defensive coverage.")
        g.addWidget(self.cpu_money_downs_level)
        self.cpu_money_downs_level.currentIndexChanged.connect(self._money_downs_changed)
        self.cpu_money_downs_check.toggled.connect(self._money_downs_toggled)
        self.accelerated_clock_minimum = QComboBox()
        for seconds in tt.accelerated_clock_patch.MINIMUM_SECONDS:
            self.accelerated_clock_minimum.addItem(f"{seconds} s", seconds)
        self.accelerated_clock_minimum.setCurrentIndex(self.accelerated_clock_minimum.findData(20))
        self.accelerated_clock_minimum.setAccessibleName("Minimum Play Clock Time")
        self.accelerated_clock_minimum.setToolTip("The play clock counts down quickly to this value after the play call, and a running "
                                                  "game clock loses the same time. When the computer takes the snap it stops at 15 or "
                                                  "higher, because it needs that time. Players can change it in the game under Options, "
                                                  "Game Options.")
        g.addWidget(QLabel("Minimum Play Clock Time"))
        g.addWidget(self.accelerated_clock_minimum)
        self.accelerated_clock_minimum.currentIndexChanged.connect(lambda _index: self._refresh())
        self.decided_clock_margin = QComboBox()
        self.decided_clock_seconds = QComboBox()
        for value in tt.decided_clock_patch.MARGINS:
            self.decided_clock_margin.addItem(f"{value} points", value)
        for value in tt.decided_clock_patch.SECONDS:
            self.decided_clock_seconds.addItem(f"{value} seconds", value)
        for widget, title, default in (
            (self.decided_clock_margin, "Leading possession: minimum lead", 17),
            (self.decided_clock_seconds, "Remaining game time: at most", 60),
        ):
            g.addWidget(QLabel(title))
            g.addWidget(widget)
            widget.setAccessibleName(title)
            widget.setToolTip(option_texts.helper_of("decided_clock", tt.decided_clock_patch.HELP_TEXT))
            widget.setCurrentIndex(widget.findData(default))
            widget.currentIndexChanged.connect(lambda _index: self._refresh())
        self.cpu_scrambles_level = QComboBox()
        self.cpu_scrambles_level.addItem("Original game", "retail")
        self.cpu_scrambles_level.addItem("Modern", "modern")
        self.cpu_scrambles_level.setAccessibleName(option_texts.CPU_SCRAMBLES_LABEL)
        self.cpu_scrambles_level.setToolTip(option_texts.CPU_SCRAMBLES_HELP)
        g.addWidget(WrappedLabel(option_texts.CPU_SCRAMBLES_LABEL + ". " + option_texts.NOT_SEEN + "."))
        g.addWidget(self.cpu_scrambles_level)
        self.cpu_scrambles_level.currentIndexChanged.connect(lambda _index: self._refresh())
        self.momentum_collision_level = QComboBox()
        for caption, value in (("Off (0)", 0), ("Light (25)", 25), ("Medium (50)", 50), ("Heavy (100)", 100)):
            self.momentum_collision_level.addItem(caption, value)
        self.momentum_collision_level.setAccessibleName("Weight and speed in contact level")
        self._collision_last_positive = 50
        g.addWidget(self.momentum_collision_level)
        self.momentum_collision_level.currentIndexChanged.connect(self._collision_changed)
        self.momentum_collisions_check.toggled.connect(self._momentum_toggled)
        self.guardian_everyone_practice_check = self._option(g, "guardian_everyone_practice",
            "Caps for everyone in practice", "Practice caps do not change saved player selections.")
        self.guardian_everyone_practice_check.setChecked(True)
        self.guardian_everyone_practice_check.toggled.connect(self._refresh)
        career_row = QHBoxLayout()
        self.my_career_setup_field = QLineEdit()
        self.my_career_setup_field.setPlaceholderText("Optional: legacy MyCareer.json (leave empty to create MyPlayer in the game)")
        self.my_career_setup_field.textChanged.connect(self._refresh)
        career_row.addWidget(self.my_career_setup_field, 1)
        self.my_career_setup_button = QPushButton("Choose MyCareer setup...")
        self.my_career_setup_button.clicked.connect(self._choose_my_career_setup)
        career_row.addWidget(self.my_career_setup_button)
        g.addLayout(career_row)

        self.kick_rules_check = self._option(g, "kick_rules", "Modern kick spots & kicking power",
                                             "Kickoff: 35 · touchback: 35 · PAT snap: 15.",
                                             details="These describe the shipped patch, not a newly verified NFL ruleset. Two-point tries stay at the 2; "
                                                     "the kick meter and kicker curves are re-spaced so a 99 leg reaches 65-69 yards; onside and safety "
                                                     "kicks are untouched. In games you play, the CPU reads its kicker's real range for fourth-down decisions (up to about 60 yards) "
                                                     "and tries long field goals instead of punting from 50 to 61 yards. "
                                                     "CPU kickers aim with two thirds of their original error (your own kicks are unchanged). "
                                                     "With Simulated season realism, simulated games use the same kickoff spot, touchback and extra point spot.")
        self.kick_power_check = self._option(g, "kick_power", "More kicking power; keep 2004 kick spots",
                                             "The Basic preset's kicking fix: ~70-yard legs for elite kickers, original kick spots. "
                                             "CPU kickers also try long field goals up to their range and aim with two thirds of their original error.")
        self.kickoff_alignment_check = self._option(g, "kickoff_alignment", "Dynamic kickoff alignment",
                                                    "Coverage on the receiving 40, return setup zone 35-30, two returners deep.",
                                                    badge=NOT_TESTED, needs_image=True)
        self.dynamic_kickoff_check = self._option(g, "dynamic_kickoff", "Dynamic kickoff: ready stance and close blocks",
                                                  "Nobody moves until the ball comes down; landing zone; the CPU kicks to it and takes touchbacks. "
                                                  "Held players keep an idle pose facing the kick, a ball fielded inside the landing zone is never "
                                                  "a touchback, and the return blockers take close assignments. Switches on the modern kick spots "
                                                  "and the alignment.",
                                                  badge=NOT_TESTED, needs_image=True,
                                                  details="First contact in the landing zone then downed in the end zone puts the ball on the 20, a kick "
                                                          "straight into the end zone is a touchback to the 35, short or out is the 40; the CPU kicker aims "
                                                          "for the landing zone 72 % of the time and the CPU returner takes the touchback 65 % of the time (the 2025 NFL's rates). "
                                                          "Your own kicks and returns stay in your hands; onside and safety kicks are untouched.")
        self.xbe_space_check = self._option(
            g, "xbe_space", "Extra patch space (experimental)",
            "Adds room for experimental features. Needs a disc boot check before regular use.",
            badge=NOT_TESTED, needs_image=True)
        self.kickoff_relocated_check = self._option(
            g, "kickoff_relocated", "Kickoff in extra space (experimental)",
            "Moves dynamic kickoff with the same settings. Check lineup, hold until contact and returns.",
            badge=NOT_TESTED, needs_image=True)
        self.screen_timing_check = self._option(
            g, "screen_timing", "Screen pass timing (experimental)",
            "UNWITNESSED. A: longer holds; B: shorter QB drops; C: explicit pass delay; D: all three.",
            badge=NOT_TESTED, needs_image=True)
        self.screen_timing_combo = QComboBox()
        self.screen_timing_combo.setAccessibleName("Screen timing experiment")
        self.screen_timing_combo.addItems(("A", "B", "C", "D"))
        self.screen_timing_combo.setCurrentText("D")
        self.screen_timing_combo.currentTextChanged.connect(self._screen_level_changed)
        g.addWidget(self.screen_timing_combo)
        self.overtime_check = self._option(g, "overtime", "Modern overtime rules",
                                           "Both teams get a possession; regular-season ties remain.",
                                           details="Each team is guaranteed a possession unless the kicking team scores a safety; after both have "
                                                   "possessed the leader wins or the next score wins; regular-season overtime is one 10-minute period "
                                                   "(scaled with the quarter length) and can tie; the postseason keeps playing.")
        self.penalties_check = self._option(g, "penalties", "Adjusted penalty rates (experimental)",
                                            "Estimated rates; includes the Chop Block toggle fix.", badge=NOT_TESTED,
                                            details="Seven hidden curve tables are re-knotted so the default 50 lands near NFL 2024 per-game rates (0 still "
                                                    "means none, 100 keeps the original extreme), the incidental face mask becomes 15 yards, and the Chop Block "
                                                    "On/Off toggle really works (switch it On in Penalty Settings). Rates are ESTIMATED pending a playtest.")
        self.kick_laces_check = self._option(g, "kick_laces", "Laces face the posts on kicks",
                                             "On field goals and PATs the held ball is turned so the laces face the posts.", badge=NOT_TESTED)
        self.punter_holder_check = self._option(
            g, "punter_holder", "Use the punter as the default holder",
            "Sets P1 in the disc roster for clubs with an empty or inherited holder. The player you choose in "
            "Special Teams holds the ball on field goals and extra points. The build summary lists preserved choices.")
        self.uniform_choice_check = self._option(
            g, "uniform_choice", r62_ui.uniform_choice_caption(""),
            r62_ui.UNIFORM_CHOICE_HELP, badge=NOT_TESTED)
        mode_row = QHBoxLayout()
        mode_row.addSpacing(30)
        mode_row.addWidget(QLabel("Jersey mode"))
        self.uniform_choice_mode = QComboBox()
        self.uniform_choice_mode.setAccessibleName("Jersey choice mode")
        # b779-ui3: the old item text was a 70-character sentence, so the closed combo alone needed
        # 475 px (684 px at 144 DPI). Keep the short name visible and the full wording in each item's
        # tooltip, where it is still reachable but does not set the page width.
        self.uniform_choice_mode.addItem("Choose either colour", "choice")
        self.uniform_choice_mode.setItemData(
            0, "On Controller Assign and exhibition Team Select the player chooses either team colour.",
            Qt.ToolTipRole)
        self.uniform_choice_mode.addItem("Fixed home dark, away white", "rule")
        self.uniform_choice_mode.setItemData(
            1, "Fixed home dark and away white; no colour choice.", Qt.ToolTipRole)
        self.uniform_choice_mode.setToolTip(option_texts.helper_of("uniform_choice", r62_ui.UNIFORM_CHOICE_HELP))
        self.uniform_choice_mode.currentIndexChanged.connect(lambda _i: self._refresh())
        mode_row.addWidget(self.uniform_choice_mode)
        mode_row.addStretch(1)
        g.addLayout(mode_row)
        # beta 66 (maumau78 / xevan): one shared reflection weight for every helmet, Glossy (retail) or Matte
        self.helmet_finish_check = self._option(g, "helmet_finish", "Matte helmet finish (advanced)",
                                                "Both helmet LODs: the native reflection weight is zeroed. Untick to keep Glossy (retail); "
                                                "choosing Glossy on a Matte disc restores the retail bytes. Appearance is unwitnessed.", badge=NOT_TESTED)
        finish_row = QHBoxLayout()
        finish_row.addSpacing(30)
        finish_row.addWidget(QLabel("Helmet finish"))
        self.helmet_finish_combo = QComboBox()
        self.helmet_finish_combo.setAccessibleName("Helmet finish")
        self.helmet_finish_combo.addItem("Glossy (retail)", "glossy")
        self.helmet_finish_combo.addItem("Matte", "matte")
        self.helmet_finish_combo.currentIndexChanged.connect(lambda i: self.helmet_finish_check.setChecked(i == 1))
        self.helmet_finish_check.toggled.connect(lambda on: self.helmet_finish_combo.setCurrentIndex(1 if on else 0))
        finish_row.addWidget(self.helmet_finish_combo)
        finish_row.addStretch(1)
        g.addLayout(finish_row)
        # b778-sl1 (10/22): the black undershirt sleeves take each uniform's own team colour.
        self.team_sleeves_check = self._option(
            g, "team_sleeves", "Team-coloured long sleeves",
            "Black undershirt sleeves use each uniform's own team colour; white sleeves stay white. "
            "Needs a disc image; cannot be combined with the Hi-res jerseys family.",
            badge=NOT_TESTED, needs_image=True)
        ol.addWidget(gameplay)

        # ---- Franchise
        franchise = QGroupBox("Franchise")
        f = QVBoxLayout(franchise)
        self.draft_check = self._option(f, "draft_ai", "Smarter Franchise drafts & free agency",
                                        "Changes CPU decisions; Fantasy Draft is separate.",
                                        details="The pick is the prospect with the best edge over his own position's class average, times real "
                                                "positional value, plus the team's need order and a little noise; CPU free-agent targets are scored the same way. "
                                                "Kickers and punters go from round 5 on (at most one rare standout earlier in a draft). Every draft class "
                                                "gets a real position mix (21 QBs, 9 kickers and 9 punters in a 380-player class) instead of the positions of the "
                                                "players who left, and draft classes no longer use up the records Create Player needs.")
        self.returner_check = self._option(f, "returner_fix", "Fix CPU kick & punt returners",
                                           "Changes automatic depth-chart selection.",
                                           details="The original stores a punt-return score as the roster slot, so the punt returner is whoever sits in "
                                                   "slot 0 (often a QB). Returners are now tracked by player, starters stay off the units unless nobody "
                                                   "else is eligible, and only WR, CB, S, RB and FB can return.")
        self.progression_check = self._option(f, "progression", "Change player growth & decline",
                                              "NFL career arcs by position: backs fade early, quarterbacks last; young QBs rise or fall on their play.",
                                              details="Growth over the first five years by rating family, with each position's archetype mix widened, then "
                                                      "each position ages on its own NFL curve (running backs from about 25, corners and "
                                                      "receivers from 27, linemen later, quarterbacks, kickers and punters into their late "
                                                      "30s); a back with 1,200+ scrimmage yards ages a year slower. Quarterbacks in their "
                                                      "first three seasons move up or down on their passing efficiency; a veteran QB never "
                                                      "loses ratings for a down year. Retirement ages follow NFL career lengths. Draft-day "
                                                      "ratings are unchanged.")
        self.stock_age_combo = QComboBox()
        self.stock_age_combo.addItem("2026 stock ages: preserve playing ages", "preserve_age")
        self.stock_age_combo.addItem("2026 stock ages: keep historical birthdays", "keep_birthdates")
        self.stock_age_combo.setToolTip("Applies to original roster players when the 2026 season and player growth are both selected.")
        self.stock_age_combo.setAccessibleName("Stock player ages for 2026 progression")
        f.addWidget(self.stock_age_combo)
        self.franchise_economy_check = self._option(
            f, "franchise_economy", tt.franchise_economy_patch.BUILD_CAPTION,
            "New franchises with the matching contract roster. Money displays in real dollars; contracts are fitted.",
            details="Changes the cap, generated contracts and trade values. Use the separately imported 2026 "
                    "contract roster. Imported cap schedules are approximations, and original APY and guarantees "
                    "are not reproduced exactly. Keep this off for existing saves.")
        self.team_column_check = self._option(f, "team_column", "Show each season's team on the Player Card",
                                              "Adds a TEAM column next to Yr. On the original 2004 rosters it also fills every past season with the real team, in franchises started from this disc.",
                                              details="This one option does both jobs on the original rosters: it adds the TEAM column and writes the real "
                                                      "team of every past season the roster already has stats for (built-in nflverse data, CC-BY-4.0). "
                                                      "Seasons that data does not cover show the player's own 2004 team, and the few 2004 free agents "
                                                      "with no team still read \"--\". The season in progress shows the team the player is on now; a "
                                                      "finished season shows the team of his last game. The 2026 SOFTDRINK roster brings its own team history. "
                                                      "Past seasons only appear in a franchise started from this disc. The folded \"pre\" row and the "
                                                      "Total row read \"--\". Franchise saves stay loadable either way.")
        self.team_history_check = self._option(f, "team_history", "Use my own team history file instead",
                                               "Optional. Replaces the built-in past teams; needs the TEAM column above.",
                                               badge="New franchises only", needs_image=True,
                                               details="You do not need this for the original rosters: the TEAM column above already writes the built-in "
                                                       "past teams. Tick this only to use your own CSV (choose it under Custom data); a row in your file "
                                                       "wins over the built-in data and over the player's own 2004 team.")
        self.career_stats_check = self._option(f, "career_stats", "Career stats from CSV",
                                               "Real per-season counters for the roster's past seasons, from a CSV you supply.",
                                               badge="New franchises only", needs_image=True,
                                               details="Columns and identity pins are in docs/mod_editor/career_stats.md; export the roster's own counters "
                                                       "first with tools/nfl2k5_career_stats.py. A season the CSV does not name is left as the roster has it. "
                                                       "CSV only (.xlsx is not read).")
        self.career_row = QWidget()
        career_row = QHBoxLayout(self.career_row)
        career_row.setContentsMargins(30, 0, 0, 0)
        career_row.addWidget(QLabel("Career stats CSV"))
        self.career_stats_field = QLineEdit()
        self.career_stats_field.setPlaceholderText("Choose a CSV file")
        career_row.addWidget(self.career_stats_field, 1)
        self.career_stats_button = QPushButton("Choose…")
        self.career_stats_button.clicked.connect(self._choose_career_stats)
        career_row.addWidget(self.career_stats_button)
        self.career_row.hide()
        f.addWidget(self.career_row)
        # b77-f5: the real award history the Player Card honors page shows (built-in sourced data, or an edited file)
        self.honors_history_check = self._option(f, "honors_history", "Award history on the Player Card honors page",
                                                 "Real MVPs, Super Bowls, Pro Bowls, All-Pros and more for the 2026 roster.",
                                                 badge="New franchises only", needs_image=True,
                                                 details="Writes each honor into the player's career history (the built-in data cites "
                                                         "Wikipedia and nflverse for every honor). Pair with the Player Card honors "
                                                         "page. A JSON or CSV under Custom data replaces the built-in data (export one "
                                                         "with tools/nfl2k5_honors.py).")
        self.prospect_names_check = self._option(f, "prospect_names", "Modern draft-prospect names",
                                                 "New franchises only; some new surnames are announced by number.",
                                                 badge="New franchises only", needs_image=True,
                                                 details="The 485 first names and 485 surnames the game draws for rookies and free agents become the most "
                                                         "common names of 2015-2025 NFL players; the 433 surnames the announcer has recorded keep their "
                                                         "call-out. A CSV under Custom data replaces the built-in list (columns first,last; 485 rows).")
        self.season_check = self._option(f, "season_2026", "2026 Franchise season",
                                         "2026 schedule, 17 games, 14-team playoffs; this does not update the player roster.",
                                         needs_image=True,
                                         details="Real 2026 schedule with the 3-game preseason, 17 games over 18 weeks with one bye, 2026 dates and rookie "
                                                 "birth years. In-season trades stay open through the NFL Week 9 trade deadline.")
        self.team_names_2026_check = self._option(f, "team_names_2026", "2026 team names and colours (experimental)",
            "Use the 2026 team names on every screen of new disc rosters: Los Angeles Chargers (LAC), "
            "Las Vegas Raiders (LV), Los Angeles Rams (LAR), Arizona Cardinals (ARI) and Washington "
            "Commanders, and every team's 2026 colours in the menus. The game's team lookups (schedules, "
            "Thanksgiving hosts, saved playbooks, NFL Moments) are patched to keep finding every "
            "team; playbook files and team art keep their names. Existing saves keep their names. "
            "EXPERIMENTAL / UNWITNESSED.",
            needs_image=True, details=self._team_names_details())
        self.keep_washington_redskins_check = self._option(
            f, "keep_washington_redskins", "Keep Washington Redskins", "Washington keeps the Redskins name and logo. With the 2026 season on a 128 MB build they still get new uniforms and new field art.",
            needs_image=True, details="The 2026 conversion normally renames Washington to the Commanders and repaints their menu "
                                    "colors, artwork, stadium and commentary. With this on, Washington stays the Redskins and every "
                                    "other club still takes its 2026 conversion. In a 128 MB build with the 2026 season, Washington "
                                    "wears today's uniforms with the old helmet logo, and the end zones, midfield, stadium boards, "
                                    "fans and head coach show the club's old name and logo. The menus use today's burgundy and gold, "
                                    "with the retail disc's own logos. "
                                    "A 64 MB build, or one without the 2026 season, leaves Washington exactly as the retail disc has "
                                    "it, 2004 uniforms and field included. "
                                    "With this off and the 2026 season on, the Commanders offer today's uniforms and the one of 1993-1994, all with their "
                                    "own logo; the older uniforms stay with the classic Redskins teams. A complete build with it was played in the game: three games, menus, MyNFL and SportsCenter.")
        self.keep_washington_redskins_check.toggled.connect(self._refresh_team_names_details)
        self.season_cap_check = self._option(
            f, "season_cap", "128-season franchise (experimental)",
            tt.calendar_engine_patch.UI_TEXT, badge=NOT_TESTED, needs_image=True)
        self.practice_squad_screen_check = self._option(
            f, "practice_squad_screen", "Remove incomplete Practice Squad screen",
            tt.practice_squad_screen_patch.HELP_TEXT, badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.position_row_check = self._option(f, "position_row", "Change position in Edit Player",
                                               "In-game: use Depth Chart → Auto afterward.", badge=NOT_TESTED,
                                               details="The Position row (the game's own picker, 17 positions, ratings kept, overall recomputed) sits "
                                                       "after Last Name on the first page of Edit Player, in roster mode and in Franchise.")
        self.probowl_order_check = self._option(f, "probowl_order", "Pro Bowl Votes: offense, defense, kickers",
                                                "The tabs run offence, defence, then K and P.", badge=NOT_TESTED)
        self.elbow_options_check = self._option(f, "elbow_options", tt.elbow_options_patch.UI_LABEL,
                                                "All sixteen elbow pads can be picked, not the first ten.",
                                                badge="EXPERIMENTAL / UNWITNESSED",
                                                details=tt.elbow_options_patch.HELP_TEXT)
        self.the1wam_lineman_rating_check = self._option(
            f, "the1wam_lineman_rating", tt.lineman_rating_patch.UI_LABEL,
            "Offensive line overalls stop rising with weight: one weight rule each for tackles, guards and centers.",
            badge="EXPERIMENTAL / UNWITNESSED",
            details=tt.lineman_rating_patch.HELP_TEXT)
        self.xemu_display_list_fix_check = self._option(  # b76-z2
            f, "xemu_display_list_fix", tt.display_list_patch.UI_LABEL,
            "Stops the pregame-intro crash in xemu; the game runs the same GPU commands.",
            badge=NOT_TESTED,
            details=tt.display_list_patch.HELP_TEXT)
        self.resource_load_guard_check = self._option(
            f, "resource_load_guard", tt.resource_load_guard_patch.BUILD_CAPTION,
            "Skip a cutaway if its presentation pool is full so the game can continue.",
            badge=NOT_TESTED, details=tt.resource_load_guard_patch.HELP_TEXT)
        self.loader_wakeup_fix_check = self._option(  # b777-st1
            f, "loader_wakeup_fix", tt.loader_wakeup_patch.BUILD_CAPTION,
            "Fixes a rare endless LOADING screen: the disc loader can no longer sleep through a read.",
            badge=NOT_TESTED, details=tt.loader_wakeup_patch.HELP_TEXT)
        self.rb_rename_check = self._option(  # b777-rb2
            f, "rb_rename", tt.rb_rename_patch.BUILD_CAPTION,
            "Halfback and HB read Running Back and RB on every screen (text only).",
            badge=NOT_TESTED, details=tt.rb_rename_patch.HELP_TEXT)
        self.trophy_room_check = self._option(  # b778-pg2
            f, "trophy_room", tt.trophy_room_patch.BUILD_CAPTION,
            "The Crib and its menu entry points read Trophy Room (text only).",
            badge=NOT_TESTED, details=tt.trophy_room_patch.HELP_TEXT)
        self.name_keyboard_check = self._option(  # b77-k1
            f, "name_keyboard", tt.name_keyboard_patch.UI_LABEL,
            "Create Player and Edit Player keyboards take space, period, apostrophe and hyphen.",
            badge=NOT_TESTED, details=tt.name_keyboard_patch.HELP_TEXT)
        self.franchise_practice_check = self._option(f, "franchise_practice", 'Free Practice inside Franchise',
                                                     r62_ui.PRACTICE_HELP,
                                                     badge=NOT_TESTED)
        self.practice_squad_check = self._option(f, "practice_squad", "Reserve save compatibility (53 + 12)",
                                                 "Preserve existing reserves; final cuts release players to free agency.",
                                                 badge=NOT_TESTED,
                                                 details="Existing reserves remain owned, keep their contract terms, and survive saves and imports. "
                                                         "Use Studio's save tools to promote or demote an existing reserve. Final cuts use native "
                                                         "free agency instead of creating new reserves. This is the save layer under the practice "
                                                         "squads: on the game's own roster size it holds 12 reserves. The SOFTDRINK roster capacity "
                                                         "(128 MB) turns it on and makes it 16 reserves plus an eligible international 17th. "
                                                         "The computer's squads are filled by the 2026 franchise economy, to 12, or to 16 on the "
                                                         "roster capacity, and your club's squad is never filled for you. "
                                                         "Only use reserve saves with this compatibility patch.")
        # b81 qb34 (project rule): unticking what the quarterback floor needs while injuries are above zero turns
        # the injuries to Retail and says why.
        self._qb_floor_message = ""
        for key in ("modern_injured_reserve", "franchise_economy", "practice_squad"):
            box = getattr(self, key + "_check", None)
            if box is not None:
                box.clicked.connect(self._qb_floor_need_changed)
        self.depth_locks_check = self._option(f, "depth_locks", "Depth chart locks (LT/RT, LG/RG, KR/PR)",
                                              "Your depth chart moves and returner picks stay put through the weekly auto-depth.",
                                              badge=NOT_TESTED,
                                              details="The weekly auto-depth ranks tackles and guards by rating, so the better RT slides to LT, and it "
                                                      "rewrites KR and PR every week. With this patch, moving a player on the depth chart or confirming a "
                                                      "returner locks that choice in the player's record and the weekly sort keeps it; unlock from the "
                                                      "Rosters tab. Works with the retail rows or the SPECIAL tab. Experimental.")
        self.seven_on_seven_check = self._option(f, "seven_on_seven", "7-on-7 practice (unavailable until repaired)",
                                                 "Removed from Practice until it works. Existing installs are removed when building a copy.",
                                                 badge=NOT_TESTED, needs_image=True)
        self.seven_on_seven_check.parentWidget().setVisible(mod_build.SEVEN_ON_SEVEN_RELEASED)
        ol.addWidget(franchise)

        # ---- Rosters & positions
        rosters = QGroupBox(tab_title("Rosters & positions"))
        r = QVBoxLayout(rosters)
        self.edge_check = self._option(r, "edge_rename", "Call defensive ends EDGE",
                                       "Rosters, depth charts, the draft, the formation editor, the scorebug legend and the position badge say EDGE.")
        self.scheme_labels_check = self._option(r, "scheme_labels", "Use scheme-specific depth-chart names",
                                                "4-3: SAM, MIKE, WILL; 3-4: EDGE, MIKE, WILL, NT.")
        self.position_pools_check = self._option(r, "position_pools", "Use EDGE and LB throughout position pickers",
                                                 "Create Player and MyPlayer skip OLB; EDGE combines DE and OLB template ratings. "
                                                 "Roster, draft, scouting, free-agency and depth choices use the merged pools. "
                                                 "Requires reclassified rosters. EXPERIMENTAL / UNWITNESSED.", needs_image=True)
        self.position_pools_keep_olb_check = self._option(r, "position_pools_keep_olb", "Keep Outside Linebackers for existing saves",
                                                          "Use this if you will load an existing or custom roster or franchise save. Keeps the Outside "
                                                          "Linebackers group so its players remain selectable. New pooled saves can leave this off.",
                                                          needs_image=True)
        self.position_pools_check.toggled.connect(self._sync_keep_olb)
        self._sync_keep_olb(False)    # hf811 S3: the retired row was shown until the first refresh, then went away (suirad7)
        self.depth_roles_check = self._option(r, "depth_roles", "X / Z / SLWR receivers and nickel / dime corners",
                                              "Changes who lines up in every playbook, not how they play.",
                                              badge=NOT_TESTED, needs_image=True,
                                              details="The innermost receiver of a three-wide set becomes your third receiver (SLWR, with X and Z outside) "
                                                      "and nickel / dime sets use your third and fourth corners inside. Groups whose formations disagree, "
                                                      "bunch sets and special teams keep their original assignments; the build report lists them.")
        self.depth_chart_rows_check = self._option(
            r, "depth_chart_rows", "SPECIAL: 13 rows and complete player names (experimental)",
            "All 13 SPECIAL roles on one screen, with complete player names; offense and defense keep eleven rows.", badge=NOT_TESTED, needs_image=True,
            details=_special_rows.HELP_TEXT)  # b780 hunt5: what each SPECIAL row does, row by row
        self.roster_edits_check = self._option(r, "roster_edits", "Include exported Rosters edits",
                                               "Export roster edits on Rosters, then choose that JSON file here.", needs_image=True,
                                               details="Applies a roster-edits snapshot written by Rosters. It runs last of the roster passes and writes only "
                                                       "named record fields and shared name strings, so star tags, team history, prospect names and the "
                                                       "position groups all survive.")
        self.edits_row = QWidget()
        edits_row = QHBoxLayout(self.edits_row)
        edits_row.setContentsMargins(30, 0, 0, 0)
        edits_row.addWidget(QLabel("Roster edits JSON"))
        self.roster_edits_field = QLineEdit()
        self.roster_edits_field.setPlaceholderText("Export roster edits on Rosters or choose a JSON file")
        edits_row.addWidget(self.roster_edits_field, 1)
        self.roster_edits_button = QPushButton("Choose…")
        self.roster_edits_button.clicked.connect(self._choose_roster_edits)
        edits_row.addWidget(self.roster_edits_button)
        self.edits_row.hide()
        r.addWidget(self.edits_row)
        self.roster_edits_status = WrappedLabel("")
        self.roster_edits_status.setObjectName("throwMuted")
        self.roster_edits_status.setWordWrap(True)
        self.roster_edits_status.hide()
        r.addWidget(self.roster_edits_status)
        self.espn25_plan_check = self._option(r, "espn25_plan", "Use saved NFL Moments edits",
                                              "Save build edits on Rosters > NFL Moments, then choose that plan JSON here.",
                                              badge=NOT_TESTED, needs_image=True,
                                              details="Applies a saved NFL Moments plan: the fixed-25 moment setup (scores, clock, "
                                                      "field position, sides, conditions) and the shared historic roster edits. It runs last, "
                                                      "after every other resource pass, and refuses a plan whose source bytes no longer match "
                                                      "the disc. Editing a historic roster changes every moment that uses it and that team "
                                                      "outside NFL Moments mode. Cannot be combined with the merged position pools or the "
                                                      "roster arena growth. Never part of a preset. EXPERIMENTAL / UNWITNESSED.")
        self.espn25_row = QWidget()
        espn25_row = QHBoxLayout(self.espn25_row)
        espn25_row.setContentsMargins(30, 0, 0, 0)
        espn25_row.addWidget(QLabel("NFL Moments plan JSON"))
        self.espn25_plan_field = QLineEdit()
        self.espn25_plan_field.setPlaceholderText("Save build edits on Rosters > NFL Moments or choose a plan JSON file")
        espn25_row.addWidget(self.espn25_plan_field, 1)
        self.espn25_plan_button = QPushButton("Choose…")
        self.espn25_plan_button.clicked.connect(self._choose_espn25_plan)
        espn25_row.addWidget(self.espn25_plan_button)
        self.espn25_row.hide()
        r.addWidget(self.espn25_row)
        self.espn25_plan_status = WrappedLabel("")
        self.espn25_plan_status.setObjectName("throwMuted")
        self.espn25_plan_status.setWordWrap(True)
        self.espn25_plan_status.hide()
        r.addWidget(self.espn25_plan_status)
        self.espn25_rosters_check = self._option(r, "espn25_rosters", "Historic moments: real rosters",
                                                 tt.espn25_rosters_patch.HELP_TEXT, needs_image=True)
        from mod_editor.core import nfl2k5_historic_rosters as historic_seasons
        self.historic_rosters_2026_check = self._option(
            r, "historic_rosters_2026", historic_seasons.CAPTION,
            historic_seasons.HELP_TEXT, needs_image=True)
        from mod_editor.core import nfl2k5_classic_teams as classic_teams  # b775-ct1
        self.classic_teams_check = self._option(
            r, "classic_teams", classic_teams.UI_LABEL, classic_teams.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_classic_crowd as classic_crowd  # b81-seamen
        self.classic_crowd_check = self._option(
            r, "classic_crowd", classic_crowd.UI_LABEL, classic_crowd.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.classic_teams_check.toggled.connect(lambda _on: self._sync_classic_crowd())   # review N4
        self._espn25_plan_cache: tuple[tuple[str, int, int] | None, str] = (None, "")
        from mod_editor.core import nfl2k5_weather as weather
        from mod_editor.core import nfl2k5_weather_haze as haze
        self.weather_plan_check = self._option(
            r, "weather_plan", weather.BUILD_CAPTION, weather.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        weather_row = QHBoxLayout()
        self.weather_plan_field = QLineEdit()
        self.weather_plan_field.setPlaceholderText("Save build edits in Weather editor, or choose a plan JSON")
        weather_row.addWidget(self.weather_plan_field, 1)
        self.weather_plan_button = QPushButton("Choose…")
        self.weather_plan_button.clicked.connect(self._choose_weather_plan)
        weather_row.addWidget(self.weather_plan_button)
        r.addLayout(weather_row)
        self.weather_editor_button = QPushButton("Weather editor…")
        self.weather_editor_button.clicked.connect(self._open_weather_editor)
        r.addWidget(self.weather_editor_button)
        self.weather_status = WrappedLabel("")
        self.weather_status.setWordWrap(True)
        r.addWidget(self.weather_status)
        self.weather_plan_field.textChanged.connect(self._refresh)
        self.weather_haze_check = self._option(
            r, "weather_haze", haze.BUILD_CAPTION, haze.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED")
        from mod_editor.core import nfl2k5_number_kerning as kerning  # b76-k2
        self.number_kerning_check = self._option(
            r, "number_kerning", kerning.BUILD_CAPTION, kerning.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED")
        from mod_editor.core import nfl2k5_modern_color as modern_color
        self.modern_color_check = self._option(
            r, "modern_color", modern_color.BUILD_CAPTION, modern_color.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from .colour_lighting_qt import ColourLightingControls
        self.colour_lighting = ColourLightingControls()
        r.addWidget(self.colour_lighting)
        self.colour_lighting.changed.connect(self._refresh)
        self.modern_color_check.toggled.connect(self.colour_lighting.set_active)
        from mod_editor.core import nfl2k5_modern_arrowhead as modern_arrowhead
        self.modern_arrowhead_check = self._option(
            r, "modern_arrowhead", modern_arrowhead.BUILD_CAPTION, modern_arrowhead.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_modern_metlife as modern_metlife
        self.modern_metlife_check = self._option(
            r, "modern_metlife", modern_metlife.BUILD_CAPTION, modern_metlife.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        # b76-u4: 2026 field and wall art in every home stadium, from a folder of team venue art
        from mod_editor.core import nfl2k5_modern_venues_2026 as modern_venues
        self.modern_venues_check = self._option(
            r, "modern_venues_2026", modern_venues.BUILD_CAPTION, modern_venues.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        modern_venues_row = QHBoxLayout()
        self.modern_venues_field = QLineEdit()
        self.modern_venues_field.setPlaceholderText("Choose the folder of 2026 team venue art (one <team>/venue folder per team)")
        modern_venues_row.addWidget(self.modern_venues_field, 1)
        self.modern_venues_button = QPushButton("Choose…")
        self.modern_venues_button.clicked.connect(self._choose_modern_venues)
        modern_venues_row.addWidget(self.modern_venues_button)
        r.addLayout(modern_venues_row)
        self.modern_venues_field.textChanged.connect(self._refresh)
        self._modern_venues_cache: tuple[tuple | None, str] = (None, "")
        from mod_editor.core import nfl2k5_metlife_model as metlife_model
        self.modern_metlife_model_check = self._option(
            r, "modern_metlife_model", metlife_model.BUILD_CAPTION, metlife_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.modern_metlife_model_check.toggled.connect(
            lambda on: on and self.modern_metlife_check.isEnabled() and self.modern_metlife_check.setChecked(True))
        from mod_editor.core import nfl2k5_modern_helmets as modern_helmets  # b76-hm
        from mod_editor.core import nfl2k5_roster_refresh as roster_refresh
        self.modern_helmets_check = self._option(
            r, "modern_helmets", modern_helmets.BUILD_CAPTION,
            modern_helmets.HELP_TEXT + " " + roster_refresh.FACE_MASK_HELP,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_sofi_model as sofi_model  # b76-u6
        self.modern_sofi_check = self._option(
            r, "modern_sofi", sofi_model.BUILD_CAPTION, sofi_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_highmark_model as highmark_model  # b76-st
        self.modern_highmark_check = self._option(
            r, "modern_highmark", highmark_model.BUILD_CAPTION, highmark_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_att_model as att_model  # b76-st2
        self.modern_att_check = self._option(
            r, "modern_att", att_model.BUILD_CAPTION, att_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_levis_model as levis_model  # b76-st2
        self.modern_levis_check = self._option(
            r, "modern_levis", levis_model.BUILD_CAPTION, levis_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_allegiant_model as allegiant_model  # b76-st2
        self.modern_allegiant_check = self._option(
            r, "modern_allegiant", allegiant_model.BUILD_CAPTION, allegiant_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_mercedes_benz_model as mercedes_benz_model  # b76-st2
        self.modern_mercedes_benz_check = self._option(
            r, "modern_mercedes_benz", mercedes_benz_model.BUILD_CAPTION, mercedes_benz_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_usbank_model as usbank_model  # b76-st3
        self.modern_usbank_check = self._option(
            r, "modern_usbank", usbank_model.BUILD_CAPTION, usbank_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_lucas_oil_model as lucas_oil_model  # b76-st3
        self.modern_lucas_oil_check = self._option(
            r, "modern_lucas_oil", lucas_oil_model.BUILD_CAPTION, lucas_oil_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_state_farm_model as state_farm_model  # b76-st3
        self.modern_state_farm_check = self._option(
            r, "modern_state_farm", state_farm_model.BUILD_CAPTION, state_farm_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_hard_rock_model as hard_rock_model  # b76-st4
        self.modern_hard_rock_check = self._option(
            r, "modern_hard_rock", hard_rock_model.BUILD_CAPTION, hard_rock_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_gillette_model as gillette_model  # b76-st4
        self.modern_gillette_check = self._option(
            r, "modern_gillette", gillette_model.BUILD_CAPTION, gillette_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_lambeau_model as lambeau_model  # b76-st4
        self.modern_lambeau_check = self._option(
            r, "modern_lambeau", lambeau_model.BUILD_CAPTION, lambeau_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_everbank_model as everbank_model  # b76-st4
        self.modern_everbank_check = self._option(
            r, "modern_everbank", everbank_model.BUILD_CAPTION, everbank_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        self.modern_everbank_construction_check = self._option(
            r, "modern_everbank_construction", "EverBank: 2026 construction", everbank_model.CONSTRUCTION_HELP,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        # the construction follows the stadium (on with it by default, the 2026 season; unticking it gives the 2025
        # stadium); it never turns the stadium on by itself (the presets carry it on while the stadium stays off)
        self.modern_everbank_check.toggled.connect(
            lambda on: self.modern_everbank_construction_check.isEnabled()
            and self.modern_everbank_construction_check.setChecked(on))
        from mod_editor.core import nfl2k5_board_kit as board_kit  # b76-st5
        self.modern_board_kit_check = self._option(
            r, "modern_board_kit", board_kit.BUILD_CAPTION, board_kit.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_practice_field_model as practice_model  # b76-pf
        self.modern_practice_field_check = self._option(
            r, "modern_practice_field", practice_model.BUILD_CAPTION, practice_model.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_team_logo_swap as team_logo_swap  # b76-pf P1
        self.modern_practice_field_team_logo_check = self._option(
            r, "modern_practice_field_team_logo", team_logo_swap.BUILD_CAPTION, team_logo_swap.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        # b81 (12/22/2026): no logo at midfield in practice, so there is nothing left to choose here
        self.modern_practice_field_team_logo_check.parentWidget().setVisible(practice_model.TEAM_LOGO_RELEASED)
        self.modern_practice_field_team_logo_check.toggled.connect(
            lambda on: on and self.modern_practice_field_check.isEnabled()
            and self.modern_practice_field_check.setChecked(True))
        self.modern_practice_field_check.toggled.connect(
            lambda on: (not on) and self.modern_practice_field_team_logo_check.isEnabled()
            and self.modern_practice_field_team_logo_check.setChecked(False))
        from mod_editor.core import nfl2k5_modern_surfaces as modern_surfaces  # b76-tf
        self.modern_surfaces_check = self._option(
            r, "modern_surfaces", modern_surfaces.BUILD_CAPTION, modern_surfaces.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_espn_marks as espn_marks
        self.espn_marks_check = self._option(
            r, "espn_marks_2026", espn_marks.BUILD_CAPTION, espn_marks.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_espn_wipes_boards as espn_wipes_boards  # b76-p2
        self.espn_wipes_boards_check = self._option(
            r, "espn_wipes_boards_2026", espn_wipes_boards.BUILD_CAPTION, espn_wipes_boards.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        pack_row = QHBoxLayout()
        pack_row.addWidget(QLabel("Official marks pack"))
        self.official_marks_pack_field = QLineEdit()
        self.official_marks_pack_field.setPlaceholderText("Saved SOFTDRINK logos, or choose a folder")
        self.official_marks_pack_field.setToolTip(
            "Install SOFTDRINK 2K28 on the Share tab to bring the logos, or use From a SOFTDRINK pack... "
            "to save just its logos. You can also choose a folder. An empty field uses NFL2K5_MARKS_PACK "
            "first, then saved SOFTDRINK logos. Turn an option off to keep the original art.")
        pack_row.addWidget(self.official_marks_pack_field, 1)
        self.official_marks_pack_button = QPushButton("Choose...")
        self.official_marks_pack_button.clicked.connect(self._choose_official_marks_pack)
        pack_row.addWidget(self.official_marks_pack_button)
        self.official_marks_import_button = QPushButton("From a SOFTDRINK pack...")
        self.official_marks_import_button.clicked.connect(self._choose_official_marks_file)
        # b779 rv1: the second button wraps to its own line so this row cannot set the page width.
        pack_row_more = QHBoxLayout()
        pack_row_more.addWidget(self.official_marks_import_button)
        pack_row_more.addStretch(1)
        r.addLayout(pack_row)
        r.addLayout(pack_row_more)
        self.official_marks_status = WrappedLabel()
        self.official_marks_status.setWordWrap(True)
        self.official_marks_status.setTextFormat(Qt.PlainText)
        r.addWidget(self.official_marks_status)
        self.official_marks_pack_field.textChanged.connect(self._official_marks_pack_changed)
        # b773-sb2: the user's own Super Bowl logos for the Super Bowl walls (Anniversary named previews)
        super_bowl_row = QHBoxLayout()
        super_bowl_row.addWidget(QLabel("Your Super Bowl logos"))
        self.super_bowl_user_art_field = QLineEdit()
        self.super_bowl_user_art_field.setPlaceholderText(
            "Empty uses the bundled real logos; choose a folder to use your own")
        self.super_bowl_user_art_field.setToolTip(
            "The Studio ships real Super Bowl, network and team-season logos and uses them on the Super Bowl walls "
            "by default. Choose a folder of your own PNG files to use them instead: a file placed in the folder "
            "replaces the bundled logo in its slots; anything missing keeps the bundled logo. Create "
            "folder... makes the layout with a README listing every file name. Used with NFL Moments: named "
            "previews and period fields.")
        super_bowl_row.addWidget(self.super_bowl_user_art_field, 1)
        self.super_bowl_user_art_button = QPushButton("Choose...")
        self.super_bowl_user_art_button.clicked.connect(self._choose_super_bowl_user_art)
        super_bowl_row.addWidget(self.super_bowl_user_art_button)
        self.super_bowl_user_art_create = QPushButton("Create folder...")
        self.super_bowl_user_art_create.clicked.connect(self._create_super_bowl_user_art)
        super_bowl_row_more = QHBoxLayout()
        super_bowl_row_more.addWidget(self.super_bowl_user_art_create)
        super_bowl_row_more.addStretch(1)
        r.addLayout(super_bowl_row)
        r.addLayout(super_bowl_row_more)
        self.super_bowl_user_art_status = WrappedLabel()
        self.super_bowl_user_art_status.setWordWrap(True)
        self.super_bowl_user_art_status.setTextFormat(Qt.PlainText)
        r.addWidget(self.super_bowl_user_art_status)
        self.super_bowl_user_art_field.textChanged.connect(self._super_bowl_user_art_changed)
        self._super_bowl_user_art_changed()
        from mod_editor.core import nfl2k5_kick_meter_2026 as kick_meter  # b76-km
        self.kick_meter_check = self._option(
            r, "kick_meter_2026", kick_meter.BUILD_CAPTION, kick_meter.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_modern_goalposts as goalposts  # b77-v1
        self.modern_goalposts_check = self._option(
            r, "modern_goalposts", goalposts.BUILD_CAPTION, goalposts.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_modern_coaches as coaches  # b77-co1
        self.modern_coaches_check = self._option(
            r, "modern_coaches", coaches.BUILD_CAPTION, coaches.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_hair_styles as hair_styles  # b775-hs1
        self.hair_styles_check = self._option(
            r, "hair_styles", hair_styles.BUILD_CAPTION, hair_styles.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_helmet_side_numbers as helmet_sides  # b81 helmet-sides
        self.helmet_side_numbers_check = self._option(
            r, "helmet_side_numbers", helmet_sides.BUILD_CAPTION, helmet_sides.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_guardian_cap_nxt as guardian_caps  # b81 helmets
        self.guardian_caps_2026_check = self._option(
            r, "guardian_caps_2026", guardian_caps.BUILD_CAPTION, guardian_caps.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_super_bowl_patch as super_bowl_patch  # b81
        self.super_bowl_patches_check = self._option(
            r, "super_bowl_patches", super_bowl_patch.BUILD_CAPTION, super_bowl_patch.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_rain_snow as rain_snow  # b81
        self.rain_snow_check = self._option(r, "rain_snow", rain_snow.BUILD_CAPTION, rain_snow.HELP_TEXT,
                                            badge="EXPERIMENTAL / UNWITNESSED")
        from mod_editor.core import nfl2k5_snow_ground as snow_ground  # b81
        self.snow_ground_check = self._option(r, "snow_ground", snow_ground.BUILD_CAPTION, snow_ground.HELP_TEXT,
                                            badge="EXPERIMENTAL / UNWITNESSED")
        from mod_editor.core import nfl2k5_modern_fans as fans  # b77-fr1
        self.modern_fans_check = self._option(
            r, "modern_fans", fans.BUILD_CAPTION, fans.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_modern_officials as officials  # b77-rf1
        self.modern_officials_check = self._option(
            r, "modern_officials", officials.BUILD_CAPTION, officials.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_title_shield as title_shield  # b81 GAPS 67
        self.title_shield_2026_check = self._option(
            r, "title_shield_2026", title_shield.BUILD_CAPTION, title_shield.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_start_screen as start_screen  # b81
        self.start_screen_2028_check = self._option(
            r, "start_screen_2028", start_screen.BUILD_CAPTION, start_screen.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        from mod_editor.core import nfl2k5_intro_videos as intro_videos
        self.trim_intro_videos_check = self._option(
            r, "trim_intro_videos", intro_videos.BUILD_CAPTION, intro_videos.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        # b76-i1: Custom intro video, a movie made with tools/nfl2k5_intro_encode.py
        from mod_editor.core import nfl2k5_custom_intro as custom_intro
        self.custom_intro_check = self._option(
            r, "custom_intro", custom_intro.BUILD_CAPTION, custom_intro.HELP_TEXT,
            badge="EXPERIMENTAL / UNWITNESSED", needs_image=True)
        custom_intro_row = QHBoxLayout()
        self.custom_intro_field = QLineEdit()
        self.custom_intro_field.setPlaceholderText("Choose a movie made with tools/nfl2k5_intro_encode.py")
        custom_intro_row.addWidget(self.custom_intro_field, 1)
        self.custom_intro_button = QPushButton("Choose…")
        self.custom_intro_button.clicked.connect(self._choose_custom_intro)
        custom_intro_row.addWidget(self.custom_intro_button)
        r.addLayout(custom_intro_row)
        self.custom_intro_field.textChanged.connect(self._refresh)
        self._custom_intro_cache: tuple[tuple | None, str] = (None, "")
        self.player_star_check = self._option(
            r, "player_star", "Show a team-colour star under selected players",
            "A white arrowhead star with the player's own team colour inside it and a soft glow, under each tagged player.",
            badge=NOT_TESTED,
            details="Select players with the Rosters star column. Each active tagged player gets a star in white and his team's colour at his feet, "
                    "following the existing HUD and camera visibility rules. Tags reach new franchises made from this copy; "
                    "existing saves need their own tagged roster. Recorded replay packets do not store these added stars.",
        )
        self.star_players_label = WrappedLabel("")
        self.star_players_label.setObjectName("throwMuted")
        self.star_players_label.setWordWrap(True)
        self.star_players_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        r.addWidget(self.star_players_label)
        ol.addWidget(rosters)

        # ---- Presentation
        pres = QGroupBox("Presentation")
        pl = QVBoxLayout(pres)
        from mod_editor.core import nfl2k5_guardian_cap as cap
        self.hires_pack_check = self._option(pl, "hires_pack", "Hi-res pack (experimental)",
            "Retail: textures keep their original sizes. Patch: selected artwork in your "
            "Hi-res folder can use 2x detail. " + HIRES_GAME_TESTED + " "
            "xemu rendering scale is set separately.", badge="EXPERIMENTAL", needs_image=True)
        self._hires_disc_allows = True
        self.hires_league_label = WrappedLabel(mod_build.HIRES_LEAGUE_ARTWORK)
        self.hires_league_label.setWordWrap(True)
        self.hires_league_label.hide()
        pl.addWidget(self.hires_league_label)
        hires_row = QHBoxLayout()
        self.hires_folder_field = QLineEdit()
        self.hires_folder_field.setPlaceholderText("Choose your Hi-res folder")
        self.hires_folder_field.setAccessibleName("Hi-res artwork folder")
        self.hires_folder_field.textChanged.connect(self._refresh)
        hires_row.addWidget(self.hires_folder_field, 1)
        self.hires_folder_button = QPushButton("Choose folder...")
        self.hires_folder_button.clicked.connect(self._choose_hires_folder)
        hires_row.addWidget(self.hires_folder_button)
        self.hires_scale_combo = QComboBox()
        self.hires_scale_combo.addItem("2x detail", 2)
        self.hires_scale_combo.addItem("Original size", 1)
        self.hires_scale_combo.currentIndexChanged.connect(self._refresh)
        hires_row_more = QHBoxLayout()
        hires_row_more.addWidget(self.hires_scale_combo)
        self.hires_target_combo = QComboBox()
        self.hires_target_combo.addItem("64 MiB", "xemu-64")
        self.hires_target_combo.addItem("128 MiB (unavailable)", "xemu-128")
        self.hires_target_combo.model().item(1).setEnabled(False)
        self.hires_target_combo.setItemData(1, "The game still limits texture addresses to the first 64 MiB.", Qt.ToolTipRole)
        self.hires_target_combo.setToolTip("The game still limits texture addresses to the first 64 MiB.")
        self.hires_target_combo.currentIndexChanged.connect(self._refresh)
        hires_row_more.addWidget(self.hires_target_combo)
        hires_row_more.addStretch(1)
        pl.addLayout(hires_row)
        pl.addLayout(hires_row_more)
        self.hires_receipt_label = WrappedLabel("")
        self.hires_receipt_label.setWordWrap(True)
        pl.addWidget(self.hires_receipt_label)
        self._hires_family_checks = {}
        for family, caption in r62_ui.HIRES_FAMILIES:
            tested = ("Experimental. Tested once in the game (December 12, 2026)." if family in HIRES_GAME_TESTED_FAMILIES
                      else "Experimental and unwitnessed.")
            help_text = f"Retail: original texture sizes. Patch: selected artwork uses 2x detail. {tested} Memory fit is unproved."
            if family == "jerseys":
                help_text += " Supply both the clean image and its .mud image."
            if family == "stock_fields":
                help_text += " Original scene pixels remain allocated beside the new logo."
            check = self._option(pl, "hires_" + family, caption, help_text)
            check.setChecked(True)
            check.toggled.connect(self._refresh)
            self._hires_family_checks[family] = check
        self.hires_budget_label = WrappedLabel("The game may not have enough memory for it. Turn on Hi-res pack and choose pictures to see an estimate.")
        self.hires_budget_label.setWordWrap(True)
        pl.addWidget(self.hires_budget_label)
        self.guardian_cap_check = self._option(
            pl, "guardian_cap", "Guardian caps on helmet C (experimental)",
            cap.UI_TEXT + " Neutral gray artwork is for Detroit current away only. "
            "EXPERIMENTAL / UNWITNESSED.", badge=NOT_TESTED, needs_image=True)
        self.scorebug_check = self._option(pl, "scorebug", 'Experimental ESPN scorebar',
            r62_ui.SCOREBUG_HELP, needs_image=True,
            badge=NOT_TESTED, details=r62_ui.SCOREBUG_HELP)
        scorebar_row = QHBoxLayout()
        self.scorebug_folder_field = QLineEdit()
        self.scorebug_folder_field.setPlaceholderText("Optional: choose your scorebar folder")
        self.scorebug_folder_field.setAccessibleName("Scorebar artwork folder")
        self.scorebug_folder_field.textChanged.connect(self._refresh)
        scorebar_row.addWidget(self.scorebug_folder_field, 1)
        self.scorebug_folder_button = QPushButton("Choose folder...")
        self.scorebug_folder_button.clicked.connect(self._choose_scorebug_folder)
        scorebar_row.addWidget(self.scorebug_folder_button)
        pl.addLayout(scorebar_row)
        self.scorebug_runtime_check = self._option(
            pl, "scorebug_runtime", "Sprite scorebug (experimental)",
            r62_ui.SCOREBUG_RUNTIME_HELP, needs_image=True, badge=NOT_TESTED,
            details=r62_ui.SCOREBUG_RUNTIME_HELP)
        from .scorebug_sprite_preview_qt import watermark_combo
        self.scorebug_watermark_combo=watermark_combo(self)
        self.scorebug_watermark_combo.currentIndexChanged.connect(self._refresh)
        watermark_row=QHBoxLayout();watermark_row.addWidget(QLabel('ESPN watermark'));watermark_row.addWidget(self.scorebug_watermark_combo);pl.addLayout(watermark_row)
        self.music_policy_check = self._option(pl, "music_policy", "Use jukebox songs in menus", "Retail: menus use the menu bank. Patch: menus use the 59 jukebox recordings in the game's random order. The 7 menu tracks are not included yet. Twelve jukebox tracks are spoken outtakes.", badge=NOT_TESTED)
        self.music_unlock_check = self._option(pl, "music_unlock", "Make every music collection available",
            "Every collection is available without spending credits. Experimental, not yet tested in game.", badge=NOT_TESTED)
        self.music_userlist_check = self._option(pl, "music_userlist", "Use jukebox songs instead of user playlists",
            "Requires jukebox menus. Experimental, not yet tested in game.", badge=NOT_TESTED)
        self.music_project_check = self._option(pl, "music_project", "Include Music tab replacements",
            "Include the shared project, including Music replacements, or choose an authored .2k5music subset. Experimental, not yet tested in game.", needs_image=True, badge=NOT_TESTED)
        self.music_library_check = self._option(pl, "music_library", "Include my music library (experimental)",
            "Build the chosen recipe. Experimental, not yet tested in game. Create a fresh playlist after rebuilding.", needs_image=True, badge=NOT_TESTED)
        for key, label, file_filter in (
                ("music_project", "Music project", "Music project (*.2k5music)"),
                ("music_library", "Music library recipe", "Music library (*.json)")):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            edit = QLineEdit()
            edit.setAccessibleName(label)
            edit.textChanged.connect(self._refresh)
            setattr(self, key + "_field", edit)
            row.addWidget(edit, 1)
            button = QPushButton("Choose...")
            button.clicked.connect(lambda _checked=False, k=key, f=file_filter: self._choose_music_input(k, f))
            row.addWidget(button)
            pl.addLayout(row)
        self.music_preview_button = QPushButton("Preview music library size")
        self.music_preview_button.clicked.connect(self._preview_music_library)
        pl.addWidget(self.music_preview_button)
        self.music_preview_label = WrappedLabel("Choose a recipe to preview output and temporary space.")
        self.music_preview_label.setWordWrap(True)
        pl.addWidget(self.music_preview_label)
        self.camera_check = self._option(pl, "camera", "Standard, Far and Broadcast cameras (experimental)",
                                         "The new Standard (closer, raised angle) starts each game and practice; Far keeps "
                                         "the far view; passes use a smaller pullback. Choose Broadcast in the game's Camera "
                                         "options for a following sideline view without changing Coach Mode. Choices last "
                                         "for the session. EXPERIMENTAL / UNWITNESSED.", badge=NOT_TESTED, needs_image=True)
        self.widescreen_check = self._option(pl, "widescreen", 'Widescreen 16:9 (experimental)',
                                             tt.widescreen_patch.HELP_TEXT, badge=NOT_TESTED,
                                             details=tt.widescreen_patch.HELP_TEXT)
        ol.addWidget(pres)

        # ---- Custom data (optional overrides) and the advanced inputs
        self.custom_details = Details("Custom data (optional spreadsheets)")
        history_row = QHBoxLayout()
        history_row.addWidget(QLabel("Team history CSV (optional)"))
        self.team_history_field = QLineEdit()
        self.team_history_field.setPlaceholderText("last_name,first_name,birth_date,season,team: replaces the built-in data")
        history_row.addWidget(self.team_history_field, 1)
        self.team_history_button = QPushButton("Choose…")
        self.team_history_button.clicked.connect(self._choose_team_history)
        history_row.addWidget(self.team_history_button)
        self.custom_details.content.addLayout(history_row)
        names_row = QHBoxLayout()
        names_row.addWidget(QLabel("Prospect names CSV (optional)"))
        self.prospect_names_field = QLineEdit()
        self.prospect_names_field.setPlaceholderText("first,last (485 rows): replaces the built-in list")
        names_row.addWidget(self.prospect_names_field, 1)
        self.prospect_names_button = QPushButton("Choose…")
        self.prospect_names_button.clicked.connect(self._choose_prospect_names)
        names_row.addWidget(self.prospect_names_button)
        self.custom_details.content.addLayout(names_row)
        honors_row = QHBoxLayout()
        honors_row.addWidget(QLabel("Award history JSON or CSV (optional)"))
        self.honors_history_field = QLineEdit()
        self.honors_history_field.setPlaceholderText("pool,index,first,last,birth_date,season,honor,source: replaces the built-in data")
        honors_row.addWidget(self.honors_history_field, 1)
        self.honors_history_button = QPushButton("Choose…")
        self.honors_history_button.clicked.connect(self._choose_honors_history)
        honors_row.addWidget(self.honors_history_button)
        self.custom_details.content.addLayout(honors_row)
        ol.addWidget(self.custom_details)

        # b779-ui3: this title is a tool button, which cannot wrap on its own; the full phrase alone
        # needed 483 px at 100% and 695 px at 144 DPI. Explicit line breaks keep every word visible
        # and let the collapsed Details meet a narrow page.
        self.advanced_details = Details("More inputs (playbooks, commentary, packs, description)")
        adv = self.advanced_details.content
        self.commentary_box = QGroupBox("Commentary replacements (0)")
        cb = QVBoxLayout(self.commentary_box)
        self.commentary_list = QListWidget()
        self.commentary_list.setAccessibleName("Commentary replacements")
        self.commentary_list.setMaximumHeight(90)
        cb.addWidget(self.commentary_list)
        # b779-ui3: seven controls shared one row (653 px at 100%, about 940 px at 144 DPI). They stack
        # into the line, the file and the list buttons; same widgets and copy, narrower floor.
        stream_row = QHBoxLayout()
        stream_row.addWidget(QLabel("Line ID"))
        self.commentary_stream_field = QLineEdit()
        self.commentary_stream_field.setPlaceholderText("bank:index, e.g. cutsceneaudio:12 (Presentation ▸ Commentary lists them)")
        stream_row.addWidget(self.commentary_stream_field, 1)
        cb.addLayout(stream_row)
        wav_row = QHBoxLayout()
        wav_row.addWidget(QLabel("Replacement WAV"))
        self.commentary_wav_field = QLineEdit()
        self.commentary_wav_field.setPlaceholderText("A WAV or other audio file")
        wav_row.addWidget(self.commentary_wav_field, 1)
        self.commentary_wav_button = QPushButton("Choose…")
        self.commentary_wav_button.clicked.connect(self._choose_commentary_wav)
        wav_row.addWidget(self.commentary_wav_button)
        cb.addLayout(wav_row)
        line_buttons = QHBoxLayout()
        self.commentary_add_button = QPushButton("Add line…")
        self.commentary_add_button.clicked.connect(self._add_commentary_line)
        line_buttons.addWidget(self.commentary_add_button)
        self.commentary_remove_button = QPushButton("Remove selected")
        self.commentary_remove_button.clicked.connect(self._remove_commentary_line)
        line_buttons.addWidget(self.commentary_remove_button)
        line_buttons.addStretch(1)
        cb.addLayout(line_buttons)
        self.commentary_label = WrappedLabel("Each line is cut to its slot's length (a shorter recording is padded with silence). "
                                       "Presentation ▸ Commentary previews the fit; this list is a direct input to the build.")
        self.commentary_label.setObjectName("throwMuted")
        self.commentary_label.setWordWrap(True)
        cb.addWidget(self.commentary_label)
        adv.addWidget(self.commentary_box)
        packs_box = QGroupBox("Playbooks: modern or classic books, and packs (.2k5book)")
        pb = QVBoxLayout(packs_box)
        book_row = QHBoxLayout()
        book_row.addWidget(QLabel("Modern books:"))
        self.book_all_button = QPushButton("All 32")
        self.book_all_button.setToolTip("Every team gets the modern SOFTDRINK playbook, offense and defense together "
                                        "(the books on the SOFTDRINK 2K28 disc).")
        self.book_all_button.clicked.connect(lambda: self._apply_book_set(None))
        self.book_none_button = QPushButton("None")
        self.book_none_button.setToolTip("Every team keeps the classic 2004 book from the source disc.")
        self.book_none_button.clicked.connect(lambda: self._apply_book_set([]))
        self.book_choose_button = QPushButton("Choose teams…")
        self.book_choose_button.setToolTip("Pick which teams get the modern book; the others keep the classic 2004 book.")
        self.book_choose_button.clicked.connect(self._choose_book_teams)
        for button in (self.book_all_button, self.book_none_button, self.book_choose_button):
            button.setAccessibleName(button.text() + " modern books")
            book_row.addWidget(button)
        book_row.addStretch(1)
        pb.addLayout(book_row)
        # b779-ui3: the status sentence shared the button row, so "Modern books:" + three buttons +
        # the whole sentence set a 835 px row (1,200 px at 144 DPI) even inside a collapsed Details.
        self.book_set_status = QLabel("")
        self.book_set_status.setObjectName("bookSetStatus")
        self.book_set_status.setAccessibleName("Modern and classic book count")
        self.book_set_status.setWordWrap(True)
        pb.addWidget(self.book_set_status)
        self.book_set_note = WrappedLabel(BOOK_SET_EXPLAINER + " Change one team at a time on Playbooks & Plays.")
        self.book_set_note.setObjectName("throwMuted")
        self.book_set_note.setWordWrap(True)
        pb.addWidget(self.book_set_note)
        self.packs_list = QListWidget()
        self.packs_list.setAccessibleName("Playbook packs")
        self.packs_list.setMaximumHeight(80)
        pb.addWidget(self.packs_list)
        # b779-ui3: five buttons in one line set a 1,194 px minimum (1,700 px at 144 DPI). Keep the same
        # buttons and labels, one per row; only Expand-ed Details shows this box.
        prow = QVBoxLayout()
        prow.setSpacing(4)
        small_row = QHBoxLayout()
        self.packs_add_button = QPushButton("Add pack…")
        self.packs_add_button.clicked.connect(self._add_playbook_pack)
        small_row.addWidget(self.packs_add_button)
        self.packs_remove_button = QPushButton("Remove selected")
        self.packs_remove_button.clicked.connect(self._remove_playbook_pack)
        small_row.addWidget(self.packs_remove_button)
        small_row.addStretch(1)
        prow.addLayout(small_row)
        self.modern_defense_button = QPushButton("Add modern defense")
        self.modern_defense_button.setToolTip(
            "Adds modern defenses to the playbooks. A spy only plays a short zone in the middle unless "
            "QB spy is on. Not seen in the game yet.")
        self.modern_defense_button.clicked.connect(self._add_modern_defense_pack)
        prow.addWidget(self.modern_defense_button)
        self.match_coverage_button = QPushButton("Add match coverages")
        self.match_coverage_button.setToolTip(
            "Adds five calls where defenders switch between man and zone while the play runs. "
            "Not seen in the game yet.")
        self.match_coverage_button.clicked.connect(self._add_match_coverage_pack)
        prow.addWidget(self.match_coverage_button)
        self.option_pack_button = QPushButton("SOFTDRINK option")
        self.option_pack_button.setToolTip("Eight option plays in the Vikings' I Jokers formation. Not seen in the game yet. Can't be used with the Modern Gun Core pack for the Vikings.")
        self.option_pack_button.clicked.connect(self._add_option_pack)
        prow.addWidget(self.option_pack_button)
        pb.addLayout(prow)
        packs_note = WrappedLabel("Installed in order into the copy's team books; full disc required. "
                            "Playbooks & Plays ▸ Install Playbook Pack… previews what a pack replaces.")
        packs_note.setObjectName("throwMuted")
        packs_note.setWordWrap(True)
        pb.addWidget(packs_note)
        adv.addWidget(packs_box)
        desc_box = QGroupBox("Build description (optional)")
        db = QGridLayout(desc_box)
        db.addWidget(QLabel("Mod name"), 0, 0)
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText("Recorded in the build receipt and the mod file; no effect on gameplay")
        db.addWidget(self.name_field, 0, 1)
        db.addWidget(QLabel("Author"), 1, 0)
        self.author_field = QLineEdit()
        db.addWidget(self.author_field, 1, 1)
        db.addWidget(QLabel("Notes"), 2, 0)
        self.notes_field = QPlainTextEdit()
        self.notes_field.setMaximumHeight(56)
        db.addWidget(self.notes_field, 2, 1)
        adv.addWidget(desc_box)
        ol.addWidget(self.advanced_details)
        self.disk_space_details = Details("Disk space the Studio uses")
        self.disk_space_box = DiskSpaceBox(busy=self._storage_busy, open_files=self._open_disc_files,
                                           build_folders=self._build_folders)
        self.disk_space_box.removing_changed.connect(self._storage_removal)
        self.disk_space_details.content.addWidget(self.disk_space_box)
        root.insertWidget(root.indexOf(make) + 1, self.disk_space_details)     # not under all the options
        root.addWidget(options)
        self.career_stats_check.toggled.connect(self.career_row.setVisible)
        self.roster_edits_check.toggled.connect(self.edits_row.setVisible)
        self.roster_edits_check.toggled.connect(lambda on: self.roster_edits_status.setVisible(on and bool(self.roster_edits_status.text())))
        r62_ui.connect_requirements(self._requirement_box, self._requirement_child_toggled, self._requirement_parent_toggled,
                                   self._requirement_parent_clicked)
        for new, (older, _note) in mod_build.REPLACED_BY.items():      # b82: the new one on, the older one goes off by itself
            for key in (new, older):
                getattr(self, key + "_check").toggled.connect(self._replaced_toggled)
        self.depth_chart_rows_check.clicked.connect(self._special_rows_clicked)   # b81 relrev M3
        self.gadget_play_check.clicked.connect(self._gadget_play_clicked)
        self.historic_stock_books_check.toggled.connect(
            lambda on: self._exclusive_books("historic_stock_books", "playbook_pair", on))
        self.playbook_pair_check.toggled.connect(
            lambda on: self._exclusive_books("playbook_pair", "historic_stock_books", on))
        self.espn25_plan_check.toggled.connect(self.espn25_row.setVisible)
        self.espn25_plan_check.toggled.connect(lambda on: self.espn25_plan_status.setVisible(on and bool(self.espn25_plan_status.text())))
        self.uniform_choice_mode.setEnabled(False)
        self.uniform_choice_check.toggled.connect(self.uniform_choice_mode.setEnabled)
        self.kick_rules_check.toggled.connect(lambda on: on and self.kick_power_check.setChecked(False))
        self.kick_power_check.toggled.connect(lambda on: on and self.kick_rules_check.setChecked(False))
        self.set_star_players([])

        root.addStretch(1)

        # Every input feeds one refresh (M03): a lone camera tick enables the button, and a
        # ticked option whose required file is missing names that file instead of vanishing.
        # b779 rv1: a combo box asks for the width of its longest entry (729 px under Windows Python), which
        # the page copied into its minimum width. It still takes that width when there is room, but may
        # narrow to this floor, and the choices stay readable in the drop-down.
        for combo in self.findChildren(QComboBox):
            if combo.minimumWidth() == 0 and combo.minimumSizeHint().width() > COMBO_FLOOR_WIDTH:
                combo.setMinimumWidth(COMBO_FLOOR_WIDTH)
        update_boxes = {self._boxes()[key] for key in mod_build.V09_UPDATE_CHOICES}
        for box in self.findChildren(QCheckBox):
            box.toggled.connect(lambda _c: self._refresh())
            if box not in update_boxes:
                box.clicked.connect(self._v09_other_selected)
            box.clicked.connect(self._other_sim_qb_choice)
        for combo in self.findChildren(QComboBox):
            if combo is not self.qb_injury_mode and combo is not self.cpu_trades_mode:  # b81 trades-all: rides with it
                combo.activated.connect(self._v09_other_selected)
                combo.activated.connect(self._other_sim_qb_choice)
        for spin in (*self.findChildren(QSpinBox), *self.findChildren(QDoubleSpinBox)):
            if spin is not self.qb_injury_rate:
                spin.valueChanged.connect(self._v09_spin_edited)
                spin.valueChanged.connect(self._edited_sim_qb_neighbor_spin)
        for field in self.findChildren(QLineEdit):
            if (field not in (self.source_field, self.target_field, self.name_field, self.author_field)
                    and not self.qb_injury_rate.isAncestorOf(field)):
                field.textEdited.connect(self._v09_other_selected)
                field.textEdited.connect(self._other_sim_qb_choice)
        self.ceiling_spin.valueChanged.connect(lambda _v: self._refresh())
        for field in (self.team_history_field, self.career_stats_field, self.prospect_names_field, self.roster_edits_field,
                      self.espn25_plan_field, self.honors_history_field):
            field.textChanged.connect(lambda _t: self._refresh())
        self._refresh()

    def _add_sim_qb_injuries(self, layout):
        # b81 slices 2 and 3 (pos2/DESIGN.md 3.5, pos3/DESIGN.md 3): one option for every position (kickers and punters from revision 5).
        help_text = ("Realistic adds the injuries simulated franchise games were missing, for every position: "
                     "quarterbacks, running backs, fullbacks, receivers, tight ends, the offensive "
                     "line, the defensive line, linebackers, cornerbacks and safeties, and kickers and punters. Each simulated play has a small "
                     "chance that depends on the player's "
                     "Durability and the Injury slider. Nothing is scripted: some seasons are healthy and some are not. "
                     "From a franchise's third season on, the chances follow the league's Durability ratings as they "
                     "change, so injuries neither creep up nor die out over a long franchise; a more durable player is "
                     "still hurt less often than a less durable one. "
                     "While it is on, the weekly running back roll is replaced by the per-carry chance, and your own club "
                     "is treated like every other club in the games you simulate. Simulated games also get modern NFL "
                     "field goal accuracy by distance, CPU clubs try 50-yard field goals about as often as NFL teams, go for "
                     "it on fourth down about as often as NFL teams by distance, field position, score and time, pass near "
                     "the goal line and score on red-zone completions about as often as NFL teams, break off long runs, gain "
                     "more against weaker clubs and less against stronger ones, and "
                     "a catch-and-run breakaway that starts more than 48 yards from the goal line is tackled at the 30 "
                     "instead of always scoring. Injuries in games you play are not changed, nor is their kicking or "
                     "scoring. "
                     "Realistic and Custom require 128 MB and Simulated season realism. "
                     "Realistic and Custom above 0 percent also add modern injured reserve, the franchise economy and "
                     "reserve save compatibility, so a club is never left without a quarterback.")  # b81 qb34: the floor
        if mod_build._piece3_bits():  # b81 qb34: said only once piece 3's rules are handed over to the Studio
            help_text += (" The rules for who starts at quarterback ride with Realistic and Custom when depth chart "
                          "locks and SPECIAL rows are on, and Retail removes them.")
        caption = QLabel("Simulated injuries (all positions)")
        self.qb_injury_mode = QComboBox()
        caption.setBuddy(self.qb_injury_mode)
        for name, value in (("Keep the source setting", None), ("Retail (original 2K5 simulation)", "retail"),
                            ("Realistic", "realistic"), ("Custom (realistic passing, your injury rate)", "custom")):
            self.qb_injury_mode.addItem(name, value)
        self.qb_injury_mode.setAccessibleName(caption.text())
        self.qb_injury_mode.setToolTip(help_text)
        self.qb_injury_mode.setAccessibleDescription(help_text)
        row = QHBoxLayout()
        row.addWidget(caption)
        row.addWidget(self.qb_injury_mode)
        layout.addLayout(row)
        self.qb_injury_help = WrappedLabel(help_text)
        layout.addWidget(self.qb_injury_help)
        self.qb_injury_rate_label = QLabel("Base chance per eligible simulated play")
        self.qb_injury_rate = QDoubleSpinBox()
        self.qb_injury_rate.setDecimals(3)
        self.qb_injury_rate.setRange(0.0, 100.0)
        self.qb_injury_rate.setSingleStep(0.001)
        self.qb_injury_rate.setSuffix(" %")
        self.qb_injury_rate.setValue(mod_build.BuildPlan.sim_qb_injury_rate)
        self.qb_injury_rate_label.setBuddy(self.qb_injury_rate)
        self.qb_injury_rate.setAccessibleName(self.qb_injury_rate_label.text())
        rate_help = ("Realistic uses 0.310%. Durability, the Injury slider and the type of play change each chance. "
                     "Custom 0% keeps the original injury roll and the updated simulated passing model, and needs "
                     "no injured reserve or economy changes.")
        self.qb_injury_rate.setToolTip(rate_help)
        self.qb_injury_rate.setAccessibleDescription(rate_help)
        self.qb_injury_rate_help = WrappedLabel(rate_help)
        rate = QHBoxLayout()
        rate.addWidget(self.qb_injury_rate_label)
        rate.addWidget(self.qb_injury_rate)
        layout.addLayout(rate)
        layout.addWidget(self.qb_injury_rate_help)
        # b81 trades-all (ruling R6): computer trades at every position have their own control beside the quarterback
        # option; "Same as the quarterback option" leaves the plan unnamed, so they follow it.
        trades_help = ("Computer clubs trade players for draft picks when one club has a hole and another has a spare "
                       "man: about 17 trades up to the Week 9 deadline and about 15 in each preseason after the "
                       "first (a new franchise's first preseason has none). Clubs you control are never part of a "
                       "computer trade. Retail keeps the original game's few player swaps.")
        trades_caption = QLabel("Computer trades")
        self.cpu_trades_mode = QComboBox()
        trades_caption.setBuddy(self.cpu_trades_mode)
        for name, value in (("Same as the quarterback option", None), ("Realistic", "realistic"), ("Retail", "retail")):
            self.cpu_trades_mode.addItem(name, value)
        self.cpu_trades_mode.setAccessibleName(trades_caption.text())
        self.cpu_trades_mode.setToolTip(trades_help)
        self.cpu_trades_mode.setAccessibleDescription(trades_help)
        trades_row = QHBoxLayout()
        trades_row.addWidget(trades_caption)
        trades_row.addWidget(self.cpu_trades_mode)
        layout.addLayout(trades_row)
        self.cpu_trades_help = WrappedLabel(trades_help)
        layout.addWidget(self.cpu_trades_help)
        self.cpu_trades_mode.currentIndexChanged.connect(lambda _index: self._refresh())
        self.qb_injury_mode.currentIndexChanged.connect(self._sim_qb_injury_mode_changed)
        self.qb_injury_rate.valueChanged.connect(lambda _value: (self._qb_floor_ticks(), self._refresh()))

    def _sim_qb_injury_mode_changed(self):
        needs_simulator = self.qb_injury_mode.currentData() in ("realistic", "custom")
        if needs_simulator and self.console_memory() == 128 and self.qb_injury_mode.isEnabled():
            for key in ("sim_realism", "k128_memory"):
                parent = getattr(self, key + "_check")
                if parent.isEnabled():
                    fresh = not parent.isChecked()
                    parent.setChecked(True)
                    if fresh:  # b81 relrev M4: 128 MB memory brings its early form, as a click on the box does
                        r62_ui.tick_default_children(key, self._requirement_box)
        self._qb_floor_message = ""
        self._qb_floor_ticks()
        self._refresh()

    def _qb_injuries_above_zero(self):
        mode = self.qb_injury_mode.currentData() if self.qb_injury_mode.isEnabled() else None
        return mode == "realistic" or (mode == "custom" and self.qb_injury_rate.value() > 0)

    def _qb_floor_ticks(self):
        """b81 qb34 (project rule): injuries above zero tick what the quarterback floor needs."""
        if not self._qb_injuries_above_zero() or self.console_memory() != 128:
            return
        for key in ("modern_injured_reserve", "franchise_economy", "practice_squad"):
            box = getattr(self, key + "_check", None)
            if box is not None and box.isEnabled() and not box.isChecked() and not self._installed(key):
                box.setChecked(True)

    def _qb_floor_need_changed(self, value):
        if value or self._preset_applying or not self._qb_injuries_above_zero() or self.console_memory() != 128:
            return
        self.qb_injury_mode.setCurrentIndex(self.qb_injury_mode.findData("retail"))
        self._qb_floor_message = ("Simulated injuries changed to Retail: injuries above 0 percent need modern "
                                  "injured reserve, the franchise economy and reserve save compatibility so a club is "
                                  "never left without a quarterback.")
        self._refresh()

    def _sim_qb_injury_dependency_changed(self, value):
        if (not value and not self._preset_applying and self.qb_injury_mode.currentData() in ("realistic", "custom")
                and self.console_memory() == 128):
            self.qb_injury_mode.setCurrentIndex(0)
            # b81 relrev m2: said, as the floor needs are (the mode change above cleared the message)
            self._qb_floor_message = ("Simulated injuries changed to Keep the source setting: Realistic and Custom need "
                                      "Simulated season realism and 128 MB memory (K128).")
            self._refresh()

    def _other_sim_qb_choice(self, *_):
        # An explicit choice still belongs to a full build when its value equals the default.
        self._sim_qb_other_choice = True

    def _edited_sim_qb_neighbor_spin(self, _value):
        if self.sender().hasFocus():
            self._other_sim_qb_choice()

    @staticmethod
    def _sim_qb_companion_choices(plan):
        values = plan.to_recipe()
        for name in ("sim_qb_injuries", "sim_qb_injury_rate", "qb_room", "cpu_trades", "sim_realism", "k128_memory", "name",
                     "author", "notes", "modern_injured_reserve", "franchise_economy",
                     "practice_squad"):  # b81 qb34: floor needs; b81 trades-all: the computer trades control
            values.pop(name, None)
        return values

    def _option(self, layout: QVBoxLayout, key: str, label: str, helper: str = "", *, badge: str = "",
                needs_image: bool = False, details: str = "") -> QCheckBox:
        """One change: a real check box, a helper line, a qualifier badge and an optional Details."""

        # What the row says comes from one table (option_texts): a plain name, at most two sentences, one quiet label
        # when nobody has seen it in the game yet, and the option's own long text behind Details.
        label, badge, helper, details = option_texts.row_text(key, label, helper, badge, details)
        row = QWidget()
        rl = QVBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 2)
        rl.setSpacing(1)
        head = QHBoxLayout()
        head.setSpacing(8)
        box = WrappingCheckBox(tab_title(label))
        box.setAccessibleDescription(helper)
        box.setToolTip(helper or details or label)
        head.addWidget(box)
        head.addStretch(1)
        rl.addLayout(head)
        # b779-ui3: the qualifier badge sat beside the check box, so a long check box label plus a long
        # badge set the row's minimum width (a 425 px label + a 200 px badge at 100%, nearly 1,000 px on
        # Windows). It now gets its own line and wraps; the badge still names every qualifier at a glance.
        badge_label = _Badge(badge_words(badge), row)
        badge_label.setObjectName("optionBadge")
        badge_label.setVisible(bool(badge))
        badge_row = QHBoxLayout()
        badge_row.setContentsMargins(30, 0, 0, 0)     # under the words of the check box
        badge_row.addWidget(badge_label)
        badge_row.addStretch(1)
        rl.addLayout(badge_row)
        helper_label = WrappedLabel(helper, row)
        helper_label.setObjectName("throwMuted")
        helper_label.setWordWrap(True)
        helper_label.setIndent(30)
        helper_label.setVisible(bool(helper))
        rl.addWidget(helper_label)
        if details:
            more = Details("Details")
            self._detail_labels[key] = more.add_text(details)
            more.setContentsMargins(30, 0, 0, 0)
            rl.addWidget(more)
        layout.addWidget(row)
        self._helpers[key] = helper_label
        self._badges[key] = badge_label
        self._static_badges[key] = badge_words(badge)
        if needs_image:
            self._needs_image.add(key)
        return box

    def _set_badge(self, key: str, text: str) -> None:
        text = option_texts.shown_badge(key, text)
        badge = self._badges.get(key)
        if badge is not None:
            badge.setText(text)
            badge.setVisible(bool(text))

    # ------------------------------------------------------------- state
    def begin_reading(self, source: Path | str) -> None:
        """The shell is inspecting the open disc; say so until the state arrives."""

        self._note_hand_changes()
        self._reading = True
        self._read_number += 1
        # A disc the modder opened themselves ends any build chain this page
        # was carrying: the next build starts from the file they just chose.
        self._source_is_last_build = False
        self._source_before_build = ""
        self._state_before_build = None
        self.source_field.setText(str(source))
        self.source_status.setText("Reading disc…")
        self._refresh()
        self._mark_start()

    def reading_failed(self, message: str) -> None:
        self._reading = False
        self.source_status.setText(plain_failure("read this disc", message))
        self._refresh()

    def _user_target(self) -> None:
        self._target_generated = False
        self._refresh()

    def suggest_target(self) -> None:
        """A distinct, non-existing copy name beside the source when no target was chosen (BS-09)."""

        source = self.source_field.text().strip()
        if not source or not tt.is_disc_image(source):
            return
        if self.target_field.text().strip() and not self._target_generated:
            return
        self.target_field.setText(suggest_copy_name(source, suffix="modded",
                                                    edition=console_memory.FILE_NAME_ENDING[self.console_memory()]))
        self._target_generated = True

    @staticmethod
    def _still_there(path: str) -> bool:
        try:
            return bool(path) and platform_compat.io_path(path).is_file()
        except OSError:  # an unreadable parent, a dead network share
            return False

    def _recover_missing_source(self) -> None:
        """Go back to the file this build chain started from when a copy is gone.

        The page hands each finished copy to the next build, so a modder who
        renames or moves that copy (a beta 72.1 tester renamed his, then "it
        refuses to let me build another") left the page starting from a name
        nothing was at any more. Build then raised the platform's own
        file-not-found naming a file he had never chosen.

        Nothing about the next disc needs the earlier one, so the page returns
        to the disc the chain started from -- the state it already read from
        it, with no second disc read on this thread -- and says so in the
        source line. The confirmation dialog names the source before every
        build, so the swap is never silent.
        """

        if not self._source_is_last_build:
            return
        missing = self.source_field.text().strip()
        if self._still_there(missing):
            return
        origin, state = self._source_before_build, self._state_before_build
        # Whatever happens next, the chain is over: the copy is not coming back.
        self._source_is_last_build = False
        self._source_before_build = ""
        self._state_before_build = None
        if not self._still_there(origin) or not isinstance(state, dict):
            return
        # Going back to the disc this chain started from is not a new choice by
        # the user: keep the changes they had already ticked for the next build.
        self._keep_selection_on_state = True
        try:
            self.apply_state(state)
        finally:
            self._keep_selection_on_state = False
        self.renew_start()
        self._target_generated = True
        self.target_field.setText("")
        self.suggest_target()
        self.source_status.setText(
            f"The last build's copy is no longer at {Path(missing).name}. "
            f"Building from {Path(origin).name} again.")

    def _project_source_path(self) -> str:
        """The disc the open texture project is bound to, or ``""``."""

        if not self._include_session_project():
            return ""
        return str(getattr(self._facade, "source_path", "") or "")

    def _point_at_the_next_source(self, target: str) -> None:
        """Point the page at what the next build has to start from.

        Normally that is the copy just written: stacking one more change onto
        the last disc is what a modder does next, and the target is cleared and
        suggested again so no build writes onto the file it is reading.

        It is not when a texture project is open. That build must start from
        the project's own source disc, which _build_operation requires, so
        handing it the copy turned the next Build into "Choose the open
        project's source disc to include its staged edits" until the modder
        re-opened their disc by hand. The page stays on the project's disc, and
        uses the state it already read from it rather than reading it again.
        """

        project = self._project_source_path()
        keep = (bool(project) and self._still_there(project)
                and isinstance(self._state_before_build, dict)
                and Path(project) != Path(target))
        if keep:
            self.apply_state(self._state_before_build)
            self.renew_start()
        else:
            # The copy is the modder's to rename or move, so the file this
            # chain began at is remembered and taken back up if the copy
            # leaves (see _recover_missing_source).
            self._source_is_last_build = True
        self._target_generated = True
        self.target_field.setText("")
        self.suggest_target()
        self.source_status.setText(
            (f"Built: {Path(target).name}. The next build starts from "
             f"{Path(project).name} again, with this project's edits. " if keep
             else f"Build source is now: {Path(target).name}. ") + self.source_status.text())

    def _missing_source_reason(self, source: str) -> str:
        """Why this source cannot be built from, in one sentence, or ``""``."""

        if self._still_there(source):
            return ""
        self._recover_missing_source()
        source = self.source_field.text().strip()
        if self._still_there(source):
            return ""
        return (f"That file is no longer at {source}. It was renamed, moved or deleted. "
                "Open the disc you want to build from (top right), then build again.")

    def apply_state(self, state: dict[str, object]) -> None:
        """Populate from mod_build.inspect output (also used by tests).

        The header hands this page a disc before its inspection finishes. A user who
        ticks changes while that read runs (a 6 GB surface image is not instant) must not
        lose them when the result arrives: the same disc keeps a ticked selection, while
        a newly opened disc starts clean. A change the finished read says is already
        installed is left off and named, never silently dropped (b778-bd2).
        """
        self._edition_notes_locked = False   # the disc read sets that box afresh; the 128 MB rule re-locks it if enabled

        boxes = self._boxes()
        toggles = set(self._toggle_boxes())
        checked_before = {key: box.isChecked() for key, box in boxes.items() if box in toggles}
        self._note_hand_changes()
        checked_before.update(dict.fromkeys(self._preset_waiting, True))
        self._preset_waiting = set()
        speed_before = self.speed_threshold_spin.value()  # b780-cv5
        previous_path = str((self._state or {}).get("path") or "")
        incoming_path = str(state.get("path") or "")
        same_disc = (bool(previous_path) and bool(incoming_path)
                     and platform_compat.paths_alias(previous_path, incoming_path))
        keep_selection = ((self._reading and (self._state is None or same_disc))
                          or self._keep_selection_on_state)
        if previous_path and not same_disc:
            self._v09_source_choices = None
            self._sim_qb_source_choices = None
            if not keep_selection:
                self._project_settings_restored = False
                self._sim_qb_other_choice = False
                self._sim_qb_authored = False
        softdrink_choices = self._softdrink_build_settings() if self.softdrink_project_field.text().strip() else None
        combo = self.screen_timing_combo
        if combo is not None and state.get("container") == "xiso" and (
                state.get("screen_timing_details", {}).get("level", "D") != combo.currentText()):
            details = mod_build.inspect_screen_timing(state["path"], combo.currentText())
            state = {**state, "screen_timing": details["status"], "screen_timing_details": details}
        self._state = state
        self._set_helper_note("depth_chart_rows", "")
        # Source inspection starts a new selection; installed choices are
        # projected from this disc, then saved project choices can be restored.
        # Every feature toggle is cleared here explicitly: throw used not to be
        # reset, so opening another disc silently carried the previous one's
        # throw option (and its plan) into the new build (b778-bd2).
        keep_locked = str(state.get("keep_washington_redskins")) == "applied"
        for box in self._toggle_boxes():
            if keep_locked and box is self.keep_washington_redskins_check:
                continue    # b81 W4: a kept-Redskins disc keeps its box ticked; no transient "Commanders" for listeners
            box.setChecked(False)
        if not keep_selection:
            self._memory_ticks.clear()  # b780-m64b: a new disc starts clean at 128 MB too
            self._lite_ticks.clear()
            self._my_career_home = mod_build.BuildPlan.my_career_home
        self._head_banks = {"player_heads_bank": "", "prospect_heads_bank": "", "main_menu_film": ""}  # b81: folders a pack or project brings
        self.speed_threshold_spin.blockSignals(True)  # b780-cv5: a new disc starts at 0, like the check boxes
        self.speed_threshold_spin.setValue(0)
        self.speed_threshold_spin.blockSignals(False)
        if not keep_selection:
            blocked = self.qb_injury_mode.blockSignals(True)
            self.qb_injury_mode.setCurrentIndex(0)
            self.qb_injury_mode.blockSignals(blocked)
            installed_qb = state.get("sim_qb_injury_settings") or {}
            blocked = self.qb_injury_rate.blockSignals(True)
            self.qb_injury_rate.setValue(installed_qb.get("custom_rate", mod_build.BuildPlan.sim_qb_injury_rate))
            self.qb_injury_rate.blockSignals(blocked)
            blocked = self.cpu_trades_mode.blockSignals(True)  # b81 trades-all: unnamed (it follows) on a new disc
            self.cpu_trades_mode.setCurrentIndex(0)
            self.cpu_trades_mode.blockSignals(blocked)
        # The two throw sub-options are not feature toggles; a new disc starts at their defaults.
        # With the throw option on they are kept: the arc by distance of a preset pressed before the disc, both on a second read.
        kept_throw = keep_selection and checked_before.get("throw")
        if not (kept_throw and previous_path):
            self.realistic_check.setChecked(True)
        if not kept_throw:
            self.arc_by_distance_check.setChecked(False)
        self.cpu_scrambles_level.blockSignals(True)
        self.cpu_scrambles_level.setCurrentIndex(self.cpu_scrambles_level.findData(
            "modern" if state.get("cpu_scrambles") == "applied" else "retail"))
        self.cpu_scrambles_level.blockSignals(False)
        self._reading = False
        self.source_field.setText(str(state.get("path", "")))
        is_image = state.get("container") == "xiso"
        source_caption, target_caption = source_captions(is_image)
        self.source_caption.setText(source_caption)
        self.target_caption.setText(target_caption)
        bits = []
        settings = state.get("throw")
        if isinstance(settings, tt.TuningSettings):
            bits.append(f"throw ceiling {settings.max_deep_yards:g} yd" + (", realistic flight" if settings.realistic_flight else "") + (", arc by distance" if getattr(settings, 'arc_by_distance', False) else ""))
        for key, label in (("catch_slider", "catch/INT sliders"), ("accel_ramp", "acceleration ramp"),
                           ("draft_ai", "draft AI"), ("returner_fix", "returner fix"), ("progression", "progression"), ("franchise_economy", "2026 franchise economy"), ("team_column", "TEAM column"), ("team_history", "team history"), ("career_stats", "career stats"), ("prospect_names", "prospect names"),
                           ("kick_rules", "kick rules"), ("kick_power", "kick power"), ("kickoff_alignment", "kickoff line-up"), ("dynamic_kickoff", "dynamic kickoff"), ("overtime", "overtime"), ("season_2026", "2026 season"), ("season_cap", "128-season franchise"), ("music_shuffle", "music shuffle"), ("practice_squad_screen", "Practice Squad screen"), ("abilities", "player abilities"), ("qb_spy", "QB spy"), ("guardian_cap", "guardian caps"), ("screen_timing", "screen timing"), ("xbe_space", "extra patch space"), ("kickoff_relocated", "kickoff in extra space"), ("position_row", "Position row"), ("probowl_order", "Pro Bowl order"), ("elbow_options", "elbow pad options"), ("the1wam_lineman_rating", "lineman rating adjustment"), ("xemu_display_list_fix", "xemu display-list fix"), ("resource_load_guard", "presentation allocation guard"), ("loader_wakeup_fix", "disc loader wake-up fix"), ("rb_rename", "RB rename"), ("name_keyboard", "player-name keyboard"), ("penalties", "penalties"), ("uniform_choice", "jersey choice"), ("team_sleeves", "team-coloured sleeves"), ("kick_laces", "kick laces"), ("punter_holder", "default holder"), ("franchise_practice", "Franchise practice"), ("practice_squad", "practice squads"), ("practice_reserves", "practice reserves"), ("depth_locks", "depth locks"), ("seven_on_seven", "7-on-7 practice"),
                           ("player_star", "star decal"), ("player_tags", "star tags"), ("roster_edits", "roster edits"), ("espn25_plan", "NFL Moments edits"), ("espn25_rosters", "historic rosters"),
                           ("edge_rename", "EDGE rename"), ("scheme_labels", "scheme labels"), ("position_pools", "one-pool positions"), ("depth_roles", "depth roles"), ("depth_chart_rows", "depth-chart rows"),
                           ("camera", "camera"), ("widescreen", "widescreen"),
                           ("scorebug", "ESPN scorebug")):
            bits.append(f"{label}: {state.get(key)}")
        # The disc's identity comes first: a repacked or pre-modded image decides whether Build
        # can work at all, and the user should read that before pressing the button, not after a
        # step refuses 40 minutes in.  Then what is already on the disc, in the same short words
        # the option list uses (BS-02).
        head = ("Disc read." if is_image else "Executable (default.xbe) read.")
        identity = str(state.get("disc_identity_line") or "")
        if identity:
            head += " " + identity.rstrip(".") + "."
        applied = [f"{label}: applied" for key, label in (
            ("catch_slider", "catch/INT sliders"), ("accel_ramp", "acceleration ramp"), ("draft_ai", "draft AI"),
            ("returner_fix", "returner fix"), ("progression", "progression"), ("franchise_economy", "2026 franchise economy"), ("team_column", "TEAM column"),
            ("team_history", "team history"), ("career_stats", "career stats"), ("prospect_names", "prospect names"),
            ("kick_rules", "kick rules"), ("kick_power", "kick power"), ("kickoff_alignment", "kickoff line-up"),
            ("dynamic_kickoff", "dynamic kickoff"), ("overtime", "overtime"), ("season_2026", "2026 season"), ("season_cap", "128-season franchise"), ("music_shuffle", "music shuffle"), ("practice_squad_screen", "Practice Squad screen"), ("abilities", "player abilities"), ("qb_spy", "QB spy"), ("guardian_cap", "guardian caps"), ("screen_timing", "screen timing"), ("xbe_space", "extra patch space"), ("kickoff_relocated", "kickoff in extra space"),
            ("position_row", "Position row"), ("probowl_order", "Pro Bowl order"),
            ("elbow_options", "elbow pad options"), ("the1wam_lineman_rating", "lineman rating adjustment"), ("xemu_display_list_fix", "xemu display-list fix"), ("resource_load_guard", "presentation allocation guard"), ("loader_wakeup_fix", "disc loader wake-up fix"), ("rb_rename", "RB rename"), ("name_keyboard", "player-name keyboard"), ("penalties", "penalties"),
            ("uniform_choice", "jersey choice"), ("team_sleeves", "team-coloured sleeves"), ("kick_laces", "kick laces"), ("punter_holder", "default holder"), ("franchise_practice", "Franchise practice"),
            ("practice_squad", "practice squads"), ("practice_reserves", "practice reserves"), ("depth_locks", "depth locks"), ("seven_on_seven", "7-on-7 practice"), ("player_star", "star decal"),
            ("player_tags", "star tags"),
            ("roster_edits", "roster edits"), ("edge_rename", "EDGE rename"), ("scheme_labels", "scheme labels"),
            ("position_pools", "one-pool positions"), ("depth_roles", "depth roles"), ("depth_chart_rows", "depth-chart rows"),
            ("camera", "camera"), ("widescreen", "widescreen"), ("scorebug", "ESPN scorebug"))
            if state.get(key) == "applied"]
        rebuild_only = rebuild_only_reason(state)   # b780 studio1 (Q69): on such a disc "needs update" would be an invitation
        needs = "rebuild from retail to update" if rebuild_only else "needs update"
        if state.get("depth_locks") == "legacy":   # fx1 (review pr68 #4): an older revision, upgraded in place
            applied.append(f"depth locks: older revision ({needs})")
        if state.get("draft_ai") == "legacy":      # b780 b1-draft: the beta-78/79 draft AI, upgraded in place
            applied.append(f"draft AI: older revision ({needs})")
        own = state.get("own_build_parts") or ()       # b81: nothing in the user's own finished build is an older revision
        for key, name in LEGACY_UPGRADE_KEYS.items():  # b780 studio1: upgraded in place too
            if state.get(key) == "legacy" and key not in own:
                applied.append(f"{name}: older revision ({needs})")
        for key, name in PREVIOUS_UPGRADE_KEYS.items():  # b780 n6: beta-79 installs, upgraded in place
            if state.get(key) == "previous" and key not in own:
                applied.append(f"{name}: older revision ({needs})")
        for key, name in PREVIOUS_REBUILD_KEYS.items():  # b780 n6: beta-79 installs a rebuild from retail updates
            if state.get(key) == "previous" and key not in own:
                version = "earlier" if key in PREVIOUS_MULTIPLE_RELEASES else "beta 79"
                applied.append(f"{name}: {version} revision (rebuild from retail to update)")
        foreign = [key.replace("_", " ") for key in mod_build.BuildPlan.__dataclass_fields__
                   if state.get(key) == "foreign"]
        settings = state.get("throw")
        if isinstance(settings, tt.TuningSettings) and settings.max_deep_yards != tt.RETAIL_MAX_DEEP_YARDS:
            applied.insert(0, f"throw ceiling {settings.max_deep_yards:g} yd: applied")
        parts = [head]
        if state.get("softdrink_release"):   # b81 owner pass W1: a label only; it changes no box
            parts.append(f"This is the released {state['softdrink_release']} disc.")
        parts.append("Already on this disc: " + ", ".join(applied) + "." if applied
                     else "No recognized patches found; everything the options list is original.")
        if rebuild_only == FINISHED_RELEASE_DISC:
            parts.append(rebuild_only)
        elif foreign or (build_choices.CAREER_CAMERA and rebuild_only == OTHER_VERSION_DISC
                       and not state.get("softdrink_release")):   # b81.2: v0.10's MyCareer
            # The whole image matched a released disc (the label above): its unreadable parts are that release's own work,
            # not something foreign. Any other disc, a tampered copy included, keeps the list.
            parts.append(RELEASED_DISC_FIXED_PARTS if state.get("softdrink_release")
                         else OTHER_VERSION_DISC if (state.get("my_career") == "foreign" and state.get("own_build_parts") is not None
                                                     or rebuild_only_reason(state) == OTHER_VERSION_DISC)
                         else OWN_BUILD_FIXED_PARTS if state.get("own_build_parts") is not None
                         else NOT_RECOGNIZED_SUMMARY + ", ".join(foreign) + ".")
        self.source_status.setText(" ".join(parts))
        self.source_status.setToolTip("Full read-back: " + "; ".join(bits))
        # a patch already applied cannot be re-applied; a foreign site disables the toggle; the
        # badge next to the row says which (never a ticked box pretending to mean "installed")
        def gate(box: QCheckBox, key: str, needs_image: bool = False, module: str | None = None) -> None:
            value = str(state.get(key))
            available = self._available.get(module or key, True)
            upgrade = key == "position_pools" and value == "needs_fix"
            # fx1 (review pr68 #4): revision 1/2 depth locks (b775/b776 discs) read "legacy"; the build upgrades them
            # in place (_apply_all accepts it), so the box is an upgrade like the position pools repair.
            locks_upgrade = key == "depth_locks" and value == "legacy"
            # b780 b1-draft: the beta-78/79 draft AI head reads "legacy"; the build upgrades it in place too.
            draft_upgrade = key == "draft_ai" and value == "legacy"
            # b780 n6: a beta-79 install (honors page, camera v7, K128) reads "previous"; the build upgrades it in place.
            previous_upgrade = key in PREVIOUS_UPGRADE_KEYS and value == "previous"
            legacy_upgrade = key in LEGACY_UPGRADE_KEYS and value == "legacy"  # b780 studio1
            # b780 studio1 (Q69): on a disc this release cannot build on, an in-place update is not an offer
            update_only = upgrade or locks_upgrade or draft_upgrade or previous_upgrade or legacy_upgrade
            v09_update = key in mod_build.V09_UPDATE_CHOICES and state.get("v09_standard_update")
            declined = bool(rebuild_only) and update_only and not v09_update
            box.setEnabled(available and (value == "retail" or (update_only and not declined))
                           and (is_image or not needs_image))
            if not (key == "keep_washington_redskins" and value == "applied"):
                # b81 W4: the kept-Redskins box stays ticked across a state refresh; a transient unticked step would
                # tell the Details label and the Text tab preview that Washington is converted
                box.setChecked(False)
            if not available:
                box.setToolTip("Not available in this release.")
                self._set_badge(key, "Not available in this release")
            elif declined:
                box.setToolTip("An older revision of this is installed. " + rebuild_only)
                self._set_badge(key, "Older revision: rebuild from retail")
            elif locks_upgrade:
                box.setToolTip("Depth chart locks from an older build are installed. Select to update them to this "
                               "release's revision (in place).")
                self._set_badge(key, "Needs update")
            elif draft_upgrade:
                box.setToolTip("Smarter Franchise drafts from an older build are installed. Select to update them to this "
                               "release's revision (in place): kickers and punters from round 5 and real draft class "
                               "position mixes.")
                self._set_badge(key, "Needs update")
            elif previous_upgrade:
                older = ("a v0.9 test build" if key == "coach_career_fix" and not build_choices.CAREER_WEATHER else
                         "an older build")  # b780 hunt6; b81.2: v0.9 to v0.10.1 carry an earlier revision of it too
                box.setToolTip(f"The {PREVIOUS_UPGRADE_KEYS[key]} from {older} is installed. Select to "
                               "update it to this release's revision (in place).")
                self._set_badge(key, "Needs update")
            elif legacy_upgrade:
                box.setToolTip(f"An older revision of {LEGACY_UPGRADE_KEYS[key]} is installed. Select to update it to this "
                               "release's revision (in place).")
                self._set_badge(key, "Needs update")
            elif upgrade:
                box.setToolTip("Position pools are installed, but the CPU lineup exhaustion repair is missing. Select to upgrade.")
                self._set_badge(key, "Needs CPU lineup fix")
            elif value == "applied":
                box.setToolTip("Already installed on this source.")
                self._set_badge(key, "Already installed")
            elif key in PREVIOUS_REBUILD_KEYS and value == "previous":
                version = "Earlier" if key in PREVIOUS_MULTIPLE_RELEASES else "Beta 79"
                box.setToolTip(f"The {version.lower()} {PREVIOUS_REBUILD_KEYS[key]} is installed on this source. This release cannot "
                               "update it in place; build from your retail game to get this release's version.")
                self._set_badge(key, version + " version: rebuild from retail")
            elif value == "foreign":
                box.setToolTip(KEEP_REDSKINS_FOREIGN_TIP if key == "keep_washington_redskins" else NOT_RECOGNIZED_TIP)
                self._set_badge(key, NOT_RECOGNIZED_BADGE)
            elif needs_image and not is_image:
                box.setToolTip("Full disc required (not a bare default.xbe).")
                self._set_badge(key, "Full disc required")
            else:
                box.setToolTip(box.accessibleDescription())
                self._set_badge(key, self._static_badges.get(key, ""))
        # J 12/11: the pack's first check (nfl2k5_hires_pack.validate_consumer_xbe) refuses a changed common or memory
        # consumer whatever families are chosen, so on such a disc (every Studio build: the always-on presentation
        # allocation guard rewrites the memory window) the box is off like any other foreign row. Other foreign readings
        # (a pilot texture or a family consumer) can still take a pack of other families, so they stay tickable.
        hires_details = state.get("hires_pack_details")
        hires_reason = str(hires_details.get("reason", "")) if isinstance(hires_details, Mapping) else ""
        hires_refused = (state.get("hires_pack") == "foreign"
                         and hires_reason.startswith(("Foreign common consumer", "Foreign memory consumer")))
        self._hires_disc_allows = bool(is_image and self._available.get("hires_pack", False) and not hires_refused)
        self.hires_pack_check.setEnabled(self._hires_disc_allows)
        self.hires_pack_check.setChecked(False)
        # J review (12/11): like gate(), start from the option's own words; a refused disc read earlier left the
        # "Not recognized" tooltip (_word_not_recognized) on a box a retail disc enables again
        self.hires_pack_check.setToolTip(self.hires_pack_check.accessibleDescription())
        hires_state = str(state.get("hires_pack", "requires image"))
        self._set_badge("hires_pack", {"retail": self._static_badges.get("hires_pack", ""), "requires image": "Full disc required",
                                       "applied": "Already installed"}.get(hires_state, hires_state))
        gate(self.catch_check, "catch_slider")
        gate(self.accel_check, "accel_ramp")
        for key in ("momentum", "momentum_contact", "defensive_try", "zone_drop_cap", "all_stadiums", "team_names_2026",
                    "coverage_slider", "scramble_tuning",
                    "music_shuffle", "practice_squad_screen", "abilities", "qb_spy",
                    "keep_washington_redskins",
                    *BUILD_KEYS):
            gate(getattr(self, key + "_check"), key, needs_image=True)
        if str(state.get("keep_washington_redskins")) == "applied":
            # b81 stream-redskins: this source already keeps the Redskins, so a rebuild from it keeps them too (the
            # box reads "Already installed" and stays disabled; tick it so plan() does not silently convert them).
            self.keep_washington_redskins_check.setChecked(True)
        gate(self.trim_intro_videos_check, "trim_intro_videos", needs_image=True)
        # b780 studio1: CPU ball carrier vision is the wider sideline taper of the carrier owner, which can only be chosen
        # when the owner is first written (nfl2k5_ball_carrier_ai.apply refuses the other taper on an installed one). The box
        # stayed tickable on a disc that already carries the owner and then met a dependency it could never satisfy.
        if state.get("cpu_ball_carriers") == "applied" and state.get("cpu_runner_vision") == "retail":
            box = self.cpu_runner_vision_check
            box.setEnabled(False)
            box.setChecked(False)
            box.setToolTip("CPU ball carriers are already installed on this disc with the normal sideline taper, and carrier "
                           "vision is the wider taper of the same patch, so it needs a disc built from your retail game.")
            self._set_badge("cpu_runner_vision", "Build from retail to add")
        # b76-i1: a source with a custom intro may take another movie, so retail or custom enables it
        custom_state = str(state.get("custom_intro"))
        custom_available = self._available.get("custom_intro", False)
        custom_ok = bool(is_image and custom_available and custom_state in ("retail", "custom"))
        for widget in (self.custom_intro_check, self.custom_intro_field, self.custom_intro_button):
            widget.setEnabled(custom_ok)
        self.custom_intro_check.setChecked(False)
        if custom_ok:
            self._set_badge("custom_intro", "EXPERIMENTAL / UNWITNESSED" if custom_state == "retail" else
                            "This disc already has its own intro video")
        elif not custom_available:
            self._set_badge("custom_intro", "Not available in this release")
        elif not is_image:
            self._set_badge("custom_intro", "Full disc required")
        else:
            self._set_badge("custom_intro", NOT_RECOGNIZED_BADGE + "; build again from your original game disc to change the intro")
        if custom_state == "custom" and str(state.get("trim_intro_videos")) == "foreign":
            # project rule 12/10: on a disc with a custom intro (the SOFTDRINK montage) the startup movies are not retail
            # because of that intro, which this Studio does recognise; say so instead of "Not recognized"
            self._set_badge("trim_intro_videos", "Custom intro video installed: the startup movies cannot be trimmed "
                                                 "on this disc")
            self.trim_intro_videos_check.setToolTip(
                "This disc has a custom intro video, so its startup movies are no longer the retail ones and cannot be "
                "trimmed. Build again from a dump of your own retail disc to trim them instead.")
        gate(self.flatter_deep_ball_check, "flatter_deep_ball")
        gate(self.chop_block_toggle_check, "chop_block_toggle")
        gate(self.draft_check, "draft_ai")
        gate(self.returner_check, "returner_fix")
        gate(self.progression_check, "progression")
        gate(self.franchise_economy_check, "franchise_economy")
        gate(self.team_column_check, "team_column")
        gate(self.team_history_check, "team_history", needs_image=True)
        gate(self.career_stats_check, "career_stats", needs_image=True)
        gate(self.honors_history_check, "honors_history", needs_image=True)
        gate(self.prospect_names_check, "prospect_names", needs_image=True)
        # an already-edited roster can take more edits: gate on availability and the container only
        self.roster_edits_check.setEnabled(self._available.get("roster_edits", True) and is_image)
        self.roster_edits_check.setChecked(False)
        self.roster_edits_check.setToolTip(self.roster_edits_check.accessibleDescription() if is_image else "Full disc required (not a bare default.xbe).")
        self._set_badge("roster_edits", "" if is_image else "Full disc required")
        # the Anniversary plan is a source-specific resource plan: only an image with the fixed retail
        # scenario / historic-roster layout can take it (the plan itself is checked when chosen and at build)
        climate_ok = bool(is_image and self._available.get("weather_plan", False)
                          and state.get("weather_plan") == "available")
        self.weather_plan_check.setEnabled(climate_ok)
        self.weather_plan_check.setChecked(False)
        self.weather_editor_button.setEnabled(climate_ok)
        self.weather_plan_button.setEnabled(climate_ok)
        self.weather_plan_field.setEnabled(climate_ok)
        self._set_badge("weather_plan", "EXPERIMENTAL / UNWITNESSED" if climate_ok else
                        "Choose a supported USA disc; climate table unavailable")
        haze_state = state.get("weather_haze")
        haze_ok = bool(self._available.get("weather_haze", False) and haze_state in ("retail", "applied"))
        self.weather_haze_check.setEnabled(haze_ok)
        self.weather_haze_check.setChecked(haze_ok and haze_state == "applied")
        self._set_badge("weather_haze", "EXPERIMENTAL / UNWITNESSED" if haze_ok else
                        "Haze reader unavailable; choose a supported USA source")
        kern_state = state.get("number_kerning")  # b76-k2
        kern_ok = bool(self._available.get("number_kerning", False) and kern_state in ("retail", "applied"))
        self.number_kerning_check.setEnabled(kern_ok)
        self.number_kerning_check.setChecked(kern_ok and kern_state == "applied")
        self._set_badge("number_kerning", "EXPERIMENTAL / UNWITNESSED" if kern_ok else
                        "Number binder unavailable; choose a supported USA source")
        modern_state = state.get("modern_color")
        modern_ok = bool(self._available.get("modern_color", False) and is_image and modern_state in ("retail", "applied", "applied (custom)"))
        self.modern_color_check.setEnabled(modern_ok)
        self.modern_color_check.setChecked(modern_ok and modern_state in ("applied", "applied (custom)"))
        if modern_ok and state.get("modern_color_settings"):
            self.colour_lighting.set_settings(state["modern_color_settings"])
        self._set_badge("modern_color", "EXPERIMENTAL / UNWITNESSED" if modern_ok else
                        "Needs a supported USA disc image; light rigs unavailable")
        arrowhead_state = state.get("modern_arrowhead")
        arrowhead_ok = bool(self._available.get("modern_arrowhead", False) and is_image and arrowhead_state == "retail")
        arrowhead_done = bool(self._available.get("modern_arrowhead", False) and is_image and arrowhead_state == "applied")
        self.modern_arrowhead_check.setEnabled(arrowhead_ok)
        self.modern_arrowhead_check.setChecked(arrowhead_done)
        self._set_badge("modern_arrowhead", "EXPERIMENTAL / UNWITNESSED" if arrowhead_ok else
                        "Already in this source (Off cannot restore it)" if arrowhead_done else
                        "Needs a supported USA disc image; Arrowhead packages unavailable")
        metlife_state = state.get("modern_metlife")
        metlife_ok = bool(self._available.get("modern_metlife", False) and is_image and metlife_state == "retail")
        metlife_done = bool(self._available.get("modern_metlife", False) and is_image and metlife_state == "applied")
        self.modern_metlife_check.setEnabled(metlife_ok)
        self.modern_metlife_check.setChecked(metlife_done)
        self._set_badge("modern_metlife", "EXPERIMENTAL / UNWITNESSED" if metlife_ok else
                        "Already in this source (Off cannot restore it)" if metlife_done else
                        "Needs a supported USA disc image; Giants and Jets packages unavailable")
        venues_state = state.get("modern_venues_2026")  # b76-u4
        venues_ok = bool(self._available.get("modern_venues_2026", False) and is_image and venues_state == "retail")
        venues_done = bool(self._available.get("modern_venues_2026", False) and is_image and venues_state == "applied")
        for widget in (self.modern_venues_check, self.modern_venues_field, self.modern_venues_button):
            widget.setEnabled(venues_ok)
        self.modern_venues_check.setChecked(venues_done)
        self._set_badge("modern_venues_2026", "EXPERIMENTAL / UNWITNESSED" if venues_ok else
                        "Already in this source (Off cannot restore it)" if venues_done else
                        "Needs a supported USA disc image; home stadium packages unavailable")
        model_state = state.get("modern_metlife_model")
        model_ok = bool(self._available.get("modern_metlife_model", False) and is_image
                        and model_state in ("retail", "skin"))
        model_done = bool(self._available.get("modern_metlife_model", False) and is_image and model_state == "applied")
        self.modern_metlife_model_check.setEnabled(model_ok)
        self.modern_metlife_model_check.setChecked(model_done)
        self._set_badge("modern_metlife_model", "EXPERIMENTAL / UNWITNESSED" if model_ok else
                        "Already in this source (Off cannot restore it)" if model_done else
                        "Needs a supported USA disc image; Giants and Jets packages unavailable")
        sofi_state = state.get("modern_sofi")  # b76-u6
        sofi_ok = bool(self._available.get("modern_sofi", False) and is_image and sofi_state == "retail")
        sofi_done = bool(self._available.get("modern_sofi", False) and is_image and sofi_state == "applied")
        self.modern_sofi_check.setEnabled(sofi_ok)
        self.modern_sofi_check.setChecked(sofi_done)
        self._set_badge("modern_sofi", "EXPERIMENTAL / UNWITNESSED" if sofi_ok else
                        "Already in this source (Off cannot restore it)" if sofi_done else
                        "Needs a supported USA disc image; Rams and Chargers packages unavailable")
        highmark_state = state.get("modern_highmark")  # b76-st
        highmark_ok = bool(self._available.get("modern_highmark", False) and is_image and highmark_state == "retail")
        highmark_done = bool(self._available.get("modern_highmark", False) and is_image and highmark_state == "applied")
        self.modern_highmark_check.setEnabled(highmark_ok)
        self.modern_highmark_check.setChecked(highmark_done)
        self._set_badge("modern_highmark", "EXPERIMENTAL / UNWITNESSED" if highmark_ok else
                        "Already in this source (Off cannot restore it)" if highmark_done else
                        "Needs a supported USA disc image; Bills packages unavailable")
        att_state = state.get("modern_att")  # b76-st2
        att_ok = bool(self._available.get("modern_att", False) and is_image and att_state == "retail")
        att_done = bool(self._available.get("modern_att", False) and is_image and att_state == "applied")
        self.modern_att_check.setEnabled(att_ok)
        self.modern_att_check.setChecked(att_done)
        self._set_badge("modern_att", "EXPERIMENTAL / UNWITNESSED" if att_ok else
                        "Already in this source (Off cannot restore it)" if att_done else
                        "Needs a supported USA disc image; Cowboys packages unavailable")
        levis_state = state.get("modern_levis")  # b76-st2
        levis_ok = bool(self._available.get("modern_levis", False) and is_image and levis_state == "retail")
        levis_done = bool(self._available.get("modern_levis", False) and is_image and levis_state == "applied")
        self.modern_levis_check.setEnabled(levis_ok)
        self.modern_levis_check.setChecked(levis_done)
        self._set_badge("modern_levis", "EXPERIMENTAL / UNWITNESSED" if levis_ok else
                        "Already in this source (Off cannot restore it)" if levis_done else
                        "Needs a supported USA disc image; 49ers packages unavailable")
        allegiant_state = state.get("modern_allegiant")  # b76-st2
        allegiant_ok = bool(self._available.get("modern_allegiant", False) and is_image and allegiant_state == "retail")
        allegiant_done = bool(self._available.get("modern_allegiant", False) and is_image and allegiant_state == "applied")
        self.modern_allegiant_check.setEnabled(allegiant_ok)
        self.modern_allegiant_check.setChecked(allegiant_done)
        self._set_badge("modern_allegiant", "EXPERIMENTAL / UNWITNESSED" if allegiant_ok else
                        "Already in this source (Off cannot restore it)" if allegiant_done else
                        "Needs a supported USA disc image; Raiders packages unavailable")
        mercedes_benz_state = state.get("modern_mercedes_benz")  # b76-st2
        mercedes_benz_ok = bool(self._available.get("modern_mercedes_benz", False) and is_image and mercedes_benz_state == "retail")
        mercedes_benz_done = bool(self._available.get("modern_mercedes_benz", False) and is_image and mercedes_benz_state == "applied")
        self.modern_mercedes_benz_check.setEnabled(mercedes_benz_ok)
        self.modern_mercedes_benz_check.setChecked(mercedes_benz_done)
        self._set_badge("modern_mercedes_benz", "EXPERIMENTAL / UNWITNESSED" if mercedes_benz_ok else
                        "Already in this source (Off cannot restore it)" if mercedes_benz_done else
                        "Needs a supported USA disc image; Falcons packages unavailable")
        usbank_state = state.get("modern_usbank")  # b76-st3
        usbank_ok = bool(self._available.get("modern_usbank", False) and is_image and usbank_state == "retail")
        usbank_done = bool(self._available.get("modern_usbank", False) and is_image and usbank_state == "applied")
        self.modern_usbank_check.setEnabled(usbank_ok)
        self.modern_usbank_check.setChecked(usbank_done)
        self._set_badge("modern_usbank", "EXPERIMENTAL / UNWITNESSED" if usbank_ok else
                        "Already in this source (Off cannot restore it)" if usbank_done else
                        "Needs a supported USA disc image; Vikings packages unavailable")
        lucas_state = state.get("modern_lucas_oil")  # b76-st3
        lucas_ok = bool(self._available.get("modern_lucas_oil", False) and is_image and lucas_state == "retail")
        lucas_done = bool(self._available.get("modern_lucas_oil", False) and is_image and lucas_state == "applied")
        self.modern_lucas_oil_check.setEnabled(lucas_ok)
        self.modern_lucas_oil_check.setChecked(lucas_done)
        self._set_badge("modern_lucas_oil", "EXPERIMENTAL / UNWITNESSED" if lucas_ok else
                        "Already in this source (Off cannot restore it)" if lucas_done else
                        "Needs a supported USA disc image; Colts packages unavailable")
        sf_state = state.get("modern_state_farm")  # b76-st3
        sf_ok = bool(self._available.get("modern_state_farm", False) and is_image and sf_state == "retail")
        sf_done = bool(self._available.get("modern_state_farm", False) and is_image and sf_state == "applied")
        self.modern_state_farm_check.setEnabled(sf_ok)
        self.modern_state_farm_check.setChecked(sf_done)
        self._set_badge("modern_state_farm", "EXPERIMENTAL / UNWITNESSED" if sf_ok else
                        "Already in this source (Off cannot restore it)" if sf_done else
                        "Needs a supported USA disc image; Cardinals packages unavailable")
        hrk_state = state.get("modern_hard_rock")  # b76-st4
        hrk_ok = bool(self._available.get("modern_hard_rock", False) and is_image and hrk_state == "retail")
        hrk_done = bool(self._available.get("modern_hard_rock", False) and is_image and hrk_state == "applied")
        self.modern_hard_rock_check.setEnabled(hrk_ok)
        self.modern_hard_rock_check.setChecked(hrk_done)
        self._set_badge("modern_hard_rock", "EXPERIMENTAL / UNWITNESSED" if hrk_ok else
                        "Already in this source (Off cannot restore it)" if hrk_done else
                        "Needs a supported USA disc image; Dolphins packages unavailable")
        gil_state = state.get("modern_gillette")  # b76-st4
        gil_ok = bool(self._available.get("modern_gillette", False) and is_image and gil_state == "retail")
        gil_done = bool(self._available.get("modern_gillette", False) and is_image and gil_state == "applied")
        self.modern_gillette_check.setEnabled(gil_ok)
        self.modern_gillette_check.setChecked(gil_done)
        self._set_badge("modern_gillette", "EXPERIMENTAL / UNWITNESSED" if gil_ok else
                        "Already in this source (Off cannot restore it)" if gil_done else
                        "Needs a supported USA disc image; Patriots packages unavailable")
        lam_state = state.get("modern_lambeau")  # b76-st4
        lam_ok = bool(self._available.get("modern_lambeau", False) and is_image and lam_state == "retail")
        lam_done = bool(self._available.get("modern_lambeau", False) and is_image and lam_state == "applied")
        self.modern_lambeau_check.setEnabled(lam_ok)
        self.modern_lambeau_check.setChecked(lam_done)
        self._set_badge("modern_lambeau", "EXPERIMENTAL / UNWITNESSED" if lam_ok else
                        "Already in this source (Off cannot restore it)" if lam_done else
                        "Needs a supported USA disc image; Packers packages unavailable")
        evb_state = state.get("modern_everbank")  # b76-st4
        evb_ok = bool(self._available.get("modern_everbank", False) and is_image and evb_state == "retail")
        evb_done = bool(self._available.get("modern_everbank", False) and is_image and evb_state == "applied")
        self.modern_everbank_check.setEnabled(evb_ok)
        self.modern_everbank_check.setChecked(evb_done)
        self._set_badge("modern_everbank", "EXPERIMENTAL / UNWITNESSED" if evb_ok else
                        "Already in this source (Off cannot restore it)" if evb_done else
                        "Needs a supported USA disc image; Jaguars packages unavailable")
        evc_state = state.get("modern_everbank_construction")  # b76-st4: retail, on, off, mixed or foreign
        self.modern_everbank_construction_check.setEnabled(evb_ok)
        self.modern_everbank_construction_check.setChecked(evc_state == "on" if evb_done else
                                                          bool(evb_ok and self.modern_everbank_check.isChecked()))
        self._set_badge("modern_everbank_construction", "EXPERIMENTAL / UNWITNESSED" if evb_ok else
                        "Already in this source (Off cannot restore it)" if evb_done else
                        "Needs a supported USA disc image; Jaguars packages unavailable")
        bk_state = state.get("modern_board_kit")  # b76-st5
        # "partial" (b77 e4): some stadiums take the boards and some stay as they are (a stadium Modern Arrowhead or
        # another tool changed, or one that already has them); the build says which, instead of refusing the disc
        bk_ok = bool(self._available.get("modern_board_kit", False) and is_image and bk_state in ("retail", "partial"))
        bk_done = bool(self._available.get("modern_board_kit", False) and is_image and bk_state == "applied")
        bk_skips = [str(name) for name in (state.get("modern_board_kit_skips") or ())]
        bk_note = ""
        if bk_skips and (bk_ok or bk_done):
            bk_note = ("; leaves " + ", ".join(bk_skips) + " as it is" if len(bk_skips) <= 2
                       else f"; leaves {len(bk_skips)} stadiums as they are")
        self.modern_board_kit_check.setEnabled(bk_ok)
        self.modern_board_kit_check.setChecked(bk_done)
        bk_modified = bool(self._available.get("modern_board_kit", False) and is_image and bk_state == "foreign")
        self._set_badge("modern_board_kit", "EXPERIMENTAL / UNWITNESSED" if bk_ok else
                        "Already in this source (Off cannot restore it)" if bk_done else
                        "Every stadium scene in this image is modified; choose your unmodified USA retail image"
                        if bk_modified else
                        "Needs a supported USA disc image; the stadium packages unavailable")
        badge = self._badges.get("modern_board_kit")
        if bk_note and badge is not None:
            badge.setText(badge.text() + bk_note if badge.text() else bk_note[2:3].upper() + bk_note[3:])
            badge.setVisible(True)
        practice_state = state.get("modern_practice_field")  # b76-pf
        practice_ok = bool(self._available.get("modern_practice_field", False) and is_image and practice_state == "retail")
        practice_done = bool(self._available.get("modern_practice_field", False) and is_image
                             and practice_state == "applied")
        self.modern_practice_field_check.setEnabled(practice_ok)
        self.modern_practice_field_check.setChecked(practice_done)
        self._set_badge("modern_practice_field", "EXPERIMENTAL / UNWITNESSED" if practice_ok else
                        "Already in this source (Off cannot restore it)" if practice_done else
                        "Needs a supported USA disc image; practice field packages unavailable")
        logo_state = state.get("modern_practice_field_team_logo")  # b76-pf P1: the executable's eighth swap pair
        logo_available = bool(self._available.get("modern_practice_field_team_logo", False) and is_image)
        logo_ok = logo_available and logo_state == "retail" and practice_state == "retail"
        logo_done = logo_available and logo_state == "applied"
        self.modern_practice_field_team_logo_check.setEnabled(logo_ok)
        self.modern_practice_field_team_logo_check.setChecked(logo_done)
        self._set_badge("modern_practice_field_team_logo", "EXPERIMENTAL / UNWITNESSED" if logo_ok else
                        "Already in this source (Off cannot restore it)" if logo_done else
                        "Needs a supported USA disc image with the retail practice field")
        surfaces_state = state.get("modern_surfaces")  # b76-tf
        surfaces_ok = bool(self._available.get("modern_surfaces", False) and is_image and surfaces_state == "retail")
        surfaces_done = bool(self._available.get("modern_surfaces", False) and is_image and surfaces_state == "applied")
        self.modern_surfaces_check.setEnabled(surfaces_ok)
        self.modern_surfaces_check.setChecked(surfaces_done)
        self._set_badge("modern_surfaces", "EXPERIMENTAL / UNWITNESSED" if surfaces_ok else
                        "Already in this source (Off cannot restore it)" if surfaces_done else
                        "Needs a supported USA disc image with the retail home-venue fields")
        helmets_state = state.get("modern_helmets")  # b76-hm
        helmets_ok = bool(self._available.get("modern_helmets", False) and is_image and helmets_state == "retail")
        helmets_done = bool(self._available.get("modern_helmets", False) and is_image and helmets_state == "applied")
        self.modern_helmets_check.setEnabled(helmets_ok)
        self.modern_helmets_check.setChecked(helmets_done)
        self._set_badge("modern_helmets", "EXPERIMENTAL / UNWITNESSED" if helmets_ok else
                        "Already in this source (Off cannot restore it)" if helmets_done else
                        "Needs a supported USA disc image; player models unavailable")
        from mod_editor.core import nfl2k5_espn_marks, nfl2k5_espn_wipes_boards
        marks_state = state.get("espn_marks_2026")
        marks_ok = bool(self._available.get("espn_marks_2026", False) and is_image and marks_state == "retail")
        marks_done = bool(self._available.get("espn_marks_2026", False) and is_image and marks_state == "applied")
        self.espn_marks_check.setEnabled(marks_ok)
        self.espn_marks_check.setChecked(marks_done)
        self._set_badge("espn_marks_2026", "EXPERIMENTAL / UNWITNESSED" if marks_ok else
                        "Already in this source (Off cannot restore it)" if marks_done else
                        nfl2k5_espn_marks.availability_reason() or
                        "Needs a supported USA disc image with the retail GAMEDATA marks")
        # b76-p2: ESPN 2026 wipes and boards
        wipes_state = state.get("espn_wipes_boards_2026")
        wipes_ok = bool(self._available.get("espn_wipes_boards_2026", False) and is_image and wipes_state == "retail")
        wipes_done = bool(self._available.get("espn_wipes_boards_2026", False) and is_image and wipes_state == "applied")
        self.espn_wipes_boards_check.setEnabled(wipes_ok)
        self.espn_wipes_boards_check.setChecked(wipes_done)
        self._set_badge("espn_wipes_boards_2026", "EXPERIMENTAL / UNWITNESSED" if wipes_ok else
                        "Already in this source (Off cannot restore it)" if wipes_done else
                        nfl2k5_espn_wipes_boards.availability_reason() or
                        "Needs a supported USA disc image with the retail wipes and boards")
        # b76-km: the 2026 kick meter
        kick_state = state.get("kick_meter_2026")
        kick_ok = bool(self._available.get("kick_meter_2026", False) and is_image and kick_state == "retail")
        kick_done = bool(self._available.get("kick_meter_2026", False) and is_image and kick_state == "applied")
        self.kick_meter_check.setEnabled(kick_ok)
        self.kick_meter_check.setChecked(kick_done)
        self._set_badge("kick_meter_2026", "EXPERIMENTAL / UNWITNESSED" if kick_ok else
                        "Already in this source (Off cannot restore it)" if kick_done else
                        "This disc has the new kick meter. For this older one, build again from your original disc"
                        if kick_state not in (None, "retail") and state.get("player_marker_look") == "applied" else
                        "Needs a supported USA disc image with the retail kick meter")
        # b77-v1: modern goalposts
        goal_state = state.get("modern_goalposts")
        goal_ok = bool(self._available.get("modern_goalposts", False) and is_image and goal_state == "retail")
        goal_done = bool(self._available.get("modern_goalposts", False) and is_image and goal_state == "applied")
        self.modern_goalposts_check.setEnabled(goal_ok)
        self.modern_goalposts_check.setChecked(goal_done)
        self._set_badge("modern_goalposts", "EXPERIMENTAL / UNWITNESSED" if goal_ok else
                        "Already in this source (Off cannot restore it)" if goal_done else
                        "Needs a supported USA disc image with the retail goalposts")
        # b77-co1: 2026 head coaches
        coach_state = state.get("modern_coaches")
        coach_ok = bool(self._available.get("modern_coaches", False) and is_image and coach_state in ("retail", "mixed"))
        coach_done = bool(self._available.get("modern_coaches", False) and is_image and coach_state == "applied")
        self.modern_coaches_check.setEnabled(coach_ok)
        self.modern_coaches_check.setChecked(coach_done)
        self._set_badge("modern_coaches", "EXPERIMENTAL / UNWITNESSED" if coach_ok else
                        "Already in this source (Off cannot restore it)" if coach_done else
                        "Needs a supported USA disc image with the retail coach models")
        # b775-hs1: hair styles
        hair_state = state.get("hair_styles")
        hair_ok = bool(self._available.get("hair_styles", False) and is_image and hair_state == "retail")
        hair_done = bool(self._available.get("hair_styles", False) and is_image and hair_state == "applied")
        self.hair_styles_check.setEnabled(hair_ok)
        self.hair_styles_check.setChecked(hair_done)
        self._set_badge("hair_styles", "EXPERIMENTAL / UNWITNESSED" if hair_ok else
                        "Already in this source (Off cannot restore it)" if hair_done else
                        "Needs a supported USA disc image with the retail player models")
        # b81 helmet-sides: the Chargers' side numbers (needs the hair styles growth)
        sides_state = state.get("helmet_side_numbers")
        sides_ok = bool(self._available.get("helmet_side_numbers", False) and is_image and sides_state == "retail")
        sides_done = bool(self._available.get("helmet_side_numbers", False) and is_image and sides_state == "applied")
        self.helmet_side_numbers_check.setEnabled(sides_ok)
        self.helmet_side_numbers_check.setChecked(sides_done)
        self._set_badge("helmet_side_numbers", "EXPERIMENTAL / UNWITNESSED (needs Hair styles)" if sides_ok else
                        "Already in this source (Off cannot restore it)" if sides_done else
                        "Needs a supported USA disc image")
        # b81 helmets: Guardian Caps go in together with Hair styles, so both must still be retail in the source
        caps_state = state.get("guardian_caps_2026")
        caps_here = bool(self._available.get("guardian_caps_2026", False) and is_image)
        caps_ok = caps_here and caps_state == "retail" and hair_ok
        caps_done = caps_here and caps_state == "applied"
        self.guardian_caps_2026_check.setEnabled(caps_ok)
        self.guardian_caps_2026_check.setChecked(caps_done)
        self._set_badge("guardian_caps_2026", "EXPERIMENTAL / UNWITNESSED (needs Hair styles)" if caps_ok else
                        "Already in this source (Off cannot restore it)" if caps_done else
                        "Needs a source without Hair styles: use your original disc" if caps_here and hair_done else
                        "Needs a supported USA disc image")
        # b81: the Super Bowl patches, by the same rule
        bowl_state = state.get("super_bowl_patches")
        bowl_here = bool(self._available.get("super_bowl_patches", False) and is_image)
        bowl_ok = bowl_here and bowl_state == "retail" and hair_ok
        bowl_done = bowl_here and bowl_state == "applied"
        self.super_bowl_patches_check.setEnabled(bowl_ok)
        self.super_bowl_patches_check.setChecked(bowl_done)
        self._set_badge("super_bowl_patches", "EXPERIMENTAL / UNWITNESSED (needs Hair styles)" if bowl_ok else
                        "Already in this source (Off cannot restore it)" if bowl_done else
                        "Needs a source without Hair styles: use your original disc" if bowl_here and hair_done else
                        "Needs a supported USA disc image")
        for key, box in (("rain_snow", self.rain_snow_check), ("snow_ground", self.snow_ground_check)):  # b81 weather
            weather_ok = bool(self._available.get(key, False) and state.get(key) == "retail")
            weather_done = bool(self._available.get(key, False) and state.get(key) == "applied")
            box.setEnabled(weather_ok)
            box.setChecked(weather_done)
            self._set_badge(key, "EXPERIMENTAL / UNWITNESSED" if weather_ok else
                            "Already in this source (Off cannot restore it)" if weather_done else
                            "Needs a supported USA disc or executable")
        # b77-fr1: 2026 fans
        fan_state = state.get("modern_fans")
        fan_ok = bool(self._available.get("modern_fans", False) and is_image and fan_state in ("retail", "mixed"))
        fan_done = bool(self._available.get("modern_fans", False) and is_image and fan_state == "applied")
        self.modern_fans_check.setEnabled(fan_ok)
        self.modern_fans_check.setChecked(fan_done)
        self._set_badge("modern_fans", "EXPERIMENTAL / UNWITNESSED" if fan_ok else
                        "Already in this source (Off cannot restore it)" if fan_done else
                        "Needs a supported USA disc image with the retail crowd texture sets")
        # b77-rf1: 2025-26 officials
        official_state = state.get("modern_officials")
        official_ok = bool(self._available.get("modern_officials", False) and is_image
                           and official_state in ("retail", "mixed"))
        official_done = bool(self._available.get("modern_officials", False) and is_image and official_state == "applied")
        self.modern_officials_check.setEnabled(official_ok)
        self.modern_officials_check.setChecked(official_done)
        self._set_badge("modern_officials", "EXPERIMENTAL / UNWITNESSED" if official_ok else
                        "Already in this source (Off cannot restore it)" if official_done else
                        "Needs a supported USA disc image with the retail referee model")
        # b81 GAPS 67: today's NFL shield on the title screen
        shield_state = state.get("title_shield_2026")
        shield_have = bool(self._available.get("title_shield_2026", False) and is_image)
        shield_ok = shield_have and shield_state in ("retail", "mixed")
        shield_done = shield_have and shield_state == "applied"
        self.title_shield_2026_check.setEnabled(shield_ok)
        self.title_shield_2026_check.setChecked(shield_done)
        self._set_badge("title_shield_2026", "EXPERIMENTAL / UNWITNESSED" if shield_ok else
                        "Already in this source (Off cannot restore it)" if shield_done else
                        "Needs a supported USA disc image with the retail title pictures")
        # b81: the SOFTDRINK 2K28 start screen
        start_state = state.get("start_screen_2028")
        start_have = bool(self._available.get("start_screen_2028", False) and is_image)
        start_ok = start_have and start_state in ("retail", "mixed")
        start_done = start_have and start_state == "applied"
        self.start_screen_2028_check.setEnabled(start_ok)
        self.start_screen_2028_check.setChecked(start_done)
        self._set_badge("start_screen_2028", "EXPERIMENTAL / UNWITNESSED" if start_ok else
                        "Already in this source (Off cannot restore it)" if start_done else
                        "Needs a supported USA disc image with the retail title pictures")
        espn_state = str(state.get("espn25_plan"))
        espn_available = self._available.get("espn25_plan", True)
        self.espn25_plan_check.setEnabled(espn_available and is_image and espn_state == "available")
        self.espn25_plan_check.setChecked(False)
        if not espn_available:
            self.espn25_plan_check.setToolTip("Not available in this release.")
            self._set_badge("espn25_plan", "Not available in this release")
        elif not is_image:
            self.espn25_plan_check.setToolTip("Full disc required (not a bare default.xbe).")
            self._set_badge("espn25_plan", "Full disc required")
        elif espn_state != "available":
            self.espn25_plan_check.setToolTip("Not recognized by this Studio: the NFL Moments scenarios or historic rosters "
                                              "on this disc are not the fixed retail layout, so a saved plan can't be "
                                              "applied here. Kept as they are; rebuild from your retail disc to change them.")
            self._set_badge("espn25_plan", NOT_RECOGNIZED_BADGE)
        else:
            self.espn25_plan_check.setToolTip(self.espn25_plan_check.accessibleDescription())
            self._set_badge("espn25_plan", self._static_badges.get("espn25_plan", ""))
        gate(self.kick_rules_check, "kick_rules")
        gate(self.kick_power_check, "kick_power", module="kick_rules")
        gate(self.kickoff_alignment_check, "kickoff_alignment", needs_image=True)
        gate(self.dynamic_kickoff_check, "dynamic_kickoff", needs_image=True)
        gate(self.season_check, "season_2026", needs_image=True)
        gate(self.season_cap_check, "season_cap")
        gate(self.xbe_space_check, "xbe_space", needs_image=True)
        gate(self.kickoff_relocated_check, "kickoff_relocated", needs_image=True)
        gate(self.overtime_check, "overtime")
        gate(self.position_row_check, "position_row")
        gate(self.probowl_order_check, "probowl_order")
        gate(self.elbow_options_check, "elbow_options")
        gate(self.the1wam_lineman_rating_check, "the1wam_lineman_rating")
        gate(self.xemu_display_list_fix_check, "xemu_display_list_fix")
        gate(self.resource_load_guard_check, "resource_load_guard")
        gate(self.loader_wakeup_fix_check, "loader_wakeup_fix")
        gate(self.rb_rename_check, "rb_rename")
        gate(self.trophy_room_check, "trophy_room")
        gate(self.name_keyboard_check, "name_keyboard")
        gate(self.penalties_check, "penalties")
        gate(self.uniform_choice_check, "uniform_choice")
        gate(self.team_sleeves_check, "team_sleeves", needs_image=True)
        if state.get("uniform_choice") == "applied":
            installed_form = state.get("uniform_choice_mode")
            self.uniform_choice_mode.setCurrentIndex(
                self.uniform_choice_mode.findData(installed_form))
        else:
            self.uniform_choice_mode.setCurrentIndex(
                self.uniform_choice_mode.findData("choice"))
        self.uniform_choice_mode.setEnabled(
            self.uniform_choice_check.isEnabled() and self.uniform_choice_check.isChecked())
        finish_state = str(state.get("helmet_finish"))
        finish_available = self._available.get("helmet_finish", False)
        finish_enabled = finish_available and finish_state in ("retail", "applied")
        self.helmet_finish_check.setEnabled(finish_enabled)
        self.helmet_finish_combo.setEnabled(finish_enabled)
        self.helmet_finish_check.setChecked(finish_state == "applied")
        self.helmet_finish_combo.setCurrentIndex(1 if finish_state == "applied" else 0)
        self._set_badge("helmet_finish", "ADVANCED / UNWITNESSED" if finish_enabled else
                        NOT_RECOGNIZED_BADGE if finish_available else "Not available in this release")
        gate(self.kick_laces_check, "kick_laces")
        gate(self.punter_holder_check, "punter_holder")
        gate(self.franchise_practice_check, "franchise_practice")
        gate(self.practice_squad_check, "practice_squad")
        gate(self.depth_locks_check, "depth_locks")
        gate(self.seven_on_seven_check, "seven_on_seven", needs_image=True)
        gate(self.player_star_check, "player_star")
        gate(self.edge_check, "edge_rename")
        gate(self.scheme_labels_check, "scheme_labels")
        gate(self.position_pools_check, "position_pools", needs_image=True)
        gate(self.position_pools_keep_olb_check, "position_pools_keep_olb", needs_image=True)
        gate(self.espn25_rosters_check, "espn25_rosters", needs_image=True)
        gate(self.historic_rosters_2026_check, "historic_rosters_2026", needs_image=True)
        gate(self.classic_teams_check, "classic_teams", needs_image=True)  # b775-ct1
        gate(self.classic_crowd_check, "classic_crowd", needs_image=True)  # b81-seamen
        self._sync_classic_crowd()
        self._sync_keep_olb(self.position_pools_check.isChecked())
        gate(self.depth_roles_check, "depth_roles", needs_image=True)
        gate(self.depth_chart_rows_check, "depth_chart_rows", needs_image=True)
        # J 12/11: a foreign dependency explains why the rows cannot be ADDED (Beta 60 wiring); rows the disc already
        # carries keep their own "Already installed" (the depth roles read foreign on every SOFTDRINK disc)
        if state.get("depth_chart_rows") != "applied" and any(
                state.get(k) == "foreign" for k in ("position_pools", "scheme_labels", "depth_roles")):
            self.depth_chart_rows_check.setEnabled(False)
            self.depth_chart_rows_check.setToolTip(NOT_RECOGNIZED_ROWS_TIP)
            self._set_badge("depth_chart_rows", NOT_RECOGNIZED_BADGE)
        self.packs_add_button.setEnabled(is_image and self._available.get("playbook_packs", True))
        self.packs_add_button.setToolTip("" if is_image else "Full disc required.")
        self.refresh_book_set()
        gate(self.scorebug_runtime_check, "scorebug_runtime", needs_image=True)
        for key in ("music_policy", "music_unlock", "music_userlist"):
            gate(getattr(self, key + "_check"), key)
        for key in ("music_project", "music_library"):
            getattr(self, key + "_check").setEnabled(is_image and self._available.get(key, False))
        gate(self.scorebug_check, "scorebug", needs_image=True)
        gate(self.guardian_cap_check, "guardian_cap", needs_image=True)
        gate(self.screen_timing_check, "screen_timing", needs_image=True)
        self.screen_timing_combo.setEnabled(is_image and self._available.get("screen_timing", False))
        gate(self.camera_check, "camera")
        gate(self.widescreen_check, "widescreen")
        self.throw_check.setEnabled(True)
        dropped = []
        speed_threshold_ui.refresh(self.speed_threshold_spin, state, self._available.get("speed_threshold", True))  # b780-cv5
        if keep_selection and speed_before:
            if self.speed_threshold_spin.isEnabled():
                self.speed_threshold_spin.setValue(speed_before)
            elif state.get("speed_threshold") != "applied":
                dropped.append("speed_threshold")
        if keep_selection:
            for key, was_checked in checked_before.items():
                if not was_checked:
                    continue
                if key == "modern_everbank_construction" and not checked_before.get("modern_everbank"):
                    continue        # on from the start, and nothing without its stadium: nobody chose it
                box = boxes.get(key)
                if box is None:
                    continue
                if box.isEnabled():
                    box.setChecked(True)
                elif str((self._state or {}).get(key)) in ("applied", "applied (custom)", "on"):
                    # The change is already on this disc; the page's own projection shows it.
                    pass
                else:
                    box.setChecked(False)
                    dropped.append(key)
        self.suggest_target()
        self._official_marks_pack_changed()
        if state.get("v09_standard_update") and self._v09_source_choices is None:
            self._v09_source_choices = self._v09_companion_choices(self.plan())
        self._refresh()
        self._word_not_recognized(state)
        if state.get("own_build_parts") is not None and not state.get("softdrink_release"):
            can = self._changeable_on_own_build(state)
            if can:
                self.source_status.setText(self.source_status.text() + f" You can still change on this disc: {can}.")
        if keep_selection and self.qb_injury_mode.currentData() in ("realistic", "custom"):
            self._sim_qb_injury_mode_changed()
        if not self._sim_qb_other_choice and self._sim_qb_source_choices is None:
            self._sim_qb_source_choices = self._sim_qb_companion_choices(self.plan())
        self._derive_locked_on()
        if softdrink_choices is None:
            self._project_wishes = {}
        else:
            softdrink_choices = {**softdrink_choices, **self._project_wishes}
        pending, self.pending_preset = self.pending_preset, None
        if pending:
            self.apply_preset_if_fresh(pending)
        if softdrink_choices is not None:
            self.restore_project_build_settings(softdrink_choices)
        if keep_selection and dropped:
            names = ", ".join(f"{self._short_label(key)} ({self._skip_reason(key)})" for key in dropped[:6])
            if len(dropped) > 6:
                names += f" and {len(dropped) - 6} more"
            note = (f"{len(dropped)} selected change{'s' if len(dropped) != 1 else ''} could not be kept on this "
                    f"disc: {names}. {'They are' if len(dropped) != 1 else 'It is'} off, so review the selection "
                    "before Make my disc.")
            existing = self.preset_note.text().strip()
            self.preset_note.setText((existing + " " if existing else "") + note)
        self._mark_start()      # the page itself applies a state too: another screen timing level, a finished build

    def _changeable_on_own_build(self, state: Mapping[str, object]) -> str:
        """b81: what the Studio can still change on a finished disc of the user's own, by name; "" when nothing."""
        if rebuild_only_reason(state):                     # only the in-place copy with other Simulated injuries is left
            return "Simulated injuries" if self._sim_qb_in_place_possible() else ""
        names = [self._short_label(key) for key, box in self._boxes().items() if box.isEnabled()]
        return ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")

    def _word_not_recognized(self, state: Mapping[str, object]) -> None:
        """b81 owner pass W1: every part that reads foreign says "Not recognized by this Studio" (badge and tooltip),
        whichever gate worded it (a venue's "packages unavailable", the raw state). Only the words change; every box
        keeps the state its gate gave it."""
        boxes, own = self._boxes(), state.get("own_build_parts") or ()
        for key, badge in self._badges.items():
            older = key in own and state.get(key) in ("previous", "legacy")
            if not older and (state.get(key) != "foreign" or not _says_nothing_specific(badge.text())):
                continue                       # a badge that names the reason (the board kit's scenes) stays
            self._set_badge(key, OWN_BUILD_BADGE if key in own else NOT_RECOGNIZED_BADGE)
            box = boxes.get(key)
            if box is not None and not box.isEnabled() and key in own:
                box.setToolTip(OWN_BUILD_TIP)
            elif box is not None and not box.isEnabled():
                box.setToolTip(KEEP_REDSKINS_FOREIGN_TIP if key == "keep_washington_redskins" else NOT_RECOGNIZED_TIP)

    def apply_preset_if_fresh(self, name: str) -> bool:
        """Tick a preset only when nothing is ticked yet; customised choices stay (BS-15)."""

        if self._state is None:
            self.pending_preset = name
            return False
        if (any(box.isChecked() for box in self._toggle_boxes()) or self.speed_threshold_spin.value()
                or self.qb_injury_mode.currentData() is not None or self.cpu_trades_mode.currentData() is not None):
            self.preset_note.setText("Your current choices were kept; press a preset button to replace them.")
            return False
        self.apply_preset(name)
        self.preset_note.setText(f"{PRESET_LABELS.get(name, name)} selected; review changes below. "
                                 + self.preset_note.text())
        return True

    def _screen_level_changed(self, level: str) -> None:
        # While another disc is read the choice waits: apply_state looks it up for the disc that arrives.
        if self._state is not None and not self._reading and self._state.get("container") == "xiso":
            choices = {key: box.isChecked() for key, box in self._boxes().items()}
            details = mod_build.inspect_screen_timing(self._state["path"], level)
            self.apply_state({**self._state, "screen_timing": details["status"],
                              "screen_timing_details": details})
            for key, box in self._boxes().items():
                if box.isEnabled():
                    box.setChecked(choices.get(key, False))
        self._refresh()

    def _toggle_boxes(self) -> tuple[QCheckBox, ...]:
        # Feature toggles only. Sub-option preferences that default on (caps for everyone
        # in practice, the hi-res family list) must not make a fresh panel look customised.
        return tuple(box for box in self._boxes().values()
                     if box not in (self.realistic_check, self.arc_by_distance_check))

    def _locked_on(self, key: str, box) -> bool:
        """A box that is ticked and cannot be changed: the disc already carries that change (or the option is locked on
        for it). Presets and saved projects do not own such a box, so they leave it as it is; unticking it would turn the
        change into one the plan no longer says the disc has. Memory-locked boxes are greyed off, never ticked."""
        return (key in self._locked_on_keys and box.isChecked() and not box.isEnabled()
                and key not in self._memory_locks)

    def _derive_locked_on(self) -> None:
        """Record which boxes the open disc's state locks on. Called once the state has been applied and refreshed, before
        any preset or saved project; a different disc re-derives it from its own state, and a fresh panel has none."""
        self._locked_on_keys = frozenset(
            key for key, box in self._boxes().items()
            if box.isChecked() and not box.isEnabled() and key not in self._memory_locks
            and key not in ("realistic_flight", "arc_by_distance"))

    def apply_preset(self, name: str) -> dict[str, list[str]]:
        """Tick the preset's toggles (only those the source can still take); returns what was skipped."""
        keep_before = self.keep_washington_redskins_check.isChecked()
        self._project_wishes = {}       # a preset replaces the selection, saved project choices included
        self.forget_start()

        self._sim_qb_authored = True
        self._set_helper_note("depth_chart_rows", "")
        self._momentum_legacy_disabled = False
        self._momentum_last_positive = 50
        self.momentum_level.blockSignals(True)
        self.momentum_level.setCurrentIndex(0)
        self.momentum_level.blockSignals(False)
        self.abilities_week.blockSignals(True)
        self.abilities_week.setCurrentIndex(0)
        self.abilities_week.blockSignals(False)
        values = dict(mod_build.PRESETS[name])
        values.setdefault("module_loader", False)    # the pack turns it on; without its MyCareer it stops the build
        self._my_career_home = values.get("my_career_home", mod_build.BuildPlan.my_career_home)
        self._head_banks = {key: values.get(key) or "" for key in self._head_banks}
        values["modern_naming"] = tt.modern_naming_patch.preset_enabled(name.removeprefix("softdrink_"))
        if name == "softdrink_experimental" and not values["modern_naming"]:
            self._helpers["modern_naming"].setText("Modern naming is unavailable: at least one configured label does not fit.")
        self._collision_last_positive = 50
        self.momentum_collision_level.blockSignals(True)
        self.momentum_collision_level.setCurrentIndex(0)
        self.momentum_collision_level.blockSignals(False)
        self.cpu_money_downs_level.blockSignals(True)
        self.cpu_money_downs_level.setCurrentIndex(0)
        self.cpu_money_downs_level.blockSignals(False)
        self.accelerated_clock_minimum.blockSignals(True)
        self.accelerated_clock_minimum.setCurrentIndex(
            self.accelerated_clock_minimum.findData(tt.accelerated_clock_patch.offered_minimum(
                values.get("accelerated_clock_minimum_seconds", 20))))
        self.accelerated_clock_minimum.blockSignals(False)
        for widget, key, default in (
            (self.scorebug_watermark_combo, "scorebug_watermark", "auto"),
            (self.decided_clock_margin, "decided_clock_margin", 17),
            (self.decided_clock_seconds, "decided_clock_seconds", 60),
            (self.cpu_scrambles_level, "cpu_scrambles", "retail"),
        ):
            widget.blockSignals(True)
            widget.setCurrentIndex(widget.findData(values.get(key, default)))
            widget.blockSignals(False)
        self.my_career_setup_field.clear()
        self.screen_timing_combo.setCurrentText(values.get("screen_timing") or "D")
        for key, box in self.abilities_star_checks.items():   # b77-g2: the presets carry the stars-only rules
            box.blockSignals(True)
            box.setChecked(bool(values.get(key, False)))
            box.blockSignals(False)
        for key, box in self.abilities_lock_checks.items():   # N35: a preset must clear a leftover move lock too
            box.blockSignals(True)
            box.setChecked(bool(values.get(key, False)))
            box.blockSignals(False)
        if not self._abilities_lock_sync:   # fx1: the Rosters page's lock boxes follow the preset (once, after the loop)
            self.abilities_locks_changed.emit(self.abilities_lock_settings())
        self._apply_abilities_access(values.get("abilities_star_access", tt.abilities_patch.DEFAULT_STAR_ACCESS))
        self._team_number_scale = dict(values.get("team_number_scale") or {})
        qb_mode = values.get("sim_qb_injuries") if self.console_memory() == 128 and self.qb_injury_mode.isEnabled() else None
        self.qb_injury_mode.setCurrentIndex(self.qb_injury_mode.findData(qb_mode))
        self.qb_injury_rate.setValue(mod_build.BuildPlan.sim_qb_injury_rate)
        trades_level = values.get("cpu_trades")  # b81 trades-all: None in every preset (it follows the quarterback option)
        self.cpu_trades_mode.setCurrentIndex(0 if trades_level is None else self.cpu_trades_mode.findData(trades_level))
        self.stock_age_combo.setCurrentIndex(self.stock_age_combo.findData(values.get("stock_age_policy", "preserve_age")))
        boxes = self._boxes()
        applied, skipped = [], []
        self._memory_ticks.clear()  # b780-m64b: the preset replaces the selection
        self._lite_ticks.clear()
        if "max_deep_yards" in values:
            self.ceiling_spin.setValue(int(round(float(values["max_deep_yards"]))))
        def wanted(key):
            return (values[key] == "matte" if key == "helmet_finish" else
                    values[key] in (True, "modern") if key == "modern_numbers" else  # b81: None, False, "retail" clear
                    values[key] != "retail" if key in ("music_policy", *r62_ui.LEVELS) else
                    bool(values[key]))
        # fx1: the build is exactly the preset. A dependency child whose parent the preset leaves off stays off (it would
        # do nothing in mod_build, which needs both), and the child/parent cascades are held while the boxes are set, so a
        # child processed later can no longer tick a parent the preset turns off (experimental: classic teams ticked
        # historic teams in Quick Game, against the b76-h1 rule). A parent turned off still clears its children.
        orphans = {child for child, parents in ANNIVERSARY_DEPENDENCIES.items()
                   if child in values and any(parent in values and not wanted(parent) for parent in parents)}
        if "modern_everbank" in values and not wanted("modern_everbank"):
            orphans.add("modern_everbank_construction")     # it goes on again with its stadium
        if self.console_memory() == 64:
            # the preset's own LITE rules: the song openings without the stadium sounds stopped every Advanced and
            # Experimental LITE build with "requires: Real stadium sounds", an option that is greyed out there
            lite = mod_build.apply_preset(mod_build.BuildPlan("", "", console_memory=64), name)
            self._lite_ticks.update(key for key, box in boxes.items() if values.get(key) is True
                                    and getattr(lite, key, None) is False and key not in self._memory_locks)
            orphans |= self._lite_ticks
        self._preset_applying = True
        self._replaced_ticks.clear()
        try:
            for key, box in boxes.items():
                if key not in values:
                    continue
                want = wanted(key) and key not in orphans
                if want and not box.isEnabled() and key not in ("realistic_flight", "arc_by_distance"):
                    skipped.append(key)
                    if key in self._memory_locks:
                        self._memory_ticks.add(key)  # b780-m64b: off at 64 MB, back with the preset at 128 MB
                    continue
                if not want and key not in ("realistic_flight", "arc_by_distance") and self._locked_on(key, box):
                    continue        # installed on this disc and locked: a preset cannot take it back (b81 W4 class fix)
                box.setChecked(want)
                if want and key not in ("realistic_flight", "arc_by_distance"):
                    applied.append(key)
        finally:
            self._preset_applying = False
        self._hold_replaced()
        self._qb_floor_ticks()      # Experimental: simulated injuries bring the franchise economy now, not at the next read of a disc
        # b82: what the preset names but one of its own unticked choices keeps out, said here and not only in the build's notes
        waiting = [(child, [parent for parent in ANNIVERSARY_DEPENDENCIES[child] if parent in values and not wanted(parent)])
                   for child in ANNIVERSARY_DEPENDENCIES if child in orphans and wanted(child) and child in boxes and child not in self._lite_ticks]
        film_note = self._preset_film() + "".join(
            f" {self._short_label(child)} stays off: it needs {' and '.join(self._short_label(parent) for parent in parents)}."
            for child, parents in waiting if parents and not boxes[child].isChecked())
        wanted_speed = int(values.get("speed_threshold", 0))  # b780-cv5: the strength follows the preset where the disc can take it
        if self.speed_threshold_spin.isEnabled():
            self.speed_threshold_spin.setValue(wanted_speed)
            if wanted_speed:
                applied.append("speed_threshold")
        elif wanted_speed:
            skipped.append("speed_threshold")
        preset_money = str(values.get("cpu_money_downs", "retail"))
        if preset_money != "retail" and self.cpu_money_downs_check.isChecked() and self.cpu_money_downs_level.findData(preset_money) >= 0:
            self.cpu_money_downs_level.blockSignals(True)
            self.cpu_money_downs_level.setCurrentIndex(self.cpu_money_downs_level.findData(preset_money))
            self.cpu_money_downs_level.blockSignals(False)
        self._refresh()
        self._announce_keep_change(keep_before)
        title = PRESET_LABELS.get(name, name)
        tested = ("" if name == "softdrink_basic"
                  else " Some of it is not seen in the game yet.")
        books = self._playbook_hint()
        self._preset_waiting = {key for key in skipped if key in boxes and key not in self._memory_locks} if self._state is None else set()
        if self._preset_waiting:
            names = ", ".join(self._short_label(key) for key in boxes if key in self._preset_waiting)
            self.preset_note.setText(f"{title} preset: ticked {len(applied)} changes; ticked as well once your disc is open: "
                                     f"{names}.{film_note}{tested} Untick anything you do not want, then Make my disc.{books}")
        elif skipped:
            reasons = "; ".join(f"{self._short_label(key)} ({self._skip_reason(key)})" for key in skipped)
            self.preset_note.setText(f"{title} preset: ticked {len(applied)} changes; not available on this source: "
                                     f"{reasons}.{film_note}{tested} Untick anything you do not want, then Make my disc.{books}")
        else:
            self.preset_note.setText(f"{title} preset: ticked {len(applied)} changes.{film_note}{tested} "
                                     f"Untick anything you do not want, then Make my disc.{books}")
        return {"applied": applied, "skipped": skipped}

    def _preset_film(self) -> str:
        """b82: a preset with the new menus keeps the main menu's film of a loaded SOFTDRINK pack; without it, one sentence says what stays."""
        if not self.menu_look_check.isChecked() or (self._state or {}).get("main_menu_film") == "applied":
            return ""
        if self._pack_film and Path(self._pack_film).is_dir() and (self.crib_reclaim_check.isChecked() or self._installed("crib_reclaim")):
            self._head_banks["main_menu_film"] = self._pack_film
            return ""
        return " The main menu stays the original one: its film comes with the SOFTDRINK 2K28 pack."

    def _playbook_hint(self) -> str:
        """Presets never change the playbooks; say which books the build will use and where to switch them."""

        info = self.book_set_info()
        if info is None:
            return ""
        return (f" Playbooks: {book_set_status_text(info)} (presets leave them alone; switch under "
                "More inputs ▸ Modern books).")

    def _short_label(self, key: str) -> str:
        if key == "speed_threshold":  # b780-cv5: a number row, not a check box
            return speed_threshold_ui.CAPTION
        box = self._boxes().get(key)
        return box.text().replace("&&", "&") if box is not None else PREVIOUS_REBUILD_KEYS.get(key, key)

    def _skip_reason(self, key: str) -> str:
        state = str((self._state or {}).get(key))
        if key in ("espn_marks_2026", "espn_wipes_boards_2026") and not self._available.get(key, True):
            return "needs the logos of a SOFTDRINK pack; the original cards stay"
        if not self._available.get(key, True):
            return "not available in this release"
        reason = self.memory_forced_reason(key)  # b780-m64b
        if reason and state not in self._INSTALLED:
            return "off at 64 MB: " + console_memory.badge_reason(reason, key)
        if state == "applied":
            return "already installed"
        if state == "foreign":
            return "not recognized by this Studio; kept as it is on this disc"
        if state == "previous":                 # b780 studio1: it said "full disc required" about a full disc
            version = "earlier" if key in PREVIOUS_MULTIPLE_RELEASES else "beta 79"
            return f"the {version} version is installed; rebuild from retail to update it"
        return "full disc required"

    def _boxes(self) -> dict[str, QCheckBox]:
        return {
            "hires_pack": self.hires_pack_check, "flatter_deep_ball": self.flatter_deep_ball_check, "chop_block_toggle": self.chop_block_toggle_check,
            "throw": self.throw_check, "catch_slider": self.catch_check, "accel_ramp": self.accel_check,
            "draft_ai": self.draft_check, "returner_fix": self.returner_check, "progression": self.progression_check, "franchise_economy": self.franchise_economy_check,
            **{key: getattr(self, key + "_check") for key in (
                "scorebug_runtime", "music_policy", "music_unlock", "music_userlist", "music_project", "music_library",
                "momentum", "momentum_contact", "defensive_try", "zone_drop_cap", "all_stadiums", "team_names_2026", "coverage_slider", "scramble_tuning",
                "keep_washington_redskins",
                "music_shuffle", "practice_squad_screen", "abilities", "qb_spy", *BUILD_KEYS)},
            "edge_rename": self.edge_check, "scorebug": self.scorebug_check, "guardian_cap": self.guardian_cap_check, "screen_timing": self.screen_timing_check, "scheme_labels": self.scheme_labels_check,
            "camera": self.camera_check, "kick_rules": self.kick_rules_check, "kick_power": self.kick_power_check,
            "position_pools": self.position_pools_check, "position_pools_keep_olb": self.position_pools_keep_olb_check, "depth_roles": self.depth_roles_check,
            "depth_chart_rows": self.depth_chart_rows_check, "kickoff_alignment": self.kickoff_alignment_check,
            "dynamic_kickoff": self.dynamic_kickoff_check, "season_2026": self.season_check, "season_cap": self.season_cap_check,
            "xbe_space": self.xbe_space_check, "kickoff_relocated": self.kickoff_relocated_check,
            "widescreen": self.widescreen_check, "overtime": self.overtime_check, "team_column": self.team_column_check,
            "team_history": self.team_history_check, "career_stats": self.career_stats_check,
            "honors_history": self.honors_history_check,
            "prospect_names": self.prospect_names_check, "seven_on_seven": self.seven_on_seven_check,
            "position_row": self.position_row_check, "probowl_order": self.probowl_order_check,
            "elbow_options": self.elbow_options_check,
            "the1wam_lineman_rating": self.the1wam_lineman_rating_check,
            "xemu_display_list_fix": self.xemu_display_list_fix_check,
            "resource_load_guard": self.resource_load_guard_check,
            "loader_wakeup_fix": self.loader_wakeup_fix_check,
            "rb_rename": self.rb_rename_check,
            "trophy_room": self.trophy_room_check,
            "name_keyboard": self.name_keyboard_check,
            "penalties": self.penalties_check, "uniform_choice": self.uniform_choice_check, "team_sleeves": self.team_sleeves_check, "helmet_finish": self.helmet_finish_check,
            "kick_laces": self.kick_laces_check, "punter_holder": self.punter_holder_check,
            "franchise_practice": self.franchise_practice_check,
            "practice_squad": self.practice_squad_check, "depth_locks": self.depth_locks_check,
            "player_star": self.player_star_check, "roster_edits": self.roster_edits_check,
            "weather_plan": self.weather_plan_check, "weather_haze": self.weather_haze_check,
            "number_kerning": self.number_kerning_check,
            "modern_color": self.modern_color_check,
            "modern_arrowhead": self.modern_arrowhead_check,
            "modern_metlife": self.modern_metlife_check,
            "modern_venues_2026": self.modern_venues_check,
            "modern_metlife_model": self.modern_metlife_model_check,
            "modern_helmets": self.modern_helmets_check,  # b76-hm
            "modern_sofi": self.modern_sofi_check,  # b76-u6
            "modern_highmark": self.modern_highmark_check,  # b76-st
            "modern_att": self.modern_att_check,  # b76-st2
            "modern_levis": self.modern_levis_check,  # b76-st2
            "modern_allegiant": self.modern_allegiant_check,  # b76-st2
            "modern_mercedes_benz": self.modern_mercedes_benz_check,  # b76-st2
            "modern_usbank": self.modern_usbank_check,  # b76-st3
            "modern_lucas_oil": self.modern_lucas_oil_check,  # b76-st3
            "modern_state_farm": self.modern_state_farm_check,  # b76-st3
            "modern_hard_rock": self.modern_hard_rock_check,  # b76-st4
            "modern_gillette": self.modern_gillette_check,  # b76-st4
            "modern_lambeau": self.modern_lambeau_check,  # b76-st4
            "modern_everbank": self.modern_everbank_check,  # b76-st4
            "modern_everbank_construction": self.modern_everbank_construction_check,  # b76-st4
            "modern_board_kit": self.modern_board_kit_check,  # b76-st5
            "modern_practice_field": self.modern_practice_field_check,  # b76-pf
            "modern_practice_field_team_logo": self.modern_practice_field_team_logo_check,  # b76-pf P1
            "modern_surfaces": self.modern_surfaces_check,  # b76-tf
            "espn_marks_2026": self.espn_marks_check,
            "espn_wipes_boards_2026": self.espn_wipes_boards_check,  # b76-p2
            "kick_meter_2026": self.kick_meter_check,  # b76-km
            "modern_goalposts": self.modern_goalposts_check,  # b77-v1
            "modern_coaches": self.modern_coaches_check,  # b77-co1
            "hair_styles": self.hair_styles_check,  # b775-hs1
            "rain_snow": self.rain_snow_check, "snow_ground": self.snow_ground_check,  # b81
            "helmet_side_numbers": self.helmet_side_numbers_check,  # b81 helmet-sides
            "guardian_caps_2026": self.guardian_caps_2026_check,  # b81 helmets
            "super_bowl_patches": self.super_bowl_patches_check,  # b81
            "modern_fans": self.modern_fans_check,  # b77-fr1
            "modern_officials": self.modern_officials_check,  # b77-rf1
            "title_shield_2026": self.title_shield_2026_check,  # b81 GAPS 67
            "start_screen_2028": self.start_screen_2028_check,  # b81
            "trim_intro_videos": self.trim_intro_videos_check,
            "custom_intro": self.custom_intro_check,
            "espn25_plan": self.espn25_plan_check, "espn25_rosters": self.espn25_rosters_check,
            "historic_rosters_2026": self.historic_rosters_2026_check,
            "classic_teams": self.classic_teams_check,  # b775-ct1
            "classic_crowd": self.classic_crowd_check,  # b81-seamen
            "realistic_flight": self.realistic_check, "arc_by_distance": self.arc_by_distance_check,
        }

    def set_star_players(self, tags: list[str], names: list[str] | None = None) -> None:
        """The Star ticks from Names, Numbers & Faces: the players the star follows."""

        self.star_players = [str(tag) for tag in tags]
        self._star_names = list(names or self.star_players)
        self._refresh_star_players_label()
        self._refresh()

    def _refresh_star_players_label(self) -> None:
        route = "Choose Star under Names, Numbers & Faces → Names & Numbers → Current Roster Players."
        star_on = self.player_star_check.isChecked()
        installed = str((self._state or {}).get("player_star")) == "applied"
        names = getattr(self, "_star_names", [])
        if not self.star_players:
            text = "Selected star players (0): none selected. " + route
        else:
            over = ""      # every tagged player on the field gets an outline; there is no selection quota
            text = (f"Selected star players ({len(self.star_players)}): {', '.join(names[:8])}"
                    + (", …" if len(names) > 8 else "") + f".{over} Full disc required.")
            if not star_on and not installed:
                text += " Player tags are selected, but the star display is off."
        self.star_players_label.setText(text)

    def _sync_classic_crowd(self) -> None:
        """b81-seamen review N4: the Seamen's crowd is built only with the classic teams; say so on its row."""
        crowd = getattr(self, "classic_crowd_check", None)
        if crowd is None or not crowd.isEnabled():
            return
        if self.classic_teams_check.isChecked():
            crowd.setToolTip("")
            self._set_badge("classic_crowd", "EXPERIMENTAL / UNWITNESSED")
        else:
            crowd.setToolTip("Built only with Classic teams in Quick Game: without them this option is skipped.")
            self._set_badge("classic_crowd", "Needs Classic teams (skipped without them)")

    def _sync_keep_olb(self, pools_on: bool) -> None:
        # Beta 65: the EDGE-only pools build always certifies the rosters, so the
        # "Keep Outside Linebackers" compatibility profile is retired. The check box
        # object stays for old project files; its whole row is hidden and forced off.
        keep = getattr(self, "position_pools_keep_olb_check", None)
        if keep is None:
            return
        keep.setChecked(False)
        keep.setEnabled(False)
        row = keep.parentWidget()
        if row is not None:
            row.hide()
        keep.hide()

    def _menu_film(self) -> str:
        """b82: the film of the main menu comes with the project and has no box of its own: it goes with the menus' look, on and off."""
        return self._head_banks["main_menu_film"] if self.menu_look_check.isChecked() else ""

    def plan(self) -> mod_build.BuildPlan:
        plan = mod_build.BuildPlan(
            source=self.source_field.text(), target=self.target_field.text(),
            my_career_home=self._my_career_home, **{**self._head_banks, "main_menu_film": self._menu_film()},
            overwrite=self._target_exists(),
            throw=self.throw_check.isChecked(), max_deep_yards=float(self.ceiling_spin.value()),
            arc=float(self.arc_spin.value()) / 100.0,
            realistic_flight=self.realistic_check.isChecked(),
            arc_by_distance=self.arc_by_distance_check.isChecked(),
            momentum=int(self.momentum_level.currentData() or 50) if self.momentum_check.isChecked() else 0,
            momentum_contact=self.momentum_contact_check.isChecked(),
            defensive_try=self.defensive_try_check.isChecked(), zone_drop_cap=self.zone_drop_cap_check.isChecked(),
            all_stadiums=self.all_stadiums_check.isChecked(),
            music_shuffle=self.music_shuffle_check.isChecked(),
            music_shuffle_selection=self.music_build_settings()["music_shuffle_selection"] if self.music_shuffle_check.isChecked() else None,
            practice_squad_screen=self.practice_squad_screen_check.isChecked(),
            abilities=self.abilities_check.isChecked(),
            abilities_off_week=(self.abilities_week.currentData() if self.abilities_check.isChecked() else None),
            **{key: box.isChecked() for key, box in self.abilities_lock_checks.items()},
            **{key: box.isChecked() for key, box in self.abilities_star_checks.items()},
            abilities_star_access=self.abilities_star_access(),
            team_number_scale=dict(self._team_number_scale),
            stock_age_policy=self.stock_age_combo.currentData(),
            qb_spy=self.qb_spy_check.isChecked(),
            calendar_engine=self.season_cap_check.isChecked(),
            coverage_slider=self.coverage_slider_check.isChecked(),
            scramble_tuning=self.scramble_tuning_check.isChecked(),
            flatter_deep_ball=self.flatter_deep_ball_check.isChecked(),
            chop_block_toggle=self.chop_block_toggle_check.isChecked(),

            team_names_2026=self.team_names_2026_check.isChecked(),
            keep_washington_redskins=self.keep_washington_redskins_check.isChecked(),
            catch_slider=self.catch_check.isChecked(), accel_ramp=self.accel_check.isChecked(),
            draft_ai=self.draft_check.isChecked(), edge_rename=self.edge_check.isChecked(),
            returner_fix=self.returner_check.isChecked(), progression=self.progression_check.isChecked(),
            franchise_economy=self.franchise_economy_check.isChecked(),
            scheme_labels=self.scheme_labels_check.isChecked(), camera=self.camera_check.isChecked(),
            kick_rules=self.kick_rules_check.isChecked(), kick_power=self.kick_power_check.isChecked(),
            position_pools=self.position_pools_check.isChecked(),
            position_pools_keep_olb=False,
            espn25_rosters=self.espn25_rosters_check.isChecked(),
            historic_rosters_2026=self.historic_rosters_2026_check.isChecked(),
            classic_teams=self.classic_teams_check.isChecked(),  # b775-ct1
            classic_crowd=self.classic_crowd_check.isChecked(),  # b81-seamen
            depth_roles=self.depth_roles_check.isChecked(),
            depth_chart_rows=self.depth_chart_rows_check.isChecked(),
            kickoff_alignment=self.kickoff_alignment_check.isChecked(),
            dynamic_kickoff=self.dynamic_kickoff_check.isChecked(),
            season_cap=self.season_cap_check.isChecked(),
            xbe_space=self.xbe_space_check.isChecked(), kickoff_relocated=self.kickoff_relocated_check.isChecked(),
            season_2026=self.season_check.isChecked(), widescreen=self.widescreen_check.isChecked(),
            overtime=self.overtime_check.isChecked(), team_column=self.team_column_check.isChecked(), seven_on_seven=mod_build.SEVEN_ON_SEVEN_RELEASED and self.seven_on_seven_check.isChecked(),
            position_row=self.position_row_check.isChecked(), probowl_order=self.probowl_order_check.isChecked(),
            elbow_options=self.elbow_options_check.isChecked(),
            the1wam_lineman_rating=self.the1wam_lineman_rating_check.isChecked(),
            xemu_display_list_fix=self.xemu_display_list_fix_check.isChecked(),
            resource_load_guard=self.resource_load_guard_check.isChecked(),
            loader_wakeup_fix=self.loader_wakeup_fix_check.isChecked(),
            rb_rename=self.rb_rename_check.isChecked(),
            trophy_room=self.trophy_room_check.isChecked(),
            name_keyboard=self.name_keyboard_check.isChecked(),
            penalties=("nfl" if self.penalties_check.isChecked() else ""),
            uniform_choice=(str(self.uniform_choice_mode.currentData() or "choice") if self.uniform_choice_check.isChecked() else ""),
            team_sleeves=self.team_sleeves_check.isChecked(),
            helmet_finish=("matte" if self.helmet_finish_check.isChecked() else "glossy"),
            kick_laces=self.kick_laces_check.isChecked(),
            punter_holder=self.punter_holder_check.isChecked(),
            franchise_practice=self.franchise_practice_check.isChecked(),
            practice_squad=self.practice_squad_check.isChecked(),
            depth_locks=self.depth_locks_check.isChecked(),
            player_star=self.player_star_check.isChecked(), player_tags=list(self.star_players),
            team_history=((self.team_history_field.text().strip() or "retail") if self.team_history_check.isChecked() else ""),
            career_stats=(self.career_stats_field.text().strip() if self.career_stats_check.isChecked() else ""),
            honors_history=((self.honors_history_field.text().strip() or "builtin") if self.honors_history_check.isChecked() else ""),
            prospect_names=((self.prospect_names_field.text().strip() or "modern") if self.prospect_names_check.isChecked() else ""),
            roster_edits=(self.roster_edits_field.text().strip() if self.roster_edits_check.isChecked() else ""),
            espn25_plan=(self.espn25_plan_field.text().strip() if self.espn25_plan_check.isChecked() else ""),
            weather_plan=(self.weather_plan_field.text().strip() if self.weather_plan_check.isChecked() else ""),
            weather_haze=self.weather_haze_check.isChecked(),
            number_kerning=self.number_kerning_check.isChecked(),
            modern_color=self.modern_color_check.isChecked(),
            modern_color_settings=self.colour_lighting.settings(),
            modern_arrowhead=self._modern_arrowhead_changed(),
            modern_metlife=self._modern_metlife_changed(),
            modern_venues_2026=(self.modern_venues_field.text().strip() if self._modern_venues_changed() else ""),
            modern_metlife_model=self._modern_metlife_model_changed(),
            modern_helmets=self._modern_helmets_changed(),  # b76-hm
            official_marks_pack=self.official_marks_pack_field.text().strip(),
            super_bowl_user_art=self.super_bowl_user_art_field.text().strip(),  # b773-sb2
            espn_marks_2026=self._espn_marks_changed(),
            espn_wipes_boards_2026=self._espn_wipes_boards_changed(),  # b76-p2
            kick_meter_2026=self._kick_meter_changed(),  # b76-km
            modern_goalposts=self._modern_goalposts_changed(),  # b77-v1
            modern_coaches=self._modern_coaches_changed(),  # b77-co1
            hair_styles=self._hair_styles_changed(),  # b775-hs1
            rain_snow=self._weather_changed("rain_snow", self.rain_snow_check),  # b81
            snow_ground=self._weather_changed("snow_ground", self.snow_ground_check),
            helmet_side_numbers=self._helmet_side_numbers_changed(),  # b81 helmet-sides
            guardian_caps_2026=self._guardian_caps_changed(),  # b81 helmets
            super_bowl_patches=self._super_bowl_patches_changed(),  # b81
            modern_fans=self._modern_fans_changed(),  # b77-fr1
            modern_officials=self._modern_officials_changed(),  # b77-rf1
            title_shield_2026=self._title_shield_2026_changed(),  # b81 GAPS 67
            start_screen_2028=self._start_screen_2028_changed(),  # b81
            trim_intro_videos=self.trim_intro_videos_check.isChecked(),
            custom_intro=(self.custom_intro_field.text().strip() if self.custom_intro_check.isChecked() else ""),
            screen_timing=(self.screen_timing_combo.currentText() if self.screen_timing_check.isChecked() else None),
            scorebug_runtime=self.scorebug_runtime_check.isChecked(),
            scorebug_watermark=self.scorebug_watermark_combo.currentData(),
            music_policy="jukebox_menus" if self.music_policy_check.isChecked() else "retail",
            music_unlock=self.music_unlock_check.isChecked(), music_userlist=self.music_userlist_check.isChecked(),
            music_project=(self.music_project_field.text().strip() or None) if self.music_project_check.isChecked() else None,
            music_library=(self.music_library_field.text().strip() or None) if self.music_library_check.isChecked() else None,
            hires_pack=self.hires_pack_check.isChecked(), hires_folder=self.hires_folder_field.text().strip(),
            scorebug_folder=(self.scorebug_folder_field.text().strip() if self.scorebug_check.isChecked() else ""),
            hires_scale=self.hires_scale_combo.currentData(), hires_target=self.hires_target_combo.currentData(),
            guardian_cap=self.guardian_cap_check.isChecked(),
            scorebug=self.scorebug_check.isChecked(), commentary=list(self.commentary),
            playbook_packs=tuple(self.playbook_packs),
            name=self.name_field.text().strip(), author=self.author_field.text().strip(),
            notes=self.notes_field.toPlainText().strip(),
        )
        if hasattr(self, "speed_threshold_spin"):  # b780-cv5: 0 when the control is off, the installed strength when locked
            plan.speed_threshold = speed_threshold_ui.plan_value(self.speed_threshold_spin, self._state)
        if plan.depth_chart_rows:
            state = self._state or {}
            plan.position_pools = plan.position_pools or state.get("position_pools") != "applied"
            plan.scheme_labels = plan.scheme_labels or state.get("scheme_labels") != "applied"
            plan.depth_roles = plan.depth_roles or state.get("depth_roles") != "applied"
        for key in BUILD_KEYS:
            setattr(plan, key, getattr(self, key + "_check").isChecked())
        if self.qb_injury_mode.isEnabled():
            plan.sim_qb_injuries = self.qb_injury_mode.currentData()
            # b81 qb34: this control also sets the quarterback room rules: the plan leaves them unnamed, so they follow
            # this choice (Realistic and Custom where depth chart locks and SPECIAL rows are on, Retail off).
            plan.qb_room = None
            # b81 trades-all (R6): computer trades at every position, named or (Same as the quarterback option) unnamed.
            plan.cpu_trades = self.cpu_trades_mode.currentData() if self.cpu_trades_mode.isEnabled() else None
            if plan.sim_qb_injuries == "custom":
                plan.sim_qb_injury_rate = self.qb_injury_rate.value()
            if plan.sim_qb_injuries in ("realistic", "custom"):
                plan.sim_realism |= self._installed("sim_realism")
                plan.k128_memory |= self._installed("k128_memory")
        for key in VENUE_BUILD_KEYS:
            box = getattr(self, key + "_check")
            setattr(plan, key, box.isChecked() and box.isEnabled())
        plan.modern_everbank_construction = self.modern_everbank_construction_check.isChecked()
        plan.cpu_money_downs = self._money_downs_level() if self.cpu_money_downs_check.isChecked() else "retail"
        plan.accelerated_clock_minimum_seconds = int(self.accelerated_clock_minimum.currentData() or 20)
        plan.decided_clock_margin = int(self.decided_clock_margin.currentData())
        plan.decided_clock_seconds = int(self.decided_clock_seconds.currentData())
        plan.cpu_scrambles = str(self.cpu_scrambles_level.currentData())
        plan.created_teams_extra = 2 if self.created_teams_extra_check.isChecked() else 0
        plan.momentum_collision_level = int(self.momentum_collision_level.currentData() or 50) if plan.momentum_collisions else 0
        plan.guardian_everyone_practice = self.guardian_everyone_practice_check.isChecked()
        plan.guardian_players = self._guardian_players if plan.guardian_overlay else None
        plan.my_career_setup = (self.my_career_setup_field.text().strip() or None) if plan.my_career else None
        plan.hires_families = tuple(key for key, box in self._hires_family_checks.items() if box.isChecked())
        for key, value in self._senior_bowl_options.items():
            setattr(plan, key, value)
        if getattr(self, "_momentum_legacy_disabled", False):
            plan.notes = (plan.notes + "\nlegacy_accel_ramp_disabled_by_momentum_profile=true").strip()
        plan.console_memory = self.console_memory()  # b780-m64b
        # b780 studio1: a child whose parent the disc already carries is met by the disc. The parent's box is greyed out
        # ("Already installed", unticked), so the plan said hitch brake without close pursuit recovery and the settings
        # validator refused it: Save Project failed with "turn both on, or both off" about a box nobody could tick. The
        # build replays an installed parent as already applied and adds the child to it in place.
        for parent in r62_ui.VALIDATED_TOGETHER:
            if not getattr(plan, parent, False) and self._installed(parent) and any(
                    getattr(plan, child, False) for child in r62_ui.CHILDREN[parent]):
                setattr(plan, parent, True)
        return plan

    def _target_exists(self) -> bool:
        """Whether the output file is already there. A name the drive cannot hold is simply not there: ``Path.exists``
        raises OSError (File name too long) for it, and plan() runs on every keystroke in the field, so typing or
        suggesting a long name raised out of the slot and made Save Project fail until the name was shortened."""
        text = self.target_field.text()
        if not text:
            return False
        try:
            return bool(platform_compat.io_path(text).exists())
        except (OSError, ValueError):
            return False

    @staticmethod
    def _name_too_long(text: str) -> bool:
        """The file name part is longer than the drive allows (255 bytes on Linux and macOS; 255 UTF-16 units on Windows,
        where a character outside the Basic Multilingual Plane, such as an emoji, takes two)."""
        name = Path(text.strip()).name
        return len(name.encode("utf-16-le", "surrogatepass")) // 2 > 255 if platform_compat.IS_WINDOWS else len(os.fsencode(name)) > 255

    def _installed(self, key: str) -> bool:
        """The disc this page read already carries ``key`` exactly as this release writes it."""
        value = (self._state or {}).get(key)
        # b81 xbased: a beta 80 disc's 128 MB start-up check reads "previous"; it stays in the plan, and a Build updates it
        return value == "applied" or (key == "k128_memory" and value == "previous")

    def _plan_for_build(self) -> mod_build.BuildPlan:
        """``plan()`` for a build over a disc that already carries options: the plan keeps what is installed.

        The build refuses to drop an installed runtime option ("X is installed; rebuild from a verified base to turn it
        off", ``nfl2k5_throw_tuning._check_installed_runtime_settings``) and checks option dependencies against the plan,
        not the disc, while this page shows an installed option as greyed out and unticked. So on a disc built by the
        Studio, including the released v0.8 disc, every build was refused at its first check (era rules without their
        bases, widescreen menus, the kickoff gate ...). An installed option is replayed as already applied."""
        plan = self.plan()
        if self._v09_selected(plan):
            return mod_build.v09_disc_update(plan.source, plan.target, save_list_type_guard=plan.save_list_type_guard,
                                             modern_injured_reserve=plan.modern_injured_reserve,
                                             backfield_cards=plan.backfield_cards, gadget_play=plan.gadget_play,
                                             team_building=plan.team_building,
                                             sim_qb_injuries=plan.sim_qb_injuries,
                                             custom_rate=plan.sim_qb_injury_rate, qb_room=plan.qb_room,
                                             cpu_trades=plan.cpu_trades, overwrite=plan.overwrite,
                                             name=plan.name, author=plan.author, notes=plan.notes)
        if self._sim_qb_only_selected(plan):
            return mod_build.sim_qb_disc_edit(plan.source, plan.target, plan.sim_qb_injuries,
                                              custom_rate=plan.sim_qb_injury_rate, qb_room=plan.qb_room,
                                              cpu_trades=plan.cpu_trades, overwrite=plan.overwrite,
                                              name=plan.name, author=plan.author, notes=plan.notes)
        for name in KEPT_WHEN_INSTALLED:
            if getattr(plan, name, True) is False and self._installed(name):
                # a sub-option is kept only with its parent in the plan (the build refuses the logo without the facility)
                parent = KEPT_NEEDS.get(name)
                if parent is None or getattr(plan, parent, False) or self._installed(parent):
                    setattr(plan, name, True)
                    if parent is not None:
                        setattr(plan, parent, True)
        for group in UPGRADED_TOGETHER:      # hf812: one of them ticked to be updated takes its installed neighbours along
            if any(getattr(plan, key, False) for key in group):
                for key in group:
                    if (self._state or {}).get(key) == "previous":
                        setattr(plan, key, True)
        for child, parents in ANNIVERSARY_DEPENDENCIES.items():
            if getattr(plan, child, False):
                for parent in parents:
                    # b81 ot-crash review D2: a base installed in its earlier revision ("previous", e.g. the overtime owner
                    # on the released v0.8 and v0.9 discs) is met too; the build upgrades it in place
                    previous = parent in PREVIOUS_UPGRADE_KEYS and (self._state or {}).get(parent) == "previous"
                    if not getattr(plan, parent, False) and (self._installed(parent) or previous):
                        setattr(plan, parent, True)
        return plan

    def _v09_other_selected(self, *_):
        # b81 relrev M2: the v0.9 disc takes no full build, so a neighbour counts by its value (_v09_selected compares the
        # plan with the disc as read): one ticked and unticked again, or Console memory chosen again, changes nothing.
        if (self._state or {}).get("v09_standard_update"):
            self._refresh()

    def _v09_spin_edited(self, _value):
        if self.sender().hasFocus():
            self._v09_other_selected()

    @staticmethod
    def _v09_companion_choices(plan):
        values = plan.to_recipe()
        for key in (*mod_build.V09_UPDATE_CHOICES, "sim_qb_injuries", "sim_qb_injury_rate", "qb_room", "cpu_trades",
                    "sim_realism", "k128_memory", "name", "author", "notes"):
            values.pop(key, None)
        return values

    def _v09_selected(self, plan=None):
        if (not (self._state or {}).get("v09_standard_update") or self._project_settings_restored
                or self.softdrink_project_field.text().strip() or self._include_session_project()):
            return False
        boxes = self._boxes()
        return ((any(boxes[key].isChecked() for key in mod_build.V09_UPDATE_CHOICES) or bool(self._sim_qb_injury_change()))
                and self._v09_companion_choices(plan or self.plan()) == self._v09_source_choices)

    def _sim_qb_in_place_possible(self) -> bool:
        """The disc can take the single-setting Simulated injuries copy (a standard 128 MB disc with the simulator)."""
        state = self._state or {}
        return (not state.get("v09_standard_update") and self.qb_injury_mode.isEnabled()
                and state.get("sim_realism") in ("applied", "legacy")
                and (state.get("k128_settings") or {}).get("require_128") is True)

    def _sim_qb_only_selected(self, plan=None) -> bool:
        """Make my disc runs the single-setting Simulated injuries copy (mod_build.sim_qb_disc_edit).

        Where a full build is possible, an explicit neighbour (even at its default) or a preset keeps the full build. b81
        relrev M1/M2: where this disc cannot take a full build (rebuild_only_reason, every SOFTDRINK standard disc with the
        practice field's team logo), a full build is no alternative, so only values count: the copy runs while every other
        choice is as the disc was read, and a box ticked and unticked again does not lose it. A restored project still
        needs a full build."""
        if not self._sim_qb_injury_change() or not self._sim_qb_in_place_possible():
            return False
        if self.softdrink_project_field.text().strip():
            return False
        if rebuild_only_reason(self._state or {}):
            if self._project_settings_restored:
                return False
        elif self._sim_qb_other_choice or self._sim_qb_authored:
            return False
        return self._sim_qb_source_choices == self._sim_qb_companion_choices(plan or self.plan())

    _CHOICE_NAMES = {"max_deep_yards": "Throw ceiling", "arc": "Throw arc", "console_memory": "Console memory",
                     "helmet_finish": "Helmet finish", "cpu_scrambles": "CPU QB scrambles", "hires_folder": "Hi-res artwork folder",
                     "stock_age_policy": "Stock player ages", "speed_threshold": speed_threshold_ui.CAPTION}

    def _choice_name(self, key: str) -> str:
        if key in self._boxes():
            return self._short_label(key)
        return self._CHOICE_NAMES.get(key) or key.replace("_", " ").capitalize()

    def _in_place_blocker(self, reason: str) -> str:
        """b81 relrev M1/M2: ``reason`` (rebuild_only_reason) says why this disc takes no full build. When the disc has an
        in-place route (the v0.9 update, or the Simulated injuries copy), say what still works, or name what stands in the
        way of it, so a player who looked around is never left with a sentence that does not say why."""
        state = self._state or {}
        if state.get("v09_standard_update"):
            route = "the v0.9 update"
            chosen = (any(self._boxes()[key].isChecked() for key in mod_build.V09_UPDATE_CHOICES)
                      or bool(self._sim_qb_injury_change()))
            before, now = self._v09_source_choices, self._v09_companion_choices(self.plan())
        elif self._sim_qb_in_place_possible():
            route = "the Simulated injuries copy"
            chosen = bool(self._sim_qb_injury_change())
            before, now = self._sim_qb_source_choices, self._sim_qb_companion_choices(self.plan())
        else:
            return reason
        if chosen and self.softdrink_project_field.text().strip():
            return (reason + f" Include SOFTDRINK league artwork is on, and a league project needs a full build. Turn it "
                    f"off to use {route}.")
        if chosen and state.get("v09_standard_update") and self._include_session_project():
            return (reason + f" The open project's edits are included, and they need a full build. Save them and use a "
                    f"clean session to use {route}.")
        if chosen and self._project_settings_restored:
            return (reason + f" A saved project's build settings are loaded, and a project needs a full build, so "
                    f"{route} is not available with it.")
        changed = ([] if before is None else
                   [self._choice_name(key) for key in dict.fromkeys((*now, *before)) if now.get(key) != before.get(key)])
        if changed:
            shown = ", ".join(changed[:4]) + (f" and {len(changed) - 4} more" if len(changed) > 4 else "")
            one = len(changed) == 1
            goal = "use the update" if state.get("v09_standard_update") else "make that copy"
            return (reason + f" {shown} {'is' if one else 'are'} not part of {route}. Set {'it' if one else 'them'} back "
                    f"as {'it was' if one else 'they were'} to {goal}.")
        if not chosen and not state.get("v09_standard_update"):
            return (reason + " You can still change only Simulated injuries: choose the mode and leave every other option "
                    "as it is.")
        return reason

    # ------------------------------------------------------------- b780-m64b: console memory
    def console_memory(self) -> int:
        """128 (xemu, the full SOFTDRINK build; the default) or 64 (original Xbox and hakuX, experimental)."""
        combo = getattr(self, "console_memory_combo", None)
        value = combo.currentData() if combo is not None else None
        return value if value in console_memory.CHOICES else console_memory.DEFAULT

    def _console_target_changed(self, _index: int, *, refresh: bool = True) -> None:
        if self.console_memory() == 128:
            self._boxes()["edition_save_notes"].setChecked(False)
        if self._target_generated:   # a suggested name follows the edition; a name the user chose stays
            self.suggest_target()
        if refresh:
            self._refresh()

    def set_console_memory(self, value, *, keep_ticks: bool = True, refresh: bool = True) -> None:
        """Choose the target. ``keep_ticks=False`` (a project or recipe restore) forgets the ticks 64 MB took away, so
        going back to 128 MB keeps exactly what was restored."""
        value = console_memory.normalize(int(value)) if value is not None else console_memory.DEFAULT
        if not keep_ticks:
            self._memory_ticks.clear()
            self._lite_ticks.clear()
        combo = self.console_memory_combo
        changed = combo.currentData() != value
        blocked = combo.blockSignals(True)
        combo.setCurrentIndex(combo.findData(value))
        combo.blockSignals(blocked)
        if keep_ticks and changed:
            self._console_target_changed(combo.currentIndex(), refresh=refresh)
        elif refresh:
            self._refresh()

    def _memory_label(self, key: str) -> str:
        """The page's caption for an option the memory model names ("" lets the model's module name it)."""
        if key == "speed_threshold" or key in self._boxes():
            return self._short_label(key)
        return ""

    def memory_forced_reason(self, key: str) -> str:
        """Why the 64 MB target turned this option off, or "" (128 MB, or an option it keeps)."""
        if self.console_memory() != 64:
            return ""
        return console_memory.requires_128().get(key, "")

    _INSTALLED = ("applied", "previous", "applied (custom)", "on")

    def _memory_installed_blockers(self) -> list[str]:
        """The 128 MB-only options already on the source disc (a 64 MB build cannot take them off)."""
        state = self._state or {}
        return [key for key in console_memory.requires_128() if str(state.get(key)) in self._INSTALLED]

    def _memory_lock_tip(self, key: str, reason: str) -> str:
        return (f"Off in LITE (64 MB): {reason}. Choose Console memory Full (128 MB) to use it.")

    def _apply_console_memory(self) -> None:
        """Grey out the options the 64 MB target cannot carry (with the reason), or give them back at 128 MB."""
        if self._memory_applying:
            return
        self._memory_applying = True
        try:
            target = self.console_memory()
            boxes = self._boxes()
            if target == 64:
                rules = console_memory.requires_128()
                for key in [key for key in self._memory_locks if key not in rules]:
                    self._memory_unlock(key, boxes)
                state = self._state or {}
                locked = []
                for key, reason in rules.items():
                    box = boxes.get(key)
                    if box is None:
                        continue
                    if str(state.get(key)) in self._INSTALLED:
                        # installed on the source: the disc read set the box (installed, kept on) and the blocker says
                        # why; a lock from an earlier disc would hand back that disc's state at 128 MB
                        self._memory_locks.pop(key, None)
                        continue
                    badge = self._badges.get(key)
                    lock_badge = console_memory.lock_badge(reason, key)
                    tip = self._memory_lock_tip(key, reason)
                    if key not in self._memory_locks or box.isEnabled() or (badge is not None and badge.text() != lock_badge):
                        badge_text = badge.text() if badge is not None else None
                        if badge_text is not None and badge_text.startswith(console_memory.LOCK_PREFIX):
                            badge_text = self._static_badges.get(key, "")
                        old_tip = box.toolTip()
                        if old_tip == tip:
                            old_tip = box.accessibleDescription()
                        # first lock, or the disc read (gate) or another rule changed the box since: keep what it is now
                        self._memory_locks[key] = (box.isEnabled(), old_tip, badge_text)
                    locked.append((key, box, lock_badge, tip))
                # pass 1: remember every tick first (unticking a parent such as 128 MB memory clears its children), then untick
                self._memory_ticks.update(key for key, box, _badge, _tip in locked if box.isChecked())
                ticked = {key for key, box in boxes.items() if box.isChecked()}
                for key, box, _badge, _tip in locked:
                    if box.isChecked():
                        box.setChecked(False)
                self._lite_ticks.update(key for key in ticked - set(rules) if not boxes[key].isChecked())   # went with a parent
                for key, box, lock_badge, tip in locked:   # pass 2: grey out with the plain reason
                    box.setEnabled(False)
                    box.setToolTip(tip)
                    self._set_badge(key, lock_badge)
                # b82: allowed at 64 MB but never run there: the box stays as it is and the page says so
                for key in console_memory.untested_64():
                    box = boxes.get(key)
                    if box is not None and key not in rules and box.isEnabled():
                        self._set_badge(key, console_memory.UNTESTED_BADGE)
            elif self._memory_locks:
                keys = list(self._memory_locks)
                for key in keys:
                    self._memory_unlock(key, boxes)
                for key in keys:
                    box = boxes.get(key)
                    if key in self._memory_ticks and box is not None and box.isEnabled():
                        box.setChecked(True)
                self._memory_ticks.clear()
            if target == 128 and getattr(self, "_recommended_64_applied", False):   # only on the way back from the set
                self._recommended_64_applied = False
                self._repair_128_dependencies(boxes)
            if target != 64:
                # b82: back at 128 MB the untested-at-64 options get the tick the recommended set took, and their own
                # badge, or the note that they are untested without the 128 MB memory option (the retail-size heap)
                memory_box = boxes.get("k128_memory")
                small_heap = memory_box is not None and not memory_box.isChecked()
                notes = (console_memory.UNTESTED_BADGE, console_memory.UNTESTED_HEAP_BADGE)
                for key in sorted(console_memory.untested_64()):      # a parent sorts before its child
                    box = boxes.get(key)
                    badge = self._badges.get(key)
                    if key in self._untested_64_ticks and box is not None and box.isEnabled() and not box.isChecked():
                        box.setChecked(True)
                    if badge is None or box is None or not box.isEnabled():
                        continue
                    static = self._static_badges.get(key, "")
                    if small_heap and badge.text() in (static, *notes):
                        self._set_badge(key, console_memory.UNTESTED_HEAP_BADGE)
                    elif badge.text() in notes:
                        self._set_badge(key, static)
                self._untested_64_ticks.clear()
                for key in sorted(self._lite_ticks):     # after the locks: a parent is on again by now
                    if key in boxes and boxes[key].isEnabled():
                        boxes[key].setChecked(True)
                self._lite_ticks.clear()
            self._set_edition_notes_box(target, boxes)
            self._refresh_memory_display(target)
            self.memory_locks_changed.emit()
        finally:
            self._memory_applying = False

    def _repair_128_dependencies(self, boxes: dict) -> None:
        """Back at 128 MB after the recommended 64 MB set, a choice the round trip kept gets back what it needs (review,
        12/10; only after that set, so a project or a user's own choices are never changed here: Experimental, the
        recommended 64 MB set, then 128 MB left Simulated injuries on Realistic without Simulated season realism, Helmet
        side numbers without Hair styles, and the gadget player without the SPECIAL rows). The same ticks a click on those choices makes; nothing else moves."""
        mode = getattr(self, "qb_injury_mode", None)
        if mode is not None and mode.isEnabled() and mode.currentData() in ("realistic", "custom"):
            for key in ("sim_realism", "k128_memory"):
                parent = boxes.get(key)
                if parent is not None and parent.isEnabled() and not parent.isChecked():
                    parent.setChecked(True)
                    r62_ui.tick_default_children(key, self._requirement_box)
        # Helmet side numbers (128 MB only, given back from the memory ticks) need Hair styles, which the set turned off
        # (b81 helmets: and so do the Guardian Caps)
        hair = boxes.get("hair_styles")
        for child in (boxes.get("helmet_side_numbers"), boxes.get("guardian_caps_2026"),
                      boxes.get("super_bowl_patches")):
            if (child is not None and hair is not None and child.isChecked() and child.isEnabled()
                    and not hair.isChecked() and hair.isEnabled()):
                hair.setChecked(True)
        gadget, rows = boxes.get("gadget_play"), getattr(self, "depth_chart_rows_check", None)
        if (gadget is not None and rows is not None and gadget.isChecked() and gadget.isEnabled()
                and not rows.isChecked() and rows.isEnabled() and not self._installed("depth_chart_rows")):
            rows.setChecked(True)

    _EDITION_NOTES_128_TIP = ("For the 64 MB edition only: it changes the compact game's Delete and load messages for a "
                              "128 MB save. Choose Console memory 64 MB to use it.")

    def _set_edition_notes_box(self, target: int, boxes: dict) -> None:
        """review (12/10): the 64 MB save messages could be ticked at 128 MB and built into a 128 MB disc. Only a box
        this rule itself disabled is given back at 64 MB; a box the disc read disabled (installed, unavailable) is left as
        the disc read set it (Review 12/10)."""
        box = boxes.get("edition_save_notes")
        if box is None:
            return
        if target == 128:
            if box.isEnabled():
                self._edition_notes_tip = box.toolTip()
                self._edition_notes_locked = True
                box.setChecked(False)
                box.setEnabled(False)
                box.setToolTip(self._EDITION_NOTES_128_TIP)
            elif getattr(self, "_edition_notes_locked", False) and box.isChecked():
                box.setChecked(False)          # locked by this rule: nothing may tick it at 128 MB
        elif getattr(self, "_edition_notes_locked", False):
            self._edition_notes_locked = False
            box.setEnabled(True)
            box.setToolTip(getattr(self, "_edition_notes_tip", ""))

    def _memory_unlock(self, key: str, boxes: dict) -> None:
        enabled, tip, badge_text = self._memory_locks.pop(key)
        box = boxes.get(key)
        if box is None:
            return
        box.setEnabled(enabled)
        box.setToolTip(tip)
        if badge_text is not None:
            self._set_badge(key, badge_text)

    def _memory_cost_label(self, key: str):
        """The option's 64 MB memory line under its helper text (made the first time it is needed), or None."""
        label = self._memory_cost_labels.get(key)
        if label is not None:
            return label
        helper = self._helpers.get(key)
        row = helper.parentWidget() if helper is not None else None
        layout = row.layout() if row is not None else None
        if layout is None:
            return None
        label = QLabel("")
        label.setObjectName("optionBadge")   # the same small pill as the qualifier badge above it
        label.setWordWrap(True)
        label.setContentsMargins(30, 0, 0, 0)
        label.setAccessibleName("Memory this option costs at 64 MB")
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(label)
        line.addStretch(1)
        layout.insertLayout(layout.indexOf(helper) + 1, line)
        self._memory_cost_labels[key] = label
        return label

    def _refresh_memory_display(self, target: int) -> None:
        sixty_four = target == 64
        self.console_memory_note.setText(console_memory.NOTE_64 if sixty_four else console_memory.NOTE_128)
        self.memory_budget_label.setVisible(sixty_four)
        self.memory_recommended_button.setVisible(sixty_four)
        self.memory_recommended_button.setEnabled(sixty_four and self._task is None)
        if not sixty_four:
            self._memory_budget_timer.stop()
            self.memory_action_label.hide()
            self.memory_roster_label.hide()
            for label in self._memory_cost_labels.values():
                label.hide()
            return
        plan = self.plan()
        fitted = console_memory.roster_fit_applies(plan) and not console_memory.roster_fit_problem(plan)
        self.memory_roster_label.setText(console_memory.ROSTER_FIT_NOTE if fitted else "")
        self.memory_roster_label.setVisible(fitted)
        if console_memory.model() is None:
            self.memory_budget_label.setText(console_memory.budget_line(None))
            return
        identity = self._memory_identity()
        if identity != self._memory_budget_identity:
            self._memory_budget_identity = identity
            self._memory_budget_result = None
            self._memory_budget_timer.start()
        if self._memory_budget_result is None:
            self.memory_budget_label.setText(console_memory.CHECKING)
            return
        prediction, costs = self._memory_budget_result
        rules = console_memory.requires_128()
        costs = {key: size for key, size in costs.items() if key not in rules}
        for key, size in costs.items():
            label = self._memory_cost_label(key)
            if label is not None:
                label.setText(console_memory.cost_text(size))
                label.show()
        for key, label in self._memory_cost_labels.items():
            if key not in costs:
                label.hide()
        self.memory_budget_label.setText(console_memory.NO_ESTIMATE if prediction is None else
                                         console_memory.budget_line(prediction, labels=self._memory_label))

    def _memory_plan(self):
        """The plan the memory model is asked about: the page's plan as a 64 MB build makes it (forced-off options off,
        roster edits that grow the roster file fitted to the original size)."""
        return console_memory.model_plan(self.plan())

    def _memory_identity(self) -> str:
        return console_memory.identity(self._memory_plan())

    def _start_memory_budget(self) -> None:
        if self.console_memory() != 64 or console_memory.model() is None:
            return
        plan = self._memory_plan()
        identity = console_memory.identity(plan)
        if identity != self._memory_budget_identity:
            return   # the selection moved on; its own refresh scheduled the next check
        if self._memory_budget_tasks:
            return   # one estimate at a time: the reply starts the next one for whatever is selected then
        self._memory_budget_serial += 1
        token = self._memory_budget_serial

        def work(_progress):
            try:
                return token, identity, console_memory.predict(plan), console_memory.option_costs(plan)
            except Exception:  # noqa: BLE001 - a model that cannot answer gives no prediction, never a crash
                return token, identity, None, {}
        task = _Task(work)
        self._memory_budget_tasks[token] = task
        task.signals.finished.connect(self._memory_budget_reply)
        self._pool.start(task)

    @pyqtSlot(object)
    def _memory_budget_reply(self, reply) -> None:
        token, identity, prediction, costs = reply
        self._memory_budget_tasks.pop(token, None)
        if identity != self._memory_budget_identity:
            if self._memory_budget_result is None and self.console_memory() == 64:
                self._start_memory_budget()   # the selection changed while this one ran: ask about the current one
            return
        self._memory_budget_result = (prediction, costs)
        self._refresh()

    def wait_for_memory_budget(self, timeout_ms: int = 60000) -> bool:
        """Finish the pending 64 MB estimate now (tests, and anything that must read the line at once)."""
        if self._memory_budget_timer.isActive():
            self._memory_budget_timer.stop()
            self._start_memory_budget()
        done = True
        for _round in range(4):   # a reply may start one more estimate for a selection that changed meanwhile
            done = self._pool.waitForDone(timeout_ms) and done
            QApplication.processEvents()
            if not self._memory_budget_tasks:
                break
        return done and not self._memory_budget_tasks

    def _memory_blocker(self) -> str:
        """Why a 64 MB Make my disc cannot run, or ""."""
        if self.console_memory() != 64:
            return ""
        installed = self._memory_installed_blockers()
        if installed:
            names = ", ".join(self._short_label(key) for key in installed)
            return (f"This disc already has {names}, which needs 128 MB, and a build cannot take it off. Make the 64 MB "
                    "disc from your unmodified game disc, or choose Console memory 128 MB.")
        problems = console_memory.problems(self.plan(), labels=self._memory_label, fit=False)
        if problems:
            return " ".join(problems)
        if console_memory.model() is None:
            return ""
        if self._memory_budget_result is None or self._memory_budget_identity != self._memory_identity():
            return console_memory.CHECKING
        prediction = self._memory_budget_result[0]
        if prediction is not None and console_memory.refuses(prediction):
            return console_memory.refusal(prediction, labels=self._memory_label)
        return ""

    def apply_recommended_64(self) -> dict[str, list[str]]:
        """Apply the memory model's recommended 64 MB set to the page (64 MB target; the boxes it turns off or on)."""
        profile = console_memory.recommended_profile(self.plan())
        self.set_console_memory(64)   # the target's own rules first: they remember what they turn off for 128 MB
        self._recommended_64_applied = True   # the way back to 128 MB repairs what the set's choices leave unmet
        boxes = self._boxes()
        changed_off, changed_on, skipped = [], [], []
        # b82: what is ticked now among the options that are only untested at 64 MB (their ticks come back at 128 MB)
        untested_ticked = {key for key in console_memory.untested_64()
                           if boxes.get(key) is not None and boxes[key].isChecked()}
        if "my_career_home" in profile and profile["my_career_home"] != self._my_career_home:
            self._my_career_home = profile["my_career_home"]
            (changed_on if self._my_career_home else changed_off).append("my_career_home")
        # plan fields this page sets from a box of another name
        aliases = {"calendar_engine": "season_cap"}

        def wanted(key, value):
            return (value == "matte" if key == "helmet_finish" else
                    value != "retail" if key in ("music_policy", *r62_ui.LEVELS) else bool(value))
        # a few passes: a box another rule ticks again (Scorebug while Scorebug effects is still on) is unticked next pass
        for _round in range(3):
            moved = False
            for key, value in profile.items():
                if key == console_memory.FIELD:
                    continue
                if key == "speed_threshold" and hasattr(self, "speed_threshold_spin"):
                    if self.speed_threshold_spin.isEnabled() and self.speed_threshold_spin.value() != int(value or 0):
                        self.speed_threshold_spin.setValue(int(value or 0))
                        (changed_on if value else changed_off).append(key)
                        moved = True
                    continue
                box = boxes.get(aliases.get(key, key))
                if box is None or key in ("realistic_flight", "arc_by_distance"):
                    continue
                want = wanted(key, value)
                if want == box.isChecked():
                    continue
                if want and not box.isEnabled():
                    if key not in skipped:
                        skipped.append(key)
                    continue
                box.setChecked(want)
                moved = True
                record = changed_on if want else changed_off
                name = aliases.get(key, key)
                if name not in record:
                    record.append(name)
                if key == "cpu_money_downs" and want and self.cpu_money_downs_level.findData(value) >= 0:
                    self.cpu_money_downs_level.setCurrentIndex(self.cpu_money_downs_level.findData(value))
            if not moved:
                break
        # the set's own choices stay at 128 MB; what the 64 MB target itself took away still comes back there
        self._memory_ticks.difference_update(set(profile) - set(console_memory.requires_128()))
        self._untested_64_ticks.update(key for key in untested_ticked if not boxes[key].isChecked())
        self._refresh()
        if not profile or set(profile) <= {console_memory.FIELD, *console_memory.requires_128()}:
            text = ("Recommended 64 MB set: the memory model has no recommendation in this build, so only the options that "
                    "need 128 MB are off.")
        else:
            def names(keys, limit=8):
                shown = ", ".join(self._short_label(key) for key in keys[:limit])
                return shown + (f" and {len(keys) - limit} more (unticked below)" if len(keys) > limit else "")
            parts = []
            if changed_off:
                parts.append(f"turned off {len(changed_off)}: " + names(changed_off))
            if changed_on:
                parts.append("turned on " + names(changed_on))
            if skipped:
                parts.append("not available on this disc: " + names(skipped))
            text = ("Recommended 64 MB set applied: " + ("; ".join(parts) if parts else "your selection already matched it")
                    + ". Review the list below, then Make my disc.")
        self.memory_action_label.setText(text)
        self.memory_action_label.show()
        return {"off": changed_off, "on": changed_on, "skipped": skipped}

    def has_work(self) -> bool:
        p = self.plan()
        if self._sim_qb_injury_change():
            return True
        if any(getattr(p, key) for key in VENUE_BUILD_KEYS):
            return True
        if p.custom_intro:  # b76-i1
            return True
        if p.modern_venues_2026:  # b76-u4
            return True
        if p.espn_marks_2026:
            return True
        if p.espn_wipes_boards_2026:  # b76-p2
            return True
        if p.kick_meter_2026:  # b76-km
            return True
        if p.modern_goalposts:  # b77-v1
            return True
        if p.modern_coaches:  # b77-co1
            return True
        if p.hair_styles:  # b775-hs1
            return True
        if p.modern_fans:  # b77-fr1
            return True
        if p.modern_officials:  # b77-rf1
            return True
        if p.title_shield_2026:  # b81 GAPS 67
            return True
        if p.start_screen_2028:  # b81
            return True
        return bool(self.softdrink_project_check.isChecked() or self._include_session_project() or p.throw or p.catch_slider or p.accel_ramp or p.draft_ai or p.returner_fix or p.progression or p.franchise_economy
                    or any(getattr(p, key) for key in BUILD_KEYS if key not in r62_ui.LEVELS) or p.cpu_money_downs != "retail" or p.scorebug_runtime or p.momentum > 0 or p.defensive_try or p.zone_drop_cap or p.all_stadiums or p.coverage_slider or p.scramble_tuning or p.flatter_deep_ball or p.chop_block_toggle or p.team_names_2026 or p.music_shuffle or p.practice_squad_screen or p.abilities or p.qb_spy or p.music_policy != "retail" or p.music_unlock or p.music_userlist or p.music_project or p.music_library or p.edge_rename or p.screen_timing is not None or p.hires_pack or p.guardian_cap or p.scorebug or p.scheme_labels or p.camera or p.kick_rules or p.kick_power or p.position_pools or p.depth_roles or p.depth_chart_rows
                    or p.kickoff_alignment or p.dynamic_kickoff or p.xbe_space or p.kickoff_relocated or p.season_cap or p.season_2026 or p.widescreen or p.overtime or p.team_column or p.seven_on_seven or p.team_history or p.career_stats or p.position_row or p.probowl_order or p.elbow_options or p.the1wam_lineman_rating or p.xemu_display_list_fix or p.resource_load_guard or p.loader_wakeup_fix or p.rb_rename or p.name_keyboard or p.penalties or p.uniform_choice or p.team_sleeves or p.kick_laces or p.punter_holder or p.franchise_practice or p.practice_squad or p.depth_locks or p.prospect_names or p.player_star or p.player_tags or p.roster_edits or p.espn25_plan
                    or p.commentary or p.playbook_packs or self._helmet_finish_changed()
                    or p.weather_plan or self._weather_haze_changed() or self._number_kerning_changed() or self._modern_color_changed() or self._modern_arrowhead_changed() or self._modern_metlife_changed() or self._modern_metlife_model_changed() or self._modern_helmets_changed() or p.trim_intro_videos or p.cpu_scrambles == "modern"
                    or bool(self._speed_separation_chosen())
                    # standalone steps of mod_build the list above never named: ticked alone, each was refused as "nothing is selected"
                    or p.espn25_rosters or bool(p.honors_history) or p.trophy_room)

    def _qb_room_needs_on(self):
        """b81 qb34: depth chart locks and SPECIAL rows ticked or already on the disc (the room's plan needs)."""
        return all(getattr(self, key + "_check").isChecked() or self._installed(key)
                   for key in ("depth_locks", "depth_chart_rows"))

    def _qb_trades_needs_on(self):
        """b81 qb34 (the trades review's F1): 4b's needs ticked or already on the disc: the 2026 season (its NFL week 9
        trade deadline), the franchise economy, reserve save compatibility and modern injured reserve."""
        season = self.season_check.isChecked() or (self._state or {}).get("trade_deadline") == "applied"
        boxes = {key: getattr(self, key + "_check", None) for key in ("franchise_economy", "practice_squad",
                                                                        "modern_injured_reserve")}
        return season and all((box is not None and box.isChecked()) or self._installed(key) for key, box in boxes.items())

    def _sim_qb_injury_change(self):
        if not self.qb_injury_mode.isEnabled():
            return ""
        mode = self.qb_injury_mode.currentData()
        if mode is None:
            return ""
        installed = (self._state or {}).get("sim_qb_injury_settings") or {}
        # b81 qb34: the control also sets the quarterback room rules, so a disc whose rules differ is a change too.
        room_status = ((self._state or {}).get("qb_room_settings") or {}).get("status")
        # An earlier revision's page ("previous") is always a change: the edit upgrades or removes it.
        room_now = {"applied": "realistic", "previous": "previous"}.get(room_status, "retail")
        room_wanted = "realistic" if mode in ("realistic", "custom") and self._qb_room_needs_on() else "retail"
        if room_now == "realistic" and room_wanted == "realistic":
            # b81 qb34 (D3/D4 hand-over): a disc whose rules carry another stage set (an earlier Studio's Realistic, 67)
            # is a change too: the edit rewrites the set the Studio installs now.
            room = mod_build._core_module("nfl2k5_qb_room")
            above_zero = mode == "realistic" or (mode == "custom" and self.qb_injury_rate.value() > 0)
            stages_now = ((self._state or {}).get("qb_room_settings") or {}).get("stages")
            trades = above_zero and self._qb_trades_needs_on()           # 383 where 4b's needs are on, else 367
            wanted = room.studio_stages(above_zero, True, trades) if trades else room.studio_stages(above_zero, True)
            if room is not None and stages_now != wanted:
                room_now = "previous"
        # An earlier revision (slice 1, quarterbacks only) at the same mode is still a change: Build upgrades it.
        current = mode == "retail" or installed.get("revision") == _sim_qb_injuries.REVISION
        if mode == installed.get("mode", "retail") and current and room_now == room_wanted and (
                mode != "custom" or self.qb_injury_rate.value() == installed.get("custom_rate")):
            return self._cpu_trades_change(mode)  # b81 trades-all: the copy may still change the computer trades
        detail = mode.title()
        if mode == "custom":
            detail += f", {self.qb_injury_rate.value():.3f}%"
        return f"Simulated injuries ({detail})"

    def _cpu_trades_wanted(self, mode):
        """b81 trades-all (R6): what the copy does to computer trades at every position with this quarterback mode:
        "realistic", "retail" or None (kept, or left out because their needs are off). Unnamed, they follow the
        quarterback option as mod_build._cpu_trades_plan does: Realistic where the room's who-starts rules ride with
        injuries above zero, Retail otherwise."""
        named = self.cpu_trades_mode.currentData() if self.cpu_trades_mode.isEnabled() else None
        if named is None:
            if mode is None:
                return None
            above_zero = mode == "realistic" or (mode == "custom" and self.qb_injury_rate.value() > 0)
            room_rules = self._qb_room_needs_on() or not mod_build._piece3_bits()
            named = "realistic" if above_zero and room_rules else "retail"
        if named == "realistic" and not self._qb_trades_needs_on():
            return None  # the build leaves them out with the owner's note
        return named

    def _cpu_trades_change(self, mode):
        wanted = self._cpu_trades_wanted(mode)
        installed = (self._state or {}).get("cpu_trades_settings") or {}
        now = "realistic" if installed.get("status") == "applied" else "retail"
        return "" if wanted is None or wanted == now else f"Computer trades ({wanted.title()})"

    def _speed_separation_chosen(self) -> int:
        """The Speed separation strength the player set (0 = off).

        It is a number row, not a check box, so it has to be counted here by hand: without it a build with only this
        row set was refused as "nothing is selected", and no summary (the Make my disc? dialog, the Build selection
        line, Copy Build summary) named it. A locked row (the disc already carries it, or it cannot be changed on this
        source) is not a change to make, so only an enabled row counts."""
        spin = getattr(self, "speed_threshold_spin", None)
        return int(spin.value()) if spin is not None and spin.isEnabled() else 0

    def _helmet_finish_changed(self) -> bool:
        """True when the chosen finish differs from what the source carries (a Glossy restoration counts)."""
        combo = getattr(self, "helmet_finish_combo", None)
        state = (self._state or {}).get("helmet_finish")
        return bool(combo is not None and combo.isEnabled() and state in ("retail", "applied")
                    and combo.currentData() != ("matte" if state == "applied" else "glossy"))

    def _refresh_team_names_details(self, *_args) -> None:
        """Show the names the option will write for the current Keep Washington Redskins choice (b81 W4)."""
        label = self._detail_labels.get("team_names_2026")
        if label is None:
            return
        text = self._team_names_details(self.keep_washington_redskins_check.isChecked())
        label.setText(option_texts.plain_details(text))

    @staticmethod
    def _team_names_details(keep_washington: bool = False) -> str:
        """The 2026 names the option writes; ``keep_washington`` shows the plan with Washington left as the retail Redskins."""
        from mod_editor.core import nfl2k5_team_names_2026 as names
        try:
            data = names.manifest(keep_washington=keep_washington)
        except (OSError, ValueError) as exc:
            return "Team-name preview unavailable: " + str(exc)

        def label(row):
            return f"{row['city']} {row['nickname']} ({row['abbreviation']})"
        changed = [team for team in data["teams"] if team["retail"] != team["written"]]
        lines = ["2004 disc name / 2026 name written (code):"]
        if keep_washington:
            lines.insert(0, "Keep Washington Redskins is ticked: Washington keeps its retail name, code and menu colours.")
        lines.extend(f"{label(team['retail'])} / {label(team['written'])}" for team in changed)
        books = [team["written"]["label_abbreviation"] for team in changed
                 if team["written"]["label_abbreviation"] != team["written"]["abbreviation"]]
        if books:
            lines.append("Playbook files keep their names: " + ", ".join(f"{code}-pb.iff" for code in books) + ".")
        lines.append("Schedules, Thanksgiving hosts, saved playbooks and NFL Moments find teams "
                     "through patched lookups in default.xbe, so old saves keep working.")
        lines.append("Menu colours: the 32 teams, the NFL, AFC and NFC take their 2026 colours in the menu colour table.")
        return "\n".join(lines)

    def selected_labels(self) -> list[str]:
        """The short names of every ticked change, in page order."""

        if self._v09_selected():
            labels = [self._short_label(k) for k in mod_build.V09_UPDATE_CHOICES if self._boxes()[k].isChecked()]
            medical = self._sim_qb_injury_change()
            return labels + [medical] if medical else labels
        if self._sim_qb_only_selected():
            # b81 relrev M1: the single-setting copy changes the injury option only; the ticked boxes beside it are the
            # options the disc already carries, which Make my disc? used to list as changes
            return [self._sim_qb_injury_change()]
        labels = []
        for key, box in self._boxes().items():
            if key in ("realistic_flight", "arc_by_distance"):
                continue
            if box.isChecked():
                text = box.text().replace("&&", "&")
                if key == "momentum":
                    text += f" ({self.momentum_level.currentData()})"
                if key == "screen_timing":
                    text += f" ({self.screen_timing_combo.currentText()})"
                if key == "hires_pack":
                    text += f" ({self.hires_scale_combo.currentText()}, {self.hires_target_combo.currentText()}, {self.hires_folder_field.text().strip()})"
                if key == "throw":
                    text += f" ({self.ceiling_spin.value()} yd)"
                if key == "modern_everbank_construction" and not self.modern_everbank_check.isChecked():
                    continue  # b780-uxfix: a sub-option is a change only with its stadium ("Selected: 1 change" with none ticked)
                if key == "weather_haze" and not self._weather_haze_changed():
                    continue
                if key == "number_kerning" and not self._number_kerning_changed():
                    continue
                if key == "modern_color" and not self._modern_color_changed():
                    continue
                if key == "modern_arrowhead" and not self._modern_arrowhead_changed():
                    continue
                if key == "modern_metlife" and not self._modern_metlife_changed():
                    continue
                if key == "modern_venues_2026" and not self._modern_venues_changed():
                    continue
                if key == "modern_metlife_model" and not self._modern_metlife_model_changed():
                    continue
                if key == "modern_helmets" and not self._modern_helmets_changed():  # b76-hm
                    continue
                if key == "espn_marks_2026" and not self._espn_marks_changed():
                    continue
                if key == "espn_wipes_boards_2026" and not self._espn_wipes_boards_changed():  # b76-p2
                    continue
                if key == "kick_meter_2026" and not self._kick_meter_changed():  # b76-km
                    continue
                if key == "modern_goalposts" and not self._modern_goalposts_changed():  # b77-v1
                    continue
                if key == "modern_coaches" and not self._modern_coaches_changed():  # b77-co1
                    continue
                if key == "hair_styles" and not self._hair_styles_changed():  # b775-hs1
                    continue
                if key in ("rain_snow", "snow_ground") and not self._weather_changed(key, box):  # b81
                    continue
                if key == "helmet_side_numbers" and not self._helmet_side_numbers_changed():  # b81 helmet-sides
                    continue
                if key == "guardian_caps_2026" and not self._guardian_caps_changed():  # b81 helmets
                    continue
                if key == "super_bowl_patches" and not self._super_bowl_patches_changed():  # b81
                    continue
                if key == "modern_fans" and not self._modern_fans_changed():  # b77-fr1
                    continue
                if key == "modern_officials" and not self._modern_officials_changed():  # b77-rf1
                    continue
                if key == "title_shield_2026" and not self._title_shield_2026_changed():  # b81 GAPS 67
                    continue
                if key == "start_screen_2028" and not self._start_screen_2028_changed():  # b81
                    continue
                if key == "decided_clock":
                    text += f" ({self.decided_clock_margin.currentData()} points, {self.decided_clock_seconds.currentData()} seconds)"
                if key == "helmet_finish" and not self._helmet_finish_changed():
                    continue
                labels.append(text)
        if self._weather_haze_changed() and not self.weather_haze_check.isChecked():
            labels.append("Original haze on dry days")
        if self._modern_color_changed() and not self.modern_color_check.isChecked():
            labels.append("Original colors & lighting (start from the original disc)")
        strength = self._speed_separation_chosen()
        qb_label = self._sim_qb_injury_change()
        if qb_label:
            labels.append(qb_label)
        if strength:
            labels.append(f"{speed_threshold_ui.CAPTION} ({strength})")
        if self.cpu_scrambles_level.currentData() == "modern":
            labels.append(option_texts.CPU_SCRAMBLES_LABEL + ": Modern")
        if self.star_players:
            labels.append(f"star players ({len(self.star_players)})")
        if self.commentary:
            labels.append(f"commentary lines ({len(self.commentary)})")
        if self.playbook_packs:
            labels.append(self._playbook_label())
        return labels

    def _playbook_label(self, *, files: bool = False) -> str:
        """The pack line: plain pack count, or Modern N, Classic M once a disc is open and books are chosen."""

        info = self.book_set_info()
        if info is None or not (info["modern_count"] or info["incomplete_teams"]):
            count = len(self.playbook_packs)
            return f"playbook packs: {count}" if files else f"playbook packs ({count})"
        managed = {path.name for path in mod_build.softdrink_book_paths(info["per_team"])}
        other = sum(pack_file_name(path) not in managed for path in self.playbook_packs)
        text = book_set_status_text(info)
        if other:
            text += f"; {other} other pack{'s' if other != 1 else ''}"
        return f"playbooks: {text}" if files else f"playbooks ({text})"

    def blocker(self) -> str:
        """Why Make my disc is unavailable, or "" when it can run (most blocking first)."""

        if self._task is not None:
            return "Wait for the current build to finish."
        if self.disk_space_box.removing:
            return "Wait until the kept files are removed."
        denial = self.operation_guard() if self.operation_guard is not None else None
        if denial:
            return denial
        if self._reading:
            return "Reading disc…"
        reason = rebuild_only_reason(self._state or {})
        if reason and not self._v09_selected() and not self._sim_qb_only_selected():
            return self._in_place_blocker(reason)   # b81 relrev M1: the injuries copy is exempt as the v0.9 update is
        if self.softdrink_project_check.isChecked():
            if not self.softdrink_project_field.text().strip() or not platform_compat.io_path(self.softdrink_project_field.text()).is_file():
                return "Choose an existing SOFTDRINK league project, or turn off Include SOFTDRINK league artwork."
            if self.hires_pack_check.isChecked():
                return mod_build.HIRES_LEAGUE_ARTWORK
        for child, parents in ANNIVERSARY_DEPENDENCIES.items():
            child_box = getattr(self, child + "_check")
            # b780 studio1: a ticked box that is greyed out is installed on the disc, not asked for, and a base the disc
            # already carries is met. Both were treated as missing, so on the released v0.8 disc (era rules installed, the
            # kickoff, defensive try and overtime boxes unticked as installed) Make my disc was blocked for every choice.
            if child_box.isChecked() and child_box.isEnabled():
                missing = [getattr(self, key + "_check").text() for key in parents
                           if not getattr(self, key + "_check").isChecked() and not self._installed(key)
                           and not (key in PREVIOUS_UPGRADE_KEYS and (self._state or {}).get(key) == "previous")]
                if missing:
                    return child_box.text() + " requires: " + ", ".join(missing) + "."
        if self._menu_film() and not self.crib_reclaim_check.isChecked() and not self._installed("crib_reclaim"):
            return (f"{self.menu_look_check.text()} shows a film behind the main menu, which takes the place of the Crib movies. "
                    f"Tick {self.crib_reclaim_check.text()}, or untick {self.menu_look_check.text()}.")
        gadget = self.gadget_play_check   # b81 relrev M3: said here, never by the build after Make my disc?
        if (gadget.isChecked() and gadget.isEnabled() and not (self._state or {}).get("v09_standard_update")
                and not self.depth_chart_rows_check.isChecked() and not self._installed("depth_chart_rows")):
            return ("The gadget player on gadget plays needs SPECIAL: 13 rows (its GAD row). Tick SPECIAL: 13 rows, or "
                    "untick the gadget player.")
        if self.historic_stock_books_check.isChecked() and self.playbook_pair_check.isChecked():
            return "Choose stock historic books or separate offensive and defensive playbooks."
        if self._include_session_project():
            from mod_editor.core.nfl2k5_model_project import validate_build_plan
            from mod_editor.core.errors import ValidationError
            try:
                session = self._facade._session
                plan = replace(self.plan(), hires_pack=False)
                validate_build_plan(plan, session)
            except (ValueError, ValidationError) as exc:
                return str(exc)
            if plan.modern_board_kit:
                revision = getattr(session, "mutation_revision", None)
                key = (id(session), revision)
                cached = getattr(self, "_board_cache", None)
                if revision is None or cached is None or cached[0] != key:
                    try:
                        targets = getattr(session, "modified_stadium_asset_ids", None)
                        if targets is None:
                            document = session.canonical_document()
                        else:
                            document = {"edits": [{"kind": "stadium_geometry" if target.endswith(".geometry")
                                                   else "stadium_texture", "target": target} for target in targets]}
                        mod_build.preflight_project_options(plan, document)
                        problem = ""
                    except (ValueError, ValidationError):
                        problem = "Turn off Modern stadium boards to keep the stadium edits in your open project."
                    self._board_cache = (key, problem)
                if self._board_cache[1]:
                    return self._board_cache[1]
            clubs = own_play_conflicts(self._facade)       # said now, not after the whole artwork stage
            if clubs:
                return own_plays_problem(clubs) + " " + classic_choice_words(clubs)
        conflicts = getattr(self, "_playbook_blockers", ())
        if conflicts:
            return " ".join(conflicts)
        if len(self.playbook_packs) > 1:
            problem = _offense_conflict(self.playbook_packs)
            if problem:
                return problem
        source = self.source_field.text().strip()
        if not source:
            return "Open your game disc (top right), or choose a disc / default.xbe above."
        gone = self._missing_source_reason(source)
        if gone:
            return gone
        # Recovery may have gone back to the disc this chain started from, so
        # every check below reads the file the page is actually on now.
        source = self.source_field.text().strip()
        if self._state is None:
            return "Waiting for the disc to be read."
        for key in ("music_project", "music_library"):
            if getattr(self, key + "_check").isChecked() and not getattr(self, key + "_field").text().strip() and not (key == "music_project" and self._include_session_project()):
                return "Choose a " + key.replace("_", " ") + " before building."
        if self.hires_pack_check.isChecked() and not self.hires_folder_field.text().strip():
            return "Choose your Hi-res artwork folder before building."
        if self.hires_pack_check.isChecked():
            if self._hires_budget_identity != self._hires_identity() or self._hires_budget_receipt is None:
                return self._hires_budget_error or "Checking the selected Hi-res memory budget."
            if "scorebug" in self._hires_budget_receipt.get("families", {}):
                if self.scorebug_runtime_check.isChecked():
                    return "To keep Scorebug art, turn off Sprite scorebug and ESPN scorebar."
                if self.scorebug_check.isChecked():
                    return "To keep Scorebug art, turn off ESPN scorebar."
        if self.career_stats_check.isChecked() and not self.career_stats_field.text().strip():
            return "Choose a career stats CSV file."
        if self.roster_edits_check.isChecked() and not self.roster_edits_field.text().strip():
            return "Export roster edits on Rosters or choose a JSON file."
        if self.espn25_plan_check.isChecked():
            espn_path = self.espn25_plan_field.text().strip()
            if not espn_path:
                return "Save build edits on Rosters > NFL Moments or choose a plan JSON file."
            problem = self._espn25_plan_problem(espn_path)
            if problem:
                return problem
        if self.weather_plan_check.isChecked():
            problem = self._weather_plan_problem()
            if problem:
                return problem
        if self.custom_intro_check.isChecked():
            problem = self._custom_intro_problem()
            if problem:
                return problem
        if (self.modern_venues_check.isEnabled() and self.modern_venues_check.isChecked()
                and (self._state or {}).get("modern_venues_2026") == "retail"):
            problem = self._modern_venues_problem()
            if problem:
                return problem
        target = self.target_field.text().strip()
        if not target:
            return "Choose where to save the disc."
        if self._name_too_long(target):
            return ("That disc copy name is too long for the drive (a file name can be 255 characters at most). Shorten it, "
                    "or choose another name with Choose….")
        if platform_compat.paths_alias(target, source):
            return "Source and output are the same file. Fix: choose a different output file."
        # b778-bd2: an empty selection used to finish "successfully" with a copy of the
        # source, and Play latest then started that retail image. Refuse before any work.
        if (self._state or {}).get("container") == "xiso" and not self.has_work():
            return ("Nothing is selected, so this would only copy your disc unchanged. Choose a preset or tick at "
                    "least one change, then Make my disc. The Basic, Advanced and Experimental presets add gameplay, "
                    "franchise and presentation changes; for the SOFTDRINK 2K28 rosters, uniforms and stadium art, "
                    "use Share > Install SOFTDRINK 2K28.")
        problem = self._memory_blocker()  # b780-m64b: what a 64 MB build cannot carry, or will not fit
        if problem:
            return problem
        problem = self._plan_rule_blocker()
        if problem:
            return problem
        problem = mod_build.local_output_problem(target)
        if problem:
            return problem
        return ""

    def _plan_rule_blocker(self) -> str:
        """Whatever mod_build.validate_plan refuses for the plan this page would build, said here before Make my disc
        (review, 12/10: Jersey choice over 2026 team names, the 64 MB save notes at 128 MB and the 64 MB round trip
        were refused only after the confirmation). validate_plan also carries the option rules of the engine's first
        checks (mod_build._option_rule_problems). Cached per plan: it can take a few tenths of a second."""
        if getattr(self, "_bulk_depth", 0):
            return ""      # a preset, recipe, project or disc read is being applied: judged once when it ends (review 12/10)
        try:
            plan = self._plan_for_build()
        except (ValueError, TypeError, AttributeError) as exc:
            return str(exc)
        state = self._state or {}
        if plan.modern_metlife_model and state.get("modern_metlife_model") == "retail" and not plan.modern_metlife:
            return "Tick Modern MetLife Stadium or turn off Modern MetLife model."
        # _preview_play_intents returns [] without opening the disc when no pack is selected.
        if plan.read_option_runtime and not plan.playbook_packs:
            return "Click SOFTDRINK option to add the plays or turn off Read option controls."
        document = mod_build.roster_preview(plan.roster_edits)
        if (plan.coach_carousel and state.get("roster_edits") == "retail"
                and not (document.get("coaches") or document.get("staff"))):
            return self.COACH_CAROUSEL_RETAIL_ROSTER
        if "roster_refresh" in document and not plan.position_pools:
            return ("Tick Use EDGE and LB throughout position pickers for this roster update "
                    "or turn off Include exported Rosters edits.")
        problem = self._roster_faces_problem(plan, document)
        if problem:
            return problem
        if plan.espn25_plan:
            # SPECIAL can supply the position change even if the EDGE box is off.
            for key in ("reserves_16", "created_teams_extra", "depth_chart_rows", "position_pools"):
                if getattr(plan, key) and (key != "depth_chart_rows" or plan.position_pools):
                    return f"Turn off {self._boxes()[key].text()} or turn off Use saved NFL Moments edits."
        if plan.music_project and plan.music_library:
            problem = _music_problem(mod_build.input_stamp(plan.music_project))
            if problem:
                return problem
        if plan.my_career_setup and plan.the1wam_lineman_rating:
            problem = _career_problem(mod_build.input_stamp(plan.my_career_setup))
            if problem:
                return problem
        key = (repr(plan), mod_build.input_stamp(plan.roster_edits))
        cached = getattr(self, "_plan_rule_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        try:
            problems = mod_build.validate_plan(plan)
        except ValueError as exc:
            problems = [str(exc)]
        result = problems[0] if problems else ""
        self._plan_rule_cache = (key, result)
        return result

    def _flatter_flight_toggled(self, on):
        if on:
            if not self.throw_check.isChecked():
                self.ceiling_spin.setValue(80)
            self.throw_check.setChecked(True)
            self.realistic_check.setChecked(False)
            self.arc_by_distance_check.setChecked(False)
            self.arc_spin.setValue(0)
        self._refresh()

    def _momentum_toggled(self, on):
        if on:
            if self.accel_check.isChecked():
                self._momentum_legacy_disabled = True
            self.accel_check.setChecked(False)
        self._refresh()

    def _momentum_level_changed(self):
        if self.momentum_level.currentData() > 0:
            self._momentum_last_positive = int(self.momentum_level.currentData())
        legacy = self.accel_check
        if legacy is not None and legacy.isChecked():
            self._momentum_legacy_disabled = True
        self.momentum_check.setChecked(self.momentum_level.currentData() > 0 and self.momentum_check.isEnabled())
        self.accel_check.setChecked(False)
        self._refresh()

    def _refresh(self) -> None:
        if hasattr(self, "music_shuffle_check") and (self._state or {}).get("music_shuffle") in (None, "retail"):
            keep_shuffle_off(self.music_shuffle_check)      # b81: not offered, the menus would stay silent
        if hasattr(self, "qb_injury_mode"):
            state = self._state or {}
            reason = ""
            if self.console_memory() != 128:
                reason = "The 64 MB profile uses the original quarterback simulation."
            elif state.get("container") not in (None, "xiso"):
                reason = "Open a full Xbox disc image to configure simulated injuries."
            elif state.get("sim_qb_injuries") == "foreign":
                reason = "This executable has unrecognized quarterback data. Open a verified source disc."
            elif state.get("qb_room") == "foreign":  # b81 qb34
                reason = "This executable has unrecognized quarterback room data. Open a verified source disc."
            elif state.get("cpu_trades") == "foreign":  # b81 trades-all
                reason = "This executable has unrecognized computer trades data. Open a verified source disc."
            elif (state.get("k128_memory") == "applied"
                  and (state.get("k128_settings") or {}).get("require_128") is False):
                reason = ("This disc allows a 64 MB boot. Build from your retail disc to select the 128 MB "
                          "memory requirement for simulated injuries.")
            elif state.get("sim_realism") in ("foreign", "previous") or state.get("k128_memory") == "foreign":
                reason = "This disc's simulator or 128 MB memory settings cannot be updated. Open a verified source disc."
            elif not all(self._available.get(key, True) and state.get(key) != "unavailable"
                         for key in ("sim_realism", "k128_memory")):
                reason = "Simulated season realism and the 128 MB memory option must be available in this Studio installation."
            elif not self._available.get("sim_qb_injuries", True) or state.get("sim_qb_injuries") == "unavailable":
                reason = "The quarterback simulator option is unavailable in this Studio installation."
            available = not reason
            self.qb_injury_mode.setEnabled(available)
            self.cpu_trades_mode.setEnabled(available)  # b81 trades-all: rides with the quarterback option
            help_text = reason or getattr(self, "_qb_floor_message", "") or self.qb_injury_mode.toolTip()
            if self.qb_injury_help.text() != help_text:
                self.qb_injury_help.setText(help_text)
            selected = (state.get("sim_qb_injury_settings") or {}).get("mode")
            label = "Keep the source setting"
            if selected in ("retail", "realistic", "custom"):
                rate = state["sim_qb_injury_settings"].get("custom_rate")
                label += f" (Custom, {rate:.3f}%)" if selected == "custom" and rate is not None else f" ({selected.title()})"
            if self.qb_injury_mode.itemText(0) != label:
                self.qb_injury_mode.setItemText(0, label)
            custom = available and self.qb_injury_mode.currentData() == "custom"
            for control in (self.qb_injury_rate_label, self.qb_injury_rate, self.qb_injury_rate_help):
                control.setVisible(custom)
        if hasattr(self, "stock_age_combo") and hasattr(self, "season_check"):
            self.stock_age_combo.setVisible(self.progression_check.isChecked() and self.season_check.isChecked())
        if hasattr(self, "uniform_choice_mode"):
            uniform_state = (self._state or {}).get("uniform_choice")
            if uniform_state == "applied":
                uniform_mode = (self._state or {}).get("uniform_choice_mode")
                # Saved choices restore after source inspection. Keep the
                # disabled selector faithful to the installed executable too.
                blocked = self.uniform_choice_mode.blockSignals(True)
                self.uniform_choice_mode.setCurrentIndex(
                    self.uniform_choice_mode.findData(uniform_mode))
                self.uniform_choice_mode.blockSignals(blocked)
            else:
                uniform_mode = (self.uniform_choice_mode.currentData()
                                if self.uniform_choice_check.isChecked() else "")
            self.uniform_choice_check.setText(r62_ui.uniform_choice_caption(uniform_mode))
            self.uniform_choice_mode.setEnabled(
                self.uniform_choice_check.isEnabled() and self.uniform_choice_check.isChecked())
        if hasattr(self, "momentum_contact_note"):
            enabled = self.momentum_check.isChecked()
            installed = ((self._state or {}).get("momentum_settings") or {}).get("status") == "applied"
            level = (self._state or {}).get("momentum_settings", {})
            level = level.get("momentum", 0) if isinstance(level, dict) else 0
            selected = level if installed else self._momentum_last_positive if enabled else 0
            self.momentum_level.blockSignals(True)
            if installed and self.momentum_level.findData(selected) < 0:
                self.momentum_level.addItem(f"Installed ({selected})", selected)
            self.momentum_level.setCurrentIndex(self.momentum_level.findData(selected))
            self.momentum_level.blockSignals(False)
            self.momentum_level.setEnabled(self.momentum_check.isEnabled())
            self.momentum_contact_check.setEnabled(enabled and (self._state or {}).get("momentum_contact") == "retail")
            if not enabled:
                self.momentum_contact_check.setChecked(False)
            self.momentum_contact_note.setVisible(self.momentum_contact_check.isChecked())
        if hasattr(self, "music_userlist_check"):
            enabled = self.music_policy_check.isChecked() or (self._state or {}).get("music_policy") == "applied"
            self.music_userlist_check.setEnabled(enabled and (self._state or {}).get("music_userlist") == "retail")
            if not enabled:
                self.music_userlist_check.setChecked(False)
            if self.scorebug_runtime_check.isChecked():
                self.scorebug_check.setChecked(True)
                self.xbe_space_check.setChecked(True)
        self._note_held_options()
        settings = (self._state or {}).get("momentum_settings") or {}
        if settings.get("status") in ("applied", "foreign"):
            for key in ("momentum", "momentum_contact", "momentum_collisions"):
                getattr(self, key + "_check").setEnabled(False)
            self.momentum_level.setEnabled(False)
        collision = self.momentum_collisions_check
        value = settings.get("momentum_collision_level", 0) if settings.get("status") == "applied" else self._collision_last_positive if collision.isChecked() else 0
        self.momentum_collision_level.blockSignals(True)
        if self.momentum_collision_level.findData(value) < 0:
            self.momentum_collision_level.addItem(f"Installed ({value})", value)
        self.momentum_collision_level.setCurrentIndex(self.momentum_collision_level.findData(value))
        self.momentum_collision_level.blockSignals(False)
        self.momentum_collision_level.setEnabled(collision.isEnabled())
        installed_abilities = (self._state or {}).get("abilities_settings") or None
        # Only a disc that already carries rules v2 dictates the lock boxes; a retail disc reports the defaults with
        # the same model version, and syncing those on every refresh both reverted the user's unticks and, through
        # the setter's own refresh, recursed without end on every real disc open (caught before beta 63 shipped).
        if isinstance(installed_abilities, dict) and installed_abilities.get("status") == "applied" \
                and installed_abilities.get("model_version") == 2:
            self._apply_abilities_lock_boxes({key: installed_abilities.get(key)
                                              for key in ("lock_right_stick", "lock_special_moves", "lock_speedster")})
            self._apply_abilities_star_boxes({key: installed_abilities.get(key)
                                              for key in ("right_stick_stars_only", "charge_stars_only", "button_moves_stars_only")})
            if installed_abilities.get("star_access"):
                self._apply_abilities_access(installed_abilities["star_access"])
        money = self.cpu_money_downs_check
        installed_money = (self._state or {}).get("cpu_money_downs_settings") or None
        self.cpu_money_downs_level.blockSignals(True)
        if installed_money and installed_money.get("level"):
            level = str(installed_money["level"])
            if self.cpu_money_downs_level.findData(level) < 0:
                self.cpu_money_downs_level.addItem(f"Installed ({level})", level)
            self.cpu_money_downs_level.setCurrentIndex(self.cpu_money_downs_level.findData(level))
        elif not money.isChecked():
            self.cpu_money_downs_level.setCurrentIndex(max(0, self.cpu_money_downs_level.findData("retail")))
        self.cpu_money_downs_level.blockSignals(False)
        self.cpu_money_downs_level.setEnabled(money.isEnabled())
        clock = self.accelerated_clock_check
        installed_clock = (self._state or {}).get("accelerated_clock_settings") or None
        combo = self.accelerated_clock_minimum
        if installed_clock and installed_clock.get("status") in ("applied", "previous"):
            clock.blockSignals(True)
            clock.setChecked(bool(installed_clock["enabled"]))
            clock.blockSignals(False)
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(tt.accelerated_clock_patch.offered_minimum(installed_clock["minimum_seconds"])))
            combo.blockSignals(False)
            clock.setEnabled(False)
            combo.setEnabled(False)
        else:
            combo.setEnabled(clock.isEnabled() and clock.isChecked())
        for key in ("coin_defer", "decided_clock", "historic_teams_quick_game", "kickoff_return_blocking", "espn25_more_moments", "espn25_named_previews", "historic_stock_books", "espn25_era_rules", "k128_memory", "k128_roster_heap", "k128_early", "letter_grades", "honors_page", "team_ratings", "play_art_routes",
                    "keep_washington_redskins", "front_office_delegation"):
            # b780 n6: a beta-79 install ("previous") is installed too: kept on, and the build upgrades it in place
            if (self._state or {}).get(key) == "applied" or (key in PREVIOUS_UPGRADE_KEYS
                                                             and (self._state or {}).get(key) == "previous"):
                box = getattr(self, key + "_check")
                box.blockSignals(True)
                box.setChecked(True)
                box.blockSignals(False)
                box.setEnabled(False)
                if (self._state or {}).get(key) == "previous":
                    # gate() worded this as a box to select; a locked, ticked box needs no selecting (b780 studio1)
                    reason = rebuild_only_reason(self._state or {})      # b780 studio1 (Q69): no in-place update on such a disc
                    box.setToolTip(OWN_BUILD_TIP if key in ((self._state or {}).get("own_build_parts") or ()) else
                                   f"The {PREVIOUS_UPGRADE_KEYS[key]} from an older build is installed. "
                                   + (reason or "This build brings it up to this release's revision in place, so it stays ticked."))
        state = self._state or {}
        installed = state.get("decided_clock_settings") or {}
        cutoff = installed.get("settings") or {}
        for widget, key in ((self.decided_clock_margin, "margin"),
                            (self.decided_clock_seconds, "seconds")):
            if installed.get("status") in ("applied", "previous"):
                widget.blockSignals(True)
                widget.setCurrentIndex(widget.findData(cutoff[key]))
                widget.blockSignals(False)
            widget.setEnabled(self.decided_clock_check.isEnabled()
                              and self.decided_clock_check.isChecked()
                              and installed.get("status") not in ("applied", "previous"))
        mode = state.get("cpu_scrambles", "unknown")
        if mode == "applied":
            self.cpu_scrambles_level.blockSignals(True)
            self.cpu_scrambles_level.setCurrentIndex(self.cpu_scrambles_level.findData("modern"))
            self.cpu_scrambles_level.blockSignals(False)
        self.cpu_scrambles_level.setEnabled(self._available.get("cpu_scrambles", False) and state.get("container") == "xiso" and mode == "retail")
        if mode in ("applied", "foreign"):
            self.cpu_scrambles_level.setToolTip(
                "This executable already has the patch or has incompatible instructions. "
                "Choose a verified base disc to change CPU QB scrambles.")
        else:
            self.cpu_scrambles_level.setToolTip(option_texts.CPU_SCRAMBLES_HELP)
        if hasattr(self, "speed_threshold_spin"):  # b780-cv5
            speed_threshold_ui.refresh(self.speed_threshold_spin, self._state, self._available.get("speed_threshold", True))
        for key, reason in r62_ui.UNAVAILABLE.items():
            box = getattr(self, key + "_check")
            reason = option_texts.helper_of(key, reason)
            box.setEnabled(False)
            box.setToolTip(reason)
            box.setAccessibleDescription(reason)
            self._set_badge(key, "Not available in this release")
        self.guardian_everyone_practice_check.setEnabled(self.guardian_overlay_check.isEnabled() and self.guardian_overlay_check.isChecked())
        if self.guardian_overlay_check.isChecked():
            self.guardian_cap_check.setChecked(False)
        self._refresh_own_art()
        for check in self._hires_family_checks.values():
            check.setEnabled(self.hires_pack_check.isEnabled() and self.hires_pack_check.isChecked())
        self._schedule_hires_budget()
        for widget in (self.hires_folder_field, self.hires_folder_button, self.hires_scale_combo, self.hires_target_combo):
            widget.setEnabled(self.hires_pack_check.isEnabled() and self.hires_pack_check.isChecked())
        scorebar_art = self.scorebug_check.isEnabled() and self.scorebug_check.isChecked()
        for widget in (self.scorebug_folder_field, self.scorebug_folder_button):
            widget.setEnabled(scorebar_art)
        self.ceiling_spin.setEnabled(self.throw_check.isChecked())
        self.realistic_check.setEnabled(self.throw_check.isChecked())
        self.arc_by_distance_check.setEnabled(self.throw_check.isChecked())
        self.arc_spin.setEnabled(self.throw_check.isChecked() and not self.realistic_check.isChecked())
        if hasattr(self, "star_players_label"):
            self._refresh_star_players_label()
        labels = self.selected_labels()
        if labels:
            shown = ", ".join(labels[:6]) + (f" … (+{len(labels) - 6} more)" if len(labels) > 6 else "")
            self.summary_label.setText(f"Selected: {len(labels)} change{'s' if len(labels) != 1 else ''}, {shown}.")
        else:
            self.summary_label.setText("Selected: nothing yet.")
        advice = self.synced_folder_advice()
        self.synced_note.setText(advice)
        self.synced_note.setVisible(bool(advice))
        from mod_editor.studio.plan_controls import refresh_playbook_controls
        self._playbook_blockers = refresh_playbook_controls(
            self._boxes(), self._helpers, self._state, self._available)
        self._apply_console_memory()  # b780-m64b: last, so no earlier rule re-enables an option 64 MB turned off
        self._note_build_time_requirements()  # project rule 12/10: after the gates, which rewrite some helper lines
        blocker = self.blocker()
        self._sync_start_buttons()
        self.cancel_button.setEnabled(self._task is not None)
        self.source_button.setEnabled(self._task is None and not self._reading)
        self.music_preview_button.setEnabled(bool(
            self._task is None and not self._reading
            and self.music_library_check.isEnabled()
            and self.source_field.text().strip() and self.music_library_field.text().strip()
            and not (self.operation_guard and self.operation_guard())))
        self.build_button.setEnabled(not blocker)
        self.check_button.setEnabled(not blocker)
        self.blocker_label.setText(blocker)
        clubs = own_play_conflicts(self._facade) if blocker and self._task is None else ()
        clubs = clubs if clubs and blocker.startswith(own_plays_problem(clubs)) else ()
        self.classic_button.setText(classic_button_words(clubs) if clubs else "")
        self.classic_button.setVisible(bool(clubs))
        self._show_roster_in_use()
        self.build_button.setToolTip(blocker or "Copies the disc and writes the selected changes into the copy. The first full build can take several hours; later ones are often shorter.")
        self.build_button.setAccessibleDescription(self.build_button.toolTip())

    # ------------------------------------------------------------ actions
    def set_my_career_setup(self, path):
        self.my_career_setup_field.setText(str(path or ""))

    def _choose_my_career_setup(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose paired MyCareer setup", "", "MyCareer setup (*.json)")
        if path:
            self.set_my_career_setup(path)

    def set_senior_bowl_options(self, options):
        tt.senior_bowl_patch.Settings.from_dict(options["senior_bowl_settings"])
        seed = options["senior_bowl_seed"]
        if options.get("senior_bowl") is not False or type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError("Senior Bowl is preparation only; use a seed from 0 to 2147483647")
        import copy
        self._senior_bowl_options = copy.deepcopy(options)
        self._refresh()

    def _requirement_box(self, key):
        return getattr(self, key + "_check", None)

    def _requirement_child_toggled(self, child, on):
        """Q60: a ticked child ticks the parents it needs (a preset sets every box itself, so it is left alone)."""
        if on and not self._preset_applying:
            r62_ui.tick_parents(child, self._requirement_box)
        self._refresh()

    def _requirement_parent_toggled(self, parent, on):
        """Q60: an unticked parent unticks the children that need it."""
        if not on:
            r62_ui.untick_children(parent, self._requirement_box)
        self._refresh()

    def _set_helper_note(self, key, note):
        """One plain sentence in front of an option's helper line ("" puts the helper back as it was)."""
        label = self._helpers.get(key)
        if label is None:
            return
        base = self._helper_bases.setdefault(key, label.text())
        label.setText(f"{note} {base}" if note else base)
        label.setVisible(bool(note or base))

    def _note_held_options(self) -> None:
        """An option another one needs cannot be taken out alone; its row says which one to uncheck first."""
        for owner, keys in HELD_BY.items():
            box = getattr(self, owner + "_check")
            on = box.isChecked()
            for key in keys:
                note = f"Stays in while \"{box.text().replace('&&', '&')}\" is checked. Uncheck that one first." if on else ""
                if note != self._held_notes.get(key, ""):
                    self._held_notes[key] = note
                    self._set_helper_note(key, note)

    def _replaced_toggled(self, _on=False):
        if not self._preset_applying:      # a preset sets both boxes itself
            self._hold_replaced()

    def _hold_replaced(self):
        """b82: while a new option is checked the older one it replaces is off and says so; unchecked, the older one is as chosen."""
        for new, (older, _note) in mod_build.REPLACED_BY.items():
            box, old = self._requirement_box(new), self._requirement_box(older)
            if box.isChecked():
                if old.isChecked() and not self._locked_on(older, old):
                    self._replaced_ticks.add(older)
                    old.setChecked(False)
            elif older in self._replaced_ticks and not self._memory_applying:
                self._replaced_ticks.discard(older)
                if old.isEnabled() or self._state is None:
                    old.setChecked(True)
            self._set_helper_note(older, f"Off while \"{box.text().replace('&&', '&')}\" is checked. Uncheck that one first."
                                  if box.isChecked() else "")

    def _special_rows_clicked(self, on):
        """b81 relrev M3: the gadget player is a SPECIAL depth chart row (its GAD row), so a full build needs the rows.
        REQUIRES cannot hold the rule (the v0.9 update takes the gadget on a disc that already has the rows, 9e378c717), so
        the page keeps it: unticking the rows unticks the gadget player and says so, instead of a refusal after Make my disc?."""
        gadget = self.gadget_play_check
        note = ""
        if not on and gadget.isChecked() and gadget.isEnabled():
            gadget.setChecked(False)
            note = "This also turned off the gadget player on gadget plays, which needs these rows (its GAD row)."
        self._set_helper_note("depth_chart_rows", note)

    def _gadget_play_clicked(self, on):
        """b81 relrev M3: ticking the gadget player ticks the SPECIAL rows it needs, as a REQUIRES child ticks its parent."""
        rows = self.depth_chart_rows_check
        if on and rows.isEnabled() and not rows.isChecked() and not self._installed("depth_chart_rows"):
            rows.setChecked(True)
            self._set_helper_note("depth_chart_rows", "")

    def _requirement_parent_clicked(self, parent, on):
        """b780-mem1: a parent the user ticked brings its default children along."""
        if on:
            r62_ui.tick_default_children(parent, self._requirement_box)

    def _exclusive_books(self, selected, other, on):
        box = getattr(self, other + "_check")
        if on and box.isEnabled():
            box.setChecked(False)
        self._refresh()

    def _choose_super_bowl_user_art(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose your Super Bowl logos folder")
        if folder:
            self.super_bowl_user_art_field.setText(folder)

    def _create_super_bowl_user_art(self):
        from mod_editor.core import nfl2k5_super_bowl_walls as walls
        parent = QFileDialog.getExistingDirectory(self, "Create the user_art folder inside")
        if not parent:
            return
        try:
            folder = walls.create_user_art_layout(Path(parent) / "user_art")
        except (OSError, ValueError) as exc:
            show_operation_error(self, "create the Super Bowl logos folder", str(exc))
            return
        self.super_bowl_user_art_field.setText(str(folder))

    def _super_bowl_user_art_changed(self):
        from mod_editor.core import nfl2k5_super_bowl_walls as walls
        folder = self.super_bowl_user_art_field.text().strip()
        if not folder:
            self.super_bowl_user_art_status.setText(
                "Super Bowl walls use the bundled real Super Bowl, network and team-season logos. Choose a folder "
                "to use your own PNG files instead; a folder with none of these names keeps the mod's designed "
                "marks.")
            return
        try:
            found = walls.user_art_status(folder)
        except (OSError, ValueError) as exc:
            self.super_bowl_user_art_status.setText(f"Super Bowl logos folder unreadable: {exc}")
            return
        self.super_bowl_user_art_status.setText(found)

    def _choose_official_marks_pack(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose official marks pack")
        if folder:
            self.official_marks_pack_field.setText(folder)

    def _official_marks_pack_changed(self):
        from mod_editor.core import nfl2k5_official_marks as marks, nfl2k5_marks_store as store
        import os
        folder = self.official_marks_pack_field.text().strip()
        selected = marks.selected_root(folder)
        source = store.registered_source()
        label = (f"Chosen logo folder: {folder}" if folder else
                 f"NFL2K5_MARKS_PACK: {selected}" if os.environ.get(marks.ENVIRONMENT) else
                 f"{source['name']} logos, saved on {source['saved_at'][:10]}" if source else marks.MISSING)
        if selected:
            try:
                marks.asset_path(next(iter(marks.ASSETS)), selected)
            except (OSError, ValueError):                 # an older Studio saved them, or that folder is no logo pack
                label += (". These logos do not fit this version, so the options that need them are off. Click Install SOFTDRINK "
                          "2K28 on the Home page for the new ones, or use From a SOFTDRINK pack... with the new file.")
        self.official_marks_status.setText(label)
        self.official_marks_status.setToolTip(str(selected))
        boxes = self._boxes()
        features = {row["feature"] for row in marks.CATALOG.values()} | {"espn_marks_2026", "espn_wipes_boards_2026"}
        for key in features:
            box = boxes[key]
            try:
                if key == "espn_marks_2026":
                    available = mod_build._espn_marks_available(folder)
                elif key == "espn_wipes_boards_2026":
                    available = mod_build._espn_wipes_boards_available(folder)
                else:
                    marks.validate_feature(key, folder)
                    available = self._marks_modules.get(key, False)
            except (OSError, ValueError):
                available = False
            self._available[key] = available
            state = self._state or {}
            ready = available and state.get("container") == "xiso" and (
                state.get(key) == "retail" or key == "modern_metlife_model" and state.get(key) == "skin")
            box.setEnabled(ready)
            if not ready:
                box.setChecked(state.get(key) == "applied")
            self._set_badge(key, "EXPERIMENTAL / UNWITNESSED" if ready else
                            "Official marks pack missing" if not available else
                            "Already in this source" if state.get(key) == "applied" else "Full supported disc required")
        self._refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self._official_marks_pack_changed()

    def _choose_official_marks_file(self):
        if self._marks_task is not None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose a SOFTDRINK pack", "", "SOFTDRINK packs (*.2k5patch)")
        if not path:
            return
        from mod_editor.core import nfl2k5_marks_store
        self.official_marks_import_button.setEnabled(False)
        self.official_marks_status.setText("Saving SOFTDRINK logos...")
        task = _Task(writing(self, "The logos pack", lambda progress: nfl2k5_marks_store.register_pack(path),
                             self._pool))
        self._marks_task = task
        task.signals.finished.connect(self._official_marks_saved)
        task.signals.failed.connect(self._official_marks_failed)
        self._pool.start(task)

    @pyqtSlot(object)
    def _official_marks_saved(self, source):
        self._marks_task = None
        self.official_marks_import_button.setEnabled(True)
        self._official_marks_pack_changed()
        if source is None:
            QMessageBox.information(self, "No logos in this pack", "This pack has no official logos. Your saved logos are unchanged.")

    @pyqtSlot(str)
    def _official_marks_failed(self, message):
        self._marks_task = None
        self.official_marks_import_button.setEnabled(True)
        self._official_marks_pack_changed()
        QMessageBox.warning(self, "Could not save logos", message)

    def _money_downs_level(self) -> str:
        return str(self.cpu_money_downs_level.currentData() or "modern2")

    def _money_downs_changed(self):
        level = str(self.cpu_money_downs_level.currentData() or "retail")
        self.cpu_money_downs_check.setChecked(level != "retail" and self.cpu_money_downs_check.isEnabled())
        self._refresh()

    def _money_downs_toggled(self, on):
        combo = self.cpu_money_downs_level
        combo.blockSignals(True)
        if on and str(combo.currentData()) == "retail":
            combo.setCurrentIndex(max(0, combo.findData("modern2")))
        elif not on:
            combo.setCurrentIndex(max(0, combo.findData("retail")))
        combo.blockSignals(False)
        combo.setEnabled(self.cpu_money_downs_check.isEnabled())
        self._refresh()

    def _collision_changed(self):
        value = int(self.momentum_collision_level.currentData() or 0)
        if value:
            self._collision_last_positive = value
        self.momentum_collisions_check.setChecked(value > 0 and self.momentum_collisions_check.isEnabled())
        self._momentum_toggled(value > 0)

    def _hires_identity(self):
        folder = self.hires_folder_field.text().strip()
        families = tuple(key for key, check in self._hires_family_checks.items() if check.isChecked())
        stamps = ()
        if folder and "scorebug" in families:
            from mod_editor.core import nfl2k5_hires_pack as hires
            stamps = tuple(mod_build.input_stamp(Path(folder) / (asset.key + ext)) for asset in hires.ASSETS
                           if hires.asset_family(asset) == "scorebug" for ext in (".png", ".2ktexmaster"))
        return (self.source_field.text().strip(), folder, (self.scorebug_folder_field.text().strip(), stamps),
                self.hires_scale_combo.currentData(), self.hires_target_combo.currentData(), families)

    def _schedule_hires_budget(self):
        if not self.hires_pack_check.isChecked():
            self._hires_budget_timer.stop()
            return
        identity = self._hires_identity()
        if identity == self._hires_budget_identity:
            return
        self._hires_budget_identity = identity
        self._hires_budget_receipt = None
        self._hires_budget_error = ""
        self.hires_budget_label.setText("Checking the selected artwork budget. The game may still not have enough memory for it.")
        self._hires_budget_timer.start()

    def _preview_hires_budget(self):
        identity = self._hires_budget_identity
        if not self.hires_pack_check.isChecked() or identity != self._hires_identity():
            return
        _, folder, _scorebug, scale, target, families = identity
        self._hires_budget_serial += 1
        token = self._hires_budget_serial
        def preview(_progress):
            try:
                from mod_editor.core import nfl2k5_hires_pack
                result = nfl2k5_hires_pack.preflight_budget(folder, scale=scale, target=target, families=families)
                return token, identity, result, ""
            except Exception as exc:  # preview refusals are displayed verbatim
                return token, identity, None, str(exc)
        task = _Task(preview)
        self._hires_budget_tasks[token] = task
        # A QObject receiver disconnects on page destruction; a lambda could
        # otherwise update already-deleted controls after a slow folder scan.
        task.signals.finished.connect(self._hires_budget_reply)
        self._pool.start(task)

    @pyqtSlot(object)
    def _hires_budget_reply(self, reply):
        token, identity, result, reason = reply
        self._hires_budget_tasks.pop(token, None)
        self._hires_budget_done(identity, result, reason)

    def _hires_budget_done(self, identity, result, reason=""):
        if identity != self._hires_identity() or not self.hires_pack_check.isChecked():
            return
        self._hires_budget_identity = identity
        self._hires_budget_receipt = result
        self._hires_budget_error = reason
        self.hires_budget_label.setText(reason if result is None else
            f"{result['message']} Modeled change: {result['modeled_delta_bytes']:,} bytes. The game may still not have enough memory for it.")
        self._refresh()

    def _choose_scorebug_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose scorebar artwork folder", self.scorebug_folder_field.text().strip() or str(Path.home()))
        if folder:
            self.scorebug_folder_field.setText(folder)

    def _choose_hires_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Choose Hi-res artwork folder", self.hires_folder_field.text())
        if chosen:
            self.hires_folder_field.setText(chosen)

    def _choose_source(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose your game disc (.iso) or default.xbe", str(Path.home()), SOURCE_FILTER)
        if chosen and self._reading:        # the window began to read its own disc while the file dialog was open
            QMessageBox.information(self, "Still reading a disc", "The Studio is still reading the disc you opened. "
                                    "Press Choose… again when it is ready.")
        elif chosen:
            self._read_beside(chosen)

    def read_again(self) -> None:
        """Read the disc of this page's own Choose… once more: SOFTDRINK 2K28 brought the logos it was read without."""
        if self._read_with not in (None, self.official_marks_pack_field.text().strip()):
            self._read_beside(self.source_field.text().strip())

    def _read_beside(self, chosen: str) -> None:
        """A 6 GB disc takes a while on a busy drive: read it beside the window, as Open game disc… does."""
        from mod_editor.core.studio_inspection import inspect_source
        if not self._reading:
            self._before_read = ({name: getattr(self, name) for name in
                                  ("_source_is_last_build", "_source_before_build", "_state_before_build", "_read_with")},
                                 self.source_field.text(), self.source_status.text())
        marks_pack = self._read_with = self.official_marks_pack_field.text().strip()
        self.begin_reading(chosen)
        number = self._read_number

        def failed(message: str) -> None:
            if number != self._read_number:
                return
            self._reading = False           # the page keeps the disc it had
            before, source, said = self._before_read
            for name, value in before.items():
                setattr(self, name, value)
            self.source_field.setText(source)
            self.source_status.setText(said)
            self._refresh()
            show_operation_error(self, "read that file", message)

        def read(state: object) -> None:
            if number != self._read_number:
                return
            try:
                self.apply_state(state)
                self.renew_start()
            except Exception as exc:  # noqa: BLE001
                failed(str(exc))

        task = _Task(lambda _progress: inspect_source(Path(chosen), marks_pack=marks_pack))
        self._source_tasks.append(task)     # kept: a read that was overtaken still runs, and its thread needs the object
        task.signals.finished.connect(bound(self, read))
        task.signals.failed.connect(bound(self, failed))
        self._pool.start(task)

    def _espn25_plan_problem(self, path: str) -> str:
        """"" when ``path`` is a saved Anniversary plan; otherwise the sentence the button shows.

        Shape only (schema, pinned resources), read through the bounded duplicate-key-rejecting
        reader; the plan is resolved against the source disc's bytes when the build starts."""

        try:
            info = Path(path).stat()
        except OSError:
            return f"The NFL Moments plan is missing: {path}"
        key = (path, info.st_size, info.st_mtime_ns)
        if self._espn25_plan_cache[0] == key:
            return self._espn25_plan_cache[1]
        try:
            from mod_editor.core import nfl2k5_espn25_scenarios as espn
            plan = espn.read_json(path)
            espn.keys(plan, ("schema", "label", "main_descriptor_sha256", "resources", "rosters"),
                      ("schema", "main_descriptor_sha256", "resources"))
            espn.require(plan["schema"] == espn.PLAN_SCHEMA and isinstance(plan["resources"], list) and plan["resources"],
                         "not a saved NFL Moments build plan (" + espn.PLAN_SCHEMA + ")")
            problem = ""
        except Exception as exc:  # noqa: BLE001 - one sentence on the button
            problem = f"The NFL Moments plan cannot be used: {exc}"
        self._espn25_plan_cache = (key, problem)
        return problem

    def _choose_weather_plan(self):
        name, _ = QFileDialog.getOpenFileName(self, "Choose weather build edits", "", "Climate plan (*.json)")
        if name:
            self.set_weather_plan(name)

    def set_weather_plan(self, name):
        self.weather_plan_field.setText(str(name))
        self.weather_plan_check.setChecked(bool(name) and self.weather_plan_check.isEnabled())
        self.weather_status.setText(f"Saved stadium weather: {Path(name).name}.")
        self._refresh()

    def _choose_custom_intro(self):
        name, _ = QFileDialog.getOpenFileName(self, "Choose the custom intro movie", "",
                                              "Game movie (*.mov *.sfd);;All files (*)")
        if name:
            self.set_custom_intro(name)

    def set_custom_intro(self, name):
        self.custom_intro_field.setText(str(name))
        self.custom_intro_check.setChecked(bool(name) and self.custom_intro_check.isEnabled())
        self._refresh()

    def _custom_intro_problem(self):
        """The movie is checked against every retail rule once per file version."""
        from mod_editor.core import nfl2k5_custom_intro as custom_intro
        name = self.custom_intro_field.text().strip()
        if not name:
            return "Choose the custom intro movie (make one with tools/nfl2k5_intro_encode.py)."
        try:
            info = Path(name).stat()
        except OSError:
            return f"The custom intro movie was not found: {name}"
        key = (name, info.st_size, info.st_mtime_ns)
        if self._custom_intro_cache[0] != key:
            try:
                custom_intro.read_movie(name)
                problem = ""
            except (OSError, ValueError) as exc:
                problem = f"The custom intro movie cannot be used: {exc}"
            self._custom_intro_cache = (key, problem)
        return self._custom_intro_cache[1]

    def _open_weather_editor(self):
        module = mod_build._tools_module("nfl2k5_weather_editor")
        if module is None:
            self.weather_status.setText("Weather editor is not included in this installation. Install a complete release or choose a saved climate plan.")
            return
        dialog = module.WeatherDialog(self.source_field.text().strip(), self)
        dialog.saved.connect(self.set_weather_plan)
        dialog.exec()

    def _number_kerning_changed(self):
        """Only turning the option on counts: Off leaves an already-kerned source as it is (b76-k2)."""
        state = (self._state or {}).get("number_kerning")
        return bool(self.number_kerning_check.isEnabled() and state == "retail" and self.number_kerning_check.isChecked())

    def _weather_haze_changed(self):
        state = (self._state or {}).get("weather_haze")
        return (self.weather_haze_check.isEnabled() and state in ("retail", "applied")
                and self.weather_haze_check.isChecked() != (state == "applied"))

    def _modern_arrowhead_changed(self):
        """Only turning the option on counts: Off leaves an already-modern source as it is."""
        state = (self._state or {}).get("modern_arrowhead")
        return bool(self.modern_arrowhead_check.isEnabled() and state == "retail" and self.modern_arrowhead_check.isChecked())

    def _modern_metlife_changed(self):
        """Only turning the option on counts: Off leaves an already-MetLife source as it is."""
        state = (self._state or {}).get("modern_metlife")
        return bool(self.modern_metlife_check.isEnabled() and state == "retail" and self.modern_metlife_check.isChecked())

    def _modern_venues_changed(self):
        """b76-u4: only turning the option on with a folder counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("modern_venues_2026")
        return bool(self.modern_venues_check.isEnabled() and state == "retail" and self.modern_venues_check.isChecked()
                    and self.modern_venues_field.text().strip())

    def _choose_modern_venues(self):
        name = QFileDialog.getExistingDirectory(self, "Choose the folder of 2026 team venue art")
        if name:
            self.set_modern_venues(name)

    def set_modern_venues(self, name):
        self.modern_venues_field.setText(str(name))
        self.modern_venues_check.setChecked(bool(name) and self.modern_venues_check.isEnabled())
        self._refresh()

    def _modern_venues_problem(self):
        """The art folder is read (every file against its manifest) once per folder state; the Kansas City rule
        is checked against the Modern Arrowhead box."""
        from mod_editor.core import nfl2k5_modern_venues_2026 as modern_venues
        name = self.modern_venues_field.text().strip()
        if not name:
            return "Choose the folder of 2026 team venue art (one <team>/venue folder per team)."
        folder = Path(name)
        try:
            is_folder = folder.is_dir()
        except (OSError, ValueError):       # a name the drive cannot hold raises File name too long, not False
            is_folder = False
        if not is_folder:
            return f"The 2026 venue art folder was not found: {name}"
        try:
            stamp = tuple(sorted((str(m), m.stat().st_mtime_ns) for m in folder.glob("*/venue/manifest.json")))
        except OSError:
            stamp = ()
        key = (name, stamp)
        if self._modern_venues_cache[0] != key:
            try:
                art = modern_venues.load_art(folder)
                problem = "" if (art["venues"] or art["league"]) else f"No team venue art in {name} (expected <team>/venue/manifest.json)."
                kc = modern_venues.ARROWHEAD_VENUE in art["venues"]
            except (OSError, ValueError) as exc:
                problem, kc = f"The 2026 venue art cannot be used: {exc}", False
            self._modern_venues_cache = (key, (problem, kc))
        problem, kc = self._modern_venues_cache[1]
        if not problem and kc and self.modern_arrowhead_check.isChecked():
            return "Modern Arrowhead and the 2026 venue art would both write the Kansas City packages. Turn Modern Arrowhead off."
        return problem

    def _modern_metlife_model_changed(self):
        """Only turning the option on counts: Off leaves an already-modelled source as it is."""
        state = (self._state or {}).get("modern_metlife_model")
        return bool(self.modern_metlife_model_check.isEnabled() and state in ("retail", "skin")
                    and self.modern_metlife_model_check.isChecked())

    def _modern_helmets_changed(self):  # b76-hm
        """Only turning the option on counts: Off leaves a source that already has the helmets as it is."""
        state = (self._state or {}).get("modern_helmets")
        return bool(self.modern_helmets_check.isEnabled() and state == "retail" and self.modern_helmets_check.isChecked())

    def _espn_marks_changed(self):
        """Only turning the option on counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("espn_marks_2026")
        return bool(self.espn_marks_check.isEnabled() and state == "retail" and self.espn_marks_check.isChecked())

    def _espn_wipes_boards_changed(self):  # b76-p2
        """Only turning the option on counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("espn_wipes_boards_2026")
        return bool(self.espn_wipes_boards_check.isEnabled() and state == "retail"
                    and self.espn_wipes_boards_check.isChecked())

    def _kick_meter_changed(self):  # b76-km
        """Only turning the option on counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("kick_meter_2026")
        return bool(self.kick_meter_check.isEnabled() and state == "retail" and self.kick_meter_check.isChecked())

    def _modern_coaches_changed(self):  # b77-co1
        """Only turning the option on counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("modern_coaches")
        return bool(self.modern_coaches_check.isEnabled() and state in ("retail", "mixed")
                    and self.modern_coaches_check.isChecked())

    def _weather_changed(self, key, box):  # b81
        """Only turning the option on counts: Off leaves a source that has it as it is."""
        return bool(box.isEnabled() and (self._state or {}).get(key) == "retail" and box.isChecked())

    def _helmet_side_numbers_changed(self):  # b81 helmet-sides
        """Only turning the option on counts: Off leaves a source that has the side numbers as it is."""
        state = (self._state or {}).get("helmet_side_numbers")
        return bool(self.helmet_side_numbers_check.isEnabled() and state == "retail"
                    and self.helmet_side_numbers_check.isChecked())

    def _guardian_caps_changed(self):  # b81 helmets
        """Only turning the option on counts: Off leaves a source that has the caps as it is."""
        state = (self._state or {}).get("guardian_caps_2026")
        return bool(self.guardian_caps_2026_check.isEnabled() and state == "retail"
                    and self.guardian_caps_2026_check.isChecked())

    def _super_bowl_patches_changed(self):  # b81
        """Only turning the option on counts: Off leaves a source that has the patches as it is."""
        state = (self._state or {}).get("super_bowl_patches")
        return bool(self.super_bowl_patches_check.isEnabled() and state == "retail"
                    and self.super_bowl_patches_check.isChecked())

    def _hair_styles_changed(self):  # b775-hs1
        """Only turning the option on counts: Off leaves an already-styled source as it is."""
        state = (self._state or {}).get("hair_styles")
        return bool(self.hair_styles_check.isEnabled() and state == "retail" and self.hair_styles_check.isChecked())

    def _modern_fans_changed(self):  # b77-fr1
        """Only turning the option on counts: Off leaves an already-2026 source as it is."""
        state = (self._state or {}).get("modern_fans")
        return bool(self.modern_fans_check.isEnabled() and state in ("retail", "mixed")
                    and self.modern_fans_check.isChecked())

    def _modern_officials_changed(self):  # b77-rf1
        """Only turning the option on counts: Off leaves an already-2025-26 source as it is."""
        state = (self._state or {}).get("modern_officials")
        return bool(self.modern_officials_check.isEnabled() and state in ("retail", "mixed")
                    and self.modern_officials_check.isChecked())

    def _title_shield_2026_changed(self):  # b81 GAPS 67
        """Only turning the option on counts: Off leaves a source that already has it as it is."""
        state = (self._state or {}).get("title_shield_2026")
        return bool(self.title_shield_2026_check.isEnabled() and state in ("retail", "mixed")
                    and self.title_shield_2026_check.isChecked())

    def _start_screen_2028_changed(self):  # b81
        """Only turning the option on counts: Off leaves a source that already has it as it is."""
        state = (self._state or {}).get("start_screen_2028")
        return bool(self.start_screen_2028_check.isEnabled() and state in ("retail", "mixed")
                    and self.start_screen_2028_check.isChecked())

    def _modern_goalposts_changed(self):  # b77-v1
        """Only turning the option on counts: Off leaves an already-modern source as it is."""
        state = (self._state or {}).get("modern_goalposts")
        return bool(self.modern_goalposts_check.isEnabled() and state == "retail"
                    and self.modern_goalposts_check.isChecked())

    def _modern_color_changed(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        state = (self._state or {}).get("modern_color")
        if not self.modern_color_check.isEnabled() or state not in ("retail", "applied", "applied (custom)"):
            return False
        enabled = self.modern_color_check.isChecked()
        return (enabled != (state in ("applied", "applied (custom)")) or
                enabled and colour.settings_id(self.colour_lighting.settings()) !=
                colour.settings_id((self._state or {}).get("modern_color_settings")))

    def _weather_plan_problem(self):
        from mod_editor.core import nfl2k5_weather as weather
        name = self.weather_plan_field.text().strip()
        if not name:
            return "Open Weather editor and save build edits, or choose a climate plan JSON."
        if self.reserves_16_check.isChecked() or self.created_teams_extra_check.isChecked():
            return "Climate edits support the version-17 roster. Turn off 16 reserves and extra created teams."
        try:
            document = weather.read_json(name)
            if not isinstance(document, dict) or not document.get("changes"):
                return "This climate plan has no edits. Open Weather editor and change at least one field."
            weather.apply(weather.load_resource(self.source_field.text().strip()), document)
        except (OSError, ValueError) as exc:
            return f"Climate plan cannot be used: {exc}. Reopen Weather editor on this source and save the edits again."
        return ""

    def _choose_espn25_plan(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose a saved NFL Moments plan", str(Path.home()),
                                                 "NFL Moments plan (*.json);;All files (*)")
        if chosen:
            self.set_espn25_plan(chosen)

    def set_espn25_plan(self, path: str) -> None:
        """Rosters > ESPN Anniversary calls this after an atomic plan save (unticking clears espn25_plan)."""

        self.espn25_plan_field.setText(path)
        problem = self._espn25_plan_problem(path) if path else ""
        self.espn25_plan_check.setChecked(bool(path) and not problem and self.espn25_plan_check.isEnabled())
        if problem:
            self.espn25_plan_status.setText(problem)
        elif path:
            self.espn25_plan_status.setText(f"Plan: {Path(path).name}. Build applies this saved file; save build edits "
                                            "again after further NFL Moments changes.")
        else:
            self.espn25_plan_status.setText("")
        self.espn25_plan_status.setVisible(bool(path) and (self.espn25_plan_check.isChecked() or bool(problem)))
        self._refresh()

    def _choose_roster_edits(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose a roster-edits document", str(Path.home()),
                                                 "Roster edits (*.json);;All files (*)")
        if chosen:
            self.set_roster_edits(chosen)

    # hf812 ------------------------------------------------------ whose roster the disc gets
    def _roster_faces_problem(self, plan, document) -> str:
        """A roster the league artwork's faces don't fit, said on the page; the start of the build reads the disc for the rest."""
        if not self.softdrink_project_check.isChecked() or (self._state or {}).get("roster_edits") != "retail":
            return ""
        if document.get("schema") not in (None, softdrink_roster.EDITS_SCHEMA):
            return ""
        return softdrink_roster.roster_problem(plan, document, softdrink_roster.heads_of_project(
            self.softdrink_project_field.text().strip()))

    def _start_roster(self) -> str:
        """SOFTDRINK 2K28's own roster file: of the start loaded on this page, or beside the league artwork in use."""
        candidates = [self._start_roster_file] if self._start_source is not None else []
        artwork = self.softdrink_project_field.text().strip()
        if artwork:
            candidates += sorted(str(found) for found in (Path(artwork).parent.parent / "files").glob("*roster-edits*.json"))
        return next((path for path in candidates if path and platform_compat.io_path(path).is_file()
                     and softdrink_roster.kind_of(mod_build.roster_preview(path)) == softdrink_roster.SOFTDRINK), "")

    def _chosen_roster(self) -> str:
        return self.roster_edits_field.text().strip() if self.roster_edits_check.isChecked() else ""

    def _show_roster_in_use(self) -> None:
        path, state = self._chosen_roster(), (self._state or {}).get("roster_edits")
        document = mod_build.roster_preview(path) if path else {}
        ready = self._state is not None or bool(path)
        self.roster_in_use.setVisible(ready)
        self.roster_in_use.setText("Roster on the new disc: " + softdrink_roster.words_for(path, document, disc_state=str(state))
                                   if ready else "")
        ours = bool(path) and softdrink_roster.kind_of(document) == softdrink_roster.SOFTDRINK
        self.softdrink_roster_button.setVisible(
            self._task is None and not ours and self.softdrink_project_check.isChecked()
            and bool(self.softdrink_project_field.text().strip()))

    def use_softdrink_roster(self, _checked: bool = False) -> None:
        """Our roster back into the build; without the files of SOFTDRINK 2K28 on this page the recommended start brings them."""
        own = self._start_roster()
        if own:
            self.set_roster_edits(own)
        else:
            self.softdrink_requested.emit()

    def offer_roster_edits(self, path: str) -> None:
        """Rosters exported a file. hf812: it used to take the place of SOFTDRINK's roster without a word."""
        current = self._chosen_roster()
        mine = mod_build.roster_preview(path)
        if (current and not platform_compat.paths_alias(current, path)
                and softdrink_roster.kind_of(mod_build.roster_preview(current)) == softdrink_roster.SOFTDRINK
                and softdrink_roster.kind_of(mine) != softdrink_roster.SOFTDRINK
                and not self._ask_which_roster(path, mine)):
            self._refresh()
            return
        self.set_roster_edits(path)

    def _ask_which_roster(self, path: str, document) -> bool:
        """True: the person's file takes the place of SOFTDRINK 2K28's roster in the next build."""
        base = "the 2004 roster" if softdrink_roster.kind_of(document) == softdrink_roster.OLD else "another disc's roster"
        box = QMessageBox(QMessageBox.Question, "Which roster should the new disc have?",
                          f"Your file is saved: {Path(path).name}", QMessageBox.NoButton, self.window())
        box.setInformativeText(f"A disc has one roster. Your file is built on {base}, so with it the disc loses SOFTDRINK 2K28's 2026 "
                               "players, and our artwork and their faces don't fit it.")
        keep = box.addButton("Keep SOFTDRINK's 2026 roster", QMessageBox.AcceptRole)
        use = box.addButton("Use my file instead", QMessageBox.DestructiveRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.exec_()
        return box.clickedButton() is use

    def set_roster_edits(self, path: str) -> None:
        """Rosters calls this when it exports a roster-edits snapshot."""

        self.roster_edits_field.setText(path)
        self.roster_edits_check.setChecked(bool(path) and self.roster_edits_check.isEnabled())
        if path:
            self.roster_edits_status.setText(f"Snapshot: {Path(path).name}. Build uses this saved file; export again after further changes."
                                             + self._roster_edits_notes(path))
        else:
            self.roster_edits_status.setText("")
        self.roster_edits_status.setVisible(bool(path) and self.roster_edits_check.isChecked())
        self._refresh()

    @staticmethod
    def _roster_edits_notes(path: str) -> str:
        """b81: skipped fields and half values by player, before the build; a file that cannot be read says so there."""

        from mod_editor.core import nfl2k5_roster_records as rr
        notes = rr.edits_notes(mod_build.roster_preview(path))
        more = len(notes) - 8
        return "".join(f"\n{note}" for note in notes[:8]) + (f"\nand {more} more" if more > 0 else "")

    def mark_roster_edits_stale(self) -> None:
        """Rosters changed again after the export: the file on disk no longer matches."""

        path = self.roster_edits_field.text().strip()
        if path:
            self.roster_edits_status.setText(f"Snapshot: {Path(path).name} is older than the roster on Rosters. "
                                             "Export roster edits again to include the latest changes."
                                             + self._roster_edits_notes(path))
            self.roster_edits_status.setVisible(self.roster_edits_check.isChecked())

    def _choose_commentary_wav(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose the replacement recording", str(Path.home()),
                                                 "Audio (*.wav *.mp3 *.flac *.ogg *.m4a);;All files (*)")
        if chosen:
            self.commentary_wav_field.setText(chosen)

    def _add_commentary_line(self) -> None:
        stream = self.commentary_stream_field.text().strip()
        wav = self.commentary_wav_field.text().strip()
        if ":" not in stream or not wav:
            self.status_label.setText("A commentary line needs a Line ID (bank:index) and a recording.")
            return
        self.set_commentary(list(self.commentary) + [mod_build.CommentarySwap(stream, wav)])
        self.commentary_stream_field.clear()
        self.commentary_wav_field.clear()

    def _remove_commentary_line(self) -> None:
        rows = sorted({index.row() for index in self.commentary_list.selectedIndexes()}, reverse=True)
        remaining = list(self.commentary)
        for row in rows:
            if 0 <= row < len(remaining):
                del remaining[row]
        self.set_commentary(remaining)

    def set_commentary(self, swaps: list[mod_build.CommentarySwap]) -> None:
        """The commentary lines the build replaces (a direct input; also used by tests)."""

        self.commentary = list(swaps)
        self.commentary_list.clear()
        for swap in self.commentary:
            self.commentary_list.addItem(f"{swap.stream}  ←  {Path(swap.wav).name}")
        self.commentary_box.setTitle(f"Commentary replacements ({len(self.commentary)})")
        self._refresh()

    def _choose_music_input(self, key, file_filter):
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose music input", str(Path.home()), file_filter)
        if chosen:
            getattr(self, key + "_field").setText(chosen)
            getattr(self, key + "_check").setChecked(True)

    def _abilities_toggled(self, on):
        self.abilities_week.setEnabled(bool(on))
        for box in (*self.abilities_lock_checks.values(), *self.abilities_star_checks.values(),
                    *self.abilities_access_combos):
            box.setEnabled(bool(on))  # choices are kept while the parent is off
        if not on:
            self.abilities_week.blockSignals(True)
            self.abilities_week.setCurrentIndex(0)
            self.abilities_week.blockSignals(False)
        self._refresh()

    def abilities_lock_settings(self) -> dict:
        """Runtime key names (lock_right_stick, ...) -> bool, as the Rosters page expects."""
        return {key.removeprefix("abilities_"): box.isChecked() for key, box in self.abilities_lock_checks.items()}

    def _apply_abilities_lock_boxes(self, settings: dict) -> None:
        """Set the three lock boxes silently: no change signal, no refresh (the caller decides that)."""
        self._abilities_lock_sync = True
        try:
            for key, box in self.abilities_lock_checks.items():
                value = settings.get(key.removeprefix("abilities_"), settings.get(key))
                if value is not None:
                    box.blockSignals(True)
                    box.setChecked(bool(value))
                    box.blockSignals(False)
        finally:
            self._abilities_lock_sync = False

    def abilities_star_settings(self) -> dict:
        """Runtime key names (right_stick_stars_only, charge_stars_only, button_moves_stars_only) -> bool."""
        return {key.removeprefix("abilities_"): box.isChecked() for key, box in self.abilities_star_checks.items()}

    def abilities_star_access(self) -> tuple:
        """The access level name for each star class (no tier, Star, Superstar, X-Factor)."""
        return tuple(combo.currentData() for combo in self.abilities_access_combos)

    def _apply_abilities_access(self, levels) -> None:
        for combo, name in zip(self.abilities_access_combos, levels):
            index = combo.findData(name)
            if index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)

    def _apply_abilities_star_boxes(self, settings: dict) -> None:
        """Set the two stars-only boxes silently (an installed disc dictates them, like the locks)."""
        for key, box in self.abilities_star_checks.items():
            value = settings.get(key.removeprefix("abilities_"), settings.get(key))
            if value is not None:
                box.blockSignals(True)
                box.setChecked(bool(value))
                box.blockSignals(False)

    def set_abilities_lock_settings(self, settings: dict) -> None:
        """From the Rosters page; emits no change signal back to Rosters, then refreshes once."""
        self._apply_abilities_lock_boxes(settings)
        self._refresh()

    def _abilities_locks_changed(self):
        if not self._abilities_lock_sync:
            self.abilities_locks_changed.emit(self.abilities_lock_settings())
        self._refresh()

    def set_music_shuffle_selection(self, document):
        """The Music page's playlist choices (schema 1) or None; b81: the shuffle itself stays off."""
        if document is None:
            self._music_shuffle_selection = None
            return
        self._music_shuffle_selection = tt.music_playlist_patch.copy_options(document)
        self._music_shuffle_selection["music_shuffle"] = False      # b81: not offered
        self._refresh()

    def project_build_settings(self):
        from .gameplay_project_ui import capture
        choices = {**capture(self), "main_menu_film": self._head_banks["main_menu_film"]}      # b82: kept while the menus' look is off
        # The plan leaves out what waits for a disc. The window stores this answer in the project and gives it back to the
        # page once the disc has been read, so a choice left out here was lost without a word (beta 81: 29 options of a
        # SOFTDRINK 2K28 start pressed while the disc was still being read).
        if self._state is None or self._reading:
            choices = self._ticked_choices(choices)
        return {**choices, **self._waiting_choices()}

    def _ticked_choices(self, choices):
        """Saved choices with the boxes as they stand, whether or not a disc can take them yet."""
        for key, box in self._boxes().items():
            if isinstance(choices.get(key), bool) and not self._locked_on(key, box):
                choices[key] = box.isChecked() or key in self._memory_ticks  # b780-m64b: set aside at 64 MB, kept
        for key, box, field in (
            ("custom_intro", self.custom_intro_check, self.custom_intro_field),
            ("modern_venues_2026", self.modern_venues_check, self.modern_venues_field),
        ):
            choices[key] = field.text().strip() if box.isChecked() else ""
        return choices

    def _waiting_choices(self) -> dict[str, object]:
        """Choices of a project or start whose boxes the open disc still holds back, without what it already carries."""
        boxes, state = self._boxes(), self._state or {}
        return {key: value for key, value in self._project_wishes.items()
                if not boxes[key].isEnabled() and str(state.get(key)) not in self._INSTALLED}

    def load_softdrink_sources(self, recipe):
        self._put_start(recipe, {})
        self._start_source, self._start_hand = recipe, {}
        self._start_own_off, self._start_own_on = set(), set()
        self._start_art = (recipe["project"], True)
        self._mark_start()

    def _put_start(self, recipe, hand):
        """The recipe's options on the page, with what the person changed since it was loaded."""
        from mod_editor.core import modpack_sources, nfl2k5_build_settings
        from .gameplay_project_ui import wanted
        plan = modpack_sources.build_plan(recipe)
        self._start_roster_file = plan.roster_edits
        recipe_choices = {**nfl2k5_build_settings.defaults(), **nfl2k5_build_settings.from_plan(plan)}
        self._start_recipe = {key for key in self._boxes() if wanted(recipe_choices, key)}
        # The person's 64 or 128 MB comes last, as they switched it: its rules then act on the whole selection.
        choices = {**nfl2k5_build_settings.from_plan(plan), **{key: value for key, value in hand.items() if key != "console_memory"}}
        self.restore_project_build_settings(choices)
        # Sources can be loaded before a disc. Keep requested path options
        # checked while their availability is waiting for source inspection.
        self.custom_intro_check.setChecked(bool(choices.get("custom_intro")))
        self.modern_venues_check.setChecked(bool(choices.get("modern_venues_2026")))
        self.softdrink_project_field.setText(recipe["project"])
        self.softdrink_project_check.setChecked(True)
        self.softdrink_project_check.show()
        self.softdrink_project_field.show()
        self.softdrink_art_button.show()
        memory = hand.get("console_memory", console_memory.of(recipe))
        self.set_console_memory(memory, refresh=False)
        self._refresh()
        # Older callers put their conversion request on the envelope, outside the original plan's overrides.
        if memory == 64 and console_memory.of(plan) != 64 and "console_memory" not in hand:
            self.apply_recommended_64()
            self._start_recipe = {key for key, box in self._boxes().items() if key in self._start_recipe and box.isChecked()}

    def show_softdrink_progress(self, words: str, part: int) -> None:
        """What the SOFTDRINK 2K28 starting point is doing; empty words end it."""
        self.softdrink_progress.setVisible(bool(words))
        self.softdrink_progress_bar.setValue(part)
        self._start_loading = bool(words)
        self._sync_start_buttons()
        self.show_softdrink_status(words)

    def forget_start(self) -> None:
        """Another selection took the page over (a preset, an opened project): nothing to compare with the recipe."""
        self._start_source, self._start_mark, self._start_hand = None, None, {}
        self._start_recipe, self._start_own_off, self._start_own_on = set(), set(), set()

    def _mark_start(self) -> None:
        """Remember the page as it stands, so that what differs at the next note is the person's own change."""
        self._start_mark = self._start_settings() if self._start_source is not None else None

    def _start_settings(self) -> dict[str, object]:
        """Every setting with its value: a saved form leaves out what is at its default, so a change back would not show."""
        from mod_editor.core import nfl2k5_build_settings
        now = {**nfl2k5_build_settings.defaults(), **self._softdrink_build_settings()}
        now["sim_qb_injuries"] = self.qb_injury_mode.currentData()     # at 64 MB they are only set aside
        now["cpu_trades"] = self.cpu_trades_mode.currentData()
        return now

    def _note_hand_changes(self) -> None:
        if self._start_source is None or self._start_mark is None:
            return
        now, boxes = self._start_settings(), self._boxes()
        ticked = {key for key, box in boxes.items() if box.isChecked()}
        self._start_own_off -= ticked       # back on without a click, as at 128 MB after the recommended 64 MB set
        self._start_own_on &= ticked | self._memory_ticks
        self._start_hand.update({key: value for key, value in now.items() if value != self._start_mark.get(key)
                                 and not (isinstance(value, bool) and key in boxes)})       # boxes: only clicks count, see renew_start
        self._start_art = (self.softdrink_project_field.text(), self.softdrink_project_check.isChecked())
        self._start_mark = None

    def _sync_start_buttons(self) -> None:
        """A starting point waits while another one loads, and the presets wait for a disc that is being read."""
        self.softdrink_start_button.setEnabled(not self._start_loading)
        wait = "Wait until the SOFTDRINK 2K28 files are ready." if self._start_loading else "Wait until your disc has been read."
        for name, button in (("softdrink_basic", self.preset_basic_button), ("softdrink_advanced", self.preset_advanced_button),
                             ("softdrink_experimental", self.preset_experimental_button)):
            free = not self._start_loading and not self._reading
            button.setEnabled(free)
            button.setToolTip(PRESET_CAPTIONS[name] if free else wait)

    def _start_off(self, wanted) -> list[str]:
        """Those of the wanted options that are off, without what the disc already has and what 64 MB or a newer option holds back."""
        boxes, state = self._boxes(), self._state or {}
        held = {*self._memory_locks, *self._memory_ticks, *self._lite_ticks, *self._untested_64_ticks, *self._replaced_ticks}
        if not self.throw_check.isChecked():
            held |= {"realistic_flight", "arc_by_distance"}         # they only say how the throw option works
        return [key for key in boxes if key in wanted and not boxes[key].isChecked() and key not in held
                and str(state.get(key)) not in self._INSTALLED]

    def _name_options(self, keys: list[str]) -> str:
        boxes = self._boxes()
        return ", ".join(self._short_label(key) + ("" if boxes[key].isEnabled() else f" ({self._skip_reason(key)})")
                         for key in keys[:8]) + (f" and {len(keys) - 8} more" if len(keys) > 8 else "")

    def watch_own_clicks(self, boxes, momentum_level) -> None:
        """Remember which options of the start the person took off: a click, with everything that goes off along with it."""
        for box in boxes:
            box.pressed.connect(self._remember_ticks)
            box.clicked.connect(self._note_own_click)
        momentum_level.activated.connect(self._note_own_level)      # it checks and unchecks boxes too

    @contextmanager
    def own_choice(self):
        """Every box that changes in here is the person's choice, as if clicked (another page's button, for example)."""
        self._remember_ticks()
        try:
            yield
        finally:
            self._note_own_click()

    def keep_redskins_by_hand(self) -> None:
        """hf811 (12/31): Keep Washington Redskins ticked on the Install page goes on here as the person's own click, so
        it stays on when SOFTDRINK 2K28 is loaded again or a disc is read."""
        with self.own_choice():
            self.keep_washington_redskins_check.setChecked(True)
        # already on (a disc that has it, or the recipe): it is the person's own choice all the same (Astra)
        self._start_own_on.add("keep_washington_redskins")
        self._start_own_off.discard("keep_washington_redskins")

    def _recommended_64_pressed(self, _checked: bool = False) -> None:
        with self.own_choice():
            self.apply_recommended_64()
        self._start_own_off -= self._memory_ticks       # these stay remembered for 128 MB

    def _note_own_level(self, _index: int = 0) -> None:
        keys, boxes = ("momentum", "momentum_contact", "accel_ramp"), self._boxes()
        now = {key for key in keys if boxes[key].isChecked()}
        self._start_own_off = (self._start_own_off | (self._start_recipe & set(keys))) - now
        self._start_own_on = (self._start_own_on - set(keys)) | (now - self._start_recipe)

    def _remember_ticks(self) -> None:
        self._ticks_before_press = {key for key, box in self._boxes().items() if box.isChecked()}

    def _note_own_click(self, _on: bool = False) -> None:
        now = {key for key, box in self._boxes().items() if box.isChecked()}
        self._start_own_off = (self._start_own_off | (self._ticks_before_press - now)) - now
        self._start_own_on = (self._start_own_on & now) | (now - self._ticks_before_press)

    def start_off_unasked(self) -> list[str]:
        """Options of the loaded SOFTDRINK 2K28 that are off although the person did not take them off."""
        return self._start_off(self._start_recipe - self._start_own_off)

    def renew_start(self) -> bool:
        """The end of every disc read: the loaded SOFTDRINK 2K28 goes on again, as if its button were pressed again, with
        what the person changed since. Then the page is compared with the recipe and names what is off."""
        if self._start_source is None or self._state is None or self._reading:
            return False
        art, league = self._start_art
        try:
            self._put_start(self._start_source, self._start_hand)
        except (ValueError, OSError) as exc:        # its unpacked files are gone, for example
            self.forget_start()
            self.show_softdrink_status(f"SOFTDRINK 2K28 could not be put on again for this disc: {exc} "
                                       f"Press {SOFTDRINK_START} again.")
            return False
        self._preset_applying = True        # as in a preset: no box pulls another one along
        try:
            for key, box in self._boxes().items():
                if key in self._start_own_off | self._start_own_on and box.isEnabled() and not self._locked_on(key, box):
                    box.setChecked(key in self._start_own_on)
                if key in self._start_own_off:
                    self._project_wishes.pop(key, None)
        finally:
            self._preset_applying = False
        self._refresh()
        self.softdrink_project_field.setText(art)
        self.softdrink_project_check.setChecked(league)
        self._mark_start()
        missing = self.start_off_unasked()
        if not missing:
            self.show_softdrink_status(START_LOADED)
            return True
        self.show_softdrink_status(f"SOFTDRINK 2K28 is loaded, but {len(missing)} of its options "
                                   f"{'are' if len(missing) != 1 else 'is'} off: {self._name_options(missing)}. Check them below before you press Make my disc.")
        return True

    def show_softdrink_status(self, text: str) -> None:
        self.softdrink_status.setText(text)
        self.softdrink_status.setVisible(bool(text))

    def portrait_build_choices(self) -> tuple[Path | None, bool]:
        """The league artwork and portrait bank this Build page currently selects."""
        selected = self.softdrink_project_field.text().strip() if self.softdrink_project_check.isChecked() else ""
        faces = self.rookie_faces_check.isChecked() or (self._state or {}).get("rookie_faces") in ("applied", "previous")
        return (Path(selected) if selected else None), faces

    def _softdrink_build_settings(self):
        choices = self.project_build_settings()
        # plan() intentionally omits source-gated edits before a clean image
        # is inspected. Preserve the user's actual selections across that read.
        waiting = self._waiting_choices()
        for key, box in self._boxes().items():
            if isinstance(choices.get(key), bool) and key not in waiting:
                choices[key] = box.isChecked() or key in self._memory_ticks  # b780-m64b: set aside at 64 MB, kept
        for key, box, field in (
            ("custom_intro", self.custom_intro_check, self.custom_intro_field),
            ("modern_venues_2026", self.modern_venues_check, self.modern_venues_field),
        ):
            choices[key] = field.text().strip() if box.isChecked() or key in waiting else ""
        return choices

    def choose_softdrink_art(self):
        from .modpack_sources_qt import SourceSelection
        dialog = None
        try:
            dialog = SourceSelection(self.softdrink_project_field.text(), self)
            if dialog.exec_() != dialog.Accepted:
                return
            source = Path(self.softdrink_project_field.text())
            output, _ = QFileDialog.getSaveFileName(self, "Save selected league artwork", str(source.with_name("SOFTDRINK-league-selected.json")), "League project (*.json)")
            if output:
                dialog.save(output, overwrite=platform_compat.io_path(output).exists())
                self.softdrink_project_field.setText(output)
        except (ValueError, OSError) as exc:
            show_operation_error(self, "select league artwork", str(exc))
        finally:
            if dialog is not None:
                dialog.deleteLater()

    def _announce_keep_change(self, before: bool) -> None:
        """Panels restore under blocked signals; tell the listeners of the Keep Washington Redskins box (the team-name
        Details, the Text tab's preview) when the box ended up different from what they last saw."""
        now = self.keep_washington_redskins_check.isChecked()
        if now != before:
            self.keep_washington_redskins_check.toggled.emit(now)

    def restore_project_build_settings(self, state):
        keep_before = self.keep_washington_redskins_check.isChecked()
        self._project_settings_restored = bool(state)
        from .gameplay_project_ui import restore
        from mod_editor.core import nfl2k5_build_settings as saved
        choices = saved.build_settings(state)
        self._sim_qb_authored = bool(state)
        self._my_career_home = choices.get("my_career_home", mod_build.BuildPlan.my_career_home)
        self._head_banks = {key: choices.get(key) or "" for key in self._head_banks}
        self._pack_film = self._head_banks["main_menu_film"] or self._pack_film
        self.official_marks_pack_field.setText(choices.get("official_marks_pack") or "")
        self.super_bowl_user_art_field.setText(choices.get("super_bowl_user_art") or "")
        self._replaced_ticks.clear()
        restore(self, state)
        self._hold_replaced()      # a project of an earlier beta has the legend on
        self._sim_qb_injury_mode_changed()
        for key, field, box in (("custom_intro", self.custom_intro_field, self.custom_intro_check),
                                ("modern_venues_2026", self.modern_venues_field, self.modern_venues_check)):
            path = choices.get(key) or ""
            field.setText(path)
            if box.isEnabled() or self._state is None:     # a disabled box takes its value from the disc state alone (b81 W4)
                box.setChecked(bool(path))
            elif path:
                self._project_wishes[key] = path
        self._announce_keep_change(keep_before)

    def music_build_settings(self):
        document = tt.music_playlist_patch.copy_options(self._music_shuffle_selection)
        enabled = self.music_shuffle_check.isChecked()
        if document is not None:
            document["music_shuffle"] = enabled
        return tt.music_playlist_patch.build_settings({
            "music_shuffle": enabled, "music_shuffle_selection": document})

    def restore_music_build_settings(self, state):
        checked = tt.music_playlist_patch.build_settings(state)
        self._music_shuffle_selection = checked.get("music_shuffle_selection")
        if self._music_shuffle_selection:
            self._music_shuffle_selection["music_shuffle"] = False      # b81: not offered
        self._refresh()

    def set_music_policy(self, values):
        self.music_policy_check.setChecked(values.get("music_policy") == "jukebox_menus")
        self.music_unlock_check.setChecked(bool(values.get("music_unlock")))
        self.music_userlist_check.setChecked(bool(values.get("music_userlist")))
        self._refresh()

    def _add_option_pack(self):
        seed = str(mod_build.ROOT / "data/playbooks/softdrink_option.2k5book")
        if not any(platform_compat.paths_alias(seed, p) for p in self.playbook_packs):
            self.set_playbook_packs([*self.playbook_packs, seed])
            self._packs_edited()

    def _add_match_coverage_pack(self) -> None:
        seed = str(mod_build.ROOT / "data/playbooks/softdrink_match_coverage.2k5book")
        paths = list(self.playbook_packs)
        if not any(platform_compat.paths_alias(seed, path) for path in paths):
            paths.append(seed)
        self.set_playbook_packs(paths)
        self._packs_edited()

    def _add_modern_defense_pack(self) -> None:
        seed = str(mod_build.ROOT / "data/playbooks/softdrink_modern_defense.2k5book")
        paths = list(self.playbook_packs)
        if not any(platform_compat.paths_alias(seed, path) for path in paths):
            paths.append(seed)
        self.set_playbook_packs(paths)
        self._packs_edited()

    def _add_playbook_pack(self) -> None:
        chosen, _f = QFileDialog.getOpenFileNames(self, "Choose playbook packs", str(Path.home()),
                                                  "Playbook packs (*.2k5book);;All files (*)")
        if chosen:
            self.set_playbook_packs(list(self.playbook_packs) + [str(path) for path in chosen])
            self._packs_edited()

    def _remove_playbook_pack(self) -> None:
        rows = sorted({index.row() for index in self.packs_list.selectedIndexes()}, reverse=True)
        remaining = list(self.playbook_packs)
        for row in rows:
            if 0 <= row < len(remaining):
                del remaining[row]
        self.set_playbook_packs(remaining)
        self._packs_edited()

    def set_playbook_packs(self, paths: list[str]) -> None:
        """The community packs installed into the copy, in order (also used by tests)."""

        self.playbook_packs = [str(path) for path in paths]
        self.packs_list.clear()
        for path in self.playbook_packs:
            self.packs_list.addItem(Path(path).name)
        self.refresh_book_set()
        self._refresh()

    # ----------------------------------------------- modern / classic books
    def _book_host(self):
        """The facade when it can hold a book set (a disc is open), else None."""

        host = self._facade
        if (host is None or not getattr(host, "source_ready", False)
                or not callable(getattr(host, "set_softdrink_book_set", None))
                or not callable(getattr(host, "project_softdrink_book_set", None))):
            return None
        return host

    def book_set_info(self) -> dict | None:
        """What the project's pack list makes modern and classic, from the facade; None without a disc."""

        host = self._book_host()
        if host is None:
            return None
        try:
            return host.project_softdrink_book_set()
        except ModEditorError:
            return None

    def refresh_book_set(self) -> None:
        """Update the Modern N, Classic M line and the three buttons (read only)."""

        info = self.book_set_info()
        self.book_set_status.setText(book_set_status_text(info))
        source = self.source_field.text().strip()
        usable = (info is not None and self._available.get("playbook_packs", True)
                  and (not source or tt.is_disc_image(source)))
        for button in (self.book_all_button, self.book_none_button, self.book_choose_button):
            button.setEnabled(usable)
        if info is None:
            reason = "Open your game disc first (top right)."
        elif not usable:
            reason = "Full disc required."
        else:
            reason = ""
        self.book_all_button.setToolTip(reason or "Every team gets the modern SOFTDRINK playbook, offense and "
                                        "defense together (the books on the SOFTDRINK 2K28 disc).")
        self.book_none_button.setToolTip(reason or "Every team keeps the classic 2004 book from the source disc.")
        self.book_choose_button.setToolTip(reason or "Pick which teams get the modern book; the others keep the "
                                           "classic 2004 book.")

    def _packs_edited(self) -> None:
        """A pack was added or removed here: store the list in the project so Playbooks & Plays agrees."""

        host = self._book_host()
        if host is not None:
            try:
                self._sync_packs_to_host(host)
            except (ModEditorError, ValueError, OSError) as exc:
                show_operation_error(self, "save the playbook pack list", str(exc), source_unchanged=False)
        self.refresh_book_set()
        self.book_set_changed.emit()

    def _sync_packs_to_host(self, host) -> None:
        state = dict(host.project_build_settings())
        state["playbook_packs"] = list(self.playbook_packs)
        host.set_project_build_settings(state)

    def _apply_book_set(self, teams) -> None:
        """All 32 (None), none ([]) or the given teams modern; the facade does the work."""

        host = self._book_host()
        if host is None:
            return
        if not leave_own_plays(self, host, teams):
            self.refresh_book_set()
            return
        try:
            self._sync_packs_to_host(host)       # pending choices first, so the facade edits the real list
            host.set_softdrink_book_set(teams)
            self.set_playbook_packs(list(host.project_build_settings().get("playbook_packs", ())))
        except (ModEditorError, ValueError, OSError) as exc:
            show_operation_error(self, "choose the playbook books", str(exc), source_unchanged=False)
            self.refresh_book_set()
            return
        self.book_set_changed.emit()

    def _use_classic(self) -> None:
        """The button beside the reason: the 2004 playbook for the clubs with own plays, nothing else changes."""

        host, clubs = self._book_host(), own_play_conflicts(self._facade)
        if host is None or not clubs:
            return
        try:
            self._sync_packs_to_host(host)
            host.use_classic_books(clubs)
            self.set_playbook_packs(list(host.project_build_settings().get("playbook_packs", ())))
        except (ModEditorError, ValueError, OSError) as exc:
            show_operation_error(self, "choose the playbook books", str(exc), source_unchanged=False)
            self.refresh_book_set()
            return
        self.book_set_changed.emit()

    def _choose_book_teams(self) -> None:
        info = self.book_set_info()
        if info is None:
            return
        dialog = BookSetTeamsDialog(info, self)
        try:
            if dialog.exec_() == dialog.Accepted:
                self._apply_book_set(dialog.selected_teams())
        finally:
            dialog.deleteLater()

    def _choose_career_stats(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose a career stats CSV", str(Path.home()), "CSV (*.csv);;All files (*)")
        if chosen:
            self.career_stats_field.setText(chosen)
            self.career_stats_check.setChecked(True)
            self._refresh()

    def _choose_honors_history(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose an award history file", str(Path.home()),
                                                 "Award history (*.json *.csv);;All files (*)")
        if chosen:
            self.honors_history_field.setText(chosen)
            self.honors_history_check.setChecked(True)
            self._refresh()

    def _choose_team_history(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose a team history CSV", str(Path.home()), "CSV (*.csv);;All files (*)")
        if chosen:
            self.team_history_field.setText(chosen)
            self.team_history_check.setChecked(True)
            self._refresh()

    def _choose_prospect_names(self) -> None:
        chosen, _f = QFileDialog.getOpenFileName(self, "Choose a prospect names CSV", str(Path.home()), "CSV (*.csv);;All files (*)")
        if chosen:
            self.prospect_names_field.setText(chosen)
            self.prospect_names_check.setChecked(True)
            self._refresh()

    def _choose_target(self) -> None:
        is_image = bool(self.source_field.text()) and tt.is_disc_image(self.source_field.text())
        chosen, _f = QFileDialog.getSaveFileName(self, "Where should the new disc go?" if is_image else "Save the patched executable as",
                                                 f"ESPN NFL 2K5 (modded){console_memory.FILE_NAME_ENDING[self.console_memory()]}.xiso.iso" if is_image else "default_modded.xbe",
                                                 IMAGE_FILTER if is_image else XBE_FILTER)
        if chosen:
            self.target_field.setText(mod_build.image_target_path(chosen) if is_image else chosen)
            self._target_generated = False
            self._refresh()

    def synced_folder_advice(self) -> str:
        """A heads-up, not a refusal, when the disc copy or its source sits in a OneDrive-managed folder.

        OneDrive uploads and scans a 6 GB image while it is written, which stalled or failed builds for
        testers (the Source-changed install, and a project build that refuses a synced output folder only
        after Make my disc). Windows only: the check reads OneDrive's own sync-root variables and the
        Files On-Demand tag, and does nothing elsewhere."""

        from mod_editor.core import nfl2k5_build_service as service
        notes = []
        for role, text in (("disc copy", self.target_field.text().strip()),
                           ("source disc", self.source_field.text().strip())):
            if not text:
                continue
            try:
                found = service._cloud_synced_root(Path(text).parent)
            except (OSError, ValueError):
                found = None
            if found is not None:
                notes.append(f"the {role} is in {found[0]}")
        if not notes:
            return ""
        return ("OneDrive warning: " + " and ".join(notes) + ", a folder OneDrive syncs. It uploads and scans the 6 GB disc while it is "
                "written, which can make a build crawl or fail. For a safe build choose a plain folder such as C:\\2K5 "
                "for the disc copy (Choose…).")

    def confirmation_text(self, plan: mod_build.BuildPlan, *, brief: bool = False) -> str:
        """What the user is about to make: source, output, every selected change and file.

        ``brief`` keeps the dialog's first screen short: the first six changes and a count. The full
        text is the same call without it, and sits under Show Details (and in the build summary)."""

        for key in ("music_project", "music_library"):
            if getattr(self, key + "_check").isChecked() and not getattr(plan, key) and not (key == "music_project" and self._include_session_project()):
                raise ValueError("Choose a " + key.replace("_", " ") + " before building")
        is_image = tt.is_disc_image(plan.source)
        labels = self.selected_labels()
        if brief and len(labels) > BRIEF_CHANGES:
            changes = (f"{len(labels)} selected: " + ", ".join(labels[:BRIEF_CHANGES])
                       + f" … (+{len(labels) - BRIEF_CHANGES} more; the full list is under Show Details)")
        else:
            changes = ", ".join(labels) or "none"
        lines = [f"Source (unchanged): {plan.source}",
                 (f"Replace existing disc copy: {plan.target}" if plan.overwrite
                  else f"New {'disc' if is_image else 'executable'}: {plan.target}"),
                 "", "Changes: " + changes]
        files = []
        if self.softdrink_project_check.isChecked():
            files.append(f"SOFTDRINK league artwork: {self.softdrink_project_field.text()}")
            if self.own_art_text():
                files.append(self.own_art_text())
        if plan.team_history and plan.team_history != "retail":
            files.append(f"team history CSV: {Path(plan.team_history).name}")
        if plan.career_stats:
            files.append(f"career stats CSV: {Path(plan.career_stats).name}")
        if plan.honors_history and plan.honors_history != "builtin":
            files.append(f"award history: {Path(plan.honors_history).name}")
        if plan.prospect_names and plan.prospect_names != "modern":
            files.append(f"prospect names CSV: {Path(plan.prospect_names).name}")
        if plan.roster_edits:
            files.append(f"roster edits: {Path(plan.roster_edits).name}")
        if plan.weather_plan:
            files.append(f"Climate plan: {Path(plan.weather_plan).name}")
        if plan.custom_intro:
            files.append(f"custom intro movie: {Path(plan.custom_intro).name}")
        if plan.modern_venues_2026:
            files.append(f"2026 venue art: {Path(plan.modern_venues_2026).name}")
        if plan.player_heads_bank:
            files.append(f"player heads: {Path(plan.player_heads_bank).name}")
        if plan.prospect_heads_bank:
            files.append(f"prospect heads: {Path(plan.prospect_heads_bank).name}")
        if plan.main_menu_film:
            files.append(f"main menu film: {Path(plan.main_menu_film).name}")
        if plan.espn25_plan:
            files.append(f"NFL Moments plan: {Path(plan.espn25_plan).name}")
        if plan.playbook_packs:
            files.append(self._playbook_label(files=True))
        if self._include_session_project():
            files.append("shared project: all current edits, including Music replacements")
            models = list(getattr(self._facade, "model_project_plan", ()))
            if brief and len(models) > BRIEF_CHANGES:
                lines.append(f"Models: {len(models)} (listed under Show Details; not seen in the game yet)")
            else:
                for model in models:
                    lines.append("Model: " + model["summary"] + " (checked; not seen in the game yet)")
        if plan.commentary:
            files.append(f"commentary lines: {len(plan.commentary)}")
        if plan.player_tags:
            files.append(f"star players: {len(plan.player_tags)}")
        if files:
            lines.append("Files: " + "; ".join(files))
        if getattr(plan, "console_memory", 128) == 64:  # b780-m64b
            lines += ["", "Console memory: " + console_memory.LABELS[64] + ". For the full experience use xemu at 128 MB."]
            prediction = self._memory_budget_result[0] if self._memory_budget_result else None
            if console_memory.alternate_kit_shortfall(prediction):
                lines.append(console_memory.alternate_kit_warning(prediction))
            if console_memory.roster_fit_applies(plan) and not console_memory.roster_fit_problem(plan):
                lines.append(console_memory.ROSTER_FIT_NOTE)
        spacing_note = mod_build.uniform_digit_spacing_note(plan)
        if spacing_note:
            lines += ["", spacing_note]
        if hires_game_memory_warning_applies(plan):  # b81 P 12/12: on the first screen too, never only under Show Details
            lines += ["", HIRES_GAME_MEMORY_WARNING]
        lines += ["", (LONG_BUILD if mod_build.rewrites_archives(plan) else "Takes a few minutes. ") + XEMU_LINE]
        return "\n".join(lines)

    def _preview_music_library(self):
        if not self.music_preview_button.isEnabled():
            return
        source = self.source_field.text().strip()
        recipe = self.music_library_field.text().strip()
        self._music_preview_identity = (source, recipe)

        def preview(progress):
            from mod_editor.core import nfl2k5_music_banks
            progress("Checking music library sizes...", 0, 0)
            result = nfl2k5_music_banks.plan(source, recipe)
            result["source_descriptor_counts"] = nfl2k5_music_banks.read_descriptor_counts(source)
            progress("Music library sizes checked", 1, 1)
            return result

        task = _Task(preview)
        task.signals.progress.connect(self.progress_label.setText)
        task.signals.finished.connect(self._music_preview_done)
        task.signals.failed.connect(self._music_preview_failed)
        self._task = task
        self._heartbeat_timer.start()
        self._heartbeat()
        self.operation_state_changed.emit(True)
        self.progress_bar.show()
        self._refresh()
        self._pool.start(task)

    def _finish_music_preview(self):
        self._heartbeat_timer.stop()
        self._task = None
        self.operation_state_changed.emit(False)
        self.progress_bar.hide()
        self.progress_label.setText("")
        self._refresh()

    def _music_preview_done(self, result):
        self._finish_music_preview()
        if self._music_preview_identity != (self.source_field.text().strip(), self.music_library_field.text().strip()):
            self.music_preview_label.setText("The source or recipe changed. Preview again for current sizes.")
            return
        if "source_descriptor_counts" in result:
            self.music_library_preview_ready.emit(result["source_descriptor_counts"], result)
        output = result["layout"]["image_size"]
        scratch = result["scratch_bytes"] + result["source_size"]
        if self._include_session_project() or self.music_project_check.isChecked():
            scratch += result["source_size"]
        self.music_preview_label.setText(
            f"Projected library output: {output:,} bytes ({output / 1024**3:.2f} GiB). "
            f"Temporary space for this build: about {scratch:,} bytes ({scratch / 1024**3:.2f} GiB). "
            "Other selected changes may increase these estimates. Sizes are checked again during the build. "
            "Choose songs on the Music Playlist page, up to 100 per build.")

    def _music_preview_failed(self, message):
        self._finish_music_preview()
        self.music_preview_label.setText(plain_failure("preview the music library", message))

    def _include_session_project(self):
        return bool(getattr(self._facade, "_session", None) is not None
                    and getattr(self._facade, "modified_count", 0))

    def _build_operation(self, plan, progress, include_session=False, softdrink_project=None):
        """The worker side of Make my disc (b791-h3: tracked, logged, and reported when it stops).

        Every build runs inside ``build_steps.track``: each step, every progress line, the notes and any left-out
        step are recorded. A finished build writes its build log beside the disc (and a copy in the Studio's log
        folder). A build that stops writes, here on the worker and before the dialog opens, the full errors.log entry,
        the build log and the diagnostic .zip with the project doctor's report; the exception carries where they are.
        """
        from mod_editor.core import build_report, build_steps
        labels = list(getattr(self, "_requested_build_labels", ()) or ())
        tracked = build_steps.track(progress)
        try:
            with tracked:
                receipt = self._run_build(plan, tracked.progress, include_session, softdrink_project)
        except BaseException as exc:
            self._record_failed_build(tracked.tracker, exc, plan, labels, progress, include_session, softdrink_project)
            raise
        try:
            record = build_report.record_end(tracked.tracker, plan=plan, labels=labels, receipt=receipt,
                                             log_directory=_studio_log_directory())
            if record.build_log:
                receipt["build_log"] = record.build_log
        except Exception:  # noqa: BLE001 - a log that cannot be written never fails a finished build
            pass
        # Some resource passes follow the receipt's earlier inspection. Keep
        # the existing final source-state refresh, on this worker rather than
        # in the completion dialog's GUI callback. A courtesy refresh failure
        # does not turn an already verified/published build into a failed build.
        progress.published = True
        progress("Reading the finished disc's settings", 0, 0)
        receipt["_build_panel_state"] = None
        try:
            from mod_editor.core.studio_inspection import inspect_source
            receipt["_build_panel_state"] = inspect_source(Path(receipt["target"]), marks_pack=plan.official_marks_pack)
        except Exception:
            pass
        return receipt

    def _doctor_project(self, include_session, softdrink_project):
        """What the project doctor should read after a failed build: the project that went into that build.

        b780-uxfix: the main window's saved project or open session came first even when the build was options
        only or built the SOFTDRINK source project, so the report could describe a project that was never built.
        Now: the SOFTDRINK source project when it was built; nothing for an options-only build; for a build of the
        open session's edits, the main window's choice (``doctor_project``: the saved .2k5mod when unchanged), else
        the session itself.
        """
        if softdrink_project:
            return Path(softdrink_project)
        if not include_session:
            return None
        chooser = getattr(self, "doctor_project", None)
        if callable(chooser):
            try:
                chosen = chooser()
                if chosen is not None:
                    return chosen
            except Exception:  # noqa: BLE001
                pass
        return getattr(self._facade, "_session", None)

    def _record_failed_build(self, tracker, exc, plan, labels, progress, include_session, softdrink_project):
        """Write the build log, the errors.log entry and the diagnostic .zip of a build that stopped (never raises)."""
        from mod_editor.core import build_report, build_steps
        try:
            if not isinstance(exc, Exception) or build_steps.is_cancel(exc):
                # A cancel is not a fault: the build log says where it was; no errors.log entry and no report.
                build_report.record_end(tracker, plan=plan, labels=labels, log_directory=_studio_log_directory())
                return

            def say(message, done=0, total=0):
                try:
                    progress(message, done, total)
                except Exception:  # noqa: BLE001 - a Cancel here only skips the doctor, never the report
                    pass

            def doctor():
                project = self._doctor_project(include_session, softdrink_project)

                def doctor_progress(message, done=0, total=0):
                    progress(f"Diagnostic report, project doctor: {message}", done, total)  # Cancel stops the doctor

                return build_report.run_doctor(project, plan.source, plan, progress=doctor_progress,
                                               workers=build_report.default_workers(),
                                               labels=getattr(self, "_requested_option_words", None))

            from mod_editor.gui import crash_report
            append = ((lambda text: crash_report.write_report(text, "2K5 Mod Studio"))
                      if crash_report.reports_enabled("2K5 Mod Studio") else None)
            record = build_report.record_failure(
                tracker, exc, plan=plan, labels=labels, log_directory=_studio_log_directory(),
                append_errors_log=append, doctor=doctor, progress=say)
            exc.studio_build_record = record.as_dict()
        except Exception:  # noqa: BLE001 - reporting must never hide the build's own error
            pass

    def _run_build(self, plan, progress, include_session=False, softdrink_project=None):
        require_original_books(plan, progress)
        with self._own_books_of(plan, include_session) as own:
            return self._run_checked_build(plan, progress, include_session, softdrink_project, own)

    @contextmanager
    def _own_books_of(self, plan, include_session):
        """The own formations of the open project that this build takes as packs, in a folder that lives as long as it."""
        from mod_editor.core import nfl2k5_project_check as project_check
        rows = getattr(self._facade, "own_play_rows", None)
        if not include_session or not callable(rows) or not rows():
            yield None                                       # nothing of the kind: the build is what it always was
            return
        with tempfile.TemporaryDirectory(prefix="2k5-own-plays-") as folder:
            own = project_check.own_books(plan, rows(), folder)
            yield own if own.rows else None

    def _run_checked_build(self, plan, progress, include_session, softdrink_project, own_books):
        from mod_editor.core import nfl2k5_project_check as project_check
        if own_books is not None:
            plan = replace(plan, playbook_packs=(*own_books.packs, *plan.playbook_packs))
        def open_project():
            service, cache, session = self._open_project_for(plan)
            return (service if own_books is None else project_check.OwnBooksService(service, own_books)), cache, session
        if plan.modern_naming and getattr(self._facade, "source_ready", False):
            tt.modern_naming_patch.catalog_overrides(self._facade.text_catalog_snapshot(progress), enabled=True,
                                                    value_lookup=self._facade.text_value)
        if plan.team_names_2026 and getattr(self._facade, "source_ready", False):
            if platform_compat.paths_alias(plan.source, self._facade.source_path):
                from mod_editor.core import nfl2k5_team_names_2026 as names
                names.catalog_overrides(self._facade.text_catalog_snapshot(progress), enabled=True,
                                        value_lookup=self._facade.text_value,
                                        keep_washington=plan.keep_washington_redskins)
        if softdrink_project:
            own = open_project() if include_session else None   # the user's own pictures go on top of ours
            receipt = mod_build.build_with_league(plan, softdrink_project, progress, own=own)
        elif not include_session:
            receipt = mod_build.build(plan, progress, require_change=True)
        else:
            receipt = mod_build.build_with_project(plan, *open_project(), progress, require_change=True)
        if own_books is not None:
            try:
                words = project_check.own_books_on_disc(receipt.get("target") or plan.target, own_books)
            except (OSError, ValueError, ModEditorError) as exc:     # a finished disc is never failed by its own check
                words = f"Your own formations and plays: the check on the finished disc could not run ({str(exc)[:200]})."
            receipt.setdefault("user_notes", []).append(words)
        return receipt

    def _open_project_for(self, plan):
        """(build service, cache, session) of the open project, whose disc must be the one this build starts from."""
        source = _resolved_build_file(plan.source, "The file to build from")
        facade = self._facade
        with facade._lock:
            cache, session = facade._cache, facade._session
            if source != _resolved_build_file(facade.source_path, "The open project's game disc"):
                raise ValueError("Choose the open project's source disc to include its staged edits")
        return facade.build_service, cache, session

    def _own_art_counts(self):
        """What of the open project goes on top of the league artwork (nfl2k5_own_uniforms.counts), read again when the project changed."""
        session = self._facade._session
        key = (id(session), getattr(self._facade, "modified_count", 0), tuple(getattr(edit, "asset_id", "") for edit in session.iter_project_png_edits()))
        if getattr(self, "_own_art_key", None) != key:
            from mod_editor.core import nfl2k5_own_uniforms
            edits = session.canonical_document()["edits"]
            self._own_art_key, self._own_art, self._own_faces = key, nfl2k5_own_uniforms.counts(edits), {}
        bank = self._head_banks.get("player_heads_bank", "")
        if bank not in self._own_faces:
            from mod_editor.core import nfl2k5_own_uniforms
            self._own_faces[bank] = nfl2k5_own_uniforms.faces_words(nfl2k5_own_uniforms.hidden_faces(session.canonical_document()["edits"], bank))
        return self._own_art

    def own_art_text(self):
        """One plain line on the page: the user's own pictures and changes go on top of the SOFTDRINK art. "" when there are none."""
        if not (self.softdrink_project_check.isChecked() and self._include_session_project()):
            return ""
        try:
            found = self._own_art_counts()
        except Exception:  # noqa: BLE001 - an edit that cannot be read is named by the build's own check
            return "Your open project goes on top of the SOFTDRINK art."
        own, others, lines = found["own"], found["others"], []
        if own:
            lines.append(f"Your {own} own uniform picture{'s go' if own != 1 else ' goes'} on top of the SOFTDRINK art.")
        if others:
            lines.append(f"Your {others} other change{'s take' if others != 1 else ' takes'} the place of ours.")
        if found["helmets_without_card"]:
            lines.append("Team Select keeps showing the SOFTDRINK helmet unless you change the helmet cards of that uniform too.")
        if found["helmets_only_a"]:
            lines.append("Most players wear the helmet named Player Model C, so change that picture too.")
        if self._own_faces[self._head_banks.get("player_heads_bank", "")]:
            lines.append(self._own_faces[self._head_banks.get("player_heads_bank", "")])
        return " ".join(lines)

    def _refresh_own_art(self):
        """The line about the user's own pictures, and the Hi-res pack grayed out beside the league artwork (and the other way round)."""
        text = self.own_art_text()
        self.own_art_label.setText(text)
        self.own_art_label.setVisible(bool(text))
        league, hires = self.softdrink_project_check, self.hires_pack_check
        blocked = league.isChecked() and not hires.isChecked()
        if blocked or getattr(self, "_hires_off_for_art", False):
            hires.setEnabled(not blocked and self._hires_disc_allows)
            hires.setToolTip(mod_build.HIRES_LEAGUE_ARTWORK if blocked else hires.accessibleDescription())
        self._hires_off_for_art = blocked
        self.hires_league_label.setVisible(blocked)
        other = hires.isChecked() and not league.isChecked()
        league.setEnabled(not other)
        league.setToolTip(mod_build.HIRES_LEAGUE_ARTWORK if other else league.accessibleDescription())

    def _heartbeat(self):
        if self._task is not None:
            message = self._task.latest_progress
            now = time.monotonic()
            elapsed = max(0, int(now - self._task.started))
            quiet = max(0, int(now - self._task.last_update))
            message += f" • {elapsed // 60}:{elapsed % 60:02d} elapsed"
            if quiet >= 5:
                message += f" • Still working; last progress update {quiet} s ago"
            self.progress_label.setText(message)
            self.progress_text_changed.emit(message)

    def _confirm_make_disc(self, plan: mod_build.BuildPlan) -> bool:
        """Ask before writing. A long change list goes under Show Details, so OK and Cancel stay on screen
        (testers with many options ticked could not reach OK: a plain message box grew taller than the screen)."""

        full = self.confirmation_text(plan)
        brief = self.confirmation_text(plan, brief=True)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Make my disc?")
        box.setText(brief)
        off = self.start_off_unasked()
        if off:
            box.setInformativeText(f"Off, but part of SOFTDRINK 2K28: {self._name_options(off)}. The disc will be made without "
                                   f"{'it' if len(off) == 1 else 'them'}. Press Cancel to check the page.")
        if brief != full:
            box.setDetailedText(full)
        box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        return box.exec_() == QMessageBox.Ok

    def _build(self) -> None:
        # The blocker runs first: it is what takes the page back to the disc a
        # vanished build copy came from, and the plan must name the file the
        # page is on afterwards, not the one it was on before.
        if self.blocker():
            return
        plan = self._plan_for_build()
        if not self._confirm_make_disc(plan):
            return
        self._requested_build_summary = f"2K5 Mod Studio {BUILD_RELEASE_TAG}\n" + self.confirmation_text(plan)
        self._requested_build_labels = self.selected_labels()
        # b791-h3: every option's Build tab words, read here on the GUI thread, for a failed build's project doctor
        self._requested_option_words = {key: box.text().replace("&&", "&") for key, box in self._boxes().items()}
        # What this build starts from, kept so a renamed or moved copy never
        # costs the next build its source (see _recover_missing_source). A
        # chain keeps the file it began at, not the copy before last.
        if not self._source_is_last_build:
            self._source_before_build = plan.source
            self._state_before_build = dict(self._state) if isinstance(self._state, dict) else None
        self._last_build_summary = self._requested_build_summary + "\n\nBuild in progress."
        self.copy_summary_button.setEnabled(True)
        include_session = self._include_session_project()
        softdrink_project = self.softdrink_project_field.text().strip() if self.softdrink_project_check.isChecked() else None
        task = _Task(writing(self, "The modded disc",
                             lambda progress: self._build_operation(plan, progress, include_session, softdrink_project),
                             self._pool))
        task.signals.progress.connect(self.progress_label.setText)
        task.signals.counts.connect(self._progress_counts)
        task.signals.finished.connect(self._done)
        task.signals.failed.connect(self._failed)
        self._task = task
        self._heartbeat_timer.start()
        self._heartbeat()
        self.operation_state_changed.emit(True)
        self.progress_bar.show()
        self._refresh()
        self._pool.start(task)

    def _check_project(self) -> None:
        """Check my project (b779-ce1; b791 h4 v2: the whole dive of nfl2k5_project_check.doctor), off the GUI thread,
        nothing written to the project or the disc."""
        if self.blocker():
            return
        plan = self._plan_for_build()
        include_session = self._include_session_project()
        facade = self._facade
        artwork = self.softdrink_project_field.text().strip() if self.softdrink_project_check.isChecked() else ""
        labels = {key: box.text().replace("&&", "&") for key, box in self._boxes().items()}

        def operation(progress):
            from mod_editor.core import nfl2k5_project_check as project_check
            project, index = None, None
            if artwork:
                project = Path(artwork)
            elif include_session:
                from mod_editor.core.equipment_staging import cached_equipment_fit_rows
                with facade._lock:
                    session = facade._session
                    project = project_check.ProjectInputs(
                        name=str(getattr(session, "name", "") or "open project"),
                        asset_ids=project_check.assets_from_session(session),
                        paths=project_check.paths_from_session(session),
                        fit_rows=list(cached_equipment_fit_rows(session)))
                    cache = facade._cache
                    index = cache.pack0 if cache is not None else None
                project.document = facade.build_service.preflight_project(session)
            return project_check.doctor(project, plan.source, plan, progress=progress, source_index=index,
                                        labels=labels)

        task = _Task(operation)
        task.signals.progress.connect(self.progress_label.setText)
        task.signals.counts.connect(self._progress_counts)
        task.signals.finished.connect(self._check_done)
        task.signals.failed.connect(self._check_failed)
        self._task = task
        self._heartbeat_timer.start()
        self._heartbeat()
        self.operation_state_changed.emit(True)
        self.progress_bar.show()
        self._refresh()
        self._pool.start(task)

    def _check_done(self, report: object) -> None:
        self._heartbeat_timer.stop()
        self._task = None
        self.operation_state_changed.emit(False)
        self.progress_bar.hide()
        self.progress_label.setText("")
        summary = report.summary() if callable(getattr(report, "summary", None)) else report.text()
        self._last_check_report = report
        self._last_build_summary = f"2K5 Mod Studio {BUILD_RELEASE_TAG}\nCheck my project\n\n{summary}"
        self.copy_summary_button.setEnabled(True)
        self.status_label.setText(summary)
        self._show_check_report(report, summary)
        self._refresh()

    def _show_check_report(self, report: object, summary: str) -> None:
        """The summary with the whole report behind Show Details, and Save report... to keep it (text, JSON and the
        summary, for a help request)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information if getattr(report, "ok", True) else QMessageBox.Warning)
        box.setWindowTitle("Check my project")
        box.setText(summary)
        full = report.text()
        if full != summary:
            box.setDetailedText(full)
        save = box.addButton("Save report\u2026", QMessageBox.ActionRole) if callable(getattr(report, "write", None)) else None
        box.addButton(QMessageBox.Ok)
        box.exec_()
        if save is not None and box.clickedButton() is save:
            self._save_check_report(report)

    def _save_check_report(self, report: object, folder: str | None = None) -> list:
        """Write the report's three files into a folder the person picks; returns the paths written."""
        if folder is None:
            folder = QFileDialog.getExistingDirectory(self, "Save the project check report in")
        if not folder:
            return []
        try:
            written = list(report.write(folder).values())
        except OSError as exc:
            QMessageBox.warning(self, "Could not save the report", plain_error(exc))
            return []
        self.status_label.setText("Project check report saved: " + ", ".join(str(p) for p in written))
        return written

    def _progress_counts(self, done, total):
        self.progress_bar.setRange(0, total if total > 0 else 0)
        if total > 0:
            self.progress_bar.setValue(done)

    def _done(self, receipt: object) -> None:
        self._heartbeat_timer.stop()
        self._task = None
        self.operation_state_changed.emit(False)
        self.progress_bar.hide()
        self.progress_label.setText("")
        assert isinstance(receipt, dict)
        state = receipt.pop("_build_panel_state", receipt.get("result"))
        target = str(receipt.get("target"))
        from mod_editor.core.build_feedback import completion
        title, message = completion(receipt)
        if receipt.get("play_intents_summary"):
            message += "\n\n" + receipt["play_intents_summary"]
        labels = list(self._requested_build_labels)
        if not labels:
            names = {key: box.text().replace("&&", "&") for key, box in self._boxes().items()}
            names.update({"xbe": "gameplay and game settings", "position_pool_filters": "position lists",
                          "visual_project": "project artwork", "project": "project edits"})
            labels = list(dict.fromkeys(names.get(str(step.get("step")), "other selected project changes")
                        for step in receipt.get("steps", ())
                        if isinstance(step, dict) and step.get("status") != "left_out"))  # b791-h3: not built
        contents = "Build selection: " + (", ".join(labels) if labels else "no recorded changes") + "."
        from mod_editor.gui.ux_text import disc_next_steps
        built_plan = receipt.get("plan") if isinstance(receipt.get("plan"), dict) else {}
        next_step = disc_next_steps(target, console_memory=console_memory.of(built_plan),  # b780-m64b
                                    next_steps_64=console_memory.NEXT_STEPS_64)
        if not tt.is_disc_image(target):
            next_step = "This is an executable copy. Build from a game disc to make a playable disc image."
        from mod_editor.core.build_feedback import timing_summary
        timing = timing_summary(receipt.get("stage_seconds"))
        if timing:
            contents += "\n" + timing
        # b791-h3: a visual step that could not be made was left out (restored exactly); name each one.
        left = [row.get("label", row.get("step", "")) for row in receipt.get("left_out", ()) or ()]
        if left:
            contents += "\nLeft out (see the notes above): " + ", ".join(left) + "."
        body = f"{target}\n\n{message}\n\n{contents}\n\nYour original game disc was not changed.\n\n{next_step}"
        extra = f"\n\nBuild log: {receipt['build_log']}" if receipt.get("build_log") else ""
        self._last_build_summary = (self._requested_build_summary or f"2K5 Mod Studio {BUILD_RELEASE_TAG}") + f"\n\n{title}\n{body}{extra}"
        self.copy_summary_button.setEnabled(True)
        self.status_label.setText(f"{title}: {target}. {message}")
        self.built.emit(dict(receipt))
        QMessageBox.information(self, title, body)
        try:
            self.apply_state(state)
            hires = next((step for step in receipt.get("steps", []) if step.get("step") == "hires_pack"), None)
            if hires is not None:
                assets = ", ".join(f"{row['key']}: " + f"{row['after']['mips'][0]['width']} x {row['after']['mips'][0]['height']}"
                                   for row in hires["assets"])
                self.hires_receipt_label.setText(
                    f"{assets}. P8 output uses at most 256 colors; color detail may be lost. "
                    f"Video memory change: {hires['memory']['video_delta']:,} bytes. "
                    f"Archive growth: {hires['logical_growth']:,} bytes. Disc growth: {hires['physical_growth']:,} bytes.")
        except Exception:  # noqa: BLE001
            pass
        else:
            self._point_at_the_next_source(target)
        self._refresh()

    def _running_line(self) -> str:
        """Where a build that is still running is, for a help request: its last progress line and how long ago it moved.

        "Stuck at Compacting disc image" arrived as a screenshot because the summary said only "Build in progress."
        """
        task = self._task
        if task is None:
            return ""
        now = time.monotonic()
        elapsed = max(0, int(now - task.started))
        quiet = max(0, int(now - task.last_update))
        return (f"Still running: {task.latest_progress} • {elapsed // 60}:{elapsed % 60:02d} elapsed "
                f"(last progress update {quiet} s ago)")

    def _copy_build_summary(self) -> None:
        from PyQt5.QtWidgets import QApplication
        running = self._running_line()
        QApplication.clipboard().setText(self._last_build_summary + ("\n" + running if running else ""))
        self.status_label.setText("Build summary copied. Paste it with the first error in your help request.")

    def _check_failed(self, message: str) -> None:
        """Check my project could not finish: say "check", and do not borrow the last build's summary."""
        message = plain_error(message)
        if message.startswith("Build cancelled"):
            message = "The check was cancelled. Nothing was written."
        self._last_build_summary = f"2K5 Mod Studio {BUILD_RELEASE_TAG}\nCheck my project\n\nFirst error: {message}"
        self.copy_summary_button.setEnabled(True)
        self._heartbeat_timer.stop()
        self._task = None
        self.operation_state_changed.emit(False)
        self.progress_bar.hide()
        self.progress_label.setText("")
        self.status_label.setText(plain_failure("check your project", message))
        show_operation_error(self, "check your project", message)
        self._refresh()

    def _build_was_cancelled(self, message: str) -> bool:
        """b780 Q56: the build stopped because Cancel was pressed (the worker raises BuildCancelled)."""
        failure = getattr(self._task, "failure", None)
        try:
            from mod_editor.core.nfl2k5_project_fit import BuildCancelled
            if isinstance(failure, BuildCancelled):
                return True
        except ImportError:
            pass
        return message.startswith("Build cancelled")

    def _failed(self, message: str) -> None:
        message = plain_error(message)
        if self._build_was_cancelled(message):
            # b780 Q56: a Cancel the user pressed is not a failure: no red "Couldn't make the disc" box and no
            # Discord hint, just what happened.
            self._last_build_summary = ((self._requested_build_summary or f"2K5 Mod Studio {BUILD_RELEASE_TAG}")
                                        + "\n\nBuild cancelled (Cancel was pressed). Nothing was written.")
            self.copy_summary_button.setEnabled(True)
            self._heartbeat_timer.stop()
            self._task = None
            self.operation_state_changed.emit(False)
            self.progress_bar.hide()
            self.progress_label.setText("")
            self.status_label.setText("Build cancelled. Nothing was written; your project and your original disc "
                                      "are unchanged.")
            self._refresh()
            return
        # b791-h3: the worker wrote errors.log, the build log and the diagnostic .zip; its exception says where.
        failure = getattr(self._task, "failure", None)
        record = getattr(failure, "studio_build_record", None) if failure is not None else None
        summary = "\n".join(build_summary_lines(record, message)) if record else f"First error: {message}"
        self._last_build_summary = (self._requested_build_summary or f"2K5 Mod Studio {BUILD_RELEASE_TAG}") + f"\n\n{summary}"
        self.copy_summary_button.setEnabled(True)
        self._heartbeat_timer.stop()
        self._task = None
        self.operation_state_changed.emit(False)
        self.progress_bar.hide()
        self.progress_label.setText("")
        finished = finished_elsewhere((record or {}).get("message") or message)
        if finished:
            self.status_label.setText(finished)
            show_build_failure(self, record or {}, message)
        elif record:
            where = record.get("label") or "the build"
            if record.get("resource"):
                where += f" ({record['resource']})"
            self.status_label.setText(f"Couldn't make the disc. It stopped during {where}: {record.get('reason')}.")
            show_build_failure(self, record, message)
        else:
            self.status_label.setText(plain_failure("make the disc", message))
            show_operation_error(self, "make the disc", message)
        self._refresh()


def _judged_once(method):
    """Review (12/10): a preset toggles ~80 boxes, and every toggle refreshed the page and ran validate_plan; while
    one of these bulk changes runs the plan-rule blocker waits, and the page refreshes once when the outermost ends."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        self._bulk_depth = getattr(self, "_bulk_depth", 0) + 1
        try:
            return method(self, *args, **kwargs)
        finally:
            self._bulk_depth -= 1
            if not self._bulk_depth:
                self._refresh()
    return wrapper


for _name in ("apply_preset", "apply_preset_if_fresh", "load_softdrink_sources", "restore_project_build_settings",
              "apply_state", "apply_recommended_64"):
    setattr(BuildPanel, _name, _judged_once(getattr(BuildPanel, _name)))
del _name


__all__ = ["BuildPanel"]
